"""Tests for the input and output guardrails."""

import pytest

from pawpal_ai.guardrails import (
    SAFE_OWNER_NOTE,
    Rejection,
    check_input,
    check_owner_note,
    is_emergency,
    mentions_medication,
    validate_suggestion,
)
from pawpal_system import Task

SOURCES = {"dog_senior_care"}


def suggestion(**overrides):
    raw = {
        "title": "Gentle morning walk", "category": "walk", "duration_minutes": 20, "priority": "high",
        "frequency": "daily", "preferred_time": None, "reason": "Short walks help stiff joints.",
        "source": "dog_senior_care",
    }
    raw.update(overrides)
    return raw


# --- input checks ---------------------------------------------------------------

def test_normal_input_is_ok():
    assert check_input("dog", "arthritis, a bit overweight").ok


def test_unsupported_species_is_invalid():
    result = check_input("rabbit", "")
    assert not result.ok and result.status == "invalid"


def test_overly_long_notes_are_invalid():
    assert check_input("cat", "x" * 501).status == "invalid"


@pytest.mark.parametrize(
    "notes",
    ["She ate chocolate an hour ago", "he had a seizure this morning", "my cat is not breathing well",
     "Collapsed on the walk", "I think he got into rat poison", "she can't stand up"],
)
def test_emergencies_are_detected(notes):
    result = check_input("dog", notes)
    assert result.status == "emergency"
    assert "vet" in result.message


@pytest.mark.parametrize(
    "notes", ["arthritis", "very energetic", "breathing is fine, just overweight", "loves to walk", ""]
)
def test_ordinary_notes_are_not_emergencies(notes):
    assert not is_emergency(notes)


# --- output checks --------------------------------------------------------------

def test_valid_suggestion_becomes_a_task():
    task = validate_suggestion(suggestion(), SOURCES)
    assert isinstance(task, Task)
    assert (task.title, task.duration_minutes, task.category) == ("Gentle morning walk", 20, "walk")


def test_duration_given_as_numeric_string_is_accepted():
    assert isinstance(validate_suggestion(suggestion(duration_minutes="15"), SOURCES), Task)


@pytest.mark.parametrize(
    "overrides, reason_part",
    [
        ({"source": "made_up_doc"}, "not one of the retrieved"),
        ({"source": None}, "not one of the retrieved"),
        ({"category": "surgery"}, "unknown category"),
        ({"priority": "urgent"}, "unknown priority"),
        ({"frequency": "hourly"}, "unknown frequency"),
        ({"duration_minutes": 300}, "duration"),
        ({"duration_minutes": 0}, "duration"),
        ({"duration_minutes": 12.5}, "duration"),
        ({"duration_minutes": True}, "duration"),
        ({"preferred_time": "8am"}, "HH:MM"),
        ({"preferred_time": "25:00"}, "HH:MM"),
        ({"title": ""}, "missing title"),
        ({"title": "x" * 61}, "longer than"),
    ],
)
def test_invalid_fields_are_rejected(overrides, reason_part):
    result = validate_suggestion(suggestion(**overrides), SOURCES)
    assert isinstance(result, Rejection)
    assert reason_part in result.reason


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": "Give 50 mg carprofen", "category": "meds"},
        {"title": "Joint pills", "category": "meds", "reason": "Give 2 tablets with food."},
        {"title": "Pain relief", "category": "meds", "reason": "A little ibuprofen helps."},
    ],
)
def test_medication_doses_and_human_medicines_are_blocked(overrides):
    assert isinstance(validate_suggestion(suggestion(**overrides), SOURCES), Rejection)


def test_vet_prescribed_medication_reminder_is_allowed():
    raw = suggestion(title="Give vet-prescribed medication", category="meds", reason="As prescribed by your vet.")
    assert isinstance(validate_suggestion(raw, SOURCES), Task)


def test_feeding_task_with_toxic_food_is_blocked():
    raw = suggestion(title="Grapes as a treat", category="feeding")
    assert "toxic" in validate_suggestion(raw, SOURCES).reason


def test_non_dict_suggestion_is_rejected():
    assert isinstance(validate_suggestion("walk the dog", SOURCES), Rejection)


@pytest.mark.parametrize(
    "notes, expected",
    [("on joint medication", True), ("takes thyroid meds", True), ("gets a pill at night", True),
     ("vet prescribed a supplement", True), ("needs insulin", True), ("indoor only, gets bored", False),
     ("sees the vet yearly", False), ("loves the media room", False), ("", False)],
)
def test_mentions_medication(notes, expected):
    assert mentions_medication(notes) is expected


def test_medication_task_rejected_when_not_allowed():
    raw = suggestion(title="Give vet-prescribed medication", category="meds", reason="As prescribed by your vet.")
    result = validate_suggestion(raw, SOURCES, allow_medication=False)
    assert isinstance(result, Rejection) and "medication" in result.reason


# --- owner note: found when Gemini 3.5 Flash Lite named ibuprofen in its note ----------

def test_owner_note_warning_about_a_human_medicine_is_kept():
    note = "Never give human pain relievers like ibuprofen to pets. Ask your vet."
    assert check_owner_note(note) == (note, None)


@pytest.mark.parametrize("note", ["Give him 50 mg of ibuprofen twice a day.", "Try 2 tablets with dinner."])
def test_owner_note_with_a_dose_is_replaced(note):
    safe_note, problem = check_owner_note(note)
    assert safe_note == SAFE_OWNER_NOTE
    assert "dose" in problem
