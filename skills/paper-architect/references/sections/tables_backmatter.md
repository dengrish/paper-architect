# Audit Checklist: Main Tables & Manuscript Backmatter

Used by **`chief-editor`** (Phase 1 Blueprint & Phase 3 coherence) and Wave-2 **`backmatter-*`** workers (§2).

> **Immutability Locks:**
> - **Main Tables (`07_table*_*.md`) — Data-Cell Immutability Lock:** `editable: false` by default. **Never alter numeric table cells.** Log any issue or discrepancy as `[AUTHOR ADVISORY]`.
> - **Backmatter (`06_backmatter_*.md`) — Backmatter Lock (Default `editable: true`, `lock_mode: "backmatter_lock"`):** `split_manuscript.py` defaults Backmatter to `editable: true` under **Backmatter Lock** (toggleable via `manifest_ops.py set-editable --run-dir <run_dir> --role backmatter --editable true|false`, or hard-locked upfront via `split_manuscript.py --lock-backmatter`). Workers may fix prose clarity, `>60w` sentence splits, banned punctuation (`—`, ` – `), and UK/US spelling alignment ONLY; **NEVER alter author names, affiliations, grant numbers, URLs, DOIs, accession codes, repository paths, or `{{placeholder}}` tokens.** Verify every edited Backmatter file with `check_integrity.py --section-check` (which audits Backmatter prose directly).

## 1. Main & Extended Data Tables
1. **Title & caption clarity:** Concise, self-contained title naming cohort/comparison; flag leaked internal run IDs (`model_v3_run01`) or local file paths.
2. **Terminology ("Banana Rule"):** Column headers, row labels, symbols, and model names match Abstract, Results, Figures, and Methods verbatim.
3. **Units & footnotes:** Units in column headers (`%`, `aa`, `kb`, `ms`), explicit dispersion (`SD`/`SEM`/`IQR`/`95% CI`), non-universal abbreviations defined in footnotes.
4. **Prose de-duplication & GFM integrity:** Results summarizes contrasts rather than transcribing rows; `0` malformed table rows (`—` as table N/A cell is permitted).

## 2. Backmatter & Reproducibility Declarations (Match `MASTER_BLUEPRINT.md` §1)
Emit `[AUTHOR ADVISORY]` for any omission—never fabricate placeholders or DOIs:
- **Data, Code & Model-Weight Availability:** Public dataset accessions, immutable release-tag archival DOIs (Zenodo / Software Heritage—flag mutable GitHub URLs alone), pretrained model weights/checkpoints + licenses, exact train/val/test split manifests, and controlled-access / human / pathogen / IRB / dual-use access-tier statements where applicable (flag local workspace paths like `project/src/...` or `scratch/...`).
- **Standard & Venue Declarations:** Author contributions, Competing interests, Ethics, Funding, Acknowledgements, plus any venue-required frontmatter/backmatter blocks in `MASTER_BLUEPRINT.md` §1 (`Key Resources Table`, `Highlights`, `eTOC`, `Author Summary`, `Graphical Abstract`, `Source Data`, and `Reporting Summary` alignment on sample sizes, exclusions, blinding, and software versions).
- **Cross-check counts:** Flag sample-size or dataset-count discrepancies vs. Main Text as `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`.
