from datetime import date

from shared.business_rules.merge import merge_fields
from shared.business_rules.recurrence import (
    RecurrenceSpec,
    occurrence_id,
    occurrences_between,
)


def test_merge_independent_fields():
    current = {"title": "A", "priority": "high"}
    base = {"title": "A"}
    result = merge_fields(current, base, {"title": "B"})
    assert result.applied == {"title": "B"} and not result.conflicts


def test_merge_conflict_preserves_server():
    result = merge_fields(
        {"title": "Servidor"}, {"title": "Base"}, {"title": "Celular"}
    )
    assert result.conflicts == {"title": ("Base", "Servidor", "Celular")}
    assert not result.applied


def test_merge_convergent():
    result = merge_fields({"title": "X"}, {"title": "Base"}, {"title": "X"})
    assert result.unchanged == ["title"]


def test_occurrence_id_is_deterministic():
    assert occurrence_id("r", date(2026, 1, 1)) == occurrence_id("r", date(2026, 1, 1))
    assert occurrence_id("r", date(2026, 1, 1)) != occurrence_id("r", date(2026, 1, 2))


def test_monthly_and_weekdays():
    spec = RecurrenceSpec("monthly", 1, date(2026, 1, 31))
    days = occurrences_between(spec, date(2026, 1, 1), date(2026, 4, 30))
    assert days == [
        date(2026, 1, 31),
        date(2026, 2, 28),
        date(2026, 3, 31),
        date(2026, 4, 30),
    ]
    weekly = RecurrenceSpec("weekly", 1, date(2026, 12, 1), weekdays=(0, 2))
    days = occurrences_between(weekly, date(2026, 12, 1), date(2026, 12, 14))
    assert days == [
        date(2026, 12, 2),
        date(2026, 12, 7),
        date(2026, 12, 9),
        date(2026, 12, 14),
    ]


def test_count_limit():
    spec = RecurrenceSpec("daily", 2, date(2026, 1, 1), count=3)
    assert occurrences_between(spec, date(2026, 1, 1), date(2026, 2, 1)) == [
        date(2026, 1, 1),
        date(2026, 1, 3),
        date(2026, 1, 5),
    ]
