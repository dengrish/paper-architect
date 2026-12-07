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

Run two phrasing-focused editing passes in strict sequence, gated by a
pre-flight hygiene check and a Pass 3 adversarial review, so rules never collide
and repeat runs converge with **zero numeric or structural mutations**:

0. **Pre-Flight Hygiene Check & Scope Confirmation** — Measure sentence hygiene,
   spelling, em-dashes, AI tells, and cross-ref health; confirm section scope
   and direct-edit vs. dry-run mode (surfacing a `/paper-architect` advisory if
   statistical density is high and structure has not already been locked).
1. **`sciwrite`** *(optional companion skill; built-in clarity checklist if absent)* — Scientific clarity, active voice, sentence craft, and cross-document terminology/citation consistency.
2. **`humanizer`** *(optional companion skill; built-in anti-AI-tell sweep if absent)* — Natural scientific voice (strip AI tells, em dashes, staged openers, forced triads, and chatbot cadence).
3. **Pass 3 Review** — Layer A deterministic scripts (shared from
   `../paper-architect/scripts/`: strict zero-number-change lock +
   structural/hygiene integrity) + Layer B fresh-context diff audit.

Never collapse Passes 1–2 into one rewrite. Edit files directly once Step 0 is
approved; if the user picks dry-run/report-only, return Pre-Flight findings and
advisory recommendations without editing.

## Core Scope, Hygiene & Locks

1. **Idempotency & zero churn.** Edit only for a named defect under the active
   pass—zero lateral rewrites, synonym churn, or word-trim quotas. Zero edits on
   a clean draft is success. When only specific sections changed, scope Passes
   1–2 prose edits to those sections while still running full consistency and
   Pass 3 checks.
2. **Surgical body-only edits (never edit Supplements or inline legends).** Edit
   `Abstract`, `Introduction`, `Results`, and `Discussion` via surgical
   `edit_file` calls (never full-file `write_file`). Leave `Methods`, `Figure
   Legends` (including inline `![Fig. K](...)` and `**Fig. K | ...**` captions
   embedded inside `## Results`), `Tables`, `References`, and `Supplement(s)`
   untouched unless (a) explicitly requested (e.g., expanding scope to sections
   rewritten by `/paper-architect`) or (b) fixing a logged, raw-data-verified
   `sciwrite` Pass-5 factual/typo bug. Do **not** relocate statistics or results
   between sections or into the Supplement—that belongs to `/paper-architect`.
3. **Strict zero-number-mutation & template-token lock.** Every numeric token,
   sign, CI, unit, sample size, and *P*-value—plus every `{{placeholder}}` token
   on templated `*.template.md` drafts—must remain unchanged in the final draft
   (verified via `../paper-architect/scripts/audit_numbers.py --strict-no-add`
   and `../paper-architect/scripts/check_integrity.py`). Never cut numbers from
   `Abstract`, `Results`, or `Discussion`, and never re-round significant
   figures. If Pass 1 (`sciwrite` Pass 5) spots a genuine numeric contradiction
   between sections and **no raw source JSON/data exists on disk** to verify
   which value is right, **never guess**: leave both untouched and report
   `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`.
4. **Large-file hygiene (`>60 KB`).** Read body sections in chunks; inspect
   Legends, Tables, Methods, References, and Supplements read-only for
   terminology/cross-ref consistency.
5. **Companion discovery & local verifier locks.** Before asking questions, scan
   `<draft_dir>`, any `supplement*`/`si` subfolder, and sibling or parent-level
   `scripts/`/`src/` folders (e.g. `../src/`, `../../src/<study>/`) for:
   - **Supplement(s) (read-only):** `SUPPLEMENTARY*.md`, `SI*.md`, `supplement*.md`, `extended_data*.md` (repeat `--supp`; prose rules apply to `.tex`, scripts target Markdown).
   - **References, templates & helpers (read-only):** `REFERENCES*.md`, `refs*.md`, `bibliography*.md`, `numbers.json`, `FIGURE_SPEC.md`, `COVER_LETTER.md`, `verify_*.py`, and any sibling/parent `src/**/<stem>.template.md` (if editing a rendered `.md` built from a `.template.md` via `build.py`, warn at Step 0 and ask whether to target the template source instead).
   Read any `verify_*.py` upfront: its hard word/char caps, forbidden-token
   lists, and sequential citation/display-item order locks override Passes 1–2
   (including `sciwrite` Pass 4 Banana Rule). Never weaken hard caps, forbidden
   tokens, or order checks.

## Sequential Procedure

### Step 0 — Pre-Flight Hygiene Check, Scope Confirmation & Baseline Snapshot
Run [check_integrity.py](../paper-architect/scripts/check_integrity.py) before
reading or editing prose (triage `.tex` manually):
```bash
python3 "<paper_polish_dir>/../paper-architect/scripts/check_integrity.py" --preflight --show-all \
  --new "<draft_path>" [--supp "<supp_path>" ...] [--refs "<refs_path>"]
```
Present a compact summary of the hygiene metrics (sentence lengths, `>60w`
sentences, em/spaced-en dashes, mixed UK/US spelling, regex AI tells, citation /
cross-ref / acronym health), recommended Pass 1 (`sciwrite`) & Pass 2
(`humanizer`) scopes, and any `verify_*.py` locks.
- **Prior `/paper-architect` Handoff:** If the user just ran `/paper-architect`
  (or provided its Handoff Block locking structure and density), **suppress**
  the `Structure / density` `/paper-architect` re-run advisory, honor its locked
  spelling variety and `[AUTHOR ADVISORY]` / `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`
  notes (never auto-patching them unless the user explicitly asks to resolve a
  contradiction from raw JSON), and ask whether to keep default body-only scope
  or include any non-body sections `/paper-architect` flagged as substantively
  rewritten.
- Otherwise, if Pre-Flight triggers `Structure / density`, include a 1-line
  advisory recommending `/paper-architect` first if the user wants structural or
  density rebalancing.

Prompt the user to confirm (skip only if they already stated scope and mode
upfront):
- **Direct edit** (default sections: `Abstract`, `Introduction`, `Results`, `Discussion`; note first polish vs. repeat run for Pass 1–2 scoping)
- **Custom section scope** (e.g., `Abstract` + `Discussion`, or Body + rewritten `Methods`)
- **Dry-run / report-only** (no file edits)

**Only after edits are approved**, save baseline backup(s) into a **persistent** `0700` backup directory (`0600` files; survives session end and `/tmp` cleanup) plus a scratch `<run_tmp>` directory for diffs/hashes (print and substitute both literal absolute paths across all commands; preserve the original suffix—or omit it on extensionless files; back up every Supplement added to scope, AND copy any untouched Supplement/`REFERENCES.md` into `<backup_dir>` under a unique name *before* applying any mid-run Pass-5 typo fix):
```bash
DRAFT_ABS=$(python3 -c 'import os,sys; print(os.path.abspath(sys.argv[1]))' "<draft_path>")
DRAFT_BASE=$(basename "$DRAFT_ABS")
DRAFT_SUF=$([[ "$DRAFT_BASE" == *.* && "$DRAFT_BASE" != .* ]] && printf '.%s' "${DRAFT_BASE##*.}" || true)
PP_BK_ROOT="${PAPER_POLISH_BACKUP_DIR:-$HOME/.local/share/paper-polish/backups}"
mkdir -p "$PP_BK_ROOT" && chmod 700 "$PP_BK_ROOT"
PP_BACKUP=$(mktemp -d "$PP_BK_ROOT/$(date -u +%Y%m%dT%H%M%SZ)_${DRAFT_BASE%"$DRAFT_SUF"}.XXXXXX")
cp "$DRAFT_ABS" "$PP_BACKUP/baseline_draft$DRAFT_SUF" && chmod 600 "$PP_BACKUP/baseline_draft$DRAFT_SUF"
# For each edited Supplement/References (upfront or before a mid-run Pass-5 fix; preserve suffix & unique name):
# cp "<supp_abs>" "$PP_BACKUP/baseline_supp_01<suf>" && chmod 600 "$PP_BACKUP/baseline_supp_01<suf>"
# cp "<refs_abs>" "$PP_BACKUP/baseline_refs<suf>" && chmod 600 "$PP_BACKUP/baseline_refs<suf>"
PP_TMP=$(mktemp -d /tmp/paper_polish.XXXXXX)
echo "BACKUP_DIR=$PP_BACKUP" && echo "RUN_TMP=$PP_TMP"
```

### Scientific-Register Overrides for Passes 1–2
Apply whenever companion defaults conflict:
- **Scope & headings:** Follow Core Scope #2–#5 (not report-only, not full-file overwrite); never rewrite `#`–`###` headings unless asked (`humanizer` §20). Never insert `sciwrite` `[citation]`/`[main result]` placeholders into a draft—log gaps as `[AUTHOR ADVISORY]`.
- **Dashes, punctuation & math/code lock:** Zero prose em dashes (`—`); keep en dashes (`–`) for ranges, intervals, and equal compounds (`1–150 m`, `dose–response`), preserve Unicode minus (`−`), forbid spaced parenthetical en dashes (` – `), and never replace dashes with parentheses (`sciwrite` Pass 3 em-dash advice, `humanizer` §8). Keep `$...$`, `$$...$$`, `\(...\)`, `\[...\]`, `\begin{equation}` math spans, LaTeX commands/citations (`\cite`, `\ref`, `\eqref`, `\label`, macros), statistical symbols, and backticked identifiers immutable (GFM table `—` N/A cells exempt).
- **Register, voice & structural preservation:** Keep non-causal phrasing (`associated with`, `linked to`, `tied to`, `correlated with`; `humanizer` §14), substantive mechanistic/falsification contrasts (`not X, but Y` / `X rather than Y`; `humanizer` §1), domain-accurate verbs (`functions as`, `represents`, `maintains`, `refers to`; `humanizer` §18), scientific predicate compounds (`humanizer` §10), provenance signposting (`humanizer` §25), database cutoff dates & data-availability caveats (`"as of [date]"`, `"not publicly available"`, `"based on available information"`; `humanizer` §23), and technical/statistical uses of words like `robust`, `gated`, `key`, or ordinary scientific transitions (`humanizer` §12—strip only stacked or inflated filler uses); formal register (no contractions/asides); never invent details.
  - **Override `humanizer` §2, §5, §13 & §24 for scientific papers:** Do **not** cut a substantive Results/Discussion paragraph takeaway sentence (`humanizer` §2), a real scope caveat or negative-control falsification (`humanizer` §5), a grounded Discussion macro-implication closing paragraph (`humanizer` §13), or a declarative Results topic sentence merely because it echoes an assertion-based subheading (`humanizer` §24)—keep substance and strip only inflated hype/filler.
  - **Override `sciwrite/references/section-guidance.md:57`:** Allow tight 1–2 sentence local mechanistic/SOTA synthesis in *Nature*/*Science* Results and full synthesis inside combined `## Results and Discussion` manuscripts.
- **Formatting, acronyms & UK/US spelling:** Keep functional bold (`**Figure 1.**`, lead-ins, vectors; `humanizer` §19), existing Abstract acronyms and dual `Abstract` + Main-Text first-use acronym definitions (`sciwrite/SKILL.md` L297–298, overriding `summary-paragraph.md` L164–169 stripping), and existing heading casing, Markdown `---` section horizontal rules, and quotation style (`humanizer` §20–21). Never remove a Body `(ACR)` definition if untouched `Methods`, `Legends`, `Tables`, or `Supplement` use `ACR` bare. When fixing **mixed UK/US spelling** in Body prose, **always standardize Body spelling to match untouched `Methods`, `Figure Legends`, and `Supplement` (and any `verify_*.py` spelling lock)** so Body never diverges from untouched sections!
- **Number, claim & structure lock:** Enforce Core Scope #3 (`section-guidance.md` L60/L72, `summary-paragraph.md` Step 5); treat `summary-paragraph.md` move/budget findings and `section-guidance.md` macro-structure gaps as **advisory notes** (recommending `/paper-architect`); override `humanizer` **Steps 2 & 4** (do not reorder/merge paragraphs or cut sentences if that drops claims or breaks citation/acronym/display-item order).

### Pass 1 — Scientific Clarity & Consistency (`sciwrite`)
1. If `sciwrite` is installed, read `sciwrite/SKILL.md` (if absent, apply the same six clarity checks directly: clutter, active voice/verb vitality, sentence/paragraph architecture & `>60w` splits, terminology/acronym consistency, numeric/citation consistency, and Abstract move clarity). On a **repeat run**, cap Pass 1 at `SURGICAL` even if Pre-Flight mean sentence length stays `> 36w`. In `SURGICAL` mode, skip `references/section-guidance.md` and `references/summary-paragraph.md` unless `Abstract` or section clarity was specifically flagged—while still honoring `summary-paragraph.md`'s Abstract exemptions (keep passive voice in background moves 1–2; skip Pass-3 sentence-length variation and paragraph-structure checks on Abstracts).
2. Apply `sciwrite` Passes 1–5 (plus Pass 6 if `summary-paragraph.md` loaded) under Core Scope #3 (`SURGICAL`: fix concrete defects—clutter, buried predicates, passive actors, `>60w` sentences, mixed UK/US spelling aligned to untouched sections, and cross-doc terminology mismatches—without lateral rewrites).
3. Fix Pass-5 factual/numeric bugs **only** when verified against raw source data/JSONs (back up any newly touched companion file into `<backup_dir>` first and log each fix explicitly); otherwise apply Core Scope #3 (`[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`).

### Pass 2 — Natural Voice (`humanizer`)
1. Skip on a **repeat run** ONLY when `0` sections were newly revised by the author since the prior polish, Pre-Flight shows `0` body em/spaced-en dashes and `0` actionable regex AI tells (excluding legitimately preserved mechanistic contrasts under the overrides), AND Pass 1 made `0` edits.
2. If `humanizer` is installed, read `humanizer/SKILL.md` (if absent, run the same anti-AI-tell sweep directly: remove prose em/spaced-en dashes, empty staging, forced triads, shallow `-ing` phrases, stock hype/filler, and redundant one-line closers) and surgically fix genuine AI tells across **all in-scope sections** under the overrides above: on a **first polish**, scan all in-scope prose for non-regex structural tells even if Pre-Flight says `SURGICAL`/`SURGICAL_OR_SKIP`; on a **repeat run** (treat as `SURGICAL` unless new unreviewed tells exist), review any sections newly revised by the author since the prior polish, plus flagged lines and paragraphs touched in Pass 1.

### Pass 3 — Adversarial Integrity, Numeric-Invariance & Anti-Churn Review (Mandatory)

If Passes 1–2 produced **zero file edits** (all files byte-identical to `<backup_dir>/baseline_*`), skip redundant Layer A/B checks, remove the unused `<backup_dir>` and `<run_tmp>`, and report clean convergence.

#### Layer A — Deterministic Script Checks
Snapshot SHA-256 hashes of every edited file (draft, any edited Supplements, and any Pass-5-edited `REFERENCES.md`, using absolute paths) with a bash/zsh-portable helper, then run Checks 1–2 plus any local `verify_*.py` (for `.tex` drafts, skip Markdown-only `check_integrity.py` and run `audit_numbers.py --strict-no-add` for numeric invariance—ignoring its `body_words` count on `.tex`—plus manual `\cite{}`/`\ref{}`/delimiter checks):
```bash
_sha256() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
_sha256 "<draft_abs>" [edited "<supp_abs>" ...] [edited "<refs_abs>"] > "<run_tmp>/layer_a.sha256"

# 1. Strict zero-number-mutation lock (NEVER pass --supp here! Repeat for each modified Supplement!)
python3 "<paper_polish_dir>/../paper-architect/scripts/audit_numbers.py" --show-all --strict-no-add \
  --old "<backup_dir>/baseline_draft<suf>" --new "<draft_abs>"
# 2. Structural, citation, cross-ref & hygiene audit (Markdown only).
#    Whenever --old-supp is passed, mirror the FULL --supp list (backed-up baseline for modified
#    Supplements, live path verbatim for untouched Supplements). Pass --old-refs if REFERENCES.md was
#    edited for a Pass-5 fix. Also run check_integrity.py per modified Supplement
#    (`--old baseline_supp_XX<suf> --new <supp_abs> [--supp ...]`, passing `--refs` ONLY if it
#    shares the main bibliography—never on an independent-bib Supplement).
python3 "<paper_polish_dir>/../paper-architect/scripts/check_integrity.py" --show-all \
  --old "<backup_dir>/baseline_draft<suf>" --new "<draft_abs>" \
  [--old-supp "<backup_dir>/baseline_supp_01<suf>" --old-supp "<untouched_supp_abs>" ...] \
  [--supp "<supp_01_abs>" --supp "<untouched_supp_abs>" ...] \
  [--old-refs "<backup_dir>/baseline_refs<suf>"] [--refs "<refs_abs>"]
```
- **Check 1 gate:** Must exit `0` (`0` `unaccounted`, `0` novel `added_or_mutated`, `0` `sigfig_changes`, `0` unverified `partial_count_drops`); a non-zero exit is allowed **only** when every differing token is Layer-B-verified as either an explicitly logged raw-data-verified Pass-5 typo fix or a benign unit-spacing (`10kb` → `10 kb`) / redundant same-paragraph repeat merge with zero lost claim or context.
- **Check 2 boundary:** Must exit `0` (`0` `BLOCKER`s—including draft `partial_dropped_tokens` when `--old-supp` is omitted—except an explicitly logged, raw-data-verified, Layer-B-confirmed Pass-5 citation/cross-ref typo fix); adjudicate all `WARNING`s (emphasis, acronyms, order, spelling, AI tells, dashes, `>60w`, and any `--old-supp` `partial_dropped_tokens`—treating `draft_zeroed=True` as a `BLOCKER` unless logged as a Pass-5 fix) in Layer B while leaving `PRE-EXISTING BASELINE ISSUES` undisturbed.
- **Local `verify_*.py` on templated drafts:** If editing a `*.template.md` source while `verify_*.py` expects rendered `.md`, confirm `build.py` supports an isolated output path inside `"<run_tmp>"` before running it (never overwrite the live rendered `.md` mid-audit; if `build.py` writes in-place, log rendered-only checks as post-polish verification and remind the user to rebuild after polishing).

#### Layer B — Fresh-Context Adversarial Diff Review
Invoke a **fresh read-only subagent** (e.g. `research`; fallback: inline diff audit):
- Generate `-U2` word-diffs for `<draft_abs>` (and each edited Supplement/References file, e.g. `supp_01.diff`, `refs.diff`) with external diff tools disabled (`rc=0; git diff --no-index --no-ext-diff --no-color -U2 --word-diff=plain "<backup_dir>/baseline_draft<suf>" "<draft_abs>" > "<run_tmp>/draft.diff" || rc=$?; { [ "$rc" -eq 0 ] || { [ "$rc" -eq 1 ] && [ -s "<run_tmp>/draft.diff" ]; }; } || exit 2`).
- Always supply the workspace paths to draft, Supplement(s), refs, and provenance files alongside the diff(s), verbatim Layer A outputs, and `verify_*.py` output (inline if `<= 40 KB`, else written to `<run_tmp>/{draft.diff,supp_*.diff,refs.diff,layer_a.txt,verifier.txt}`).

Audit every changed paragraph on 6 points:
1. **Claim strength:** No silent strengthening, weakening, or dropped scope/caveats.
2. **Number, sign & math/code binding:** Values, CIs, complements, thresholds, signs, units, bare *P*-values, `$...$`/`$$...$$` math spans, and backticked identifiers stay identical and bound to exact cohorts/estimands/comparators.
3. **Controls & qualifiers:** Core negative controls, `NS` flags, exclusions, limitations, and protocol tags stay intact.
4. **Citation, cross-ref & panel anchors:** Every baseline citation, Supplement pointer, inline figure link/caption, and baseline-cited panel letter (`a`, `b`, `c`...) defined in untouched Main/Extended Data Legends retains its coherent Main-Text anchor and order.
5. **Terminology & Layer A warnings:** Adjudicate flagged emphasis `*`/`**`, acronyms, order, mixed spelling (matching untouched sections), and AI tells; zero domain distortion.
6. **Cross-pass regressions & anti-churn:** No prose em dashes, spaced en dashes (` – `), AI staging, paren inflation, awkward seams, `>60w` sentences, gratuitous lateral rewrites, deleted Discussion closers, or localized style drift.

Require a `PASS`/`FAIL` verdict (`PASS` = `0 BLOCKER` and `0 MAJOR`; `FAIL` = `≥1 BLOCKER` or `MAJOR`) tagging **`BLOCKER`** (factual, numeric, sign, entity, claim-strength, citation/ref, math/code, or dropped-control error), **`MAJOR`** (lost acronym, broken `*`/`**`, mixed spelling, term distortion, churn, or skill regression), or **`MINOR`**.

#### Fix, Revert & Re-Verify (Max 2 Iterations)
Before patching, verify hashes across all edited files (`if command -v sha256sum >/dev/null 2>&1; then sha256sum -c "<run_tmp>/layer_a.sha256"; else shasum -a 256 -c "<run_tmp>/layer_a.sha256"; fi`; stop if any file changed externally). Fix every `BLOCKER`/`MAJOR` (using sentence-level reverts for churn), re-run Layer A (refreshing `layer_a.sha256`, diffs, `layer_a.txt`, and `verifier.txt`), and invoke a fresh read-only Layer B subagent (max **2 iterations**). If Iteration 2 still returns `FAIL`, revert the remaining failing hunks (or halt and escalate to the user with exact diagnostics while keeping `<run_tmp>` and `<backup_dir>` intact). Draft the Final Report **before** scratch cleanup; run `rm -rf "<run_tmp>"` **only** when Layer A, Layer B, and local verifiers are green, and **never delete `<backup_dir>`** when files were edited.

## Final Report Format

One table comparing **Baseline -> Final**: chosen section scope and Pre-Flight
pass scopes (`sciwrite` / `humanizer`), body/full words, mean & max sentence
length (`>60w` count), em/spaced-en dashes, AI tells, unique numeric tokens
(must remain invariant unless logged Pass-5 fix), Layer A/B verdicts (fixes,
reverts, Pass-5 fixes), persistent `<backup_dir>` path + exact restore command(s)
for every modified file (`cp "<backup_dir>/baseline_draft<suf>" "<draft_abs>"`,
plus any modified Supplement/References), any `[AUTHOR ADVISORY: INTERNAL
CONTRADICTION]` or post-polish `build.py` rebuild reminders, and (unless already
locked by `/paper-architect`) any advisory recommending `/paper-architect` for
macro-structure or density rebalancing.
