"""SQLite persistence for Agent Incident Forensics.

Event-sourced: we store the raw fact-events and tool-call logs. The temporal
ledger (TrueAsOfLedger) is rebuilt by replaying events in time order whenever we
query or investigate, so the stored truth is always the immutable event log.
"""
from __future__ import annotations
import sqlite3
import json
import time
import secrets
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS workspaces(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  api_key TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  workspace_id INTEGER NOT NULL,
  time TEXT NOT NULL,
  entity TEXT NOT NULL,
  property TEXT NOT NULL,
  value TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'current',
  effective TEXT,
  source TEXT,
  ingested_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tool_calls(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  workspace_id INTEGER NOT NULL,
  payload TEXT NOT NULL,
  ingested_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS incidents(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  workspace_id INTEGER NOT NULL,
  created_at REAL NOT NULL,
  verdict TEXT NOT NULL,
  findings TEXT NOT NULL,
  blast INTEGER NOT NULL,
  human TEXT
);
CREATE INDEX IF NOT EXISTS ix_events_ws ON events(workspace_id, time);
CREATE INDEX IF NOT EXISTS ix_inc_ws ON incidents(workspace_id, created_at);
"""


class Store:
    def __init__(self, path: str = ":memory:"):
        self.cx = sqlite3.connect(path, check_same_thread=False)
        self.cx.row_factory = sqlite3.Row
        self.cx.executescript(_SCHEMA)
        self.cx.commit()

    # ---- workspaces ----
    def create_workspace(self, name: str, api_key: str | None = None) -> dict:
        key = api_key or "vmk_" + secrets.token_hex(16)
        cur = self.cx.execute("INSERT INTO workspaces(name, api_key) VALUES(?,?)", (name, key))
        self.cx.commit()
        return {"id": cur.lastrowid, "name": name, "api_key": key}

    def workspace_by_key(self, key: str) -> dict | None:
        row = self.cx.execute("SELECT * FROM workspaces WHERE api_key=?", (key,)).fetchone()
        return dict(row) if row else None

    # ---- events (facts) ----
    def add_event(self, ws: int, e: dict) -> dict:
        cur = self.cx.execute(
            "INSERT INTO events(workspace_id,time,entity,property,value,kind,effective,source,ingested_at)"
            " VALUES(?,?,?,?,?,?,?,?,?)",
            (ws, e["time"], e["entity"], e["property"], str(e["value"]),
             e.get("kind", "current"), e.get("effective"), e.get("source"), time.time()))
        self.cx.commit()
        return {"id": cur.lastrowid, **e}

    def list_events(self, ws: int) -> list[dict]:
        rows = self.cx.execute(
            "SELECT * FROM events WHERE workspace_id=? ORDER BY time, id", (ws,)).fetchall()
        return [dict(r) for r in rows]

    def reset(self, ws: int) -> None:
        self.cx.execute("DELETE FROM events WHERE workspace_id=?", (ws,))
        self.cx.execute("DELETE FROM tool_calls WHERE workspace_id=?", (ws,))
        self.cx.commit()

    # ---- tool calls ----
    def add_tool_calls(self, ws: int, calls: list[dict]) -> int:
        n = 0
        for c in calls:
            self.cx.execute("INSERT INTO tool_calls(workspace_id,payload,ingested_at) VALUES(?,?,?)",
                            (ws, json.dumps(c), time.time()))
            n += 1
        self.cx.commit()
        return n

    def list_tool_calls(self, ws: int) -> list[dict]:
        rows = self.cx.execute(
            "SELECT payload FROM tool_calls WHERE workspace_id=? ORDER BY id", (ws,)).fetchall()
        return [json.loads(r["payload"]) for r in rows]

    # ---- incidents ----
    def save_incident(self, ws: int, verdict: dict, findings: list, blast: int, human: str) -> dict:
        cur = self.cx.execute(
            "INSERT INTO incidents(workspace_id,created_at,verdict,findings,blast,human) VALUES(?,?,?,?,?,?)",
            (ws, time.time(), json.dumps(verdict), json.dumps(findings), blast, human))
        self.cx.commit()
        return self.get_incident(ws, cur.lastrowid)

    def list_incidents(self, ws: int) -> list[dict]:
        rows = self.cx.execute(
            "SELECT id,created_at,verdict,blast,human FROM incidents WHERE workspace_id=? ORDER BY created_at DESC",
            (ws,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["verdict"] = json.loads(d["verdict"])
            out.append(d)
        return out

    def get_incident(self, ws: int, inc_id: int) -> dict | None:
        r = self.cx.execute("SELECT * FROM incidents WHERE workspace_id=? AND id=?",
                            (ws, inc_id)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["verdict"] = json.loads(d["verdict"])
        d["findings"] = json.loads(d["findings"])
        return d
