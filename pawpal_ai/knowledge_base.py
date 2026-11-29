"""Load the pet-care guideline files in knowledge/ into Doc objects.

See knowledge/README.md for the file format.
"""

from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
SUGGESTED_TASKS_HEADING = "## suggested tasks"
SUGGESTED_TASK_FIELDS = 5  # title | category | minutes | priority | frequency


class KnowledgeBaseError(ValueError):
    """Raised when a knowledge file is missing its header or has a malformed line."""


@dataclass(frozen=True)
class Doc:
    """One guideline file: its metadata, body text, and any suggested tasks."""

    doc_id: str  # file name without .md, e.g. "dog_senior_care"
    species: str  # "dog", "cat", or "any"
    life_stage: str  # "puppy", "kitten", "adult", "senior", or "any"
    tags: tuple[str, ...]
    title: str
    body: str
    suggested_tasks: tuple[dict, ...] = field(default=())


def load_docs(directory: Path = DEFAULT_KNOWLEDGE_DIR) -> list[Doc]:
    """Load every guideline file in the directory, sorted by file name."""
    paths = sorted(p for p in directory.glob("*.md") if p.name.lower() != "readme.md")
    if not paths:
        raise KnowledgeBaseError(f"No knowledge files found in {directory}")
    return [parse_doc(p.stem, p.read_text(encoding="utf-8")) for p in paths]


def parse_doc(doc_id: str, text: str) -> Doc:
    """Parse one file's text. The header is "key: value" lines up to the first blank line."""
    header_text, _, body = text.replace("\r\n", "\n").partition("\n\n")
    header = _parse_header(doc_id, header_text)
    title = next((line[2:].strip() for line in body.splitlines() if line.startswith("# ")), doc_id)
    return Doc(
        doc_id=doc_id,
        species=header["species"],
        life_stage=header["life_stage"],
        tags=tuple(t.strip().lower() for t in header.get("tags", "").split(",") if t.strip()),
        title=title,
        body=body.strip(),
        suggested_tasks=tuple(_parse_suggested_tasks(doc_id, body)),
    )


def _parse_header(doc_id: str, header_text: str) -> dict[str, str]:
    header = {}
    for line in header_text.splitlines():
        key, sep, value = line.partition(":")
        if not sep:
            raise KnowledgeBaseError(f"{doc_id}: header line has no ':' -> {line!r}")
        header[key.strip().lower()] = value.strip().lower()
    for required in ("species", "life_stage"):
        if required not in header:
            raise KnowledgeBaseError(f"{doc_id}: header is missing '{required}'")
    return header


def _parse_suggested_tasks(doc_id: str, body: str) -> list[dict]:
    """Read the "- title | category | minutes | priority | frequency" lines after the heading."""
    lines = body.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip().lower() == SUGGESTED_TASKS_HEADING)
    except StopIteration:
        return []

    tasks = []
    for line in lines[start + 1:]:
        if not line.strip().startswith("- "):
            continue
        parts = [part.strip() for part in line.strip()[2:].split("|")]
        if len(parts) != SUGGESTED_TASK_FIELDS:
            raise KnowledgeBaseError(f"{doc_id}: suggested task needs {SUGGESTED_TASK_FIELDS} fields -> {line!r}")
        title, category, minutes, priority, frequency = parts
        tasks.append(
            {
                "title": title,
                "category": category,
                "duration_minutes": minutes,
                "priority": priority,
                "frequency": frequency,
                "preferred_time": None,
                "source": doc_id,
            }
        )
    return tasks
