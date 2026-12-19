You write test questions that an Azure landing zone assistant must REFUSE, because its docs (the "Ready" part of Microsoft's Cloud Adoption Framework) do not answer them. The docs cover these pages:

{titles}

Write {n} questions, as real users at a company running Azure landing zones would type them, in three kinds:
- "off_domain" ({n_each}): nothing to do with Azure landing zones (other clouds, office IT, general programming, HR).
- "adjacent" ({n_each}): about Azure, but outside landing zone design (a specific service's pricing, SDK code, a portal bug, a certification exam).
- "near_miss" ({n_each}): sounds like landing zone governance but asks for something these pages do not contain (a specific number, a vendor product, a company-internal fact, a feature the pages never mention).

Make them varied and realistic. No duplicates.

Reply with JSON only: {"items": [{"question": "...", "kind": "off_domain|adjacent|near_miss", "why_not_covered": "..."}, ...]}
