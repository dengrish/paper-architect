# Gold-Standard Rubric: Supplementary Materials & Extended Data

## Mission & Reader Mental Model
Supplementary Materials are **NOT a dumping ground** for messy leftovers (*PLOS Comp. Biol.* anti-dumping rule). A well-architected Supplement serves two high-value functions:
1. **Lossless, navigable archive** for Rule-2 statistics, sensitivity analyses, ablations, negative-control tables, and derivations relocated from Main Text—organized so any referee can verify every Main-Text claim in seconds.
2. **Talent scout for Main Text:** During Wave 1 Diagnosis (`supp-curator`, strictly read-only in Phase 1), scan Supplementary Notes/Tables for decisive validations, key controls, or high-impact discoveries buried in SI that deserve **`copy_promote`** into thin Main-Text Results subsections.

> **Non-Deletion & Shared Invariants:** Obey `references/scidedense_rules.md` Hard Invariants (Internal Contradiction Protocol). **NEVER** delete pre-existing Supplement numbers, provenance rows, or experiment IDs (unless explicitly cut-promoted into Main Text and verified via `audit_numbers.py --strict-architect`).

---

## Gold-Standard Structural Blueprint

### 1. Full 6-Class Supplementary & Extended Data Taxonomy
Match labels strictly to the active venue (`references/venue_profiles.md`) and never mix naming conventions within one manuscript:

| Compartment | Role & Content | *Nature* / *Nat. Sisters* / *Nat. Methods* | *Nature Communications* | *Science* / *Cell* | *PLOS Comp. Biol.* |
|---|---|---|---|---|---|
| **Extended Data Figures** | Peer-reviewed secondary benchmarks, ablations, negative controls reinforcing Main Figs | `Extended Data Fig. 1..10` *(legends owned by majority-citing `results-i`, ties by first appearance)* | *(not used—use `Supplementary Fig.`)* | *(use `Fig. S1` / `Figure S1`)* | *(use `S1 Fig`)* |
| **Extended Data Tables** | Peer-reviewed high-value summary tables | `Extended Data Table 1..N` *(read-only data cells!)* | *(use `Supplementary Table`)* | *(use `Table S1`)* | *(use `S1 Table`)* |
| **Supplementary Figures** | Additional QC plots, galleries, sensitivity curves | `Supplementary Fig. 1..N` | `Supplementary Fig. 1..N` | `Fig. S1` / `Figure S1` | `S1 Fig` |
| **Supplementary Notes** | Self-contained narratives for relocated analyses, math proofs, replicate breakdowns | `Supplementary Note 1..N` | `Supplementary Note 1..N` | `Supplementary Text S1` / `Note S1` | `S1 Text` |
| **Supplementary Tables** | Exhaustive cohort/database ledgers, sensitivity grids, parameter catalogs | `Supplementary Table 1..M` | `Supplementary Table 1..M` | `Table S1..SM` | `S1 Table..SM` |
| **Source Data / Datasets** | Machine-readable CSV/XLSX workbooks backing figures/tables | `Source Data Fig. K` / `Supplementary Data K` | `Source Data` / `Supplementary Data` | `Data S1` / `Table S1` | `S1 Data` |

*(Note on `renumber_manuscript.py` scope: `--renumber-supp-notes` deterministically renumbers `Supplementary Note 1..N` and `Supplementary Note S1..SN` across H2 and H3 Note headings; Supplementary Tables and Figures are NOT auto-renumbered—preserve existing Table/Figure numbering by archiving into matching existing sections!)*

### 2. Anatomy of Clean Supplementary Notes & Tables
- **Informative, self-contained headings** (works for both flat `## Supplementary Note K` and container-grouped `## Supplementary Notes` → `### Supplementary Note SK`):
  - *Bad:* `## Supplementary Note 1 | Extra numbers` or `## Relocated statistics from de-densification` (**NEVER** use meta-editing headings!)
  - *Good:* `## Supplementary Note 2 | Model-free MMseqs2 replication and sequence-identity decomposition (supports Results §2 and Fig. 2a)`
- **Structured narrative context for archived items:** When absorbing a `demote_to_supp` item from `transfer_ledger.json["verbatim_excerpt"]`, wrap relocated numbers in 1–3 crisp scientific sentences explaining the exact test, cohort, comparator, and takeaway—never paste an orphaned parenthetical list!
- **Table hygiene:** Preserve every numeric table cell verbatim; maintain exact GFM column counts across header, separator, and data rows (`check_integrity.py --section-check` exits `0`); keep units in column headers and define abbreviations in footnotes.
- **Navigation / TOC ownership:** The Supplement preamble/TOC (`08_supp_01_00_preamble.md`) is updated **last** in Wave 2, after all `supp-*` Note/Table headings are finalized, so TOC links and titles stay 100% synchronized.

### 3. Bidirectional Transfer Rules (Integrated `scidedense_rules.md`)
- **Receiving demotions (`demote_to_supp`):**
  - Default to appending into the **matching existing section-mapped Note or Table** so Main-Text sequential Note order stays intact.
  - Pull exact content strictly from `transfer_ledger.json["verbatim_excerpt"]` (never from a live sibling section file!).
  - Verify **100% numeric archival** (all occurrences/multiplicities intact), then run `transfer_ledger.py mark --event received`.
- **Proposing promotions (`copy_promote` — Phase 1 `supp-curator`):**
  - Pitch decisive buried validations/controls via `[TRANSFER-PROPOSE]` on `channel:"main"` naming the target `@results-i`.
  - **Default to `copy_promote`**: retain complete provenance and full precision inside the Supplement (enforced automatically by `transfer_ledger.py verify`).

## Section Completion Checklist
- [ ] Every approved incoming Transfer Ledger `T-ID` is integrated from `verbatim_excerpt` with natural scientific context and marked `RECEIVED`.
- [ ] Zero pre-existing Supplement numbers, rows, or provenance records deleted.
- [ ] Informative scientific headings, explicit Main-Text/Figure back-pointers, consistent venue prefix conventions, and synchronized TOC (final Wave 2 step).
- [ ] Local check clean: `python3 <skill_dir>/scripts/check_integrity.py --section-check --new <owned_file>` exits `0` (`0` malformed GFM tables, `0` unbalanced markup).
