# Integrated Lossless Scientific De-Densification Rules (`scidedense`)

*(Loaded ONLY by `chief-editor` and `results-*` agents.)* Achieve top-journal narrative clarity and statistical pacing with **100% numeric conservation and zero unapproved loss of claims, controls, or caveats**.

---

## De-Densification Invariants *(on top of the Shared 8-Point Semantic-Preservation & Anti-Inflation Contract in `editorial_protocol.md` §3)*

1. **Exact Statistical Binding & Baseline/Comparator Lock:** Every non-redundant lifted number must live in a cited Supplementary Note/Table, Methods section, `FIGURE_SPEC.md`, or Gate-2-approved `CUT_FINDINGS.md` (`audit_numbers.py --strict-architect [--figure-spec ...] [--supp ...]` + `transfer_ledger.py verify`). Every cut or compression MUST obey Points 1–8 of the **Shared 8-Point Semantic-Preservation & Anti-Inflation Contract** in [editorial_protocol.md](./editorial_protocol.md) §3 (zero comparator/baseline/denominator/CI drops, operation zeugma, subset-label collapse, `*P*`/estimand misbinding, orphaned metric promises, antecedent-ripple breaks, editorial inflation, or polarity/unit drops).
   - **No cosmetic unwrapping:** Never unwrap Rule-1 parentheticals or invent ranking/glue adjectives (`led by`, `approaching`) solely to lower parenthetical counts.
2. **Valid Precision Rounding, Genuine Conflicts & Opt-In `IC-*` Reconciliation:** Valid precision rounding (`84.2%` vs. `84.18%`, auto-reconciled by `audit_numbers.py`) is permitted; genuine conflicts (`84.1%` vs. `84.2%`, mismatched `n`, conflicting thresholds) stay untouched and are logged as `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]` with exact sections, lines, and verbatim quotes. *Only* when the author explicitly approves reconciliation at Gate 2 against a verified registry (`numbers.json`) may an `IC-*` number be updated, whitelisted via `audit_numbers.py --ic-resolutions <json> --numbers-registry <numbers.json>`.
3. **Supplement as Primary Numeric Archive:** Route relocated secondary `*P*`-values, sensitivity grids, and subgroup inventories to **Supplement** (validated by `audit_numbers.py --supp` and `NOT in supp` partial-drop gating via `--strict-partial-drops`) rather than letting `Methods` hoard dozens of secondary `*P*`-values.
4. **Acronym Preservation Across Moves & Demotions:**
   - If editing/moving prose shifts an acronym's earliest occurrence, move the full expansion to the new first Main-Text occurrence.
   - If demoting prose removes the sole Main-Text occurrence of an acronym still used bare in `Methods` or `Figure Legends`: keep the expansion in the Main-Text qualitative summary (for Legends) or flag it to `@coordinator` so Wave-2 `Methods` expands it on earliest use.
   - Standalone Tables and Supplementary Notes may locally expand non-universal acronyms on first use; inside `<300w` Main Figure Legends, ban 1-use acronyms (`sections/figure_legends.md`).
5. **Idempotency:** Never force cuts on an already-lean section (`≤ 4.0 nums/sent`, `≤ 1.0 content paren/sent`, clear arc)—zero edits on a clean subsection is success.

---

## Macro-Structural & Paragraph-Level Story Triage *(Run BEFORE Sentence-Level Cuts)*

Do not default to within-section line tightening when whole paragraphs are off-story or section boundaries are broken. Respect the Gate-1 `--restructure-mode` and `--figure-renumber-policy` locked in `passport.json` / `MASTER_BLUEPRINT.md` §1: `spine-locked` (with `--figure-renumber-policy locked`) preserves section count/order and figure spine; `merge-and-demote` *(recommended whenever Main `>3,200w` or tangents exist)* uses `manifest_ops.py merge-sections` / `split-section` and `transfer_ledger.py demote-paragraph` / `execute-demotion` while preserving rendered figure order unless approved; `full-rearchitecture` (`--figure-renumber-policy allowed`) permits full section and figure reorganization at Gate 2.

In Phase 1, every `results-1..K` worker tags **every** body paragraph (and `chief-editor` compiles Main Results & Discussion into `MASTER_BLUEPRINT.md` §4):
- **`CORE` / `KEEP`:** Essential to the central thesis—retain in Main Text (`KEEP` when already clean and below density triggers for idempotent convergence).
- **`CONDENSE`:** Keep a 1-sentence qualitative takeaway + Supplement pointer in Main; relocate secondary numbers/details via Transfer Ledger.
- **`DEMOTE_TO_SUPP`:** Whole off-story tangent or secondary audit—register via `transfer_ledger.py demote-paragraph` (which extracts the verbatim paragraph without editing `sections/` and scans citation, display-anchor, and acronym ripples automatically for Gate-2 Option B review), then atomically remove and mark `sent` post-Gate-2 via `transfer_ledger.py execute-demotion`.

---

## Panel Focus, Anchors & Triage (Rule 1 / Rule 2 / Rule 3)

- **Multi-Panel Focus & Main-Figure Gravity:**
  - **0–3 Main-panel subsections:** Anchor on **1–2 Core Headline Results** with full Rule-1 numbers (`~2.5–4.0 nums/sent`).
  - **≥4 Main-panel subsections:** Choose in `MASTER_BLUEPRINT.md` between **(a)** logging secondary panels as advisory Extended Data moves (keeping crisp qualitative walkthroughs without breaking existing panel letters when `--figure-renumber-policy locked`, or proposing figure reorganization when `--figure-renumber-policy allowed`) OR **(b)** keeping **1 primary quantified contrast per retained panel** and routing sensitivity checks, ablations, secondary splits, and refuted alternatives to Supplement.
  - Every retained Main/Extended Data panel letter keeps a coherent Main-Text anchor, and sole/first-appearance citations or display items stay locked unless paired with approved `renumber_manuscript.py` renumbering, Gate-2-approved `demote-paragraph` / figure rearchitecture, **or** a Gate-2-approved `cut_to_archive` (logged with Cut Ripple notes).
- **Rule 1 — KEEP in Main Text:** Primary effect size + primary `*P*`-value (or `95% CI`) per headline claim; anchor denominators, coverage fractions (`58/104`), `"from X to Y"` baselines, and direct contrast pairs (`64.2% vs. 41.8%`) once per claim; **falsifications, caveats, and null bounds on retained claims/controls** (`0 of 12`, `0/8 vs 13/70`, `*P* = 0.41 NS`, borderline `0.05–0.10` `*P*`/CI, wide `95% CI`s, primary-threshold nulls, sub-chance ranges, selection baselines, protocol qualifiers); headline range + omnibus `*P*` when compressing `≥3` subgroup stats; and **≤1 explicit Supplement pointer per de-densified paragraph** (never stack identical pointers).
- **Rule 2 — RELOCATE (`demote_to_supp` or `move` via Transfer Ledger):** Sensitivity analyses, hyperparameter sweeps, ablation ladders, refuted alternatives, ruled-out confounders, secondary subgroup splits (leave a 1-sentence qualitative takeaway stating direction, null/`NS` status, caveat, and exact Supplement pointer); parallel replicate estimates; secondary metrics/alternate splits for the same test; redundant subgroup `n` when parent denominator is stated; intermediate pipeline/QC cutoffs (`-> Methods`/Supplement); per-subgroup `*P*`-values when `≥3` stack in one sentence (keep 1–2 omnibus/primary `*P*`-values).
- **Rule 3 — DROP ONLY IF Purely Redundant:** Exact immediate same-file, Legend, Table, or Methods duplicates **only** when the dropped token still appears elsewhere in Main, Supplement, or Methods so `audit_numbers.py --strict-architect` exits `0` (never drop a derived percentage like `80.0%` from `16 of 20 (80.0%)` unless `80.0%` already appears elsewhere).

---

## Density Triggers & Stopping Rule

Flag a non-Abstract body section for de-densification whenever it hits any trigger (or exceeds a venue cap): **`> 4.5` inline numbers/sentence** (on `≥ 5` sentences), **`≥ 4` content parentheticals** or **`≥ 3` stacked statistical parens/nested `[...]`** or **`≥ 3` `*P*`-values** in one sentence, **`> 1.50` content parens/sentence** across a section, or any stat-heavy **`> 60w`** sentence.

**Stop** once each subsection hits its panel-focus target (`≤ 1.0` content paren/sent, `≤ 2` content parens and `≤ 2` `*P*`-values per sentence, `0` sentences `> 60w`) with supporting analyses summarized qualitatively and 100% archived.
- **Post-Compression Cadence Guard:** Splitting `>60w` walls must **not** turn prose into choppy telegraph sequences (`mean < 25w` with `≥40% ≤20w`, `≥2` triplets of consecutive `≤18w` sentences, or `≥2` uniform-length 4-sentence runs). Preserve natural rhythm variation (`15–35w` mix) and let `check_integrity.py` flag any residual staccato scars for `/paper-polish` (`POST_ARCHITECT_RESTORE`).

---

## Archival, Cutting & Copy-Promotion

- **Section-mapped Supplement archival (default):** Land relocated stats + concise narrative context into the matching existing `Supplementary Note` or `Supplementary Table` so Note order stays intact; follow [sections/supplement.md](./sections/supplement.md) §2 for informative headings, target markup normalization, anti-`>300w`-wall landing, and full-Supplement stale-panel / Guide audits.
- **Cutting or reserving findings (`cut_to_archive` → `CUT_FINDINGS.md`):** Workers may propose `cut_to_archive` in Phase 1 for any off-thesis, weak/redundant, revision-reserve, or control/caveat-adjacent finding (never auto-cut). `chief-editor` lists each proposal at Gate 2 with its cut category and **4-point Cut Ripple notes**: (a) sole-cited `[N]` refs, (b) sole-cited Fig/panel/Legend (Figure Revision Advisory), (c) sole-cited Supp Note/Table, and (d) sole first-use acronym expansion. Archive/restore formatting follows `sections/supplement.md` §2.
- **Copy-promoting Supplement → Main Text:** Default to **`copy_promote`** (retaining Supplement provenance verbatim), sanitize internal run IDs/code backticks to Main-Text register, and coordinate matching Wave 1B Abstract/Discussion updates.

