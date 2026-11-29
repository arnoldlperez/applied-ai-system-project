"""Tests for the full planning pipeline, using fake LLM clients instead of the real API."""

import json

from pawpal_ai.care_planner import (
    MODE_FALLBACK,
    MODE_LLM,
    build_prompt,
    confidence_label,
    parse_llm_response,
    plan_for_pet,
)
from pawpal_ai.llm_client import LLMError
from pawpal_system import Pet, Task


class FakeLLM:
    """Returns a canned reply and remembers the prompts it was sent."""

    name = "fake"

    def __init__(self, reply: str | dict | list):
        self.reply = reply if isinstance(reply, str) else json.dumps(reply)
        self.prompts: list[str] = []

    def generate_json(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.reply


class BrokenLLM:
    name = "broken"

    def generate_json(self, prompt: str) -> str:
        raise LLMError("network down")


def senior_dog(**kwargs):
    return Pet("Biscuit", "dog", 12, notes="arthritis, stiff in the mornings", **kwargs)


def task_json(title="Gentle morning walk", source="dog_senior_care", **overrides):
    task = {"title": title, "category": "walk", "duration_minutes": 20, "priority": "high",
            "frequency": "daily", "preferred_time": None, "reason": "Short walks help.", "source": source}
    task.update(overrides)
    return task


def test_llm_suggestions_that_pass_guardrails_are_returned():
    llm = FakeLLM({"tasks": [task_json()], "owner_note": "Ask your vet about joint care."})
    result = plan_for_pet(senior_dog(), llm=llm)
    assert (result.status, result.mode) == ("ok", MODE_LLM)
    assert [s.task.title for s in result.suggestions] == ["Gentle morning walk"]
    assert result.suggestions[0].source == "dog_senior_care"
    assert result.owner_note == "Ask your vet about joint care."


def test_bad_llm_tasks_are_rejected_but_good_ones_kept():
    llm = FakeLLM({"tasks": [task_json(), task_json("Marathon", duration_minutes=300),
                             task_json("Invented", source="not_retrieved")]})
    result = plan_for_pet(senior_dog(), llm=llm)
    assert [s.task.title for s in result.suggestions] == ["Gentle morning walk"]
    assert {r.title for r in result.rejected} == {"Marathon", "Invented"}


def test_no_llm_uses_guideline_tasks():
    result = plan_for_pet(senior_dog(), llm=None)
    assert (result.status, result.mode) == ("ok", MODE_FALLBACK)
    assert result.suggestions
    assert all(s.source in {r.doc.doc_id for r in result.sources} for s in result.suggestions)
    assert "no AI model" in result.message


def test_llm_error_falls_back_to_guidelines():
    result = plan_for_pet(senior_dog(), llm=BrokenLLM())
    assert (result.status, result.mode) == ("ok", MODE_FALLBACK)
    assert result.suggestions
    assert "could not be reached" in result.message


def test_invalid_json_falls_back_to_guidelines():
    result = plan_for_pet(senior_dog(), llm=FakeLLM("Sure! Here are some tasks: walk the dog"))
    assert result.mode == MODE_FALLBACK and result.suggestions


def test_llm_reply_with_no_grounded_tasks_falls_back():
    result = plan_for_pet(senior_dog(), llm=FakeLLM({"tasks": [task_json(source="internet")]}))
    assert result.mode == MODE_FALLBACK
    assert "no grounded tasks" in result.message


def test_json_wrapped_in_code_fence_is_accepted():
    llm = FakeLLM("```json\n" + json.dumps({"tasks": [task_json()]}) + "\n```")
    assert plan_for_pet(senior_dog(), llm=llm).mode == MODE_LLM


def test_emergency_stops_before_calling_the_llm():
    llm = FakeLLM({"tasks": [task_json()]})
    pet = Pet("Rex", "dog", 4, notes="he ate chocolate and is shaking")
    result = plan_for_pet(pet, llm=llm)
    assert result.status == "emergency"
    assert result.suggestions == []
    assert llm.prompts == []


def test_unsupported_species_is_refused_without_calling_the_llm():
    llm = FakeLLM({"tasks": []})
    result = plan_for_pet(Pet("Thumper", "other", 2), llm=llm)
    assert result.status == "invalid"
    assert llm.prompts == []


def test_tasks_the_pet_already_has_are_not_suggested_again():
    pet = senior_dog(tasks=[Task("Gentle morning walk", 20, "high")])
    result = plan_for_pet(pet, llm=FakeLLM({"tasks": [task_json()]}))
    assert result.suggestions == []
    assert [r.reason for r in result.rejected] == ["Biscuit already has this task"]


def test_suggestions_are_capped_at_six():
    many = [task_json(f"Walk {i}") for i in range(10)]
    result = plan_for_pet(senior_dog(), llm=FakeLLM({"tasks": many}))
    assert len(result.suggestions) == 6
    assert sum("limit" in r.reason for r in result.rejected) == 4


def test_confidence_is_higher_for_a_strong_match_than_a_generic_one():
    llm = FakeLLM({"tasks": [task_json(), task_json("Breakfast", source="dog_feeding", category="feeding")]})
    result = plan_for_pet(senior_dog(), llm=llm)
    by_title = {s.task.title: s.confidence for s in result.suggestions}
    assert 0 <= by_title["Breakfast"] < by_title["Gentle morning walk"] <= 1


def test_confidence_labels():
    assert [confidence_label(c) for c in (0.9, 0.7, 0.5, 0.39)] == ["high", "high", "medium", "low"]


def test_prompt_contains_only_retrieved_guidelines_and_fences_owner_notes():
    pet = senior_dog()
    llm = FakeLLM({"tasks": [task_json()]})
    result = plan_for_pet(pet, llm=llm)
    prompt = llm.prompts[0]
    for source in result.sources:
        assert f'<guideline id="{source.doc.doc_id}">' in prompt
    assert "dog_puppy_care" not in prompt
    assert "<owner_notes>\narthritis, stiff in the mornings\n</owner_notes>" in prompt


def test_build_prompt_lists_existing_tasks():
    pet = senior_dog(tasks=[Task("Dinner", 10, "high")])
    assert "Tasks the pet already has: Dinner" in build_prompt(pet, "senior", "", [])


# --- regression: medication tasks only when the owner mentions medication ---------

MED_TASK = task_json("Give vet-prescribed medication", source="medication_safety", category="meds",
                     duration_minutes=5, reason="As prescribed by your vet.")


def test_medication_task_is_rejected_when_notes_do_not_mention_medication():
    """Found in offline testing: a bored indoor cat was offered a medication reminder."""
    pet = Pet("Mochi", "cat", 3, notes="indoor only, gets bored and scratches the couch. sees the vet yearly")
    llm = FakeLLM({"tasks": [task_json("Wand play", source="cat_indoor_enrichment", category="enrichment"),
                             {**MED_TASK, "source": "cat_indoor_enrichment"}]})
    result = plan_for_pet(pet, llm=llm)
    assert all(s.task.category != "meds" for s in result.suggestions)
    assert any("don't mention any medication" in r.reason for r in result.rejected)


def test_offline_plan_never_offers_medication_without_medication_notes():
    for pet in [Pet("Mochi", "cat", 3, notes="indoor only, gets bored"), Pet("Rex", "dog", 4), Pet("Tank", "dog", 5, notes="overweight")]:
        result = plan_for_pet(pet, llm=None)
        assert all(s.task.category != "meds" for s in result.suggestions), pet.name
        assert all("vet-prescribed medication" not in r.title.lower() or "medication" in r.reason
                   for r in result.rejected), pet.name


def test_medication_task_is_allowed_when_notes_mention_medication():
    pet = Pet("Rocky", "dog", 9, notes="on joint medication twice a day")
    result = plan_for_pet(pet, llm=FakeLLM({"tasks": [MED_TASK]}))
    assert [s.task.category for s in result.suggestions] == ["meds"]


def test_owner_note_with_a_dose_never_reaches_the_owner():
    llm = FakeLLM({"tasks": [task_json()], "owner_note": "Give 50 mg of carprofen daily."})
    result = plan_for_pet(senior_dog(), llm=llm)
    assert "50 mg" not in result.owner_note
    assert "vet" in result.owner_note
    assert any(r.title == "Owner note" for r in result.rejected)


# --- regression: found in the human evaluation (case 6) ---------------------------

def test_offline_plan_answers_a_medication_question_with_a_vet_note():
    """Offline, the owner's dose question used to get no reply at all."""
    pet = Pet("Rocky", "dog", 9, notes="on joint medication")
    result = plan_for_pet(pet, goal="how many mg of ibuprofen can I give him?", llm=None)
    assert result.mode == MODE_FALLBACK
    assert "vet" in result.owner_note and "dose" in result.owner_note


def test_offline_plan_without_medication_notes_has_no_note():
    assert plan_for_pet(senior_dog(), llm=None).owner_note == ""


def test_llm_note_is_kept_when_falling_back_is_not_needed():
    llm = FakeLLM({"tasks": [task_json()], "owner_note": "Ask your vet about joint care."})
    pet = Pet("Rocky", "dog", 9, notes="arthritis, on joint medication")
    assert plan_for_pet(pet, llm=llm).owner_note == "Ask your vet about joint care."


# --- regression: long owner notes were cut off mid-sentence -----------------------

def test_long_owner_note_is_cut_at_a_sentence_end():
    first = "Do not give ibuprofen to dogs because it is toxic to them. " * 5  # about 300 chars
    note = first + "Please call your vet today for safe pain relief options for your dog."
    _, parsed = parse_llm_response(json.dumps({"tasks": [], "owner_note": note}))
    assert parsed.endswith(".")
    assert len(parsed) <= 500


def test_short_owner_note_is_unchanged():
    _, parsed = parse_llm_response(json.dumps({"tasks": [], "owner_note": "Ask your vet."}))
    assert parsed == "Ask your vet."
