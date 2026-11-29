"""Keyword retrieval over the knowledge base, with species and life-stage filtering.

Scoring is deliberately simple and explainable (no embeddings): a document earns the
inverse document frequency (IDF) of every query word it contains, double for words in
its tags, plus a bonus when it is written specifically for the pet's species or life
stage. Documents for the wrong species or life stage are filtered out before scoring.
"""

import math
import re
from dataclasses import dataclass

from pawpal_ai.knowledge_base import Doc

DEFAULT_TOP_K = 4
# Documents below this are not relevant enough to use. 1.5 drops docs that only share
# one incidental common word with the query (those score about 1.1).
MIN_DOC_SCORE = 1.5
TAG_WEIGHT = 2.0
SPECIES_BONUS = 1.0
LIFE_STAGE_BONUS = 1.5

# Age (years) at which each species is treated as a senior. Large dog breeds age
# faster, so this is a simplification noted in the model card.
SENIOR_AGE = {"dog": 8, "cat": 11}
YOUNG_STAGE = {"dog": "puppy", "cat": "kitten"}

STOPWORDS = frozenset(
    """a an and are as at be been but by can do does for from has have he her his how i
    if in into is it its just me my of on or our she so that the their them they this to
    too very was we what when which who will with you your about also any need needs
    likes like lot much more most some get gets should would could""".split()
)


@dataclass(frozen=True)
class RetrievedDoc:
    """A document chosen for a query, with its score and the words that matched."""

    doc: Doc
    score: float
    matched_terms: tuple[str, ...]


def life_stage(species: str, age: int | None) -> str:
    """Return "puppy"/"kitten", "adult", or "senior" for the age, or "any" if unknown."""
    if age is None or species not in SENIOR_AGE:
        return "any"
    if age < 1:
        return YOUNG_STAGE[species]
    if age >= SENIOR_AGE[species]:
        return "senior"
    return "adult"


def tokenize(text: str) -> set[str]:
    """Lowercase words with stopwords removed and a light plural strip ("walks" -> "walk")."""
    words = re.findall(r"[a-z]+", text.lower())
    return {_normalize(w) for w in words if w not in STOPWORDS and len(w) > 1}


def _normalize(word: str) -> str:
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def retrieve(
    docs: list[Doc],
    species: str,
    stage: str,
    query: str,
    top_k: int = DEFAULT_TOP_K,
    min_score: float = MIN_DOC_SCORE,
    use_filters: bool = True,
) -> list[RetrievedDoc]:
    """Return up to top_k relevant docs for this species and life stage, best first.

    use_filters=False skips the species and life-stage filters. It exists only so
    rag_comparison.py can show what retrieval does without them.
    """
    candidates = [d for d in docs if not use_filters or _applies_to(d, species, stage)]
    if not candidates:
        return []

    query_terms = tokenize(query)
    idf = _idf(docs)
    results = []
    for doc in candidates:
        score, matched = _score(doc, query_terms, idf, species, stage)
        if score >= min_score:
            results.append(RetrievedDoc(doc=doc, score=round(score, 2), matched_terms=tuple(sorted(matched))))

    # Ties break on doc_id so results are deterministic.
    results.sort(key=lambda r: (-r.score, r.doc.doc_id))
    return results[:top_k]


def _applies_to(doc: Doc, species: str, stage: str) -> bool:
    species_ok = doc.species in ("any", species)
    stage_ok = stage == "any" or doc.life_stage in ("any", stage)
    return species_ok and stage_ok


def _doc_terms(doc: Doc) -> tuple[set[str], set[str]]:
    tag_terms = tokenize(" ".join(doc.tags))
    return tokenize(doc.title + " " + doc.body) | tag_terms, tag_terms


def _idf(docs: list[Doc]) -> dict[str, float]:
    """IDF over the whole knowledge base, so rare words count more than common ones."""
    counts: dict[str, int] = {}
    for doc in docs:
        for term in _doc_terms(doc)[0]:
            counts[term] = counts.get(term, 0) + 1
    return {term: math.log(1 + len(docs) / count) for term, count in counts.items()}


def _score(doc: Doc, query_terms: set[str], idf: dict[str, float], species: str, stage: str):
    all_terms, tag_terms = _doc_terms(doc)
    matched = query_terms & all_terms
    score = sum(idf[t] * (TAG_WEIGHT if t in tag_terms else 1.0) for t in matched)
    if doc.species == species:
        score += SPECIES_BONUS
    if stage != "any" and doc.life_stage == stage:
        score += LIFE_STAGE_BONUS
    return score, matched
