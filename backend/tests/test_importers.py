from trueasof.importers import csv_to_facts, rows_to_facts
from trueasof.engine import TrueAsOfLedger

MAPPING = {
    "time": "updated_at", "entity_prefix": "customer", "entity_id": "customer_id",
    "fields": {"address": "billing_city", "status": "account_status"},
    "source": "crm.export",
}

def test_csv_to_facts_and_resolve():
    csv = ("customer_id,updated_at,billing_city,account_status\n"
           "123,2026-01-05,Dallas,Active\n"
           "123,2026-02-10,Austin,Active\n"
           "123,2026-03-15,Austin,Closed\n")
    facts = csv_to_facts(csv, MAPPING)
    # 3 rows x 2 fields = 6 fact-events
    assert len(facts) == 6
    vm = TrueAsOfLedger()
    for e in sorted(facts, key=lambda x: x["time"]):
        vm.write(e["time"], e["entity"], e["property"], e["value"], "explicit", e["source"])
    assert vm.query("2026-04-01", "customer_123", "address") == "Austin"
    assert vm.query("2026-04-01", "customer_123", "status") == "Closed"

def test_skips_empty_cells():
    rows = [{"customer_id": "1", "updated_at": "2026-01-01", "billing_city": "", "account_status": "Active"}]
    facts = rows_to_facts(rows, MAPPING)
    assert len(facts) == 1 and facts[0]["property"] == "status"
