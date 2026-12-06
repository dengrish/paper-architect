# Rubric: Discussion

The Discussion is the **hourglass mirror of the Introduction**: Results showed *what happened*; Discussion synthesizes *what it means*, *how it reshapes prior work*, *where its boundaries lie*, and *what the field can now do*. Never turn Discussion into a second Results section. *(When `combined_results_discussion: true` with no separate Discussion, the final `results-K` worker applies this closing synthesis & Limitations framework.)*

Respect the active Discussion paragraph/word budget and venue requirements in `MASTER_BLUEPRINT.md` §1 (including mandatory `### Limitations of the study` for *Cell* venues).

## 1. Structural Arc
1. **Opening Paragraph — Direct Conceptual Answer:** Open immediately with the overarching synthesis answering Introduction Move 2 (closing the Skim-Read Spine). Never open with a methods recap (`"In this study we trained..."`) or sequential Results number dump.
2. **Thematic Synthesis & Literature Integration (1–3 ¶):** Organize by conceptual themes spanning *multiple* Results subsections (never figure-by-figure recaps). Calibrate to the active archetype in `MASTER_BLUEPRINT.md` §1:
   - *Methods / Tool:* Honest practitioner guidance on when the method shines vs. when simpler/competing tools remain preferable, plus compute/deployment tradeoffs.
   - *Biological Discovery:* How findings resolve, refine, or overturn prior models and why (scale, phylogenetic control, deduplicated cohorts, assay resolution).
   - *Resource / Atlas:* Downstream workflows enabled, curation tradeoffs, and versioning/sustainability.
3. **Limitations & Scope Boundaries (Dedicated ¶ or Subsection):** Plainly address concrete computational biology limits present in the draft—dataset/ascertainment/taxonomic bias, correlative vs. causal/experimental scope, model assumptions/OOD horizons, compute/assay resolution—without fabricating new caveats or undercutting verified findings.
4. **Closing Paragraph — Grounded Macro Take-Home:** Zoom back to Introduction Move 1's broad territory and end on a sharp conceptual takeaway or concrete next question unlocked—never a generic future-work wishlist or hyped closer (`"exciting times lie ahead"`).

## 2. Computational Biology Specifics & Transfers
- **Pre-Trim Conservation & Precision:** Anchor findings qualitatively or with at most 1–2 headline magnitudes already in Results; never drop a Discussion-unique number in Wave 1B unless already present elsewhere or registered as a Gate-2-approved `move` or `cut_to_archive`. Valid precision rounding (`84.2%` vs. `84.18%`) is fine; leave genuine numeric conflicts untouched and log `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`.
- **No brand-new empirical findings:** Every result interpreted here must already appear in Results or Supplement (propose moving Discussion-only results to `results-*` in Phase 1).
- **Cohesion & monoliths:** Keep a backward-linking Topic/Stress thematic chain across paragraphs, split `MONOLITH >200w` walls, and strip stacked defensive hedging without altering claim strength.
- **Transfers (propose in Phase 1):** Push OUT `-> results-*` (Discussion-only findings), `-> intro` (foundational definitions needed before Results §1), or `-> archive` (`cut_to_archive`, never auto-cut); Pull IN `<- results-*` / `methods-*` (leaked literature debates, mechanistic speculation, scope boundaries).
