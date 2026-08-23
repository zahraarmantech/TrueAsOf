# Agent Incident Forensics — Backend (MVP slice)

Turns the demo into a real service: a temporal fact ledger (**TrueAsOfLedger**) behind an
HTTP API, with per-workspace persistence. Deterministic — no LLM, no graph DB.

## Run

```bash
pip install -r requirements.txt
VMDB=vm.db uvicorn app:app --reload        # omit VMDB for an in-memory DB
pytest -q                                  # 15 tests
```

Auth: every request sends `X-API-Key: <workspace key>`. Create a workspace first:

```bash
curl -X POST localhost:8000/v1/workspaces -d '{"name":"acme"}' -H 'content-type: application/json'
```

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/workspaces` | Create a workspace, returns its API key (bootstrap/admin) |
| POST | `/v1/facts` · `/v1/facts/batch` | Ingest fact-events (entity/property/value/time[/kind/effective/source]) |
| POST | `/v1/tool-calls` | Ingest raw agent tool-call logs for later investigation |
| POST | `/v1/investigate` | Run forensics; pass `tool_calls` or use stored ones; returns verdict + timeline + findings |
| GET  | `/v1/state` | Current valid value for `entity` + `property` (optional `at`) |
| GET  | `/v1/incidents` · `/v1/incidents/{id}` | List / fetch saved incidents |

`kind` on a fact is `current` (default), `scheduled` (requires `effective`), or `departed`.
Conflicts are detected automatically when two facts share time + entity + property with
different values.

## Architecture

```
tool-call logs ──▶ State Extractor (rule-based) ──▶ actions
fact events ─────▶ event log (SQLite) ──replay──▶ TrueAsOfLedger ledger
                                                       │
                                          Change Detection + Incident Reasoning
                                                       │
                                                  verdict + timeline + findings
```

**Event-sourced**: the immutable truth is the fact-event log; the ledger is rebuilt by
replaying events in time order. The engine (`trueasof/engine.py`) is the validated port of
the demo logic, including the scheduled-future invalidation fix and the incident
priority order `entity > conflict > stale > unknown`.

## Files

- `trueasof/engine.py` — TrueAsOfLedger + extractor + reasoning (pure, dependency-free)
- `trueasof/store.py` — SQLite persistence (workspaces, events, tool calls, incidents)
- `trueasof/importers.py` — CSV/row → fact mapper (real); CRM/Zendesk adapters (stubs)
- `app.py` — FastAPI HTTP layer
- `tests/` — engine, API, importer tests

## Roadmap status (vs. the 8 steps)

| # | Item | Status |
|---|---|---|
| 1 | Real backend | ✅ done |
| 2 | Persistence | ✅ SQLite, event-sourced |
| 3 | Ingest tool-call logs | ✅ endpoint + storage |
| 7 | Tests | ✅ 15 passing |
| 4 | Auth / workspace | ⚠️ minimal: API-key + workspace scoping. Real user mgmt / OAuth needs your infra |
| 5 | CRM / Zendesk import | ⚠️ CSV mapper works; live pulls are stubbed — need credentials for your tenant |
| 6 | Connect real agent logs | ⚠️ via `/v1/tool-calls` if logs are structured JSON; free-text needs a parser (deferred) |
| 8 | Pricing / landing | ⛔ not started (separate track) |

## Known limitations (honest)

- Replaying the full event log per query is O(n); fine for MVP, revisit with snapshots at scale.
- API-key auth is a single shared secret per workspace — no rotation/scopes yet.
- The fault thread / stale-fact link in the UI is currently tied to a stale primary cause;
  conflict/entity incidents don't draw it (engine still reports them fully).
