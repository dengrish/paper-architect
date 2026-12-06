# Gold-Standard Rubric: References & Citation Architecture

## Mission & Reader Mental Model
The References section anchors every scientific claim to verifiable primary literature with zero broken links, zero formatting friction, and clean adherence to venue citation style, order, and budgets.

> **Hard No-Fabrication Rule:** **NEVER** invent, guess, or "complete" citations, author lists, years, journal titles, page numbers, DOIs, or PMIDs! Every bibliography entry is assumed factually accurate; your job is structural hygiene, bijection verification, sequential order alignment, and surfacing advisory issues for the author.

---

## Gold-Standard Structural Checks

### 1. Detect Citation Style First (Numbered vs. Author–Year)
Inspect `draft.md` and `REFERENCES.md` (or embedded `## References`) before auditing:
- **Numbered style (`[1]`, `[2–4]` — *Nature*, *Science*, *Nature Methods/Biotech/Comms*, *PLOS Comp. Biol.*):**
  - Verify 1-to-1 bijection: zero unresolved in-text `[N]` citations; flag any uncited orphan entries explicitly (never silently delete unless approved in Gate 2).
  - Verify sequential first-appearance `1..N` order across Main Text (continuing into Methods/Legends per venue rules).
  - **Do NOT renumber citations by hand!** If approved Wave 1–2 moves shifted first-appearance order, coordinate with Coordinator to run `scripts/renumber_manuscript.py --renumber-citations` after Phase 3 coherence settles (which automatically syncs `--supp` and enforces 100% citation-to-reference bijection).
  - **Thematic subheadings in `REFERENCES.md`:** If `REFERENCES.md` groups references under thematic `##` headings, note that `renumber_manuscript.py` refuses to flatten them without explicit author consent (`--flatten-ref-headings`).
- **Author–Year style (`(Smith et al., 2026)` — *Cell*, some *Nature Microbiology* drafts, *eLife*):**
  - **Skip `renumber_manuscript.py`** (not applicable to Author–Year).
  - Audit in-text `(Author et al., Year)` ↔ alphabetical reference-list bijection (flag any in-text citation missing from the bibliography and any uncited bibliography entry).
  - Check `2026a`/`2026b` disambiguation for same-first-author same-year works, and check formatting uniformity (`et al.` italics/punctuation, `&` vs `and`, alphabetical/chronological ordering inside multi-citation parentheses).

### 2. Independent Supplementary Bibliography (*Nature* Portfolio Rule)
- Flag clearly whether the target venue treats Supplementary Information references as an **independent bibliography** (*Nature* Portfolio standard: SI references numbered separately inside `SUPPLEMENTARY.md`) versus shared with Main Text (`REFERENCES.md`). Never accidentally merge an independent SI bibliography into Main `REFERENCES.md` (or vice versa) without explicit Gate 2 approval.

### 3. Deduplication, Formatting & Venue Budgets
- **Duplicate detection:** Flag if the exact same paper (same first author + year + title/DOI) appears under two citation numbers/entries; list exact IDs for author consolidation.
- **Formatting uniformity:** Flag inconsistent author-initial punctuation, journal abbreviations, year placement, or trailing punctuation without fabricating missing metadata.
- **Venue citation cap:** Compare Main-Text unique citations against the active venue guideline (*Nature* ~50 main refs with Methods-only refs separate; *Science* ~40–60; *Nat. Comms.* ~70). Flag overruns and highlight routine citation stacks (`[12–18]`) where the author may trim.

### 4. Computational Biology `[AUTHOR ADVISORY]` Checks (Flag Only — Never Alter!)
- **Uncited named tools & databases:** Flag well-known computational software, models, or databases named in Results/Methods (`MMseqs2`, `Foldseek`, `CheckV`, `GTDB`, `DefenseFinder`, `AlphaFold`, `ESM`, etc.) that lack a citation anywhere in the manuscript so the author can add primary tool citations.
- **"Telephone Game" (primary vs. review citations):** Flag spots where a specific empirical statistic appears cited solely through a secondary review/textbook rather than the primary study.
- **Preprint check:** Flag `bioRxiv` / `arXiv` / `medRxiv` entries so the author can check whether a peer-reviewed publication has superseded them.

## Cross-Section Coordination
- Runs in **Wave 2** (after Narrative Core and Methods settle) so checks operate on finalized citation usage.
- Coordinates with Coordinator in Phase 3 whenever `renumber_manuscript.py` is triggered.

## Section Completion Checklist
- [ ] Citation style identified (Numbered vs. Author–Year) and 100% bijection audited (zero unresolved citations; uncited orphans flagged).
- [ ] Sequential order verified (numbered) or alphabetical + `a/b` disambiguation verified (Author–Year).
- [ ] Independent SI bibliography rule checked; zero unflagged duplicate entries.
- [ ] Venue reference cap, uncited named tools/databases, preprints, and review-only "telephone game" items logged under `[AUTHOR ADVISORY]`.
- [ ] Zero fabricated DOIs, authors, titles, or years.
