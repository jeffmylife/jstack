---
name: llm-wiki
description: "Build and maintain a structured LLM-owned repository wiki separating immutable raw sources from synthesized wikilinked pages, a content index, an append-only log, and ingest/lint/cite loops."
---

# LLM Wiki

Maintain a compounding, git-backed personal or team knowledge base using a clean three-layer split so agents synthesize durably instead of re-reading raw dumps every session.

## 1. Three-layer layout

1. **`raw/` (immutable sources):** Clips, transcripts, PDFs, exports, notes, and `raw/assets/`. Agents read `raw/` but **never edit or delete** files inside it.
2. **`wiki/` (agent-owned synthesis):** Kebab-case Markdown pages (`entity`, `concept`, `source`, `comparison`, `synthesis`, `overview`) cross-linked with `[[wikilinks]]`. Every page carries minimal YAML frontmatter: `title`, `type`, `created`, `updated`, `tags`.
3. **Schema (`AGENTS.md` / `CLAUDE.md`):** Repo-local conventions, domain taxonomy, and quality rules.

Two special maintenance files live in `wiki/`:
- **`wiki/index.md`:** Content catalog listing every page with link, type, and one-line summary. Read this first on queries; update on every ingest.
- **`wiki/log.md`:** Append-only chronological record (`## [YYYY-MM-DD] <ingest|query|lint|update> | <Title>`).

## 2. Core operations

- **Ingest:** Read new files in `raw/` → create a `source` summary page → update touched entity/concept pages with inline citations back to `raw/` → update `wiki/index.md` → append to `wiki/log.md`.
- **Query & compound:** Read `wiki/index.md` → load only relevant pages → synthesize an answer with `[[wikilinks]]` and source citations → when an answer produces durable synthesis, file it as a new `wiki/` page so knowledge compounds.
- **Cite:** Trace factual claims on uncited entity/synthesis pages back to exact `raw/` sources via footnotes; mark unsupported claims explicitly as unverified rather than inventing citations.
- **Lint:** Periodically run mechanical checks first (broken `[[wikilinks]]`, orphan pages, missing index entries, malformed frontmatter, uncited pages), then semantic checks (contradictions across pages, stale claims superseded by newer sources, repeated concepts missing their own page).

## 3. Discipline

- Keep **facts vs. hypotheses vs. opinions** clearly labeled on every page.
- Prefer updating and linking existing canonical concept pages over creating near-duplicate pages.
- Treat `raw/` as ground truth: if a `wiki/` summary disagrees with `raw/`, `raw/` wins (unless superseded by a newer dated source, in which case record both dates).
