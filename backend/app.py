"""Agent Incident Forensics — HTTP API.

Run:  uvicorn app:app --reload
Auth: send header  X-API-Key: <workspace key>

Endpoints (all scoped to the calling workspace):
  POST /v1/facts                ingest a fact-event (entity/property/value/time[/kind/effective/source])
  POST /v1/facts/batch          ingest many facts
  POST /v1/tool-calls           ingest raw agent tool-call logs (stored for later investigation)
  POST /v1/investigate          run forensics; body may pass tool_calls, else uses stored ones
  GET  /v1/state                current valid value for entity+property (optional ?at=)
  GET  /v1/incidents            list saved incidents
  GET  /v1/incidents/{id}       fetch one incident
  POST /v1/workspaces           create a workspace (returns its API key)  [bootstrap/admin]
"""
from __future__ import annotations
import os
from typing import Any
from fastapi import FastAPI, Header, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from trueasof.engine import (TrueAsOfLedger, infer_action, reason, change_history,
                           display_status, human_line)
from trueasof.store import Store

app = FastAPI(title="Agent Incident Forensics", version="0.1.0")
# Open CORS for the in-browser demo. Tighten allow_origins for production.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])
store = Store(os.environ.get("VMDB", ":memory:"))


# ---------- auth / workspace scoping ----------
def workspace(x_api_key: str | None = Header(default=None)) -> dict:
    if not x_api_key:
        raise HTTPException(401, "Missing X-API-Key header")
    ws = store.workspace_by_key(x_api_key)
    if not ws:
        raise HTTPException(403, "Invalid API key")
    return ws


# ---------- request models ----------
class FactIn(BaseModel):
    time: str
    entity: str
    property: str
    value: Any
    kind: str = "current"               # current | scheduled | departed
    effective: str | None = None         # required when kind == scheduled
    source: str | None = None


class ToolCallsIn(BaseModel):
    tool_calls: list[dict]


class InvestigateIn(BaseModel):
    tool_calls: list[dict] | None = None  # if omitted, uses stored tool calls
    save: bool = True


class WorkspaceIn(BaseModel):
    name: str
    api_key: str | None = None


# ---------- core: rebuild the ledger from the event log ----------
def vm_from_events(events: list[dict]) -> TrueAsOfLedger:
    vm = TrueAsOfLedger()
    for e in sorted(events, key=lambda x: (x["time"], x["id"])):
        kind = e.get("kind", "current")
        if kind == "scheduled":
            wk = "future:" + (e.get("effective") or e["time"])
        elif kind == "departed":
            wk = "implicit_negation"
        else:
            wk = "explicit"
        vm.write(e["time"], e["entity"], e["property"], e["value"], wk, e.get("source"))
    return vm


def _clean_finding(f: dict) -> dict:
    """Strip the internal action object down to a serializable summary."""
    out = {k: v for k, v in f.items() if k != "action"}
    out["action"] = {"type": f["action"]["type"], "at": f["action"]["at"],
                     "entity": f["action"]["entity"]}
    return out


# ---------- endpoints ----------
@app.post("/v1/reset")
def reset(ws: dict = Depends(workspace)):
    """Clear this workspace's facts and tool-call logs (keeps saved incidents).
    Convenience for demos so repeated runs don't accumulate duplicate facts."""
    store.reset(ws["id"])
    return {"reset": True}


@app.post("/v1/workspaces")
def create_workspace(body: WorkspaceIn):
    return store.create_workspace(body.name, body.api_key)


@app.post("/v1/facts")
def add_fact(body: FactIn, ws: dict = Depends(workspace)):
    if body.kind == "scheduled" and not body.effective:
        raise HTTPException(422, "scheduled facts require an 'effective' date")
    return store.add_event(ws["id"], body.model_dump())


@app.post("/v1/facts/batch")
def add_facts(body: list[FactIn], ws: dict = Depends(workspace)):
    return [store.add_event(ws["id"], f.model_dump()) for f in body]


@app.post("/v1/tool-calls")
def ingest_tool_calls(body: ToolCallsIn, ws: dict = Depends(workspace)):
    n = store.add_tool_calls(ws["id"], body.tool_calls)
    return {"ingested": n}


@app.get("/v1/state")
def state(entity: str, property: str, at: str = "9999-12-31", ws: dict = Depends(workspace)):
    vm = vm_from_events(store.list_events(ws["id"]))
    return {"entity": entity, "property": property, "at": at,
            "value": vm.query(at, entity, property, "current")}


@app.post("/v1/investigate")
def investigate(body: InvestigateIn, ws: dict = Depends(workspace)):
    events = store.list_events(ws["id"])
    vm = vm_from_events(events)
    raw = body.tool_calls if body.tool_calls is not None else store.list_tool_calls(ws["id"])
    if not raw:
        raise HTTPException(422, "No tool calls to investigate (pass tool_calls or ingest them first)")
    actions = [infer_action(tc) for tc in raw]
    res = reason(vm, actions)
    primary, findings, blast = res["primary"], res["findings"], res["blast"]
    incident_time = max((a["at"] for a in actions), default="0000-00-00")

    verdict = {
        "root_cause": (primary["kind"] if primary else "none"),
        "human": human_line(primary),
        "property": primary.get("property") if primary else None,
        "used_value": primary.get("used") if primary else None,
        "valid_value": primary.get("valid") if primary else None,
        "invalidated_at": (primary or {}).get("invalidated_at"),
        "blast_radius": blast,
    }
    timeline = [{
        "time": f["effective"], "entity": f["entity"], "property": f["property"],
        "value": f["value"], "status": display_status(f, incident_time),
        "valid_to": f["valid_to"], "source": f["source"],
    } for f in change_history(vm)]

    clean = [_clean_finding(f) for f in findings]
    saved = None
    if body.save:
        saved = store.save_incident(ws["id"], verdict, clean, blast, verdict["human"])
    return {"verdict": verdict, "timeline": timeline, "findings": clean,
            "incident_id": (saved["id"] if saved else None)}


@app.get("/v1/incidents")
def list_incidents(ws: dict = Depends(workspace)):
    return store.list_incidents(ws["id"])


@app.get("/v1/incidents/{inc_id}")
def get_incident(inc_id: int, ws: dict = Depends(workspace)):
    inc = store.get_incident(ws["id"], inc_id)
    if not inc:
        raise HTTPException(404, "Incident not found")
    return inc
