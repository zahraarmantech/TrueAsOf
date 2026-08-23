"""TrueAsOf — temporal correctness benchmark.

Runs a broad battery of real-world temporal scenarios against the engine and
checks every answer. Exit code 0 = all passed. Run: python benchmark.py
"""
from trueasof.engine import TrueAsOfLedger, infer_action, reason, human_line

PASS = 0
FAIL = 0
FAILURES = []


def build(events):
    """Replay events in time order (same as the API's event-sourced rebuild)."""
    vm = TrueAsOfLedger()
    for e in sorted(events, key=lambda x: x["time"]):
        kind = ("future:" + e["effective"]) if e.get("kind") == "scheduled" \
            else "implicit_negation" if e.get("kind") == "departed" else "explicit"
        vm.write(e["time"], e["entity"], e["property"], e["value"], kind, e.get("source"))
    return vm


def check(label, got, want):
    global PASS, FAIL
    if got == want:
        PASS += 1
    else:
        FAIL += 1
        FAILURES.append(f"{label}: got {got!r}, want {want!r}")


# ---------------------------------------------------------------------------
# 1. Long supersession chain — value at every interval
chain = [
    {"time": "2026-01-01", "entity": "c1", "property": "city", "value": "Dallas"},
    {"time": "2026-02-01", "entity": "c1", "property": "city", "value": "Austin"},
    {"time": "2026-03-01", "entity": "c1", "property": "city", "value": "Houston"},
    {"time": "2026-04-01", "entity": "c1", "property": "city", "value": "El Paso"},
]
vm = build(chain)
check("chain @2025-12-31 (before any)", vm.query("2025-12-31", "c1", "city"), "unknown")
check("chain @2026-01-15", vm.query("2026-01-15", "c1", "city"), "Dallas")
check("chain @2026-02-01 (boundary=new)", vm.query("2026-02-01", "c1", "city"), "Austin")
check("chain @2026-02-28", vm.query("2026-02-28", "c1", "city"), "Austin")
check("chain @2026-03-15", vm.query("2026-03-15", "c1", "city"), "Houston")
check("chain @2026-09-01 (latest)", vm.query("2026-09-01", "c1", "city"), "El Paso")
check("chain past_before Houston", vm.query("2026-09-01", "c1", "city", "past_before:Houston"), "Austin")

# 2. Out-of-order ingestion still resolves correctly (events sorted on replay)
oo = [
    {"time": "2026-03-01", "entity": "c2", "property": "tier", "value": "Gold"},
    {"time": "2026-01-01", "entity": "c2", "property": "tier", "value": "Bronze"},
    {"time": "2026-02-01", "entity": "c2", "property": "tier", "value": "Silver"},
]
vm = build(oo)
check("ooo @2026-01-15", vm.query("2026-01-15", "c2", "tier"), "Bronze")
check("ooo @2026-02-15", vm.query("2026-02-15", "c2", "tier"), "Silver")
check("ooo @2026-04-01", vm.query("2026-04-01", "c2", "tier"), "Gold")

# 3. Scheduled-future downgrade
sched = [
    {"time": "2026-01-01", "entity": "c3", "property": "plan", "value": "Enterprise"},
    {"time": "2026-03-01", "entity": "c3", "property": "plan", "value": "Free",
     "kind": "scheduled", "effective": "2026-05-01"},
]
vm = build(sched)
check("sched before effective", vm.query("2026-04-30", "c3", "plan"), "Enterprise")
check("sched on effective", vm.query("2026-05-01", "c3", "plan"), "Free")
check("sched after effective", vm.query("2026-06-01", "c3", "plan"), "Free")
p = reason(vm, [infer_action({"tool": "grant_feature", "time": "2026-05-10",
                              "args": {"customer_id": "3", "plan": "Enterprise"}})])["primary"]
# entity id mismatch (customer_3 vs c3) -> no ledger match -> unknown, not stale.
# so test invalidation on the real entity id instead:
vm2 = build([
    {"time": "2026-01-01", "entity": "customer_3", "property": "plan", "value": "Enterprise"},
    {"time": "2026-03-01", "entity": "customer_3", "property": "plan", "value": "Free",
     "kind": "scheduled", "effective": "2026-05-01"},
])
p = reason(vm2, [infer_action({"tool": "grant_feature", "time": "2026-05-10",
                               "args": {"customer_id": "3", "plan": "Enterprise"}})])["primary"]
check("sched stale kind", p["kind"], "stale")
check("sched invalidated_at", p["invalidated_at"], "2026-05-01")

# 4. Conflict: two sources, same day, different value
conf = [
    {"time": "2026-02-01", "entity": "t1", "property": "assignee", "value": "Alice", "source": "a"},
    {"time": "2026-02-01", "entity": "t1", "property": "assignee", "value": "Bob", "source": "b"},
]
vm = build(conf)
check("conflict current", vm.query("2026-02-05", "t1", "assignee"), "conflict")

# 5. Departed / negation -> unknown
dep = [
    {"time": "2026-01-01", "entity": "c4", "property": "manager", "value": "Sara"},
    {"time": "2026-02-01", "entity": "c4", "property": "manager", "value": "x", "kind": "departed"},
]
vm = build(dep)
check("before departure", vm.query("2026-01-10", "c4", "manager"), "Sara")
check("after departure", vm.query("2026-03-01", "c4", "manager"), "unknown")

# 6. Entity isolation
iso = [
    {"time": "2026-01-01", "entity": "c5", "property": "city", "value": "Rome"},
    {"time": "2026-01-01", "entity": "c6", "property": "city", "value": "Paris"},
]
vm = build(iso)
check("iso c5", vm.query("2026-02-01", "c5", "city"), "Rome")
check("iso c6", vm.query("2026-02-01", "c6", "city"), "Paris")
check("iso c7 (none)", vm.query("2026-02-01", "c7", "city"), "unknown")

# 7. Flagship stale-address incident + human line
flag = [
    {"time": "2026-01-05", "entity": "customer_123", "property": "address", "value": "Dallas"},
    {"time": "2026-02-10", "entity": "customer_123", "property": "address", "value": "Austin"},
]
vm = build(flag)
r = reason(vm, [infer_action({"tool": "create_shipment", "time": "2026-04-02",
                             "args": {"customer_id": "123", "ship_to": "Dallas"}})])
check("flagship kind", r["primary"]["kind"], "stale")
check("flagship valid", r["primary"]["valid"], "Austin")
check("flagship invalidated", r["primary"]["invalidated_at"], "2026-02-10")
check("flagship human", human_line(r["primary"]), "The agent shipped to an old address.")

# 8. Entity-state priority: stale address AND closed account -> entity wins
mixed = [
    {"time": "2026-01-05", "entity": "customer_9", "property": "address", "value": "Dallas"},
    {"time": "2026-02-10", "entity": "customer_9", "property": "address", "value": "Austin"},
    {"time": "2026-03-01", "entity": "customer_9", "property": "status", "value": "Closed"},
]
vm = build(mixed)
r = reason(vm, [infer_action({"tool": "create_shipment", "time": "2026-04-02",
                             "args": {"customer_id": "9", "ship_to": "Dallas"}})])
check("priority entity>stale", r["primary"]["kind"], "entity")

# 9. No fault when agent uses current value
ok = [
    {"time": "2026-01-01", "entity": "customer_5", "property": "tier", "value": "Gold"},
    {"time": "2026-02-20", "entity": "customer_5", "property": "tier", "value": "Platinum"},
]
vm = build(ok)
r = reason(vm, [infer_action({"tool": "apply_discount", "time": "2026-03-01",
                             "args": {"customer_id": "5", "tier": "Platinum"}})])
check("no-fault primary", r["primary"], None)

# 10. Blast radius = distinct faulty actions
vm = build(flag)
acts = [infer_action({"tool": "ship_a", "time": "2026-03-01", "args": {"customer_id": "123", "ship_to": "Dallas"}}),
        infer_action({"tool": "ship_b", "time": "2026-03-02", "args": {"customer_id": "123", "ship_to": "Dallas"}}),
        infer_action({"tool": "ship_c", "time": "2026-03-03", "args": {"customer_id": "123", "ship_to": "Austin"}})]
r = reason(vm, acts)
check("blast radius = 2", r["blast"], 2)

# 11. Determinism: identical inputs -> identical verdict twice
r1 = reason(build(flag), [infer_action({"tool": "create_shipment", "time": "2026-04-02", "args": {"customer_id": "123", "ship_to": "Dallas"}})])
r2 = reason(build(flag), [infer_action({"tool": "create_shipment", "time": "2026-04-02", "args": {"customer_id": "123", "ship_to": "Dallas"}})])
check("determinism", (r1["primary"]["kind"], r1["primary"]["valid"], r1["blast"]),
      (r2["primary"]["kind"], r2["primary"]["valid"], r2["blast"]))

# ---------------------------------------------------------------------------
print(f"\nTrueAsOf temporal benchmark: {PASS} passed, {FAIL} failed  (total {PASS + FAIL})")
if FAILURES:
    print("\nFAILURES:")
    for f in FAILURES:
        print("  -", f)
    raise SystemExit(1)
print("ALL PASSED ✓")
