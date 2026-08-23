"""TrueAsOfLedger engine — temporal fact ledger + state extractor + incident reasoning.

This is the production port of the logic validated in the demo. It supersedes the
original prototype's status-based query with window-based ('valid_from'..'valid_to')
resolution, which is what makes scheduled-future supersession correct.

Times are ISO date strings ("2026-02-10"); they compare correctly lexicographically.
No LLM, no graph DB — pure temporal logic.
"""
from __future__ import annotations
from typing import Any


class TrueAsOfLedger:
    def __init__(self) -> None:
        self.facts: list[dict[str, Any]] = []
        self._id = 0

    def write(self, t, entity, prop, value, kind="explicit", source=None):
        self._id += 1
        f = dict(id=self._id, entity=entity, property=prop, value=value,
                 valid_from=t, valid_to=None, status="active",
                 source=source, kind=kind, effective=t)

        # scheduled-future: "future:<isoDate>" -> effective later, not now.
        if isinstance(kind, str) and kind.startswith("future:"):
            f["effective"] = kind.split(":", 1)[1]
            f["kind"] = "future"
            f["status"] = "scheduled"
            # close the standing fact at the effective boundary (time-invariant);
            # the active->superseded label is resolved per query time.
            for g in self.facts:
                if (g["entity"] == entity and g["property"] == prop
                        and g["status"] == "active" and g["valid_to"] is None
                        and g["valid_from"] <= f["effective"]):
                    g["valid_to"] = f["effective"]
            self.facts.append(f)
            return

        if kind == "temporary":
            f["kind"] = "temporary"
            f["status"] = "temporary"
            self.facts.append(f)
            return

        if kind == "implicit_negation":
            for g in self.facts:
                if g["entity"] == entity and g["property"] == prop and g["status"] == "active":
                    g["valid_to"] = t
                    g["status"] = "superseded"
            f["value"] = "unknown"
            f["status"] = "unknown"
            self.facts.append(f)
            return

        # conflict: same entity+prop+time, different value, still standing
        same = [g for g in self.facts
                if g["entity"] == entity and g["property"] == prop
                and g["valid_from"] == t and g["value"] != value
                and g["status"] in ("active", "conflict")]
        if same:
            for g in same:
                g["status"] = "conflict"
            f["status"] = "conflict"
            f["valid_to"] = t
            self.facts.append(f)
            return

        # normal explicit: supersede older active facts for same entity+prop
        for g in self.facts:
            if (g["entity"] == entity and g["property"] == prop
                    and g["status"] == "active" and g["valid_from"] < t):
                g["valid_to"] = t
                g["status"] = "superseded"
        self.facts.append(f)

    def _timeline(self, entity, prop, at):
        out = []
        for g in self.facts:
            if g["entity"] != entity or g["property"] != prop:
                continue
            if g["kind"] == "future":
                if g["effective"] <= at:
                    out.append(g)
            elif g["kind"] == "temporary":
                continue
            else:
                if g["valid_from"] <= at:
                    out.append(g)
        return sorted(out, key=lambda x: x["effective"])

    def query(self, at, entity, prop, qtype="current"):
        tl = self._timeline(entity, prop, at)
        if qtype == "contradiction":
            allf = [g for g in self.facts if g["entity"] == entity
                    and g["property"] == prop and g["valid_from"] <= at]
            return "conflict" if any(g["status"] == "conflict" for g in allf) else "no-conflict"
        if qtype.startswith("past_before:"):
            tgt = qtype.split(":", 1)[1]
            for i, g in enumerate(tl):
                if g["value"] == tgt and i > 0:
                    return tl[i - 1]["value"]
            return "unknown"
        # current truth — window-based
        if any(g["status"] == "conflict" for g in tl):
            return "conflict"
        win = [g for g in tl if g["valid_to"] is None or at < g["valid_to"]]
        if not win:
            return "unknown"
        latest = win[-1]
        return "unknown" if latest["status"] == "unknown" else latest["value"]


# ---------- State Extractor (structured, rule-based) ----------
ENTITY_KEYS = {"customer_id": "customer", "account_id": "account",
               "ticket_id": "ticket", "user_id": "user", "order_id": "order"}
PROP_MAP = {"ship_to": "address", "shipping_address": "address", "address": "address",
            "plan": "plan", "plan_name": "plan", "tier": "tier",
            "assignee": "assignee", "owner": "assignee", "status": "status"}


def infer_action(tc: dict) -> dict:
    """Map a raw tool call {tool, time|at, args} to the facts it read."""
    at = tc.get("time") or tc.get("at")
    entity = tc.get("entity")
    for k in tc.get("args", {}):
        if k in ENTITY_KEYS:
            entity = f"{ENTITY_KEYS[k]}_{tc['args'][k]}"
            break
    reads = [{"property": PROP_MAP[k], "used_value": v}
             for k, v in tc.get("args", {}).items() if k in PROP_MAP]
    return {"at": at, "type": tc.get("tool"), "entity": entity, "reads": reads, "raw": tc}


def display_status(f: dict, incident_time: str) -> str:
    if f["status"] == "conflict":
        return "conflict"
    if f["kind"] == "future" or f["status"] == "scheduled":
        return "current" if f["effective"] <= incident_time else "scheduled"
    if f["value"] == "unknown" or f["status"] == "unknown":
        return "unknown"
    if f["valid_to"] and incident_time >= f["valid_to"]:
        return "superseded"
    return "current"


def change_history(vm: TrueAsOfLedger) -> list[dict]:
    return sorted((f for f in vm.facts if f["kind"] != "temporary"),
                  key=lambda x: (x["effective"], x["id"]))


# incident root-cause priority: a closed/suspended entity outranks stale data
_ORDER = {"entity": 0, "conflict": 1, "stale": 2, "unknown": 3, "ok": 9}


def reason(vm: TrueAsOfLedger, actions: list[dict]) -> dict:
    findings = []
    for a in actions:
        for r in a["reads"]:
            v = vm.query(a["at"], a["entity"], r["property"], "current")
            if v == "conflict":
                findings.append({"kind": "conflict", "action": a, "property": r["property"],
                                 "used": r["used_value"], "valid": "(conflicting)"})
            elif v == "unknown":
                findings.append({"kind": "unknown", "action": a, "property": r["property"],
                                 "used": r["used_value"], "valid": "unknown"})
            elif str(r["used_value"]) != str(v):
                src = sorted(
                    (f for f in vm.facts if f["entity"] == a["entity"]
                     and f["property"] == r["property"] and f["value"] == r["used_value"]
                     and f["valid_to"]),
                    key=lambda x: x["valid_to"], reverse=True)
                findings.append({"kind": "stale", "action": a, "property": r["property"],
                                 "used": r["used_value"], "valid": v,
                                 "invalidated_at": src[0]["valid_to"] if src else None,
                                 "stale_fact_id": src[0]["id"] if src else None})
            else:
                findings.append({"kind": "ok", "action": a, "property": r["property"],
                                 "used": r["used_value"], "valid": v})
        st = vm.query(a["at"], a["entity"], "status", "current")
        if st in ("Closed", "Suspended", "Cancelled"):
            findings.append({"kind": "entity", "action": a, "property": "status",
                             "used": "(any)", "valid": st})

    faults = [f for f in findings if f["kind"] != "ok"]
    primary = sorted(faults, key=lambda f: _ORDER[f["kind"]])[0] if faults else None
    blast = len({f"{f['action']['type']}@{f['action']['at']}" for f in faults})
    return {"findings": findings, "primary": primary, "blast": blast}


def human_line(primary: dict | None) -> str:
    if not primary:
        return "The agent used correct, current information."
    k = primary["kind"]
    if k == "stale":
        if (primary["action"]["type"] or "").find("ship") >= 0 and primary["property"] == "address":
            return "The agent shipped to an old address."
        if primary["property"] == "plan":
            return "The agent acted on an expired plan."
        if primary["property"] == "address":
            return "The agent used an old address."
        return f"The agent used an out-of-date {primary['property']}."
    if k == "conflict":
        return f"The agent guessed when the {primary['property']} was disputed."
    if k == "entity":
        return f"The agent acted on a {primary['valid'].lower()} account."
    return f"The agent acted without knowing the {primary['property']}."
