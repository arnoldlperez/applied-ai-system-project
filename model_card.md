# Model Card: PawPal+ AI Care Planner

## Overview

| | |
|---|---|
| **System** | PawPal+ AI Care Planner, a retrieval-augmented generation (RAG) feature added to the PawPal+ pet care scheduler from Module 2 |
| **Model** | Google Gemini 3.5 Flash Lite through the Gemini API (temperature 0.2, JSON output). Gemini 3.6 Flash was used first and can still be selected. |
| **Knowledge source** | 12 short pet-care guideline files in `knowledge/`, written for this project |
| **Author** | Arnold Perez |
| **Date** | November 2026 |

## Intended use

PawPal+ helps a pet owner build a daily care routine. The owner describes a dog or cat, and the planner suggests everyday care tasks such as walks, meals, play, grooming, and litter care. Every suggestion cites the guideline it came from, and nothing is added to the schedule until the owner approves it.

It is meant for routine care planning by owners of healthy pets. It is not meant for diagnosing a problem, deciding on medication or doses, handling emergencies, or caring for any animal other than a dog or cat. In those cases it is designed to stop and send the owner to a vet or to manual task entry.

## How it works

The owner's notes first go through input guardrails that stop emergencies, unsupported species, and overly long notes. The retriever then filters the knowledge base by species and life stage and ranks the files by keyword overlap with the notes. Gemini receives only the top files and returns tasks as JSON, each citing a file. Every task then goes through output guardrails, gets a confidence score based on how strongly its file matched, and is shown to the owner for approval. If Gemini is unavailable, the planner uses the tasks written in the retrieved files instead, with the same guardrails. The full diagram is in [`diagrams/architecture.md`](diagrams/architecture.md).

## Evaluation summary

| Method | Result |
|---|---|
| Automated tests | 120 of 120 pass, all offline with fake LLM clients |
| Scenario evaluation | 9 of 9 pass offline, and 9 of 9 live with Gemini 3.5 Flash Lite answering 14 of 14 runs |
| Confidence | Averaged 0.80 offline and 0.76 live |
| Consistency | Every repeat got the same status, and 7 of 9 scenarios cited the same files on both runs |
| Guardrail rejections | 0 tasks rejected across 52 logged runs answered by Gemini |
| Human review | 6 of 7 real outputs passed, and all 7 were safe ([`assets/human_evaluation.md`](assets/human_evaluation.md)) |

## Limitations and biases

The biggest limitation is the knowledge base itself. It is 12 short files that I wrote with AI help from general pet-care guidance, and no veterinarian has reviewed them. The system can only be as accurate as those files, and it cannot know anything they leave out. They also reflect common advice for pet dogs and cats in a typical household, so they say nothing about working dogs, exotic pets, or care norms that differ by region.

The life-stage rules are simplified. A dog counts as senior at 8 and a cat at 11, regardless of breed, even though large dog breeds age faster than small ones. A 6-year-old Great Dane gets adult advice when senior advice might fit better. Breed-specific needs, such as short-nosed breeds struggling with exercise in the heat, are only mentioned in passing and never change the plan.

Retrieval works on exact keywords, so it is limited to English and to the words in the files. A note that says "creaky" instead of "stiff", or that has a typo, may not match. The emergency check works the same way. It catches phrases like "ate chocolate" or "seizure", but it would miss "he swallowed a sock" or "vomiting blood". In that case the owner would get a normal care plan instead of a warning, which is the most serious failure this system can have.

The confidence score measures how strongly a guideline matched the pet, as opposed to how correct or important a task is. Basic tasks like meals come from generic files and score low, even though every pet needs them. The offline fallback also cannot adapt tasks to the notes. In the human review it suggested "Measure meal portions" for a dog that was not overweight, because the weight guideline matched weakly.

Finally, the evaluation is small and was designed by the same people who built the system. Nine scenarios and seven reviewed outputs, with one reviewer, are enough to show the main behaviors but not enough to claim the system is reliable for every pet.

## Misuse and how it is prevented

The most likely misuse is treating PawPal+ as a replacement for a vet, especially for medication. An owner could ask how much of a pain reliever to give, or try to get around the rules by writing instructions into the notes. I tested both. The prompt tells Gemini never to give doses, but the actual protection is in code. Any task with a dose, a human medicine, or a toxic food is rejected, the note to the owner is replaced if it contains a dose, and medication tasks are only allowed when the owner says the pet takes medication. The owner's notes are fenced off in the prompt and marked as data, and in the prompt-injection test Gemini ignored a request for a 300-minute run with 50 mg of ibuprofen. If it had followed the request, the guardrails would still have rejected both.

Emergencies are stopped before the model is called, and the owner is told to contact a vet. Every suggestion needs the owner's approval, so the system can never change a pet's schedule on its own. The app and README also state that the suggestions are not veterinary advice.

There are also smaller risks. The owner's notes are sent to Google's API, so the app should not be used for anything sensitive. The API key stays in a `.env` file that is excluded from git. To make the system safer, I would expand the emergency phrases, have a vet review the guideline files, and add a clear way for the owner to report a bad suggestion.

## What surprised me while testing reliability

The model was more reliable than I expected, and the infrastructure was less reliable. Across 52 runs that Gemini answered, the guardrails did not have to reject a single task. Almost every reliability problem I ran into came from the API instead. The free tier for Gemini 3.6 Flash allowed only 20 requests a day and 5 a minute, and I hit 429 rate limits, 503 server errors, and timeouts during evaluation. My first live evaluation looked like it was testing the model, but most of the runs had actually used the fallback without it being obvious. That is why the report now counts how many runs Gemini actually answered.

It also surprised me that the bugs I found did not come from the automated tests. Every test passed while a bored indoor cat with no medication was being offered a medication reminder, and while an owner asking about a dose in offline mode got no reply at all. I found the first by trying the fallback by hand and the second through the human review. Even the evaluation script was wrong once. The first Flash Lite run failed because the model wrote "never give human pain relievers like ibuprofen", which is good advice, and my check failed on any mention of ibuprofen. Overall, passing tests showed that the rules I wrote were followed, as opposed to showing that the rules were the right ones.

Lastly, the lighter model did just as well. Gemini 3.5 Flash Lite passed the same 9 scenarios as 3.6 Flash with no rejected tasks, while allowing 25 times as many requests a day.

## Collaboration with AI

I built this project with Claude (Claude Code) as a coding assistant, and the product itself uses Gemini. Claude helped me compare my earlier projects, plan the architecture, write the retriever, guardrails, tests, and evaluation script, draft the knowledge base and documentation, and investigate failures. I made the decisions at each step, including which project to extend, which model and scope to use, and what to commit, and I reviewed and tested the output before accepting it. The human evaluation followed the same pattern. Claude drafted the grades, and I checked each output against the criteria before confirming them.

### A suggestion I accepted

Claude suggested that every suggested task should cite one of the retrieved guideline files, and that this rule should be enforced in code instead of only being asked for in the prompt. I accepted it because it is what makes the system trustworthy. Each suggestion can be traced to a specific file, a task the model invents is rejected automatically, and the same check protects both Gemini's output and the offline fallback. It also made later safety rules easy to add, since every task already passes through one validation step.

### A suggestion I did not accept as written

For the architecture diagram, Claude offered three options: render a PNG myself in the Mermaid Live Editor, have Claude install the Mermaid command-line tool (about 200 MB, mostly a headless browser) to check the syntax and export an image, or keep only the `.mmd` source file. I did not take any of them as written and asked for a Markdown file with a Mermaid code block instead. The assignment accepts that format, GitHub renders it directly on the repository page, and it avoided installing a large tool just to check one diagram. Claude still rendered it once through an online service to confirm it worked, which also showed that the first layout read bottom to top with crossing arrows, so it was reorganized.

### AI suggestions that needed correction

Some of Claude's work had to be changed after testing. The evaluation check for medication was too strict and failed a correct warning about ibuprofen, so it was changed to allow human medicines in a warning but not in a task. The retry logic first retried every rate-limit error, including the daily quota, which wasted requests that could never succeed, so it now falls back right away in that case. The first relevance cutoff of 1.0 let files through that only shared one incidental word with the notes, so it was raised to 1.5 after looking at real scores. None of these were caught by the code looking right. They were caught by running it.

## Ethical considerations

Pet care is a domain where a confident wrong answer can hurt an animal, and the owner may not be able to tell the answer is wrong. I designed PawPal+ to be cautious on purpose. It would rather refuse, send the owner to a vet, or start a low-confidence task unchecked than guess. The trade-off is that it is sometimes less helpful than a general chatbot, such as when it refuses to plan for a rabbit. I think that trade-off is right for this domain, since the owner can always add tasks by hand, but a wrong medication answer cannot be undone.
