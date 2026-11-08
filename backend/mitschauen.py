"""Begleiter-Modus („Mitschauen“): Weiterleitung zwischen Gastgeber und mitschauender Person.

Der Server leitet nur weiter. Beide Browser verschlüsseln jeden Frame selbst (AES-GCM); der Schlüssel steht im
#-Teil der Mitschau-Adresse und erreicht den Server nie. Hier liegt nur Geheimtext im Arbeitsspeicher,
nichts wird gespeichert oder protokolliert.

Protokoll (ein Raum je Code, solange der Gastgeber verbunden ist):
  Gastgeber -> Server  binär  [Platz][Daten]      Daten gehen an die mitschauende Person auf diesem Platz
  Gastgeber -> Server  Text   {"zu": Platz}       diese Person trennen
  Server -> Gastgeber  binär  [Platz][Daten]      Daten von der Person auf diesem Platz
  Server -> Gastgeber  Text   {"weg": Platz}      diese Person ist gegangen
  Zuschauer <-> Server binär  [Daten]
Gibt es zum Code keinen Gastgeber, wird die Zuschauer-Verbindung vor dem Aufbau abgelehnt.
"""
import asyncio
import json
import re
import time

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect

CODE=re.compile(r'^[ABCDEFGHJKLMNPQRSTUVWXYZ23456789]{8}$')
MAX_RAEUME=200
MAX_ZUSCHAUER=3  # eine Person schaut zu; Platz für ein Neuladen, bevor die alte Verbindung als weg gilt
MAX_VOM_ZUSCHAUER=16*1024  # Zeiger und Steuerzeichen sind winzig
MAX_VOM_GASTGEBER=1024*1024+64  # Browser teilen größere Frames in Stücke von höchstens 1 MiB
MAX_DAUER_S=3*60*60


class Teilnehmer:
    def __init__(self,ws:WebSocket):
        self.ws=ws
        self.sperre=asyncio.Lock()

    async def senden(self,daten):
        async with self.sperre:
            if isinstance(daten,bytes):
                await self.ws.send_bytes(daten)
            else:
                await self.ws.send_text(daten)

    async def schliessen(self,code=1000):
        try:
            await self.ws.close(code)
        except Exception:
            pass


class Raum:
    def __init__(self,gastgeber):
        self.gastgeber=gastgeber
        self.zuschauer={}
        self.naechster=0
        self.ende=time.monotonic()+MAX_DAUER_S

    def freier_platz(self):
        for _ in range(255):
            self.naechster=self.naechster%255+1
            if self.naechster not in self.zuschauer:
                return self.naechster
        return None


class Mitschauen:
    def __init__(self):
        self.raeume={}

    async def gastgeber(self,ws:WebSocket,code:str):
        if not CODE.match(code) or (code not in self.raeume and len(self.raeume)>=MAX_RAEUME):
            await ws.close(4400)
            return
        await ws.accept()
        alt=self.raeume.get(code)
        ich=Teilnehmer(ws)
        raum=Raum(ich)
        self.raeume[code]=raum
        if alt:  # derselbe Gastgeber nach einem Verbindungsabbruch: alter Raum endet
            await alt.gastgeber.schliessen(4409)
            for z in list(alt.zuschauer.values()):
                await z.schliessen(4410)
        try:
            while True:
                rest=raum.ende-time.monotonic()
                if rest<=0:
                    break
                nachricht=await asyncio.wait_for(ws.receive(),rest)
                if nachricht['type']=='websocket.disconnect':
                    break
                daten=nachricht.get('bytes')
                if daten is not None:
                    if len(daten)<2 or len(daten)>MAX_VOM_GASTGEBER:
                        break
                    ziel=raum.zuschauer.get(daten[0])
                    if ziel:
                        try:
                            await ziel.senden(daten[1:])
                        except Exception:
                            pass
                    continue
                text=nachricht.get('text') or ''
                if len(text)>100:
                    break
                try:
                    platz=json.loads(text).get('zu')
                except (ValueError,AttributeError):
                    break
                ziel=raum.zuschauer.get(platz) if isinstance(platz,int) else None
                if ziel:
                    await ziel.schliessen(4403)
        except (WebSocketDisconnect,asyncio.TimeoutError,RuntimeError):
            pass
        finally:
            if self.raeume.get(code) is raum:
                del self.raeume[code]
                for z in list(raum.zuschauer.values()):
                    await z.schliessen(4410)
            await ich.schliessen()

    async def zuschauer(self,ws:WebSocket,code:str):
        raum=self.raeume.get(code) if CODE.match(code) else None
        if raum is None or len(raum.zuschauer)>=MAX_ZUSCHAUER:
            await ws.close(4404)
            return
        platz=raum.freier_platz()
        if platz is None:
            await ws.close(4404)
            return
        await ws.accept()
        ich=Teilnehmer(ws)
        raum.zuschauer[platz]=ich
        try:
            while self.raeume.get(code) is raum:
                nachricht=await ws.receive()
                if nachricht['type']=='websocket.disconnect':
                    break
                daten=nachricht.get('bytes')
                if daten is None or not daten or len(daten)>MAX_VOM_ZUSCHAUER:
                    break
                await raum.gastgeber.senden(bytes([platz])+daten)
        except (WebSocketDisconnect,RuntimeError):
            pass
        except Exception:
            pass
        finally:
            if raum.zuschauer.get(platz) is ich:
                del raum.zuschauer[platz]
                if self.raeume.get(code) is raum:
                    try:
                        await raum.gastgeber.senden(json.dumps({'weg':platz}))
                    except Exception:
                        pass
            await ich.schliessen()


def einhaengen(app):
    dienst=Mitschauen()
    app.state.mitschauen=dienst

    @app.websocket('/api/v1/mitschauen/{code}/gastgeber')
    async def mitschauen_gastgeber(ws:WebSocket,code:str):
        await dienst.gastgeber(ws,code)

    @app.websocket('/api/v1/mitschauen/{code}/zuschauer')
    async def mitschauen_zuschauer(ws:WebSocket,code:str):
        await dienst.zuschauer(ws,code)

    @app.websocket('/api/v1/mitschauen/diagnose')
    async def mitschauen_diagnose(ws:WebSocket):
        """Diagnostics: proves that the WebSocket path (proxy, nginx block, backend) is reachable. No data, no code."""
        await ws.accept()
        await ws.send_text(json.dumps({'diagnose':'ok','raeume':len(dienst.raeume)}))
        await ws.close(1000)
