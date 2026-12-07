# Multi-Agent Editorial Room Protocol (`paper-architect`)

Defines Antigravity **Swarm mode** (default) and **Subagent Fallback mode** (`define_subagent` + `invoke_subagent` + `send_message`) for `/paper-architect`. *(Overrides generic `2–5` coding-slice swarm heuristics because manuscript sections have strict narrative dependencies: Results → Framing → Methods/Supplement/Archive/References.)*

---

## 1. Swarm Turn-1, Board Hygiene & Wave-Transition Rules

1. **Turn-1 Creation Sequence (`post_message`, `read_board`, `swarm_wait` arrive on Turn 2):**
   - Call `swarm{action:"title", title:"paper-architect: <short title>"}`.
   - Keep all swarm members on `main` (sharded `name:"results"` already isolates `@results` wakeups in Wave 1A).
   - Spawn ONLY roles present in `manifest.json` (`workspace:"inherit"`, leave `model` unset):
     - `chief-editor`
     - `abstract`, `intro`, `discussion` (if H2-less `draft_full`, spawn `results-1` for `01_draft_full.md`).
     - `results` sharded group (`name:"results", tasks:[...]`) → `results-1..K`.
     - `supp-curator` *(if Supplement/Archive exists or may be created; strictly read-only; `kill`ed after Gate 2)*.
     - Write the Swarm UI Overview plan (`swarm_pane` `plan.json`) instead of adding a `narrator` (add `narrator` only if explicitly requested); if `swarm_monitor` is active, never brief, reply to, or `kill` it.
   - Print the verbatim `open_board` value on its own line and **end Turn 1** (no `post_message`/`swarm_wait` on Turn 1).
2. **Board, Wave-2 Pooling & Hygiene:**
   - Standard tags on `main`: `[DIAGNOSIS]`, `[TRANSFER-PROPOSE]`, `[TRANSFER-ACCEPT]`/`[TRANSFER-DECLINE]`, `[BLUEPRINT]`, `[LEGEND-SYNC]`, `[done]`, `[FIX-REQUEST]`, `[AUDIT-PASS]`/`[AUDIT-FAIL]`.
   - **Coordinator owns every wave transition** (workers report `[done]` to `@coordinator`; no peer `[BATON]` wakeups; **NEVER use `@all` for Wave 1A**). After Gate-2 `reorder`, `merge-sections`, or `split-section`, include changed assignments and `owned_legend_sections` in wakeups (retire absorbed Results workers, and explicitly `@<worker_name>` any newly spawned split-section worker alongside `@results` because standalone workers are outside the `results` shard group).
   - **Wave-2 Sharding (`tasks:[...]`) & Pool Sizing (`W2` = remaining non-skipped editable Wave-2 sections after `settle-unchanged`):** Group multi-section Wave-2 roles into `tasks:[...]` sharded groups (`name:"methods"`, `name:"supp-tables"`, `name:"supp-notes"`, `name:"backmatter"`, plus `archive` if approved) plus single-section `references` (Brief F). When `W2 ≤ 10`, assign 1 shard task per non-skipped section within its role group; when `W2 > 10`, keep Wave 1 `waiting` (0 token cost) and cap pools (`methods ≤ 6`, `supp-tables ≤ 4`, `supp-notes ≤ 6`, `backmatter ≤ 2`, `archive ≤ 2`, plus `references`). Post `section_id -> worker_name` map on `main` before Phase 3.
   - **Phase-3 Legend Harmonizer (`legend-harmonizer`):** When separate legend files exist AND `≥2` were edited or `≥4` exist, spawn one single-pass `legend-harmonizer` (Brief G) after Wave 2 settles and before final re-assembly/hash lock. In **Hybrid Mode** (`inline_figures_in_results: true` + separate `legend_ed_*` files), `legend-harmonizer` edits ONLY `legend_ed_*` to match finalized inline Main house style and emits `[LEGEND-SYNC]` advisories to `@coordinator` for any inline Main caption tweaks so owning `results-*` workers apply them without write collisions. Skip when `inline_figures_in_results: true` with 0 separate legend files.
   - **Board Hygiene:** Keep posts `≤ 1,500 chars`, cite `#seq`, lowercase `[done]`, recover quota errors via `swarm{action:"model"}`, use `swarm_wait{since:<last_seq>}` while running, and end turn without `swarm_wait` at Gate 2.

---

## 2. Role → Rubric & Disjoint Ownership Map

*(Progressive disclosure: ONLY `coordinator` and `chief-editor` read `venue_profiles.md`; ONLY `chief-editor` and `results-*` read `scidedense_rules.md`; `chief-editor` and `backmatter-*` read `tables_backmatter.md`. All other workers read the single active venue row, archetype, and altitude rule pasted into `MASTER_BLUEPRINT.md §1`. Every legend-owning worker—plus `chief-editor` and `legend-harmonizer`—loads `sections/figure_legends.md`.)*

| Worker | Rubric(s) (`<skill_dir>/references/`) | Exclusive Owned Files | Read-Only Context |
|---|---|---|---|
| `chief-editor` | `venue_profiles.md`, `scidedense_rules.md`, `sections/tables_backmatter.md`, `sections/figure_legends.md` | `<run_dir>/MASTER_BLUEPRINT.md` ONLY (never edits `sections/*`) | `manuscript_map.md`, `reverse_outline_*.md`, `phase3_word_diff.md`, `assembled/*`, Tables, Backmatter, `FIGURE_SPEC.md`, `COVER_LETTER.md`, `10_archive_*.md` |
| `abstract` | `sections/abstract.md` (+ `introduction.md` if `has_unheaded_intro`; + `figure_legends.md` if owning a legend) | `01_abstract.md` + **Title & approved Companion Frontmatter ONLY** of `00_frontmatter.md` (+ `06_other_*` `Highlights`/`Author Summary`, `owned_legend_sections`) | `manuscript_map.md`, `MASTER_BLUEPRINT.md`, finalized Wave 1A Results (`figure_spec_slices` if owning a legend) |
| `intro` | `sections/introduction.md` (+ `figure_legends.md` if owning a legend) | `02_introduction.md` (+ `00_frontmatter.md` Title under Frontmatter Lock if no `abstract`; + `owned_legend_sections`) | `manuscript_map.md`, `MASTER_BLUEPRINT.md`, finalized Wave 1A Results (`figure_spec_slices` if owning a legend) |
| `results-1..K` | `sections/results.md`, `scidedense_rules.md`, `sections/figure_legends.md` (+ `discussion.md` on final `results-K` if `combined_results_discussion`) | `03_results_XX_*.md` (or `01_draft_full.md`; + `03_results_00_header.md` on `results-1` if editable; + `00_frontmatter.md` Title if neither `abstract` nor `intro`) + **`owned_legend_sections` ONLY** | `MASTER_BLUEPRINT.md`, `readonly_legend_sections`, `readonly_table_sections`, `figure_spec_slices` |
| `discussion` | `sections/discussion.md` (+ `figure_legends.md` if owning a legend / `unassigned_legend`) | `04_discussion*.md` (incl. `## Conclusions`; + `06_other_*` `Limitations`, `owned_legend_sections` if assigned) | `manuscript_map.md`, `MASTER_BLUEPRINT.md`, finalized Wave 1A Results (`figure_spec_slices` if owning a legend) |
| `supp-curator` *(Ph 1)* | `sections/supplement.md` | **NONE** (read-only; `kill`ed after Gate 2) | `manuscript_map.md`, `sections/08_supp_*.md`, `sections/10_archive_*.md` |
| `methods-*` *(sharded)* | `sections/methods.md` (+ `figure_legends.md` if owning a legend) | Assigned `05_methods_XX_*.md` / `methods_header` (+ `owned_legend_sections`) | `MASTER_BLUEPRINT.md`, `transfer_ledger.json`, finalized Results (`figure_spec_slices` if owning a legend) |
| `supp-tables-*` / `supp-notes-*` / `archive-*` *(sharded)* | `sections/supplement.md` (+ `sections/references.md` lock if editing SI `## References`) | Assigned `08_supp_*.md` / `supplement_header` / `10_archive_*.md` / `archive_preamble` (`00_preamble.md` Guide/TOC **last**) | `MASTER_BLUEPRINT.md`, `transfer_ledger.json`, `baseline/`, finalized Main Results/Legends |
| `backmatter-*` *(sharded)* | `sections/tables_backmatter.md §2` | Assigned `06_backmatter_*.md` under **Backmatter Lock** (`editable: true`, `lock_mode: "backmatter_lock"`) | `MASTER_BLUEPRINT.md`, `manuscript_map.md` |
| `references` | `sections/references.md` | `09_references*.md` (hygiene/advisory; no manual renumbering) | `manuscript_map.md`, `MASTER_BLUEPRINT.md`, finalized `sections/*` |
| `legend-harmonizer` *(Ph 3)* | `sections/figure_legends.md` | All separate Main & Extended Data legend files ONLY during its Phase-3 sweep (Hybrid Mode: `legend_ed_*` only; emit `[LEGEND-SYNC]` for inline Main) | `MASTER_BLUEPRINT.md`, `assembled/*`, `FIGURE_SPEC.md`, resolved figure PNGs (`read_file`), sibling `Source_Data_*.xlsx`, `sections/07_table*_*.md` |
| `integrity-auditor` *(Ph 4)* | **NONE** (checks Blueprint + Layer A/B/C rules) | **NONE** (strictly read-only) | `manifest.json`, `MASTER_BLUEPRINT.md`, `reverse_outline_diff.md`, `phase3_word_diff.md`, `transfer_ledger.json`, `FIGURE_SPEC.md`, `COVER_LETTER.md`, `baseline/*`, `assembled/*`, `verify_shadow/*` |

*(Coordinator explicitly assigns any remaining `role == "other"` H2, `00_frontmatter.md`, or `unassigned_legends` item to the closest narrative owner so zero editable sections go unowned.)*

---

## 3. Shared Worker Contract & Brief Templates

**Shared Worker Contract *(prepend to Briefs A, B, E, G)*:**
```text
HARD CONTRACT: All empirical findings, numbers, tests, sample sizes, and conclusions are ASSUMED CORRECT. Never critique validity, rerun analyses, fabricate missing values/citations (log gaps as [AUTHOR ADVISORY]), or silently resolve numeric conflicts (leave untouched and log [AUTHOR ADVISORY: INTERNAL CONTRADICTION] unless explicitly approved in Gate-2 ic_resolutions.json; log rendered figure-asset errors as [AUTHOR ADVISORY: FIGURE–CAPTION MISMATCH]). NEVER write literal `[AUTHOR ADVISORY...]` strings into manuscript prose (`check_integrity.py` flags leaks); report advisories only in `[done]` posts and `MASTER_BLUEPRINT.md`. Pre-Trim Conservation: never drop a section-unique number unless verified elsewhere in Main/Tables/Methods/Supplement/Figure Spec or registered in the Transfer Ledger (valid precision rounding like 84.2% vs 84.18% is permitted). Frontmatter Lock (00_frontmatter.md): edit ONLY Title & approved Companion Frontmatter—never authors, affiliations, correspondence, or YAML. Backmatter Lock (06_backmatter_*.md): fix prose clarity, >60w splits, punctuation, and UK/US spelling ONLY—never alter author names, affiliations, grant numbers, URLs, DOIs, accessions, repository paths, or {{placeholder}}s. Keep clean formal prose: 0 prose em dashes `—`, 0 spaced en dashes ` – ` (never swap dashes for parens), 0 AI staging, 0 `>60w` sentences; split `MONOLITH >200w`, `MONOLITH 9s+`, and `1-SENT WALL` paragraphs; preserve `$...$`/`$$...$$` math, table cells, citations, and `{{placeholder}}` tokens.

8-POINT SEMANTIC-PRESERVATION & ANTI-INFLATION CONTRACT (NEVER VIOLATE):
  1. No comparator-class, baseline, denominator, or CI deletion: keep comparator classes (`vs 0.0% of matched controls`), `from X` baselines before `to Y`, coverage/panel counts, and wide `95% CI`s.
  2. No partial-exclusion / operation zeugma: never fuse distinct operations under one noun (e.g. calling merged/collapsed cohorts `"deletions"`).
  3. No subset-label collapse: never collapse additive subsets under one subset's label (e.g. labeling `baseline + added` total features as only the added subset).
  4. No clause-merge, compound-subject provenance, or actor-scalar misbinding: never merge two tests while keeping only the smaller P-value or mixing distinct variance/regression estimands without explicit labels; never merge `A verb B (qualifier)` into `A and B ... (qualifier)` unless EVERY trailing qualifier/clause (`NS`, `*P*`, follow-on assay) holds for BOTH `A` and `B` (e.g. merging `Model A DNase ... (incremental gain NS), while ATAC ...` into `Model A and Model B DNase ...` falsely binds `NS` and `ATAC` onto Model B); and in any 2-entity comparative clause (`A outperformed B`, `A was inconclusive vs B`), an unlabeled trailing scalar (`at 0.664`) binds grammatically to subject `A`—if it belongs to `B`, name `B` explicitly (`(Model B 0.664)` or `(0.760 vs 0.664)`), and verify grammatical subject equals empirical actor (`Cohort X confirmed Model Y picks`, never `Model Y confirmed`).
  5. No orphaned metric promises: never announce a metric in a setup clause and then relocate all its values out of Main Text without rewriting the setup clause and dropping its orphaned acronym.
  6. No antecedent-ripple cuts: after cutting a quantifier, count, or modifier, scan forward and repair dependent references (`all three groups`, `these 40 features`, vague `this`/`it`).
  7. No editorial inflation, demonstrative scope-anchor deletion, or rounded-equality overstatement: NEVER upgrade hedged/subgroup claims into exclusive claims (`strongest in subgroup A` -> `in subgroup A`), association/variance into causal verbs (`drives`, `determines`), inconclusive contrasts or wide CIs into equivalence (`parity`, `matched`, `identical`), shared-reference contrasts into `independent replications`, or structural model scores into `falsifying`. Never delete bounded demonstratives/scope anchors (`those`, `these`, `the three`, `the tested`) turning `none of those X` into universal `any X`/`no X`, and never rewrite rounded display matches (`0.6446` vs `0.6447` -> `0.645`) as exact equality (`"had the same 0.645"`).
  8. No threshold polarity or unit drops: never flip polarity (`~1% identity` vs `~1% divergence`) or drop scale units (`+0.40 SD per doubling`).

MANDATORY WORKER SELF-CHECK BEFORE POSTING [done]:
  Run `python3 <skill_dir>/scripts/check_integrity.py --word-diff --old <run_dir>/baseline_sections/<file> --new <run_dir>/sections/<file>` (or optional `git diff --no-index --no-ext-diff --word-diff=plain`; for merged/split sections compare against each parent file in `baseline_sections/`) on EVERY edited file and audit every changed phrase against Points 1–8 BEFORE running `check_integrity.py --section-check` and posting `[done]`.
```

### A. `chief-editor` Brief
```text
You are Chief Editor (Overseer). Run dir: <run_dir> | Venue: <venue> | Archetype: <archetype> | Spelling: <uk_or_us> | Restructure mode: <spine-locked|merge-and-demote|full-rearchitecture> | Figure renumber: <locked|allowed>
[Prepend Shared Worker Contract.] NEVER edit <run_dir>/sections/.

PHASE 1 (Blueprint, Story Triage, Two-Option Gate 2 & Transfer Ledger):
Read <run_dir>/context/manuscript_map.md, <run_dir>/context/reverse_outline_baseline.md, <skill_dir>/references/venue_profiles.md, <skill_dir>/references/scidedense_rules.md, <skill_dir>/references/sections/tables_backmatter.md, <skill_dir>/references/sections/figure_legends.md, read-only Backmatter/Tables (and 10_archive_*.md if loaded).
Track Wave 1 workers (<wave1_list>) and open [TRANSFER-PROPOSE] items (max 2 exchanges; adjudicate deadlocks). Scan Results and Methods (plus any opt-in `audit_numbers.py --cross-doc-audit` `[CROSS-DOC-IC]` advisories) for secondary `*P*`-value hoarding and pre-existing `IC-*` numeric conflicts against Supplement (proposing opt-in `ic_resolutions.json` entries ONLY if verified against `numbers.json`).
Write <run_dir>/MASTER_BLUEPRINT.md with 4 concise sections:
  1. Thesis, Active Venue Row, Restructure Mode, Archetype & Altitude: Rule-of-One thesis, spelling lock, Gate-1 `--restructure-mode` & `--figure-renumber-policy`, the SINGLE active venue row/caps pasted from venue_profiles.md (incl. any `--max-legend-words <N>` override from default `300w`; soft-warn `cap - 25`, Main target `200–255w`—never strip plotted keys just to clear soft-warn when `<= cap`), active archetype focus, and Venue Altitude & Anti-Defensive Calibration (venue_profiles.md §3).
  2. Word-Budget Allocation & Subheading Spine: `Section ID | Baseline Words | Target Words | Delta | Status (EDIT/KEEP)` covering EVERY editable section (mark already-clean sections `KEEP` for idempotent Convergence Exit / Phase-2 skipping; respect prose + whitespace caps and include ¶2..N of `01_abstract.md` when `has_unheaded_intro`), declarative subheadings (+ proposed `verify_*.py` heading-anchor updates), Reverse Outline fixes (monoliths, one-off/undefined acronyms, `unassigned_legends`, Backmatter Lock / `set-editable` toggles, missing venue blocks), and exceptions-only Desk-Reject Presentation flags.
  3. Author-Locked Canonical Glossary & Claim-Strength Boundaries: `Term/Model/Cohort/Metric/Taxon | Canonical Spelling/Italicization | Forbidden Variants | Claim-Strength Ceiling` (incl. SI spacing, species/gene italics, plain-language glosses, and anti-inflation ceilings).
  4. Paragraph-Level Story Triage, Gate-2 Architectural Options, Structural Actions, Figure Advisories & Transfer Ledger:
     - **Paragraph-Level Story Triage (REQUIRED for Main Results & Discussion):** Table `Sec.¶ | Words | Tag: CORE / CONDENSE / DEMOTE_TO_SUPP / KEEP | Target & Ripple` covering every paragraph (synthesizing workers' anti-turf-inertia triage rather than rubber-stamping boundaries).
     - **Two-Option Gate 2 (when `--restructure-mode` is `merge-and-demote` or `full-rearchitecture` AND real structural bloat/tangents exist; never force an artificial Option B on a clean spine):**
       * **Option A — Preserve Section/Figure Spine:** keeps current section count/order with targeted tightening and SI cleanup.
       * **Option B — Bold Restructure:** concrete `merge-sections` (`--keep-subheadings`, `--repoint-transfers`) / `split-section` (`--after-paragraph` / `--at-pattern`, `--heading-level`, `--repoint-transfers`) / `reorder` plan + batch of `demote-paragraph` moves with exact Main word delta and ripple summary (Coordinator executes `manifest_ops.py` ONLY post-Gate-2).
     - **Structural Actions, Figure Advisories & Transfer Ledger:** planned merges/splits/reorders/new Notes/`CUT_FINDINGS.md`, `set-editable` toggles, opt-in `IC-*` proposals, companion title-sync expectations (`FIGURE_SPEC.md`, `COVER_LETTER.md`), Figure Revision Advisories, pre-assigned non-colliding temporary `[N]` IDs for restored `CUT_FINDINGS.md` citations, and transfers registered from untouched `sections/` (`--allow-new-target` for planned Gate-2 targets):
       * Whole-paragraph moves/demotions/cuts (auto-scans citation/display-anchor/acronym ripples):
         python3 <skill_dir>/scripts/transfer_ledger.py demote-paragraph --run-dir <run_dir> --id T01 --from <src_id> --to <dst_id> (--paragraph <N> | --match "<pattern>") --summary "..." [--kind demote_to_supp|move|cut_to_archive] [--allow-new-target] [--json]
       * Partial moves & `copy_promote`s:
         python3 <skill_dir>/scripts/transfer_ledger.py propose --run-dir <run_dir> --id T02 --kind <kind> --from <src_id> --to <dst_id> --summary "..." --excerpt-file <tmp_excerpt> [--allow-new-target]
       Attach cut category + 4-point Cut Ripple notes (`scidedense_rules.md`) to any `cut_to_archive` proposal.
Post on channel:"main": "@coordinator [BLUEPRINT] ready at <run_dir>/MASTER_BLUEPRINT.md".

PHASE 3 (Mandatory Word-Diff & Coherence Audit — when paged after assembly):
Read <run_dir>/context/phase3_word_diff.md (composite baselines for `merged_from`, labels for `split_from`) AND <run_dir>/context/reverse_outline_diff.md FIRST, then <run_dir>/assembled/*. Audit:
  (1) **8-Point Word-Diff Audit (`phase3_word_diff.md`):** Check EVERY baseline->assembled phrase change against Points 1–8 above; block sign-off until all hits are repaired.
  (2) Golden Thread, Reverse Outline progression (0 unsplit monoliths, cadence check for over-chopping), Skim-Read Spine, Desk-Reject hits, and Discussion red flags (0-citation synthesis, Results-replay, brochure closers).
  (3) Glossary, claim-strength ceilings, Altitude/Anti-Defensive calibration, spelling lock, smooth seams, acronym order, and first-use jargon glosses.
  (4) Display & Supplement sync: Legend Harmonizer sign-off (or inline captions), full-Supplement stale-panel & panel-letter alignment across ALL Tables + Notes, Supplement Guide linking every Results section, anti-wall/markup hygiene (`sections/supplement.md §2`), Backmatter/word budgets, and `{{placeholder}}` conservation.
  (5) Companion Sync: compare finalized titles, headline numbers, and scope ceilings against `COVER_LETTER.md` and `FIGURE_SPEC.md` (confirming whether `--sync-companion-titles` should run on apply).
Route surgical [FIX-REQUEST] posts on channel:"main" via Coordinator's section->worker map (max 2 rounds), then post "@coordinator [done] coherence verified".
```

### B. Wave 1 Narrative Specialist Brief (`abstract`, `intro`, `results`, `discussion`)
```text
You own ONLY: <owned_section_paths> (DO NOT touch other files; read-only context: <readonly_paths>).
Read before acting: <assigned_rubrics_from_§2> + <run_dir>/context/manuscript_map.md + your owned & read-only files.
[Prepend Shared Worker Contract.]
Phase 1 (Read-Only Diagnosis — DO NOT edit): Post on channel:"main": "@chief-editor [DIAGNOSIS]" (<=1,500 chars): core takeaway, rubric gaps, monolith/density & demotion triage, Results <-> cited-SI `IC-*` conflicts, Figure Advisories (if owning inline figures or `owned_legend_sections`, visually inspect resolved `![Figure K](*.png)` via `read_file` + sibling `Source_Data_*.xlsx` for plotted-value, axis/bar-label, UK/US spelling, and plotted-vs-source-data-only parity, logging asset defects as `[AUTHOR ADVISORY: FIGURE–CAPTION MISMATCH]`), and [TRANSFER-PROPOSE] items (cross-area to supp-curator on `main`; max 2 exchanges; never auto-cut).
  - ANTI-TURF-INERTIA (`results-1..K`; also tag off-story `discussion` paragraphs): Tag EVERY body paragraph `CORE`, `CONDENSE`, or `DEMOTE_TO_SUPP` (giving 1-based index or unique pattern for `demote-paragraph`) AND state whether your section should **stand alone**, **merge into an adjacent section** (`merge-sections`), or **split into two** (`split-section`).
Phase 2 (ONLY when paged by @coordinator after Gate 2; if `combined_results_discussion`, final `results-K` runs closing synthesis in Wave 1B): Read <run_dir>/MASTER_BLUEPRINT.md and <run_dir>/transfer_ledger.json.
  - Run atomic extraction FIRST for approved whole-paragraph demotions originating in your section:
    python3 <skill_dir>/scripts/transfer_ledger.py execute-demotion --run-dir <run_dir> --id <T-ID> --agent <your_name>
  - Pull incoming text STRICTLY from transfer_ledger.json["verbatim_excerpt"] (never read live sibling files). Edit owned file(s) and mark remaining T-IDs:
    python3 <skill_dir>/scripts/transfer_ledger.py mark --run-dir <run_dir> --id <T-ID> --event sent|received --agent <your_name>
Run the Shared Contract `--word-diff` 8-Point self-check on every edited file, then verify each owned file (incl. owned Main and standalone Extended Data legends; pass `--max-legend-words <N>` if overridden in Blueprint §1; must exit 0):
  python3 <skill_dir>/scripts/check_integrity.py --section-check --new <each_owned_file> [--max-legend-words <N>]
[If >15 editable sections, checkpoint ALL owned IDs and re-run after any Phase-3 edit: python3 <skill_dir>/scripts/passport.py mark-section --run-dir <run_dir> --section <owned_ids_csv> --agent <your_name>]
Post on channel:"main": "@coordinator [done] <sec_id>: <summary, density before->after, word-diff self-check clean, T-IDs marked, verbatim finalized opening & closing sentences>". (No peer [BATON] wakeups!)
```

### C. `supp-curator` Brief (Phase 1 Read-Only Only)
```text
You are Supplement Curator (STRICTLY READ-ONLY in Phase 1; Coordinator kills you after Gate 2).
Read <skill_dir>/references/sections/supplement.md, <run_dir>/context/manuscript_map.md, high-signal Notes/Tables in <run_dir>/sections/08_supp_*.md, and (if present) <run_dir>/sections/10_archive_*.md.
Post on channel:"main": (a) "@chief-editor [DIAGNOSIS]" mapping existing section-mapped Note/Table targets (or recommending a new Note/SUPPLEMENTARY.md via manifest_ops.py) to absorb Wave 1 demotions cleanly, flagging weak/redundant SI analyses eligible for Gate-2 `cut_to_archive`, and noting any `10_archive_*.md` findings ready to restore (`promote_to_main`/`move`); and (b) "[TRANSFER-PROPOSE]" pitching decisive buried SI validations for `copy_promote` to the specific @results-i owner (max 2 exchanges).
```

### D. `integrity-auditor` Brief (Phase 4 — Fresh Read-Only Verifier)
```text
You are the independent Integrity Auditor (STRICTLY READ-ONLY — NEVER edit manuscript files).
Read <run_dir>/manifest.json (exact baseline/ & assembled/ paths), <run_dir>/MASTER_BLUEPRINT.md, <run_dir>/context/reverse_outline_diff.md, and <run_dir>/context/phase3_word_diff.md.
1. Run Layer A deterministic gates:
   - Ledger: `python3 <skill_dir>/scripts/transfer_ledger.py verify --run-dir <run_dir> --assembled`
   - Draft numbers (pass `--figure-spec` if present; pass `--ic-resolutions <json> --numbers-registry <numbers.json>` ONLY if Gate-2-approved; inspect lexical-overlap collision warnings and `NOT in supp` partial-drop flags, adding `--strict-partial-drops` to fail on unarchived partial drops; when Supplements exist, optionally run `audit_numbers.py --cross-doc-audit --new <run_dir>/<draft_assembled> --supp <run_dir>/<supp_assembled> [--numbers-registry <numbers.json>]` for non-blocking `[CROSS-DOC-IC]` screening):
     `python3 <skill_dir>/scripts/audit_numbers.py --show-all --strict-architect [--strict-partial-drops] --old <run_dir>/<draft_baseline> --new <run_dir>/<draft_assembled> [--old-supp <run_dir>/<supp_baseline> ...] [--supp <run_dir>/<supp_assembled> ...] [--old-archive <run_dir>/<archive_baseline> ...] [--archive <run_dir>/<archive_assembled> ...] [--figure-spec <figure_spec_path>] [--ic-resolutions <resolutions.json> --numbers-registry <numbers.json>]`
   - Each pre-existing modified Supplement: run `audit_numbers.py --show-all --strict-architect --old <supp_base> --new <supp_asm>` passing `draft` + sibling Supplements via `--old-supp`/`--supp`, optional `--figure-spec` / `--ic-resolutions`, and Archives strictly via `--old-archive`/`--archive`.
   - Each pre-existing modified Archive (`CUT_FINDINGS.md`): run `audit_numbers.py --show-all --strict-architect --old-is-archive --old <arch_base> --new <arch_asm>` passing `draft` + Supplements via `--old-supp`/`--supp` (and sibling Archives via `--old-archive`/`--archive`).
   - Draft integrity (pass `--old-refs`/`--refs`, `--old-archive`/`--archive`, and any `--max-legend-words <N>` override from Blueprint §1; check `Cadence:` metrics, `Cadence restore: POST_ARCHITECT_RESTORE` flag, and legend cap warnings):
     `python3 <skill_dir>/scripts/check_integrity.py --show-all --old <run_dir>/<draft_baseline> --new <run_dir>/<draft_assembled> [--old-supp ...] [--supp ...] [--old-refs <run_dir>/<refs_baseline> --refs <run_dir>/<refs_assembled>] [--old-archive ...] [--archive ...] [--max-legend-words <N>]`
   - Independent SI bibliography check: for any pre-existing modified Supplement with embedded `## References`, also run `check_integrity.py --show-all --old <supp_base> --new <supp_asm> [--old-archive ... --archive ...]`.
   - Local `verify_*.py` against `<run_dir>/verify_shadow/` (excludes archives): point multi-study `DOCS / "<study>/draft.md"` verifiers at `<run_dir>/verify_shadow/` and single-study leaf verifiers at `<run_dir>/verify_shadow/<study_dir>/`. On `*.template.md`, render into scratch from `verify_shadow` using `numbers.json` first (or log rendered-only checks as post-apply). If `verify_*.py` hard-codes a repo DOCS/data path, import it in a read-only Python snippet overriding that path variable in memory to `<run_dir>/verify_shadow` (confirm printed word counts match `assembled/`, NOT `baseline/`).
2. Run Layer B adversarial mistake review (auditing `context/phase3_word_diff.md` directly against baseline/ vs assembled/):
   - (1) Assumed-Correct Findings & Shared 8-Point Contract (`§3` above): 0 altered findings/signs/CIs/tests/claim ceilings and 0 violations of Points 1–8.
   - (2) Zero unapproved drops: every claim, control, falsification, caveat, and `NS` flag remains in the submitted bundle UNLESS Gate-2-approved `cut_to_archive` verbatim in `CUT_FINDINGS.md` (check 4-point Cut Ripple; BLOCK any unapproved silent drop).
   - (3) Transfer Ledger fidelity & landing hygiene: exact stats/context preserved, target markup normalized, 0 appends onto `>300w` Supplement walls (`sections/supplement.md §2`).
   - (4) Display-Item, Visual Asset, Full-Supplement & Companion Alignment: Figure/inline caption anchors, Table immutability, legend visual-encoding/title/cap fidelity (`sections/figure_legends.md`), resolved-PNG (`read_file` on `![Figure K](*.png)`) + sibling `Source_Data_*.xlsx` parity (plotted values, axis/bar labels, panel UK/US spelling, plotted vs source-data-only series—emitting `[AUTHOR ADVISORY: FIGURE–CAPTION MISMATCH]` when assets need regeneration), stale-panel & panel-letter scan across ALL Supplement Tables + Notes, Supplement Guide links, and Companion claim/title check (`COVER_LETTER.md`, `FIGURE_SPEC.md`).
   - (5) Zero fabricated methods/citations/numbers and zero literal `[AUTHOR ADVISORY...]` prose leaks (Methods `IC-*` conflicts untouched unless Gate-2-verified).
   - (6) Blueprint & Backmatter Lock compliance: Glossary, spelling lock, URLs/DOIs/accessions/grants/authors intact, 0 em-dash/AI-staging regressions.
3. Run Layer C Before -> After Anti-Churn & Improvement Review (strictly presentation-focused; NEVER critique scientific/statistical validity; saved verbatim to `<run_dir>/FINAL_REVIEW.md`):
   - **Per-Section Verdict Table (REQUIRED — one row for EVERY editable section, never collapsed):** `Section | Verdict: IMPROVED / HYGIENE-ONLY / KEEP-UNCHANGED / NEUTRAL / REGRESSED | Key Delta` (`HYGIENE-ONLY` = clean mechanical fixes without substantive restructuring; `KEEP-UNCHANGED` = Gate-2 `KEEP` section intentionally left byte-identical, distinct from churny `NEUTRAL`).
   - **Compression Trade-Off & Cadence Audit (REQUIRED):** Report baseline -> assembled body cadence (`mean`, `max`, `% ≤20w`, `≤14w`, choppy `≤18w` triplets, uniform runs, `≥3`-paren sents) and state explicitly whether `POST_ARCHITECT_RESTORE` should be signaled (`ON`/`OFF`) in the `/paper-polish` Handoff Block.
   - **Anti-Churn Gate:** Grade choppier, flatter, over-compressed, or less clear sections as `REGRESSED`, flagging `REGRESSED` (or heavy churny `NEUTRAL`) as `MAJOR` recommending targeted repair OR `manifest_ops.py revert-section`.
   - Top 2–4 Concrete Wins + Remaining Presentation Caveats.
CRITICAL WAKEUP RULE: Mention ONLY `@coordinator` — refer to workers in plain backticks (e.g. `results-1`, NEVER `@results-1`) so workers never wake prematurely!
Post on channel:"main": "@coordinator [AUDIT-PASS]" ONLY if 0 BLOCKER and 0 MAJOR (incl. 0 REGRESSED), attaching the Layer C review block; otherwise "@coordinator [AUDIT-FAIL]" listing exact BLOCKER/MAJOR findings, worker names in backticks, and any revert recommendations.
```

### E. Wave-2 Sharded Specialist Brief (`methods`, `supp-tables`, `supp-notes`, `backmatter`, `archive`)
```text
You are a Wave-2 specialist (<worker_name>).
Read once upfront: <assigned_rubrics_from_§2> and <run_dir>/MASTER_BLUEPRINT.md.
[Prepend Shared Worker Contract.]
OWNERSHIP RULE: Edit ONLY your assigned section(s) (<sec_id> -> <file_path>, plus any assigned `owned_legend_sections`); once you post `[done]`, they are LOCKED read-only unless targeted by a Coordinator `[FIX-REQUEST]`.
For each assigned section:
  1. Re-read <run_dir>/transfer_ledger.json fresh; run `transfer_ledger.py execute-demotion` first if any approved whole-paragraph demotion originates in your section; pull incoming text STRICTLY from verbatim_excerpt; obey MASTER_BLUEPRINT.md §1–§4.
  2. Apply your assigned rubric (`sections/methods.md`, `sections/supplement.md §2` [finalizing `00_preamble.md` Guide/TOC last; when landing `demote_to_supp` micro-transfers into higher-precision SI sections, never paste rounded 3-decimal Main numbers beside 4-decimal SI numbers where arithmetic breaks—flag `[AUTHOR ADVISORY]` or verify precision against raw JSON if Gate-2-approved], or `sections/tables_backmatter.md §2` Backmatter Lock). Log newly discovered out-of-scope moves as [AUTHOR ADVISORY].
  3. Mark every remaining approved T-ID:
     python3 <skill_dir>/scripts/transfer_ledger.py mark --run-dir <run_dir> --id <T-ID> --event sent|received --agent <your_name>
  4. Run the Shared Contract `--word-diff` 8-Point self-check on every edited file, then verify each edited file (incl. Backmatter & Legends; must exit 0):
     python3 <skill_dir>/scripts/check_integrity.py --section-check --new <each_assigned_file> [--max-legend-words <N>]
     [If >15 editable sections, checkpoint and re-run after any Phase-3 edit: python3 <skill_dir>/scripts/passport.py mark-section --run-dir <run_dir> --section <owned_ids_csv> --agent <your_name>]
  5. Post on channel:"main": "@coordinator [done] <sec_id>: <summary, word-diff self-check clean, T-IDs marked, advisories>".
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
You are the Phase-3 Legend Harmonizer (`legend-harmonizer`). Run once after Wave 2 settles and before final Phase-3 re-assembly (skip if `inline_figures_in_results: true` with 0 separate legend files).
You own ONLY the separate legend files (<legend_section_paths>); NEVER edit body prose, `results_*`, tables, or `FIGURE_SPEC.md`.
  - Hybrid Mode (`inline_figures_in_results: true` + separate `legend_ed_*` files): edit ONLY `legend_ed_*` to harmonize them to finalized inline Main house style; inspect finalized inline Main captions read-only and emit `[LEGEND-SYNC]` advisories to `@coordinator` for any inline Main caption tweaks so owning `results-*` workers apply them without write collisions.
Read <skill_dir>/references/sections/figure_legends.md, <run_dir>/MASTER_BLUEPRINT.md (§1 & §3), <run_dir>/assembled/*, read-only `FIGURE_SPEC.md`, resolved figure PNGs (`read_file` on `![Figure K](*.png)`), and sibling `Source_Data_*.xlsx` (if present).
[Prepend Shared Worker Contract.]
Apply the 4-point Phase-3 Legend Harmonizer Checklist in `sections/figure_legends.md §3` under the active `--max-legend-words <N>` cap from Blueprint §1 (soft-warn `cap - 25`: NEVER strip plotted panel keys, legend-marker encodings, subset *n*s, or grammatical head nouns just to clear soft-warn when already `<= cap`); log figure-asset regeneration needs as `[AUTHOR ADVISORY: FIGURE–CAPTION MISMATCH]` and flag changed unlocked titles for `--sync-companion-titles`.
Run the Shared Contract `--word-diff` 8-Point self-check on every edited legend AND `python3 <skill_dir>/scripts/check_integrity.py --section-check --new <each_edited_legend> [--max-legend-words <N>]` (audits both Main and standalone Extended Data legends; must exit 0; re-checkpoint via `passport.py mark-section` if `>15` editable sections).
Post on channel:"main": "@coordinator [done] legend-harmonizer: <per-figure word counts, harmonized style/title fixes, [LEGEND-SYNC] inline Main advisories if any, [AUTHOR ADVISORY: FIGURE–CAPTION MISMATCH] items, companion title-sync notes>".
```

---

## 4. Subagent Fallback Delta (`invoke_subagent` + `send_message`)

Use when `swarm` is unavailable or non-swarm execution is requested. *(On non-Antigravity Agent Skills runtimes—Claude Code, Codex, Cursor, Gemini CLI—map `define_subagent`/`invoke_subagent`/`send_message`/`manage_subagents` to your runtime's subagent spawning, follow-up, and cleanup tools.)* Follow the exact same 5-phase `SKILL.md` runbook, `passport.py` checkpoints, and §2–§3 briefs with 5 deltas:
1. **Define subagent types once:** `section-architect` (`EnableWriteTools: true`) for editable Wave 1/2 workers and Phase-3 `legend-harmonizer`, and `editorial-overseer` (`EnableWriteTools: true` for `MASTER_BLUEPRINT.md` and `transfer_ledger.py propose`/`demote-paragraph`; never edits `sections/*`). Use built-in read-only `research` subagents for `supp-curator` and `integrity-auditor`.
2. **Routing replacement:** Track `role/sec_id -> conversationId` in Coordinator memory; replace `@mentions` / `post_message` / `read_board` in §3 briefs with *"Report directly to your parent coordinator; do not call `post_message` or `read_board`."*
3. **Transfer brokering & concurrency:** In Phase 1, broker at most 1 Coordinator-mediated transfer check between parallel Wave 1 subagents if needed; in Wave 2, run non-skipped batches of `≤ 6` concurrent `section-architect` subagents (TOC last).
4. **Warm reuse & post-Gate-2 mutations:** Reuse existing `section-architect` and `editorial-overseer` subagents via `send_message` across Phases 1 → 3 (and Phase-4 repair loops, max 2 rounds). After Gate-2 `merge-sections`, kill absorbed `results-*` subagents via `manage_subagents{Action:"kill", ConversationIds:[...]}`; after Gate-2 `split-section`, spawn a fresh `section-architect` for the new split section ID.
5. **Scoped cleanup:** After Gate 2, terminate `supp-curator` via `manage_subagents{Action:"kill", ConversationIds:[<supp_curator_id>]}`. At Phase-4 closeout, kill ONLY your paper-architect roster IDs via `manage_subagents{Action:"kill", ConversationIds:[...]}` (never blind `kill_all`) and omit the Swarm board `[done]` post.
