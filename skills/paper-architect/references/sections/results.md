# Rubric: Results Subsections, Paired Figures & Integrated `scidedense`

Results is a **figure-driven logical argument**, never a chronological lab notebook (`"First we ran script A, then script B"`). Each subsection establishes one conceptual milestone while maintaining top-journal statistical pacing via `references/scidedense_rules.md`.

## 1. Macro-Architecture, Story Triage & Anti-Turf-Inertia (Phase 1)
- **Do NOT defend your existing section boundary blindly.** Audit whether the subsection earns a standalone slot under the active restructuring mode and figure-renumbering policy in `MASTER_BLUEPRINT.md` §1.
- **Mandatory Paragraph-Level Story Triage (Phase 1 `[DIAGNOSIS]`):** Tag **every** body paragraph as **`CORE`** (essential to the thesis), **`CONDENSE`** (1-sentence qualitative takeaway + Supplement pointer; demote secondary stats), or **`DEMOTE_TO_SUPP`** (off-story tangent/secondary audit moved whole via `transfer_ledger.py demote-paragraph`, citing 1-based paragraph index or unique pattern for Gate-2 ripple scanning), AND state explicitly whether the section should **stand alone**, **merge into an adjacent section**, or **split into two**.

## 2. Assertion Subheadings & Skim-Read Spine
- Write **finding-driven declarative subheadings** within the active char cap in `MASTER_BLUEPRINT.md` §1:
  - *Weak:* `Analysis of chromatin accessibility across cell types`
  - *Strong:* `Divergent enhancer architectures separate lineage trajectories`
- **Coordinate 2-finding subheadings allowed:** When a Results subsection legitimately establishes two distinct findings, use a clean coordinate declarative subheading (or unifying higher-level claim) rather than jamming unrelated nouns into an incoherent hybrid (e.g., never `"Sensitivity decays rapidly into modules"`; use `"Sensitivity decays with sequence distance and clusters into modules"`).
- **Anti-inflation verb check:** Match subheading verbs strictly to evidence tier—never use causal verbs (`"drives phenotype"`, `"determines"`) when the subsection demonstrates in-sample association or variance partitioning with null held-out prediction.
- Reading Title → Abstract Move 4 → Results `###` subheadings in order → Discussion ¶1 must form an unbroken **Skim-Read Spine** using identical terms ("Banana Rule").

## 3. Paragraph C-C-C Arc, Gopen–Swan Cohesion & Schimel Ladder
Build each paragraph around **one unified idea**:
1. **Context (1 sent):** State the biological/computational question and minimal conceptual approach (`"To test whether X reflects functional adaptation rather than shared ancestry, we..."`).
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

## 5a. Integrated `scidedense`, Jargon Glossing & 8-Point Self-Check *(Results Workers Only)*
- Apply `references/scidedense_rules.md` (Multi-Panel Focus, Substantive Evidence Preservation, Rule 1/2/3 triage, Density Triggers/Stopping Rule, Post-Compression Cadence Guard, and Main-Figure gravity—every retained panel letter keeps a sequential Main-Text anchor unless moved via Gate-2 `cut_to_archive` with a Figure Revision Advisory).
- **Substantive evidence preservation & comparator-exact pointers:** Split crowded sentences and offload redundant secondary sweeps BEFORE stripping core quantitative evidence (headline rank-reversal trajectories, win counts, key lower-tail/MHC/moderate-WARN rates, anchor sample sizes, or `lowest-*P*`/modality context) into vague qualitative summaries (`"more often"`, `"most"`, `"overturned"`). Always anchor trimmed details to the **exact `Supplementary Note` holding that *same comparator*** (avoiding pointer traps where an adjacent Note/Extended Data figure evaluates a different baseline), and verify key coordinates/definitions remain stated in Main or Methods rather than disappearing across the draft.
- **Results ↔ cited-SI `IC-*` cross-check:** Cross-check headline numbers, signs, sample sizes, and `*P*`-value definitions (e.g., centered vs. percentile bootstrap) against cited Supplementary Notes/Tables and Main Tables (`audit_numbers.py --cross-doc-audit` pre-flight when available). Label distinct valid estimators explicitly; leave genuine unresolved conflicts untouched as `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]` unless Gate-2-approved via `ic_resolutions.json` + `numbers.json`, and keep any Gate-2-approved Main/Legend reconciliation synced with its cited SI passage.
- **8-Point Self-Check ([editorial_protocol.md](../editorial_protocol.md) §3):** Before `[done]`, run `check_integrity.py --word-diff` against `baseline_sections/` and verify Points 1–8; never conflate odds ratios (`OR`) with fold-enrichment or risk ratios.
- **Main Tables (`readonly_table_sections`):** Summarize key contrasts in prose rather than transcribing rows verbatim; never edit Table cells.
- **Plain-language jargon glosses, math & pipeline hygiene:** Provide a crisp **plain-language gloss on first Main-Text use** for specialist statistical or bioinformatics terms/abbreviations (e.g., `db-RDA`, `KRR`, `LOSO`, `ELBO`, `pLDDT`/`PAE`), routing formal definitions and derivations to `methods-*`. Preserve exact notation (`pp` vs `%`, `n` vs `N`, `r` vs `ρ`, explicit `SD`/`SEM`/`IQR`/`95% CI` with `±`), and strip raw internal pipeline/audit labels (`exp042`, `model_v3_run01`, `Track-A/B`, `split_v2`, internal variable names) from Main prose while preserving provenance in Methods/Supplement.

## 5b. Figure–Legend Alignment *(See [`figure_legends.md`](./figure_legends.md))*
- Follow [figure_legends.md](./figure_legends.md) for all owned Main and Extended Data legends (disjoint `owned_legend_sections` only; never strip a leading `##` heading; keep inline `![Fig. K](...)`, `{{compfig:...}}`, and `**Fig. K | ...**` blocks distinct from prose; inspect resolved figure PNGs via `read_file` and sibling `Source_Data_*.xlsx` when present for visual caption parity; in Hybrid Mode, apply Coordinator-routed `[LEGEND-SYNC]` inline Main caption tweaks cleanly when `legend-harmonizer` harmonizes `legend_ed_*`).

## 6. Cross-Section Transfers & Paragraph Demotion
- **Push OUT:** `-> results-j` (`move` off-arc findings/controls); `-> supp-*` (`demote_to_supp` for Rule-2 stats, sensitivity/ablation ladders, replicate splits, leaving a 1-sentence qualitative takeaway + Supplement pointer, OR whole off-story paragraphs extracted post-Gate-2 via `transfer_ledger.py execute-demotion`); `-> methods-*` (`move` derivations/QC recipes); `-> discussion` (`move` extended literature debates); `-> archive` (`cut_to_archive` off-thesis, weak/redundant, or revision-reserve findings—propose in Phase 1, never auto-cut).
- **Pull IN ← `supp-*` (`copy_promote`):** Decisive buried validations/controls for thin subsections (`< 1–2` core results), sanitized to Main-Text style.
