# Rubric: References & Citation Architecture

> **Hard No-Fabrication Rule:** Never invent, guess, or "complete" citations, authors, years, journal titles, pages, DOIs, or PMIDs. Every entry is assumed factually accurate; focus strictly on structural bijection, order hygiene, formatting uniformity, and `[AUTHOR ADVISORY]` flags.

## 1. Detect Citation Style First
- **Numbered (`[1]`, `[2–4]`):**
  - Audit 1-to-1 bijection (zero unresolved `[N]`; flag uncited orphans without deleting unless Gate-2 approved) and sequential first-appearance `1..N` order.
  - **Never renumber manually:** Coordinator runs `renumber_manuscript.py --renumber-citations` after Phase 3 coherence settles (automatically skipping any Supplement with its own independent `## References`).
  - If `REFERENCES.md` groups entries under thematic `##` headings, note that `renumber_manuscript.py` refuses to flatten them without explicit `--flatten-ref-headings` consent.
- **Author–Year (`(Smith et al., 2026)`):**
  - Skip `--renumber-citations` (still run `renumber_manuscript.py --renumber-supp-notes` if Supplementary Notes were reordered). Audit in-text `(Author et al., Year)` ↔ alphabetical list bijection, `2026a`/`2026b` disambiguation, and uniform formatting (`et al.` italics, `&` vs `and`, ordering inside multi-citation parens).

## 2. Independent SI Bibliography, Deduplication & Budgets
- **Independent SI bibliography:** Confirm per `MASTER_BLUEPRINT.md` §1 whether Supplementary references live separately inside `SUPPLEMENTARY.md` (*Nature* Portfolio) vs. shared `REFERENCES.md`; never merge/split without Gate-2 approval.
- **Restores from `CUT_FINDINGS.md`:** When a finding is restored from `10_archive_*.md`, verify every citation in its archived `### References` block against live `REFERENCES.md` and append any missing restored entry at the exact fresh temporary ID pre-assigned in `MASTER_BLUEPRINT.md` §4 before Phase 3 renumbering.
- **Duplicates & uniformity:** Flag duplicate entries (same first author + year + title/DOI) with exact IDs for author consolidation; normalize only safe punctuation/italicization without fabricating metadata.
- **Venue cap:** Compare unique Main-Text citations against `MASTER_BLUEPRINT.md` §1 and flag overruns or routine citation stacks (`[12–18]`).

## 3. Computational Biology `[AUTHOR ADVISORY]` Checks (Flag Only)
- **Uncited named tools & databases:** Named software, models, or databases (`MMseqs2`, `Foldseek`, `CheckV`, `GTDB`, `DefenseFinder`, `AlphaFold`, `ESM`, etc.) lacking any citation.
- **"Telephone Game":** Specific empirical statistics cited solely through a secondary review rather than the primary paper.
- **Preprints:** `bioRxiv` / `arXiv` / `medRxiv` entries the author should check for peer-reviewed publication.
