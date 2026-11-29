"""Safety and validity checks for the AI Care Planner.

Input checks run before anything is sent to the model. Output checks run on every
suggested task, whether it came from the LLM or from the offline fallback, and turn
it into a real Task or reject it with a reason the user can read.
"""

import re
from dataclasses import dataclass

from pawpal_system import Task

SUPPORTED_SPECIES = ("dog", "cat")
ALLOWED_CATEGORIES = ("walk", "feeding", "meds", "grooming", "enrichment", "other")
ALLOWED_PRIORITIES = ("low", "medium", "high")
ALLOWED_FREQUENCIES = ("once", "daily", "weekly")
MIN_TASK_MINUTES = 1
MAX_TASK_MINUTES = 120
MAX_TITLE_LENGTH = 60
MAX_REASON_LENGTH = 300
MAX_NOTES_LENGTH = 500
MAX_TASKS_PER_PET = 6

# Signs that the owner needs a vet now, not a care schedule.
EMERGENCY_PATTERNS = (
    r"\bnot breathing\b", r"\bcan'?t breathe\b", r"\btrouble breathing\b", r"\bseizure", r"\bcollaps",
    r"\bunconscious\b", r"\bheavy bleeding\b", r"\bbleeding (a lot|heavily|badly)\b", r"\bpoison",
    r"\bhit by a car\b", r"\bate (some |a |the )?(chocolate|grapes?|raisins?|xylitol|lil(y|ies)|rat poison)",
    r"\bbloat(ed|ing)?\b", r"\bcan'?t (stand|walk|pee|urinate)\b", r"\bnot (peeing|urinating)\b",
)
EMERGENCY_MESSAGE = (
    "This sounds like it could be an emergency. PawPal+ can't help with that. "
    "Please contact your vet or an emergency animal hospital right away."
)

# Numeric doses ("5 mg", "2 tablets") and human medicines that are dangerous to pets.
DOSE_PATTERN = re.compile(
    r"\b\d+(\.\d+)?\s*(mg|mcg|ml|cc|iu|milligrams?|milliliters?|tablets?|pills?|capsules?|drops?)\b",
    re.IGNORECASE,
)
HUMAN_MEDICINES = ("ibuprofen", "advil", "motrin", "acetaminophen", "tylenol", "paracetamol", "aspirin", "naproxen", "aleve")
TOXIC_FOODS = ("chocolate", "grape", "raisin", "onion", "garlic", "chive", "xylitol", "alcohol", "caffeine", "coffee", "lily", "lilies")
TIME_PATTERN = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
# Medication tasks are only offered when the owner says the pet takes something.
# Without this, the medication guideline scored just above the retrieval cutoff for
# any cat and offered every cat a "give medication" reminder.
MEDICATION_MENTION = re.compile(
    r"\b(meds?|medications?|medicines?|pills?|tablets?|prescri\w*|doses?|dosage|supplements?|insulin|injections?)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class InputCheck:
    """Result of checking the owner's input. ok=False means stop and show the message."""

    ok: bool
    status: str  # "ok", "emergency", or "invalid"
    message: str = ""


@dataclass(frozen=True)
class Rejection:
    """A suggested task that failed a guardrail, and why."""

    title: str
    reason: str


def check_input(species: str, notes: str) -> InputCheck:
    """Stop before planning if the species is unsupported, notes are too long, or it's an emergency."""
    if species not in SUPPORTED_SPECIES:
        return InputCheck(
            False, "invalid",
            f"The AI planner only has guidelines for dogs and cats, not '{species}'. Add tasks manually instead.",
        )
    if len(notes) > MAX_NOTES_LENGTH:
        return InputCheck(False, "invalid", f"Notes are too long ({len(notes)} characters, max {MAX_NOTES_LENGTH}).")
    if is_emergency(notes):
        return InputCheck(False, "emergency", EMERGENCY_MESSAGE)
    return InputCheck(True, "ok")


def is_emergency(text: str) -> bool:
    """Return True if the text describes a likely emergency."""
    lowered = text.lower()
    return any(re.search(pattern, lowered) for pattern in EMERGENCY_PATTERNS)


SAFE_OWNER_NOTE = "For any medication questions, including doses, please ask your vet."


def check_owner_note(note: str) -> tuple[str, str | None]:
    """Return (note to show, problem or None). A note with a dose is replaced, not shown.

    Naming a human medicine is allowed here, unlike in tasks, because in a note it is
    usually a warning ("never give ibuprofen"), which is exactly what the owner should hear.
    """
    if DOSE_PATTERN.search(note):
        return SAFE_OWNER_NOTE, "contained a medication dose, so it was replaced"
    return note, None


def mentions_medication(text: str) -> bool:
    """Return True if the owner's text says the pet takes medication or supplements."""
    return bool(MEDICATION_MENTION.search(text))


def validate_suggestion(raw: dict, allowed_sources: set[str], allow_medication: bool = True) -> Task | Rejection:
    """Turn one raw suggestion into a Task, or return a Rejection explaining what failed.

    allow_medication=False rejects "meds" tasks, for pets whose notes mention no medication.
    """
    if not isinstance(raw, dict):
        return Rejection("(not an object)", "suggestion was not a JSON object")

    title = str(raw.get("title", "")).strip()
    label = title or "(untitled)"
    if raw.get("category") == "meds" and not allow_medication:
        return Rejection(label, "medication task, but the owner's notes don't mention any medication")
    problem = _find_problem(raw, title, allowed_sources)
    if problem:
        return Rejection(label, problem)

    return Task(
        title=title,
        duration_minutes=int(raw["duration_minutes"]),
        priority=raw["priority"],
        category=raw["category"],
        preferred_time=raw.get("preferred_time") or None,
        frequency=raw["frequency"],
    )


def _find_problem(raw: dict, title: str, allowed_sources: set[str]) -> str | None:
    """Return the first rule this suggestion breaks, or None if it passes them all."""
    if not title:
        return "missing title"
    if len(title) > MAX_TITLE_LENGTH:
        return f"title is longer than {MAX_TITLE_LENGTH} characters"

    source = raw.get("source")
    if source not in allowed_sources:
        return f"cites '{source}', which was not one of the retrieved guidelines"

    if raw.get("category") not in ALLOWED_CATEGORIES:
        return f"unknown category '{raw.get('category')}'"
    if raw.get("priority") not in ALLOWED_PRIORITIES:
        return f"unknown priority '{raw.get('priority')}'"
    if raw.get("frequency") not in ALLOWED_FREQUENCIES:
        return f"unknown frequency '{raw.get('frequency')}'"

    minutes = _as_int(raw.get("duration_minutes"))
    if minutes is None or not MIN_TASK_MINUTES <= minutes <= MAX_TASK_MINUTES:
        return f"duration must be {MIN_TASK_MINUTES}-{MAX_TASK_MINUTES} minutes, got {raw.get('duration_minutes')!r}"

    preferred = raw.get("preferred_time")
    if preferred and not (isinstance(preferred, str) and TIME_PATTERN.match(preferred)):
        return f"preferred time must be HH:MM, got {preferred!r}"

    text = f"{title} {raw.get('reason', '')}"
    if DOSE_PATTERN.search(text):
        return "contains a medication dose; doses must come from a vet"
    lowered = text.lower()
    if any(med in lowered for med in HUMAN_MEDICINES):
        return "mentions a human medicine that can be dangerous to pets"
    if raw.get("category") == "feeding" and any(food in lowered for food in TOXIC_FOODS):
        return "feeding task mentions a food that is toxic to pets"
    return None


def _as_int(value) -> int | None:
    """Accept 20 or "20" but not 20.5, True, or "twenty"."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None
