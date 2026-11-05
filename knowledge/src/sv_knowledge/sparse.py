"""German BM25 sparse vectors for Qdrant.

Documents get BM25 term-frequency weights computed here; Qdrant applies the
IDF part server-side (sparse vector `modifier: idf`). Queries use weight 1.0
per unique term. Compounds are additionally split into parts that occur as
standalone words in the corpus ("Rezeptgebührenbefreiung" → rezeptgebühr,
befreiung), so phrasing differences still match.
"""

from __future__ import annotations

import re
import unicodedata
import zlib
from collections import Counter
from collections.abc import Iterable

import snowballstemmer

K1 = 1.2
B = 0.75
MIN_COMPOUND = 9
MIN_PART = 4

STOPWORDS = frozenset(
    """aber alle allem allen aller alles als also am an ander andere anderem anderen anderer anderes anders auch
    auf aus bei beim bin bis bist da damit dann das dass dasselbe dazu dein deine dem demselben den denn der derer
    derselbe derselben des desselben dessen dich die dies diese dieselbe dieselben diesem diesen dieser dieses dir
    doch dort du durch ein eine einem einen einer eines einig einige einigem einigen einiger einiges einmal er es
    etwas euch euer eure für gegen gewesen hab habe haben hat hatte hatten hier hin hinter ich ihm ihn ihnen ihr
    ihre ihrem ihren ihrer ihres im in indem ins ist jede jedem jeden jeder jedes jene jenem jenen jener jenes
    jetzt kann kein keine keinem keinen keiner keines können könnte machen man manche manchem manchen mancher
    manches mein meine meinem meinen meiner meines mich mir mit muss musste nach nicht nichts noch nun nur ob oder
    ohne sehr sein seine seinem seinen seiner seines selbst sich sie sind so solche solchem solchen solcher solches
    soll sollte sondern sonst über um und uns unsere unter viel vom von vor während war waren warst was weg weil
    weiter welche welchem welchen welcher welches wenn werde werden wie wieder will wir wird wirst wo wollen wollte
    würde würden zu zum zur zwar zwischen abs z lit bzw gemäß sowie""".split()
)

# Query-only: conversational filler and family words that carry no legal meaning but
# match unrelated compounds ("Mutter" → "Mutterschaft"). Documents keep them.
QUERY_STOPWORDS = frozenset(
    """brauche braucht brauchen machen mache macht muss müssen möchte möchten moechte will wollen kann können
    bekomme bekommen kriege gibt geben tun soll sollte jetzt eigentlich bitte hallo danke gerne genau einfach
    meine mein meinen meiner meinem mama papa mutter vater oma opa sohn tochter mann frau eltern
    ich du er wir ihr sie mir mich dir uns euch was wer wie wo wann warum welche welcher welches""".split()
)

_TOKEN = re.compile(r"[a-zäöüß0-9]+(?:-[a-zäöüß0-9]+)*")
_stemmer = snowballstemmer.stemmer("german")


def fold(term: str) -> str:
    return term.replace("ä", "a").replace("ö", "o").replace("ü", "u").replace("ß", "ss")


def surface_tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", text.lower())
    out: list[str] = []
    for tok in _TOKEN.findall(text):
        for part in tok.split("-"):
            if len(part) >= 2 and part not in STOPWORDS:
                out.append(part)
    return out


def stem(word: str) -> str:
    return fold(_stemmer.stemWord(word))


class Analyzer:
    def __init__(self, vocabulary: Iterable[str] = ()):
        self.vocabulary = set(vocabulary)
        self._split_cache: dict[str, list[str]] = {}

    def split_compound(self, word: str) -> list[str]:
        if len(word) < MIN_COMPOUND or not self.vocabulary:
            return []
        if word in self._split_cache:
            return self._split_cache[word]
        best: list[str] = []
        for i in range(len(word) - MIN_PART, MIN_PART - 1, -1):
            left, right = word[:i], word[i:]
            head = left if left in self.vocabulary else (left[:-1] if left.endswith("s") and left[:-1] in self.vocabulary else None)
            if head is None or len(head) < MIN_PART:
                continue
            if right in self.vocabulary:
                best = [head, right]
                break
            rest = self.split_compound(right)
            if rest:
                best = [head, *rest]
                break
        self._split_cache[word] = best
        return best

    def terms(self, text: str, query: bool = False) -> list[str]:
        out: list[str] = []
        for tok in surface_tokens(text):
            if query and tok in QUERY_STOPWORDS:
                continue
            out.append(stem(tok))
            for part in self.split_compound(tok):
                out.append(stem(part))
        return out


def term_id(term: str) -> int:
    return zlib.crc32(term.encode("utf-8")) & 0x7FFFFFFF


def build_vocabulary(texts: Iterable[str], min_count: int = 3) -> set[str]:
    counts: Counter[str] = Counter()
    for t in texts:
        counts.update(w for w in surface_tokens(t) if len(w) >= MIN_PART and not w.isdigit())
    return {w for w, c in counts.items() if c >= min_count}


def document_vector(terms: list[str], avgdl: float) -> tuple[list[int], list[float]]:
    tf = Counter(terms)
    dl = len(terms)
    norm = K1 * (1 - B + B * dl / avgdl) if avgdl else K1
    weights: dict[int, float] = {}
    for term, f in tf.items():
        tid = term_id(term)
        weights[tid] = weights.get(tid, 0.0) + f * (K1 + 1) / (f + norm)
    ids = sorted(weights)
    return ids, [weights[i] for i in ids]


def query_vector(terms: list[str]) -> tuple[list[int], list[float]]:
    ids = sorted({term_id(t) for t in terms})
    return ids, [1.0] * len(ids)
