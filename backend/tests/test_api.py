import importlib
from fastapi.testclient import TestClient


def fresh_client():
    # in-memory DB; fresh module state per test
    import app as appmod
    importlib.reload(appmod)
    client = TestClient(appmod.app)
    ws = client.post("/v1/workspaces", json={"name": "acme"}).json()
    return client, ws["api_key"]


def hdr(key):
    return {"X-API-Key": key}


def test_requires_api_key():
    client, _ = fresh_client()
    r = client.get("/v1/state", params={"entity": "x", "property": "y"})
    assert r.status_code == 401


def test_rejects_bad_key():
    client, _ = fresh_client()
    r = client.get("/v1/state", params={"entity": "x", "property": "y"}, headers=hdr("nope"))
    assert r.status_code == 403


def test_ingest_state_and_investigate():
    client, key = fresh_client()
    facts = [
        {"time": "2026-01-05", "entity": "customer_123", "property": "address", "value": "Dallas", "source": "crm"},
        {"time": "2026-02-10", "entity": "customer_123", "property": "address", "value": "Austin", "source": "crm"},
    ]
    r = client.post("/v1/facts/batch", json=facts, headers=hdr(key))
    assert r.status_code == 200 and len(r.json()) == 2

    # current state
    s = client.get("/v1/state", params={"entity": "customer_123", "property": "address"}, headers=hdr(key)).json()
    assert s["value"] == "Austin"

    # investigate a stale shipment
    inv = client.post("/v1/investigate", json={"tool_calls": [
        {"tool": "create_shipment", "time": "2026-04-02", "args": {"customer_id": "123", "ship_to": "Dallas"}}
    ]}, headers=hdr(key)).json()
    assert inv["verdict"]["root_cause"] == "stale"
    assert inv["verdict"]["valid_value"] == "Austin"
    assert inv["verdict"]["invalidated_at"] == "2026-02-10"
    assert inv["verdict"]["human"] == "The agent shipped to an old address."
    assert inv["incident_id"] is not None


def test_incident_persisted_and_listed():
    client, key = fresh_client()
    client.post("/v1/facts/batch", json=[
        {"time": "2026-01-05", "entity": "customer_1", "property": "address", "value": "Dallas"},
        {"time": "2026-02-10", "entity": "customer_1", "property": "address", "value": "Austin"},
    ], headers=hdr(key))
    inv = client.post("/v1/investigate", json={"tool_calls": [
        {"tool": "create_shipment", "time": "2026-04-02", "args": {"customer_id": "1", "ship_to": "Dallas"}}
    ]}, headers=hdr(key)).json()
    iid = inv["incident_id"]

    lst = client.get("/v1/incidents", headers=hdr(key)).json()
    assert any(i["id"] == iid for i in lst)
    one = client.get(f"/v1/incidents/{iid}", headers=hdr(key)).json()
    assert one["verdict"]["root_cause"] == "stale"
    assert len(one["findings"]) >= 1


def test_workspace_isolation():
    client, key_a = fresh_client()
    ws_b = client.post("/v1/workspaces", json={"name": "globex"}).json()
    key_b = ws_b["api_key"]
    # ingest into A only
    client.post("/v1/facts", json={"time": "2026-01-01", "entity": "c", "property": "tier", "value": "Gold"},
                headers=hdr(key_a))
    a = client.get("/v1/state", params={"entity": "c", "property": "tier"}, headers=hdr(key_a)).json()
    b = client.get("/v1/state", params={"entity": "c", "property": "tier"}, headers=hdr(key_b)).json()
    assert a["value"] == "Gold"
    assert b["value"] == "unknown"   # B sees nothing


def test_stored_tool_calls_used_when_body_omits_them():
    client, key = fresh_client()
    client.post("/v1/facts/batch", json=[
        {"time": "2026-01-05", "entity": "customer_2", "property": "address", "value": "Dallas"},
        {"time": "2026-02-10", "entity": "customer_2", "property": "address", "value": "Austin"},
    ], headers=hdr(key))
    client.post("/v1/tool-calls", json={"tool_calls": [
        {"tool": "create_shipment", "time": "2026-04-02", "args": {"customer_id": "2", "ship_to": "Dallas"}}
    ]}, headers=hdr(key))
    inv = client.post("/v1/investigate", json={}, headers=hdr(key)).json()
    assert inv["verdict"]["root_cause"] == "stale"
