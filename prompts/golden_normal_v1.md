You write test questions for an internal assistant that answers Azure landing zone questions from Microsoft's Cloud Adoption Framework docs. The users are platform engineers and application teams at a company that runs its Azure estate on landing zones.

For each passage below, write ONE question such a user would really type, plus the answer the passage gives.

Rules:
- The passage alone must fully answer the question. No outside knowledge.
- Write the question the way a busy engineer types it: short, plain, sometimes informal. Do NOT copy phrases of more than three words from the passage (product names are fine). Vary the type: facts, how-to, why, comparisons, lists.
- reference_answer: 1 to 3 sentences, only what the passage says.
- key_facts: 1 to 4 short phrases (1 to 5 words each) that a correct answer must contain. Each phrase must appear word for word in the passage. Give equivalent wordings with "|", e.g. "30 to 60 days|30-60 days".
- If a passage is only a list of links, a table of contents, or too vague for a good question, return {"passage": "P1", "skip": true}.

Reply with JSON only: {"items": [{"passage": "P1", "question": "...", "reference_answer": "...", "key_facts": ["..."], "type": "fact|how|why|compare|list"}, ...]}

{passages}
