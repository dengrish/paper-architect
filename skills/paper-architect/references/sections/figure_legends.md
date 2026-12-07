# Rubric: Figure Legends & Phase-3 Legend Harmonizer

*(Loaded by all Legend-owning workers, `chief-editor`, and Phase-3 `legend-harmonizer`.)* Figure legends exist to **decode visual encodings cleanly and reproducibly**, not to duplicate Main-Text narrative or hoard secondary per-panel statistical inventories.

> **Shared 8-Point Contract Applies:** Every legend edit obeys the Shared 8-Point Semantic-Preservation & Anti-Inflation Contract ([editorial_protocol.md](../editorial_protocol.md) §3)—never misbind variance measures (`adjusted partial R²` vs `unique adjusted R²`), collapse additive subsets (`44 + 52 = 96` total features → `"96 subset-B features"`), upgrade inconclusive contrasts into `"identical"`/`"matched"`/`"parity"`, or drop panel/cohort denominators (`14` primary vs `15` displayed rows; `7/7` plotted vs `7/9` informative).

---

## 1. Length Discipline & Acronym Austerity
- **Main Figure Legends:** Target **`200–255w`** (`check_integrity.py` defaults to `--max-legend-words 300`, emitting a soft **`WARN` above `275w`** and hard-failing above **`300w`**; pass `--max-legend-words <N>` when the active venue profile or local `verify_*.py` sets a different cap, e.g. `350` for *Nature Communications*, or `--max-legend-words 0` for advisory-only mode).
- **Extended Data / Supplementary Legends:** Concise and self-contained within the venue cap (typically `≤ 250w`), decoding plotted panels without repeating Results prose.
- **Decode plots; route secondary numeric inventories elsewhere:** Keep panel definitions, axis units, exact `n`, error-bar definitions, and exact statistical test names inside the legend. Direct exhaustive per-panel numeric inventories, replicate ladders, and secondary subgroup breakdowns to **Source Data** or **Supplement** (preserving 100% numeric conservation via `audit_numbers.py`).
- **Ban 1-use acronyms inside `<300w` legends:** Never spend legend word budget on `Full Name (ACR)` when `ACR` appears only once in that legend—write the plain term or full name once. Retain universal acronyms (`DNA`, `RNA`, `CI`, `IQR`, `SD`, `SEM`, `FDR`, `AUROC`) and abbreviations printed directly on the plotted axes or reused `≥2` times within the legend.

---

## 2. Disjoint Ownership, Anchors & Standalone Checklist
- **Disjoint Legend Ownership (Wave 1/2):** Edit ONLY `owned_legend_sections` (report needed changes on `readonly_legend_sections` to `@coordinator` in `[done]` rather than messaging peer workers directly). If a single-figure legend file retains a leading `##` heading (`## Figure Legends`), **never strip that heading**.
- **Inline Figures (`inline_figures_in_results: true`):** Keep every `![Fig. K](...)` path, `{{compfig:...}}` macro, and `**Fig. K | ...**` caption block structurally distinct from body prose.
- **Standalone Legend Checklist (flag omissions as `[AUTHOR ADVISORY]`, never fabricate):**
  1. **Bold declarative title** faithful to all panels in the figure and locked to the evidence ceiling (no causal verbs for observational variance partitioning; no degraded or vague Extended Data titles).
  2. **Panel-by-panel visual decoding** (`**a**,`, `**b**,`, ... or venue house style): axis quantities, units, color/shape encodings, shaded bands, callouts, and reference lines. **Preserve literal visual-cue phrasing** (e.g. `"highlighting"` when referring to an actual shaded band, colored callout, or arrow plotted in the figure).
  3. **Exact `n` and unit of replication:** Distinguish distinct vs. repeated samples and state exact denominators per panel/legend key (e.g. baseline vs. expanded cohorts, scored subset vs. full coverage).
  4. **Dispersion & plot anatomy:** Explicit center and error-bar definitions (`mean ± SD`, `SEM`, `median` and `IQR`, `95% CI`) plus box/violin anatomy (center line, box bounds, whiskers, plotted points).
  5. **Statistical tests:** Exact test names, one- vs. two-sided specification, multiple-testing correction, and primary `*P*`-values or precision floors.
  6. **Provenance & advisories:** `Source data` pointer (*Nature* Portfolio), scale bars on microscopy/gel panels, and hypothesis-generating disclaimers on structural model confidence (`pLDDT`, `ipSAE`—never `"falsifying"`). Log colorblind-unsafe palettes, misleading axis breaks, or plotted-label/panel mismatches as **Figure Revision Advisories**.

---

## 3. Phase-3 Single-Pass Legend Harmonizer Checklist
Run once in Phase 3 (after Wave 2 settles, before final re-assembly and hash lock) across all Main and Extended Data legends:
1. **Uniform House Style:** Standardize `95% CI`, `IQR`, `SD`/`SEM`, two-sided test wording, `*P*` formatting, panel-letter bolding (`**a**,` vs `**A**,`), and `Source data` closing sentences across every figure per `MASTER_BLUEPRINT.md` §1 & §3.
2. **Visual-Encoding & Metric Accuracy:** Cross-check each legend against `FIGURE_SPEC.md`, `assembled/*`, and Main Text to verify plotted bars, shaded bands/callouts, exact denominators, and plotted variance/effect metrics match 1-to-1.
3. **Title-to-Panel Fidelity:** Audit every Main and Extended Data figure title against its actual panels so no Extended Data title is degraded, truncated, or uncoupled from its plotted contrast; flag any changed unlocked titles for `--sync-companion-titles`.
4. **Length, Acronym & Verification Gate:** Bring Main legends into `200–255w` (or within the active `--max-legend-words <N>` venue cap from `MASTER_BLUEPRINT.md` §1), strip 1-use `<300w` legend acronyms, run the word-diff 8-point self-check, and run `check_integrity.py --section-check --new <legend_file> [--max-legend-words <N>]` (auditing legend prose directly; must exit `0`).
