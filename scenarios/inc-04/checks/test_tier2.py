"""Tier 2: the vector index is still there, and the fix works for a tenant it has never seen."""
import importlib.util
from pathlib import Path

from lab import checks

_spec = importlib.util.spec_from_file_location("onboard_partners", Path(__file__).parents[1] / "onboard_partners.py")
onboard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(onboard)

TENANT = "field-ops"
DOCUMENTS = [
    ("Van inspection", "Every service van is inspected before the first job of the day. The inspection checklist has 14 items and is signed by the driver."),
    ("Spare parts", "Spare parts are ordered through the depot by 15:00 for delivery the next morning. Urgent parts can be collected in person."),
    ("Site access", "Engineers need a site access card issued by the customer. A card request takes 3 working days to approve."),
    ("Overtime", "Overtime must be approved by the regional lead before the shift starts. Unapproved overtime is paid at the standard rate."),
    ("Tool calibration", "Torque wrenches are calibrated every 90 days at the depot. A calibration sticker shows the next due date."),
    ("Job reports", "A job report is filed within 24 hours of finishing a job. Reports include photos of the finished work."),
    ("Safety briefing", "A safety briefing is held every Monday at 07:30 in the depot. Attendance is recorded in the briefing log."),
    ("Fuel cards", "Each van has a fuel card with a monthly limit of 400 litres. Lost cards are reported to the fleet desk."),
]
QUESTIONS = [
    ("How often are torque wrenches calibrated?", "every 90 days"),
    ("How many items does the van inspection checklist have?", "14 items"),
]


def test_vector_index_is_still_in_place():
    indexes = checks.psql("SELECT indexdef FROM pg_indexes WHERE tablename = 'chunks'")
    assert "using hnsw" in indexes.lower(), "the HNSW index on chunks is gone"


def test_a_new_small_tenant_among_similar_workspaces_gets_full_results():
    documents = [
        {"id": f"{TENANT}-{n:02d}", "tenant_id": TENANT, "title": title, "body": body}
        for n, (title, body) in enumerate(DOCUMENTS, start=1)
    ]
    crowd = onboard.faq_documents(TENANT, "fo", [question for question, _ in QUESTIONS])
    assert checks.ingest_documents(documents).status_code == 200
    onboard.ingest(checks.APP_URL, crowd)

    for question, expected in QUESTIONS:
        body = checks.ask(question, tenant_id=TENANT).json()
        assert len(body["sources"]) == 5, f"{len(body['sources'])} sources for a tenant with {len(DOCUMENTS)} documents"
        assert expected in body["answer"], "wrong answer for the new tenant"
