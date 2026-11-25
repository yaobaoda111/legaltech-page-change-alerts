from datetime import date

from src.watch_service import (
    DeadlineFollowUp,
    MatterIntake,
    SignedDocumentDelivery,
    build_alert,
    decide_change,
)


def test_changed_page_creates_a_matter_alert() -> None:
    decision = decide_change("old court notice", "new court notice")
    alert = build_alert(
        MatterIntake("matter-7", "Ada Client", "filing"),
        SignedDocumentDelivery("signed-order.pdf", date(2026, 10, 20), "owner@example.com"),
        DeadlineFollowUp(date(2026, 10, 30), "Jordan", "Review the new notice"),
        decision,
    )
    assert decision.changed is True
    assert "matter-7" in alert
    assert "new court notice" in alert
    assert "2026-10-30" in alert


def test_unchanged_page_does_not_create_an_alert() -> None:
    decision = decide_change("same notice", "same notice")
    assert decision.changed is False
    assert build_alert(
        MatterIntake("matter-7", "Ada Client", "filing"),
        SignedDocumentDelivery("signed-order.pdf", date(2026, 10, 20), "owner@example.com"),
        DeadlineFollowUp(date(2026, 10, 30), "Jordan", "Review the notice"),
        decision,
    ) == ""
