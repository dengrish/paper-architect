# Rubric: Introduction

The Introduction is a tight, high-velocity **3-move funnel** (never a literature review) that explains why the gap matters right now and prepares an interdisciplinary reader to interpret the Results effortlessly. *(When `has_unheaded_intro: true`, `abstract` applies this rubric to ¶2..N of `01_abstract.md`.)*

## 1. 3-Move Funnel (Monotonic Broad → Specific, ~3–5 Paragraphs)
1. **Move 1 — Territory (¶1, optionally ¶2):** Open with the broad biological/evolutionary/biomedical stake understandable across disciplines, followed by concise established consensus with primary citations. Cut textbook history that does not directly set up Move 2.
2. **Move 2 — Explicit Niche / Gap (¶2–¶3):** State explicitly what is unknown biologically, contradictory, or computationally intractable (never leave the gap implied—use a crisp pivot such as `"However, whether X drives Y across scales, or instead reflects Z confounding, remains unresolved."`). Calibrate to the active archetype in `MASTER_BLUEPRINT.md` §1:
   - *Methods / Tool:* Concrete failure modes of SOTA tools (leakage, miscalibration, censoring, scaling limits, homology twilight zone).
   - *Biological Discovery:* Separate the unresolved biological mystery from the confounding/ascertainment bottleneck blocking prior studies.
   - *Resource / Atlas:* Pinpoint coverage, metadata, or curation blind spots in existing databases.
3. **Move 3 — Occupying the Niche (Final ¶):** Open cleanly (`"Here, we..."` / `"To resolve this, we..."`) stating the conceptual strategy and dataset/model scale in plain terms—no algorithmic formulas or parameter dumps. Preview the conceptual breakthrough and finalized Wave 1A Results arc in exact order **without copy-pasting Abstract Moves 4–5 verbatim**, ending on the thesis that Discussion ¶1 will answer.

## 2. Computational Biology Specifics & Transfers
- **Bridge wet-lab & quantitative audiences:** Define key computational abstractions (representation learning, phylogenetic generalized least squares, zero-shot generalization) in one crisp biological clause on first use.
- **Gopen & Swan Meso-Cohesion & Monoliths:** Put familiar linking context in the left-hand Topic Position of each sentence/paragraph, land the biological tension or gap in the right-hand Stress Position, keep biological/computational entities as active subjects, and split any `MONOLITH >200w`, `MONOLITH 9s+`, or `1-SENT WALL` in `reverse_outline_baseline.md`.
- **Acronyms & leaks:** Expand non-universal acronyms on first Main-Text use (even if expanded in Abstract) and avoid one-off `<3`-use acronyms (`manuscript_map.md`). Keep granular *P*-values, figure walkthroughs, QC thresholds, and hyperparameters out of Introduction.
- **Transfers (propose in Phase 1):**
  - Push OUT → `methods-*` (dataset curation, software stacks, statistical definitions), `results-*` (granular empirical numbers), `discussion` (extended literature critiques / speculation).
  - Pull IN ← `abstract`, `results_01`, or `discussion` (Move 1–3 background statistics trimmed from Abstract or conceptual definitions needed before Results §1).
