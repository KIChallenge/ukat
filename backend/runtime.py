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

    def plan_artifacts(self,account_id):
        """Which files exist for this session: draft and document ids only, no content."""
        if self.service is None:
            self.initialize()
        if self.service is None:
            raise RuntimeUnavailable()
        private=self.service.private
        return {'drafts':[{'draft_id':d['draft_id'],'form_id':d['form_id']} for d in private.drafts(account_id)],
                'documents':[{'document_id':d['document_id'],'status':d['status']} for d in private.documents(account_id)]}

    def upload_document(self,account_id,filename,mime,data,person_id=None):
        if self.service is None:
            self.initialize()
        if self.service is None:
            raise RuntimeUnavailable()
        return self.service.upload_document(account_id,filename,mime,data,person_id)

    def _knowledge(self):
        if self.service is None:
            self.initialize()
        if self.service is None:
            raise RuntimeUnavailable()
        return self.service

    # The signed-in user's own documents: kept per account, searchable only by that account.
    def upload_user_document(self,user,filename,mime,data):
        return self._knowledge().upload_user_document(user,filename,mime,data)

    def user_documents(self,user):
        return self._knowledge().user_documents(user)

    def user_document_context(self,user,attached,query):
        return self._knowledge().user_document_context(user,list(attached),query)

    def user_document_text(self,user,document_id):
        return self._knowledge().user_document_text(user,document_id)

    def link_session_user(self,session,user):
        self._knowledge().link_session_user(session,user)

    def delete_session(self,account_id,*,revoke=None):
        if self.service is None:
            self.initialize()
        if self.service is None:
            raise RuntimeUnavailable()
        # Serialize with in-flight profile/prefill/upload operations, so a
        # completed deletion cannot be undone by their late database write.
        with self.service.lock:
            deleted=self.service.private.delete_session(account_id)
            # Revoke before releasing the Knowledge lock. Queued demo writes
            # recheck activity under this lock and cannot recreate deleted data.
            if revoke is not None:
                revoke()
            return {'deleted':deleted}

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


class DemoExecutor:
    """Session dispatcher: never embed browser inputs; scope private writes.

    Knowledge owns its handlers. The temporary embedder switch is protected by
    the same lock as every normal Knowledge call and always restored. This
    avoids a second Qdrant client and changes no shared public-search policy.
    """
    def __init__(self, executor, *, active=lambda _: True):
        self.executor=executor
        self.active=active

    @property
    def available_tools(self):
        return self.executor.available_tools

    def __call__(self,name,arguments,*,account_id=None):
        if not isinstance(self.executor,LibraryRuntime):
            # Explicit injected test executors have no embedding provider.
            return self.executor(name,arguments,account_id=account_id)
        runtime=self.executor
        if runtime.service is None:
            runtime.initialize()
        svc=runtime.service
        if svc is None:
            raise RuntimeUnavailable()
        from sv_knowledge.tools.core import ToolError
        try:
            request=svc.contract.validate_request(name,arguments)
            with svc.lock:
                if name in svc.private_handlers:
                    if not account_id or not self.active(account_id):
                        raise ToolUnavailable()
                    return svc.private_handlers[name](svc,request,account_id)
                if name not in svc.handlers:
                    raise ToolUnavailable()
                if name!='search_knowledge':
                    return svc.handlers[name](svc,request)
                embedder=svc.embedder
                try:
                    svc.embedder=None
                    return svc.handlers[name](svc,request)
                finally:
                    svc.embedder=embedder
        except ToolError as exc:
            # Preserve the library's error codes; ToolService sanitizes messages.
            return exc.to_dict()

    def upload_document(self,account_id,filename,mime,data,person_id=None):
        runtime=self.executor
        if runtime.service is None:
            runtime.initialize()
        svc=runtime.service
        if svc is None:
            raise RuntimeUnavailable()
        from sv_knowledge.tools import personal
        from sv_knowledge.tools.core import ToolError
        with svc.lock:
            if not self.active(account_id):
                raise ToolUnavailable()
            try:
                return personal.upload_document(svc,account_id,filename,mime,data,person_id)
            except ToolError as exc:
                return exc.to_dict()
