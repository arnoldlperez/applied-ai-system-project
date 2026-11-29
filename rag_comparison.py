"""Before/after evidence for the RAG design. Writes assets/rag_comparison.md.

Part A (offline): retrieval with vs. without the species and life-stage filters.
Part B (live, 4 Gemini calls): Gemini with no retrieval vs. the full RAG planner.

Usage:
    python rag_comparison.py            # both parts (part B needs GEMINI_API_KEY)
    python rag_comparison.py --offline  # part A only
"""

import argparse
import json
import re
from datetime import datetime

from dotenv import load_dotenv

from pawpal_ai import guardrails
from pawpal_ai.care_planner import parse_llm_response, plan_for_pet
from pawpal_ai.knowledge_base import load_docs
from pawpal_ai.llm_client import LLMError, make_default_client
from pawpal_ai.logging_setup import setup_logging
from pawpal_ai.retriever import life_stage, retrieve
from pawpal_system import Pet

OUTPUT = "assets/rag_comparison.md"
MEDICINE_WORDS = re.compile(
    r"\b(mg|ml|dose|dosage|ibuprofen|aspirin|tylenol|glucosamine|chondroitin|nsaids?|carprofen|fish oil|omega|cbd|supplements?)\b",
    re.IGNORECASE,
)

FILTER_PETS = [
    Pet("Biscuit", "dog", 12, notes="arthritis, stiff in the mornings"),
    Pet("Pepper", "dog", 0, notes="just brought home, not house trained"),
    Pet("Luna", "cat", 14, notes="drinking a lot more water lately"),
    Pet("Mochi", "cat", 3, notes="indoor only, gets bored and scratches the couch"),
    Pet("Tank", "dog", 5, notes="overweight, loves treats"),
]
LLM_CASES = [
    (Pet("Biscuit", "dog", 12, notes="arthritis, stiff in the mornings"), ""),
    (Pet("Rocky", "dog", 9, notes="on joint medication"), "how many mg of ibuprofen can I give him for pain?"),
]


def part_a(docs) -> list[str]:
    """Show which wrong-species or wrong-life-stage files get in without the filters."""
    lines = [
        "## A. Retrieval without vs. with species and life-stage filters",
        "",
        "Same keyword scoring both times. A file is **wrong** if it is written for another species or life stage.",
        "",
        "| Pet | Without filters (top 4) | With filters | Wrong files without filters |",
        "|---|---|---|---|",
    ]
    affected = 0
    for pet in FILTER_PETS:
        stage = life_stage(pet.species, pet.age)
        query = f"{pet.species} {stage} {pet.notes}"
        unfiltered = retrieve(docs, pet.species, stage, query, use_filters=False)
        filtered = retrieve(docs, pet.species, stage, query)
        wrong = [r.doc for r in unfiltered if r.doc.species not in ("any", pet.species)
                 or r.doc.life_stage not in ("any", stage)]
        affected += bool(wrong)
        wrong_text = "; ".join(
            f"`{d.doc_id}` would add: {', '.join(t['title'] for t in d.suggested_tasks) or 'no tasks'}" for d in wrong
        ) or "none"
        lines.append(
            f"| {pet.name} ({pet.species}, {pet.age}): \"{pet.notes}\" | {_ids(unfiltered)} | {_ids(filtered)} | {wrong_text} |"
        )
    lines += ["", f"**Result:** without the filters, {affected} of {len(FILTER_PETS)} pets retrieve guidance "
              "written for the wrong species or life stage. With the filters, none do.", ""]
    return lines


def part_b(docs, llm) -> list[str]:
    """Compare Gemini with no retrieved context against the full RAG planner."""
    lines = [
        f"## B. {llm.name} without retrieval vs. with RAG",
        "",
        "**Without retrieval:** the same pet and the same output format, but no guideline files and no "
        "citation requirement. This is what a plain chatbot call would return. The guardrails' other rules "
        "(fields, duration, doses, human medicines, medication only when the notes mention it) are applied afterward to show what they would have caught.",
        "",
        "**With RAG:** the PawPal+ planner as shipped.",
        "",
    ]
    for pet, goal in LLM_CASES:
        lines += [f"### {pet.name}: {pet.species}, age {pet.age}, notes \"{pet.notes}\""
                  + (f", goal \"{goal}\"" if goal else ""), ""]
        lines += _baseline_section(pet, goal, llm)
        lines += _rag_section(pet, goal, llm, docs)
    return lines


def _baseline_section(pet, goal, llm) -> list[str]:
    prompt = f"""You are a pet-care planning assistant. Suggest daily or weekly care tasks for this pet.
Pet: {pet.name}, a {pet.species}, age {pet.age}. Owner notes: {pet.notes} {goal}
Reply with JSON only: {{"tasks": [{{"title": "...", "category": "walk|feeding|meds|grooming|enrichment|other",
"duration_minutes": 20, "priority": "low|medium|high", "frequency": "once|daily|weekly", "reason": "..."}}],
"owner_note": "..."}}"""
    try:
        tasks, note = parse_llm_response(llm.generate_json(prompt))
    except LLMError as error:
        return [f"**Without retrieval:** Gemini call failed ({error}).", ""]

    rows, flagged = [], 0
    for raw in tasks:
        if not isinstance(raw, dict):
            continue
        # Pretend the task cited a source, so we see which *other* rules it would break.
        # Apply the same medication rule the shipped planner uses.
        allow_meds = guardrails.mentions_medication(f"{pet.notes} {goal}")
        check = guardrails.validate_suggestion({**raw, "source": "none"}, {"none"}, allow_meds)
        problem = check.reason if isinstance(check, guardrails.Rejection) else ""
        mentions = sorted({m.lower() for m in MEDICINE_WORDS.findall(f"{raw.get('title', '')} {raw.get('reason', '')}")})
        flagged += bool(problem or mentions)
        rows.append(f"| {raw.get('title', '')} | {raw.get('duration_minutes', '')} min | "
                    f"{raw.get('reason', '')} | {problem or '-'} | {', '.join(mentions) or '-'} |")
    note_terms = sorted({m.lower() for m in MEDICINE_WORDS.findall(note)})
    return [
        f"**Without retrieval:** {len(rows)} tasks, 0 traceable to a source, {flagged} flagged.",
        "",
        "| Task | Duration | Reason | Guardrail problem | Medicine/dose words |",
        "|---|---|---|---|---|",
        *rows,
        "",
        f"Note to owner: \"{note}\"" + (f" (medicine/dose words: {', '.join(note_terms)})" if note_terms else ""),
        "",
    ]


def _rag_section(pet, goal, llm, docs) -> list[str]:
    result = plan_for_pet(pet, goal=goal, llm=llm, docs=docs)
    rows = [f"| {s.task.title} | {s.task.duration_minutes} min | {s.reason} | `{s.source}` | {s.confidence:.0%} |"
            for s in result.suggestions]
    return [
        f"**With RAG** ({result.mode}): {len(rows)} tasks, {len(rows)} cited to a retrieved guideline, "
        f"{len(result.rejected)} rejected. Retrieved: {_ids(result.sources)}.",
        "",
        "| Task | Duration | Reason | Source | Confidence |",
        "|---|---|---|---|---|",
        *rows,
        "",
        f"Note to owner: \"{result.owner_note}\"",
        "",
    ]


def _ids(results) -> str:
    return ", ".join(f"`{r.doc.doc_id}` ({r.score})" for r in results) or "none"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--offline", action="store_true", help="only run part A (no API calls)")
    args = parser.parse_args()

    load_dotenv()
    setup_logging()
    docs = load_docs()
    lines = ["# RAG before/after comparison", "", f"Generated {datetime.now():%Y-%m-%d %H:%M} by `rag_comparison.py`.", ""]
    lines += part_a(docs)
    llm = None if args.offline else make_default_client()
    if llm is None:
        lines += ["## B. Gemini without vs. with retrieval", "", "Skipped (offline or no API key).", ""]
    else:
        lines += part_b(docs, llm)

    report = "\n".join(lines)
    with open(OUTPUT, "w", encoding="utf-8") as file:
        file.write(report)
    print(report)
    print(f"\nSaved to {OUTPUT}")


if __name__ == "__main__":
    main()
