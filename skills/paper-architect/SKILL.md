---
name: paper-architect
description: >-
  Multi-agent computational biology manuscript architect that optimizes
  manuscript structure, section-by-section presentation, cross-section result
  placement, figure-text alignment, and statistical density (integrated
  scidedense). Deterministically splits a manuscript bundle by section
  (Abstract, Introduction, each Results subsection with its Figures,
  Discussion, each Methods subsection, each Supplementary Note/Table, and
  References), coordinates specialist section agents plus a Chief Editor
  overseer and fresh Integrity Auditor, tracks all cross-section moves via a
  lossless Transfer Ledger, and verifies 100% numeric and structural
  conservation. Assumes all findings and numbers are correct (never validates
  methodology or reruns analyses). Run before /paper-polish.
---

# Paper Architect — Multi-Agent Manuscript Structuring & Presentation

Optimize the **architecture, narrative flow, section presentation, cross-section
result placement, figure–text alignment, and statistical density** of
computational biology manuscripts to *Nature* / *Science* / *Cell* / *Nature
Methods* / *Nature Biotechnology* / *PLOS Computational Biology* standards.

## Non-Negotiable Guardrails
1. **Assumed-Correct Findings Contract:** Treat every empirical finding,
   statistical test, *P*-value, CI, sample size, control, and conclusion as
   **correct and immutable**. Never critique validity, rerun analyses, alter
   numbers/signs/units, or change claim strength.
2. **Canonical Invariants (`scidedense_rules.md`):** Zero fabrication (log
   omissions as `[AUTHOR ADVISORY]`); preserve genuine numeric conflicts
   untouched and log `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]` (never guess);
   100% lossless conservation of numbers, `{{placeholder}}` template tokens,
   controls, `NS` flags, and caveats (`audit_numbers.py --strict-architect`,
   `check_integrity.py`, `transfer_ledger.py verify`).
3. **Clean Handoff to `/paper-polish`:** Do not run sentence-by-sentence
   `/sciwrite`/`/humanizer` passes here—keep clean formal prose (`0` prose em
   dashes `—`, `0` spaced en dashes ` – `, `0` AI staging, `0` `>60w` sentences,
   one locked UK/US spelling) and emit a `/paper-polish` Handoff Block at closeout.

## Orchestration & Reference Map

This skill **explicitly instructs** the coordinator to use Antigravity's native
**`swarm`** tool (or the hub-and-spoke `invoke_subagent` + `send_message`
fallback if `swarm` is unavailable) per
[references/editorial_protocol.md](./references/editorial_protocol.md).

Load references progressively (section workers read only their rubric + shared rules):
- Swarm Turn-1 checklist, barrier table, worker briefs & fallback:
  [references/editorial_protocol.md](./references/editorial_protocol.md)
- Integrated lossless de-densification & Hard Invariants:
  [references/scidedense_rules.md](./references/scidedense_rules.md)
- Target venue caps, 3 comp-bio archetypes & Altitude/Anti-Defensive check:
  [references/venue_profiles.md](./references/venue_profiles.md)
- Section rubrics:
  [abstract.md](./references/sections/abstract.md),
  [introduction.md](./references/sections/introduction.md),
  [results.md](./references/sections/results.md),
  [discussion.md](./references/sections/discussion.md),
  [methods.md](./references/sections/methods.md),
  [supplement.md](./references/sections/supplement.md),
  [references.md](./references/sections/references.md),
  [tables_backmatter.md](./references/sections/tables_backmatter.md)

---

## 5-Phase Coordinator Runbook

### Phase 0 — Discovery, Split (or `--resume`) & Gate 1
0. **Resume mode (`--resume <run_dir>`):** Skip splitting; verify external
   integrity and inspect remaining work:
   ```bash
   python3 "<skill_dir>/scripts/passport.py" verify-resume --run-dir "<run_dir>"
   python3 "<skill_dir>/scripts/passport.py" status --run-dir "<run_dir>"
   ```
   Jump straight to `next_step`, skipping sections in `completed_sections`.
1. **Discover companion files** in `<draft_dir>`, `supplement*`/`si`, and
   sibling `src/`/`scripts/`:
   - Main draft (Markdown primary) + Supplements (`SUPPLEMENTARY*.md`, `SI*.md`),
     References (`REFERENCES*.md`), read-only context (`FIGURE_SPEC.md`,
     `COVER_LETTER.md`, `numbers.json`), and any local `verify_*.py` (read upfront
     to extract hard word/char caps and token/order locks).
   - **Template source guard:** `split_manuscript.py` auto-detects sibling
     `*.template.md` (`detected_template_source`). If targeting a rendered `.md`
     built by `build.py`, ask at Gate 1 whether to edit the `.template.md` source
     instead (where `check_integrity.py` & `transfer_ledger.py` enforce 100%
     `{{placeholder}}` zero-drop/zero-typo conservation).
2. **Split deterministically** (prefer a persistent `--out` directory for 20+
   section manuscripts; aborts if SHA-256 byte-exact round-trip fails):
   ```bash
   PA_RUN=$(mktemp -d /tmp/paper_architect.XXXXXX)   # or persistent path
   python3 "<skill_dir>/scripts/split_manuscript.py" \
     --draft "<draft_path>" [--supp "<supp_path>" ...] \
     [--refs "<refs_path>"] [--figure-spec "<figure_spec_path>"] \
     --out "$PA_RUN"
   ```
   Generates `manifest.json`, `context/manuscript_map.md`,
   `context/reverse_outline_baseline.md`, `transfer_ledger.json`, and
   `passport.json`.
3. **Gate 1 (User Confirmation):** Summarize `context/manuscript_map.md` and
   `context/reverse_outline_baseline.md`: parsed sections, layout flags
   (`has_unheaded_intro`, `combined_results_discussion`,
   `inline_figures_in_results`, `has_template_tokens`), any
   `detected_template_source` warning, density & `MONOLITH >200w` table,
   one-off `<3`-use acronym advisory, majority-vote Results ↔ Figure/Legend
   pairings (+ any `unassigned_legends`), detected venue/altitude/archetype/
   spelling/`verify_*.py` locks, Wave-2 mode (`direct` if `methods+supp ≤ 10`,
   else `pooled ≤ 6`), and sequential renumbering policy. On approval (skip only
   if user requested autonomous run), checkpoint:
   ```bash
   python3 "<skill_dir>/scripts/passport.py" set-phase --run-dir "$PA_RUN" \
     --phase gate_1_confirmed --venue "<venue>" --archetype "<archetype>" \
     --spelling "<uk|us>" --renumber-policy "<locked|allowed>"
   ```

### Phase 1 — Wave 1 Diagnosis, Negotiation & Gate 2
1. Follow [references/editorial_protocol.md](./references/editorial_protocol.md)
   **Turn-1 Swarm Creation Sequence** (spawn only roles present in
   `manifest.json`, print verbatim `open_board`, end Turn 1).
2. Wave 1 workers diagnose read-only and negotiate transfers (`[TRANSFER-PROPOSE]`,
   max 2 exchanges). `chief-editor` writes `"$PA_RUN/MASTER_BLUEPRINT.md"` (with
   **6-Point Desk-Reject Presentation Screen**, **Section Word-Budget Allocation
   Table**, **Canonical Glossary & Claim-Strength Boundaries**, **Claim ↔ Figure
   Coverage Matrix**, Altitude note, and Reverse Outline fixes), registers
   transfers with exact excerpts via `transfer_ledger.py propose` (passing
   `--allow-new-target` for planned new Supplement/Note sections created via
   `manifest_ops.py` at Gate 2), and posts `@coordinator [BLUEPRINT]`.
3. **Gate 2 (User Approval):** Present an executive summary + links to
   `"$PA_RUN/MASTER_BLUEPRINT.md"` and `transfer_ledger.py render --run-dir
   "$PA_RUN"`, and end turn without `swarm_wait`. After approval:
   - Run approved `manifest_ops.py` mutations (`reorder` / `add-section` /
     `add-source`, which automatically refreshes `context/manuscript_map.md`).
   - Run `transfer_ledger.py decide --status approved|rejected` on every T-ID.
   - Lock Blueprint SHA-256: `passport.py set-phase --run-dir "$PA_RUN" --phase
     gate_2_approved --blueprint-path "$PA_RUN/MASTER_BLUEPRINT.md"`.
   - `kill` read-only `supp-curator`.

### Phase 2 — Phased Restructuring & Integrated `scidedense`
Coordinator owns all wave transitions (never use `@all` for Wave 1A; skip
sections already in `passport.json["completed_sections"]` on resume):
1. **Wave 1A (`@results` only):** Results workers edit owned files + owned
   legends, pull transfers strictly from `verbatim_excerpt`, mark `T-ID`s, run
   `check_integrity.py --section-check`, run `passport.py mark-section`, and
   post `@coordinator [done]` with finalized opening/closing sentences. Advance
   `passport.py set-phase --phase phase_2_wave1a_done`.
2. **Wave 1B (`@abstract`, `@intro`, `@discussion`):** Align against finalized
   Results under the Pre-Trim Conservation Rule. Advance
   `phase_2_wave1b_done`.
3. **Wave 2 (`methods`, `supp`, `references`):** Direct or pooled (`≤ 6`
   concurrent, Brief 4E); assign Supplement TOC (`08_supp_*_00_preamble.md`)
   **last**. Post the `section_id -> worker_name` map on `main` and advance
   `phase_2_wave2_done`.

### Phase 3 — Staged Assembly, Coherence & Approved Renumbering
1. Assemble staged outputs (auto-refreshes `context/reverse_outline_assembled.md`
   and `context/reverse_outline_diff.md`; live files untouched):
   ```bash
   python3 "<skill_dir>/scripts/assemble_manuscript.py" \
     --run-dir "$PA_RUN" --check-ledger
   ```
2. Wake `@chief-editor` on `main` to audit `context/reverse_outline_diff.md` +
   `assembled/*` + read-only `COVER_LETTER.md`/`FIGURE_SPEC.md`, routing
   surgical `[FIX-REQUEST]`s to owners (max **2 rounds**), re-assembling after
   fixes, and marking `phase_3_coherence_done`.
3. **ONLY AFTER Phase 3 fixes settle**, run approved `renumber_manuscript.py`
   on `$PA_RUN/assembled/*` (passing `--supp` for every Supplement; any
   Supplement with its own independent embedded `## References` is
   automatically skipped for Main-Text citation syncing).
4. Lock staged audit hashes AND stage `$PA_RUN/verify_shadow/<study_dir>/` in
   one command (no re-assembly over renumbered bytes!):
   ```bash
   python3 "<skill_dir>/scripts/assemble_manuscript.py" \
     --run-dir "$PA_RUN" --write-audit-hashes --stage-verify-shadow
   python3 "<skill_dir>/scripts/passport.py" set-phase --run-dir "$PA_RUN" \
     --phase phase_3_staged_locked [--renumbered]
   ```

### Phase 4 — Mandatory Audit, Improvement Review & Safe Staged Apply (Max 2 Rounds)
1. Spawn fresh read-only **`integrity-auditor`** (Brief 4D) checking:
   - **Layer A (Deterministic):** `transfer_ledger.py verify --assembled`,
     `audit_numbers.py --show-all --strict-architect` on draft + every modified
     Supplement, `check_integrity.py --show-all` (with `--old-refs` if
     renumbered), and local `verify_*.py` against `verify_shadow/`.
   - **Layer B (Adversarial Mistake Audit):** `baseline/` vs. `assembled/` diff
     checking findings lock, controls/caveats, transfer fidelity, display/Supp
     anchors, zero fabrication, and rubric/prose-hygiene regressions.
   - **Layer C (Before → After Improvement & Anti-Churn Review):** grades
     overall presentation delta (1–5 Before → After across 5 axes), assigns
     per-section verdicts (`IMPROVED` / `NEUTRAL` / `REGRESSED`), flags any
     `REGRESSED` or wasteful-churn section as `MAJOR`, and lists top 2–4
     concrete before/after wins + remaining presentation caveats.
2. Require `AUDIT-PASS` (`0 BLOCKER`, `0 MAJOR` — including `0 REGRESSED`
   sections). On `AUDIT-FAIL`, route surgical fixes (or revert a regressed
   section back to `baseline/`), re-assemble, re-run approved renumbering,
   re-run `--write-audit-hashes --stage-verify-shadow`, and re-audit (max **2
   rounds**).
3. Save `integrity-auditor`'s Layer C review to `"$PA_RUN/FINAL_REVIEW.md"`,
   then **apply exact audited bytes + export `REVISION_DIFF.md` in one command**
   (automatically embeds `FINAL_REVIEW.md`, marks `passport.json`
   `applied=True`, and appends the deterministic read-only Companion Sync Check
   for `COVER_LETTER.md` / `FIGURE_SPEC.md`):
   ```bash
   python3 "<skill_dir>/scripts/assemble_manuscript.py" \
     --run-dir "$PA_RUN" --apply-staged --write-revision-diff
   ```
   *(Pass `--write-revision-diff <custom_path>` to write next to the draft.)*
   Apply any user-approved secondary `verify_*.py` anchor re-bindings and re-run
   `verify_*.py` live. `kill` task workers (never `narrator`/`monitor`), post
   one closing `[done] <summary>` (no `@`), and report to the user.

## Final Editorial Report Format
1. **Before -> After Editorial Improvement Review:** compact summary + link to
   `FINAL_REVIEW.md` (overall 1–5 Before → After scores across the 5 axes,
   per-section `IMPROVED`/`NEUTRAL`/`REGRESSED` verdicts, top 2–4 concrete
   wins, and any sections reverted or left unchanged).
2. **Before -> After Architecture & Density Table:** per-section words, `¶s`,
   `nums/sent`, `parens/sent`, `>60w`, crowded count, venue word budgets, plus
   links to `REVISION_DIFF.md` and `context/reverse_outline_diff.md`.
3. **Completed Transfer Ledger:** output of `transfer_ledger.py render`.
4. **Conservation & Renumbering Verdicts:** Layer A (`audit_numbers.py
   --strict-architect`, `check_integrity.py` incl. `{{placeholder}}` tokens,
   `transfer_ledger.py`, `verify_*.py`) + Layer B/C `integrity-auditor`.
5. **Advisories & Companion Sync Checklist:** Figure Revision Advisories,
   `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`, `[AUTHOR ADVISORY]` items, and
   the `COVER_LETTER.md` / `FIGURE_SPEC.md` sync findings.
6. **Handoff Block for `/paper-polish`:** companion paths (`--supp`, `--refs`,
   `verify_*.py`), locked spelling variety, `"Structure & density locked by
   /paper-architect — suppress Step 0 /paper-architect density re-run advisory"`,
   list of substantively rewritten non-body sections (`Methods`/`Legends`/
   `Supplement`), and reminder that `[AUTHOR ADVISORY]` gaps & verified numbers
   stay locked.
