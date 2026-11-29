# PawPal+ system architecture

How a request moves through PawPal+, from the owner's pet profile to the daily
schedule, and where people and tests check the AI's work.

```mermaid
flowchart TD
    owner(["👤 Pet owner"])

    subgraph UI["Streamlit app (app.py)"]
        profile["Pet profile<br/>species, age, notes<br/>+ optional goal"]
        review{{"👤 Owner reviews suggestions<br/>source, reason, confidence<br/>checks the ones to add"}}
        schedule["Daily schedule<br/>times, reasons, skipped tasks,<br/>conflict warnings"]
    end

    subgraph AI["AI Care Planner (pawpal_ai/)"]
        inguard{"Input guardrails<br/>supported species?<br/>notes ≤ 500 chars?<br/>emergency words?"}
        retriever["Retriever<br/>filter by species + life stage,<br/>score keywords with IDF"]
        enough{"Any doc scored<br/>≥ 1.5?"}
        prompt["Prompt builder<br/>only retrieved guidelines,<br/>owner notes fenced as data"]
        llm["Gemini LLM<br/>JSON mode, 30s timeout,<br/>retry on 429 / 5xx"]
        fallback["Offline fallback<br/>suggested tasks from<br/>the retrieved files"]
        outguard{"Output guardrails<br/>valid fields, 1-120 min,<br/>cites a retrieved doc,<br/>no doses / human meds /<br/>toxic foods, max 6, no dupes"}
        confidence["Confidence score<br/>cited doc's retrieval score<br/>÷ 8, capped at 1.0"]
    end

    kb[("Knowledge base<br/>knowledge/*.md<br/>12 guideline files")]
    scheduler["Scheduler (pawpal_system.py)<br/>priority order, time budget,<br/>fixed + flexible slots"]
    logs[("logs/pawpal_ai.log<br/>retrieval scores, LLM calls,<br/>retries, rejections")]

    stop["Stop and explain<br/>🚨 emergency: contact a vet<br/>or: add tasks manually"]

    subgraph TEST["Testing and evaluation"]
        pytest["pytest: 99 offline tests<br/>fake LLM clients, guardrail cases,<br/>retry and fallback paths"]
        evalpy["evaluate.py: 9 scenarios<br/>pass/fail checks, confidence,<br/>consistency across repeats"]
    end

    owner --> profile
    profile -->|"Suggest care tasks"| inguard
    inguard -->|"blocked"| stop
    inguard -->|"ok"| retriever
    kb --> retriever
    retriever --> enough
    enough -->|"no: refuse, don't guess"| stop
    enough -->|"yes: top 4 docs"| prompt
    prompt --> llm
    llm -->|"JSON tasks + owner note"| outguard
    llm -.->|"no key, API error, bad JSON,<br/>or no grounded tasks"| fallback
    fallback --> outguard
    outguard -->|"rejected, with reason"| review
    outguard -->|"valid Task objects"| confidence
    confidence --> review
    review -->|"approved tasks only"| scheduler
    owner -->|"manual tasks"| scheduler
    scheduler --> schedule
    schedule --> owner

    AI -.-> logs
    pytest -.->|"checks"| AI
    evalpy -.->|"runs scenarios through"| AI
    evalpy -.-> logs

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

Solid arrows are the main path. Dotted arrows are the fallback path, logging, and tests.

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
