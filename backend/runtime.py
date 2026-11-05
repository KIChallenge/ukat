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
        definition=self.service.contract.tools.get(name,{})
        if name not in self.available_tools:
            raise ToolUnavailable()
        if definition.get('privacy')=='private':
            if not account_id or name not in self.service.private_handlers:
                raise ToolUnavailable()
            return self.service.call(name,arguments,session=account_id)
        return self.service.call(name,arguments)

    def draft_pdf(self,account_id,ref):
        if self.service is None:
            self.initialize()
        if self.service is None:
            raise RuntimeUnavailable()
        return self.service.private.get_pdf(account_id,ref)

    def upload_document(self,account_id,filename,mime,data,person_id=None):
        if self.service is None:
            self.initialize()
        if self.service is None:
            raise RuntimeUnavailable()
        return self.service.upload_document(account_id,filename,mime,data,person_id)

    def delete_session(self,account_id):
        if self.service is None:
            self.initialize()
        if self.service is None:
            raise RuntimeUnavailable()
        # Serialize with in-flight profile/prefill/upload operations, so a
        # completed deletion cannot be undone by their late database write.
        with self.service.lock:
            return {'deleted':self.service.private.delete_session(account_id)}

    def close(self):
        if self.owned and self.service is not None:
            self.service.client.close()
            self.service.conn.close()
            self.service.private.conn.close()
            cache=getattr(self.service.embedder,'cache',None)
            if cache is not None:
                cache.conn.close()
            llm=getattr(self.service,'llm',None)
            if llm is not None:
                llm.client.close()
            self.service=None
            self.ready=False
