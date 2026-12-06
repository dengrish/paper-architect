# Gold-Standard Audit Checklist: Main Tables & Manuscript Backmatter

This checklist is executed by **`chief-editor`** (Phase 3 coherence pass) and
**`methods` Wave 2** (for availability/reproducibility hooks).

> **Hard Data-Cell Immutability Lock:** Main Tables (`07_tables_*.md`,
> `07_table_ed_*.md`) and Backmatter (`06_backmatter_*.md`) are `editable: false`
> by default. **NEVER alter numeric table cells, author names, affiliations,
> grant numbers, or accession codes.** Any factual, formatting, or missing-item
> issue is logged as an `[AUTHOR ADVISORY]` (or routed for explicit user
> approval if a table title / internal run ID needs cleanup).

---

## 1. Main Tables & Extended Data Tables Audit
1. **Title & Caption Clarity:** Every table has a concise, self-contained title stating what cohort/comparison it summarizes (flag leaked internal run IDs like ``model_v3_run01`` or raw file paths as `[AUTHOR ADVISORY]`).
2. **Terminology Alignment ("Banana Rule"):** Column headers, row group names, metric symbols, and model names match Abstract, Results, Figures, and Methods character-for-character.
3. **Units, Sample Sizes & Footnotes:** Units appear cleanly in column headers (`%`, `aa`, `kb`, `ms`), dispersion/error conventions (`SD`, `SEM`, `IQR`, `95% CI`) are explicit, and non-universal abbreviations are defined in a table footnote.
4. **Prose De-Duplication:** Verify Results subsections summarize headline contrasts and point to the Table rather than transcribing rows verbatim.
5. **GFM Table Integrity:** Header, separator, and data rows have identical column counts (`check_integrity.py` reports `0` malformed table rows). Note: `—` used strictly as an N/A placeholder inside GFM table cells is permitted and does not count as a prose em dash.

## 2. Backmatter & Reproducibility Declarations Audit
Verify presence and hygiene of venue-required backmatter blocks (`references/venue_profiles.md`), emitting `[AUTHOR ADVISORY]` for any omission—**never fabricating placeholders or DOIs**:
- **Data availability:** Names public repositories/accessions for raw and processed inputs (flag local workspace paths like `project/src/...` or `scratch/...`!).
- **Code availability:** Names permanent public repository / Zenodo DOI / license for custom computational pipelines (mandatory for *Nature Methods*/*Biotech*/*PLOS Comp. Biol.*).
- **Author contributions:** Present and consistent with venue format (e.g., CRediT roles or initials).
- **Competing interests / Ethics / Funding / Acknowledgements:** Present per venue requirements.
- **Venue-specific blocks:** Flag if missing for active venue (*Cell*: `Key Resources Table` in STAR Methods, `Highlights`, `eTOC blurb`; *PLOS Comp. Biol.*: `Author Summary`, `Running Title ≤50 chars`; *Nature Portfolio*: `Reporting Summary` alignment and `Source Data` references).
- **Internal contradictions:** Flag any sample-size or dataset-count mismatch between Backmatter/Tables and Main Text as `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`.
