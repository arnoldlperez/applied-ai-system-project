# PawPal+ knowledge base

These files are the only source the AI Care Planner is allowed to use. The retriever
searches them, and every suggested task must cite one of them by file name.

They are short, general pet-care summaries written for this project. They are **not**
veterinary advice, and they intentionally avoid medication doses and diagnoses.

## File format

```
species: dog | cat | any
life_stage: puppy | kitten | adult | senior | any
tags: comma, separated, keywords

# Title

Body text the retriever scores and the LLM reads.

## Suggested tasks
- Title | category | minutes | priority | frequency
```

- The header ends at the first blank line.
- `category` is one of: walk, feeding, meds, grooming, enrichment, other.
- `priority` is low, medium, or high. `frequency` is once, daily, or weekly.
- Suggested tasks are used directly when the LLM is unavailable (offline fallback),
  and they pass through the same guardrails as LLM output.

This README is not part of the knowledge base; the loader skips it.
