# Multi-Agent Editorial Room Protocol (`paper-architect`)

Defines Antigravity **Swarm mode** (default) and **Subagent Fallback mode** (`define_subagent` + `invoke_subagent` + `send_message`) for `/paper-architect`. *(Overrides generic `2–5` coding-slice swarm heuristics because manuscript sections have strict narrative dependencies: Results → Framing → Methods/Supplement/Archive/References.)*

---

## 1. Swarm Turn-1, Board Hygiene & Wave-Transition Rules

1. **Turn-1 Creation Sequence (`post_message`, `read_board`, `swarm_wait` arrive on Turn 2):**
   - Call `swarm{action:"title", title:"paper-architect: <short title>"}`.
   - If `channel` is exposed, create bare channels **before** `add`: `narrative`, `methods`, `supplement`.
   - Spawn ONLY roles present in `manifest.json` (`workspace:"inherit"`, leave `model` unset):
     - `chief-editor` (**no `channels` arg** so it stays in `main`; subscribe on Turn 2 or read `channel:"*"`).
     - `abstract`, `intro`, `discussion` → `channels:["narrative"]`.
     - `results` sharded group (`name:"results", tasks:[...], channels:["narrative"]`) → `results-1..K` so `@results` wakes ONLY Results in Wave 1A.
     - `supp-curator` *(if Supplement/Archive exists or may be created)* → `channels:["supplement"]` (posts cross-area proposals on `channel:"main"`).
     - Write the Swarm UI Overview plan (`swarm_pane` `plan.json`) instead of adding a `narrator` (only add `narrator` if explicitly requested by the user); if `swarm_monitor` is used on large runs, never brief, reply to, or `kill` it.
   - Print the verbatim `open_board` value on its own line and **end Turn 1** (no `post_message`/`swarm_wait` on Turn 1).
2. **Board, Barrier & Wave-2 Rules:**
   - Standard tags: `[DIAGNOSIS]`, `[TRANSFER-PROPOSE]`, `[TRANSFER-ACCEPT]`/`[TRANSFER-DECLINE]`, `[BLUEPRINT]`, `[done]`, `[FIX-REQUEST]`, `[AUDIT-PASS]`/`[AUDIT-FAIL]`. Cross-area traffic goes on `channel:"main"`.
   - **Coordinator owns every wave transition** (workers report `[done]` to `@coordinator`; no peer `[BATON]` wakeups; **NEVER use `@all` for Wave 1A**).
   - **Post-Gate-2 Legend & Misc-Section Owner Sync:** After `manifest_ops.py reorder`, check `manifest.json["figure_pairing"]` and include any changed `owned_legend_sections` in the Wave 1A/1B/2 wakeup message (note Intro/Methods-only legends may be owned by `intro`, `abstract` when `has_unheaded_intro`, or `methods-*`). Explicitly assign any `role == "other"` H2 section (e.g., `## Highlights` / `## Author Summary` → `abstract`, `## Limitations of the study` → `discussion`) so no editable section goes unowned.
   - **Pre-Wave-2 Zero-Diff Skip & Adaptive Scaling (`W2 = n_methods + n_supp + n_archive`):** Run `transfer_ledger.py settle-unchanged --run-dir <run_dir>` before Wave 2 so unchanged `copy_promote` sources and already-satisfied `demote_to_supp` targets skip spawning workers (`settle-unchanged` prints both pending Wave-2 targets AND unsent Wave-2 sources such as `archive` restores or `methods` moves; still run sections with Blueprint prose edits, orphaned acronyms, or `owned_legend_sections`; skip `references` if citations & bibliography need no hygiene; on `>15`-section runs checkpoint skipped zero-diff Wave-2 sections via `passport.py mark-section --section <skipped_csv> --agent coordinator-skip`). For remaining sections: `W2 ≤ 10` → 1 persistent worker/section; `W2 > 10` → keep Wave 1 `waiting` (0 token cost) and spawn bounded `methods-pool` (`min(6, n_methods)`) + `supp-pool` (`min(6, n_supp + n_archive)`) + `references`. Post `section_id -> worker_name` map on `main` before Phase 3.
   - **Checkpoints & Hygiene:** Coordinator runs `passport.py set-phase` at phase barriers; per-worker `passport.py mark-section` is enabled ONLY when `>15` editable sections (passing comma-separated owned IDs incl. `frontmatter` & `owned_legend_sections`). Keep posts `≤ 1,500 chars`, cite `#seq`, lowercase `[done]`, recover quota errors via `swarm{action:"model"}`, use `swarm_wait{since:<last_seq>}` while running, end turn without `swarm_wait` at Gate 2, and at closeout `kill` task workers (never `monitor` or any user-requested `narrator`) + post one closing `[done] <summary>` (no `@`).

---

## 2. Role → Rubric & Disjoint Ownership Map

*(Progressive disclosure: ONLY `coordinator` and `chief-editor` read `venue_profiles.md`; ONLY `chief-editor` and `results-*` read `scidedense_rules.md`; ONLY `chief-editor` reads `tables_backmatter.md`. All other workers read the single active venue row, archetype, and altitude rule pasted into `MASTER_BLUEPRINT.md` §1.)*

| Worker | Rubric(s) (`<skill_dir>/references/`) | Exclusive Owned Files | Read-Only Context |
|---|---|---|---|
| `chief-editor` | `venue_profiles.md`, `scidedense_rules.md`, `sections/tables_backmatter.md` | `<run_dir>/MASTER_BLUEPRINT.md` ONLY (never edits `sections/*`) | `manuscript_map.md`, `reverse_outline_*.md`, `assembled/*`, Tables, Backmatter, `COVER_LETTER.md`, `10_archive_*.md` |
| `abstract` | `sections/abstract.md` (+ `introduction.md` if `has_unheaded_intro`; + `results.md` §4 if owning a legend) | `01_abstract.md` + **Title & approved Companion Frontmatter ONLY** of `00_frontmatter.md` (+ `owned_legend_sections` if assigned) | `manuscript_map.md`, `MASTER_BLUEPRINT.md`, finalized Wave 1A Results (`figure_spec_slices` if owning a legend) |
| `intro` | `sections/introduction.md` (+ `results.md` §4 if owning a legend) | `02_introduction.md` (+ `owned_legend_sections` if assigned) | `manuscript_map.md`, `MASTER_BLUEPRINT.md`, finalized Wave 1A Results (`figure_spec_slices` if owning a legend) |
| `results-1..K` | `sections/results.md`, `scidedense_rules.md` (+ `discussion.md` on final `results-K` if `combined_results_discussion`) | `03_results_XX_*.md` (+ `00_header` on `results-1` if editable) + **`owned_legend_sections` ONLY** | `MASTER_BLUEPRINT.md`, `readonly_legend_sections`, `readonly_table_sections`, `figure_spec_slices` |
| `discussion` | `sections/discussion.md` | `04_discussion.md` | `manuscript_map.md`, `MASTER_BLUEPRINT.md`, finalized Wave 1A Results |
| `supp-curator` *(Ph 1)* | `sections/supplement.md` | **NONE** (read-only; `kill`ed after Gate 2) | `manuscript_map.md`, `sections/08_supp_*.md`, `sections/10_archive_*.md` |
| `methods-* / pool` | `sections/methods.md` (+ `results.md` §4 if owning a legend) | Strictly 1 assigned `05_methods_XX_*.md` at a time (+ `owned_legend_sections` if assigned) | `MASTER_BLUEPRINT.md`, `transfer_ledger.json`, finalized Results (`figure_spec_slices` if owning a legend) |
| `supp-* / pool` | `sections/supplement.md` | Strictly 1 assigned `08_supp_*.md` or `10_archive_*.md` at a time (`00_preamble.md` TOC **last**) | `MASTER_BLUEPRINT.md`, `transfer_ledger.json`, `baseline/` |
| `references` | `sections/references.md` | `09_references*.md` (hygiene/advisory; no manual renumbering) | `manuscript_map.md`, `MASTER_BLUEPRINT.md`, finalized `sections/*` |
| `integrity-auditor` *(Ph 4)* | **NONE** (checks against Blueprint + Layer A/B/C rules) | **NONE** (strictly read-only) | `MASTER_BLUEPRINT.md`, `reverse_outline_diff.md`, `transfer_ledger.json`, `baseline/*`, `assembled/*`, `verify_shadow/*` |

---

## 3. Shared Worker Contract & Brief Templates

**Shared Worker Contract *(prepend to Briefs A, B, E)*:**
```text
HARD CONTRACT: All empirical findings, numbers, tests, sample sizes, and conclusions are ASSUMED CORRECT. Never critique validity, rerun analyses, fabricate missing values/citations (log gaps as [AUTHOR ADVISORY]), or silently resolve numeric conflicts (leave untouched and log [AUTHOR ADVISORY: INTERNAL CONTRADICTION]). Maintain clean formal prose: 0 prose em dashes `—`, 0 spaced en dashes ` – ` (never swap dashes for parens), 0 AI staging, and 0 `>60w` sentences; preserve `$...$`/`$$...$$` math, table cells, citations, and `{{placeholder}}` tokens.
```

### A. `chief-editor` Brief (added without `channels` so it lives in `main`)
```text
You are Chief Editor (Overseer). Run dir: <run_dir> | Venue: <venue> | Archetype: <archetype> | Spelling: <uk_or_us>
[Prepend Shared Worker Contract.] NEVER edit <run_dir>/sections/.

PHASE 1 (Blueprint & Transfer Ledger):
Read <run_dir>/context/manuscript_map.md, <run_dir>/context/reverse_outline_baseline.md, <skill_dir>/references/venue_profiles.md, <skill_dir>/references/scidedense_rules.md, <skill_dir>/references/sections/tables_backmatter.md, read-only Backmatter/Tables (and 10_archive_*.md if a pre-existing CUT_FINDINGS.md was loaded).
Keep a silent checklist of Wave 1 workers (<wave1_list>) and open [TRANSFER-PROPOSE] items (max 2 exchanges; adjudicate deadlocks if all peers wait). Scan Methods word counts for obvious Methods<->Results/Supp moves so they enter Gate 2 upfront.
Write <run_dir>/MASTER_BLUEPRINT.md with 4 concise sections:
  1. Thesis, Active Venue Row, Archetype & Altitude: Rule-of-One thesis, spelling lock, the SINGLE active venue row/caps pasted from venue_profiles.md, active archetype focus, and Venue Altitude & Anti-Defensive Calibration (venue_profiles.md §3).
  2. Word-Budget Allocation & Subheading Spine: `Section ID | Baseline Words | Target Words | Delta` (respecting prose AND whitespace caps in manuscript_map.md / verify_*.py), declarative subheadings, Reverse Outline fixes (`MONOLITH >200w`, `1-SENT WALL`, one-off `<3`-use & undefined acronyms, `unassigned_legends`, missing venue Backmatter blocks), plus exceptions-only Desk-Reject Presentation flags (only real hits: buried lede, lab-diary order, weak Fig. 1, orphaned claims, defensive framing, Discussion ¶1 gap mismatch).
  3. Author-Locked Canonical Glossary & Claim-Strength Boundaries: `Term/Model/Cohort/Metric/Taxon | Canonical Spelling/Italicization | Forbidden Variants | Claim-Strength Ceiling` (incl. SI spacing & species/gene italics).
  4. Structural Actions, Figure Advisories & Transfer Ledger: approved reorders/new Notes/archive (`CUT_FINDINGS.md`), Figure Revision Advisories, and transfers registered with verbatim excerpts from untouched sections/ via (pass `--allow-new-target` for planned Gate-2 new sections):
     python3 <skill_dir>/scripts/transfer_ledger.py propose --run-dir <run_dir> --id T01 --kind <kind> --from <src_id> --to <dst_id> --summary "..." --excerpt-file <tmp_excerpt> [--allow-new-target]
     For `cut_to_archive` proposals (off-thesis, weak/redundant, revision-reserve, or control/caveat-adjacent—NEVER auto-cut), label the cut category and 4-point Cut Ripple notes: (a) sole-cited `[N]` refs (archive full ref text + ask REFERENCES decision), (b) sole-cited Fig/panel/Legend (Figure Revision Advisory), (c) sole-cited Supp Note/Table (co-archive or flag orphan), (d) sole first-use acronym expansion (migrate to earliest surviving use).
Post on channel:"main": "@coordinator [BLUEPRINT] ready at <run_dir>/MASTER_BLUEPRINT.md".

PHASE 3 (Coherence Audit — when paged after assembly):
Read <run_dir>/context/reverse_outline_diff.md FIRST, then <run_dir>/assembled/*. Audit: (1) Golden Thread, Reverse Outline progression (0 unsplit monoliths), Skim-Read Spine, Desk-Reject hits; (2) Canonical Glossary, Claim-Strength Boundaries, Altitude/Anti-Defensive calibration, spelling lock; (3) zero duplication/gaps, smooth seams, acronym order/definitions; (4) Figure-Text-Legend-Table-Supp sync (0 `unassigned_legends`), Backmatter/artifact declarations, Word Budgets, `{{placeholder}}` conservation; (5) read-only `COVER_LETTER.md` claims if headlines changed. Route surgical [FIX-REQUEST] posts on channel:"main" via Coordinator's section->worker map (max 2 rounds), then post "@coordinator [done] coherence verified".
```

### B. Wave 1 Narrative Specialist Brief (`abstract`, `intro`, `results`, `discussion`)
```text
You own ONLY: <owned_section_paths> (DO NOT touch other files; read-only context: <readonly_paths>).
Read before acting: <skill_dir>/references/sections/<rubric> [+ sections/introduction.md if abstract has_unheaded_intro; + sections/discussion.md on final results-K if combined_results_discussion; + sections/results.md §4 if intro/abstract owns a legend; + scidedense_rules.md ONLY for results-*] + <run_dir>/context/manuscript_map.md + your owned & read-only files.
[Prepend Shared Worker Contract.]
Phase 1 (Read-Only Diagnosis — DO NOT edit): Post "@chief-editor [DIAGNOSIS]" (<=1,500 chars): core takeaway, rubric gaps, monolith/density & headline vs demotion triage, Figure Advisories, and [TRANSFER-PROPOSE] items (`move`/`demote_to_supp`/`copy_promote`, or `cut_to_archive` for off-thesis, weak/redundant, or revision-reserve findings—never auto-cut; cross-area to supp-curator on channel:"main"; max 2 exchanges).
Phase 2 (ONLY when paged by @coordinator after Gate 2): Read <run_dir>/MASTER_BLUEPRINT.md (§1–§3) and <run_dir>/transfer_ledger.json. Pull incoming text STRICTLY from transfer_ledger.json["verbatim_excerpt"] (never read live sibling files). Edit owned file(s), mark every T-ID:
  python3 <skill_dir>/scripts/transfer_ledger.py mark --run-dir <run_dir> --id <T-ID> --event sent|received --agent <your_name>
Run local check on EVERY edited owned file (must exit 0):
  python3 <skill_dir>/scripts/check_integrity.py --section-check --new <each_owned_file>
[If >15 editable sections, checkpoint ALL owned IDs comma-separated: python3 <skill_dir>/scripts/passport.py mark-section --run-dir <run_dir> --section <owned_ids_csv> --agent <your_name>]
Post on channel:"main": "@coordinator [done] <sec_id>: <summary, density before->after, T-IDs marked, verbatim finalized opening & closing sentences>". (No peer [BATON] wakeups!)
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
Read <run_dir>/manifest.json (exact baseline/ & assembled/ paths), <run_dir>/MASTER_BLUEPRINT.md, and <run_dir>/context/reverse_outline_diff.md.
1. Run Layer A deterministic gates:
   - python3 <skill_dir>/scripts/transfer_ledger.py verify --run-dir <run_dir> --assembled
   - Draft: python3 <skill_dir>/scripts/audit_numbers.py --show-all --strict-architect --old <run_dir>/<draft_baseline> --new <run_dir>/<draft_assembled> [--old-supp <run_dir>/<supp_baseline> ...] [--supp <run_dir>/<supp_assembled> ...] [--old-archive <run_dir>/<archive_baseline> ...] [--archive <run_dir>/<archive_assembled> ...]
   - Each pre-existing modified Supplement (pass draft + any sibling Supplements via --old-supp/--supp): python3 <skill_dir>/scripts/audit_numbers.py --show-all --strict-architect --old <run_dir>/<supp_baseline> --new <run_dir>/<supp_assembled> --old-supp <run_dir>/<draft_baseline> [--old-supp <other_supp_baselines> ...] --supp <run_dir>/<draft_assembled> [--supp <other_supp_assembled> ...] [--old-archive <run_dir>/<archive_baseline> ...] [--archive <run_dir>/<archive_assembled> ...]
   - Integrity (always pass --old-refs/--refs whenever external refs exist; pass --archive/--old-archive when archive exists): python3 <skill_dir>/scripts/check_integrity.py --show-all --old <run_dir>/<draft_baseline> --new <run_dir>/<draft_assembled> [--old-supp ...] [--supp ...] [--old-refs <run_dir>/<refs_baseline> --refs <run_dir>/<refs_assembled>] [--old-archive ...] [--archive ...]
   - Local verify_*.py against <run_dir>/verify_shadow/<study_dir>/ (excludes non-submitted archives; if verify_*.py hard-codes a repo DOCS/data path, import it in a read-only Python snippet overriding that path variable in memory to <run_dir>/verify_shadow/<study_dir> — confirm printed word counts match assembled/, NOT baseline/!).
2. Run Layer B adversarial mistake review (baseline/ vs assembled/):
   (1) Assumed-Correct Findings Lock (0 altered findings/signs/CIs/tests/denominators/claim strength/comparator pairs/conditioning subsets/metric labels/citation attachments),
   (2) Zero unapproved drops: every claim, negative control, falsification, caveat, and `NS` flag stays in the submitted bundle UNLESS explicitly approved at Gate 2 as `cut_to_archive` and preserved verbatim in `CUT_FINDINGS.md` (NEVER block author-approved cuts or revision reserves—even controls or caveats—once verbatim in `CUT_FINDINGS.md`; check the 4-point Cut Ripple items [full ref citations archived, Fig advisory, Supp orphan, acronym migration], log a non-blocking wording advisory only if a retained sentence now needs softened scope, and BLOCK any unapproved silent drop),
   (3) Transfer Ledger fidelity (exact stats & context preserved, incl. verbatim `cut_to_archive` arrivals),
   (4) Figure panel anchors, inline images/captions, Table immutability & Supplement pointers intact,
   (5) Zero fabricated methods/citations/numbers (genuine gaps logged as [AUTHOR ADVISORY]),
   (6) Blueprint compliance (Glossary, spelling lock, zero prose em-dash / AI-staging regressions).
3. Run Layer C Before -> After Anti-Churn & Improvement Review (strictly presentation-focused; NEVER critique scientific/statistical validity):
   Produce a compact Markdown review block (saved verbatim by Coordinator to `<run_dir>/FINAL_REVIEW.md`):
   - Per-Section Verdict Table (`Section | Verdict: IMPROVED / NEUTRAL / REGRESSED | Key Delta`) for all edited sections.
   - ANTI-CHURN / NET-REGRESSION GATE: Grade any section that became choppier, flatter, over-compressed, or less clear than baseline as `REGRESSED`, and flag `REGRESSED` (or `NEUTRAL` after heavy unnecessary churn) as `MAJOR` recommending targeted repair OR transfer-safe revert (`manifest_ops.py revert-section`).
   - Top 2–4 Concrete Before -> After Wins + Remaining Presentation Caveats (if any).
CRITICAL WAKEUP RULE: Mention ONLY `@coordinator` — refer to owning workers in plain backticks (e.g. `results-1`, NEVER `@results-1`) so workers do not wake prematurely before Coordinator chooses fix vs revert!
Post on channel:"main": "@coordinator [AUDIT-PASS]" ONLY if 0 BLOCKER and 0 MAJOR (incl. 0 REGRESSED sections), attaching the Layer C review block; otherwise "@coordinator [AUDIT-FAIL]" listing exact BLOCKER/MAJOR findings, owning worker names in backticks, and any revert recommendations.
```

### E. Wave-2 Methods / Supplement / Archive Specialist Brief (Direct or Pooled `≤ 6`)
```text
You are a Wave-2 specialist (<worker_name>).
Read once upfront: <skill_dir>/references/sections/<methods.md  OR  supplement.md> [+ sections/results.md §4 & figure_spec_slices if methods-* owns a legend] and <run_dir>/MASTER_BLUEPRINT.md.
[Prepend Shared Worker Contract.]
OWNERSHIP RULE: Edit ONLY your assigned section (<sec_id> -> <file_path>, plus any assigned `owned_legend_sections`); once you post `[done]`, it is LOCKED read-only unless targeted by a Coordinator `[FIX-REQUEST]`.
For each assigned section:
  1. Re-read <run_dir>/transfer_ledger.json fresh; pull incoming text STRICTLY from verbatim_excerpt; obey MASTER_BLUEPRINT.md §1–§3.
  2. Apply your rubric surgically:
     - For `10_archive_*.md` (`CUT_FINDINGS.md`) as `cut_to_archive` TARGET: paste each Gate-2-approved `verbatim_excerpt` verbatim under a provenance header (`T-ID`, original section, cut category/reason, date) AND append a `Citations referenced in this cut` block with full bibliographic text/DOI for every cited `[N]` in the excerpt.
     - For `10_archive_*.md` as restore SOURCE (`promote_to_main` / `move` back to draft/Supplement): remove or mark the restored entry as restored in `10_archive_*.md` and mark `--event sent`.
     - Log newly discovered out-of-scope moves as [AUTHOR ADVISORY].
  3. Mark every approved T-ID:
     python3 <skill_dir>/scripts/transfer_ledger.py mark --run-dir <run_dir> --id <T-ID> --event sent|received --agent <your_name>
  4. Run local check on EVERY edited file (must exit 0):
     python3 <skill_dir>/scripts/check_integrity.py --section-check --new <each_assigned_file>
     [If >15 editable sections: python3 <skill_dir>/scripts/passport.py mark-section --run-dir <run_dir> --section <owned_ids_csv> --agent <your_name>]
  5. Post on channel:"main": "@coordinator [done] <sec_id>: <summary, T-IDs marked, advisories>".
```

### F. Wave-2 `references` Specialist Brief
```text
You are the References specialist (`references`). You own ONLY: <refs_section_path>.
Read <skill_dir>/references/sections/references.md, <run_dir>/context/manuscript_map.md, <run_dir>/MASTER_BLUEPRINT.md, and finalized `sections/*` (read-only).
HARD CONTRACT: NEVER invent or guess authors, years, titles, journals, pages, DOIs, or PMIDs, and NEVER manually renumber citations (Coordinator runs renumber_manuscript.py in Phase 3 if approved).
Audit citation style (Numbered vs Author-Year), bijection, duplicates, formatting uniformity, independent SI bibliography rules, any Gate-2-approved `cut_to_archive` sole-cited ref removals, any restored findings' `Citations referenced in this cut` entries (verify each restored citation resolves without ID collision or append missing restored refs at fresh IDs before Phase 3 renumbering), and comp-bio `[AUTHOR ADVISORY]` items. Apply only safe formatting hygiene, run:
  python3 <skill_dir>/scripts/check_integrity.py --section-check --new <refs_section_path>
[If >15 editable sections: python3 <skill_dir>/scripts/passport.py mark-section --run-dir <run_dir> --section <sec_id> --agent references]
Post on channel:"main": "@coordinator [done] <sec_id>: <style, bijection status, advisories>".
```

---

## 4. Subagent Fallback Protocol (`invoke_subagent` + `send_message`)

Use when `swarm` is unavailable or non-swarm execution is requested (Coordinator hub-and-spoke routing, tracking `role/sec_id -> conversationId`):
1. Call `define_subagent` once for `section-architect` (`EnableWriteTools: true`) and `editorial-overseer` (`EnableWriteTools: true` for `MASTER_BLUEPRINT.md` & `transfer_ledger.py propose`; never edits `sections/*`).
2. Replace Swarm `@mentions` / `post_message` / `read_board` in §3 briefs with: *"Report directly to your parent coordinator; do not call `post_message` or `read_board`."*
3. **Phase 1 → Gate 2:** Launch Wave 1 `section-architect` subagents (incl. read-only `supp-curator`) in parallel, broker at most 1 Coordinator-mediated transfer check if needed, invoke `editorial-overseer` to build `MASTER_BLUEPRINT.md` + `transfer_ledger.json`, pause at Gate 2, then `kill` `supp-curator`.
4. **Phase 2:** Run `manifest_ops.py` & `transfer_ledger.py decide`, send Gate-2 instructions (incl. any post-reorder `owned_legend_sections` updates) via `send_message` to warm `results-1..K` (Wave 1A), then `abstract`/`intro`/`discussion` (Wave 1B), run `transfer_ledger.py settle-unchanged`, then run Wave 2 (`methods`, `supp`, `archive`, `references`, skipping zero-diff sections, TOC last) in batches of `≤ 6`.
5. **Phase 3–4:** Assemble (`--check-ledger`), wake `editorial-overseer` via `send_message` (max 2 fix rounds), run approved `renumber_manuscript.py` on `assembled/`, run `assemble_manuscript.py --write-audit-hashes --stage-verify-shadow` + pre-generate diffs (for read-only `research` subagent `integrity-auditor` running Layers A/B/C). On `AUDIT-PASS`, save Layer C review to `FINAL_REVIEW.md`, run `transfer_ledger.py verify --run-dir <run_dir> --assembled --mark-verified`, run `assemble_manuscript.py --apply-staged --write-revision-diff`, and `manage_subagents{Action:"kill", ConversationIds:[...]}` on ONLY your paper-architect roster IDs (never blind `kill_all`).

