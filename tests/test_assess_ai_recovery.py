"""Owner-local AI recovery must respect existing off-peak slots and writers."""
from datetime import UTC, datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from assess_ai_recovery import paid_slot_used, recovery_decision, slot_start


def now(hour, minute=0, day=2):
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC)


OLD = {"updated_at": "2026-11-19T13:06:08+00:00"}
COMPLETED = {"createdAt": "2026-12-02T04:10:00Z", "status": "completed", "conclusion": "success"}


def test_only_recover_missing_slot_after_grace():
    assert recovery_decision([], [], now(4, 49), OLD) == "skip:outside-recovery-window"
    assert recovery_decision([], [], now(4, 50), OLD) == "dispatch"
    assert recovery_decision([], [], now(5, 15), OLD) == "dispatch"
    assert recovery_decision([], [], now(6, 0), OLD) == "skip:peak"
    assert recovery_decision([], [], now(10, 50), OLD) == "dispatch"
    # Dec 2 production: FULL/Fast occupied the first two hours of the slot.
    assert recovery_decision([], [], now(12, 6), OLD) == "dispatch"
    assert recovery_decision([], [], now(13), OLD) == "dispatch"
    assert recovery_decision([], [], now(15, 44), OLD) == "dispatch"
    assert recovery_decision([], [], now(15, 45), OLD) == "skip:outside-recovery-window"
    assert recovery_decision([], [], now(16, 6), OLD) == "skip:outside-recovery-window"
    assert recovery_decision([], [], now(0, 15), OLD) == "dispatch"
    assert recovery_decision([], [], now(1, 30), OLD) == "skip:peak"
    assert slot_start(now(0, 15)) == datetime(2026, 12, 1, 22, 5, tzinfo=UTC)


def test_no_duplicate_or_parallel_writer():
    assert recovery_decision([COMPLETED], [], now(5), OLD) == "skip:slot-already-attempted"
    assert recovery_decision([{"status": "queued"}], [], now(5), OLD) == "skip:active-writer"
    assert recovery_decision([], [{"status": "pending"}], now(5), OLD) == "skip:active-writer"
    assert recovery_decision([{"status": "completed", "createdAt": "invalid"}], [], now(5), OLD) == "skip:uncertain-ai-history"
    assert recovery_decision([], [{"status": "unknown"}], now(5), OLD) == "skip:uncertain-run-status"


def test_duplicate_automatic_paid_admission():
    usage = {"updated_at": "2026-12-02T04:53:00Z"}
    assert paid_slot_used(usage, now(5))
    assert recovery_decision([], [], now(5), usage) == "skip:durable-paid-slot"
    assert not paid_slot_used(usage, now(10, 50))
    assert not paid_slot_used(OLD, now(5))
    prior = {"createdAt": "2026-12-02T05:20:12Z", "status": "completed", "conclusion": "success"}
    assert recovery_decision([prior], [], now(13), usage) == "dispatch"
    assert recovery_decision([prior], [{"status": "in_progress"}], now(13), usage) == "skip:active-writer"
    later = {"createdAt": "2026-12-02T12:20:00Z", "status": "completed", "conclusion": "success"}
    assert recovery_decision([prior, later], [], now(13), usage) == "skip:slot-already-attempted"
    assert recovery_decision([], [], now(13), {"updated_at": "2026-12-02T12:30:00Z"}) == "skip:durable-paid-slot"
