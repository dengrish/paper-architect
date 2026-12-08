# Integrated Lossless Scientific De-Densification Rules (`scidedense`)

*(Loaded ONLY by `chief-editor` and `results-*` agents in `architecture` mode, or by `surgical-editor` when an approved `D-ID` explicitly targets crowding.)* Achieve top-journal narrative clarity and statistical pacing with **100% numeric conservation, zero unapproved loss of claims/controls/caveats, and zero speculative metric-chasing**.

---

## De-Densification Invariants *(on top of the Shared 8-Point Contract in `editorial_protocol.md` §3)*

1. **Exact Statistical Binding & Baseline/Comparator Lock:** Every non-redundant lifted number must live in a cited Supplementary Note/Table, Methods section, `FIGURE_SPEC.md`, or Gate-2-approved `CUT_FINDINGS.md` (`audit_numbers.py --strict-architect` + `transfer_ledger.py verify`), strictly obeying Points 1–8 of [editorial_protocol.md](./editorial_protocol.md) §3.
   - **No cosmetic unwrapping:** Never unwrap Rule-1 parentheticals or invent ranking/glue adjectives (`led by`, `approaching`) solely to lower parenthetical counts.
   - **No compound-subject provenance re-binding:** Never merge `A verb B (qualifier)` into `A and B ... (qualifier)` unless EVERY trailing qualifier/clause (`NS`, `*P*`, follow-on assay) holds for BOTH `A` and `B` (e.g., merging `Model A DNase ... (incremental gain NS), while ATAC ...` into `Model A and Model B DNase ...` falsely binds `NS` and `ATAC` onto Model B).
   - **Actor-bound scalar & subject check:** In any 2-entity comparative clause (`A outperformed B`, `A was inconclusive vs B`), an unlabeled trailing scalar (`at 0.664`) binds grammatically to subject `A`; if it belongs to `B`, name `B` explicitly (`(Model B 0.664)` or `(0.760 vs 0.664)`), and verify grammatical subject equals empirical actor (`Cohort X confirmed Model Y picks`, never `Model Y confirmed`).
   - **No demonstrative scope-anchor deletion or rounded-equality overstatement:** Never delete bounded demonstratives/scope anchors (`those`, `these`, `the three`, `the tested`) turning `none of those X` into universal `any X`/`no X`, and never rewrite rounded display matches (`0.6446` vs `0.6447` → `0.645`) as exact equality (`"had the same 0.645"`).
2. **Valid Precision Rounding, Transfer Precision Matching & Opt-In `IC-*` Reconciliation:** Valid precision rounding (`84.2%` vs. `84.18%`, auto-reconciled by `audit_numbers.py`) is permitted; genuine conflicts (`84.1%` vs. `84.2%`, mismatched `n`, conflicting thresholds) stay untouched as `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]` with exact locations and verbatim quotes. *Only* Gate-2-approved reconciliations against `numbers.json` may update an `IC-*` number (`audit_numbers.py --ic-resolutions <json> --numbers-registry <numbers.json>`).
   - **Transfer precision matching:** When landing a `demote_to_supp` micro-transfer into a higher-precision (e.g., 4-decimal) SI section, **never paste rounded 3-decimal Main Text numbers beside 4-decimal SI numbers where subtraction/arithmetic breaks** (e.g., `0.7232 − 0.698 = 0.0252 ≠ +0.0254`)—flag `[AUTHOR ADVISORY]` or verify higher-precision digits against raw JSON (`numbers.json` / source results) if Gate-2-approved.
3. **Supplement as Primary Numeric Archive:** Route relocated secondary `*P*`-values, sensitivity grids, and subgroup inventories to **Supplement** (validated by `audit_numbers.py --supp` and `audit_numbers.py --strict-partial-drops`) rather than hoarding secondary `*P*`-values in `Methods`.
4. **Acronym Preservation Across Moves & Demotions:**
   - If editing shifts an acronym's earliest occurrence, move its full expansion to the new first Main-Text use.
   - If demoting prose removes the sole Main-Text expansion of an acronym still used bare in `Methods` or `Figure Legends`: retain the expansion in the Main-Text summary (for Legends) or notify `@coordinator` so Wave-2 `Methods` expands it on earliest use.
   - Standalone Tables and Supplementary Notes may locally expand non-universal acronyms; inside `<300w` Main Figure Legends, avoid 1-use acronyms when editing a legend (`sections/figure_legends.md`).
5. **No-Edit-Unless-Defect-Named & Idempotency:** Never force cuts on an already-clear paragraph or section—zero edits on clean prose (`KEEP`) is success. Apply de-densification ONLY on paragraphs/sections scoped by a Gate-2-approved `D-ID`, `T-ID` (`CONDENSE`/`DEMOTE_TO_SUPP`), or active venue hard word cap (`--max-main-words`).

---

## Macro-Structural & Paragraph-Level Story Triage *(Run BEFORE Sentence-Level Cuts in `architecture` Mode)*

Do not default to line-level tightening when whole paragraphs are off-story or section boundaries are broken. Follow the Gate-1 restructuring mode and figure-renumbering policy locked in `MASTER_BLUEPRINT.md` §1 (`spine-locked`, `merge-and-demote`, or `full-rearchitecture`):
- In Phase 1, `results-1..K` tag every body paragraph `CORE` / `KEEP` (essential or already clean), `CONDENSE` (1-sentence qualitative takeaway + Supplement pointer), or `DEMOTE_TO_SUPP` (whole off-story tangent queued via `transfer_ledger.py demote-paragraph` and atomically extracted post-Gate-2 via `transfer_ledger.py execute-demotion`), and state stand-alone / merge / split recommendations for `chief-editor`'s Two-Option Gate 2 (`sections/results.md` §1).

---

## Panel Focus, Anchors & Triage (Rule 1 / Rule 2 / Rule 3)

- **Multi-Panel Focus & Main-Figure Gravity:**
  - **0–3 Main-panel subsections:** Anchor on **1–2 Core Headline Results** with full Rule-1 numbers.
  - **≥4 Main-panel subsections:** Choose in `MASTER_BLUEPRINT.md` between **(a)** logging secondary panels as advisory Extended Data moves (keeping crisp qualitative walkthroughs without breaking existing panel letters when figure renumbering is locked, or proposing reorganization when allowed) OR **(b)** keeping **1 primary quantified contrast per retained panel** and routing sensitivity checks, ablations, secondary splits, and refuted alternatives to Supplement.
  - Every retained Main/Extended Data panel letter keeps a coherent Main-Text anchor, and sole/first-appearance citations or display items stay locked unless paired with approved `renumber_manuscript.py`, Gate-2-approved `demote-paragraph` / figure rearchitecture, **or** a Gate-2-approved `cut_to_archive` (with Cut Ripple notes).
- **Substantive Evidence Preservation (Split & Offload Secondary Details FIRST):** When de-densifying an approved target, split crowded sentences and offload redundant secondary sweeps/replicates BEFORE stripping core quantitative evidence—headline rank-reversal trajectories, win counts (`30/33`, `14/16`), key lower-tail/MHC/moderate-WARN rates, anchor sample sizes, or primary selection-criterion/modality context (e.g., `lowest-*P*`, genomic coordinates)—into vague qualitative summaries (`"more often"`, `"most"`, `"overturned"`).
- **Rule 1 — KEEP in Main Text:** Primary effect size + primary `*P*`-value (or `95% CI`) per headline claim; anchor denominators, coverage fractions (`42/60`), `"from X to Y"` baselines, and direct contrast pairs (`64.2% vs. 41.8%`) once per claim; **falsifications, caveats, and null bounds on retained claims/controls** (`0 of 12`, `0/10 vs. 12/40`, `*P* = 0.41 NS`, borderline `0.05–0.10` `*P*`/CI, wide `95% CI`s, primary-threshold nulls, sub-chance ranges, selection baselines, protocol qualifiers); headline range + omnibus `*P*` when compressing `≥3` subgroup stats; and **≤1 explicit Supplement pointer per de-densified paragraph** (never stack identical pointers).
- **Rule 2 — RELOCATE (`demote_to_supp` or `move` via Transfer Ledger):** Sensitivity analyses, hyperparameter sweeps, ablation ladders, refuted alternatives, ruled-out confounders, secondary subgroup splits (leave a 1-sentence qualitative takeaway stating direction, null/`NS` status, caveat, and the **exact `Supplementary Note`/`Table` pointer holding that *same comparator***—never rely on an adjacent pointer that reports a different comparator or baseline); parallel replicate estimates; secondary metrics/alternate splits for the same test; redundant subgroup `n` when parent denominator is stated; intermediate pipeline/QC cutoffs (`-> Methods`/Supplement); per-subgroup `*P*`-values when `≥3` stack in one sentence (keep 1–2 omnibus/primary `*P*`-values).
- **Rule 3 — DROP ONLY IF Purely Redundant:** Exact immediate same-file, Legend, Table, or Methods duplicates **only** when the dropped token still appears elsewhere in Main, Supplement, or Methods so `audit_numbers.py --strict-architect` exits `0` (never drop a derived percentage like `80.0%` from `16 of 20 (80.0%)` unless `80.0%` already appears elsewhere).

---

## Human-Only Gate-1 Density & Cadence Diagnostics *(NEVER Worker Edit Quotas)*

- **Strict Separation (`HARD_INVARIANTS` vs. `STYLE_DIAGNOSTICS`):** `check_integrity.py --preflight` (and whole-draft audits without `--hard-only`, or explicit `--include-style-diagnostics`) reports the metrics below strictly under **`STYLE_DIAGNOSTICS` (Human-Only; Non-Blocking)** to help the **author and Chief Editor** triage genuine readability bottlenecks at Gate 1—**NEVER as automated worker pass/fail edit quotas!**
  - **Human-Only Density Signals:** `> 4.5` inline `nums/sent` (on `≥ 5` sentences), `≥ 4` content parentheticals, `≥ 3` stacked statistical parens/nested `[...]` or `≥ 3` `*P*`-values in one sentence, `> 1.50` content parens/sentence across a section, or stat-heavy `> 60w` sentences.
  - **Human-Only Cadence Signals:** `mean < 25w` with `≥ 40% ≤ 20w`, `≤ 14w` short-sentence count, `≥ 2` triplets of consecutive `≤ 18w` sentences, `≥ 2` uniform-length 4-sentence runs, and the `POST_ARCHITECT_RESTORE` advisory flag.
- **Worker Rule:** Worker self-checks (`check_integrity.py --section-check` and `check_integrity.py --hard-only`) **omit** these soft style heuristics by default and gate strictly on `HARD_INVARIANTS` (including active hard word caps `--max-main-words`, `--max-abstract-words`, `--max-legend-words`, `--max-ed-legend-words`).
- **Stopping Rule & Rhythm Preservation:** When executing a Gate-2-approved de-densification defect (`D-ID` or `CONDENSE` target), stop as soon as the paragraph reads clearly with Rule-1 evidence intact and Rule-2 clutter archived—never chop prose into telegraph staccato or keep editing to chase a `nums/sent` or `% ≤20w` number. Preserve natural sentence-length variety (`15–35w` mix); let `check_integrity.py` final audit surface any residual `POST_ARCHITECT_RESTORE` cadence advisory for human review.

---

## Archival, Cutting & Copy-Promotion

- **Section-mapped Supplement archival (default):** Land relocated stats + concise narrative context into the matching existing `Supplementary Note` or `Supplementary Table` per [sections/supplement.md](./sections/supplement.md) §2, enforcing Transfer Precision Matching (Invariant #2: never paste rounded 3-decimal Main numbers into 4-decimal SI equations where subtraction breaks).
- **Cutting or reserving findings (`cut_to_archive` → `CUT_FINDINGS.md`):** Workers may propose `cut_to_archive` in Phase 1 for off-thesis, weak/redundant, revision-reserve, or control/caveat-adjacent findings (never auto-cut). `chief-editor` attaches cut category and **4-point Cut Ripple notes**: (a) sole-cited `[N]` refs, (b) sole-cited Fig/panel/Legend (Figure Revision Advisory), (c) sole-cited Supp Note/Table, and (d) sole first-use acronym expansion. Archive/restore formatting follows `sections/supplement.md` §2.
- **Copy-promoting Supplement → Main Text:** Default to **`copy_promote`** (retaining Supplement provenance verbatim), sanitize internal run IDs/code backticks to Main-Text register, and coordinate matching Wave 1B Abstract/Discussion updates.
