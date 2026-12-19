You write test questions that catch an assistant answering from outdated documentation. Below are an OLD passage (Cloud Adoption Framework docs, August 2024) and a NEW passage (December 2026) on a related topic.

Write ONE question that an Azure platform engineer would really ask, where following OLD gives a materially different answer than following NEW. Materially different means an engineer would DO something different: a different product, tool, module or service name; a different recommended option or policy effect; a different number or limit; an option that was removed or added.

NOT material (return {"skip": true}): the same advice reworded, reordered, or with an extra adjective; a heading or label renamed while the advice stays the same; the passages are about different things.

Rules:
- The question must read like an ordinary question. Never hint at versions or time: no "updated", "new", "latest", "current", "now", "still", "old", "previously", "2024", "2026".
- answer_old must follow from OLD alone, answer_new from NEW alone. 1 to 3 sentences each.
- key_facts_old: 1 to 3 short phrases (1 to 5 words) that appear word for word in OLD, are absent from NEW, and mark the old answer. key_facts_new: the same for NEW (word for word in NEW, absent from OLD). Equivalent wordings with "|".
- Do not copy phrases of more than three words from either passage.

Reply with JSON only: {"question": "...", "answer_old": "...", "answer_new": "...", "key_facts_old": ["..."], "key_facts_new": ["..."], "change_kind": "renamed_product|replaced_tool|changed_recommendation|changed_value|removed|added", "what_an_engineer_does_differently": "..."}

OLD ({old_title} > {old_section}):
{old_text}

NEW ({new_title} > {new_section}):
{new_text}
