# Rubric: Results Subsections, Paired Figures & Integrated `scidedense`

Results is a **figure-driven logical argument**, never a chronological lab notebook (`"First we ran script A, then script B"`). Each subsection establishes one conceptual milestone while maintaining top-journal statistical pacing via `references/scidedense_rules.md`.

## 1. Assertion Subheadings & Skim-Read Spine
- Write **finding-driven declarative subheadings** within the active char cap in `MASTER_BLUEPRINT.md` §1:
  - *Weak:* `Analysis of endolysin lengths across hosts`
  - *Strong:* `Opposing endolysin architectures separate cell envelopes`
- Reading Title → Abstract Move 4 → Results `###` subheadings in order → Discussion ¶1 must form an unbroken **Skim-Read Spine** using identical terms ("Banana Rule").

## 2. Paragraph C-C-C Arc, Gopen–Swan Cohesion & Schimel Ladder
Build each paragraph around **one unified idea** (split any `MONOLITH >200w`, `MONOLITH 9s+`, or `1-SENT WALL` in `reverse_outline_baseline.md`):
1. **Context (1 sent):** State the biological/computational question and minimal conceptual approach (`"To test whether X reflects host adaptation rather than shared ancestry, we..."`).
2. **Content (2–4 sents):** Report primary quantified findings in logical order, **leading with the finding and citing display items in parentheses** (`"X improved cross-family AUROC from 0.71 to 0.86 (Fig. 2a)"`—never `"Figure 2a shows..."`).
3. **Conclusion (1 sent):** Deliver the interim takeaway + primary control/caveat bound setting up the next paragraph/subsection.
- **Gopen & Swan Topic/Stress & Given–New Chain:** Open with known linking context (Topic Position), land the decisive finding in the right-hand Stress Position (never buried behind trailing parentheticals), and keep biological/computational actors as active subjects.
- **Schimel's Data → Information → Knowledge Ladder:** Never write flat cohort catalogs (`"Cohort A was X, Cohort B was Y..."`). Open with the general principle (**Knowledge**), anchor with 1–2 decisive exemplars (**Information**), and route exhaustive cohort breakdowns to Tables or Supplement via Transfer Ledger.
- **Active Archetype Structure (`MASTER_BLUEPRINT.md` §1):**
  - *Methods / Tool:* Act I workflow (`Fig. 1`) + leakage-audited multi-baseline benchmark; Act II ablations, calibration/OOD bounds, same-hardware runtime/RAM/GPU scaling; Act III biological discovery/utility.
  - *Biological Discovery:* Act I cross-cohort discovery + confounding controls (phylogeny, batch, ascertainment, circularity); Act II mechanism/structure/evolution; Act III boundary conditions, negative controls, external/wet-lab validation.
  - *Resource / Atlas:* Act I coverage/QC & sampling blind spots; Act II scale-enabled emergent discoveries; Act III FAIR queryability & downstream reuse.

## 3. Local Synthesis & Combined `Results and Discussion`
- **Separate Discussion:** Tight 1–2 sentence local mechanistic/SOTA synthesis at paragraph close is welcome when it drives the argument; push extended debates to `discussion`.
- **Combined `Results and Discussion` (`combined_results_discussion: true`):** Weave literature synthesis into each subsection; the final `results-K` worker delivers the closing conceptual synthesis, Limitations, and macro horizon in **Wave 1B** once all sibling Results subsections have settled.

## 4a. Integrated `scidedense` & Semantic-Compression Self-Check *(Results Workers Only)*
- Apply `references/scidedense_rules.md` (Multi-Panel Focus, Rule 1/2/3 triage, Density Triggers/Stopping Rule, and Main-Figure gravity—every retained panel letter keeps a sequential Main-Text anchor unless moved via Gate-2 `cut_to_archive` with a Figure Revision Advisory).
- **5-Point Semantic-Compression Self-Check *(run before posting `[done]`)*:** (1) keep both sides of every comparator pair and competing-method ranking intact; (2) never drop conditioning subsets or metric labels before numeric thresholds; (3) keep `[N]` citation brackets bound to their original claims; (4) copy Canonical Glossary claim-boundary wording verbatim; (5) verify pronoun antecedents after every sentence split.
- **Main Tables (`readonly_table_sections`):** Summarize key contrasts in prose rather than transcribing rows verbatim; never edit Table cells.
- **Math & notation:** Keep Results equations strictly conceptual (move derivations to `methods-*`), preserve exact notation (`pp` vs `%`, `n` vs `N`, `r` vs `ρ`, explicit `SD`/`SEM`/`IQR`/`95% CI` with `±`), and strip raw internal pipeline codes (`exp042`, `model_v3_run01`) from prose while preserving provenance in Methods/Supplement.

## 4b. Figure–Legend Alignment & Standalone Legend Checklist *(All Legend Owners)*
- **Disjoint Legend Ownership:** Edit ONLY `owned_legend_sections` (report needed adjustments on `readonly_legend_sections` to `@coordinator` in `[done]` rather than messaging peer workers directly). If a single-figure legend file retains a leading `##` heading (`## Figure Legends`), **never strip that heading**.
- **Standalone Legend Checklist:** Bold declarative title, panel-by-panel axis definitions, exact `n` + unit of replication (distinct vs. repeated samples), explicit center/error-bar dispersion (`mean ± SD`, `SEM`, `median/IQR`, `95% CI`) + box/violin anatomy (center line, box bounds, whiskers, plotted points), exact test names + one-/two-sided + multiple-testing correction + exact *P*-values (or precision floor), `Source data` pointer (*Nature* Portfolio), scale bars on microscopy/gel panels, and structure disclaimers (`pLDDT`), within active legend word cap (flag missing items as `[AUTHOR ADVISORY]`, never fabricate). Log colorblind-unsafe palettes (rainbow/jet, red–green) or misleading axis breaks as **Figure Revision Advisories**.
- **Inline Figures (`inline_figures_in_results: true`):** Keep every `![Fig. K](...)` path, `{{compfig:...}}` macro, and `**Fig. K | ...**` caption block structurally distinct from body prose.

## 5. Cross-Section Transfers
- **Push OUT:** `-> results-j` (`move` off-arc findings/controls); `-> supp-*` (`demote_to_supp` Rule-2 stats, sensitivity/ablation ladders, replicate splits, leaving a 1-sentence qualitative takeaway + Supplement pointer); `-> methods-*` (`move` derivations/QC recipes); `-> discussion` (`move` extended literature debates); `-> archive` (`cut_to_archive` off-thesis, weak/redundant, or revision-reserve findings—propose in Phase 1, never auto-cut).
- **Pull IN ← `supp-*` (`copy_promote`):** Decisive buried validations/controls for thin subsections (`< 1–2` core results), sanitized to Main-Text style.
