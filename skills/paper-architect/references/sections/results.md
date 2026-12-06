# Gold-Standard Rubric: Results Subsections, Paired Figures & Integrated `scidedense`

## Mission & Reader Mental Model
The Results section is **not** a chronological lab notebook (`"First we ran script A, then script B"`). It is a **figure-driven logical argument** where each subsection establishes one conceptual milestone supporting the paper's central contribution (Mensh & Kording Rule 7), while keeping statistical density at top-journal readability via `references/scidedense_rules.md`.

> **Shared Invariants:** Obey `references/scidedense_rules.md` Hard Invariants (Assumed-Correct Findings, Internal Contradiction Protocol, 100% lossless conservation).

---

## Gold-Standard Structural Blueprint

### 1. Assertion-Based Subheadings (Skim-Read Spine)
- Write **finding-driven declarative subheadings** whenever venue style permits (respecting char caps such as *Nature* ≤ 60 chars and local `verify_*.py` locks).
  - *Weak (topical):* `Analysis of endolysin lengths across hosts`
  - *Strong (declarative finding):* `Opposing endolysin architectures separate cell envelopes`
- Reading Title → Abstract Move 4 → Results `###` subheadings in order → Discussion ¶1 must form an unbroken, non-contradictory **Skim-Read Spine** using identical terminology ("Banana Rule").

### 2. Paragraph-Level C-C-C Micro-Arc, Gopen–Swan Cohesion & Schimel Ladder
Structure every Results paragraph around **one unified idea** (split any `MONOLITH >200w` or `1-SENT WALL` flagged in `reverse_outline_baseline.md`!):
1. **Context (1 sentence):** State the biological or computational question and minimal conceptual approach motivating the test (`"To test whether X reflects host adaptation rather than shared viral ancestry, we..."`).
2. **Content (2–4 sentences):** Report the primary quantified findings in logical order, **leading with the finding and citing display items in parentheses** (`"X improved cross-family AUROC from 0.71 to 0.86 (Fig. 2a)"`—never `"Figure 2a shows..."`).
3. **Conclusion (1 sentence):** Deliver the crisp interim takeaway (plus primary control/caveat bound) that sets up the next paragraph or subsection.
- **Gopen & Swan Topic/Stress Position & Given–New Chain:** Open each sentence with known linking context (Topic Position) and put the decisive finding in the right-hand **Stress Position**—never bury the punchline mid-sentence behind trailing parenthetical clutter. Keep biological/computational actors as active grammatical subjects.
- **Schimel's Data → Information → Knowledge Ladder:** Never write a flat multi-cohort catalog (`"Cohort A was X, Cohort B was Y, Cohort C was Z..."`). Open with the general conceptual law (**Knowledge**), anchor with 1–2 decisive exemplars (**Information**), and route remaining cohort enumerations into Tables or Supplement Notes via Transfer Ledger.
- **Acronym & Word-Budget Discipline:** Stay within your subsection's **Section Word-Budget Allocation** in `MASTER_BLUEPRINT.md`, and avoid introducing one-off acronyms used `< 3` times in Main Body (see `manuscript_map.md`).

### 3. Computational Biology Paper Archetype Modifiers
Adapt subsection structure to the active archetype chosen at Gate 1 (`MASTER_BLUEPRINT.md`):
- **Methods / Algorithm / Tool:** Act I presents the workflow schematic (`Fig. 1`) and leakage-audited comparative benchmarking against named SOTA baselines; Act II presents ablations, calibration/OOD boundaries, and wall-clock runtime/RAM/GPU scaling (never cross-hardware speedup ratios); Act III demonstrates biological discovery/utility on a real complex dataset and practical usability.
- **Biological Discovery:** Act I establishes the primary cross-cohort discovery and confounding controls (phylogeny, batch, ascertainment, circularity); Act II dissects mechanism, structure, or evolutionary dynamics; Act III tests boundary conditions, negative controls, and external/experimental validation (cleanly separating in silico inference from wet-lab proof).
- **Resource / Atlas / Benchmark:** Act I establishes coverage/completeness and QC vs. prior atlases (including explicit sampling blind spots); Act II showcases emergent discoveries uniquely enabled by scale; Act III demonstrates FAIR accessibility, queryability, and downstream reuse.

### 4. Venue-Calibrated Interpretation & Combined `Results and Discussion`
- **Standard separate Discussion (*Nature*, *Science*, *Nature Methods/Biotech*):** Tight 1–2 sentence local mechanistic/SOTA synthesis at paragraph close is welcome when it drives the narrative forward; push extended literature debates and broad speculation to `discussion` via Transfer Ledger.
- **Combined `## Results and Discussion` (`layout_flags.combined_results_discussion == true`):** Because no separate `discussion` agent exists, weave literature context cleanly into each subsection and ensure the final Results subsection closes with a synthesized conceptual takeaway, concrete computational/scope Limitations, and macro horizon!

### 5. Integrated `scidedense` Density Governance (Mandatory)
Follow `references/scidedense_rules.md` strictly for the **Two-Tier Multi-Panel Focus Rule** (`0–3` vs. `≥4` panels), **Rule 1/2/3 triage** (keep primary negative controls, falsifications, `NS` flags, and ≤1 explicit Supplement pointer per de-densified paragraph), and **Transfer Ledger** marking (pull incoming text strictly from `transfer_ledger.json["verbatim_excerpt"]` and mark every outgoing/incoming `T-ID`).

### 6. Figure–Text–Legend–Table Synchronization (Rougier et al. 2014)
- **Main-Figure gravity & sequential order:** Every Main Figure panel and every baseline-cited panel letter (`a`, `b`, `c`...) keeps a coherent, sequential Main-Text anchor. Never edit binary plots—log panel moves/promotions/redraws as **Figure Revision Advisories**.
- **Disjoint Legend Ownership:** Edit ONLY legends listed in your `owned_legend_sections` in `manifest.json` (and only when legend edits are approved in `MASTER_BLUEPRINT.md`). Treat `readonly_legend_sections` as strictly read-only—if a shared legend needs an adjustment, send a `[FIX-REQUEST]` to its primary owner (or note it for `chief-editor` in Phase 3).
- **Standalone Figure Legend standards:** Bold declarative title; panel-by-panel (**a**, **b**, **c**, ...) descriptions of axes, sample sizes (`n`), center/dispersion (`mean ± s.d.`, `median/IQR`, `95% CI`), two-sided tests & multiple-testing correction, de novo structure disclaimers (`pLDDT`), within venue legend word cap (*Nature* ≤ 300w).
- **Inline Figures inside Results (`layout_flags.inline_figures_in_results == true`):** Preserve every `![Fig. K](...)` image path verbatim and keep its paired `**Fig. K | ...**` caption block structurally distinct from body prose (never delete or absorb caption text into Results paragraphs).
- **Main Tables (`readonly_table_sections`):** Inspect cited Main/Extended Data Tables read-only; summarize key contrasts in Results prose rather than repeating every table cell, and flag any internal run ID or terminology mismatch for `chief-editor` (never mutate Table cells!).

### 7. Math, Statistical Notation, Glossary Lock & Altitude Calibration
- Keep equations in Results strictly conceptual (`$...$`/`$$...$$` symbols immutable); move full derivations/pseudocode to `methods-*` via Transfer Ledger.
- Preserve exact statistical notation (`pp` vs `%`, `n` vs `N`, `r` vs `ρ`, exact *P* conventions, explicit `SD`/`SEM`/`IQR`/`95% CI` whenever `±` appears).
- Obey `MASTER_BLUEPRINT.md`'s **Author-Locked Canonical Glossary & Claim-Strength Boundaries** (exact model, cohort, and metric spellings; zero drift across subsections), and flag or strip raw internal pipeline codes (`exp042`, `model_v3_run01`) from Main Text prose (preserving provenance in Supplement/Methods and respecting `verify_*.py` locks).
- Apply **Venue Altitude & Anti-Defensive Directness** (`references/venue_profiles.md` §3): calibrate technical depth to the target venue (broad conceptual lead for flagship *Nature*/*Science*/*Cell* vs. explicit architectural/benchmarking detail for *Nature Methods*/*Biotech*/*PLOS Comp. Biol.*), and trim stacked defensive hedging without ever upgrading baseline claim strength.

---

## Cross-Section Transfer Triggers
- **Push OUT → sibling `results-j` (`move`):** A finding or control that breaks this subsection's arc and belongs next to a related mechanism/figure in `results-j`.
- **Push OUT → `supp-*` (`demote_to_supp`):** Rule-2 secondary stats, sensitivity/ablation ladders, replicate splits, refuted exploratory dead ends → leave a crisp 1-sentence qualitative takeaway + exact Supplement pointer.
- **Push OUT → `methods-*` (`move`):** Algorithmic derivations, QC cutoffs, or pipeline recipes that crept into Results.
- **Push OUT → `discussion` (`move`):** Extended literature debates or macro speculation.
- **Pull IN ← `supp-*` (`copy_promote`):** Decisive validations or controls buried in SI that strengthen a thin Results subsection (`< 1–2` core results); sanitize to Main-Text style.

## Section Completion Checklist
- [ ] Subheading is declarative, matches Skim-Read Spine, and fits venue char cap.
- [ ] Every paragraph follows C-C-C with finding-first figure citations and past tense for authors' findings.
- [ ] Local check clean: `python3 <skill_dir>/scripts/check_integrity.py --section-check --new <owned_file>` exits `0` (`0` unbalanced markup/tables, `0` prose em dashes, `0` `>60w` sentences, density on target).
- [ ] Every baseline-cited Figure/ED Figure panel retains its sequential anchor; all `T-ID`s marked `sent`/`received`; verbatim opening & closing sentences included in `@coordinator [done]` for Phase 3 seam verification.
