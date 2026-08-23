# Agent Incident Forensics

**Find why your AI agent failed in production.**

When an AI agent fails, it usually isn't a reasoning bug — it acted on a fact that had
already changed. Agent Incident Forensics reconstructs what was true at the time, finds
the stale or conflicting fact the agent trusted, and generates a copyable incident report.

- **Product:** Agent Incident Forensics
- **Engine:** TrueAsOf — a zero-token temporal fact ledger
- No LLM call. No graph database. Just deterministic temporal logic.

## What's in here

```
.
├── backend/          FastAPI service + TrueAsOf engine + tests
│   ├── app.py        HTTP API (workspace-scoped)
│   ├── trueasof/       engine.py · store.py · importers.py
│   ├── tests/        15 tests (engine, API, importers)
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── index.html                    landing page
│   └── demo.html live demo (Local + Live API modes)
├── docs/
│   └── demo-video-script.md          2-minute demo shooting script
├── docker-compose.yml
└── LICENSE
```

## Quickstart

### With Docker (full stack)

```bash
docker compose up --build
```

- Landing: http://localhost:8090/
- Demo:    http://localhost:8090/demo.html
- API:     http://localhost:8000  (interactive docs at `/docs`)

In the demo, switch **Engine** to **Live API**, click **Connect**, then **Run investigation**.
The verdict, timeline, and findings come from the backend, and each run is persisted as an
incident. The demo also runs fully **Local (in-browser)** with no backend, and falls back to
local automatically if the API is unreachable.

### Without Docker

```bash
# backend
cd backend
pip install -r requirements.txt
VMDB=vm.db uvicorn app:app --port 8000      # omit VMDB for in-memory
pytest -q                                   # 15 tests

# frontend (separate shell)
cd frontend
python -m http.server 8090
```

## How it works

```
tool-call logs ─▶ State Extractor (rule-based) ─▶ actions
fact events ────▶ event log (SQLite) ──replay──▶ TrueAsOf ledger
                                                      │
                                       Change Detection + Incident Reasoning
                                                      │
                                            verdict + timeline + findings + report
```

The truth is an immutable **fact-event log**; the temporal ledger is rebuilt by replaying
events in time order. Root-cause priority is `entity > conflict > stale > unknown`. The
engine (`backend/trueasof/engine.py`) is pure and dependency-free, so the same inputs always
produce the same verdict — which is what you want when explaining a production failure.

## API (workspace-scoped via `X-API-Key`)

| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/workspaces` | Create a workspace, returns its API key |
| POST | `/v1/facts` · `/v1/facts/batch` | Ingest fact-events |
| POST | `/v1/tool-calls` | Ingest raw agent tool-call logs |
| POST | `/v1/investigate` | Run forensics → verdict + timeline + findings |
| GET  | `/v1/state` | Current valid value for an entity + property |
| GET  | `/v1/incidents` · `/v1/incidents/{id}` | List / fetch saved incidents |
| POST | `/v1/reset` | Clear a workspace's facts + tool calls (demo convenience) |

See `backend/README.md` for engine and persistence details.

## Status

| Area | State |
|---|---|
| Engine + API + persistence + tests | ✅ working (15 tests) |
| Frontend demo (Local + Live API + report export) | ✅ working |
| Landing page | ✅ |
| Auth / workspace | ⚠️ minimal (single API key per workspace; no OAuth/SSO) |
| CRM / Zendesk import | ⚠️ CSV mapper works; live pulls are stubs (need credentials) |
| Pricing / billing | ⛔ waitlist + book-demo CTAs only (no payment) |

### Known limitations
- Replaying the full event log per query is `O(n)` — fine for now; add snapshots at scale.
- CORS is open (`*`) for the demo; tighten `allow_origins` in `backend/app.py` for production.
- Landing waitlist/book-demo CTAs are `mailto:` placeholders — wire in a form/booking URL
  (see the `LINKS` block in `frontend/index.html`).

## License

MIT — see [LICENSE](./LICENSE). (Default choice; change it if you prefer another.)
