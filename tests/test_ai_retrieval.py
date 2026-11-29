"""Tests for the knowledge base and the retriever. All offline and deterministic."""

import pytest

from pawpal_ai import guardrails
from pawpal_ai.knowledge_base import KnowledgeBaseError, load_docs, parse_doc
from pawpal_ai.retriever import life_stage, retrieve, tokenize

DOCS = load_docs()


def ids(results):
    return [r.doc.doc_id for r in results]


# --- knowledge base -------------------------------------------------------------

def test_every_doc_has_valid_metadata():
    for doc in DOCS:
        assert doc.species in ("dog", "cat", "any"), doc.doc_id
        assert doc.life_stage in ("puppy", "kitten", "adult", "senior", "any"), doc.doc_id
        assert doc.title and doc.body, doc.doc_id


def test_every_guideline_task_passes_the_guardrails():
    """The offline fallback uses these directly, so a bad line in a file would reach users."""
    for doc in DOCS:
        for raw in doc.suggested_tasks:
            result = guardrails.validate_suggestion(raw, {doc.doc_id})
            assert not isinstance(result, guardrails.Rejection), f"{doc.doc_id}: {result}"


def test_readme_is_not_loaded_as_a_doc():
    assert "README" not in {d.doc_id.upper() for d in DOCS}


def test_parse_doc_rejects_missing_species():
    with pytest.raises(KnowledgeBaseError, match="species"):
        parse_doc("bad", "life_stage: any\n\n# Title\nBody")


def test_parse_doc_rejects_malformed_task_line():
    text = "species: dog\nlife_stage: any\n\n# T\n\n## Suggested tasks\n- Walk | walk | 20"
    with pytest.raises(KnowledgeBaseError, match="5 fields"):
        parse_doc("bad", text)


# --- life stage and tokenizing --------------------------------------------------

@pytest.mark.parametrize(
    "species, age, expected",
    [("dog", 0, "puppy"), ("dog", 3, "adult"), ("dog", 8, "senior"), ("cat", 0, "kitten"),
     ("cat", 10, "adult"), ("cat", 11, "senior"), ("dog", None, "any"), ("rabbit", 3, "any")],
)
def test_life_stage(species, age, expected):
    assert life_stage(species, age) == expected


def test_tokenize_drops_stopwords_and_plurals():
    assert tokenize("He has stiff joints and walks") == {"stiff", "joint", "walk"}


# --- retrieval ------------------------------------------------------------------

def test_senior_dog_with_arthritis_ranks_senior_care_first():
    results = retrieve(DOCS, "dog", "senior", "dog senior arthritis stiff")
    assert ids(results)[0] == "dog_senior_care"
    assert "arthriti" in results[0].matched_terms or "arthritis" in results[0].matched_terms


def test_species_filter_never_returns_the_other_species():
    for result in retrieve(DOCS, "cat", "adult", "cat adult walk exercise feeding play"):
        assert result.doc.species in ("cat", "any")


def test_life_stage_filter_keeps_puppy_docs_away_from_seniors():
    assert "dog_puppy_care" not in ids(retrieve(DOCS, "dog", "senior", "dog senior puppy training potty"))


def test_overweight_note_retrieves_weight_management():
    assert "weight_management" in ids(retrieve(DOCS, "dog", "adult", "dog adult overweight"))


def test_unrelated_query_for_unknown_species_returns_nothing():
    assert retrieve(DOCS, "rabbit", "any", "rabbit hay hutch") == []


def test_results_are_sorted_and_capped():
    results = retrieve(DOCS, "dog", "adult", "dog adult feeding walk grooming teeth weight", top_k=2)
    assert len(results) == 2
    assert results[0].score >= results[1].score
