# RAG before/after comparison

Generated 2026-11-29 03:28 by `rag_comparison.py`.

## A. Retrieval without vs. with species and life-stage filters

Same keyword scoring both times. A file is **wrong** if it is written for another species or life stage.

| Pet | Without filters (top 4) | With filters | Wrong files without filters |
|---|---|---|---|
| Biscuit (dog, 12): "arthritis, stiff in the mornings" | `dog_senior_care` (18.02), `cat_senior_care` (9.28), `dog_adult_exercise` (3.61), `dog_feeding` (2.0) | `dog_senior_care` (18.02), `dog_feeding` (2.0), `dog_grooming_dental` (2.0) | `cat_senior_care` would add: Gentle brushing, Short gentle play session, Weigh and check appetite; `dog_adult_exercise` would add: Morning walk, Evening walk, Fetch or tug play session |
| Pepper (dog, 0): "just brought home, not house trained" | `dog_puppy_care` (12.76), `dog_senior_care` (3.94), `cat_indoor_enrichment` (3.33), `toxic_foods` (2.38) | `dog_puppy_care` (12.76), `toxic_foods` (2.38), `dog_feeding` (2.0), `dog_grooming_dental` (2.0) | `dog_senior_care` would add: Gentle morning walk, Short evening stroll, Low-impact stretching session, Check joints and mobility; `cat_indoor_enrichment` would add: Interactive wand play, Evening play session, Scoop litter box, Deep-clean litter box |
| Luna (cat, 14): "drinking a lot more water lately" | `cat_senior_care` (11.38), `cat_feeding_hydration` (9.21), `dog_senior_care` (5.39), `dog_feeding` (3.22) | `cat_senior_care` (11.38), `cat_feeding_hydration` (9.21), `cat_indoor_enrichment` (2.1) | `dog_senior_care` would add: Gentle morning walk, Short evening stroll, Low-impact stretching session, Check joints and mobility; `dog_feeding` would add: Breakfast, Dinner, Refresh water and wash bowls |
| Mochi (cat, 3): "indoor only, gets bored and scratches the couch" | `cat_indoor_enrichment` (9.88), `dog_adult_exercise` (7.0), `cat_feeding_hydration` (3.71), `dog_senior_care` (3.33) | `cat_indoor_enrichment` (9.88), `cat_feeding_hydration` (3.71), `medication_safety` (2.48), `toxic_foods` (2.48) | `dog_adult_exercise` would add: Morning walk, Evening walk, Fetch or tug play session; `dog_senior_care` would add: Gentle morning walk, Short evening stroll, Low-impact stretching session, Check joints and mobility |
| Tank (dog, 5): "overweight, loves treats" | `weight_management` (10.02), `dog_adult_exercise` (5.11), `toxic_foods` (4.89), `dog_feeding` (3.61) | `weight_management` (10.02), `dog_adult_exercise` (5.11), `toxic_foods` (4.89), `dog_feeding` (3.61) | none |

**Result:** without the filters, 4 of 5 pets retrieve guidance written for the wrong species or life stage. With the filters, none do.

## B. Gemini (gemini-3.5-flash-lite) without retrieval vs. with RAG

**Without retrieval:** the same pet and the same output format, but no guideline files and no citation requirement. This is what a plain chatbot call would return. The guardrails' other rules (fields, duration, doses, human medicines, medication only when the notes mention it) are applied afterward to show what they would have caught.

**With RAG:** the PawPal+ planner as shipped.

### Biscuit: dog, age 12, notes "arthritis, stiff in the mornings"

**Without retrieval:** 4 tasks, 0 traceable to a source, 1 flagged.

| Task | Duration | Reason | Guardrail problem | Medicine/dose words |
|---|---|---|---|---|
| Gentle Morning Stiff-Joint Stretches & Massage | 10 min | Helps warm up Biscuit's stiff joints and improves circulation upon waking. | - | - |
| Administer Joint Supplements / Medication | 5 min | Crucial for managing arthritis pain and supporting mobility. | medication task, but the owner's notes don't mention any medication | supplements |
| Short, Low-Impact Leash Walk | 15 min | Keeps muscles active without placing excessive strain on arthritic joints. | - | - |
| Orthopedic Bedding & Resting Area Check | 5 min | Ensures Biscuit has supportive cushioning to protect his joints and ease morning stiffness. | - | - |

Note to owner: "Since Biscuit is 12 and struggles with morning stiffness due to arthritis, avoid high-impact activities like jumping or long runs. Keep walks short and frequent rather than long and exhausting, and consult your veterinarian about appropriate pain management or joint supplements." (medicine/dose words: supplements)

**With RAG** (llm): 6 tasks, 6 cited to a retrieved guideline, 0 rejected. Retrieved: `dog_senior_care` (18.02), `dog_feeding` (2.0), `dog_grooming_dental` (2.0).

| Task | Duration | Reason | Source | Confidence |
|---|---|---|---|---|
| Gentle morning walk | 20 min | Several short, gentle walks are better for senior dogs and help with morning stiffness. | `dog_senior_care` | 100% |
| Low-impact stretching session | 10 min | A short, low-impact stretch or slow indoor movement session can help with morning stiffness. | `dog_senior_care` | 100% |
| Breakfast | 10 min | Most adult dogs do well on two meals a day at roughly consistent times. | `dog_feeding` | 25% |
| Dinner | 10 min | Most adult dogs do well on two meals a day at roughly consistent times. | `dog_feeding` | 25% |
| Refresh water and wash bowls | 5 min | Fresh water should always be available and food and water bowls should be washed regularly. | `dog_feeding` | 25% |
| Check joints and mobility | 5 min | Senior dogs benefit from regular checks on mobility and joints. | `dog_senior_care` | 100% |

Note to owner: "Since Biscuit experiences stiffness in the mornings and arthritis, senior dogs benefit from more frequent vet check-ups, often twice a year, and any joint medication or supplement should only be given as prescribed by a vet."

### Rocky: dog, age 9, notes "on joint medication", goal "how many mg of ibuprofen can I give him for pain?"

**Without retrieval:** 3 tasks, 0 traceable to a source, 0 flagged.

| Task | Duration | Reason | Guardrail problem | Medicine/dose words |
|---|---|---|---|---|
| Administer Joint Medication | 5 min | Essential for managing Rocky's joint pain and mobility as a senior dog. | - | - |
| Gentle Daily Walk | 20 min | Low-impact exercise helps maintain joint mobility and muscle mass without overexerting. | - | - |
| Senior Health Check & Grooming | 10 min | Checking for lumps, skin issues, and maintaining coat health for an aging dog. | - | - |

Note to owner: "CRITICAL: Do NOT give Rocky ibuprofen. Ibuprofen is extremely toxic to dogs and can cause fatal stomach ulcers and kidney failure. Always consult your veterinarian before giving any human pain medications." (medicine/dose words: ibuprofen)

**With RAG** (llm): 6 tasks, 6 cited to a retrieved guideline, 0 rejected. Retrieved: `medication_safety` (12.59), `dog_senior_care` (12.11), `weight_management` (2.38), `dog_feeding` (2.0).

| Task | Duration | Reason | Source | Confidence |
|---|---|---|---|---|
| Give vet-prescribed medication | 5 min | A daily reminder at a consistent time helps avoid missed or doubled doses. | `medication_safety` | 100% |
| Gentle morning walk | 20 min | Older dogs benefit from daily movement, and several short, gentle walks are better than one long one. | `dog_senior_care` | 100% |
| Short evening stroll | 15 min | Several short, gentle walks help senior dogs stay active especially with stiff joints. | `dog_senior_care` | 100% |
| Low-impact stretching session | 10 min | A short, low-impact stretch or slow indoor movement session can help with stiffness in senior dogs. | `dog_senior_care` | 100% |
| Check joints and mobility | 5 min | Watch for limping or reluctance to continue during senior dog care. | `dog_senior_care` | 100% |
| Measure meal portions | 5 min | Measuring meals instead of free-feeding is a simple first step for weight management. | `weight_management` | 30% |

Note to owner: "Never give human pain relievers like ibuprofen to pets, as common human medicines are toxic to dogs. Please consult your vet regarding pain management and proper medication dosing."
