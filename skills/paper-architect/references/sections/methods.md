# Gold-Standard Rubric: Methods / Online Methods / STAR Methods

## Mission & Reader Mental Model
The Methods section enables a competent computational biologist to **reproduce the datasets, algorithms, statistical tests, and controls cleanly and unambiguously** without wading through narrative prose or reverse-engineering ambiguous notation.

> **No-Fabrication & Shared Invariants:** Obey `references/scidedense_rules.md` Hard Invariants (Assumed-Correct Findings, Internal Contradiction Protocol). **NEVER** invent missing hyperparameters, software versions, random seeds, hardware specs, or accessions—log omissions as `[AUTHOR ADVISORY]`.

---

## Gold-Standard Structural Blueprint

### 1. Ordering Mirrored to Finalized Results (plus Hybrid & STAR Methods Formats)
Arrange Methods subsections so foundational inputs come first, followed by subsections in the **exact order of the finalized Wave 1A Results** (note: `manifest_ops.py reorder` handles approved reordering at Gate 2):
1. **Data sources, cohorts, taxonomy & provenance** (accessions, vintages, inclusion/exclusion criteria, deduplication)
2. **Quality control & preprocessing** (filtering thresholds, normalization, harmonization, contamination removal)
3. **Representations, model architectures & algorithmic formulations** (mathematical definitions, loss functions, regularization, training protocols)
4. **Validation, splitting & leakage controls** (grouped CV, homology/clade deduplication, held-out external cohorts, negative controls)
5. **Statistical analyses & multiple-testing correction** (exact test names, two-sided defaults, cluster-robust/phylogenetic corrections, bootstrap/permutation counts, FDR/Bonferroni rules)
6. **Software, compute & reproducibility declarations** (exact package versions, seeds, compute hardware/runtime)

- **Hybrid wet-lab + computational papers:** Partition experimental assays (strains, media, DMS/plaque protocols, sequencing prep) cleanly from computational modeling/statistics rather than interleaving wet-lab buffers inside neural-network sections.
- ***Cell* STAR Methods:** Map cleanly to `Resource availability`, `Key resources table` (flag as `[AUTHOR ADVISORY]` if missing), `Experimental model and study participant details`, `Method details`, and `Quantification and statistical analysis`.
- ***Nature* bold-lead-in Methods (`**Bold lead-in.**` without `###` headings):** Preserve venue-native bold lead-in paragraph formatting when the baseline uses it—do NOT force conversion into `###` subheadings unless approved in `MASTER_BLUEPRINT.md`.

### 2. Mathematical, Statistical & Code-Identifier Precision
- **Equation immutability:** Never alter `$...$` or `$$...$$` math semantics; ensure every symbol in an equation is defined immediately upon introduction and matches Results/Figures character-for-character ("Banana Rule").
- **Statistical disambiguation:** Keep exact distinctions explicit (`n` vs `N`, Pearson `r` vs Spearman `ρ`, `R²` definition, one- vs two-sided tests, exact *P*-value notation, FDR `q` vs Bonferroni, percentage points `pp` vs `%`, and explicit `SD`/`SEM`/`IQR`/`95% CI` whenever `±` appears).
- **Code/identifier hygiene:** Keep canonical publication tool/model names consistent; relocate or flag raw local paths (`scratch/...`, `project/src/...`) and internal run hashes where appropriate (respecting `verify_*.py` locks).
- **DOME / Nature-ML Reproducibility `[AUTHOR ADVISORY]` Checklist (Flag Only, Never Fabricate!):**
  Flag in your `[done]` report if any of these are absent from the draft: database snapshot dates/vintages, exact software/package versions, train/test leakage-control criteria, random seeds, post-selection vs. prospective evaluation disclosure, or public code/data repository DOIs.
- **Readability hygiene:** Past tense (passive voice acceptable where actor is irrelevant); break up `>60w` wall-of-text procedural sentences into crisp sequential steps; zero prose em dashes (`—`) or spaced en dashes (` – `).

### 3. Wave-2 Transfer & Word-Budget Rules
- **Gate-2 approved transfers (`transfer_ledger.json`):** Integrate every approved incoming algorithmic formula, QC cutoff, or parameter detail from `transfer_ledger.json["verbatim_excerpt"]` (never from a live sibling file!) and mark `RECEIVED`.
- **Late transfer discoveries in Wave 2:** Because Wave 1 (`intro`, `results`, `discussion`) has already settled by Wave 2, **do NOT attempt unapproved mid-Wave-2 `transfer_ledger.py mark` calls**! If you discover an unbudgeted block of empirical Results, Intro background, or an oversized table exceeding a strict Methods word cap (e.g., *Nature* ≤ 3,000w), log it in `@coordinator [done]` as `[AUTHOR ADVISORY]` or escalate to `@coordinator` for a mini Gate-2b decision.
- **Acronym continuity:** If Wave 1 moved an acronym's sole Main-Text occurrence out of Results while Methods still uses it bare, expand it on its earliest Methods occurrence (within any Methods word cap).

## Section Completion Checklist
- [ ] Subsection order, headings, terminology, and math symbols align 100% with finalized Wave 1A Results & Figures.
- [ ] Every approved incoming Transfer Ledger `T-ID` is integrated from `verbatim_excerpt` and marked `RECEIVED`.
- [ ] Zero fabricated parameters, software versions, seeds, or DOIs (genuine omissions logged as `[AUTHOR ADVISORY]`).
- [ ] Local check clean: `python3 <skill_dir>/scripts/check_integrity.py --section-check --new <owned_file>` exits `0`; respects Methods word cap and local `verify_*.py` locks; zero prose em dashes (`—`).
