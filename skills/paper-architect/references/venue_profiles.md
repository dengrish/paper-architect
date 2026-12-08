# Target Venue Structural Profiles & Comp-Bio Archetypes

Select BOTH the **active venue profile** AND the **computational biology paper
archetype** (plus single UK/US spelling variety — defaulting to the draft's
dominant variety unless the user requests conversion) at Phase 0 (Gate 1) from
user input, `FIGURE_SPEC.md`, or local `verify_*.py`. **Hard locks in a local
`verify_*.py` or explicit user instructions ALWAYS override these defaults.**

Only `coordinator`, `defect-auditor` (`audit-only`/`surgical` modes), and
`chief-editor` (`architecture` mode) read this full file; `chief-editor` pastes
ONLY the single active venue row, active hard-cap CLI flags, active archetype,
and altitude rule into `MASTER_BLUEPRINT.md` §1 so section workers never burn
context on other journals. When unspecified, default to **Nature Portfolio
Sister / General High-Impact Computational Biology** and treat unspecified caps
as advisory (`0` = off).

---

## 1. Quick Reference Venue Matrix & Hard Word-Cap CLI Wiring

| Parameter | *Nature* (Flagship) | *Nature* Sister Research (*Nat. Micro.*, *Nat. Genet.*) | *Nature Methods* / *Nat. Biotech.* / *Nat. Comp. Sci.* | *Nature Communications* | *Science* | *Cell* / *Cell Systems* | *PLOS Comp. Biol.* / *Genome Biol.* / General Comp. Bio |
|---|---|---|---|---|---|---|---|
| **Title cap** | ≤ 75 chars (no punctuation/jargon) | ≤ 75–90 chars | ≤ 66–75 chars (signal method/resource) | ≤ 15 words (~90–100 chars) | ≤ 96 chars | ≤ 145 chars / ≤ 15 words | Descriptive, ≤ 150 chars (+ ≤ 50c Running Title) |
| **Abstract / Summary (`--max-abstract-words`)** | ~200w **referenced Summary Paragraph** (7-move funnel) | ≤ 150w **unreferenced Abstract** | ≤ 150w **unreferenced Abstract** | ≤ 150w **unreferenced Abstract** | ≤ 125w print unreferenced *(online Research Article Summary structured separately)* | ≤ 150w unreferenced Summary | 250–300w (+ optional Author Summary) |
| **Main Body (`--max-main-words`, Intro+Res+Disc)** | ~3,000–4,000w (Intro often unheaded after Summary) | ~3,500–4,000w (Intro often unheaded) | ~3,000w | ~5,000w | ~2,500–4,500w | ~4,000–7,000w *(incl. main legends; STAR Methods excluded)* | ~3,500–6,000w |
| **Main Subheadings** | ≤ 6 total, ≤ 40c each | ≤ 6–8 total, ≤ 60c | ≤ 6 total, ≤ 60c, finding-driven | Flexible, declarative | Minimal / optional | Flexible, assertion-based | Flexible, assertion-based |
| **Main Display Items** | 4–6 Figs/Tables | 5–6 Figs/Tables | 5–6 Figs/Tables (Fig. 1 schematic/benchmark) | Up to 10 Figs/Tables | 4–6 Figs/Tables | 5–7 Figs/Tables | 4–8 Figs/Tables |
| **Secondary Display Compartment** | ≤ 10 peer-reviewed **Extended Data** Figs/Tables + Supplementary Info | ≤ 10 peer-reviewed **Extended Data** Figs/Tables + Supplementary Info | ≤ 10 peer-reviewed **Extended Data** Figs/Tables + Supplementary Info | **Supplementary Figures** + Supplementary Tables/Notes *(NO Extended Data!)* | Supplementary Materials (`Fig. S1`, `Table S1`, Text) | Supplemental Information (`Figure S1`, `Table S1`, STAR Methods) | Supporting Information (`S1 Fig`, `S1 Table`, `S1 Text`) |
| **Main Figure Legends (`--max-legend-words`)** | Hard cap ≤ 300w (bold title + **a, b, c**) | Hard cap ≤ 300–350w (bold title + **a, b, c**) | Hard cap ≤ 300–350w (bold title + **a, b, c**) | Hard cap ≤ 350w (bold title + **a, b, c**) | Concise; bold title + **A, B, C** | Standalone; **(A), (B), (C)** | Self-contained; **A, B, C** |
| **Extended Data Legends (`--max-ed-legend-words`)** | Typically ≤ 250–300w (venue/template cap) | Typically ≤ 250–300w | Typically ≤ 250–300w | N/A *(Supplementary Figures)* | N/A *(Supplementary Materials)* | N/A *(Supplemental Info)* | N/A *(Supporting Info)* |
| **Methods Placement & Cap** | After References (Online Methods), ≤ 3,000w *(AI/LLM use disclosed here)* | After References (Online Methods), ≤ 3,000w *(AI/LLM use disclosed here)* | After References (Online Methods), exhaustive | After Discussion; no strict 3,000w cap | Concise in main or Supplementary Materials | *STAR Methods* (Resource Availability + Key Resources Table + Method Details + Quantification & Stats) | After Discussion (or before Results); no hard cap |
| **Discussion Style** | 2–4 paras (~500–800w); hourglass + limitations | 2–4 paras (~600–900w) | 1–3 paras (~400–600w); utility + boundaries | 3–5 paras (~700–1,000w) | Brief (2–3 paras) or merged | Dedicated Discussion + **mandatory `### Limitations of the study`** | Dedicated Discussion (~800–1,200w) |
| **Reference Policy** | ~50 main refs (Methods separate); SI has own bibliography; sequential numbered | ~50–60 main refs; SI own bibliography; sequential numbered | ~50–60 main refs; SI own bibliography; sequential numbered | ~70 main refs; SI own bibliography; sequential numbered | ~40–60 refs; sequential numbered | Flexible; author–year or numbered | Flexible; sequential numbered |
| **Companion Frontmatter** | Reporting Summary, Source Data | Reporting Summary, Source Data | Reporting Summary, Code/Data/Weights Availability | Reporting Summary, Peer Review file | One-sentence summary (≤ 125c) + online Structured Abstract | **Highlights** (3–4 bullets ≤ 85c) + **eTOC blurb** (≤ 50w) + Graphical Abstract | **Author Summary** (150–200w) + Running Title (≤ 50c) |

### Hard Word-Cap CLI Wiring (`check_integrity.py` `HARD_INVARIANTS`)
Wire active Gate-1 venue/template caps directly to `check_integrity.py`—exceeding any active hard cap (`> 0`) is a `HARD_INVARIANTS` `BLOCKER` in `--section-check`, `--hard-only`, `--preflight`, or when newly exceeded/grew-while-over in audit (`0` disables a cap):
- **Main Body cap:** `check_integrity.py --max-main-words <N>` (default `0`; counts Intro+Results+Discussion prose including unheaded *Nature* Intro ¶2..N, plus reports whitespace count `ws_words`).
- **Abstract / Summary cap:** `check_integrity.py --max-abstract-words <N>` (default `0`; counts Abstract/Summary prose—¶1 only when unheaded *Nature* Intro exists—plus reports `ws_words`).
- **Main Figure Legend cap:** `check_integrity.py --max-legend-words <N>` (default `300`; use `350` for *Nature Communications*, `0` to disable).
- **Extended Data Legend cap:** `check_integrity.py --max-ed-legend-words <N>` (default `0`; standalone ED legend files inherit an explicit `--max-legend-words` under `--section-check`).
- **Human-Only Style Diagnostics (NEVER Worker Quotas):** The `cap - 25` legend soft-warn (`crowded`), statistical density (`nums/sent`), and cadence heuristics (`<=18w` triplets, `% <=20w`, uniform runs) are strictly **Human-Only Gate-1 Style Diagnostics** (`--preflight` or explicit `--include-style-diagnostics`)—never automated worker pass/fail edit quotas!

*(Additional journal mapping: *Nature Machine Intelligence* → *Nature Methods* col.; *Cell Genomics* / *Cell Reports* → *Cell* col.; *Nucleic Acids Research* / *eLife* → *PLOS Comp. Biol.* col.; **PNAS** → *Science* col. with `Significance Statement` ≤ 120w, ~4,000w / 6p, sequential numbered; **Bioinformatics** → *Nature Methods* altitude with Application Notes ≤ 2–4p / ~1,300–2,600w and Original Papers ~4,000–5,000w; **bioRxiv / Preprint** → *PLOS Comp. Biol.* col. with flexible length & no hard cap.)*

---

## 2. Computational Biology Paper Archetypes (Select at Gate 1)

Record the primary archetype in `passport.json` (and `MASTER_BLUEPRINT.md` §1 in `architecture` mode) so editorial triage calibrates accurately:

1. **Methods / Algorithm / Software Tool** (*Nature Methods*, *Nature Biotech.*, *Bioinformatics*, *PLOS Comp. Biol.*):
   - Centerpiece is a clear workflow/architecture schematic (`Fig. 1`), leakage-audited multi-baseline benchmarking, ablations, calibration/OOD boundaries, wall-clock/RAM/GPU scaling, a compelling real biological application, and honest practitioner guidance on when competitors win.
2. **Biological Discovery (Computational / Multi-Omics / Hybrid Wet-Lab)** (*Nature*, *Science*, *Cell*, *Nat. Micro.*, *Nat. Genet.*):
   - Centerpiece is a novel biological mechanism or scaling law proven across cohorts with rigorous confounding controls (phylogeny, batch, ascertainment bias, label circularity), primary negative controls, structural/mechanistic dissection, and external cohort or experimental validation.
3. **Resource / Atlas / Benchmark Dataset** (*Nature*, *Nature Biotech.*, *Cell*, *Nucleic Acids Res.*, *Genome Biol.*):
   - Centerpiece is coverage/completeness vs. prior resources, rigorous QC and explicit sampling blind spots, emergent discoveries enabled only at atlas scale, and FAIR metadata/versioning/access portals.

---

## 3. Altitude Calibration & Anti-Defensive Writing Check

Every narrative agent (`surgical-editor`, `abstract`, `intro`, `results-*`, `discussion`, and `chief-editor`) must calibrate prose **altitude** and **directness** to the locked venue profile—only on paragraphs scoped by approved defects/transfers—without altering any underlying claim strength:

1. **Venue Altitude Calibration:**
   - **Flagship Broad-Audience Altitude (*Nature*, *Science*, *Cell*):** Lead paragraphs with the overarching biological mechanism, principle, or field-level bottleneck rather than implementation mechanics. Translate algorithmic or statistical design choices into the scientific question they unlock, and route hyperparameter grids, sensitivity sweeps, and architectural minutiae to Methods/Extended Data/Supplement.
   - **Specialist / Technical Altitude (*Nature Methods*, *Nature Biotechnology*, *Nature Computational Science*, *PLOS Comp. Biol.*, *Genome Biol.*):** Keep algorithmic intuition, leakage controls, multi-baseline fairness, calibration/OOD boundaries, ablations, and runtime/memory scaling explicitly legible in the main narrative, applying `scidedense_rules.md` guidance when Gate-1/Gate-2 diagnostics flag genuine crowding (treating density numbers as human-only triage guides, never worker quotas).
2. **Anti-Defensive Directness (Strict Claim-Strength Preservation):**
   - Strip **stacked defensive hedges** and apologetic preambles (e.g., *"It is important to note that although our approach has inherent limitations, these findings may potentially suggest..."*) down to a single clean, honest epistemic verb matching the draft's exact evidence tier (*"suggests"*, *"is associated with"*, *"indicates"*).
   - State genuine scope limits and negative controls plainly and matter-of-factly rather than defensively—and **never** upgrade correlational or computational claims into causal proof (*"suggests"* must never be tightened into *"proves"* or *"demonstrates causally"*).
