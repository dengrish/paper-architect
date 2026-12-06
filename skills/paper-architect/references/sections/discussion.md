# Gold-Standard Rubric: Discussion

## Mission & Reader Mental Model
The Discussion is the **inverted funnel (hourglass mirror of the Introduction)** (Mensh & Kording Rule 8). Results told the reader *what happened*; Discussion synthesizes *what it means*, *how it resolves or reshapes prior work*, *where its boundaries lie*, and *what the field can now do*. Never turn the Discussion into a second Results section!

*(Note: When `manifest.json` flags `combined_results_discussion: true` with no separate Discussion section, no `discussion` worker is spawned; the final `results-K` worker applies this closing synthesis & Limitations framework.)*

## Gold-Standard Structural Blueprint

Target length (matching `references/venue_profiles.md` and local `verify_*.py`):
- *Nature* / *Nature* Sister Research: **2–4 paragraphs (~500–900w)**
- *Nature Methods* / *Nat. Biotech.* / *Nat. Comp. Sci.*: **1–3 paragraphs (~400–600w)**
- *Nature Communications*: **3–5 paragraphs (~700–1,000w)**
- *Science*: **2–3 paragraphs** (or merged)
- *Cell* / *Cell Systems*: dedicated Discussion + **mandatory `### Limitations of the study`** subsection
- *PLOS Comp. Biol.* / General Comp. Bio: **~800–1,200w**

### 1. Opening Paragraph — Direct Conceptual Answer
- Lead immediately with the **overarching synthesis** that directly answers the gap posed in Introduction Move 2 (closing the Skim-Read Spine loop!).
- **Never** open by restating the methods (`"In this study we trained a neural network on..."`) or sequentially listing Results numbers.

### 2. Thematic Synthesis & Literature Integration (1–3 Paragraphs)
- Organize by **conceptual or biological themes** that connect findings *across* multiple Results subsections—NOT figure-by-figure recaps.
- Adapt synthesis emphasis to the active **Computational Biology Archetype**:
  - **Methods / Tool:** Give honest, concrete **practitioner guidance** on when this method shines versus when simpler or competing approaches remain preferable, plus compute/deployment tradeoffs.
  - **Biological Discovery:** Explain how findings resolve, refine, or overturn existing biological models and why (scale, phylogenetic control, deduplicated cohorts, assay resolution).
  - **Resource / Atlas:** Highlight downstream analytical workflows enabled by the atlas, curation tradeoffs, and sustainability/versioning plans.

### 3. Limitations & Scope Boundaries (Dedicated Paragraph or Subsection)
- Proactively address the concrete computational biology limitations present in the draft:
  - Dataset / ascertainment / taxonomic coverage bias
  - Observational / correlative vs. causal / experimental validation scope
  - Model assumptions, generalization horizons, and out-of-distribution boundaries
  - Computational or assay resolution constraints
- Frame constructively without fabricating new caveats or undercutting verified findings.
- For *Cell* venues, format explicitly under `### Limitations of the study` (sentence case).

### 4. Closing Paragraph — Grounded Macro Take-Home ("So What?")
- Zoom back out to the broad territory opened in Introduction Move 1.
- End on a sharp conceptual takeaway or the concrete next scientific question unlocked—never a generic future-work wishlist or hyped sales closer (`"exciting times lie ahead"`).

## Computational Biology Specifics
- **Pre-Trim Conservation (`scidedense_rules.md` §4):** Refer to findings qualitatively or anchor with at most 1–2 headline magnitudes already in Results; never delete a Discussion-unique number in Wave 1B unless already present elsewhere or registered as an approved Phase 1A `move`.
- **No brand-new results:** Every empirical finding interpreted in Discussion must already appear in Results (or Supplement); propose moving Discussion-only findings to `results-i` in Phase 1A via `[TRANSFER-PROPOSE]`.
- **Gopen & Swan Meso-Cohesion & Schimel Resolution:** Anchor each sentence/paragraph on known linking context (left Topic Position) and land each conceptual insight in the right-hand Stress Position; keep a backward-linking thematic chain across paragraphs, split `MONOLITH >200w` walls, and stay within `MASTER_BLUEPRINT.md`'s **Section Word-Budget Allocation**.
- **Glossary Lock, Altitude Directness & Invariants:** Obey `MASTER_BLUEPRINT.md`'s **Author-Locked Canonical Glossary & Claim-Strength Boundaries**, `venue_profiles.md` §3 (strip stacked apologetic/defensive hedging while preserving exact epistemic strength), and `scidedense_rules.md` Hard Invariants.

## Cross-Section Transfer Triggers (Proposed in Phase 1A!)
- **Push OUT → `results-*` (`move`):** Newly introduced empirical findings or quantitative comparisons appearing for the first time in Discussion.
- **Push OUT → `intro` (`move`):** Foundational background definitions the reader needed *before* Results §1.
- **Pull IN ← `results-*` or `methods-*` (`move`):** Extended literature comparisons, speculative mechanistic models, or scope-boundary discussions that leaked into Results or Methods.

## Section Completion Checklist
- [ ] Opens with the conceptual answer to Introduction's gap (zero method-recap or number-dump opening).
- [ ] Organized thematically across finalized Wave 1A Results (reflecting approved promotions/demotions).
- [ ] Includes concrete Limitations matching the draft's verified scope bounds (`### Limitations of the study` for *Cell*).
- [ ] Zero Discussion-unique numbers dropped without an approved Phase 1A Transfer Ledger `move`; zero altered claim strength; exact Banana Rule terminology.
- [ ] Meets venue word & paragraph budget; zero prose em dashes (`—`), zero spaced en dashes (` – `), zero AI inflation.
