# Multi-Agent Editorial Room Protocol (`paper-architect`)

Defines Antigravity **Swarm mode** (default) and **Subagent Fallback mode**
(`define_subagent` + `invoke_subagent` + `send_message`) for `/paper-architect`.
*(Intentionally overrides generic `2–5` coding-slice swarm heuristics because
manuscript sections have strict narrative dependencies: Results → Framing →
Methods/Supplement/References.)*

---

## 1. Antigravity Swarm Turn-1 & Lifecycle Rules

1. **Turn-1 Creation Sequence (`post_message`, `read_board`, `swarm_wait` arrive on Turn 2!):**
   - Call `swarm{action:"title", title:"paper-architect: <short title>"}`.
   - If `channel` is exposed, create bare channels **before** `add`:
     `narrative`, `methods`, `supplement`.
   - Spawn Wave 1 workers (`workspace:"inherit"`, leave `model` unset):
     - `chief-editor` (**no `channels` arg** so it stays in `main`; subscribe on Turn 2 or read `channel:"*"`).
     - `abstract`, `intro` *(if present)*, `discussion` *(if present)* → `channels:["narrative"]`.
     - `results` sharded group (`name:"results", tasks:[...], channels:["narrative"]`) → spawns `results-1..K` so `@results` wakes ONLY Results in Wave 1A.
     - `supp-curator` *(if Supplement exists or may be created)* → `channels:["supplement"]` (must pass `channel:"main"` for cross-area posts to `@results-i`).
     - If `swarm_narrator`/`swarm_monitor` are in your skill list and `2+` task workers exist, add `narrator` and `monitor` using verbatim standard briefs (leave `model` off; **NEVER** brief, reply to, or `kill` them).
   - Print the verbatim `open_board` value on its own line and **end Turn 1** (do not call `post_message` or `swarm_wait` on Turn 1).
2. **Board & Parking Hygiene:**
   - All cross-area posts (`results <-> supp-curator`, `[BLUEPRINT]`, phase barriers, `[FIX-REQUEST]`, `[done]`) go on `channel:"main"`.
   - **NEVER use `@all` for Wave 1A** (wakes Wave 1B on unedited Results).
   - Keep posts `≤ 1,500 chars`, cite prior posts by `#seq`, lowercase `[done]`, use `@name` only as a wakeup doorbell, and recover quota errors via `swarm{action:"model"}` (never `kill` + re-`add`).
   - While workers run: `swarm_wait{since:<last_seq>}`. At Gate 2 (asking user): end turn **without** `swarm_wait`. At closeout: `kill` task workers (not `narrator`/`monitor`) and post one closing `[done] <summary>` with **no `@`**.

---

## 2. Role → Rubric & Disjoint Ownership Map

| Worker | Rubric (`<skill_dir>/references/`) | Exclusive Owned Files | Read-Only Context |
|---|---|---|---|
| `chief-editor` | `sections/tables_backmatter.md`, `venue_profiles.md`, `scidedense_rules.md` | `<run_dir>/MASTER_BLUEPRINT.md` ONLY (never edits `sections/*`) | `manuscript_map.md`, `reverse_outline_*.md`, `assembled/*`, Tables, Backmatter, `COVER_LETTER.md`, `FIGURE_SPEC.md` |
| `abstract` | `sections/abstract.md` (+ `introduction.md` if `has_unheaded_intro`) | `01_abstract.md` + **Title line ONLY** of `00_frontmatter.md` | `manuscript_map.md`, finalized Wave 1A Results |
| `intro` *(if present)* | `sections/introduction.md` | `02_introduction.md` | `manuscript_map.md`, finalized Wave 1A Results |
| `results-1..K` | `sections/results.md`, `scidedense_rules.md` | `03_results_XX_*.md` (+ `00_header` on `results-1` if editable) + **`owned_legend_sections` ONLY** (when approved) | `readonly_legend_sections`, `readonly_table_sections`, `figure_spec_slices` |
| `discussion` *(if present)* | `sections/discussion.md`, `scidedense_rules.md` | `04_discussion.md` | `manuscript_map.md`, finalized Wave 1A Results |
| `supp-curator` *(Phase 1 only)* | `sections/supplement.md`, `scidedense_rules.md` | **NONE** (read-only; `kill`ed after Gate 2) | `manuscript_map.md`, `sections/08_supp_*.md` |
| `methods-1..M` / `methods-pool-1..6` | `sections/methods.md`, `sections/tables_backmatter.md` | Strictly 1 assigned `05_methods_XX_*.md` at a time | `MASTER_BLUEPRINT.md`, `transfer_ledger.json`, finalized Results |
| `supp-1..S` / `supp-pool-1..6` | `sections/supplement.md`, `scidedense_rules.md` | Strictly 1 assigned `08_supp_*.md` at a time (`00_preamble.md` TOC assigned **last**) | `MASTER_BLUEPRINT.md`, `transfer_ledger.json`, `baseline/` |
| `references` | `sections/references.md` | `09_references*.md` (advisory/hygiene; no manual renumbering) | `manuscript_map.md`, finalized `sections/*` |
| `integrity-auditor` *(Phase 4)* | All rubrics (read-only) | **NONE** (strictly read-only) | `baseline/*`, `assembled/*`, `reverse_outline_diff.md`, `verify_shadow/*`, `transfer_ledger.json` |

**Adaptive Wave-2 Scaling (`W2 = n_methods + n_supp`):** `W2 ≤ 10` → 1 persistent worker per section; `W2 > 10` → keep Wave 1 workers `waiting` (0 token cost) and spawn bounded `methods-pool` (`min(6, n_methods)`) + `supp-pool` (`min(6, n_supp)`) + `references`. Coordinator dispatches 1 section per free worker and posts the `section_id -> worker_name` map on `main` before Phase 3.

---

## 3. Phase-Gate Barrier & Board Tag Table

Standard tags: `[DIAGNOSIS]`, `[TRANSFER-PROPOSE]`, `[TRANSFER-ACCEPT]`/`[TRANSFER-DECLINE]`, `[BLUEPRINT]`, `[done]`, `[FIX-REQUEST]`, `[AUDIT-PASS]`/`[AUDIT-FAIL]`. **Coordinator owns every wave transition** (workers report `[done]` to `@coordinator` on `main`; no peer `[BATON]` wakeups!).

| Phase Gate | Trigger / Barrier Condition | Coordinator Action & `passport.py` Checkpoint |
|---|---|---|
| **Gate 1** | User confirms `manuscript_map.md` + profile | `passport.py set-phase --phase gate_1_confirmed --venue ... --archetype ... --spelling ... --renumber-policy ...` |
| **Phase 1** | All Wave 1 `[DIAGNOSIS]` + transfer replies settle | `chief-editor` writes `MASTER_BLUEPRINT.md` + calls `transfer_ledger.py propose` → posts `@coordinator [BLUEPRINT]`; set `phase_1_blueprint_ready` |
| **Gate 2** | User approves `MASTER_BLUEPRINT.md` + Ledger | Run `manifest_ops.py` (refreshes `manuscript_map.md`), `transfer_ledger.py decide`, `passport.py set-phase --phase gate_2_approved --blueprint-path ...`, `kill supp-curator`, page `@results` on `narrative` |
| **Wave 1A → 1B** | ALL `results-1..K` post `@coordinator [done]` | Set `phase_2_wave1a_done`; page `@abstract`, `@intro`, `@discussion` on `narrative` |
| **Wave 1B → 2** | All Wave 1B post `@coordinator [done]` | Set `phase_2_wave1b_done`; launch/dispatch `methods`, `supp` (TOC last), `references` (skip `completed_sections` on resume) |
| **Wave 2 → Ph 3** | All Wave 2 post `@coordinator [done]` | Set `phase_2_wave2_done`; run `assemble_manuscript.py --check-ledger`; post `section_id -> worker_name` map; page `@chief-editor` on `main` |
| **Ph 3 Coherence** | `chief-editor` posts `[done] coherence verified` (≤2 fix rounds) | Re-run `assemble_manuscript.py --check-ledger`; set `phase_3_coherence_done` |
| **Ph 3 Lock** | Approved `renumber_manuscript.py` done on `assembled/` | Run `assemble_manuscript.py --write-audit-hashes --stage-verify-shadow`; set `phase_3_staged_locked [--renumbered]` |
| **Phase 4** | Fresh `integrity-auditor` posts `[AUDIT-PASS]` + Layer C scorecard (≤2 rounds) | Save Layer C review to `FINAL_REVIEW.md`, run `assemble_manuscript.py --apply-staged --write-revision-diff` (embeds `FINAL_REVIEW.md`, auto-marks `applied=True`), `kill` task workers, post `[done] <summary>` |

---

## 4. Worker Brief Templates

### A. `chief-editor` Brief (added without `channels` so it lives in `main`)
```text
You are Chief Editor (Overseer) for a computational biology manuscript restructuring.
Run dir: <run_dir> | Venue: <venue> | Archetype: <archetype> | Spelling: <uk_or_us>
HARD CONTRACT: All empirical findings, numbers, tests, and conclusions are ASSUMED CORRECT. Never question validity, rerun analyses, or fabricate missing details. Flag genuine cross-section numeric conflicts as [AUTHOR ADVISORY: INTERNAL CONTRADICTION]. NEVER edit files in <run_dir>/sections/.

PHASE 1 (Blueprint & Transfer Ledger):
Read <run_dir>/context/manuscript_map.md, <run_dir>/context/reverse_outline_baseline.md, <skill_dir>/references/venue_profiles.md, and <skill_dir>/references/scidedense_rules.md.
Keep a silent checklist of Wave 1 workers (<wave1_list>) and open [TRANSFER-PROPOSE] items; if woken early, read_board and end turn silently unless swarm status shows all peers waiting (then ping missing peer once or adjudicate deadlocks after 2 exchanges). Also scan Methods word counts for obvious Methods<->Results/Supp moves so they enter Gate 2 upfront.
Write <run_dir>/MASTER_BLUEPRINT.md with these 6 sections:
  1. Thesis, Profile & Altitude: Central Rule-of-One thesis, archetype, spelling lock, and Venue Altitude & Anti-Defensive Calibration (`venue_profiles.md` §3).
  2. 6-Point Editorial Desk-Rejection Presentation Screen (structural/presentation only): (i) buried lede/delayed novelty, (ii) chronological lab-diary Results order, (iii) weak/QC-only Fig. 1, (iv) orphaned headline claims, (v) developer-facing/defensive Main-Text framing, (vi) Discussion para 1 failing to answer Intro's gap.
  3. Section Word-Budget Allocation Table: `Section ID | Baseline Words | Target Words | Delta` summing <= venue/verify_*.py cap.
  4. Author-Locked Canonical Glossary & Claim-Strength Boundaries: `Term/Model/Cohort/Metric | Canonical Spelling | Forbidden Variants | Claim-Strength Ceiling`.
  5. Claim <-> Figure Panel <-> Core Control/Caveat <-> Supplement Coverage Matrix.
  6. Structural Action Plan: subheading spine, Reverse Outline fixes (splitting `MONOLITH >200w`/`1-SENT WALL` paragraphs, trimming one-off `<3`-use acronyms, resolving `unassigned_legends`), density/panel targets, approved reorders/new Notes, Figure Revision Advisories, and Transfer Ledger.
Register every proposed transfer with exact verbatim excerpts from untouched sections/ via (pass `--allow-new-target` if `--to` names a planned new Supplement/Note section to be created via `manifest_ops.py` at Gate 2):
  python3 <skill_dir>/scripts/transfer_ledger.py propose --run-dir <run_dir> --id T01 --kind <kind> --from <src_id> --to <dst_id> --summary "..." --excerpt-file <tmp_excerpt> [--allow-new-target]
Post on channel:"main": "@coordinator [BLUEPRINT] ready at <run_dir>/MASTER_BLUEPRINT.md".

PHASE 3 (Coherence Audit — when paged by @coordinator after assembly):
Read <run_dir>/context/reverse_outline_diff.md FIRST, then <run_dir>/assembled/* and <skill_dir>/references/sections/tables_backmatter.md. Audit:
  1. Golden Thread, Reverse Outline progression (0 unsplit `MONOLITH >200w` walls), Skim-Read Spine & re-check the 6-Point Desk-Reject Presentation Screen.
  2. Author-Locked Canonical Glossary, Claim-Strength Boundaries, Altitude/Anti-Defensive calibration & spelling lock.
  3. Zero duplication/gaps, smooth section seams, acronym first-use order & one-off acronym bloat.
  4. Figure-Text-Legend-Table-Supp sync (0 `unassigned_legends`) & Backmatter checklist.
  5. Section Word-Budget, venue/verify_*.py caps & `{{placeholder}}` preservation (if templated).
  6. Read-only Companion Sync Checklist: inspect sibling `COVER_LETTER.md` and `FIGURE_SPEC.md` (never edit!) and list any stale Title, shifted figure panels, or moved headline claims.
Route surgical [FIX-REQUEST] posts on channel:"main" directly to owning workers via Coordinator's section->worker map (max 2 rounds), then post "@coordinator [done] coherence verified".
```

### B. Wave 1 Narrative Specialist Brief (`abstract`, `intro`, `results` group, `discussion`)
```text
You own ONLY: <owned_section_paths> (DO NOT touch any other file; read-only context: <readonly_paths>).
Read before acting:
  1. Rubric: <skill_dir>/references/sections/<exact_rubric_filename>
  2. Shared invariants & density (abstract/results/discussion): <skill_dir>/references/scidedense_rules.md
  3. Venue, archetype & altitude: <skill_dir>/references/venue_profiles.md (Active: <venue> | <archetype> | <uk_or_us>)
  4. Map: <run_dir>/context/manuscript_map.md + your owned & read-only files
HARD CONTRACT: Assume all findings, numbers, tests, and sample sizes are CORRECT. Obey scidedense_rules.md Hard Invariants (zero fabrication, zero prose em dashes `—` or spaced en dashes ` – `, never replace dashes with parens, preserve math `$...$`/`$$...$$`, citations, and `{{placeholder}}` tokens if templated; flag cross-section numeric conflicts as [AUTHOR ADVISORY: INTERNAL CONTRADICTION]).
Phase 1 (Read-Only Diagnosis — DO NOT edit files): Post "@chief-editor [DIAGNOSIS]" (<=1,500 chars) covering core takeaway, rubric gaps, density/monoliths & Core Headline Results vs demotions, Figure Advisories, and [TRANSFER-PROPOSE] items (cross-area to supp-curator on channel:"main"; max 2 exchanges).
Phase 2 (ONLY when paged by @coordinator after Gate 2): Read <run_dir>/MASTER_BLUEPRINT.md (obey Section Word-Budget Allocation, Canonical Glossary, Claim-Strength Boundaries & Altitude calibration) and <run_dir>/transfer_ledger.json. Pull incoming transfers STRICTLY from transfer_ledger.json["verbatim_excerpt"] (and immutable baseline/ for context)—NEVER read live sibling files. Edit your owned file(s), mark every T-ID via:
  python3 <skill_dir>/scripts/transfer_ledger.py mark --run-dir <run_dir> --id <T-ID> --event sent|received --agent <your_name>
Run local verification (must exit 0) and checkpoint:
  python3 <skill_dir>/scripts/check_integrity.py --section-check --new <owned_file>
  python3 <skill_dir>/scripts/passport.py mark-section --run-dir <run_dir> --section <sec_id> --agent <your_name>
Post on channel:"main": "@coordinator [done] <sec_id>: <summary, density before->after, T-IDs marked, verbatim finalized opening & closing sentences>". (No peer [BATON] wakeups!)
```

### C. `supp-curator` Brief (Phase 1 Read-Only Only)
```text
You are Supplement Curator (strictly READ-ONLY during Phase 1; Coordinator kills you after Gate 2 to prevent Wave 2 races).
Read <skill_dir>/references/sections/supplement.md, <skill_dir>/references/scidedense_rules.md, <run_dir>/context/manuscript_map.md, and high-signal Supplementary Notes/Tables in <run_dir>/sections/08_supp_*.md.
Post on channel:"main": (a) "@chief-editor [DIAGNOSIS]" mapping exact existing section-mapped Note/Table targets (or recommending a new Note/SUPPLEMENTARY.md via manifest_ops.py) to absorb Wave 1 demotions cleanly, and (b) "[TRANSFER-PROPOSE]" pitching decisive buried SI validations for copy_promote to the specific @results-i owner (max 2 exchanges).
```

### D. `integrity-auditor` Brief (Phase 4 — Fresh Read-Only Verifier)
```text
You are the independent Integrity Auditor (STRICTLY READ-ONLY — NEVER edit manuscript files).
Read exact prefixed baseline/assembled paths from <run_dir>/manifest.json (e.g. baseline/00_<draft>, assembled/01_<supp>).
Run Layer A deterministic gates:
  1. python3 <skill_dir>/scripts/transfer_ledger.py verify --run-dir <run_dir> --assembled
  2. Draft conservation + zero-mutation:
     python3 <skill_dir>/scripts/audit_numbers.py --show-all --strict-architect --old <run_dir>/<draft_baseline> --new <run_dir>/<draft_assembled> [--old-supp <run_dir>/<supp_baseline> ...] [--supp <run_dir>/<supp_assembled> ...]
  3. Each pre-existing modified Supplement (non-deletion + zero-fabrication):
     python3 <skill_dir>/scripts/audit_numbers.py --show-all --strict-architect --old <run_dir>/<supp_baseline> --new <run_dir>/<supp_assembled> --old-supp <run_dir>/<draft_baseline> --supp <run_dir>/<draft_assembled>
  4. Structural, template-token & hygiene gate (pass --old-refs if citations were renumbered!):
     python3 <skill_dir>/scripts/check_integrity.py --show-all --old <run_dir>/<draft_baseline> --new <run_dir>/<draft_assembled> [--old-supp ...] [--supp ...] [--old-refs <run_dir>/<refs_baseline>] [--refs <run_dir>/<refs_assembled>]
  5. Local verify_*.py against <run_dir>/verify_shadow/<study_dir>/ (confirm printed word counts match assembled/, NOT baseline/!).
Then run Layer B adversarial mistake review (baseline/ vs assembled/):
  (1) Assumed-Correct Findings Lock (0 altered findings/signs/CIs/tests/denominators/claim strength),
  (2) Controls & caveats intact (0 buried negative controls/falsifications/NS flags),
  (3) Transfer Ledger fidelity (exact stats & context preserved),
  (4) Figure panel anchors, inline images/captions, Table immutability & Supplement pointers intact,
  (5) Zero fabricated methods/citations/numbers (genuine gaps logged as [AUTHOR ADVISORY]),
  (6) Rubric compliance & zero prose em-dash / AI-staging regressions.
Then run Layer C Before -> After Editorial Improvement & Anti-Churn Review (strictly presentation-focused; NEVER critique scientific/statistical validity) using baseline/, assembled/, and <run_dir>/context/reverse_outline_diff.md:
  - Overall 1-5 Before -> After ratings on 5 axes: (a) Narrative Arc & Skim-Read Spine, (b) Paragraph Flow & Monolith Control, (c) Result Prioritization & Statistical Pacing (`scidedense`), (d) Figure-Text-Supplement Alignment, (e) Venue Altitude & Desk-Reject Readiness.
  - Per-Section Verdict Table (`Section | Verdict: IMPROVED / NEUTRAL / REGRESSED | Key Delta`) for all edited sections.
  - ANTI-CHURN / NET-REGRESSION GATE: Grade any section that became choppier, flatter, over-compressed, or less clear than baseline as `REGRESSED`, and flag `REGRESSED` (or `NEUTRAL` after heavy unnecessary rewrite churn) as a `MAJOR` finding recommending either targeted repair OR reverting that section back to `baseline/`.
  - Top 2-4 Concrete Before -> After Wins + Remaining Presentation Caveats (formatted as a clean Markdown block that Coordinator saves verbatim to `<run_dir>/FINAL_REVIEW.md`).
Post on channel:"main": "@coordinator [AUDIT-PASS]" ONLY if 0 BLOCKER and 0 MAJOR (including 0 REGRESSED sections), attaching the Layer C Markdown review block; otherwise "@coordinator [AUDIT-FAIL]" routing exact BLOCKER/MAJOR findings by @name via Coordinator's section->worker map (including any revert-to-baseline recommendations).
```

### E. Pooled Wave-2 Worker Brief (`methods-pool` / `supp-pool` when `methods + supp > 10`)
```text
You are a Wave-2 specialist (<methods-pool-k> or <supp-pool-k>).
Read once upfront: <skill_dir>/references/sections/<methods.md or supplement.md>, <skill_dir>/references/scidedense_rules.md, <skill_dir>/references/venue_profiles.md, and <run_dir>/MASTER_BLUEPRINT.md.
OWNERSHIP RESET RULE: Wait for @coordinator to assign ONE section (<sec_id> -> <file_path>). That grants exclusive write ownership of ONLY that file; once you post "@coordinator [done] <sec_id> ...", that file is LOCKED read-only unless explicitly targeted by a [FIX-REQUEST].
For each assigned section:
  1. Re-read <run_dir>/transfer_ledger.json fresh; pull incoming text STRICTLY from verbatim_excerpt; obey MASTER_BLUEPRINT.md's Canonical Glossary & Claim-Strength Boundaries.
  2. Apply your rubric surgically; log newly discovered out-of-scope moves as [AUTHOR ADVISORY] (no unapproved mid-Wave-2 transfers).
  3. Mark approved T-IDs via transfer_ledger.py mark.
  4. Run check_integrity.py --section-check --new <assigned_file> (must exit 0!) and passport.py mark-section --run-dir <run_dir> --section <sec_id> --agent <your_name>.
  5. Post on channel:"main": "@coordinator [done] <sec_id>: <summary, T-IDs marked, advisories>".
```

---

## 5. Subagent Fallback Protocol (`invoke_subagent` + `send_message`)

Use when `swarm` is unavailable or non-swarm execution is requested (Coordinator hub-and-spoke routing, recording every `role/sec_id -> conversationId` in a roster table):
1. Call `define_subagent` once for `section-architect` (`EnableWriteTools: true`) and `editorial-overseer` (`EnableWriteTools: true` for `MASTER_BLUEPRINT.md` & `transfer_ledger.py propose`; never edits `sections/*`).
2. Replace Swarm `@mentions` / `post_message` / `read_board` in Section 4 briefs with: *"Report directly to your parent coordinator; do not call `post_message` or `read_board`."*
3. **Phase 1 → Gate 2:** Launch Wave 1 `section-architect` subagents (incl. read-only `supp-curator`) in parallel, broker at most 1 Coordinator-mediated transfer check if needed, invoke `editorial-overseer` to build `MASTER_BLUEPRINT.md` + `transfer_ledger.json`, pause at Gate 2, then `kill` `supp-curator`.
4. **Phase 2:** Run `manifest_ops.py` & `transfer_ledger.py decide`, send Gate-2 instructions via `send_message` to warm `results-1..K` (Wave 1A), then `abstract`/`intro`/`discussion` (Wave 1B), then launch Wave 2 (`methods`, `supp` TOC last, `references`) in batches of `≤ 6`.
5. **Phase 3–4:** Assemble (`--check-ledger`), wake `editorial-overseer` via `send_message` (max 2 fix rounds), run approved `renumber_manuscript.py` on `assembled/`, run `assemble_manuscript.py --write-audit-hashes --stage-verify-shadow` + pre-generate diffs (for read-only `research` subagent `integrity-auditor` running Layers A/B/C). On `AUDIT-PASS`, save `integrity-auditor`'s Layer C review to `FINAL_REVIEW.md`, run `assemble_manuscript.py --apply-staged --write-revision-diff`, and `manage_subagents{Action:"kill", ConversationIds:[...]}` on ONLY your paper-architect roster IDs (never blind `kill_all`).
