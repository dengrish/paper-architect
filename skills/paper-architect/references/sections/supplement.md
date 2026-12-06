# Rubric: Supplementary Materials & Extended Data

Supplementary Materials must serve as (1) a **lossless, self-contained, navigable archive** for Rule-2 statistics, sensitivity analyses, ablations, negative-control tables, and derivations relocated from Main Text, and (2) during Phase 1 (`supp-curator`, strictly read-only), a **talent scout** pitching decisive buried validations/controls for `copy_promote` into thin Main-Text Results subsections.

> **Non-Deletion Rule:** Never delete pre-existing Supplement numbers, table rows, or provenance IDs (unless explicitly cut-promoted into Main Text and verified via `audit_numbers.py --strict-architect`).

## 1. 6-Class Compartment Roles (Match Active Venue Prefixes in `MASTER_BLUEPRINT.md` §1)
Never mix naming conventions within one manuscript:
- **Extended Data Figures** (*Nature* / sisters; `Supplementary Fig.` / `Fig. S1` / `S1 Fig` elsewhere): Peer-reviewed secondary benchmarks, ablations, negative controls reinforcing Main Figs (legends owned by majority-citing `results-i`).
- **Extended Data Tables** (read-only data cells!): Peer-reviewed high-value summary tables.
- **Supplementary Figures:** Additional QC plots, galleries, sensitivity curves.
- **Supplementary Notes / Text:** Self-contained narratives for relocated analyses, derivations, replicate breakdowns.
- **Supplementary Tables:** Exhaustive cohort/database ledgers, sensitivity grids, parameter catalogs.
- **Source Data / Datasets:** Machine-readable CSV/XLSX workbooks backing figures/tables.

*(Renumbering scope: `renumber_manuscript.py --renumber-supp-notes` renumbers `Supplementary Note 1..N` / `S1..SN` across H2 & H3 headings; Supplementary Tables and Figures are NOT auto-renumbered—archive into matching existing sections to preserve existing Table/Figure order.)*

## 2. Anatomy, Hygiene & Transfers
- **Informative scientific headings** (flat `## Supplementary Note K` or grouped `## Supplementary Notes` → `### Supplementary Note SK`):
  - *Bad:* `## Supplementary Note 1 | Extra numbers` or `## Relocated statistics` (never meta-editing labels!)
  - *Good:* `## Supplementary Note 2 | Model-free MMseqs2 replication and sequence-identity decomposition (supports Results §2 and Fig. 2a)`
- **Contextualized archival:** Wrap every `demote_to_supp` excerpt in 1–3 crisp scientific sentences naming the test, cohort, comparator, and takeaway—never paste an orphaned parenthetical dump. Prefer appending to the matching existing section-mapped Note/Table so sequential Note order stays intact.
- **Table hygiene:** Keep every numeric table cell verbatim, preserve exact GFM column counts, keep units in headers, and define abbreviations in footnotes.
- **TOC finalized last:** Update `08_supp_01_00_preamble.md` **last** in Wave 2 so TOC titles and links match finalized headings.
- **Promotions (`supp-curator`, Phase 1):** Default to **`copy_promote`** (source retains full provenance and precision, enforced by `transfer_ledger.py verify`).
