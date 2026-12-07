# Rubric: Results Subsections, Paired Figures & Integrated `scidedense`

Results is a **figure-driven logical argument**, never a chronological lab notebook (`"First we ran script A, then script B"`). Each subsection establishes one conceptual milestone while maintaining top-journal statistical pacing via `references/scidedense_rules.md`.

## 1. Macro-Architecture, Story Triage & Anti-Turf-Inertia (Phase 1)
- **Do NOT defend your existing section boundary blindly.** Before optimizing prose within a subsection, audit whether it earns a standalone slot in the Results spine under the active `--restructure-mode` (`spine-locked` / `merge-and-demote` / `full-rearchitecture`) and `--figure-renumber-policy` (`locked` / `allowed`) in `MASTER_BLUEPRINT.md` §1.
- **Mandatory Paragraph-Level Story Triage (Phase 1 `[DIAGNOSIS]`):** Tag **every** body paragraph in your section as:
  - **`CORE`** — essential to the central thesis; stays in Main Text.
  - **`CONDENSE`** — keep 1 qualitative takeaway sentence + exact Supplement pointer in Main; demote secondary statistics/splits.
  - **`DEMOTE_TO_SUPP`** — off-story tangent or secondary audit better moved whole to Supplement/Extended Data via `transfer_ledger.py demote-paragraph` (flag paragraph index or unique `--match` text so `chief-editor` can scan citation/display-anchor/acronym ripples for Gate-2 Option B).
- **Explicit Structural Verdict:** Explicitly state whether your section should **stand alone**, **merge into an adjacent section** (`manifest_ops.py merge-sections`), or **split into two** (`manifest_ops.py split-section`), feeding `chief-editor`'s Two-Option Gate 2 comparison.

## 2. Assertion Subheadings & Skim-Read Spine
- Write **finding-driven declarative subheadings** within the active char cap in `MASTER_BLUEPRINT.md` §1:
  - *Weak:* `Analysis of endolysin lengths across hosts`
  - *Strong:* `Opposing endolysin architectures separate cell envelopes`
- **Coordinate 2-finding subheadings allowed:** When a Results subsection legitimately establishes two distinct findings, use a clean coordinate declarative subheading (or a unifying higher-level claim) rather than jamming two unrelated nouns into an incoherent hybrid (e.g., never `"Infectivity decays rapidly into modules"`; use `"Infectivity decays within ~1% divergence and remains modular"` or `"Susceptibility diverges within species"`).
- **Anti-inflation verb check:** Match subheading verbs strictly to evidence tier—never use causal verbs (`"shapes killing"`, `"drives"`) when the subsection demonstrates in-sample variance partitioning with zero held-out predictive gain.
- Reading Title → Abstract Move 4 → Results `###` subheadings in order → Discussion ¶1 must form an unbroken **Skim-Read Spine** using identical terms ("Banana Rule").

## 3. Paragraph C-C-C Arc, Gopen–Swan Cohesion & Schimel Ladder
Build each paragraph around **one unified idea**:
1. **Context (1 sent):** State the biological/computational question and minimal conceptual approach (`"To test whether X reflects host adaptation rather than shared ancestry, we..."`).
2. **Content (2–4 sents):** Report primary quantified findings in logical order, **leading with the finding and citing display items in parentheses** (`"X improved cross-family AUROC from 0.71 to 0.86 (Fig. 2a)"`—never `"Figure 2a shows..."`).
3. **Conclusion (1 sent):** Deliver the interim takeaway + primary control/caveat bound setting up the next paragraph/subsection.
- **Gopen & Swan Topic/Stress & Given–New Chain:** Open with known linking context (Topic Position), land the decisive finding in the right-hand Stress Position (never buried behind trailing parentheticals), and keep biological/computational actors as active subjects.
- **Schimel's Data → Information → Knowledge Ladder:** Never write flat cohort catalogs (`"Cohort A was X, Cohort B was Y..."`). Open with the general principle (**Knowledge**), anchor with 1–2 decisive exemplars (**Information**), and route exhaustive cohort breakdowns to Tables or Supplement via Transfer Ledger.
- **Active Archetype Structure (`MASTER_BLUEPRINT.md` §1):**
  - *Methods / Tool:* Act I workflow (`Fig. 1`) + leakage-audited multi-baseline benchmark; Act II ablations, calibration/OOD bounds, same-hardware runtime/RAM/GPU scaling; Act III biological discovery/utility.
  - *Biological Discovery:* Act I cross-cohort discovery + confounding controls (phylogeny, batch, ascertainment, circularity); Act II mechanism/structure/evolution; Act III boundary conditions, negative controls, external/wet-lab validation.
  - *Resource / Atlas:* Act I coverage/QC & sampling blind spots; Act II scale-enabled emergent discoveries; Act III FAIR queryability & downstream reuse.

## 4. Local Synthesis & Combined `Results and Discussion`
- **Separate Discussion:** Tight 1–2 sentence local mechanistic/SOTA synthesis at paragraph close is welcome when it drives the argument; push extended debates to `discussion`.
- **Combined `Results and Discussion` (`combined_results_discussion: true`):** Weave literature synthesis into each subsection; the final `results-K` worker delivers the closing conceptual synthesis, Limitations, and macro horizon in **Wave 1B** once all sibling Results subsections have settled.

## 5a. Integrated `scidedense`, Jargon Glossing & Shared 8-Point Self-Check *(Results Workers Only)*
- Apply `references/scidedense_rules.md` (Multi-Panel Focus, Rule 1/2/3 triage, Density Triggers/Stopping Rule, Post-Compression Cadence Guard, and Main-Figure gravity—every retained panel letter keeps a sequential Main-Text anchor unless moved via Gate-2 `cut_to_archive` with a Figure Revision Advisory).
- **Shared 8-Point Semantic-Preservation & Anti-Inflation Self-Check (`../editorial_protocol.md` §3 — run via `git diff --word-diff=plain` before posting `[done]`):** Verify zero (1) comparator-class, `"from X"` baseline, denominator, coverage, or wide-CI deletions; (2) partial-exclusion / operation zeugma; (3) additive subset-label collapses (`44 + 52 = 96` total surface HMMs); (4) clause-merge `*P*`-value or estimand misbindings (`adjusted partial R²` vs `unique adjusted R²`; bootstrap vs partial Spearman); (5) orphaned metric promises (`FPR`); (6) broken forward antecedents; (7) editorial inflation during tightening (hedged→exclusive, association→causal, inconclusive→`"parity"`/`"matched"`/`"identical"`, shared-reference→`"independent replications"`, model score→`"falsifying"`); and (8) threshold polarity or unit drops (`"~1% ANI divergence (99% ANI)"`, `"+0.40 SD per doubling"`). Also never conflate odds ratios (`OR`) with fold-enrichment or risk ratios.
- **Main Tables (`readonly_table_sections`):** Summarize key contrasts in prose rather than transcribing rows verbatim; never edit Table cells.
- **Plain-language jargon glosses, math & pipeline hygiene:** Require a crisp **plain-language gloss on first Main-Text use** for specialist statistical or bioinformatics terms/abbreviations (e.g., `dLL/H`, `divergence collider`, `db-RDA`, `KRR`, `PAVA`/`QP`, `LOSO`, `MILC`, `ipSAE`/`pLDDT`, `code-15`/`code-4`), routing formal definitions and derivations to `methods-*`. Preserve exact notation (`pp` vs `%`, `n` vs `N`, `r` vs `ρ`, explicit `SD`/`SEM`/`IQR`/`95% CI` with `±`), and strip raw internal pipeline/audit labels (`exp042`, `model_v3_run01`, `Track-A/B`, `Rule 1/4`, `H1a`, `S1–S5`, `zero-circularity`, `release-linked`, internal variable names) from Main prose while preserving provenance in Methods/Supplement.

## 5b. Figure–Legend Alignment *(See [`figure_legends.md`](./figure_legends.md))*
- Follow [figure_legends.md](./figure_legends.md) for all owned Main and Extended Data legends (`200–255w` Main target, warn `>275w`, hard cap `300w`; ban 1-use acronyms inside `<300w` legends; direct secondary numeric inventories to Source Data / Supplement; preserve literal visual cues like `"highlighting"`).
- **Disjoint Ownership & Anchors:** Edit ONLY `owned_legend_sections` (report needed changes on `readonly_legend_sections` to `@coordinator` in `[done]`), never strip a leading `##` heading (`## Figure Legends`), and on inline figures (`inline_figures_in_results: true`) keep every `![Fig. K](...)` path, `{{compfig:...}}` macro, and `**Fig. K | ...**` caption block structurally distinct from body prose. Phase-3 `legend-harmonizer` runs a final single-pass harmonization across all legends.

## 6. Cross-Section Transfers & Paragraph Demotion
- **Push OUT:** `-> results-j` (`move` off-arc findings/controls); `-> supp-*` (`demote_to_supp` for Rule-2 stats, sensitivity/ablation ladders, replicate splits, leaving a 1-sentence qualitative takeaway + Supplement pointer, OR whole off-story paragraphs registered via `transfer_ledger.py demote-paragraph` and atomically extracted post-Gate-2 via `transfer_ledger.py execute-demotion`); `-> methods-*` (`move` derivations/QC recipes); `-> discussion` (`move` extended literature debates); `-> archive` (`cut_to_archive` off-thesis, weak/redundant, or revision-reserve findings—propose in Phase 1, never auto-cut).
- **Pull IN ← `supp-*` (`copy_promote`):** Decisive buried validations/controls for thin subsections (`< 1–2` core results), sanitized to Main-Text style.
