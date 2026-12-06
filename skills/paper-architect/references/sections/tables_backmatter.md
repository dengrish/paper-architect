# Audit Checklist: Main Tables & Manuscript Backmatter

Used by **`chief-editor`** (Phase 3 coherence) and **`methods` Wave 2** (reproducibility hooks).

> **Data-Cell Immutability Lock:** Main Tables (`07_tables_*.md`, `07_table_ed_*.md`) and Backmatter (`06_backmatter_*.md`) are `editable: false` by default. **Never alter numeric table cells, author names, affiliations, grant numbers, or accession codes.** Log any issue or missing block as `[AUTHOR ADVISORY]`.

## 1. Main & Extended Data Tables
1. **Title & caption clarity:** Concise, self-contained title naming cohort/comparison; flag leaked internal run IDs (`model_v3_run01`) or local file paths.
2. **Terminology ("Banana Rule"):** Column headers, row labels, symbols, and model names match Abstract, Results, Figures, and Methods verbatim.
3. **Units & footnotes:** Units in column headers (`%`, `aa`, `kb`, `ms`), explicit dispersion (`SD`/`SEM`/`IQR`/`95% CI`), non-universal abbreviations defined in footnotes.
4. **Prose de-duplication & GFM integrity:** Results summarizes contrasts rather than transcribing rows; `0` malformed table rows (`—` as table N/A cell is permitted).

## 2. Backmatter & Reproducibility Declarations (Match `MASTER_BLUEPRINT.md` §1)
Emit `[AUTHOR ADVISORY]` for any omission—never fabricate placeholders or DOIs:
- **Data & Code availability:** Public repositories/accessions/Zenodo DOIs/licenses present (flag local workspace paths like `project/src/...` or `scratch/...`).
- **Standard declarations:** Author contributions, Competing interests, Ethics, Funding, Acknowledgements, plus any venue-required frontmatter/backmatter blocks listed in `MASTER_BLUEPRINT.md` §1 (`Key Resources Table`, `Highlights`, `eTOC`, `Author Summary`, `Reporting Summary`, `Source Data`).
- **Cross-check counts:** Flag sample-size or dataset-count discrepancies vs. Main Text as `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`.
