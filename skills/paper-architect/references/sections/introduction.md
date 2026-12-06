# Gold-Standard Rubric: Introduction

## Mission & Reader Mental Model
The Introduction convinces a skeptical editor and interdisciplinary computational biology reader **why this exact gap matters right now** and prepares them to interpret the Results effortlessly (Mensh & Kording Rule 6). It is a tight, high-velocity **funnel**, never an exhaustive review article.

*(Note: When `manifest.json` flags `has_unheaded_intro: true`, the Introduction lives as ¶2..N inside `01_abstract.md` and is edited by `abstract` under this rubric rather than a separate `intro` worker.)*

## Gold-Standard Structural Blueprint (Swales' 3-Move CARS Funnel)

Target length: **3–5 crisp paragraphs (~400–700 words for *Nature*/*Science*/*Cell*; up to ~900w for *PLOS Comp. Biol.*)**, progressing monotonically from broad to specific with zero zigzagging:

### Move 1 — Establishing Territory (Paragraph 1, optionally 2)
- Open with the broad biological/biomedical/evolutionary stake (1–2 sentences understandable across disciplines).
- Summarize established consensus concisely with primary foundational citations.
- *Guardrail:* Cut textbook history that does not directly set up Move 2.

### Move 2 — Establishing the Niche / The Gap (Paragraph 2–3)
- State **explicitly** what is unknown biologically, contradictory across prior studies, or computationally intractable with current methods (never leave the gap implied!).
- Adapt Move 2 to the active **Computational Biology Archetype**:
  - **Methods / Tool:** Name the concrete failure modes of existing state-of-the-art tools (data leakage, poor calibration, censoring, scaling limits, homology twilight zone).
  - **Biological Discovery:** Separate the unresolved biological mystery from the analytical confounding/ascertainment bottleneck that prevented prior studies from solving it.
  - **Resource / Atlas:** Pinpoint the coverage, metadata, or curation blind spots in existing databases/atlases.

### Move 3 — Occupying the Niche (Final Paragraph)
- Open cleanly (`"Here, we..."` / `"To resolve this, we..."`) stating the conceptual strategy and dataset/model scale in plain terms—no algorithmic formulas or parameter dumps (those belong in Methods).
- Preview the **central conceptual breakthrough** and the logical arc of the finalized Wave 1A Results in exact order.
- **Anti-copy-paste rule:** Do NOT duplicate Abstract Moves 4–5 verbatim! Frame Move 3 as the conceptual roadmap leading smoothly into Results §1, ending on the unifying thesis that Discussion ¶1 will later answer.

## Computational Biology Specifics
- **Bridge wet-lab & quantitative audiences:** Define key computational abstractions (representation learning, phylogenetic generalized least squares, zero-shot generalization) in one crisp biological clause on first use.
- **Gopen & Swan Meso-Cohesion (Topic/Stress & Given–New Chain):** Place familiar linking context in the left-hand **Topic Position** of each sentence/paragraph and land the core biological tension or gap in the right-hand **Stress Position**, forming a smooth backward-linking chain from Move 1 → Move 2 → Move 3. Keep biological/computational entities as active subjects.
- **No Results or Methods leakage:** Keep granular *P*-values, figure walkthroughs, data-filtering thresholds, and architecture hyperparameters out of Introduction (propose moving unique details via Transfer Ledger in Phase 1A).
- **Terminology, Acronym Budget & Word Budget:** Obey `MASTER_BLUEPRINT.md`'s **Author-Locked Canonical Glossary**, **Section Word-Budget Allocation**, and **Venue Altitude** (`venue_profiles.md` §3). Avoid defining one-off acronyms used `< 3` times across Main Text (see `manuscript_map.md`'s one-off acronym advisory).
- **Shared Invariants:** Obey `references/scidedense_rules.md` Hard Invariants (Assumed-Correct Findings, Internal Contradiction Protocol, zero prose em dashes).

## Cross-Section Transfer Triggers
- **Push OUT → `methods-*`:** Detailed dataset curation rules, software stacks, or statistical test definitions sitting in Introduction.
- **Push OUT → `results-*`:** Granular empirical numbers that belong in Results §1 rather than Move 3.
- **Push OUT → `discussion`:** Extended critiques of prior literature or future-application speculation better suited to Discussion.
- **Pull IN ← `abstract`, `results_01`, or `discussion`:** Move 1–3 background statistics trimmed from Abstract, or essential conceptual definitions needed *before* Results §1 opens.

## Anti-Patterns & Fixes
- **Three-paragraph literature dump before naming the problem:** Compress Moves 1–2 so the reader hits the explicit gap by paragraph 2.
- **Implicit gap:** Add an explicit pivot (`"However, whether X drives Y across scales, or instead reflects Z confounding, remains unresolved."`).
- **Missing Move 3 preview:** End with a structured preview paragraph aligned 1-to-1 with finalized Wave 1A Results.
- **Unlinked paragraphs:** Give every paragraph a clear topic sentence and smooth logical bridge (Mensh & Kording Rule 4).

## Section Completion Checklist
- [ ] Follows the 3-move CARS funnel monotonically (Territory → Explicit Gap → Conceptual Preview).
- [ ] Move 3 previews the finalized Wave 1A Results arc without copy-pasting Abstract Moves 4–5 or leaking Methods/Results dumps.
- [ ] All citations preserved; acronyms expanded on first Main-Text use (even if expanded in Abstract).
- [ ] Terminology matches Results, Discussion, Figures, and Methods identically.
- [ ] Meets venue word budget; zero prose em dashes (`—`), zero spaced en dashes (` – `), zero AI staging.
