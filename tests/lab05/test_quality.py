import json
import random
from pathlib import Path
from collections import Counter

import pytest

from pipeline.validation import (
    validate_fixture,
    QualityBlocked,
    accepted_keys,
)

FIXTURE_DIR = (
    Path(__file__).resolve().parents[2]
    / "lab05"
    / "test_data"
    / "S04"
)


# Завантаження контрольних даних
def load_fixture(name):
    path = FIXTURE_DIR / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))


# Підрахунок результатів класифікації
def decision_counts(decisions):
    counts = Counter(
        row["decision"] for row in decisions
    )

    return {
        "input": len(decisions),
        "accepted": counts["accepted"],
        "rejected": counts["rejected"],
        "duplicate": counts["duplicate"],
    }


# Перевірка normal та mixed
@pytest.mark.parametrize("scenario", ["normal", "mixed"])
def test_fixture_counts(scenario):

    data = load_fixture(scenario)
    expected = load_fixture("expected")[scenario]

    decisions = validate_fixture(data)

    assert decision_counts(decisions) == expected


# Перевірка неповного набору
def test_incomplete():

    data = load_fixture("incomplete")

    with pytest.raises(
        QualityBlocked,
        match="EXPORT_INCOMPLETE"
    ):
        validate_fixture(data)


# Перевірка незалежності від порядку записів
def test_shuffled_events():

    data = load_fixture("mixed")

    original = validate_fixture(data)

    random.Random(42).shuffle(data["events"])

    shuffled = validate_fixture(data)

    assert decision_counts(original) == decision_counts(shuffled)

    assert accepted_keys(original) == accepted_keys(shuffled)


# Перевірка балансу записів
@pytest.mark.parametrize("scenario", ["normal", "mixed"])
def test_balance(scenario):

    data = load_fixture(scenario)
    decisions = validate_fixture(data)

    counts = decision_counts(decisions)

    assert counts["input"] == (
        counts["accepted"]
        + counts["rejected"]
        + counts["duplicate"]
    )

# Конфліктна група з некоректною копією
def test_conflict_with_invalid_record():

    data = load_fixture("normal")

    original = data["events"][0]
    conflicting = original.copy()

    conflicting["event_type"] = "unknown_type"

    data["events"].append(conflicting)
    data["expected_event_rows"] += 1

    decisions = validate_fixture(data)

    group = [
        row for row in decisions
        if row["business_key"] == original["event_id"]
    ]

    assert len(group) == 2

    assert all(
        row["decision"] == "rejected"
        for row in group
    )

    assert all(
        "CONFLICTING_KEY" in row["reason_codes"]
        for row in group
    )