"""Adapter to Samuel's actual KnowledgeService; public and private stores stay separate."""
import threading


class RuntimeUnavailable(RuntimeError):
    pass


class ToolUnavailable(RuntimeError):
    pass


class LibraryRuntime:
    def __init__(self, service=None):
        self.service=service
        self.ready=service is not None
        self.owned=service is None
        self.lock=threading.Lock()

    def initialize(self):
        with self.lock:
            if self.service is not None:
                return
            try:
                from sv_knowledge.tools import KnowledgeService
                self.service=KnowledgeService.from_env()
                self.ready=True
            except Exception:
                # Missing DB/index/package must not expose local paths or provider errors.
                self.ready=False

    @property
    def available_tools(self):
        return self.service.tool_names() if self.service else []

    @property
    def knowledge_ready(self):
        if self.service is None:
            return False
        index=self.service.index_build_id
        return bool(index and self.service.meta.get('build_id','').startswith(index)
                    and sum(self.service.indexed.values()))

    def __call__(self,name,arguments,*,account_id=None):
        if self.service is None:
            self.initialize()
        if self.service is None:
            raise RuntimeUnavailable()
        # Current KnowledgeService.call is PUBLIC only and has no account context.
        # Never route personal data through it, even if a private handler appears later.
        definition=self.service.contract.tools.get(name,{})
        if definition.get('privacy')=='private' or name not in self.available_tools:
            raise ToolUnavailable()
        return self.service.call(name,arguments)

    def close(self):
        if self.owned and self.service is not None:
            self.service.client.close()
            self.service.conn.close()
            cache=getattr(self.service.embedder,'cache',None)
            if cache is not None:
                cache.conn.close()
            self.service=None
            self.ready=False
