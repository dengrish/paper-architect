# Integrated Lossless Scientific De-Densification Rules (`scidedense`)

*(Loaded ONLY by `chief-editor` and `results-*` agents.)* Achieve top-journal narrative clarity and statistical pacing with **100% numeric conservation and zero unapproved loss of claims, controls, or caveats**.

---

## Hard Invariants

1. **Zero unapproved dropped claims, controls, or caveats.** Every finding, negative control, `NS` flag, sensitivity caveat, baseline, and protocol qualifier stays in the submitted bundle unless explicitly approved by the author at **Gate 2** as `cut_to_archive` into non-submitted `CUT_FINDINGS.md`. Agents **never auto-cut**.
2. **100% numeric conservation, zero mutation & exact binding.** Every non-redundant lifted number must live in a cited Supplementary Note/Table, Methods section, or Gate-2-approved `CUT_FINDINGS.md`, verified by `audit_numbers.py --strict-architect` (passing `--archive`/`--old-archive` when an archive exists) and `transfer_ledger.py verify`.
   - Never collapse distinct thresholds or tests under one shared modifier, `*P*`-value, or `[CI]`.
   - Never replace explicit comparators with vague filler (`"outperformed baselines"` unnamed).
   - Never cosmetically unwrap Rule-1 parentheticals or invent ranking/glue adjectives (`led by`, `approaching`) solely to lower parenthetical counts.
3. **Internal Contradiction Protocol (Never Guess!).** Distinguish valid precision rounding (`84.2%` vs. `84.18%`, auto-reconciled by `audit_numbers.py`) from genuine contradictions (`84.1%` vs. `84.2%`, mismatched `n`, conflicting thresholds). Leave conflicting values untouched and emit `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]` citing exact sections, lines, and verbatim quotes.
4. **Acronym Preservation Across Moves & Demotions:**
   - If editing or moving prose shifts an acronym's earliest occurrence, move the full expansion to the new first Main-Text occurrence.
   - If demoting prose removes the sole Main-Text occurrence of an acronym still used bare in `Methods` or `Figure Legends`: keep the expansion in the Main-Text qualitative summary (when Legends use it) or flag it to `@coordinator` so Wave-2 `Methods` expands it on earliest use (within any Methods cap).
   - Standalone Legends, Tables, and Supplementary Notes may locally expand non-universal acronyms on first use.
5. **Idempotency.** Never force cuts on an already-lean section (`≤ 4.0 nums/sent`, `≤ 1.0 content paren/sent`, clear arc)—zero edits on a clean subsection is success.

---

## Panel Focus, Anchors & Triage (Rule 1 / Rule 2 / Rule 3)

- **Multi-Panel Focus & Main-Figure Gravity:**
  - **0–3 Main-panel subsections:** Anchor on **1–2 Core Headline Results** with full Rule-1 numbers (`~2.5–4.0 nums/sent`).
  - **≥4 Main-panel subsections:** Choose in `MASTER_BLUEPRINT.md` between **(a)** logging secondary panels as advisory Extended Data moves (keeping crisp qualitative walkthroughs without breaking existing panel letters) OR **(b)** keeping **1 primary quantified contrast per retained panel** and routing sensitivity checks, ablations, secondary splits, and refuted alternatives to Supplement.
  - Every retained Main/Extended Data panel letter keeps a coherent Main-Text anchor, and sole/first-appearance citations or display items stay locked unless paired with approved `renumber_manuscript.py` renumbering **or** a Gate-2-approved `cut_to_archive` (logged with Cut Ripple notes).
- **Rule 1 — KEEP in Main Text:** Primary effect size + primary `*P*`-value (or `95% CI`) per headline claim; anchor denominators once per section and direct contrast pairs (`64.2% vs. 41.8%`); **falsifications, caveats, and null bounds on retained claims/controls** (`0 of 12`, `*P* = 0.41 NS`, borderline `0.05–0.10` `*P*`/CI, primary-threshold nulls, sub-chance ranges, selection baselines, protocol qualifiers); and **≤1 explicit Supplement pointer per de-densified paragraph** (never stack identical pointers).
- **Rule 2 — RELOCATE (`demote_to_supp` or `move` via Transfer Ledger):** Sensitivity analyses, hyperparameter sweeps, ablation ladders, refuted alternatives, ruled-out confounders, secondary subgroup splits (leave a 1-sentence qualitative takeaway stating direction, null/`NS` status, caveat, and exact Supplement pointer); parallel replicate estimates; secondary metrics/alternate splits for the same test; redundant subgroup `n` when parent denominator is stated; intermediate pipeline/QC cutoffs (`-> Methods`/Supplement); per-subgroup `*P*`-values when `≥3` stack in one sentence (keep 1–2 omnibus/primary `*P*`-values).
- **Rule 3 — DROP ONLY IF Purely Redundant:** Exact immediate same-file, Legend, Table, or Methods duplicates **only** when the dropped token still appears elsewhere in Main, Supplement, or Methods so `audit_numbers.py --strict-architect` exits `0` (never drop a derived percentage like `80.0%` from `16 of 20 (80.0%)` unless `80.0%` already appears elsewhere).

---

## Density Triggers & Stopping Rule

Flag a non-Abstract body section for de-densification whenever it hits any trigger (or exceeds a venue cap): **`> 4.5` inline numbers/sentence** (on `≥ 5` sentences), **`≥ 4` content parentheticals** or **`≥ 3` stacked statistical parens/nested `[...]`** or **`≥ 3` `*P*`-values** in one sentence, **`> 1.50` content parens/sentence** across a section, or any stat-heavy **`> 60w`** sentence.

**Stop** once each subsection hits its panel-focus target (`≤ 1.0` content paren/sent, `≤ 2` content parens and `≤ 2` `*P*`-values per sentence, `0` sentences `> 60w`) with supporting analyses summarized qualitatively and 100% archived.

---

## Archival, Cutting & Copy-Promotion

- **Section-mapped Supplement archival (default):** Append relocated stats + concise narrative context into the **matching existing `Supplementary Note` or `Supplementary Table`** so Note order stays intact; use descriptive scientific headings on any new Note (never meta-editing titles).
- **Cutting or reserving findings (`cut_to_archive` → `CUT_FINDINGS.md`):** Workers may propose `cut_to_archive` in Phase 1 for any off-thesis, weak/redundant, revision-reserve, or control/caveat-adjacent finding (never auto-cut). `chief-editor` lists each proposal at Gate 2 with its cut category and **4-point Cut Ripple notes**: (a) sole-cited `[N]` refs (archive under `### References` in `CUT_FINDINGS.md` + ask `REFERENCES.md` decision), (b) sole-cited Fig/panel/Legend (Figure Revision Advisory), (c) sole-cited Supp Note/Table (co-archive or flag orphan), and (d) sole first-use acronym expansion (migrate to earliest surviving use). Every entry preserves verbatim prose, numbers, citations, template tokens, and origin for clean restoration (`--archive` / `--old-archive`) or peer-review revision responses.
- **Copy-promoting Supplement → Main Text:** Default to **`copy_promote`** (retaining Supplement provenance verbatim), sanitize internal run IDs/code backticks to Main-Text register, and coordinate matching Wave 1B Abstract/Discussion updates.

