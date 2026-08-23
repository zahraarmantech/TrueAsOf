"""Importers — turn external data into TrueAsOfLedger fact-events / tool calls.

What's real here:
  * `rows_to_facts` and `csv_to_facts`: a deterministic, rule-based mapper from
    tabular rows (CRM exports, audit logs) to fact-events. Fully usable & tested.

What's a stub (needs YOUR infrastructure):
  * `CRMAdapter` / `ZendeskAdapter`: live pulls require API credentials, OAuth, and
    network access to your tenant. They define the interface; wire in real calls
    once credentials exist. They intentionally raise NotImplementedError.
"""
from __future__ import annotations
import csv as _csv
import io
from typing import Iterable


def rows_to_facts(rows: Iterable[dict], mapping: dict) -> list[dict]:
    """Map rows to fact-events using a column mapping.

    mapping = {
        "time": "updated_at",            # column holding the timestamp (ISO date)
        "entity_prefix": "customer",     # entity becomes f"{prefix}_{id}"
        "entity_id": "customer_id",      # column holding the entity id
        "fields": {"address": "billing_city", "status": "account_status"},  # property -> column
        "source": "crm.export",          # optional constant source label
    }
    Each mapped, non-empty field on a row produces one fact-event.
    """
    out: list[dict] = []
    for r in rows:
        eid = r.get(mapping["entity_id"])
        if eid is None or eid == "":
            continue
        entity = f"{mapping['entity_prefix']}_{eid}"
        t = r.get(mapping["time"])
        if not t:
            continue
        for prop, col in mapping["fields"].items():
            val = r.get(col)
            if val is None or val == "":
                continue
            out.append({"time": str(t), "entity": entity, "property": prop,
                        "value": str(val), "kind": "current",
                        "source": mapping.get("source")})
    return out


def csv_to_facts(text: str, mapping: dict) -> list[dict]:
    return rows_to_facts(list(_csv.DictReader(io.StringIO(text))), mapping)


class SourceAdapter:
    """Interface for a live data source. Implement fetch_facts / fetch_tool_calls."""
    def fetch_facts(self) -> list[dict]:
        raise NotImplementedError
    def fetch_tool_calls(self) -> list[dict]:
        raise NotImplementedError


class CRMAdapter(SourceAdapter):
    """Stub. Real implementation needs CRM API credentials for your tenant."""
    def __init__(self, base_url: str, token: str):
        self.base_url, self.token = base_url, token
    def fetch_facts(self) -> list[dict]:
        raise NotImplementedError("Wire in your CRM API call here, then map with rows_to_facts().")


class ZendeskAdapter(SourceAdapter):
    """Stub. Real implementation needs a Zendesk subdomain + API token."""
    def __init__(self, subdomain: str, email: str, token: str):
        self.subdomain, self.email, self.token = subdomain, email, token
    def fetch_tool_calls(self) -> list[dict]:
        raise NotImplementedError("Wire in Zendesk ticket/audit pulls here.")
