---
name: paper-polish
description: >-
  Orchestrates a three-pass, idempotent, zero-number-mutation phrasing and
  voice polish for scientific manuscripts: pre-flight hygiene check, /sciwrite
  (clarity, active voice, consistency), /humanizer (natural scientific voice
  without AI tells), and a two-layer Pass 3 adversarial integrity review
  (deterministic script checks + fresh-context diff audit) that guarantees zero
  dropped or mutated numbers, claims, or citations and zero churn on repeat
  runs. Use after manuscript structure and statistical density are finalized
  (use /paper-architect first for macro-structure, section reorganization, or
  Main-Text-to-Supplement de-densification).
---

# Paper Polish — 3-Pass Idempotent Phrasing & Voice Orchestrator

## Purpose

Run two phrasing-focused passes in strict sequence—gated by Pre-Flight hygiene
and a Pass 3 adversarial review—so rules never collide and repeat runs converge
with **zero numeric or structural mutations**:

0. **Pre-Flight & Scope Confirmation** — Measure sentence hygiene, cadence,
   spelling, dashes, AI tells, and cross-ref health; confirm section scope and
   direct-edit vs. dry-run mode (surfacing a `/paper-architect` advisory if
   density is high and not locked by `/paper-architect`).
1. **`sciwrite`** *(optional companion; built-in clarity sweep if absent)* —
   Scientific clarity, active voice, sentence craft, and cross-document
   terminology/citation consistency.
2. **`humanizer`** *(optional companion; built-in anti-AI-tell sweep if absent)*
   — Natural scientific voice (remove AI tells, em dashes, staged openers,
   forced triads, and chatbot cadence).
3. **Pass 3 Review** — Layer A deterministic scripts (shared from
   `../paper-architect/scripts/`) + Layer B fresh-context diff audit.

Never collapse Passes 1–2 into one rewrite. Edit directly once Step 0 is
approved; on dry-run/report-only, return Pre-Flight findings without editing.

## Core Scope, Hygiene & Locks

1. **Idempotency & zero churn.** Edit only for a named defect under the active
   pass—zero lateral rewrites, synonym churn, or word-trim quotas. Zero edits on
   a clean draft is success. When only specific sections changed, scope Passes
   1–2 prose edits to those sections while still running full consistency and
   Pass 3 checks.
2. **Surgical body-only edits & archival Supplement protection.** Edit
   `Abstract`, `Introduction`, `Results`, and `Discussion` via surgical
   `edit_file` calls (never full-file `write_file`). Leave `Methods` (including
   Nature-style `###` Backmatter/Governance H3s under `## Online Methods`, such
   as `### Use of large language models`), `Figure Legends` (including inline
   `![Fig. K](...)` and `**Fig. K | ...**` captions inside `## Results`),
   `Tables` (including read-only inline `### Table K |` blocks), `References`,
   and `Supplement(s)` untouched unless explicitly added at Step 0 or fixing a
   user-approved Pass-5 factual bug. Never relocate statistics or results
   between sections or into Supplement (use `/paper-architect`).
   - *(Note for two-stage `/paper-architect` → `/paper-polish` runs:
     `split_manuscript.py --lock-backmatter` automatically classifies & locks
     Nature-style `###` Backmatter/Governance H3s under `## Online Methods`,
     including `### Use of large language models`, and read-only inline
     `### Table K |` blocks.)*
   - **Archival `SUPPLEMENTARY*.md` Pass-2 hard ban:** Never run Pass 2
     (`humanizer`) on archival `SUPPLEMENTARY*.md` (smoothing risks re-binding
     `*P*`-values or provenance across estimators). Only if requested at Step 0,
     Pass 1 may clean Supplement Table titles/footnotes (em dashes, editorialisms,
     `>60w` footnote walls) while leaving data cells, columns, and provenance
     clauses untouched.
3. **Strict zero-number-mutation & template-token lock.** Every number, sign,
   CI, unit, sample size, *P*-value, and `{{placeholder}}` token on
   `*.template.md` drafts must remain unchanged (verified via
   `../paper-architect/scripts/audit_numbers.py --strict-no-add` and
   `../paper-architect/scripts/check_integrity.py`). Never cut numbers from body
   sections or re-round significant figures. Never silently auto-patch a numeric
   contradiction found in Pass 1: leave both values untouched and log
   `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]` unless the user explicitly
   approves reconciling against raw source JSON (whitelisted via
   `audit_numbers.py --ic-resolutions` + `--numbers-registry`).
4. **Large-file hygiene (`>60 KB`).** Read body sections in chunks; inspect
   untouched sections read-only for terminology/cross-ref consistency.
5. **Companion discovery & local verifier locks.** Before prompting, scan
   `<draft_dir>`, `supplement*`/`si`, and sibling/parent `scripts/`/`src/` for:
   - **Supplement(s) (read-only):** `SUPPLEMENTARY*.md`, `SI*.md`,
     `supplement*.md`, `extended_data*.md` (repeat `--supp`; prose rules apply
     to `.tex`, scripts target Markdown). **Always exclude non-submitted
     `CUT_FINDINGS.md` archives from editing and polish checks.**
   - **References, templates & helpers (read-only):** `REFERENCES*.md`,
     `refs*.md`, `bibliography*.md`, `numbers.json`, `FIGURE_SPEC.md`,
     `COVER_LETTER.md`, `verify_*.py`, and sibling/parent `src/**/<stem>.template.md`
     (if editing a rendered `.md` built from a `.template.md` via `build.py`,
     warn at Step 0 and ask whether to target the template source).
   Read any `verify_*.py` upfront: its hard word/char caps, forbidden-token
   lists, and sequential citation/display-item order locks override Passes 1–2
   (including `sciwrite` Pass 4 Banana Rule).

## Sequential Procedure

### Step 0 — Pre-Flight Hygiene Check, Scope Confirmation & Baseline Snapshot
Run [check_integrity.py](../paper-architect/scripts/check_integrity.py) before
reading or editing prose (triage `.tex` manually; pass `--max-legend-words <N>`
if a venue or `/paper-architect` Handoff Block overrides the `300w` default):
```bash
python3 "<paper_polish_dir>/../paper-architect/scripts/check_integrity.py" --preflight --show-all \
  --new "<draft_path>" [--supp "<supp_path>" ...] [--refs "<refs_path>"] [--max-legend-words <N>]
```
Summarize Pre-Flight metrics (sentence lengths, `>60w`, cadence: `% ≤20w`,
`≤14w` count, choppy `≤18w` triplets, uniform runs, `≥3`-paren sentences,
em/spaced-en dashes, mixed UK/US spelling, regex AI tells, citation/cross-ref/acronym
health, Main/ED legend cap flags), recommended Pass 1 & 2 scopes, and `verify_*.py`
locks (explicitly noting venue/verifier **word-cap headroom**, e.g., `<50w`
remaining under a `3,000w` cap):
- **Prior `/paper-architect` Handoff:** Whenever handed a `/paper-architect`
  Handoff Block, suppress the `Structure / density` `/paper-architect` re-run
  advisory and honor its locked source path (`*.template.md` vs. rendered `.md`),
  `CUT_FINDINGS.md` exclusion, spelling lock, `--max-legend-words` cap, and
  `[AUTHOR ADVISORY]` locks.
- **`POST_ARCHITECT_RESTORE` Mode:** Activate **`POST_ARCHITECT_RESTORE`** ONLY
  when Pre-Flight flags cadence scars (`mean < 25w` + `pct_short_le20 >= 40%`,
  `choppy_le18_triplets >= 2`, or `uniform_runs >= 2`) **OR** the Handoff Block
  explicitly signals `POST_ARCHITECT_RESTORE` (`ON`). In this mode, run the Pass
  1–2 Main-Body cadence restoration checklist instead of treating low `<25w`
  mean sentence length as a timid `SURGICAL` no-op.
- Without a `/paper-architect` Handoff Block, if Pre-Flight triggers
  `Structure / density`, add a 1-line advisory recommending `/paper-architect` first.

Confirm mode & scope (skip only if already specified upfront):
- **Direct edit** (default: `Abstract`, `Introduction`, `Results`, `Discussion`; note `POST_ARCHITECT_RESTORE`, first polish, or repeat run)
- **Custom section scope** (e.g., Body + rewritten `Methods`, or Body + optional Pass-1-only Supplement Table footnote/heading hygiene)
- **Dry-run / report-only** (no edits)

**Only after edits are approved**, save persistent baseline backup(s) (`0700`/`0600`
on POSIX; cross-platform) plus a workspace-local `<run_tmp>` directory
(`scratch/` if present, otherwise `<workspace>/.paper_polish_tmp/<run_id>`—never
inside the target manuscript directory or archive, and avoiding OS temp dirs
such as `/var/folders/...` so sandboxed read-only Layer B subagents can always
read `draft.diff`; back up every in-scope Supplement and any companion file
before a user-approved Pass-5 fix):
```bash
python3 - "<draft_path>" <<'PY'
import datetime, os, shutil, sys, tempfile
from pathlib import Path

draft = Path(sys.argv[1]).resolve()
bk_root = Path(os.environ.get("PAPER_POLISH_BACKUP_DIR") or (Path.home() / ".local/share/paper-polish/backups"))
bk_root.mkdir(parents=True, exist_ok=True)
if os.name != "nt":
    os.chmod(bk_root, 0o700)
ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
bk_dir = Path(tempfile.mkdtemp(prefix=f"{ts}_{draft.stem}.", dir=bk_root))
if os.name != "nt":
    os.chmod(bk_dir, 0o700)
dst = bk_dir / f"baseline_draft{draft.suffix}"
shutil.copy2(draft, dst)
if os.name != "nt":
    os.chmod(dst, 0o600)
ws_root = Path.cwd().resolve()
fallback_base = ws_root.parent if ws_root == draft.parent else ws_root
default_tmp = (ws_root / "scratch") if (ws_root / "scratch").is_dir() else (fallback_base / ".paper_polish_tmp")
tmp_root = Path(os.environ.get("PAPER_POLISH_TMP_DIR") or default_tmp)
tmp_root.mkdir(parents=True, exist_ok=True)
run_tmp = Path(tempfile.mkdtemp(prefix="paper_polish.", dir=tmp_root))
print(f"BACKUP_DIR={bk_dir}")
print(f"RUN_TMP={run_tmp}")
PY
```
*(Copy each edited Supplement/References file to `<backup_dir>/baseline_supp_01<suf>` or `baseline_refs<suf>` before editing.)*

### Scientific-Register Overrides for Passes 1–2
Apply whenever companion defaults conflict:
- **Scope & headings:** Follow Core Scope #2–#5; never rewrite `#`–`###` headings
  unless asked (`humanizer` §20; log distorted `###` subheadings as `[AUTHOR
  ADVISORY]`—never write literal `[AUTHOR ADVISORY...]` into manuscript prose).
  Never insert `[citation]`/`[main result]` placeholders.
- **Punctuation, math & code lock:** Zero prose em dashes (`—`); keep en dashes
  (`–`) for ranges/compounds, Unicode minus (`−`), forbid spaced parenthetical en
  dashes (` – `), and never swap dashes for parentheses (`sciwrite` Pass 3,
  `humanizer` §8). Keep `$...$`, `$$...$$`, `\(...\)`, `\[...\]`,
  `\begin{equation}`, LaTeX commands (`\cite`, `\ref`, `\eqref`, `\label`),
  statistical symbols, and backticked identifiers immutable (GFM table `—` N/A
  cells exempt).
- **Scientific voice & semantic locks:** Keep non-causal verbs (`associated with`,
  `correlated with`; `humanizer` §14), substantive falsification contrasts (`not X,
  but Y`; `humanizer` §1), domain verbs (`functions as`, `represents`; §18),
  scientific compounds (§10), cutoff/availability caveats (§23), technical
  `robust`/`key` and ordinary transitions (§12), literal plotted visual-cue
  `"highlighting"` (§15), formal register (no contractions/asides), and local
  1–2 sentence synthesis in *Nature*/*Science* Results or combined `Results and
  Discussion` (overriding `sciwrite/references/section-guidance.md:57`).
  - **Statistical Provenance Lock (`humanizer` §25):** Never compress clauses
    naming a test, variance estimator, control, denominator, or sensitivity
    provenance in a way that re-binds a `*P*`-value or estimate; still rewrite
    uncited draft-archaeology tells (`"earlier model gains"`, `"our honest
    estimate"`) into self-contained comparisons.
    - *No compound-subject provenance re-binding:* Never merge `A verb B
      (qualifier)` into `A and B ... (qualifier)` unless EVERY trailing
      qualifier/clause (`NS`, `*P*`, follow-on assay) holds for BOTH `A` and
      `B` (e.g., merging `Model A DNase ... (incremental gain NS), while ATAC
      ...` into `Model A and Model B DNase ...` falsely binds `NS` and `ATAC`
      onto Model B).
    - *Actor-bound scalar rule:* In any 2-entity comparative clause (`A
      outperformed B`, `A was inconclusive vs B`), an unlabeled trailing scalar
      (`at 0.664`) binds grammatically to subject `A`; if it belongs to `B`,
      name `B` explicitly (`(Model B 0.664)` or `(0.760 vs 0.664)`), and verify
      grammatical subject equals empirical actor (`Cohort X confirmed Model Y
      picks`, never `Model Y confirmed`).
  - **Stress-Position & Closer Shield (`humanizer` §2, §5, §13, §24):** Keep
    grounded Results/Discussion takeaways, caveats, and negative-control
    falsifications with sharp end-of-sentence payoffs; rewrite generic brochure
    closers (`"-ing ... while guiding ..."`) into concrete evidence-bounded
    closers.
  - **Editorial Inflation Lock:** Never tighten hedged/subgroup claims into
    exclusive claims, association/variance into causal verbs, inconclusive/wide-CI
    contrasts into equivalence (`"parity"`, `"matched"`, `"identical"`),
    shared-reference contrasts into `"independent replications"`, or drop
    threshold polarity/units. Never delete bounded demonstratives/scope anchors
    (`those`, `these`, `the three`, `the tested`) turning `none of those X`
    into universal `any X`/`no X`, and never rewrite rounded display matches
    (`0.6446` vs `0.6447` → `0.645`) as exact equality (`"had the same 0.645"`).
- **Formatting, acronyms, spelling & structure:** Preserve functional bold
  (`humanizer` §19), dual `Abstract` + Main-Text acronym definitions, heading
  casing, `---` rules, and quotes (§20–21). Never strip a Body `(ACR)` definition
  used bare in untouched sections. Spelling precedence: **`verify_*.py` lock >
  `/paper-architect` Handoff Block lock > untouched `Methods`/`Legends`/`Supplement`**.
  Treat `summary-paragraph.md` / `section-guidance.md` macro-structure gaps as
  advisory (`/paper-architect`), and override `humanizer` Steps 2 & 4 (never
  reorder/merge paragraphs or drop claims/citations/display-item order).

### Pass 1 — Scientific Clarity & Consistency (`sciwrite`)
1. If installed, read `sciwrite`'s `SKILL.md` (else run the same six clarity
   checks directly: clutter, active voice/verbs, sentence/paragraph architecture
   & `>60w` splits, terminology/acronym consistency, numeric/citation consistency,
   Abstract moves). On a **repeat run** (NOT `POST_ARCHITECT_RESTORE`), cap Pass
   1 at `SURGICAL` even if mean sentence length `> 36w` (skip `section-guidance.md`
   / `summary-paragraph.md` unless flagged, keeping Abstract exemptions).
2. Apply `sciwrite` Passes 1–5 (plus Pass 6 if loaded) under Core Scope #3 and
   Overrides (`SURGICAL` = concrete defects only, zero lateral rewrites).
   - **Venue word-cap headroom guard:** When body words sit within `<50w` of a
     hard/house venue or `verify_*.py` cap, keep phrasing fixes **word-neutral
     or net-negative** so clarity edits never trip the cap.
   - **Local verb-variety guard:** When upgrading informal tightening verbs
     (`hit`, `beat`, `held`, `stayed`), do **not** mechanically convert every
     occurrence into repetitive `reached`/`outperformed`/`remained` echoes
     within a paragraph or adjacent sentences—rotate precise scientific verbs
     naturally (`reached`/`achieved`/`attained`, `outperformed`/`exceeded`/`surpassed`,
     `remained`/`held`/`persisted`/`retained`).
3. **`POST_ARCHITECT_RESTORE` Checklist (Main Body ONLY):** When active, run all
   six sweeps without mutating numbers, signs, tests, or claim ceilings:
   - Re-rhythm staccato runs (`≤14w` stubs, `≤18w` triplets, uniform 4-sentence
     runs) into varied `20–35w` cadence without creating `>45w`/`>60w` walls.
   - Repair compression scars (dropped comparators/baselines, dangling
     participles, broken parallelism, orphaned antecedents, pronoun echoes).
   - Deduplicate repeated framing phrases and break mechanical parallel-opener
     triads across `Abstract`, `Introduction`, and `Discussion`.
   - Upgrade informal tightening verbs (`beat`, `hit`, `held`, `stayed`) to
     precise scientific verbs while honoring the local verb-variety guard above
     (avoid clustering repeated `reached`/`outperformed`/`remained` echoes).
   - Rewrite generic brochure closers into sharp evidence-bounded takeaways.
   - Cross-check Main-Body subset labels, denominators, and estimator names
     against untouched sections; log distorted `###` subheadings as `[AUTHOR ADVISORY]`.
4. **Optional Supplement Table Hygiene (Pass 1 ONLY, if requested):** Clean
   titles/footnotes per Core Scope #2.
5. **Pass-5 numeric & Results ↔ cited-SI `IC-*` cross-check:** Cross-check
   shared headline numbers, signs, sample sizes, and `*P*`-value definitions
   between Main Results/Legends and cited Supplementary Notes/Tables (optionally
   pre-screening via `audit_numbers.py --cross-doc-audit` with `--new`, `--supp`,
   and optional `--numbers-registry`). Log
   `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]` and ask before changing any
   number; if the user approves reconciling from raw JSON, back up any newly
   touched companion first and record `{id, old, new, registry_key}` in
   `<run_tmp>/ic_resolutions.json`.

### Pass 2 — Natural Voice (`humanizer`)
1. Run ONLY on in-scope Main Body sections (plus explicitly requested
   non-archival `Methods` prose; archival `SUPPLEMENTARY*.md` stays hard-banned
   per Core Scope #2).
2. Skip on a **repeat run** (NOT `POST_ARCHITECT_RESTORE`) ONLY when `0`
   sections changed since prior polish, Pre-Flight shows `0` body em/spaced-en
   dashes and `0` actionable regex AI tells, AND Pass 1 made `0` edits.
3. If installed, read `humanizer`'s `SKILL.md` (else run the same anti-AI-tell
   sweep directly) and fix genuine tells under all Overrides above: scan all
   in-scope Main Body on a **first polish** or **`POST_ARCHITECT_RESTORE`**; scan
   newly revised sections, flagged lines, and Pass-1-touched paragraphs on a
   **repeat run**.

### Pass 3 — Adversarial Integrity, Numeric-Invariance & Anti-Churn Review (Mandatory)

If Passes 1–2 made **zero file edits** (byte-identical to `<backup_dir>/baseline_*`),
skip Layer A/B, remove unused `<backup_dir>` and `<run_tmp>`, and report clean
convergence.

#### Layer A — Deterministic Script Checks
Snapshot SHA-256 hashes of every edited file (UTF-8 safe across Linux/macOS/Windows),
then run Checks 1–2 plus local `verify_*.py` (for `.tex`, skip Markdown-only
`check_integrity.py`, run `audit_numbers.py --strict-no-add`—ignoring `body_words`—and
check `\cite{}`/`\ref{}`/delimiters manually):
```bash
python3 -c 'import hashlib,pathlib,sys; out=pathlib.Path(sys.argv[1]); out.write_text("\n".join(f"{hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()}  {p}" for p in sys.argv[2:])+"\n", encoding="utf-8")' \
  "<run_tmp>/layer_a.sha256" "<draft_abs>" [edited "<supp_abs>" ...] [edited "<refs_abs>"]

# 1. Strict zero-number-mutation lock (NEVER pass --supp here! Repeat per modified Supplement!
#    Pass --ic-resolutions + --numbers-registry ONLY for user-approved raw-JSON Pass-5 fixes.)
python3 "<paper_polish_dir>/../paper-architect/scripts/audit_numbers.py" --show-all --strict-no-add \
  --old "<backup_dir>/baseline_draft<suf>" --new "<draft_abs>" \
  [--ic-resolutions "<run_tmp>/ic_resolutions.json" --numbers-registry "<numbers_json>"]

# 2. Structural, citation, cross-ref & hygiene audit (Markdown only).
#    When --old-supp is passed, mirror the FULL --supp list (backup for edited, live path for
#    untouched). Pass --old-refs if REFERENCES.md was edited. Also run check_integrity.py per
#    modified Supplement (passing --refs ONLY if it shares the main bibliography).
python3 "<paper_polish_dir>/../paper-architect/scripts/check_integrity.py" --show-all \
  --old "<backup_dir>/baseline_draft<suf>" --new "<draft_abs>" \
  [--old-supp "<backup_dir>/baseline_supp_01<suf>" --old-supp "<untouched_supp_abs>" ...] \
  [--supp "<supp_01_abs>" --supp "<untouched_supp_abs>" ...] \
  [--old-refs "<backup_dir>/baseline_refs<suf>"] [--refs "<refs_abs>"] \
  [--max-legend-words <N>]
```
- **Check 1 gate:** Must exit `0` (`0` `unaccounted`, `0` `ic_resolutions_rejected`,
  `0` unwhitelisted `added_or_mutated`, `0` unwhitelisted `sigfig_changes`, `0`
  unverified `partial_count_drops`); non-zero is allowed ONLY when Layer B
  verifies every differing token as benign unit-spacing (`10kb` → `10 kb`) or a
  same-paragraph repeat merge with zero lost claim/context.
- **Check 2 boundary:** Must exit `0` (`0` `BLOCKER`s—except an explicitly
  user-approved, raw-data-verified, Layer-B-confirmed Pass-5 citation/cross-ref
  typo fix); adjudicate all `WARNING`s (treating `--old-supp` `partial_dropped_tokens`
  with `draft_zeroed=True` as `BLOCKER`) in Layer B while leaving `PRE-EXISTING
  BASELINE ISSUES` undisturbed.
- **Local `verify_*.py` on templated drafts:** Never overwrite live rendered `.md`
  mid-audit; only run rendered-only checks if `build.py` supports an isolated
  `<run_tmp>` output, else log as post-polish verification and remind the user
  to rebuild.

#### Layer B — Fresh-Context Adversarial Diff Review
Invoke a **fresh read-only subagent** (e.g. `research`; fallback: inline diff
audit) using the shared word-diff helper for `<draft_abs>` and each edited
companion:
```bash
python3 "<paper_polish_dir>/../paper-architect/scripts/check_integrity.py" --word-diff \
  --old "<backup_dir>/baseline_draft<suf>" --new "<draft_abs>" > "<run_tmp>/draft.diff"
```
Supply workspace paths to draft, Supplement(s), refs, provenance files,
word-diff(s), verbatim Layer A output, and `verify_*.py` output (inline if
`<= 40 KB`, else point to workspace-local `<run_tmp>/` inside `scratch/` or
`.paper_polish_tmp/` so read-only subagents can read every diff).

Audit every changed sentence/paragraph on 6 points:
1. **Claim strength & anti-inflation:** Obeys Editorial Inflation Lock (no
   strengthening/weakening, dropped caveats, causal/equivalence upgrades,
   demonstrative scope-anchor deletion turning `none of those X` into `any X`/`no X`,
   rounded-equality overstatement like `"had the same 0.645"`, or dropped
   polarity/units).
2. **Number, sign, provenance & math/code binding:** Values, CIs, signs, units,
   *P*-values, statistical provenance (`humanizer` §25), math spans, and
   backticked identifiers stay identical and bound to exact cohorts/estimands—zero
   compound-subject provenance re-binding (`A and B ... (NS)`), zero misbound
   actor-bound trailing scalars (`at 0.664` bound to subject `A` instead of `B`),
   and zero grammatical-subject / empirical-actor inversions (`Model Y confirmed`
   vs `Cohort X confirmed`).
3. **Controls & qualifiers:** Negative controls, `NS` flags, exclusions,
   limitations, and protocol tags stay intact.
4. **Citations, cross-refs, visual cues & panel anchors:** Baseline citations,
   Supplement pointers, inline figure links/captions, plotted `"highlighting"`
   cues, and cited panel letters retain coherent anchors and order.
5. **Terminology & Layer A warnings:** Adjudicate flagged emphasis `*`/`**`,
   acronyms, order, mixed spelling (per precedence lock), `[AUTHOR ADVISORY]`
   prose leaks, and AI tells with zero domain distortion.
6. **Cross-pass regressions, cadence & anti-churn:** Zero prose em/spaced-en
   dashes, AI staging, paren inflation, `>60w` walls, lateral churn, Stress-Position
   flattening, deleted grounded closers, or archival `SUPPLEMENTARY*.md` Pass-2 edits.

Require `PASS` (`0 BLOCKER`, `0 MAJOR`) vs. `FAIL` (`≥1 BLOCKER` or `MAJOR`),
tagging **`BLOCKER`** (factual, numeric, sign, entity, claim-strength,
statistical-provenance, citation/ref, math/code, archival-Supplement Pass-2, or
dropped-control error), **`MAJOR`** (lost acronym, broken `*`/`**`, mixed
spelling, term distortion, churn, or skill regression), or **`MINOR`**.

#### Fix, Revert & Re-Verify (Max 2 Iterations)
1. **Verify external-edit lock before patching:**
   ```bash
   python3 -c 'import hashlib,pathlib,sys; ok=all(hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()==h for h,p in (ln.split("  ",1) for ln in pathlib.Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if ln.strip())); sys.exit(0 if ok else 1)' "<run_tmp>/layer_a.sha256"
   ```
   Stop immediately if any edited file changed externally.
2. **Repair & re-audit:** Fix every `BLOCKER`/`MAJOR` (sentence-level reverts for
   churn), re-run Layer A (refreshing `layer_a.sha256`, diffs, `layer_a.txt`,
   `verifier.txt`), and invoke a fresh read-only Layer B subagent (max **2 iterations**).
3. **Escalation & cleanup:** If Iteration 2 still returns `FAIL`, revert remaining
   failing hunks (or halt and escalate keeping `<run_tmp>` and `<backup_dir>`).
   Draft the Final Report before scratch cleanup; delete `<run_tmp>` (and an
   empty `.paper_polish_tmp` parent if created) ONLY when Layer A, Layer B, and
   `verify_*.py` are green, and **never delete `<backup_dir>`** when files were
   edited.

## Final Report Format

One table comparing **Baseline -> Final**: chosen section scope and Pre-Flight
pass scopes (`sciwrite` / `humanizer` / `POST_ARCHITECT_RESTORE`), body/full
words, mean & max sentence length (`>60w`, `% ≤20w`, choppy `≤18w` triplets,
uniform runs), em/spaced-en dashes, AI tells, unique numeric tokens (invariant
unless user-approved Pass-5 fix), Layer A/B verdicts (fixes, reverts, Pass-5
fixes), persistent `<backup_dir>` path + exact restore command(s), all
`[AUTHOR ADVISORY]` / `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]` items, any
`build.py` rebuild reminders, and (unless locked by `/paper-architect`) any
advisory recommending `/paper-architect`.
