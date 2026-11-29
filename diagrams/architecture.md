# PawPal+ system architecture

How a request moves through PawPal+, from the owner's pet profile to the daily
schedule, and where people and tests check the AI's work.

```mermaid
flowchart TD
    owner(["👤 Pet owner"])
    profile["<b>1. Pet profile</b> (app.py)<br/>species, age, notes, optional goal"]

    subgraph AI["AI Care Planner (pawpal_ai/)"]
        direction TB
        inguard["<b>Input guardrails</b><br/>dog or cat? notes ≤ 500 chars?<br/>emergency words?"]
        retriever["<b>Retriever</b><br/>filter by species + life stage,<br/>rank by keyword score"]
        enough{"Relevant<br/>docs found?"}
        prompt["<b>Prompt builder</b><br/>only retrieved guidelines,<br/>owner notes fenced as data"]
        llm["<b>Gemini LLM</b><br/>JSON mode, 30s timeout,<br/>retry on 429 / 5xx"]
        fallback["<b>Offline fallback</b><br/>tasks listed in the<br/>retrieved files"]
        outguard["<b>Output guardrails</b><br/>valid fields, 1-120 min, must cite a retrieved doc,<br/>no doses, human meds, or toxic foods,<br/>meds only if notes mention them, max 6, no duplicates"]
        confidence["<b>Confidence score</b><br/>how strongly the cited doc matched"]
    end

    kb[("Knowledge base<br/>knowledge/*.md")]
    stop["<b>Stop and explain</b><br/>🚨 emergency: contact a vet<br/>no guidance: add tasks manually"]
    review{{"<b>2. 👤 Owner review</b> (app.py)<br/>sees source, reason, confidence<br/>and rejected ideas; checks tasks to add"}}
    scheduler["<b>3. Scheduler</b> (pawpal_system.py)<br/>priority order, time budget, time slots"]
    schedule["<b>4. Daily schedule</b> (app.py)<br/>times, reasons, skipped tasks, conflict warnings"]

    subgraph CHECKS["Testing, evaluation, and logging"]
        direction LR
        pytest["<b>pytest</b><br/>offline tests with<br/>fake LLM clients"]
        evalpy["<b>evaluate.py</b><br/>9 scenarios: pass rate,<br/>confidence, consistency"]
        logs[("logs/pawpal_ai.log<br/>scores, LLM calls,<br/>retries, rejections")]
    end

    owner --> profile
    profile -->|"Suggest care tasks"| inguard
    inguard -->|"ok"| retriever
    kb --> retriever
    retriever --> enough
    enough -->|"yes: top 4"| prompt
    prompt --> llm
    llm -->|"JSON tasks"| outguard
    llm -.->|"no key, API error,<br/>bad or ungrounded reply"| fallback
    fallback --> outguard
    outguard -->|"valid tasks"| confidence
    confidence --> review
    outguard -->|"rejected, with reason"| review
    inguard -->|"blocked"| stop
    enough -->|"no: refuse,<br/>don't guess"| stop
    review -->|"approved tasks only"| scheduler
    owner -.->|"manual tasks"| scheduler
    scheduler --> schedule

    AI -.->|"writes"| logs
    AI -.->|"verified by"| pytest
    AI -.->|"scored by"| evalpy

    classDef human fill:#d9f2d9,stroke:#2e7d32,color:#1b3d1b
    classDef guard fill:#ffe8cc,stroke:#e65100,color:#4a2600
    classDef test fill:#ece0f5,stroke:#6a1b9a,color:#2e0d40
    classDef stopped fill:#fde0e0,stroke:#c62828,color:#4a0f0f
    class owner,review human
    class inguard,enough,outguard guard
    class pytest,evalpy test
    class stop stopped
```

## Legend

| Color | Meaning |
|---|---|
| Green | Human check: the owner decides what gets added |
| Orange | Automated guardrail: can stop the request or reject a suggestion |
| Purple | Testing and evaluation: checks the AI layer outside the app |
| Red | The system stops and explains instead of guessing |

Solid arrows are the main path. Dotted arrows are the fallback path, manual tasks, logging, and tests.

A rendered copy is in [`assets/architecture.png`](../assets/architecture.png).

## Components

| Component | File | Role |
|---|---|---|
| Streamlit app | `app.py` | Collects the pet profile, shows suggestions for approval, shows the schedule |
| Input guardrails | `pawpal_ai/guardrails.py` | Stops on emergencies, unsupported species, or overly long notes |
| Knowledge base | `knowledge/*.md` | The only source the AI may use; every task must cite one file |
| Retriever | `pawpal_ai/retriever.py` | Filters by species and life stage, ranks files by keyword score |
| Prompt builder + LLM | `pawpal_ai/care_planner.py`, `pawpal_ai/llm_client.py` | Asks Gemini for cited tasks in JSON |
| Offline fallback | `pawpal_ai/care_planner.py` | Uses the retrieved files' own tasks if Gemini is unavailable |
| Output guardrails | `pawpal_ai/guardrails.py` | Validates every task and blocks unsafe ones |
| Confidence score | `pawpal_ai/care_planner.py` | How strongly the cited file matched the pet |
| Scheduler | `pawpal_system.py` | The original PawPal+ planner; schedules approved tasks |
| Logging | `logs/pawpal_ai.log` | Retrieval scores, LLM calls, retries, rejections |
| Tests | `tests/` | Offline pytest suite with fake LLM clients |
| Evaluator | `evaluate.py` | Runs fixed scenarios and reports pass rate, confidence, consistency |
