# Integrated Lossless Scientific De-Densification Rules (`scidedense`)

These rules govern statistical density and Main-Text ↔ Supplement conservation
inside `/paper-architect`. Every `results-*`, `abstract`, `discussion`,
`supp-*`, `chief-editor`, and `integrity-auditor` agent must follow them
whenever redistributing numeric density across Main Text, Extended Data,
Supplementary Notes/Tables, Methods, and Figure Legends.

## Purpose

Achieve top-journal (*Nature* / *Science* / *Cell* / *Nature Methods* / *Nature
Biotechnology*) narrative clarity and statistical pacing with **100% numeric
conservation and zero loss of scientific claims, controls, or caveats**.

---

## Hard Invariants

1. **Zero unapproved dropped claims, controls, or caveats.** Every finding,
   negative control, `NS` flag, sensitivity caveat, baseline, and protocol
   qualifier stays in the submitted manuscript bundle unless the author
   explicitly approves moving it out via **Gate-2 `cut_to_archive`** into a
   non-submitted archive file (`CUT_FINDINGS.md`). Agents **never auto-cut**.
2. **100% numeric conservation, zero mutation & exact binding.** Every
   non-redundant lifted number must live in a cited Supplementary Note/Table,
   Methods section, or (for Gate-2-approved cuts) the non-submitted
   `CUT_FINDINGS.md` archive, verified programmatically by
   `scripts/audit_numbers.py --strict-architect` (passing `--archive` /
   `--old-archive` when an archive exists; zero unaccounted drops AND zero
   novel unsourced/mutated tokens) and `scripts/transfer_ledger.py verify`.
   - Never collapse distinct thresholds or statistical tests under one shared
     modifier, `*P*`-value, or `[CI]`.
   - Never replace explicit comparators with vague filler (`"outperformed baselines"`
     without naming the comparator).
   - Never cosmetically unwrap Rule-1 parentheticals or invent ranking/glue
     adjectives (`led by`, `approaching`) solely to lower parenthetical counts.
3. **Internal Contradiction Protocol (Never Guess!).**
   - Distinguish **valid precision rounding** (`84.2%` in Abstract/Main vs.
     `84.18%` in Table/Supplement—automatically reconciled by `audit_numbers.py`)
     from **genuine contradictions** (`84.1%` vs. `84.2%`, mismatched `n`,
     conflicting thresholds).
   - When an internal contradiction is spotted across sections, **never guess or
     silently overwrite either value**: leave both values untouched and emit
     `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]` citing exact sections, lines,
     and verbatim quotes (surfaced at Gate 2 and in the Final Editorial Report).
4. **Abstract / Discussion Pre-Trim Conservation Rule.**
   - Never delete a number from `Abstract` or `Discussion` during Wave 1B unless
     it already appears verbatim (or at higher precision) in `Results`,
     `Tables`, `Methods`, or `Supplement`.
   - Any Abstract-unique or Discussion-unique number slated for trimming (e.g.,
     a Move 1–3 background figure or literature stat) MUST be flagged in **Phase
     1 Diagnosis** and registered as an approved `move` in
     `transfer_ledger.json` (`abstract -> intro`, `abstract -> results_XX`,
     etc.) *before* Gate 2; otherwise keep it in place.
5. **Voice, Punctuation, Acronyms, Spelling & Citations Lock.**
   - **Zero prose em dashes (`—`) and spaced parenthetical en dashes (` – `)**
     in all edited prose sections (GFM table N/A `—` cells are exempt).
     **Never replace dashes with parentheses.**
   - Keep en dashes (`–`) for ranges/intervals/compounds, Unicode minus (`−`),
     inline citations attached to claims, and `$...$`/`$$...$$` math spans and
     canonical shorthand/backticked symbols still used in Legends.
   - **Unified UK/US spelling:** Lock one spelling variety at Gate 1 (default:
     draft's dominant variety unless the user explicitly opts into venue
     conversion) and enforce 100% consistency across Main Text, Methods,
     Legends, and Supplement.
   - **Acronym preservation across moves/demotions:**
     - If editing or moving a paragraph shifts an acronym's **first expansion**,
       move the full expansion to the new earliest Main-Text occurrence.
     - If trimming a single-use acronym from `Abstract`, verify `Main Text`
       still expands it on first use.
     - If demoting prose removes the sole Main-Text occurrence of an acronym
       still used bare in `Methods` or `Figure Legends`: keep the expansion in
       the Main-Text qualitative summary (when Legends use it) or coordinate via
       `chief-editor` to move the first expansion to its earliest `Methods`
       occurrence (respecting any `Methods` word cap).
     - Standalone Figure Legends, Main Tables, and Supplementary Notes may
       locally expand non-universal acronyms on first use.
6. **Idempotency.** Never force cuts on an already-lean section (`≤ 4.0 nums/sent`,
   `≤ 1.0 content paren/sent`, clear narrative arc)—zero edits on a clean
   subsection is success.

---

## Two-Tier Multi-Panel Focus Rule & Main-Figure Gravity

Apply this rule when designing each Results subsection in `MASTER_BLUEPRINT.md`:

- **0-panel (text/Table/ED-only) or 1–3 Main-panel subsections:** Anchor the
  prose on **1–2 Core Headline Results** quantified with full Rule-1 numbers
  (`~2.5–4.0 nums/sent`, `≤ 1.0 content paren/sent`).
- **≥4 Main-panel subsections:** Choose explicitly in `MASTER_BLUEPRINT.md`
  between:
  - **(a) Extended Data recommendation:** Log secondary panels as advisory
    Extended Data moves (without breaking existing panel letters during prose
    restructuring!) and keep crisp qualitative walkthroughs for those panels
    until figures regenerate, OR
  - **(b) One core contrast per retained Main panel:** Keep **1 primary
    quantified contrast per retained Main Figure panel**, while relocating all
    sensitivity checks, ablations, secondary subgroup splits, and refuted
    alternatives to the Supplement.
- **Main-Figure gravity:** Every dedicated Main Figure panel (and every
  baseline-cited panel letter `a`, `b`, `c` defined in Main/Extended Data
  Legends) retains a coherent Main-Text anchor. Never edit binary figure files
  or silently drop panel citations—log structural figure/panel redesigns in the
  **Figure Revision Advisories** section of the Final Editorial Report.
- **Display-item & citation order lock:** Never delete the sole or
  first-appearance Main-Text citation to a reference or display item unless
  explicitly paired with approved `renumber_manuscript.py` renumbering in
  `MASTER_BLUEPRINT.md`.

---

## Triage Rules: Keep vs. Relocate vs. Drop

### 1. KEEP in Main Text (Rule 1)
*(Applied to the 1–2 Core Headline Results per 0–3 panel subsection, or 1 core
contrast per retained panel in ≥4 panel subsections)*:
- Primary effect size + primary *P*-value (or 95% CI) per headline claim.
- Anchor denominators once per section (cohorts, samples, clades) and direct
  contrast pairs (`64.2% vs. 41.8%`, `18 of 20 vs. 5 of 20`).
- **Falsifications, caveats, and null bounds on core claims/controls:**
  `0 of 12`, `*P* = 0.41 NS`, borderline `0.05–0.10` *P*, primary-threshold
  nulls, sub-chance ranges, per-unit caveats, headline endpoints, borderline
  95% CI without *P*, selection baselines, and protocol qualifiers.
- **One explicit Supplement pointer per de-densified paragraph** pointing to
  the exact `Supplementary Note K` or `Supplementary Table K` (never stack
  duplicate identical pointers in the same paragraph).

### 2. RELOCATE to Supplementary Note / Table (or Methods) (Rule 2)
*Always paired with a Transfer Ledger `T-ID` (`demote_to_supp` or `move`):*
- Supporting sensitivity analyses, hyperparameter sweeps, ablation ladders,
  refuted alternative explanations, ruled-out confounders, and secondary
  subgroup splits → leave a **1-sentence (or crisp clause) qualitative takeaway**
  in Main Text stating direction, null/`NS` status, scope/caveat, and exact
  Supplement pointer.
- Parallel replicate estimates/*P*-values (keep the concise replication
  statement in Main Text).
- Secondary metrics or alternate splits for the exact same test.
- Subgroup `n = ...` unneeded for power when parent denominator is stated.
- Intermediate pipeline/QC cutoffs → transfer to `Methods` (or Supplement).
- Per-subgroup *P*-values when `≥ 3` *P*-values stack in one sentence (keep
  1–2 omnibus/primary *P*-values in Main Text).

### 3. DROP ONLY IF Purely Redundant (Rule 3)
- Arithmetic duplicates (`16 of 20 (80.0%)` → `16 of 20`) **only** when the
  dropped token already exists in (or is archived into) the Supplement or same
  file so `audit_numbers.py --strict-architect` exits `0`.
- Exact same-file duplicates already stated in the immediately preceding
  sentence, a cited Figure Legend, Table, or Methods.

---

## Absolute Density Triggers & Stopping Rule

Flag a paragraph or section for de-densification whenever it hits any trigger
(or exceeds a venue word cap):

- **Section numeric overload:** Any non-Abstract body section (`≥ 5` sentences)
  averages **`> 4.5` inline numbers/sentence**.
- **Parenthetical pile-up:** `≥ 4` content parentheticals in one sentence
  (excluding standalone acronyms and pure Fig/Table/Note pointers), `≥ 3`
  stacked statistical parentheticals / nested `[...]`, or `> 1.50` content
  parentheticals/sentence across a section.
- **Stacked *P*-values:** `≥ 3` *P*-values or parallel replicate stats in one
  sentence.
- **Overlong stat-heavy sentence:** `> 60` words due to embedded secondary
  statistics, or requiring more than two pauses read aloud.

**Stopping rule:** Stop once each Results subsection anchors on its approved
Core Headline Results (`~2.5–4.0` nums/sent for 0–3 panel subsections, or ~1–2
core contrasts per retained panel for 4–6 panel subsections; `≤ 1.0` content
paren/sent; `≤ 2` content parens and `≤ 2` *P*-values per sentence; `0`
sentences `> 60w`), with supporting analyses summarized qualitatively and 100%
archived in the Supplement.

---

## Archival, Promotion & Local Verifier Rules

- **Section-mapped Supplement archival (default):** Append relocated statistics
  and concise narrative context into the **matching existing `Supplementary
  Note` or `Supplementary Table`** so sequential Main-Text Note order stays
  intact—never cite an out-of-order `Supplementary Note N+1` in Results §1
  unless coordinated renumbering is approved.
- **Brand-new Supplement or new Note:** Coordinator registers a brand-new
  `SUPPLEMENTARY.md` (or new `Supplementary Note`) via `scripts/manifest_ops.py`
  at **Gate 2** before Wave 1A begins, using descriptive scientific headings
  (never meta-editing headings like *"Relocated during de-densification"*).
- **Cutting or reserving findings (`cut_to_archive` → `CUT_FINDINGS.md`):**
  During Phase 1, workers may propose cutting or parking findings outside the
  submitted manuscript bundle (e.g., `off-thesis`, `redundant`,
  `weak/underpowered`, `saved-for-revision`, or `control/caveat-adjacent`
  analyses) by proposing a `cut_to_archive` ledger entry. `chief-editor` lists
  each proposal in `MASTER_BLUEPRINT.md` with its cut category and ripple notes
  (impacted figures, citations, or retained claims) for **explicit author
  approval at Gate 2**—agents never auto-cut. Authors may approve cutting or
  holding back any finding (including secondary controls or extra validations
  saved for peer-review revisions). On Gate 2 approval, Coordinator registers
  `CUT_FINDINGS.md` via `scripts/manifest_ops.py add-source --kind archive
  --path <dir>/CUT_FINDINGS.md` (excluded from `verify_shadow/`). Every
  archived entry preserves the verbatim prose, numbers, citations, template
  tokens, and original section path so authors can restore it cleanly in a
  later run (`split_manuscript.py --archive CUT_FINDINGS.md`, verified via
  `--old-archive`) or reuse it verbatim during peer-review revisions.
- **Copy-promoting from Supplement to Main Text:** When a Supplement result
  strengthens a thin Results subsection (`< 1–2` core results) or becomes
  decisive, **default to `copy_promote`** (retaining Supplement provenance
  intact, verified automatically by `transfer_ledger.py verify`). Sanitize
  promoted prose to Main-Text register (strip raw internal experiment IDs like
  `exp042` or code backticks unless Main Text uses them), and coordinate
  matching `Abstract` and `Discussion` updates in Wave 1B.
- **Local `verify_*.py` anchors:** If a project's `verify_*.py` pins secondary
  numbers to Main Text that Gate 2 approved moving to the Supplement, flag
  those secondary anchors in `MASTER_BLUEPRINT.md`, snapshot `verify_*.py`, and
  re-bind **only** those secondary anchors **after** Phase 4 `integrity-auditor`
  passes (never weaken word caps, forbidden-token lists, or order locks).
- **Downstream sync notes:** Log needed updates to untouched companion files
  (`COVER_LETTER.md`, `FIGURE_SPEC.md`) in the Final Editorial Report without
  editing them silently.
