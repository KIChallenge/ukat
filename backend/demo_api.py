"""Opt-in fictional demo: browser memory and streaming, without user accounts."""
import asyncio
from collections import deque
from contextlib import aclosing
import json
import logging
import re
import sqlite3
import time

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import ValidationError

from backend.agent import PublicAgent, RetrievalFailure, evidence_from
from backend.amounts import base_amount_note, with_base_amount_note
from backend.tables import table_note, with_table_note, without_place_claims
from backend.assistant import medical_request, unknown
from backend.models import AnswerResponse, Clarification, QuestionRequest, Explanation
from backend.planner import Plan, plan_turn
from backend import document_explanation, vorsorge
from backend.appointment import AppointmentChat, Search, with_found
from backend.style import session_style
from backend.plan import (CONTEXT, add_clarification, add_exclusions, answer_clarifications, apply_exclusions,
    apply_progress, appointment_progress, bundle_question, context, declined, describes_process, empty_plan,
    form_progress, load_templates, parse_stored, pending_for_planner, referenced, resolve_clarification,
    revise_plan, same_clarification, status_reply, unsure_reply, with_artifacts, with_context)
from backend.traeger import carrier_note, explanation_rule, person_carrier
from backend.language import (alarm, boundary, detect, initial, localize_answer, medical as medical_language,
    medical_part, translate)
from backend.safety import DOCUMENT_UNREADABLE, MEDICAL_PART, MEDICAL_REPLY, MEDICAL_ROUTE, ROUTE, complaint
from backend.scope import NOT_FOUND_REPLY, SUGGESTIONS, scope_reply
from backend.runtime import DemoExecutor, LibraryRuntime
from backend.tool_service import ToolService
from backend.model_gate import within_turn
from backend.usage import UsageMeter

COOKIE='sv_demo'
HEADERS={'Cache-Control':'no-store'}


class DemoStreamResponse(StreamingResponse):
    """Release admission even if disconnect occurs before the generator starts."""
    def __init__(self,*args,release,**kwargs):
        self.release=release
        super().__init__(*args,**kwargs)

    async def __call__(self,scope,receive,send):
        try:
            await super().__call__(scope,receive,send)
        finally:
            self.release()
            close=getattr(self.body_iterator,'aclose',None)
            if close is not None:
                await close()


class DemoAPI:
    # Turn budget (SV_AGENT_TIMEOUT_SECONDS) per phase, as the share of the budget that must
    # still be left when the phase ends: the navigation planner, the evidence agent and the
    # quote selection stop early so that the later phases still fit, instead of the whole
    # turn failing with 504. The explanation runs until FINISH_SECONDS before the end.
    PLANNER_LEFT=0.7
    GATHER_LEFT=0.45
    ANSWER_LEFT=0.15
    FINISH_SECONDS=2.0
    # The plan revision is navigation; it only starts with this much time left.
    REVISION_SECONDS=5.0

    def __init__(self,settings,executor,service,assistant,telemetry,memory=None,documents=None):
        self.settings,self.executor,self.service=settings,executor,service
        self.memory=memory
        self.documents=documents
        from backend.form_chat import FormChat
        self.forms=FormChat(assistant,lambda:self.store,self.scoped_service,documents)
        self.appointments=AppointmentChat(assistant,lambda:self.store,self.scoped_service)
        self.assistant,self.telemetry=assistant,telemetry
        self._store=None
        self.creations=deque()
        self.busy=set()

    @property
    def store(self):
        if self._store is None:
            from backend.demo_store import DemoStore
            self._store=DemoStore(self.settings.demo_db)
        return self._store

    def close(self):
        if self._store is not None:
            self._store.close()

    def available(self):
        if not self.settings.demo_enabled:
            raise HTTPException(404,'Demo ist nicht aktiviert.')

    def origin(self,request,*,required=True):
        origin=request.headers.get('origin')
        if (required and not origin) or (origin and origin not in self.settings.cors_origins):
            raise HTTPException(403,'Demo nur von der freigegebenen Oberfläche aufrufen.')

    def principal(self,request,*,required=False,write=False):
        if not self.settings.demo_enabled:
            if required:
                self.available()
            return None
        token=request.cookies.get(COOKIE,'')
        account=self.store.resolve(token) if token else None
        if account:
            self.origin(request,required=write)
            if write and not self.store.csrf_valid(token,request.headers.get('x-csrf-token','')):
                raise HTTPException(403,'Demo-Sitzung neu laden und erneut versuchen.')
        elif required:
            raise HTTPException(401,'Bitte zuerst die Demo starten.')
        return account

    def artifacts(self,principal):
        lookup=getattr(self.executor,'plan_artifacts',None)
        if lookup is None:
            return None
        try:
            return lookup(principal)
        except Exception:
            logging.getLogger(__name__).warning('Plan artifacts are unavailable.')
            return None

    def current_plan(self,principal):
        return parse_stored(self.store.plan(principal)) if principal else empty_plan()

    async def revise(self,principal,frage,answer,meter,lookups=(),plan=None,language='de',question=None,intent='',
                     excluded=()):
        """Catalogue templates for cited or looked-up benefits/forms, then one bounded model revision.

        Cited sources come first; then entries the agent read with get_benefit/get_form even
        if the answer quoted another source (search hits alone do not count).
        question/intent: the planner's standalone question and its reading of the request (ablauf or
        information); with the message they decide whether this is a procedural request.
        """
        plan=plan if plan is not None else self.current_plan(principal)
        sources=[*answer.quellen,*({'read':lookup} for lookup in lookups)]
        templates=await load_templates(self.scoped_service(),
            referenced(sources,'get_benefit','benefit_id'),referenced(sources,'get_form','form_id'),
            {s['id'] for s in plan['steps']})
        history=self.store.history(principal)
        # Answers to the voluntary family question never reach the plan model.
        messages=vorsorge.plan_messages(history,frage)
        text=(answer.erklaerung.text if answer.erklaerung else '') or answer.antwort
        # Only a procedural request starts a plan, even with catalogue templates („Was ist Pflegegeld?“ does not).
        # Without a catalogue entry a sourced answer to it may still start the plan from the answer.
        # (After a clarification the plan already holds its Klären step, so this gate does not apply.)
        procedural=describes_process(frage) or describes_process(question or '') or intent=='ablauf'
        bootstrap=answer.status=='belegt' and describes_process(frage)
        revision=await revise_plan(self.assistant,plan,templates,messages=messages,answer=text,meter=meter,
            bootstrap=bootstrap,evidence=answer.antwort,language=language,procedural=procedural,excluded=excluded)
        if vorsorge.asked_before(history):
            revision.plan=vorsorge.scrub_plan(plan,revision.plan)
            revision.changed=revision.plan!=plan
        return revision

    def scoped_service(self):
        return ToolService(self.service.registry,DemoExecutor(self.executor,active=self.store.is_active),
            self.telemetry,output_bytes=self.service.output_bytes,timeout_seconds=self.service.timeout_seconds)

    async def form_turn(self,principal,user,message,meter,memories=()):
        """Form preparation in the chat: start, continue, or None for a normal turn."""
        from backend.form_chat import is_form_request
        flow=self.store.form_flow(principal)
        try:
            if flow is not None:
                return await self.forms.continue_flow(principal,user,flow,message,meter,memories)
            if is_form_request(message):
                return await self.forms.start(principal,user,message,meter,memories)
        except HTTPException:
            raise
        except Exception:
            logging.getLogger(__name__).warning('Form preparation failed.')
            self.store.save_form_flow(principal,None)
            return self.forms.reply('Das Formular konnte ich gerade nicht vorbereiten. Bitte versuchen Sie es gleich noch einmal.')
        return None

    def direct(self,text):
        return AnswerResponse(status='direkt',antwort=text,quellen=[],aussagen=[],modell=self.assistant.settings.openai_model)

    @staticmethod
    def form_stage(before,after,answer,message=''):
        """Where the in-chat form preparation stands after this turn, for the step plan."""
        if answer.status=='formular' and answer.formular:
            info=answer.formular
            stage='fertig' if info.get('vollstaendig') or after is None or after.get('schritt')=='senden' else 'entwurf'
            return stage,{'form_id':info.get('form_id') or '','title':info.get('titel') or '',
                          'filled':info.get('ausgefuellt') or 0,'missing':info.get('fehlend') or 0}
        if after is not None and after.get('schritt')=='waehlen':
            return 'waehlen',{}
        if after is not None and after.get('form_id'):
            return 'angaben',{'form_id':after['form_id'],'title':after.get('titel') or ''}
        from backend.form_chat import is_cancel
        if before is not None and after is None and answer.status=='direkt' and is_cancel(message):
            return 'abgebrochen',{}
        return None,{}

    async def explain_documents(self,request,principal,user,ids,prompt,history,memories,language,plan,meter,deadline):
        """Plain-language explanation of own documents: (event, data) pairs, last ('answer', AnswerResponse)."""
        from backend.streaming import without_questions
        docs=[d for d in [await self.documents.text(user,i) for i in ids] if d]
        meta=[{k:d[k] for k in ('id','datei','art','datum') if d.get(k)} for d in docs]
        readable=[d for d in docs if d.get('status')=='ready' and any(p.strip() for p in d.get('seiten') or [])]
        if not readable:
            answer=self.direct(DOCUMENT_UNREADABLE)
            answer.erklaerte_dokumente=meta
            yield 'answer',answer
            return
        detail,simple=session_style(history,prompt.frage,memories,plan.detail if plan else 'normal',
                                    prompt.leichte_sprache or bool(plan and plan.simple))
        explanation=Explanation(text='',sprache=language,leichte_sprache=simple,hinweis=document_explanation.HINWEIS)
        yield 'status',{'phase':'dokument_erklaerung','text':'Ich erkläre Ihr Dokument.','hinweis':explanation.hinweis}
        try:
            async with asyncio.timeout_at(deadline-self.FINISH_SECONDS):
                async with aclosing(document_explanation.stream(self.assistant,prompt.frage,readable,meter=meter,
                        sprache=language,leichte_sprache=simple,detailtiefe=detail,
                        betroffene_person=plan.person if plan else '')) as deltas:
                    async for delta in deltas:
                        if not self.store.is_active(principal) or await request.is_disconnected():
                            raise HTTPException(401,'Demo-Sitzung wurde beendet.')
                        explanation.text+=delta
                        yield 'explanation_delta',{'text':delta}
        except TimeoutError:
            logging.getLogger(__name__).warning('Document explanation exceeded the turn budget.')
            explanation.text=''
        explanation.text=without_questions(explanation.text)
        if not explanation.text:
            answer=self.direct(document_explanation.FAILED)
            answer.erklaerte_dokumente=meta
            yield 'answer',answer
            return
        if language!='de' and detect(explanation.text)=='de':
            explanation.sprache='de'
        has_hints=any(d.get('hinweise') for d in docs)
        yield 'answer',AnswerResponse(status='dokument',antwort=explanation.text,quellen=[],aussagen=[],
            modell=self.assistant.settings.openai_model,erklaerung=explanation,
            erklaerte_dokumente=meta,vorschlaege=document_explanation.suggestions(language,has_hints))

    async def events(self,request,prompt,principal,release=None,user=None):
        from backend.streaming import stream_explanation, without_questions
        meter=UsageMeter()
        status='fehler'
        loop=asyncio.get_running_loop()
        started=loop.time()
        total=self.settings.agent_timeout_seconds
        deadline=started+total
        timings={}
        gathered=None
        def mark(phase):
            timings[phase]=round(loop.time()-started,1)
        def event(name,data):
            return 'event: '+name+'\ndata: '+json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n\n'
        try:
            async with asyncio.timeout_at(deadline):
                plan=None
                planbar=False
                stored_plan=self.current_plan(principal)
                history=self.store.history(principal)
                last=(history[-1].get('antwort') or {}) if history else {}
                # Answer language: the person's choice, else the language of the message, else the last turn's.
                previous=last.get('sprache') if history else None
                explicit=prompt.sprache if 'sprache' in prompt.model_fields_set else None
                language,confident=initial(explicit,prompt.frage,previous)
                # Only the open clarification is settled, never older ones: here a short „weiß ich nicht“ or a
                # quick reply to exactly that question; the planner decides about anything else (below).
                asked=(last.get('rueckfrage') or {}) if last.get('status')=='rueckfrage' else {}
                # The answer to the voluntary family question is never written into the plan.
                family_answer=vorsorge.is_family_question((last.get('rueckfrage') or {}).get('frage') or '')
                steps_plan=stored_plan if family_answer else answer_clarifications(stored_plan,prompt.frage,
                    asked.get('optionen') or (),language=language,asked=asked.get('frage') or '',free_text=False)
                ctx=context(steps_plan)
                form_stage=None
                found=alarm(prompt.frage)
                urgent=found[0] if found else None
                if found and found[1] and not explicit:
                    # "chest pain now" is too short to detect: the alarm words tell the language.
                    language,confident=found[1],True
                # Reported progress ("Antrag abgeschickt") updates its steps on every turn, without the model.
                if not urgent:
                    steps_plan=apply_progress(steps_plan,prompt.frage)
                memory_update=None
                question=prompt.frage
                carrier=None
                memories=self.memory.store.list(user) if self.memory is not None and user else []
                documents=None
                if self.documents is not None and user and not urgent:
                    # Forms in this chat may use the account's documents as evidence.
                    await self.documents.link(principal,user)
                    if prompt.dokumente:
                        yield event('status',{'phase':'dokumente','text':'Ich lese Ihre Dokumente.'})
                    documents=await self.documents.context(user,prompt.dokumente,prompt.frage)
                # Emergencies first; then "Wo stehe ich?" from the plan, unless a form is being prepared.
                flow_before=None if urgent else self.store.form_flow(principal)
                appointment_before=None if urgent else self.store.appointment_flow(principal)
                # „Erklär mir meinen Befund“: the own document is read and explained, no knowledge search.
                explain_ids=[] if urgent else document_explanation.request(prompt.frage,prompt.dokumente,history,documents)
                progress=None if urgent or flow_before is not None else status_reply(steps_plan,prompt.frage)
                form_answer=None if urgent or progress or explain_ids else await self.form_turn(principal,user,prompt.frage,meter,[m['text'] for m in memories])
                if form_answer is not None:
                    form_stage=self.form_stage(flow_before,self.store.form_flow(principal),form_answer,prompt.frage)
                    # A form request ends an appointment search that is still open.
                    self.store.save_appointment_flow(principal,None)
                # „Ich möchte einen Arzttermin“: kind, place and time, then a search on fixed sources.
                appointment=None
                if not (urgent or progress or form_answer is not None or explain_ids):
                    appointment=await self.appointments.turn(principal,prompt.frage,memories,steps_plan,history)
                if ((form_answer is not None and flow_before is None)
                        or (appointment is not None and appointment.answer is not None and appointment_before is None)):
                    # A new form or appointment is another concern: the open question is left behind, not answered.
                    steps_plan=resolve_clarification(steps_plan,'themenwechsel',language=language)
                document_notes=[f"{d['art']} ({d['datei']}): "+' '.join(h['hinweis'] for h in d['hinweise'])
                                for d in (documents or {}).get('dokumente',[]) if d['hinweise']]
                beschwerden=complaint(prompt.frage) and not explain_ids
                # An SV question with a medical one: the SV sentences are answered, the medical part is named.
                teil=None if explain_ids else medical_part(prompt.frage)
                frage=teil or prompt.frage
                medizin=medical_request(frage) and not explain_ids
                # Assessing a value or risk, changing a medication amount: the fixed text, never a search.
                grenze=medizin and boundary(frage)
                if medizin and not (explicit or confident):
                    # "Should I stop taking metformin?" skips the planner: the medical words tell the language.
                    language,confident=medical_language(prompt.frage) or language,True
                # Out-of-scope topics and pasted instructions get a fixed scope text instead of a search.
                outside=None if urgent or progress or form_answer is not None or explain_ids else scope_reply(prompt.frage)
                if urgent:
                    answer=self.direct(urgent)
                elif progress:
                    answer=self.direct(progress)
                elif form_answer is not None:
                    answer=form_answer
                elif explain_ids:
                    answer=None  # streamed below
                elif isinstance(appointment.answer,Search):
                    search=appointment.answer
                    question=search.question
                    yield event('status',{'phase':'suche','text':'Ich suche passende Originalquellen.'})
                    yield event('status',{'phase':'belege','text':'Ich prüfe die Zitate.'})
                    answer=await self.assistant.answer(question,search.hits,usage_meter=meter)
                    # Health centres of the region and rules, quoted verbatim from the same hits.
                    answer=with_found(answer,search.hits,search.claims,self.assistant.settings.openai_model)
                    # Beschwerden in the first message keep the safety route (141, 1450, 144) in front.
                    route=f'{ROUTE} {search.route}' if beschwerden else search.route
                    beschwerden=False
                    if answer.status=='belegt':
                        answer.wegweiser=route
                    else:
                        # No booking, no directory: the honest task description instead of "weiß ich nicht".
                        answer=self.direct(route)
                    answer.vorschlaege=search.follow_ups
                elif appointment.answer is not None:
                    answer=appointment.answer
                    if answer.rueckfrage is not None:
                        yield event('rueckfrage',answer.rueckfrage.model_dump())
                elif grenze:
                    answer=self.direct(MEDICAL_REPLY)
                elif outside:
                    answer=self.direct(outside)
                    answer.vorschlaege=list(SUGGESTIONS)
                else:
                    # One planner call: ask one clarification with quick replies, or a standalone question.
                    yield event('status',{'phase':'verstehen','text':'Ich ordne Ihr Anliegen ein.'})
                    # A medical decision is never rewritten or clarified: search its own wording for quotes.
                    plan=Plan(question=frage,language=language)
                    if not medizin:
                        pending,settled=pending_for_planner(steps_plan)
                        try:
                            async with asyncio.timeout_at(deadline-self.PLANNER_LEFT*total):
                                plan=await plan_turn(self.assistant,frage,history,meter,memories,documents,
                                    language=language if confident else None,previous=previous,
                                    leichte_sprache=prompt.leichte_sprache,pending=pending,settled=settled,
                                    exclusions=ctx['ausschluesse'])
                        except TimeoutError:
                            # Same as an unavailable planner: search the question as asked.
                            logging.getLogger(__name__).warning('Navigation planner exceeded its time share.')
                        if plan.pending:
                            # Answered, unknown, left for another concern, or still open: the planner read the message.
                            steps_plan=resolve_clarification(steps_plan,plan.pending,prompt.frage,language)
                        elif pending is not None:
                            # Planner unavailable: a short statement answers the question of the last turn only.
                            steps_plan=answer_clarifications(steps_plan,prompt.frage,asked.get('optionen') or (),
                                language=language,asked=asked.get('frage') or '')
                        ctx=add_exclusions(context(steps_plan),plan.exclusions)
                        if plan.clarification and declined(steps_plan,plan.slot):
                            # The person already said they do not know this: search without it, never ask again.
                            plan.clarification,plan.why,plan.options=None,'',[]
                        unsure=unsure_reply(prompt.frage)
                        if plan.clarification and asked and not family_answer and (unsure or same_clarification(
                                plan.clarification,plan.options,asked.get('frage') or '',asked.get('optionen') or ())):
                            # Never the same question twice in a row, and none after „weiß ich nicht“: search the
                            # original request with all offered options as one bundle (the prompt alone is not enough).
                            steps_plan=resolve_clarification(steps_plan,'unbekannt' if unsure else 'themenwechsel',
                                prompt.frage,language)
                            original=(history[-1].get('frage') or '') if history else ''
                            plan.question=bundle_question(plan.question,prompt.frage,original,
                                asked.get('optionen') or (),language)
                            plan.clarification,plan.why,plan.options=None,'',[]
                    general=vorsorge.general_question(prompt.frage) if family_answer else None
                    if general:
                        # Declined or none known: the general prevention offers, never the question again.
                        plan.question,plan.clarification,plan.reply=general,None,None
                    # Detail depth and plain language: this message, then lasting wishes of the session.
                    plan.detail,plan.simple=session_style(history,prompt.frage,memories,plan.detail,plan.simple)
                    language=plan.language
                    mark('planer')
                    if plan.document and documents and not medizin:
                        # The planner recognised a request to explain an own document in other words.
                        explain_ids=document_explanation.choose(prompt.frage,prompt.dokumente,history,documents)
                        beschwerden=False
                    if beschwerden:
                        # Complaints are always searched: the route to the right place, never a model refusal.
                        plan.reply,plan.clarification=None,None
                    question=plan.question
                    medizin=medizin or medical_request(question)
                    if self.memory is not None and user and (plan.remember or plan.forget):
                        changes=self.memory.store.apply(user,plan.remember,plan.forget)
                        if changes['gemerkt'] or changes['vergessen']:
                            memory_update=changes
                            memories=self.memory.store.list(user)
                            yield event('gedaechtnis',changes)
                    if explain_ids:
                        answer=None  # streamed below
                    elif plan.reply:
                        answer=AnswerResponse(status='direkt',antwort=plan.reply,quellen=[],aussagen=[],
                            modell=self.assistant.settings.openai_model)
                    elif plan.clarification:
                        answer=AnswerResponse(status='rueckfrage',antwort=plan.clarification,quellen=[],aussagen=[],
                            modell=self.assistant.settings.openai_model,
                            rueckfrage=Clarification(frage=plan.clarification,warum=plan.why,optionen=plan.options))
                        yield event('rueckfrage',answer.rueckfrage.model_dump())
                    else:
                        # Medical questions add no plan steps.
                        planbar=not medizin
                        yield event('status',{'phase':'suche','text':'Ich suche passende Originalquellen.'})
                        # Only what the person said (never sources or answers) names their carrier.
                        carrier=person_carrier(prompt.frage,[t['frage'] for t in history],
                                               [m['text'] for m in memories])
                        service=self.scoped_service()
                        if self.settings.agent_enabled:
                            gathered=await PublicAgent(self.assistant,service).gather(question,meter,
                                insurer=carrier.id if carrier else None,deadline=deadline-self.GATHER_LEFT*total)
                            hits=gathered.hits
                        else:
                            outcome=await service.execute('search_knowledge',{'query':question,'limit':5,**({'insurer':carrier.id} if carrier else {})})
                            if outcome.status!=200:
                                raise RetrievalFailure(outcome)
                            hits=evidence_from('search_knowledge',{},outcome.payload)
                        mark('suche')
                        yield event('status',{'phase':'belege','text':'Ich prüfe die Zitate.'})
                        # Quote validation first. Streaming explanation is a separate model call.
                        try:
                            async with asyncio.timeout_at(deadline-self.ANSWER_LEFT*total) as selection:
                                answer=await self.assistant.answer(question,hits,usage_meter=meter,
                                    medical_quotes=medizin,deadline=selection.when(),
                                    detailtiefe=plan.detail,betroffene_person=plan.person)
                        except TimeoutError:
                            # Stored like any answer, so the next turn keeps the context of this question.
                            answer=unknown('Die Prüfung der Belege hat zu lange gedauert. '
                                           'Bitte stellen Sie die Frage gleich noch einmal.')
                            answer.modell=self.assistant.settings.openai_model
                        mark('auswahl')
                if explain_ids:
                    async for name,data in self.explain_documents(request,principal,user,explain_ids,prompt,history,
                            memories,language,plan,meter,deadline):
                        if name=='answer':
                            answer=data
                        else:
                            yield event(name,data)
                    mark('dokument')
                if gathered is not None:
                    answer.modus,answer.ablauf,answer.abbruch=gathered.mode,gathered.steps,gathered.reason
                if medizin and answer.status=='nicht_belegt':
                    answer=self.direct(MEDICAL_REPLY)
                elif medizin and answer.status=='belegt':
                    # Only the verified quotes, no paraphrase (stream_explanation skips medical questions).
                    answer.wegweiser=MEDICAL_ROUTE
                elif beschwerden and answer.status=='nicht_belegt':
                    answer=self.direct(ROUTE)
                elif beschwerden and answer.status=='belegt':
                    answer.wegweiser=ROUTE
                elif answer.status=='nicht_belegt' and answer.antwort==unknown().antwort:
                    # Not a dead end: what the Lotse covers and how to go on. Other reasons
                    # (e.g. the time budget ran out) keep their own explanation.
                    answer.antwort=NOT_FOUND_REPLY
                # A quoted base amount (§ 5 BPGG, or a law amount adjusted every year) gets a fixed note, independent of the model.
                betragshinweis=base_amount_note(answer.quellen,answer.aussagen) if answer.status=='belegt' else None
                # A quote from a flattened table of places is no offer of one place (backend.tables).
                tabellenhinweis=table_note(answer.quellen,answer.aussagen) if answer.status=='belegt' else None
                # A rule of another carrier (e.g. ÖGK-Satzung for an SVS insured person) is never theirs.
                note=None if medizin else carrier_note(answer,carrier)
                if note:
                    answer.wegweiser=' '.join(filter(None,[answer.wegweiser,note]))
                # Fixed texts in the person's language; the verified quotes stay German originals.
                answer=localize_answer(answer,language)
                answer.sprache=language
                if teil and answer.status!='formular':
                    answer.wegweiser=' '.join(filter(None,[translate(MEDICAL_PART,language),answer.wegweiser]))
                if answer.status not in ('rueckfrage','formular','dokument'):
                    yield event('sources',{'antwort':answer.antwort,'quellen':[q.model_dump() for q in answer.quellen],
                        'aussagen':[a.model_dump() for a in answer.aussagen]})
                if answer.status=='belegt' and not medizin:
                    simple=prompt.leichte_sprache or bool(plan and plan.simple)
                    explanation=Explanation(text='',sprache=language,leichte_sprache=simple)
                    yield event('status',{'phase':'erklaerung','text':'KI-Erklärung – bitte mit den Originalquellen vergleichen.',
                        'hinweis':explanation.hinweis})
                    # The planner's standalone question carries answers to earlier clarifications.
                    try:
                        async with asyncio.timeout_at(deadline-self.FINISH_SECONDS):
                            async with aclosing(stream_explanation(self.assistant,question,answer,meter=meter,
                                    sprache=language,leichte_sprache=simple,nachricht=frage,
                                    ueber_person=[m['text'] for m in memories],aus_dokumenten=document_notes,
                                    detailtiefe=plan.detail if plan else 'normal',
                                    betroffene_person=plan.person if plan else '',
                                    betragshinweis=betragshinweis,tabellenhinweis=tabellenhinweis,ausgeschlossen=ctx['ausschluesse'],
                                    traeger=explanation_rule(carrier) if carrier or note else '',
                                    vorsorge=vorsorge.EXPLANATION_RULE if vorsorge.asked_before(history) else '')) as deltas:
                                async for delta in deltas:
                                    if not self.store.is_active(principal) or await request.is_disconnected():
                                        raise HTTPException(401,'Demo-Sitzung wurde beendet.')
                                    explanation.text+=delta
                                    yield event('explanation_delta',{'text':delta})
                    except TimeoutError:
                        # An unfinished paraphrase is discarded; the verified quotes remain the answer.
                        logging.getLogger(__name__).warning('Explanation exceeded the turn budget.')
                    else:
                        # No questions or offers in the explanation (the planner would not see them), and no
                        # offer of one place from a flattened table of places.
                        explanation.text=without_place_claims(without_questions(explanation.text),
                                                              answer.quellen,answer.aussagen)
                        if language!='de' and detect(explanation.text)=='de':
                            # The model ignored the language: label it honestly instead of claiming a translation.
                            explanation.sprache='de'
                        checked=with_table_note(with_base_amount_note(explanation.text,betragshinweis),tabellenhinweis)
                        if checked!=explanation.text:
                            yield event('explanation_delta',{'text':checked[len(explanation.text):]})
                            explanation.text=checked
                        answer.erklaerung=explanation
                    mark('erklaerung')
                if plan is not None and answer.status not in ('rueckfrage','dokument'):
                    answer.vorschlaege=plan.follow_ups
                if answer.status=='nicht_belegt' and not answer.vorschlaege:
                    answer.vorschlaege=list(SUGGESTIONS)
                revision=None
                # Leave FINISH_SECONDS of the turn budget for saving and sending the answer.
                left=deadline-loop.time()-self.FINISH_SECONDS
                if planbar and answer.status in ('belegt','nicht_belegt') and left>=self.REVISION_SECONDS:
                    yield event('status',{'phase':'plan','text':'Ich aktualisiere Ihren Plan.'})
                    try:
                        async with asyncio.timeout(min(left,15)):
                            revision=await self.revise(principal,frage,answer,meter,
                                gathered.lookups if gathered is not None else (),plan=steps_plan,language=language,
                                question=plan.question,intent=plan.intent,excluded=ctx['ausschluesse'])
                    except Exception:
                        # The plan is navigation; its failure never fails the answer.
                        logging.getLogger(__name__).warning('Plan revision failed.')
                    mark('plan')
                answer.gedaechtnis=memory_update
                answer.usage=meter.summary()
                if await request.is_disconnected():
                    return
                if not self.store.append(principal,prompt.frage,answer.model_dump()):
                    raise HTTPException(409,'Antwort konnte nicht im Demo-Verlauf gespeichert werden.')
                if revision is not None:
                    steps_plan=revision.plan
                if form_stage is not None and form_stage[0] is not None:
                    steps_plan=form_progress(steps_plan,form_stage[0],**form_stage[1])
                elif appointment is not None and appointment.stage is not None:
                    steps_plan=appointment_progress(steps_plan,appointment.stage,appointment.flow)
                elif (answer.status=='rueckfrage' and answer.rueckfrage is not None
                      and not vorsorge.is_family_question(answer.rueckfrage.frage)):
                    steps_plan=add_clarification(steps_plan,answer.rueckfrage.frage,plan.slot if plan is not None else '')
                if not urgent:
                    # Again after the revision: new template steps, a model downgrade or a failed revision.
                    steps_plan=apply_progress(steps_plan,prompt.frage)
                # Explicitly ruled-out benefits never stay open; the context travels with the plan.
                steps_plan=with_context(apply_exclusions(steps_plan,ctx['ausschluesse']),ctx)
                visible=lambda p:{k:v for k,v in p.items() if k!=CONTEXT}
                if steps_plan!=stored_plan and self.store.save_plan(principal,steps_plan) \
                        and visible(steps_plan)!=visible(stored_plan):
                    yield event('plan',with_artifacts(steps_plan,self.artifacts(principal)))
                status=answer.status
                yield event('result',answer.model_dump())
                yield event('done',{'ok':True})
        except RetrievalFailure as exc:
            yield event('error',{'code':exc.outcome.status,'message':exc.outcome.payload['error']['message']})
            yield event('done',{'ok':False})
        except HTTPException as exc:
            yield event('error',{'code':exc.status_code,'message':exc.detail})
            yield event('done',{'ok':False})
        except TimeoutError:
            yield event('error',{'code':504,'message':'Die Antwort hat das Zeitbudget überschritten.'})
            yield event('done',{'ok':False})
        except Exception:
            yield event('error',{'code':500,'message':'Die Demo-Antwort konnte nicht fertiggestellt werden.'})
            yield event('done',{'ok':False})
        finally:
            mark('ende')
            # Seconds since the turn started, per finished phase: where the turn budget went.
            logging.getLogger(__name__).info('Turn %s: %s, Modellaufrufe %s, Werkzeuge %s',status,timings,
                meter.summary().model_calls,len(gathered.steps) if gathered is not None else 0)
            if release is not None:
                release()
            else:
                self.busy.discard(principal)
            try:
                self.telemetry.record_usage(self.assistant.settings.openai_model,meter.summary(),status)
            except (sqlite3.Error,ValueError):
                # Telemetry never breaks a finished answer stream.
                logging.getLogger(__name__).warning('Anonymous usage telemetry is unavailable.')

    def register(self,app):
        @app.post('/api/v1/demo/session')
        async def start_demo(request:Request):
            self.available();self.origin(request)
            try:
                data=await request.json()
            except (ValueError,UnicodeError):
                data=None
            if not isinstance(data,dict) or set(data)!={'synthetic_only'} or data['synthetic_only'] is not True:
                raise HTTPException(400,'Demo erfordert die Bestätigung: nur fiktive Beispieldaten.')
            token=request.cookies.get(COOKIE,'')
            principal=self.store.resolve(token)
            if principal:
                csrf=self.store.rotate_csrf(token)
            else:
                now=time.monotonic()
                while self.creations and self.creations[0]<=now-60:
                    self.creations.popleft()
                if len(self.creations)>=30:
                    raise HTTPException(429,'Zu viele Demo-Starts. Bitte in einer Minute erneut versuchen.')
                self.creations.append(now)
                try:
                    token,csrf,principal=self.store.create()
                except ValueError:
                    raise HTTPException(429,'Die Demo ist ausgelastet. Bitte später erneut versuchen.') from None
            response=JSONResponse({'demo':True,'csrf_token':csrf,'hinweis':
                'Nur fiktive Beispieldaten. Verlauf maximal 30 Tage; Dokumente und PDF-Entwürfe maximal 24 Stunden.'},headers=HEADERS)
            response.set_cookie(COOKIE,token,max_age=30*86400,httponly=True,
                secure=self.settings.demo_cookie_secure,samesite='strict',path='/')
            return response

        @app.get('/api/v1/demo/session')
        async def demo_session(request:Request):
            self.principal(request,required=True)
            return JSONResponse({'demo':True,'csrf_token':self.store.rotate_csrf(request.cookies.get(COOKIE,''))},headers=HEADERS)

        @app.get('/api/v1/chat/history')
        async def chat_history(request:Request):
            principal=self.principal(request,required=True)
            return JSONResponse({'turns':self.store.history(principal)},headers=HEADERS)

        @app.get('/api/v1/chat/plan')
        async def chat_plan(request:Request):
            principal=self.principal(request,required=True)
            return JSONResponse(with_artifacts(self.current_plan(principal),self.artifacts(principal)),headers=HEADERS)

        @app.get('/api/v1/documents/sent')
        async def sent_documents(request:Request):
            # Demo submissions ("Gesendete Dokumente"), newest first; metadata only, nothing was transmitted.
            principal=self.principal(request,required=True)
            documents=[]
            for record in self.store.sent_documents(principal):
                draft=record.get('draft_id')
                if isinstance(draft,str) and re.fullmatch(r'd_[0-9a-f]{8,32}',draft):
                    record={**record,'pdf_url':f'/api/v1/drafts/{draft}/pdf'}
                documents.append(record)
            return JSONResponse({'documents':documents},headers=HEADERS)

        @app.delete('/api/v1/demo/session')
        async def clear_demo(request:Request):
            principal=self.principal(request,required=True,write=True)
            token=request.cookies.get(COOKIE,'')
            if isinstance(self.executor,LibraryRuntime):
                from starlette.concurrency import run_in_threadpool
                try:
                    await run_in_threadpool(self.executor.delete_session,principal,
                        revoke=lambda:self.store.revoke(token))
                except Exception:
                    # Keep an active session so the user can retry failed cleanup.
                    raise HTTPException(503,'Demo konnte nicht gelöscht werden. Bitte erneut versuchen.') from None
            else:
                self.store.revoke(token)
            response=JSONResponse({'deleted':True},headers=HEADERS)
            response.delete_cookie(COOKIE,path='/',secure=self.settings.demo_cookie_secure,
                httponly=True,samesite='strict')
            return response

        # Several chats in one browser session: history, plan and form flow belong to a chat;
        # uploaded documents and PDF drafts stay with the session (only DELETE demo/session clears them).
        @app.put('/api/v1/demo/chat')
        async def switch_chat(request:Request):
            principal=self.principal(request,required=True,write=True)
            try:
                data=await request.json()
            except (ValueError,UnicodeError):
                data=None
            chat=data.get('chat') if isinstance(data,dict) and set(data)=={'chat'} else None
            if principal in self.busy:
                raise HTTPException(409,'Eine Antwort läuft bereits. Bitte warten oder abbrechen.')
            if not self.store.switch_chat(principal,chat):
                raise HTTPException(400,'Ungültige Chat-Kennung.')
            return JSONResponse({'chat':chat},headers=HEADERS)

        @app.delete('/api/v1/demo/chat/{chat}')
        async def forget_chat(chat:str,request:Request):
            principal=self.principal(request,required=True,write=True)
            if principal in self.busy:
                raise HTTPException(409,'Eine Antwort läuft bereits. Bitte warten oder abbrechen.')
            if not self.store.forget_chat(principal,chat):
                raise HTTPException(400,'Ungültige Chat-Kennung.')
            return JSONResponse({'deleted':True},headers=HEADERS)

        @app.post('/api/v1/chat/stream',
            openapi_extra={'requestBody':{'required':True,'content':{'application/json':{'schema':QuestionRequest.model_json_schema()}}}},
            responses={200:{'content':{'text/event-stream':{'schema':{'type':'string'}}},'description':'SSE status/rueckfrage/sources/explanation_delta/plan/result/error/done'}})
        async def stream_chat(request:Request):
            principal=self.principal(request,required=True,write=True)
            user=None
            if self.memory is not None:
                from backend.memory import user_from
                user=user_from(request,required=False)
            try:
                prompt=QuestionRequest.model_validate(await request.json())
            except (ValueError,UnicodeError,ValidationError):
                raise HTTPException(400,'Ungültige Demo-Frage oder Sprache.') from None
            if principal in self.busy:
                raise HTTPException(409,'Eine Antwort läuft bereits. Bitte warten oder abbrechen.')
            self.busy.add(principal)
            released=False
            def release():
                nonlocal released
                if not released:
                    released=True
                    self.busy.discard(principal)
            # The turn's model calls queue by turn age and give up before its deadline.
            return DemoStreamResponse(within_turn(self.events(request,prompt,principal,release,user),
                    self.settings.agent_timeout_seconds),
                release=release,media_type='text/event-stream',
                headers={**HEADERS,'X-Accel-Buffering':'no'})
