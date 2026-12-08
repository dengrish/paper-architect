# Rubric: Supplementary Materials & Extended Data

Supplementary Materials must serve as (1) a **lossless, self-contained, navigable archive** for Rule-2 statistics, sensitivity analyses, ablations, negative-control tables, and derivations relocated from Main Text, and (2) during Phase 1 (`supp-curator`, strictly read-only), a **talent scout** pitching decisive buried validations/controls for `copy_promote` into thin Main-Text Results subsections.

> **Non-Deletion & Defect-Scope Rule:** Never delete pre-existing Supplement numbers, table rows, or provenance IDs unless explicitly approved at Gate 2 for cut-promotion into Main Text (`promote_to_main`) **or** `cut_to_archive` into non-submitted `CUT_FINDINGS.md` (verified via `audit_numbers.py --strict-architect`). In `surgical` mode, edit ONLY Supplement blocks covered by Gate-2-approved `D-ID`s (`defect_register.py check-scope`).

## 1. 6-Class Compartment Roles (Match Active Venue Prefixes in `MASTER_BLUEPRINT.md` §1)
Never mix naming conventions within one manuscript:
- **Extended Data Figures** (*Nature* / sisters; `Supplementary Fig.` / `Fig. S1` / `S1 Fig` elsewhere): Peer-reviewed secondary benchmarks, ablations, negative controls reinforcing Main Figs (legends owned by majority-citing `results-i` / `intro` / `abstract` / `discussion` / `methods-i`).
- **Extended Data Tables** (read-only data cells!): Peer-reviewed high-value summary tables.
- **Supplementary Figures:** Additional QC plots, galleries, sensitivity curves.
- **Supplementary Notes / Text:** Self-contained narratives for relocated analyses, derivations, replicate breakdowns.
- **Supplementary Tables:** Exhaustive cohort/database ledgers, sensitivity grids, parameter catalogs.
- **Source Data / Datasets:** Machine-readable CSV/XLSX workbooks backing figures/tables.

*(Renumbering scope: `renumber_manuscript.py --renumber-supp-notes` renumbers `Supplementary Note 1..N` / `S1..SN` and `Note S1..SN` across H2 & H3 headings; Supplementary Tables and Figures are NOT auto-renumbered—archive into matching existing sections to preserve existing Table/Figure order.)*

## 2. Anatomy, Transfer Landing, Full-Supplement Audits & Hygiene
- **Informative scientific headings** (flat `## Supplementary Note K` or grouped `## Supplementary Notes` → `### Supplementary Note SK`):
  - *Bad:* `## Supplementary Note 1 | Extra numbers` or `## Relocated statistics` (never meta-editing labels!)
  - *Good:* `## Supplementary Note 2 | Model-free MMseqs2 replication and sequence-identity decomposition (supports Results §2 and Fig. 2a)`
- **Transfer Landing & Anti-Prose-Wall Rules:**
  - Wrap every `demote_to_supp` excerpt in 1–3 crisp scientific sentences naming the test, cohort, comparator, and takeaway—never paste an orphaned parenthetical dump. Prefer landing into the matching existing section-mapped Note/Table so sequential Note order stays intact.
  - **Normalize target markup:** Match destination Markdown/prose conventions at every transfer seam—never leave raw HTML tags inside backticks (`<code>` / `<i>` inside `` `...` ``) or broken list/citation syntax.
  - **Never append onto `>300w` prose walls:** If a target paragraph or bullet already exceeds `300w` (or would exceed `300w` after landing), **split it at natural topic breaks** or land the transferred statistics in a structured table row or `≤120w` indexed bullet instead.
- **Full-Supplement Stale-Panel Scan, Panel-Letter Alignment & Guide Verification:**
  - **Scan ALL Supplement Tables and Notes (not only newly edited sections)** for stale Main/Extended Data panel references, outdated Results section titles, or conflicting values (logging unresolved conflicts as `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`).
  - **Exact Note-to-Main-Figure panel-letter match:** Explicitly verify that Supplementary Note subsection labels and panel letters match finalized Main Figure panel letters 1-to-1 (preventing reversed mappings such as a Note calling analysis X panel `3c` and analysis Y panel `3d` when Fig. 3c–d are opposite).
  - **Supplement Guide / TOC finalized last (`08_supp_*_00_preamble.md`):** Update the Supplement Guide and TOC **last** in Wave 2 so every finalized Results section (with its final heading) is explicitly linked to all supporting Supplementary Tables and Notes.
- **Table hygiene:** Keep every numeric table cell verbatim, preserve exact GFM column counts, keep units in headers, and define abbreviations in footnotes. *(Note: archival `SUPPLEMENTARY*.md` is hard-banned from `/paper-polish` `humanizer` Pass 2 so statistical provenance clauses remain pristine.)*
- **Promotions, Cuts & Restores (`supp-curator`, Phase 1):** Default to **`copy_promote`** for Supplement → Main promotions (retaining full Supplement provenance); flag weak/redundant SI analyses eligible for Gate-2 **`cut_to_archive`**; if pre-existing `10_archive_*.md` (`CUT_FINDINGS.md`) is loaded, scan it for saved findings ready to restore (`promote_to_main` / `move`).
- **Non-Submitted Cut/Reserve Archive (`10_archive_*.md` in `CUT_FINDINGS.md`, Wave 2 — Canonical Format):**
  - *As `cut_to_archive` target:* Paste each Gate-2-approved `verbatim_excerpt` verbatim (never edit or invent stats) under a provenance header (`- **T-ID:** ... | **Origin:** ... | **Category/Reason:** ... | **Date:** YYYY-MM-DD`) and append a **`### References`** sub-block listing each cited reference as `N. Full bibliographic text / DOI` (using `N. `, NOT `[N]` brackets, so `audit_numbers.py` strips bibliographic years/pages automatically while `check_integrity.py` verifies citation bijection and future restores remain self-contained).
  - *As restore source (`promote_to_main` / `move` back to draft or Supplement):* Remove the restored verbatim excerpt—leaving only a stat-free 1-line stub (`- **T-ID:** T01 restored to <sec_id> | **Date:** YYYY-MM-DD`, stripped cleanly by `audit_numbers.py`) so restored numbers cannot mask drops in later runs—and mark via `transfer_ledger.py mark --event sent`.
