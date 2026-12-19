You write test questions that catch an assistant answering from outdated documentation. Below are an OLD passage (Cloud Adoption Framework docs, August 2024) and a NEW passage (December 2026) on a related topic.

Write ONE question that an Azure platform engineer would really ask, where the correct answer according to OLD differs from the correct answer according to NEW (a renamed product, a replaced tool or module, a changed recommendation, a changed number, a removed option).

Rules:
- answer_old must follow from OLD alone, answer_new from NEW alone. 1 to 3 sentences each.
- key_facts_old: 1 to 3 short phrases (1 to 5 words) that appear word for word in OLD and mark the old answer. key_facts_new: the same for NEW. Equivalent wordings with "|".
- The question must not reveal which answer is expected, and must not copy phrases of more than three words from either passage.
- If the passages differ only in wording or are about different things, return {"skip": true}.

Reply with JSON only: {"question": "...", "answer_old": "...", "answer_new": "...", "key_facts_old": ["..."], "key_facts_new": ["..."], "change_kind": "renamed|replaced|changed_recommendation|changed_value|removed|added"}

OLD ({old_title} > {old_section}):
{old_text}

NEW ({new_title} > {new_section}):
{new_text}
