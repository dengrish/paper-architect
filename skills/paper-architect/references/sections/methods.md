# Rubric: Methods / Online Methods / STAR Methods

Methods must enable a computational biologist to **reproduce every dataset, algorithm, statistical test, and control unambiguously** without narrative clutter.

> **No-Fabrication Rule:** Never invent hyperparameters, software versions, random seeds, hardware specs, or accessions—log omissions as `[AUTHOR ADVISORY]`.

## 1. Results-Mirrored Structure & Venue Formats
Order foundational inputs first, then subsections mirroring finalized Wave 1A Results (approved reorders run via `manifest_ops.py reorder` at Gate 2):
1. **Data sources, cohorts, taxonomy & provenance** (accessions, vintages, inclusion/exclusion, deduplication)
2. **Quality control & preprocessing** (filtering thresholds, normalization, harmonization, contamination removal)
3. **Representations, model architectures & algorithms** (equations, losses, regularization, training)
4. **Validation, splitting & leakage controls** (grouped CV, homology/clade deduplication, held-out cohorts, negative controls)
5. **Statistical analyses & multiple-testing correction** (exact tests, two-sided defaults, cluster/phylogenetic corrections, bootstrap/permutation counts, FDR/Bonferroni)
6. **Software, compute & reproducibility** (exact versions, seeds, hardware/runtime)

- **Hybrid wet-lab + computational papers:** Keep experimental assays (strains, cell lines, media, assay/DMS/sequencing protocols) partitioned cleanly from computational modeling/statistics.
- ***Cell* STAR Methods:** Map to `Resource availability`, `Key resources table` (flag `[AUTHOR ADVISORY]` if missing), `Experimental model and study participant details`, `Method details`, and `Quantification and statistical analysis`.
- ***Nature* bold-lead-in Methods (`**Bold lead-in.**` without `###`):** Preserve native bold lead-ins unless `MASTER_BLUEPRINT.md` explicitly approves converting to `###`.

## 2. Precision, Reproducibility, `IC-*` Scanning & Wave-2 Rules
- **Equations & statistical notation:** Keep `$...$`/`$$...$$` semantics immutable; define every symbol and specialist Main-Text abbreviation on first use matching Results/Figures verbatim ("Banana Rule"); keep `n` vs `N`, `r` vs `ρ`, `R²`, one- vs two-sided tests, `q` vs Bonferroni, `pp` vs `%`, and explicit `SD`/`SEM`/`IQR`/`95% CI` with `±` disambiguated.
- **Supplement as primary numeric archive:** Methods documents *how* tests and estimators were defined—route relocated secondary `*P*`-values and sensitivity tables to **Supplement** (`audit_numbers.py --supp`, `--figure-spec`) rather than hoarding them in Methods.
- **Mandatory Methods `IC-*` internal-contradiction scan:** Cross-check Methods numbers, thresholds, cohort counts, and estimator `*P*`-values against finalized Results, Legends, and Supplement. When distinct valid tests appear across sections (e.g., Fisher exact vs. cluster-robust vs. permutation `*P*`), **label each estimator explicitly** so readers never mistake them for contradictions. Leave genuine unresolved numeric conflicts untouched as `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`—apply numeric reconciliations *only* when Gate-2-approved via `audit_numbers.py --ic-resolutions <json> --numbers-registry <numbers.json>`.
- **Identifier hygiene:** Use canonical tool/model names (`MASTER_BLUEPRINT.md` §3); flag or clean leaked local paths (`scratch/...`, `project/src/...`) respecting `verify_*.py`.
- **DOME / Nature-ML & Artifact `[AUTHOR ADVISORY]` check (flag only):** Log if missing: database vintages, exact package & pretrained-checkpoint versions/IDs, pretraining-corpus homology/date leakage bounds & train/val/test split manifests, random seeds, post-selection vs. prospective evaluation disclosure, comparative hardware parity (same CPU/GPU/threads, wall-clock vs. CPU time) on runtime/memory benchmarks, immutable archival DOIs (Zenodo/Software Heritage for code & model weights, not mutable GitHub alone), and AI/LLM-use disclosure placement in Methods (if substantive AI/LLM assistance was used). Cross-check references to Backmatter Data/Code/Weights declarations.
- **Readability, scope & acronyms:** Past tense; edit ONLY paragraphs scoped by approved `D-ID`s, `T-ID`s, or Blueprint §2 defects (split procedural walls only when flagged as a concrete defect—never chase soft `>60w` style metrics across already-clear prose); obey the Shared 8-Point Contract (`../editorial_protocol.md` §3) and run the `--word-diff` self-check + Hard-Invariants-Only `check_integrity.py --section-check` before `[done]`; if Wave 1 demoted an acronym's sole Main-Text expansion while Methods uses it bare, expand it on earliest Methods use (within any Methods word cap).
- **Late Wave-2 discoveries:** Never propose or perform unapproved mid-Wave-2 cross-section moves—log unexpected Results/Intro leaks or Methods-cap overruns as `[AUTHOR ADVISORY]` (or escalate to `@coordinator`).
