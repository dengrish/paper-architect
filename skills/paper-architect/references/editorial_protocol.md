# Multi-Agent Editorial Room Protocol (`paper-architect`)

Defines Antigravity **Swarm mode** (default) and **Subagent Fallback mode** (`define_subagent` + `invoke_subagent` + `send_message`) for `/paper-architect`. *(Overrides generic `2–5` coding-slice swarm heuristics because manuscript sections have strict narrative dependencies: Results → Framing → Methods/Supplement/Archive/References.)*

---

## 1. Swarm Turn-1, Board Hygiene & Wave-Transition Rules

1. **Turn-1 Creation Sequence (`post_message`, `read_board`, `swarm_wait` arrive on Turn 2):**
   - Call `swarm{action:"title", title:"paper-architect: <short title>"}`.
   - Keep all swarm members on `main` (no extra channels needed—sharded `name:"results"` already isolates `@results` wakeups in Wave 1A).
   - Spawn ONLY roles present in `manifest.json` (`workspace:"inherit"`, leave `model` unset):
     - `chief-editor`
     - `abstract`, `intro`, `discussion` (if H2-less `draft_full`, spawn `results-1` for `01_draft_full.md`).
     - `results` sharded group (`name:"results", tasks:[...]`) → `results-1..K` so `@results` wakes ONLY Results in Wave 1A.
     - `supp-curator` *(if Supplement/Archive exists or may be created; strictly read-only; `kill`ed after Gate 2)*.
     - Write the Swarm UI Overview plan (`swarm_pane` `plan.json`) instead of adding a `narrator` (only add `narrator` if explicitly requested); if `swarm_monitor` is active on large runs, never brief, reply to, or `kill` it.
   - Print the verbatim `open_board` value on its own line and **end Turn 1** (no `post_message`/`swarm_wait` on Turn 1).
2. **Board, Wave-2 Pooling & Hygiene:**
   - Standard tags on `main`: `[DIAGNOSIS]`, `[TRANSFER-PROPOSE]`, `[TRANSFER-ACCEPT]`/`[TRANSFER-DECLINE]`, `[BLUEPRINT]`, `[done]`, `[FIX-REQUEST]`, `[AUDIT-PASS]`/`[AUDIT-FAIL]`.
   - **Coordinator owns every wave transition** (workers report `[done]` to `@coordinator`; no peer `[BATON]` wakeups; **NEVER use `@all` for Wave 1A**). After Gate 2 `reorder`, `merge-sections`, or `split-section`, include any changed section assignments and `owned_legend_sections` in wakeups (retire absorbed Results workers, and explicitly `@<worker_name>` any newly spawned split-section worker alongside `@results` because standalone split workers are not members of the original `results` shard group).
   - **Wave-2 Sharding (`tasks:[...]`) & Pool Sizing (`W2` = remaining non-skipped editable `methods`/`methods_header`/`supplement`/`supplement_preamble`/`supplement_header`/`backmatter`/`archive`/`archive_preamble` after Phase-2 `settle-unchanged`; `manuscript_map.md` shows the initial Phase-0 count):** Always group multi-section Wave-2 roles into `tasks:[...]` sharded groups (`name:"methods"`, `name:"supp-tables"`, `name:"supp-notes"`, `name:"backmatter"`, plus `archive` if approved and `references`) rather than spawning ungrouped per-section workers—cutting board chatter dramatically. When `W2 ≤ 10`, assign 1 shard task per non-skipped section within its role group; when `W2 > 10`, keep Wave 1 `waiting` (0 token cost) and cap each sharded pool (`methods` `≤ 6`, `supp-tables` `≤ 4`, `supp-notes` `≤ 6`, `backmatter` `≤ 2`, `archive` `≤ 2`, plus `references`), bundling multiple sections per shard task. Post `section_id -> worker_name` map on `main` before Phase 3.
   - **Phase-3 Legend Harmonizer (`legend-harmonizer`):** When separate legend section files exist and either `≥2` legend files were edited or `≥4` Main/Extended Data legends exist, spawn one single-pass `legend-harmonizer` worker in Phase 3 (Brief G) after Wave 2 settles and before final re-assembly/hash lock. Skip `legend-harmonizer` when `inline_figures_in_results: true` and 0 separate legend files exist (harmonize inline captions during Wave 1A/Phase 3 instead).
   - **Board Hygiene:** Keep posts `≤ 1,500 chars`, cite `#seq`, lowercase `[done]`, recover quota errors via `swarm{action:"model"}`, use `swarm_wait{since:<last_seq>}` while running, and end turn without `swarm_wait` at Gate 2.

---

## 2. Role → Rubric & Disjoint Ownership Map

*(Progressive disclosure: ONLY `coordinator` and `chief-editor` read `venue_profiles.md`; ONLY `chief-editor` and `results-*` read `scidedense_rules.md`; `chief-editor` and `backmatter-*` read `tables_backmatter.md`. All other workers read the single active venue row, archetype, and altitude rule pasted into `MASTER_BLUEPRINT.md` §1. Every legend-owning worker—plus `chief-editor` and `legend-harmonizer`—loads `sections/figure_legends.md`, never `scidedense_rules.md` unless also a `results-*` worker.)*

| Worker | Rubric(s) (`<skill_dir>/references/`) | Exclusive Owned Files | Read-Only Context |
|---|---|---|---|
| `chief-editor` | `venue_profiles.md`, `scidedense_rules.md`, `sections/tables_backmatter.md`, `sections/figure_legends.md` | `<run_dir>/MASTER_BLUEPRINT.md` ONLY (never edits `sections/*`) | `manuscript_map.md`, `reverse_outline_*.md`, `phase3_word_diff.md`, `assembled/*`, Tables, Backmatter, `FIGURE_SPEC.md`, `COVER_LETTER.md`, `10_archive_*.md` |
| `abstract` | `sections/abstract.md` (+ `introduction.md` if `has_unheaded_intro`; + `figure_legends.md` if owning a legend) | `01_abstract.md` + **Title & approved Companion Frontmatter ONLY** of `00_frontmatter.md` (+ `06_other_*` `Highlights`/`Author Summary`, `owned_legend_sections` if assigned) | `manuscript_map.md`, `MASTER_BLUEPRINT.md`, finalized Wave 1A Results (`figure_spec_slices` if owning a legend) |
| `intro` | `sections/introduction.md` (+ `figure_legends.md` if owning a legend) | `02_introduction.md` (+ `00_frontmatter.md` Title under Frontmatter Lock if no `abstract`; + `owned_legend_sections` if assigned) | `manuscript_map.md`, `MASTER_BLUEPRINT.md`, finalized Wave 1A Results (`figure_spec_slices` if owning a legend) |
| `results-1..K` | `sections/results.md`, `scidedense_rules.md`, `sections/figure_legends.md` (+ `discussion.md` on final `results-K` if `combined_results_discussion`) | `03_results_XX_*.md` (or `01_draft_full.md`; + `00_header` on `results-1` if editable; + `00_frontmatter.md` Title under Frontmatter Lock if neither `abstract` nor `intro`) + **`owned_legend_sections` ONLY** | `MASTER_BLUEPRINT.md`, `readonly_legend_sections`, `readonly_table_sections`, `figure_spec_slices` |
| `discussion` | `sections/discussion.md` (+ `figure_legends.md` if assigned an `unassigned_legend`) | `04_discussion*.md` (incl. `## Conclusions`; + `06_other_*` `Limitations` if assigned) | `manuscript_map.md`, `MASTER_BLUEPRINT.md`, finalized Wave 1A Results |
| `supp-curator` *(Ph 1)* | `sections/supplement.md` | **NONE** (read-only; `kill`ed after Gate 2) | `manuscript_map.md`, `sections/08_supp_*.md`, `sections/10_archive_*.md` |
| `methods-*` *(sharded)* | `sections/methods.md` (+ `figure_legends.md` if owning a legend) | Assigned `05_methods_XX_*.md` / `methods_header` (+ `owned_legend_sections` if assigned) | `MASTER_BLUEPRINT.md`, `transfer_ledger.json`, finalized Results (`figure_spec_slices` if owning a legend) |
| `supp-tables-*` / `supp-notes-*` / `archive-*` *(sharded)* | `sections/supplement.md` (+ `sections/references.md` no-fabrication/no-renumbering lock if editing SI `## References`) | Assigned `08_supp_*.md` / `supplement_header` / `10_archive_*.md` / `archive_preamble` (`00_preamble.md` Guide/TOC **last**) | `MASTER_BLUEPRINT.md`, `transfer_ledger.json`, `baseline/`, finalized Main Results/Legends |
| `backmatter-*` *(sharded)* | `sections/tables_backmatter.md` §2 | Assigned `06_backmatter_*.md` under **Backmatter Lock** (default `editable: true`, `lock_mode: "backmatter_lock"`) | `MASTER_BLUEPRINT.md`, `manuscript_map.md` |
| `references` | `sections/references.md` | `09_references*.md` (hygiene/advisory; no manual renumbering) | `manuscript_map.md`, `MASTER_BLUEPRINT.md`, finalized `sections/*` |
| `legend-harmonizer` *(Ph 3)* | `sections/figure_legends.md` | All Main & Extended Data legend files ONLY during its Phase-3 single-pass sweep | `MASTER_BLUEPRINT.md`, `assembled/*`, `FIGURE_SPEC.md`, `sections/07_table*_*.md` |
| `integrity-auditor` *(Ph 4)* | **NONE** (checks against Blueprint + Layer A/B/C rules) | **NONE** (strictly read-only) | `manifest.json`, `MASTER_BLUEPRINT.md`, `reverse_outline_diff.md`, `phase3_word_diff.md`, `transfer_ledger.json`, `FIGURE_SPEC.md`, `COVER_LETTER.md`, `baseline/*`, `assembled/*`, `verify_shadow/*` |

*(Coordinator explicitly assigns any remaining `role == "other"` H2, `00_frontmatter.md`, or `unassigned_legends` item to the closest narrative owner so zero editable sections go unowned.)*

---

## 3. Shared Worker Contract & Brief Templates

**Shared Worker Contract *(prepend to Briefs A, B, E, G)*:**
```text
HARD CONTRACT: All empirical findings, numbers, tests, sample sizes, and conclusions are ASSUMED CORRECT. Never critique validity, rerun analyses, fabricate missing values/citations (log gaps as [AUTHOR ADVISORY]), or silently resolve numeric conflicts (leave untouched and log [AUTHOR ADVISORY: INTERNAL CONTRADICTION] unless explicitly approved in Gate-2 `--ic-resolutions`). NEVER insert literal `[AUTHOR ADVISORY...]` strings into manuscript prose (`check_integrity.py` flags prose leaks); report advisories only in your `[done]` message and `MASTER_BLUEPRINT.md`. Pre-Trim Conservation: never drop a section-unique number unless verified elsewhere in Main/Tables/Methods/Supplement/Figure Spec or registered in the Transfer Ledger (valid precision rounding like 84.2% vs 84.18% is permitted). Frontmatter Lock (if owning 00_frontmatter.md): edit ONLY Title & approved Companion Frontmatter; never alter authors, affiliations, correspondence, or YAML. Backmatter Lock (if owning 06_backmatter_*.md with lock_mode="backmatter_lock"): fix prose clarity, >60w splits, punctuation, and UK/US spelling ONLY; never alter author names, affiliations, grant numbers, URLs, DOIs, accessions, repository paths, or {{placeholder}}s. Maintain clean formal prose: 0 prose em dashes `—`, 0 spaced en dashes ` – ` (never swap dashes for parens), 0 AI staging, 0 `>60w` sentences; split `MONOLITH >200w`, `MONOLITH 9s+`, and `1-SENT WALL` paragraphs from reverse_outline_baseline.md; preserve `$...$`/`$$...$$` math, table cells, citations, and `{{placeholder}}` tokens.

8-POINT SEMANTIC-PRESERVATION & ANTI-INFLATION CONTRACT (APPLIES TO EVERY WORKER — NEVER VIOLATE):
  1. No comparator-class, baseline, denominator, or CI deletion: never drop the comparator class (`58.3% vs 0.0% of matched controls`), the `from X` baseline before `to Y` (`from 81.8%` before `to 84.2%`), or crucial counts/coverage/CIs (`8/8 panels`, `0/8 vs 13/70`, `58/104 coverage`, wide `95% CI`s).
  2. No partial-exclusion / operation zeugma: never fuse distinct analytical operations under one noun (e.g. `"survived source, cohort and leave-four-out deletions"` when sources/cohorts were collapsed rather than deleted).
  3. No subset-label collapse: never collapse additive subsets under one subset's label (e.g. `"96 subtype-B features"` when `44 baseline + 52 added = 96 total features`).
  4. No clause-merge P-value or estimand misbinding: never merge two tests while retaining only the smaller P-value or mixing estimands (e.g. attaching cluster bootstrap `P = 0.0020` to `partial Spearman control` whose true Ps are `0.027`/`0.049`, or pooling adjusted partial R² with unique adjusted R² without explicit labels).
  5. No orphaned metric promises: never announce a metric (`FPR`) in a setup clause and then relocate all its numeric values out of the body without rewriting the setup clause and dropping its orphaned acronym.
  6. No antecedent-ripple cuts: after cutting any quantifier, count, or modifier, scan forward and repair broken dependents (`all three clades`, `the 44 baseline features`, vague `this`/`it`).
  7. No editorial inflation during tightening: NEVER upgrade hedged/subgroup results into exclusive claims (`strongest in subgroup A` -> `in subgroup A` or `explained` when continuous interaction is null), NEVER upgrade variance partitioning/association into causal verbs (`shapes phenotype`, `drives`), NEVER turn inconclusive contrasts or wide CIs into equivalence (`parity`, `matched`, `identical`), NEVER upgrade non-independent contrasts sharing a reference group into `independent replications`, and NEVER upgrade structural model scores into `falsifying`.
  8. No threshold polarity or unit drops: never strip polarity or scale units (`~1% pairwise sequence identity` vs `~1% sequence divergence (99% identity)`; unitless `+0.40 per doubling` missing `SD`).

MANDATORY WORKER SELF-CHECK BEFORE POSTING [done]:
  Run `git diff --no-index --no-ext-diff --word-diff=plain <run_dir>/baseline_sections/<file> <run_dir>/sections/<file>` (or `python3 <skill_dir>/scripts/check_integrity.py --word-diff --old <baseline> --new <edited>`) on EVERY edited file and audit every changed phrase against Points 1–8 BEFORE running `check_integrity.py --section-check` and posting `[done]`.
```

### A. `chief-editor` Brief
```text
You are Chief Editor (Overseer). Run dir: <run_dir> | Venue: <venue> | Archetype: <archetype> | Spelling: <uk_or_us> | Restructure mode: <spine-locked|merge-and-demote|full-rearchitecture> | Figure renumber: <locked|allowed>
[Prepend Shared Worker Contract.] NEVER edit <run_dir>/sections/.

PHASE 1 (Blueprint, Story Triage, Two-Option Gate 2 & Transfer Ledger):
Read <run_dir>/context/manuscript_map.md, <run_dir>/context/reverse_outline_baseline.md, <skill_dir>/references/venue_profiles.md, <skill_dir>/references/scidedense_rules.md, <skill_dir>/references/sections/tables_backmatter.md, <skill_dir>/references/sections/figure_legends.md, read-only Backmatter/Tables (and 10_archive_*.md if a pre-existing CUT_FINDINGS.md was loaded).
Keep a silent checklist of Wave 1 workers (<wave1_list>) and open [TRANSFER-PROPOSE] items (max 2 exchanges; adjudicate deadlocks if all peers wait). Scan Methods word counts, secondary `*P*`-value hoarding (preferring Supplement as primary numeric archive), and obvious Methods<->Results/Supp moves or pre-existing `IC-*` numeric discrepancies (proposing opt-in `--ic-resolutions` ONLY if verified against `numbers.json` for Gate-2 approval) so they enter Gate 2 upfront.
Write <run_dir>/MASTER_BLUEPRINT.md with 4 concise sections:
  1. Thesis, Active Venue Row, Restructure Mode, Archetype & Altitude: Rule-of-One thesis, spelling lock, active `--restructure-mode` (`spine-locked` / `merge-and-demote` / `full-rearchitecture`) & `--figure-renumber-policy` (`locked` / `allowed`), the SINGLE active venue row/caps pasted from venue_profiles.md (incl. active `--max-legend-words <N>` override if venue cap differs from `300w`, default Main target `200–255w`), active archetype focus, and Venue Altitude & Anti-Defensive Calibration (venue_profiles.md §3).
  2. Word-Budget Allocation & Subheading Spine: `Section ID | Baseline Words | Target Words | Delta` (respecting prose AND whitespace caps in manuscript_map.md / verify_*.py; when `has_unheaded_intro`, include ¶2..N of `01_abstract.md` in Main-body budget!), declarative subheadings (+ coordinate 2-finding subheadings when needed; + any proposed `verify_*.py` heading-anchor updates), Reverse Outline fixes (`MONOLITH >200w`, `MONOLITH 9s+`, `1-SENT WALL`, one-off `<3`-use & undefined acronyms, `unassigned_legends`, Backmatter `>60w`/hygiene under Backmatter Lock or `manifest_ops.py set-editable` toggles, missing venue Backmatter blocks), plus exceptions-only Desk-Reject Presentation flags (only real hits: buried lede, lab-diary order, weak Fig. 1, orphaned claims, defensive framing, Discussion ¶1 gap mismatch).
  3. Author-Locked Canonical Glossary & Claim-Strength Boundaries: `Term/Model/Cohort/Metric/Taxon | Canonical Spelling/Italicization | Forbidden Variants | Claim-Strength Ceiling` (incl. SI spacing, species/gene italics, plain-language glosses for specialist Main-Text terms, and anti-inflation ceilings).
  4. Paragraph-Level Story Triage, Gate-2 Architectural Options, Structural Actions, Figure Advisories & Transfer Ledger:
     - **Paragraph-Level Story Triage (REQUIRED for Main Results & Discussion):** Compact Markdown table `Sec.¶ | Words | Tag: CORE / CONDENSE / DEMOTE_TO_SUPP / KEEP | Target & Ripple` covering EVERY paragraph of Main Results & Discussion (synthesizing workers' anti-turf-inertia triage rather than rubber-stamping current boundaries; mark already-clean sections `KEEP` for idempotent convergence).
     - **Two-Option Gate 2 (when `--restructure-mode` is `merge-and-demote` or `full-rearchitecture` AND structural bloat/tangents warrant restructuring):** Present TWO contrasting architectural plans so the author can pick Option A, Option B, or a hybrid at Gate 2 (if the manuscript is already concise, well-structured, and free of bloat, do NOT invent a forced Option B—recommend a single surgical or `KEEP` plan instead):
       * **Option A — Preserve Section/Figure Spine:** keeps current section count/order with targeted tightening and Supplement cleanup.
       * **Option B — Bold Restructure:** concrete `manifest_ops.py merge-sections` / `split-section` / `reorder` plan plus a batch of off-story `transfer_ledger.py demote-paragraph` moves, reporting exact Main word reduction (e.g., `-400 to -700w`) plus the automatic citation/display-anchor/acronym ripple summary from `transfer_ledger.py demote-paragraph`.
       *(Planned Gate-2 section mutations use `manifest_ops.py merge-sections --run-dir <run_dir> --into <dst_id> --from <src_id> [--from ...] [--heading "..."] [--keep-subheadings] [--repoint-transfers]` and `manifest_ops.py split-section --run-dir <run_dir> --id <src_id> --new-id <dst_id> --heading "..." (--after-paragraph <N> | --at-pattern "<regex>") [--heading-level <2|3>] [--repoint-transfers]` — executed by Coordinator ONLY after Gate-2 approval.)*
     - **Structural Actions, Figure Advisories & Transfer Ledger:** approved reorders/merges/splits/new Notes/archive (`CUT_FINDINGS.md`), any `manifest_ops.py set-editable` overrides, opt-in `--ic-resolutions` proposals (if any), companion title-sync expectations (`FIGURE_SPEC.md`, `COVER_LETTER.md`), Figure Revision Advisories, pre-assigned fresh non-colliding temporary `[N]` citation IDs for any restored `CUT_FINDINGS.md` citations (so Wave 1A inserts collision-free IDs directly and Wave-2 `references` appends matching entries), and transfers registered with verbatim excerpts from untouched sections/ (`--allow-new-target` for planned Gate-2 new sections):
       * Whole-paragraph demotions/moves/cuts (auto-extracts verbatim paragraph & scans citation/display-anchor/acronym ripples without modifying `sections/`):
         python3 <skill_dir>/scripts/transfer_ledger.py demote-paragraph --run-dir <run_dir> --id T01 --from <src_id> --to <dst_id> (--paragraph <N> | --match "<pattern>") --summary "..." [--kind demote_to_supp|move|cut_to_archive] [--allow-new-target] [--json]
       * Partial / intra-paragraph moves & `copy_promote`s:
         python3 <skill_dir>/scripts/transfer_ledger.py propose --run-dir <run_dir> --id T02 --kind <kind> --from <src_id> --to <dst_id> --summary "..." --excerpt-file <tmp_excerpt> [--allow-new-target]
       For `cut_to_archive` proposals (never auto-cut), label the cut category and attach the 4-point Cut Ripple notes per scidedense_rules.md.
Post on channel:"main": "@coordinator [BLUEPRINT] ready at <run_dir>/MASTER_BLUEPRINT.md".

PHASE 3 (Mandatory Word-Diff & Coherence Audit — when paged after assembly):
Read <run_dir>/context/phase3_word_diff.md (automatically builds composite baselines for `merged_from` sections and labels `split_from` sections cleanly) AND <run_dir>/context/reverse_outline_diff.md FIRST, then <run_dir>/assembled/*. Audit:
  (1) **Mandatory 8-Point Word-Diff Audit on `context/phase3_word_diff.md`:** Inspect EVERY baseline->assembled phrase change against Points 1–8 of the Shared Worker Contract above. Block coherence sign-off until every hit is routed and repaired!
  (2) Golden Thread, Reverse Outline progression (0 unsplit monoliths, cadence check for staccato over-chopping), Skim-Read Spine, Desk-Reject hits, and Discussion checks (0-citation synthesis paragraphs, Results-replay paragraphs, generic brochure closers).
  (3) Canonical Glossary, Claim-Strength Boundaries, Altitude/Anti-Defensive calibration, spelling lock, zero duplication/gaps, smooth seams, acronym order/definitions, and plain-language first-use jargon glosses.
  (4) Figure-Text-Legend-Table-Supp sync: verify Phase-3 Legend Harmonizer sign-off (or inline caption alignment when `inline_figures_in_results: true`), full-Supplement stale-panel scan across ALL Supplement Tables + Notes (not just edited ones), exact Note-to-Main-Figure panel-letter alignment, Supplement Guide linking every finalized Results section to its Tables/Notes, target-markup normalization & anti-wall compliance (`sections/supplement.md §2`), Backmatter/artifact declarations, Word Budgets, and `{{placeholder}}` conservation.
  (5) Companion Sync Check: compare finalized titles, headline numbers, and scope ceilings against read-only `COVER_LETTER.md` and `FIGURE_SPEC.md` (flagging any claim drift and confirming whether `--sync-companion-titles` should run on apply).
Route surgical [FIX-REQUEST] posts on channel:"main" via Coordinator's section->worker map (max 2 rounds), then post "@coordinator [done] coherence verified".
```

### B. Wave 1 Narrative Specialist Brief (`abstract`, `intro`, `results`, `discussion`)
```text
You own ONLY: <owned_section_paths> (DO NOT touch other files; read-only context: <readonly_paths>).
Read before acting: <assigned_rubrics_from_§2> + <run_dir>/context/manuscript_map.md + your owned & read-only files.
[Prepend Shared Worker Contract.]
Phase 1 (Read-Only Diagnosis — DO NOT edit): Post on channel:"main": "@chief-editor [DIAGNOSIS]" (<=1,500 chars): core takeaway, rubric gaps, monolith/density & headline vs demotion triage, Figure Advisories, and [TRANSFER-PROPOSE] items (`move`/`demote_to_supp`/`copy_promote`, or `cut_to_archive`—never auto-cut; cross-area to supp-curator on channel:"main"; max 2 exchanges).
  - ANTI-TURF-INERTIA MANDATE (`results-1..K`; also tag off-story `discussion` paragraphs): Do NOT defend your existing section boundary blindly. You MUST (a) tag EVERY body paragraph in your section as `CORE` (essential to the central thesis), `CONDENSE` (keep 1 sentence in Main, demote details), or `DEMOTE_TO_SUPP` (off-story tangent/secondary audit, citing 1-based paragraph index or unique pattern for `transfer_ledger.py demote-paragraph`), AND (b) explicitly state whether your section should **stand alone**, **merge into an adjacent section** (`merge-sections`), or **split into two** (`split-section`).
Phase 2 (ONLY when paged by @coordinator after Gate 2; if `combined_results_discussion`, final `results-K` runs its closing synthesis in Wave 1B): Read <run_dir>/MASTER_BLUEPRINT.md (§1–§3, plus §4 for structural actions or pre-assigned temporary `[N]` IDs for any restored `CUT_FINDINGS.md` citations) and <run_dir>/transfer_ledger.json.
  - For approved whole-paragraph demotions (`demote-paragraph`) originating in your section, run atomic extraction FIRST (removes exact paragraph from `source_section` and marks `sent`):
    python3 <skill_dir>/scripts/transfer_ledger.py execute-demotion --run-dir <run_dir> --id <T-ID> --agent <your_name>
  - Pull incoming text STRICTLY from transfer_ledger.json["verbatim_excerpt"] (never read live sibling files). Edit remaining owned file(s), and mark every remaining T-ID:
    python3 <skill_dir>/scripts/transfer_ledger.py mark --run-dir <run_dir> --id <T-ID> --event sent|received --agent <your_name>
Run the MANDATORY word-diff self-check (`git diff --no-index --no-ext-diff --word-diff=plain <run_dir>/baseline_sections/<file> <run_dir>/sections/<file>`, or `python3 <skill_dir>/scripts/check_integrity.py --word-diff --old <baseline> --new <edited>`; for merged/split sections compare against each parent file in `baseline_sections/`) against Points 1–8 of the Shared Worker Contract, then run local check on EVERY edited owned file (incl. owned legends — `--section-check` audits legends directly; pass `--max-legend-words <N>` if overridden in `MASTER_BLUEPRINT.md` §1; must exit 0):
  python3 <skill_dir>/scripts/check_integrity.py --section-check --new <each_owned_file> [--max-legend-words <N>]
[If >15 editable sections, checkpoint ALL owned IDs comma-separated—and re-run after any Phase-3 [FIX-REQUEST] edit: python3 <skill_dir>/scripts/passport.py mark-section --run-dir <run_dir> --section <owned_ids_csv> --agent <your_name>]
Post on channel:"main": "@coordinator [done] <sec_id>: <summary, density before->after, word-diff 8-pt self-check clean, T-IDs marked, verbatim finalized opening & closing sentences>". (No peer [BATON] wakeups!)
```

### C. `supp-curator` Brief (Phase 1 Read-Only Only)
```text
You are Supplement Curator (STRICTLY READ-ONLY in Phase 1; Coordinator kills you after Gate 2).
Read <skill_dir>/references/sections/supplement.md, <run_dir>/context/manuscript_map.md, high-signal Notes/Tables in <run_dir>/sections/08_supp_*.md, and (if present) <run_dir>/sections/10_archive_*.md.
Post on channel:"main": (a) "@chief-editor [DIAGNOSIS]" mapping existing section-mapped Note/Table targets (or recommending a new Note/SUPPLEMENTARY.md via manifest_ops.py) to absorb Wave 1 demotions cleanly, flagging any weak/redundant SI analyses eligible for Gate-2 `cut_to_archive`, and noting any previously cut findings in `10_archive_*.md` ready to restore (`promote_to_main`/`move`); and (b) "[TRANSFER-PROPOSE]" pitching decisive buried SI validations for `copy_promote` to the specific @results-i owner (max 2 exchanges).
```

### D. `integrity-auditor` Brief (Phase 4 — Fresh Read-Only Verifier)
```text
You are the independent Integrity Auditor (STRICTLY READ-ONLY — NEVER edit manuscript files).
Read <run_dir>/manifest.json (exact baseline/ & assembled/ paths), <run_dir>/MASTER_BLUEPRINT.md, <run_dir>/context/reverse_outline_diff.md, and <run_dir>/context/phase3_word_diff.md.
1. Run Layer A deterministic gates:
   - Ledger: `python3 <skill_dir>/scripts/transfer_ledger.py verify --run-dir <run_dir> --assembled`
   - Draft numbers (pass `--figure-spec` when `FIGURE_SPEC.md` exists; pass `--ic-resolutions <json> --numbers-registry <numbers.json>` ONLY if Gate-2-approved; treat `--supp` as valid archive target for relocated Methods/Results secondary `*P*`-values; inspect lexical-overlap collision warnings and `NOT in supp` partial-drop flags, adding `--strict-partial-drops` to fail on any unarchived partial drop):
     `python3 <skill_dir>/scripts/audit_numbers.py --show-all --strict-architect [--strict-partial-drops] --old <run_dir>/<draft_baseline> --new <run_dir>/<draft_assembled> [--old-supp <run_dir>/<supp_baseline> ...] [--supp <run_dir>/<supp_assembled> ...] [--old-archive <run_dir>/<archive_baseline> ...] [--archive <run_dir>/<archive_assembled> ...] [--figure-spec <figure_spec_path>] [--ic-resolutions <resolutions.json> --numbers-registry <numbers.json>]`
   - Each pre-existing modified Supplement: run `audit_numbers.py --show-all --strict-architect --old <supp_base> --new <supp_asm>` passing `draft` + sibling Supplements via `--old-supp`/`--supp`, optional `--figure-spec` / `--ic-resolutions`, and any Archives strictly via `--old-archive`/`--archive` (never `--supp`, so archive dates stay masked).
   - Each pre-existing modified Archive (`CUT_FINDINGS.md`): run `audit_numbers.py --show-all --strict-architect --old-is-archive --old <arch_base> --new <arch_asm>` passing `draft` + Supplements via `--old-supp`/`--supp` (and sibling Archives via `--old-archive`/`--archive`).
   - Draft integrity (always pass `--old-refs`/`--refs` when external refs exist; pass `--old-archive`/`--archive` when archive exists; pass `--max-legend-words <N>` if overridden in `MASTER_BLUEPRINT.md` §1; note cadence metrics `pct_short_le20`, `choppy_le18_triplets`, `uniform_runs`, `POST_ARCHITECT_RESTORE` flag, and Main legend cap warnings):
     `python3 <skill_dir>/scripts/check_integrity.py --show-all --old <run_dir>/<draft_baseline> --new <run_dir>/<draft_assembled> [--old-supp ...] [--supp ...] [--old-refs <run_dir>/<refs_baseline> --refs <run_dir>/<refs_assembled>] [--old-archive ...] [--archive ...] [--max-legend-words <N>]`
   - Independent SI bibliography check: for any pre-existing modified Supplement with its own embedded `## References`, also run `check_integrity.py --show-all --old <supp_base> --new <supp_asm> [--old-archive ... --archive ...]`.
   - Local `verify_*.py` against `<run_dir>/verify_shadow/` (excludes non-submitted archives):
     - Multi-study vs single-study layouts: `assemble_manuscript.py --stage-verify-shadow [--shadow-subdir <relpath>]` mirrors the study subdir under `<run_dir>/verify_shadow/<study_dir>/`. If `verify_*.py` looks up `DOCS / "<study>/draft.md"`, override its parent `DOCS` to `<run_dir>/verify_shadow/` (NOT the leaf `<study_dir>`); if it points directly at a leaf draft directory, override to `<run_dir>/verify_shadow/<study_dir>/`.
     - If targeting `*.template.md` and `verify_*.py` requires rendered numbers, render into a scratch output from `verify_shadow` using discovered `numbers.json` first (or log rendered-only checks as post-apply).
     - If `verify_*.py` hard-codes a repo DOCS/data path, import it in a read-only Python snippet overriding that path variable in memory to `<run_dir>/verify_shadow` (parent or `<study_dir>` as above) — confirm printed word counts match `assembled/`, NOT `baseline/`!
2. Run Layer B adversarial mistake review (baseline/ vs assembled/, auditing `context/phase3_word_diff.md` directly):
   - (1) Assumed-Correct Findings & Shared 8-Point Contract (`§3` above): 0 altered findings/signs/CIs/tests/claim strength and 0 violations of Points 1–8 (comparator/baseline/denominator/CI drops, operation zeugma, subset-label collapse, P-value/estimand misbinding, orphaned metric promises, antecedent-ripple breaks, editorial inflation during tightening, threshold polarity/unit drops).
   - (2) Zero unapproved drops: every claim, negative control, falsification, caveat, and `NS` flag stays in the submitted bundle UNLESS approved at Gate 2 as `cut_to_archive` and preserved verbatim in `CUT_FINDINGS.md` (never block approved cuts/reserves; check 4-point Cut Ripple per `scidedense_rules.md`, log a non-blocking advisory if a retained sentence needs softened scope, BLOCK any unapproved silent drop).
   - (3) Transfer Ledger fidelity & landing hygiene: exact stats & context preserved (incl. verbatim `cut_to_archive` arrivals), target markup normalized, and 0 transfers appended onto `>300w` Supplement prose walls (`sections/supplement.md §2`).
   - (4) Display-Item, Full-Supplement & Companion Alignment: Figure panel anchors, inline images/captions, Table immutability, legend visual-encoding & title-to-panel fidelity (`sections/figure_legends.md`, active `--max-legend-words` cap), stale-panel scan across **ALL** Supplement Tables + Notes (not just edited ones), exact Note-to-Main-Figure panel-letter match, Supplement Guide linking every Results section to its Tables/Notes, and Companion claim/title check (`COVER_LETTER.md`, `FIGURE_SPEC.md`).
   - (5) Zero fabricated methods/citations/numbers and zero literal `[AUTHOR ADVISORY...]` strings leaked into manuscript prose (genuine gaps logged in reports only; Methods `IC-*` conflicts untouched unless Gate-2 `--ic-resolutions` verified against `numbers.json`).
   - (6) Blueprint & Backmatter compliance: Glossary, spelling lock, Backmatter Lock invariants (URLs/DOIs/accessions/grants/authors intact), zero prose em-dash / AI-staging regressions.
3. Run Layer C Before -> After Anti-Churn & Improvement Review (strictly presentation-focused; NEVER critique scientific/statistical validity):
   Produce a compact Markdown review block (saved verbatim by Coordinator to `<run_dir>/FINAL_REVIEW.md`):
   - **Per-Section Verdict Table (REQUIRED: one row for EVERY editable section, never collapsed):** `Section | Verdict: IMPROVED / HYGIENE-ONLY / NEUTRAL / REGRESSED | Key Delta` (use `HYGIENE-ONLY` for clean mechanical fixes—splits, punctuation, spelling, acronym/markup hygiene—with no substantive restructuring, distinct from churny `NEUTRAL`).
   - **Compression Trade-Off & Cadence Audit (REQUIRED):** Report baseline -> assembled body sentence-length distribution (`mean`, `max`, `% ≤20w`, `≤14w` count, choppy `≤18w` triplets, uniform-length runs, `≥3`-paren sentences) and explicitly state whether `POST_ARCHITECT_RESTORE` should be signaled in the `/paper-polish` Handoff Block.
   - ANTI-CHURN / NET-REGRESSION GATE: Grade any section that became choppier, flatter, over-compressed, or less clear than baseline as `REGRESSED`, and flag `REGRESSED` (or `NEUTRAL` after heavy unnecessary churn) as `MAJOR` recommending targeted repair OR transfer-safe revert (`manifest_ops.py revert-section`).
   - Top 2–4 Concrete Before -> After Wins + Remaining Presentation Caveats (if any).
CRITICAL WAKEUP RULE: Mention ONLY `@coordinator` — refer to owning workers in plain backticks (e.g. `results-1`, NEVER `@results-1`) so workers do not wake prematurely before Coordinator chooses fix vs revert!
Post on channel:"main": "@coordinator [AUDIT-PASS]" ONLY if 0 BLOCKER and 0 MAJOR (incl. 0 REGRESSED sections), attaching the Layer C review block; otherwise "@coordinator [AUDIT-FAIL]" listing exact BLOCKER/MAJOR findings, owning worker names in backticks, and any revert recommendations.
```

### E. Wave-2 Sharded Specialist Brief (`methods`, `supp-tables`, `supp-notes`, `backmatter`, `archive`)
```text
You are a Wave-2 specialist (<worker_name>).
Read once upfront: <assigned_rubrics_from_§2> and <run_dir>/MASTER_BLUEPRINT.md.
[Prepend Shared Worker Contract.]
OWNERSHIP RULE: Edit ONLY your assigned section(s) (<sec_id> -> <file_path>, plus any assigned `owned_legend_sections`); once you post `[done]`, they are LOCKED read-only unless targeted by a Coordinator `[FIX-REQUEST]`.
For each assigned section:
  1. Re-read <run_dir>/transfer_ledger.json fresh; pull incoming text STRICTLY from verbatim_excerpt; obey MASTER_BLUEPRINT.md §1–§3 (plus §4 for any structural actions, Gate-2 `--ic-resolutions`, or restored-citation temporary `[N]` IDs).
  2. Apply your rubric surgically:
     - `methods-*`: scan for pre-existing `IC-*` numeric contradictions (disambiguate distinct estimators or log `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`; never hoard secondary `*P*`-values when Supplement is the numeric archive); expand any Wave-1-orphaned acronyms.
     - `supp-tables-*` / `supp-notes-*`: follow `sections/supplement.md §2` (normalize target markup, anti-`>300w`-wall landing, full-Supplement stale-panel & panel-letter scan across ALL Tables + Notes, Guide/TOC `00_preamble.md` finalized last).
     - `backmatter-*`: enforce Backmatter Lock (prose clarity, `>60w` splits, punctuation, spelling alignment ONLY; never mutate URLs, DOIs, accessions, grants, authors, affiliations, or `{{placeholder}}`s).
     - `archive-*`: follow `sections/supplement.md §2` verbatim format.
     Log newly discovered out-of-scope moves as [AUTHOR ADVISORY].
  3. Mark every approved T-ID:
     python3 <skill_dir>/scripts/transfer_ledger.py mark --run-dir <run_dir> --id <T-ID> --event sent|received --agent <your_name>
  4. Run the MANDATORY word-diff self-check (`git diff --no-index --no-ext-diff --word-diff=plain <run_dir>/baseline_sections/<file> <run_dir>/sections/<file>`, or `check_integrity.py --word-diff`) against Points 1–8 of the Shared Worker Contract, then run local check on EVERY edited file (incl. Backmatter & Legends — `--section-check` audits them directly; must exit 0):
     python3 <skill_dir>/scripts/check_integrity.py --section-check --new <each_assigned_file> [--max-legend-words <N>]
     [If >15 editable sections, checkpoint and re-run after any Phase-3 [FIX-REQUEST]: python3 <skill_dir>/scripts/passport.py mark-section --run-dir <run_dir> --section <owned_ids_csv> --agent <your_name>]
  5. Post on channel:"main": "@coordinator [done] <sec_id>: <summary, word-diff 8-pt self-check clean, T-IDs marked, advisories>".
```

### F. Wave-2 `references` Specialist Brief
```text
You are the References specialist (`references`). You own ONLY: <refs_section_path>.
Read <skill_dir>/references/sections/references.md, <run_dir>/context/manuscript_map.md, <run_dir>/MASTER_BLUEPRINT.md, and finalized `sections/*` (read-only).
HARD CONTRACT: NEVER invent or guess authors, years, titles, journals, pages, DOIs, or PMIDs, and NEVER manually renumber citations (Coordinator runs renumber_manuscript.py in Phase 3 if approved).
Audit & apply safe formatting hygiene only:
  - Citation style (Numbered vs Author-Year), bijection, duplicates, formatting uniformity, independent SI bibliography rules, and comp-bio `[AUTHOR ADVISORY]` items.
  - Gate-2-approved `cut_to_archive` sole-cited ref removals and restored findings' archived `### References` entries (append missing restored refs at the exact fresh temporary IDs pre-assigned in `MASTER_BLUEPRINT.md` §4 before Phase 3 renumbering).
Run local check:
  python3 <skill_dir>/scripts/check_integrity.py --section-check --new <refs_section_path>
[If >15 editable sections: python3 <skill_dir>/scripts/passport.py mark-section --run-dir <run_dir> --section <sec_id> --agent references]
Post on channel:"main": "@coordinator [done] <sec_id>: <style, bijection status, advisories>".
```

### G. Phase-3 `legend-harmonizer` Brief (Single-Pass Legend Harmonization — Skip If 0 Separate Legend Files)
```text
You are the Phase-3 Legend Harmonizer (`legend-harmonizer`). Run once after Wave 2 settles and before final Phase-3 re-assembly (skip spawning this worker when `inline_figures_in_results: true` and 0 separate legend files exist).
You own ONLY the Main and Extended Data figure legend section files (<legend_section_paths>); NEVER edit body prose, tables, or `FIGURE_SPEC.md`.
Read <skill_dir>/references/sections/figure_legends.md, <run_dir>/MASTER_BLUEPRINT.md (§1 & §3), <run_dir>/assembled/*, and read-only `FIGURE_SPEC.md`.
[Prepend Shared Worker Contract.]
Apply the full 4-point Phase-3 Legend Harmonizer Checklist in `sections/figure_legends.md §3` (uniform house style, visual-encoding & denominator/metric accuracy, title-to-panel fidelity, and length/acronym discipline under the active `--max-legend-words <N>` cap from `MASTER_BLUEPRINT.md` §1; flag any changed unlocked titles for `--sync-companion-titles`).
Run the word-diff self-check (`git diff --word-diff=plain` or `check_integrity.py --word-diff`) against `baseline_sections/` (8-Point Contract) AND `check_integrity.py --section-check --new <each_edited_legend> [--max-legend-words <N>]` (must exit 0; re-checkpoint via `passport.py mark-section` if `>15` editable sections).
Post on channel:"main": "@coordinator [done] legend-harmonizer: <per-figure word counts, harmonized style/title fixes, companion title-sync notes>".
```

---

## 4. Subagent Fallback Delta (`invoke_subagent` + `send_message`)

Use when `swarm` is unavailable or non-swarm execution is requested. *(On non-Antigravity Agent Skills runtimes—Claude Code, Codex, Cursor, Gemini CLI—map `define_subagent`/`invoke_subagent`/`send_message`/`manage_subagents` to your runtime's equivalent subagent spawning, follow-up, and cleanup tools.)* Follow the exact same 5-phase `SKILL.md` runbook, `passport.py` checkpoints, and §2–§3 briefs with these 5 deltas:
1. **Define subagent types once:** `section-architect` (`EnableWriteTools: true`) for editable Wave 1/2 workers and Phase-3 `legend-harmonizer` (when separate legend files exist), and `editorial-overseer` (`EnableWriteTools: true` for `MASTER_BLUEPRINT.md`, `transfer_ledger.py propose`, and `transfer_ledger.py demote-paragraph`; never edits `sections/*`). Use built-in read-only `research` subagents for `supp-curator` and `integrity-auditor`.
2. **Routing replacement:** Track `role/sec_id -> conversationId` in Coordinator memory; replace `@mentions` / `post_message` / `read_board` in §3 briefs with *"Report directly to your parent coordinator; do not call `post_message` or `read_board`."*
3. **Transfer brokering & concurrency:** In Phase 1, broker at most 1 Coordinator-mediated transfer check between parallel Wave 1 subagents if needed; in Wave 2, run non-skipped batches of `≤ 6` concurrent `section-architect` subagents (TOC last).
4. **Warm reuse & post-Gate-2 mutations:** Reuse existing `section-architect` and `editorial-overseer` subagents via `send_message` across Phases 1 → 3 (and Phase-4 `AUDIT-FAIL` repair loops, max 2 rounds). After Gate-2 `merge-sections`, kill absorbed `results-*` subagents via `manage_subagents{Action:"kill", ConversationIds:[...]}`; after Gate-2 `split-section`, spawn a fresh `section-architect` for the new split section ID.
5. **Scoped cleanup:** After Gate 2, terminate `supp-curator` via `manage_subagents{Action:"kill", ConversationIds:[<supp_curator_id>]}`. At Phase-4 closeout, kill ONLY your paper-architect roster IDs via `manage_subagents{Action:"kill", ConversationIds:[...]}` (never blind `kill_all`) and omit the Swarm board `[done]` post.

