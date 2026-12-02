"""Recover missed native AI enrichment slots without increasing paid cadence."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from ai_cost_control import deepseek_pricing_window

SLOTS_UTC = (4, 10, 16, 22)
GRACE = timedelta(minutes=45)
SLOT_INTERVAL = timedelta(hours=6)
# Keep the original four paid slots. Allow recovery after a busy FULL run,
# with a final admission margin before the next scheduled slot.
RECOVERY_WINDOW = SLOT_INTERVAL - timedelta(minutes=20)
ACTIVE = {"pending", "requested", "queued", "waiting", "in_progress"}


def as_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.astimezone(UTC) if parsed.tzinfo else None


def slot_start(now: datetime) -> datetime:
    current = now.astimezone(UTC)
    slots = [current.replace(hour=h, minute=5, second=0, microsecond=0) for h in SLOTS_UTC]
    return max((s for s in slots if s <= current), default=slots[-1] - timedelta(days=1))


def paid_slot_used(usage: dict[str, Any], now: datetime) -> bool:
    # The durable usage clock advances on actual paid responses. Automatic
    # duplicate jobs in the same slot cannot repeat a committed paid pass.
    value = usage.get("updated_at")
    parsed = as_time(value)
    if value and parsed is None:
        raise ValueError("unparseable AI usage clock")
    return parsed is not None and parsed >= slot_start(now)


def recovery_decision(runs: list[dict[str, Any]], writers: list[dict[str, Any]], now: datetime,
                      usage: dict[str, Any]) -> str:
    if deepseek_pricing_window(now) != "off_peak":
        return "skip:peak"
    elapsed = now.astimezone(UTC) - slot_start(now)
    if elapsed < GRACE or elapsed >= RECOVERY_WINDOW:
        return "skip:outside-recovery-window"
    if any(row.get("status") in ACTIVE for row in [*runs, *writers]):
        return "skip:active-writer"
    if any(row.get("status") != "completed" for row in [*runs, *writers]):
        return "skip:uncertain-run-status"
    if paid_slot_used(usage, now):
        return "skip:durable-paid-slot"
    created = [as_time(row.get("createdAt")) for row in runs]
    if any(t is None for t in created):
        return "skip:uncertain-ai-history"
    if any(t >= slot_start(now) for t in created if t is not None):
        return "skip:slot-already-attempted"
    return "dispatch"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--usage", type=Path, required=True)
    parser.add_argument("--writers", type=Path)
    parser.add_argument("--admission", action="store_true")
    args = parser.parse_args()
    now = datetime.now(UTC)
    try:
        usage = json.loads(args.usage.read_text(encoding="utf-8"))
        if not isinstance(usage, dict):
            raise ValueError("usage must be an object")
        if args.admission:
            print("false" if paid_slot_used(usage, now) else "true")
            return
        runs = json.load(sys.stdin)
        writers = json.loads(args.writers.read_text(encoding="utf-8"))
        if not all(isinstance(rows, list) and all(isinstance(row, dict) for row in rows)
                   for rows in (runs, writers)):
            raise ValueError("run history must be an object list")
        print(recovery_decision(runs, writers, now, usage))
    except (OSError, ValueError, TypeError, AttributeError):
        # Recovery and automatic paid admission fail closed on unknown input.
        print("false" if args.admission else "skip:uncertain-history")


if __name__ == "__main__":
    main()
