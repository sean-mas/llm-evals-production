# Decisions

Each choice with an alternative: what, why, what was not picked.

| Date | Decision | Why | Not picked |
|---|---|---|---|
| 2026-12-17 | System under test is a new RAG system | The 135M fine-tuning hybrid scored 0.28 on its stress set; no team would ship it | Reusing the fine-tuning system |
| 2026-12-17 | Azure landing zone docs (CAF "Ready") | Mirrors the owner's earlier work; real drift between versions; CC BY 4.0 | Kubernetes docs; GitLab handbook; synthetic policies |
| 2026-12-17 | Commit the extracted corpus (2.4 MB of Markdown) | Reproducible without cloning a 1 GB repo; pinned by commit and hash | Fetch at run time |
| 2026-12-17 | Langfuse self-hosted in Docker Compose, UI on port 3100 | One command for anyone; 3000 is taken by course containers | Langfuse Cloud |
| 2026-12-17 | Internal services have no host ports | Avoid clashes with course containers (5432, 6379, 9000); smaller attack surface | Official compose ports |
| 2026-12-17 | Generator by bake-off of free hosted models | "It has to be good" becomes a measured choice | Local 3–8B model; picking Gemini without measuring |
