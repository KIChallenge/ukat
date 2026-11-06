"""Shared admission for model calls: bounded concurrency, per-minute cap, oldest turn first.

Every Azure call of the process passes one gate (AZURE_MAX_CONCURRENT_REQUESTS at the same
time, AZURE_MAX_REQUESTS_PER_MINUTE per minute). A chat turn makes several sequential
calls, so the gate treats turns, not single calls, as the unit of fairness:
- Waiting calls are served in the order their turn started: a running turn goes before a
  newer one.
- A new turn is only admitted if the minute budget still covers the calls the running
  turns are expected to need, plus its own. Otherwise it fails at once (429) and the
  running turns finish, instead of all turns sharing the budget and all failing.
- A call that cannot start in time for its turn deadline fails at once with 429 and a
  clear message, instead of the turn ending in a 504 when the budget is used up.
"""
import asyncio
import heapq
import itertools
import math
from collections import deque
from contextlib import asynccontextmanager, aclosing, suppress
from contextvars import ContextVar
from dataclasses import dataclass

from fastapi import HTTPException

BUSY = 'Gerade laufen viele KI-Anfragen gleichzeitig. Bitte in einigen Sekunden erneut versuchen.'
LIMIT = 'Das gemeinsame KI-Aufruflimit ist erreicht. Bitte in einer Minute erneut versuchen.'


@dataclass(eq=False)
class Turn:
    started: float   # event-loop time; earlier turns are served first
    deadline: float  # event-loop time by which the turn must be finished
    calls: int = 0   # model calls granted so far
    finished: bool = False


_turn: ContextVar[Turn | None] = ContextVar('sv_model_turn', default=None)


def _begin(seconds: float) -> Turn:
    now = asyncio.get_running_loop().time()
    return Turn(now, now+seconds)


@asynccontextmanager
async def model_turn(seconds: float):
    """Model calls inside belong to one turn with this budget (same task only)."""
    turn = _begin(seconds)
    token = _turn.set(turn)
    try:
        yield turn
    finally:
        turn.finished = True
        _turn.reset(token)


async def within_turn(stream, seconds: float):
    """Wrap a streamed turn: the turn starts when the first event is requested."""
    turn = _begin(seconds)
    token = _turn.set(turn)
    try:
        async with aclosing(stream) as events:
            async for item in events:
                yield item
    finally:
        turn.finished = True
        # Streaming responses may close the generator from another task; the turn
        # context of the streaming task simply ends with it.
        with suppress(ValueError):
            _turn.reset(token)


def busy(detail: str, retry_after: float) -> HTTPException:
    return HTTPException(429, detail, headers={'Retry-After': str(max(1, math.ceil(retry_after)))})


class ModelGate:
    # A call that cannot start at least this long before its turn deadline is not started.
    MIN_CALL_SECONDS = 3.0
    # Expected model calls of one chat turn (planner, agent rounds, quotes, explanation,
    # plan); reserved in the minute budget for every running turn.
    TURN_CALLS = 8
    WINDOW = 60.0

    def __init__(self, concurrency: int, per_minute: int, wait_seconds: float):
        self.concurrency, self.per_minute = concurrency, per_minute
        # Upper bound for waiting when a call belongs to no turn (documents, forms).
        self.wait_seconds = wait_seconds
        self.active = 0
        self.calls = deque()  # start times of the calls in the last minute
        self.waiters = []     # heap of (priority, sequence, future, turn)
        self.turns = set()    # admitted turns that are still running
        self.sequence = itertools.count()
        self.timer = None

    def _rate_free_at(self, now: float) -> float:
        while self.calls and self.calls[0] <= now-self.WINDOW:
            self.calls.popleft()
        return now if len(self.calls) < self.per_minute else self.calls[0]+self.WINDOW

    def _admit(self, turn: Turn, now: float):
        """First call of a turn: the minute budget must cover the running turns and this one."""
        self.turns = {t for t in self.turns if not t.finished and t.deadline > now}
        if turn in self.turns:
            return
        self._rate_free_at(now)
        reserved = sum(max(0, self.TURN_CALLS-t.calls) for t in self.turns)
        if self.turns and len(self.calls)+reserved+self.TURN_CALLS > self.per_minute:
            raise busy(LIMIT, self.calls[0]+self.WINDOW-now if self.calls else 10)
        self.turns.add(turn)

    def _wake(self):
        self.timer = None
        self._grant()

    def _grant(self):
        loop = asyncio.get_running_loop()
        now = loop.time()
        while self.waiters:
            future, turn = self.waiters[0][2:]
            if future.done():  # gave up or was cancelled
                heapq.heappop(self.waiters)
                continue
            if self.active >= self.concurrency:
                return
            free_at = self._rate_free_at(now)
            if free_at > now:
                if self.timer is None or self.timer[0] is not loop:
                    self.timer = (loop, loop.call_at(free_at, self._wake))
                return
            heapq.heappop(self.waiters)
            self.active += 1
            self.calls.append(now)
            if turn is not None:
                turn.calls += 1
            future.set_result(None)

    def _release(self):
        self.active -= 1
        self._grant()

    @asynccontextmanager
    async def slot(self):
        loop = asyncio.get_running_loop()
        now = loop.time()
        turn = _turn.get()
        if turn is None:
            # Outside a turn the minute cap is not waited for (previous behaviour).
            priority, give_up, limit_by = now, now+self.wait_seconds, now
        else:
            # Tiny budgets (tests, local tuning) keep at least half of the budget for waiting.
            margin = min(self.MIN_CALL_SECONDS, (turn.deadline-turn.started)/2)
            priority, give_up = turn.started, turn.deadline-margin
            limit_by = give_up
            self._admit(turn, now)
        free_at = self._rate_free_at(now)
        if free_at > limit_by:
            raise busy(LIMIT, free_at-now)
        if give_up <= now:
            raise busy(BUSY, 5)
        future = loop.create_future()
        heapq.heappush(self.waiters, (priority, next(self.sequence), future, turn))
        self._grant()
        try:
            async with asyncio.timeout_at(give_up):
                await future
        except BaseException as exc:
            if future.done() and not future.cancelled():
                self._release()  # granted in the same moment; hand the slot on
            else:
                future.cancel()
            if isinstance(exc, TimeoutError):
                raise busy(BUSY, 5) from None
            raise
        try:
            yield
        finally:
            self._release()
