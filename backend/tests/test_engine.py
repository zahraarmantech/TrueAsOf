from trueasof.engine import TrueAsOfLedger, infer_action, reason, human_line


def build(events):
    vm = TrueAsOfLedger()
    for e in sorted(events, key=lambda x: x["time"]):
        kind = ("future:" + e["effective"]) if e.get("kind") == "scheduled" \
            else "implicit_negation" if e.get("kind") == "departed" else "explicit"
        vm.write(e["time"], e["entity"], e["property"], e["value"], kind, e.get("source"))
    return vm


def primary_of(events, calls):
    vm = build(events)
    return reason(vm, [infer_action(c) for c in calls])["primary"]


def test_stale_address():
    p = primary_of(
        [{"time": "2026-01-05", "entity": "customer_123", "property": "address", "value": "Dallas"},
         {"time": "2026-02-10", "entity": "customer_123", "property": "address", "value": "Austin"}],
        [{"tool": "create_shipment", "time": "2026-04-02", "args": {"customer_id": "123", "ship_to": "Dallas"}}])
    assert p["kind"] == "stale"
    assert p["valid"] == "Austin"
    assert p["used"] == "Dallas"
    assert p["invalidated_at"] == "2026-02-10"
    assert human_line(p) == "The agent shipped to an old address."


def test_scheduled_future_invalidated_at():
    events = [{"time": "2026-01-01", "entity": "customer_77", "property": "plan", "value": "Enterprise"},
              {"time": "2026-03-01", "entity": "customer_77", "property": "plan", "value": "Free",
               "kind": "scheduled", "effective": "2026-05-01"}]
    vm = build(events)
    assert vm.query("2026-04-15", "customer_77", "plan") == "Enterprise"   # before effective
    assert vm.query("2026-05-10", "customer_77", "plan") == "Free"         # after effective
    p = reason(vm, [infer_action(
        {"tool": "grant_feature", "time": "2026-05-10", "args": {"customer_id": "77", "plan": "Enterprise"}})])["primary"]
    assert p["kind"] == "stale"
    assert p["invalidated_at"] == "2026-05-01"   # the future-invalidation patch


def test_conflict():
    p = primary_of(
        [{"time": "2026-02-01", "entity": "ticket_88", "property": "assignee", "value": "Alice"},
         {"time": "2026-02-01", "entity": "ticket_88", "property": "assignee", "value": "Bob"}],
        [{"tool": "route_escalation", "time": "2026-02-05", "args": {"ticket_id": "88", "assignee": "Alice"}}])
    assert p["kind"] == "conflict"


def test_closed_account():
    p = primary_of(
        [{"time": "2026-01-05", "entity": "customer_91", "property": "address", "value": "Austin"},
         {"time": "2026-03-15", "entity": "customer_91", "property": "status", "value": "Closed"}],
        [{"tool": "create_shipment", "time": "2026-04-02", "args": {"customer_id": "91", "ship_to": "Austin"}}])
    assert p["kind"] == "entity"
    assert p["valid"] == "Closed"


def test_no_fault():
    p = primary_of(
        [{"time": "2026-01-05", "entity": "customer_55", "property": "tier", "value": "Gold"},
         {"time": "2026-02-20", "entity": "customer_55", "property": "tier", "value": "Platinum"}],
        [{"tool": "apply_discount", "time": "2026-03-01", "args": {"customer_id": "55", "tier": "Platinum"}}])
    assert p is None


def test_entity_priority_over_stale():
    # stale address AND closed account in the same incident -> entity wins
    p = primary_of(
        [{"time": "2026-01-05", "entity": "customer_9", "property": "address", "value": "Dallas"},
         {"time": "2026-02-10", "entity": "customer_9", "property": "address", "value": "Austin"},
         {"time": "2026-03-01", "entity": "customer_9", "property": "status", "value": "Closed"}],
        [{"tool": "create_shipment", "time": "2026-04-02", "args": {"customer_id": "9", "ship_to": "Dallas"}}])
    assert p["kind"] == "entity"


def test_blast_radius_counts_distinct_actions():
    vm = build([{"time": "2026-01-05", "entity": "customer_1", "property": "address", "value": "Dallas"},
                {"time": "2026-02-10", "entity": "customer_1", "property": "address", "value": "Austin"}])
    calls = [{"tool": "ship_a", "time": "2026-03-01", "args": {"customer_id": "1", "ship_to": "Dallas"}},
             {"tool": "ship_b", "time": "2026-03-02", "args": {"customer_id": "1", "ship_to": "Dallas"}}]
    res = reason(vm, [infer_action(c) for c in calls])
    assert res["blast"] == 2
