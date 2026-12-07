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
2. **Surgical body-only edits & archival Supplement protection.** Edit
   `Abstract`, `Introduction`, `Results`, and `Discussion` via surgical
   `edit_file` calls (never full-file `write_file`). Leave `Methods`, `Figure
   Legends` (including inline `![Fig. K](...)` and `**Fig. K | ...**` captions
   embedded inside `## Results`), `Tables`, `References`, and `Supplement(s)`
   untouched unless (a) explicitly requested (e.g., expanding Pass 1 scope to
   non-body sections rewritten by `/paper-architect`) or (b) fixing a logged,
   raw-data-verified `sciwrite` Pass-5 factual/typo bug. Do **not** relocate
   statistics or results between sections or into the Supplement—that belongs to
   `/paper-architect`.
   - **Hard-ban `humanizer` Pass 2 on archival `SUPPLEMENTARY*.md`:** Supplementary
     Notes and Tables are archival references; **never** run Pass 2 (`humanizer`)
     on `SUPPLEMENTARY*.md` (smoothing risks re-binding `*P*`-values or
     provenance across distinct estimators). If explicitly requested at Step 0,
     Pass 1 ONLY may clean Supplement Table titles/footnotes (prose em dashes,
     editorialisms, `>60w` footnote walls) while leaving numeric/data cells,
     columns, and provenance clauses untouched.
3. **Strict zero-number-mutation & template-token lock.** Every numeric token,
   sign, CI, unit, sample size, and *P*-value—plus every `{{placeholder}}` token
   on templated `*.template.md` drafts—must remain unchanged in the final draft
   (verified via `../paper-architect/scripts/audit_numbers.py --strict-no-add`
   and `../paper-architect/scripts/check_integrity.py`). Never cut numbers from
   `Abstract`, `Results`, or `Discussion`, and never re-round significant
   figures. If Pass 1 (`sciwrite` Pass 5) spots a genuine numeric contradiction
   between sections, **never silently auto-patch it**: leave both untouched and
   report `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]` unless the user explicitly
   approves reconciling it against raw source JSON/data (whitelisting approved
   fixes via `--ic-resolutions` + `--numbers-registry`).
4. **Large-file hygiene (`>60 KB`).** Read body sections in chunks; inspect
   Legends, Tables, Methods, References, and Supplements read-only for
   terminology/cross-ref consistency.
5. **Companion discovery & local verifier locks.** Before asking questions, scan
   `<draft_dir>`, any `supplement*`/`si` subfolder, and sibling or parent-level
   `scripts/`/`src/` folders (e.g. `../src/`, `../../src/<study>/`) for:
   - **Supplement(s) (read-only):** `SUPPLEMENTARY*.md`, `SI*.md`, `supplement*.md`, `extended_data*.md` (repeat `--supp`; prose rules apply to `.tex`, scripts target Markdown). **Always exclude non-submitted `CUT_FINDINGS.md` archives from editing and polish checks.**
   - **References, templates & helpers (read-only):** `REFERENCES*.md`, `refs*.md`, `bibliography*.md`, `numbers.json`, `FIGURE_SPEC.md`, `COVER_LETTER.md`, `verify_*.py`, and any sibling/parent `src/**/<stem>.template.md` (if editing a rendered `.md` built from a `.template.md` via `build.py`, warn at Step 0 and ask whether to target the template source instead).
   Read any `verify_*.py` upfront: its hard word/char caps, forbidden-token
   lists, and sequential citation/display-item order locks override Passes 1–2
   (including `sciwrite` Pass 4 Banana Rule). Never weaken hard caps, forbidden
   tokens, or order checks.

## Sequential Procedure

### Step 0 — Pre-Flight Hygiene Check, Scope Confirmation & Baseline Snapshot
Run [check_integrity.py](../paper-architect/scripts/check_integrity.py) before
reading or editing prose (triage `.tex` manually; pass `--max-legend-words <N>`
if a venue profile or `/paper-architect` Handoff Block overrides the `300w`
default):
```bash
python3 "<paper_polish_dir>/../paper-architect/scripts/check_integrity.py" --preflight --show-all \
  --new "<draft_path>" [--supp "<supp_path>" ...] [--refs "<refs_path>"] [--max-legend-words <N>]
```
Present a compact summary of the hygiene metrics (sentence lengths, `>60w`
sentences, cadence stats: `% ≤20w`, `≤14w` count, choppy `≤18w` triplets,
uniform runs, `≥3`-paren sentences, em/spaced-en dashes, mixed UK/US spelling,
regex AI tells, citation / cross-ref / acronym health, and Main legend cap
flags), recommended Pass 1 (`sciwrite`) & Pass 2 (`humanizer`) scopes—including
**`POST_ARCHITECT_RESTORE`** when triggered—and any `verify_*.py` locks.
- **Prior `/paper-architect` Handoff & `POST_ARCHITECT_RESTORE` Mode:** Activate
  **`POST_ARCHITECT_RESTORE`** whenever Pre-Flight flags post-compression
  cadence scars (`mean < 25w` + `pct_short_le20 >= 40%`, `choppy_le18_triplets
  >= 2`, or `uniform_runs >= 2`) **OR** when handed a `/paper-architect` Handoff
  Block. In this mode: suppress the `Structure / density` `/paper-architect`
  re-run advisory; honor the Handoff Block's locked source path (`*.template.md`
  vs. rendered `.md`), `CUT_FINDINGS.md` exclusion, spelling lock, legend cap,
  and `[AUTHOR ADVISORY]` notes; and actively run the Pass 1–2 Main-Body cadence
  restoration checklist rather than treating low `<25w` mean sentence length as
  a timid `SURGICAL` no-op.
- Otherwise, if Pre-Flight triggers `Structure / density`, include a 1-line
  advisory recommending `/paper-architect` first for structural/density
  rebalancing.

Prompt the user to confirm (skip only if they already stated scope and mode
upfront):
- **Direct edit** (default sections: `Abstract`, `Introduction`, `Results`, `Discussion`; note `POST_ARCHITECT_RESTORE`, first polish, or repeat run)
- **Custom section scope** (e.g., `Abstract` + `Discussion`, Body + rewritten `Methods`, or Body + optional Pass-1-only Supplement Table footnote/heading hygiene)
- **Dry-run / report-only** (no file edits)

**Only after edits are approved**, save baseline backup(s) into a **persistent**
private backup directory (`0700`/`0600` on POSIX; survives `/tmp` cleanup and
works identically on Linux, macOS, and Windows) plus a workspace `scratch/`
`<run_tmp>` directory for diffs/hashes (back up every Supplement added to scope,
and back up any companion file before a user-approved Pass-5 fix):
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
tmp_root = Path(os.environ.get("PAPER_POLISH_TMP_DIR") or (Path.cwd() / "scratch" if (Path.cwd() / "scratch").is_dir() else Path(tempfile.gettempdir())))
tmp_root.mkdir(parents=True, exist_ok=True)
run_tmp = Path(tempfile.mkdtemp(prefix="paper_polish.", dir=tmp_root))
print(f"BACKUP_DIR={bk_dir}")
print(f"RUN_TMP={run_tmp}")
PY
```
*(For each edited Supplement/References file, copy `<path>` to `<backup_dir>/baseline_supp_01<suf>` or `baseline_refs<suf>` before editing, preserving its suffix.)*

### Scientific-Register Overrides for Passes 1–2
Apply whenever companion defaults conflict:
- **Scope & headings:** Follow Core Scope #2–#5 (not report-only, not full-file overwrite); never rewrite `#`–`###` headings unless asked (`humanizer` §20; log distorted `###` subheadings as `[AUTHOR ADVISORY]`—never write literal `[AUTHOR ADVISORY...]` strings into manuscript prose). Never insert `sciwrite` `[citation]`/`[main result]` placeholders into a draft.
- **Dashes, punctuation & math/code lock:** Zero prose em dashes (`—`); keep en dashes (`–`) for ranges/intervals/equal compounds, preserve Unicode minus (`−`), forbid spaced parenthetical en dashes (` – `), and never swap dashes for parentheses (`sciwrite` Pass 3, `humanizer` §8). Keep `$...$`, `$$...$$`, `\(...\)`, `\[...\]`, `\begin{equation}` math spans, LaTeX commands/citations (`\cite`, `\ref`, `\eqref`, `\label`, macros), statistical symbols, and backticked identifiers immutable (GFM table `—` N/A cells exempt).
- **Register, voice & structural preservation:** Keep non-causal phrasing (`associated with`, `linked to`, `correlated with`; `humanizer` §14), substantive mechanistic/falsification contrasts (`not X, but Y` / `X rather than Y`; `humanizer` §1), domain-accurate verbs (`functions as`, `represents`, `maintains`; `humanizer` §18), scientific predicate compounds (`humanizer` §10), database cutoff dates & data-availability caveats (`humanizer` §23), and technical/statistical uses of `robust`/`key` or ordinary scientific transitions (`humanizer` §12—strip only stacked filler); formal register (no contractions/asides); never invent details.
  - **Statistical & Retraction Provenance Lock (`humanizer` §25):** Never compress or rewrite clauses naming a statistical test, clustering/variance estimator, control group, denominator, or sensitivity provenance in a way that re-binds a `*P*`-value or estimate to a different test. Still rewrite uncited draft-archaeology tells (`"earlier model gains"`, `"our honest estimate"`) into self-contained methodological comparisons.
  - **Visual-Legend `highlighting` Carve-Out (`humanizer` §15):** Never replace `"highlighting"` (or similar visual-encoding participles) when it refers to an actual plotted visual element (shaded band, colored callout, arrow).
  - **Stress-Position Guard (`humanizer` §13):** When pruning puffery from a closing clause, never flatten a deliberate end-of-sentence payoff into bland filler; keep the verb concrete and the payoff sharp.
  - **Narrowed Closer Shield (`humanizer` §2, §5, §13 & §24):** Keep substantive Results/Discussion paragraph takeaways, scope caveats, negative-control falsifications, grounded Discussion closers, and declarative Results topic sentences echoing subheadings (strip hype/filler only), while rewriting generic brochure closers (`"-ing ... while guiding ..."`) into sharp, evidence-bounded closing sentences.
  - **Editorial Inflation Lock:** Never tighten hedged/subgroup claims into exclusive claims (`"strongest in X"` → `"in X"`), association/variance into causal verbs, inconclusive contrasts/wide CIs into equivalence (`"parity"`, `"matched"`, `"identical"`), shared-reference contrasts into `"independent replications"`, or strip threshold polarity/units.
  - **Override `sciwrite/references/section-guidance.md:57`:** Allow tight 1–2 sentence local mechanistic/SOTA synthesis in *Nature*/*Science* Results and full synthesis inside combined `## Results and Discussion`.
- **Formatting, acronyms & UK/US spelling:** Keep functional bold (`**Figure 1.**`, lead-ins, vectors; `humanizer` §19), existing Abstract acronyms and dual `Abstract` + Main-Text first-use definitions (`sciwrite` overriding `summary-paragraph.md`), and existing heading casing, Markdown `---` section rules, and quotation style (`humanizer` §20–21). Never remove a Body `(ACR)` definition if untouched sections use `ACR` bare. Spelling-lock precedence when fixing mixed UK/US spelling: **`verify_*.py` lock > `/paper-architect` Handoff Block lock > untouched `Methods`, `Figure Legends`, and `Supplement`** so Body never diverges from untouched sections.
- **Number, claim & structure lock:** Enforce Core Scope #3; treat `summary-paragraph.md` move/budget findings and `section-guidance.md` macro-structure gaps as advisory notes (recommending `/paper-architect`); override `humanizer` **Steps 2 & 4** (do not reorder/merge paragraphs or cut sentences if that drops claims or breaks citation/acronym/display-item order).

### Pass 1 — Scientific Clarity & Consistency (`sciwrite`)
1. If the `sciwrite` skill is installed in your skills directory, read its `SKILL.md` (if absent, apply the same six clarity checks directly: clutter, active voice/verb vitality, sentence/paragraph architecture & `>60w` splits, terminology/acronym consistency, numeric/citation consistency, and Abstract move clarity). On a **repeat run** (NOT `POST_ARCHITECT_RESTORE`), cap Pass 1 at `SURGICAL` even if mean sentence length stays `> 36w`. In `SURGICAL` mode, skip `section-guidance.md` and `summary-paragraph.md` unless `Abstract` or section clarity was flagged—still honoring Abstract exemptions (passive voice allowed in background moves 1–2; skip Pass-3 sentence-length/paragraph-structure checks on Abstracts).
2. Apply `sciwrite` Passes 1–5 (plus Pass 6 if loaded) under Core Scope #3 (`SURGICAL`: concrete defects—clutter, buried predicates, passive actors, `>60w` splits, mixed UK/US spelling per precedence above, and cross-doc terminology mismatches—without lateral rewrites).
3. **`POST_ARCHITECT_RESTORE` Checklist (Main Body ONLY — `Abstract`, `Introduction`, `Results`, `Discussion`):** When active, run all six restoration sweeps without mutating any number, sign, test, or claim ceiling:
   - **Re-rhythm staccato sequences:** Merge choppy `≤14w` stubs, `≥3`-sentence `≤18w` triplets, and uniform 4-sentence runs into natural `20–35w` cadence without creating `>45w`/`>60w` walls.
   - **Repair compression scars:** Fix dropped comparators/baselines, dangling participles, broken parallelism, orphaned antecedents, and pronoun-patch word echoes (`"excess. This excess"`).
   - **Audit framing repeats & parallel triads:** Deduplicate repeated framing words/phrases and break mechanical parallel-opener triads across `Abstract`, `Introduction`, and `Discussion`.
   - **Upgrade colloquial compression verbs:** Replace informal tightening verbs (`beat`, `hit`, `held`) with precise scientific verbs (`exceeded`, `reached`, `remained`, `retained`) matching the evidence tier.
   - **Rewrite generic brochure closers:** Replace generic `"-ing ... while guiding ..."` closers with sharp, evidence-bounded closing sentences while keeping grounded takeaways.
   - **Cross-section Pass-5 & subheading audit:** Verify Main-Body subset labels, denominators, and estimator names against `Methods`/`Legends`/`Supplement`, and log distorted `###` subheadings as `[AUTHOR ADVISORY]`.
4. **Optional Supplement Tables Footnote/Heading Hygiene (Pass 1 ONLY, if requested):** Clean titles/footnotes only per Core Scope #2.
5. **Pass-5 factual/numeric discrepancies:** Follow Core Scope #3—log `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]` and **ask the user before modifying any number**, even when raw source JSON exists on disk. If the user explicitly approves reconciling a value from raw JSON, back up any newly touched companion file into `<backup_dir>` first, record the audited `{id, old, new, registry_key}` entry in `<run_tmp>/ic_resolutions.json`, and log each fix explicitly.

### Pass 2 — Natural Voice (`humanizer`)
1. **Scope lock:** Run on **in-scope Main Body sections** (plus any explicitly requested non-archival `Methods` prose). Archival `SUPPLEMENTARY*.md` remains hard-banned (Core Scope #2).
2. Skip on a **repeat run** (NOT `POST_ARCHITECT_RESTORE`) ONLY when `0` sections were newly revised by the author since the prior polish, Pre-Flight shows `0` body em/spaced-en dashes and `0` actionable regex AI tells (excluding legitimately preserved mechanistic contrasts), AND Pass 1 made `0` edits.
3. If the `humanizer` skill is installed in your skills directory, read its `SKILL.md` (if absent, run the same anti-AI-tell sweep directly: remove prose em/spaced-en dashes, empty staging, forced triads, shallow `-ing` phrases, stock hype/filler, uncited draft-archaeology tells, and generic brochure closers) and surgically fix genuine AI tells across in-scope non-archival sections under all Scientific-Register Overrides above: on a **first polish** or **`POST_ARCHITECT_RESTORE`**, scan all in-scope Main Body prose for non-regex structural tells even if regex hits are low; on a **repeat run**, review newly revised sections plus flagged lines and Pass-1-touched paragraphs.

### Pass 3 — Adversarial Integrity, Numeric-Invariance & Anti-Churn Review (Mandatory)

If Passes 1–2 produced **zero file edits** (all files byte-identical to `<backup_dir>/baseline_*`), skip Layer A/B, remove unused `<backup_dir>` and `<run_tmp>`, and report clean convergence.

#### Layer A — Deterministic Script Checks
Snapshot SHA-256 hashes of every edited file (draft, any edited Supplements, and any Pass-5-edited `REFERENCES.md`, using absolute paths) portably via Python, then run Checks 1–2 plus any local `verify_*.py` (for `.tex` drafts, skip Markdown-only `check_integrity.py` and run `audit_numbers.py --strict-no-add`—ignoring its `body_words` on `.tex`—plus manual `\cite{}`/`\ref{}`/delimiter checks):
```bash
python3 -c 'import hashlib,pathlib,sys; print("\n".join(f"{hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()}  {p}" for p in sys.argv[1:]))' \
  "<draft_abs>" [edited "<supp_abs>" ...] [edited "<refs_abs>"] > "<run_tmp>/layer_a.sha256"

# 1. Strict zero-number-mutation lock (NEVER pass --supp here! Repeat for each modified Supplement!
#    Pass --ic-resolutions + --numbers-registry ONLY for user-approved raw-JSON Pass-5 fixes.)
python3 "<paper_polish_dir>/../paper-architect/scripts/audit_numbers.py" --show-all --strict-no-add \
  --old "<backup_dir>/baseline_draft<suf>" --new "<draft_abs>" \
  [--ic-resolutions "<run_tmp>/ic_resolutions.json" --numbers-registry "<numbers_json>"]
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
  [--old-refs "<backup_dir>/baseline_refs<suf>"] [--refs "<refs_abs>"] \
  [--max-legend-words <N>]
```
- **Check 1 gate:** Must exit `0` (`0` `unaccounted`, `0` unwhitelisted `added_or_mutated`, `0` unwhitelisted `sigfig_changes`, `0` unverified `partial_count_drops`); a non-zero exit is allowed **only** when every differing token is Layer-B-verified as a benign unit-spacing (`10kb` → `10 kb`) or redundant same-paragraph repeat merge with zero lost claim or context.
- **Check 2 boundary:** Must exit `0` (`0` `BLOCKER`s—including draft `partial_dropped_tokens` when `--old-supp` is omitted—except an explicitly user-approved, raw-data-verified, Layer-B-confirmed Pass-5 citation/cross-ref typo fix); adjudicate all `WARNING`s (including any `[AUTHOR ADVISORY]` prose leaks, emphasis, acronyms, order, spelling, AI tells, dashes, `>60w`, and `--old-supp` `partial_dropped_tokens`—treating `draft_zeroed=True` as a `BLOCKER`) in Layer B while leaving `PRE-EXISTING BASELINE ISSUES` undisturbed.
- **Local `verify_*.py` on templated drafts:** If editing a `*.template.md` source while `verify_*.py` expects rendered `.md`, confirm `build.py` supports an isolated output path inside `"<run_tmp>"` before running it (never overwrite the live rendered `.md` mid-audit; if `build.py` writes in-place, log rendered-only checks as post-polish verification and remind the user to rebuild after polishing).

#### Layer B — Fresh-Context Adversarial Diff Review
Invoke a **fresh read-only subagent** (e.g. `research`; fallback: inline diff audit):
- Generate a **compact word-level diff** for `<draft_abs>` (and each edited Supplement/References file, e.g. `supp_01.diff`, `refs.diff`) using the shared `check_integrity.py --word-diff` helper (no raw `git diff -U2 --word-diff=plain` bloat):
```bash
python3 "<paper_polish_dir>/../paper-architect/scripts/check_integrity.py" --word-diff \
  --old "<backup_dir>/baseline_draft<suf>" --new "<draft_abs>" > "<run_tmp>/draft.diff"
```
- Always supply the workspace paths to draft, Supplement(s), refs, and provenance files alongside the word-diff(s), verbatim Layer A outputs, and `verify_*.py` output (inline directly whenever `<= 40 KB`, else point to `<run_tmp>/{draft.diff,supp_*.diff,refs.diff,layer_a.txt,verifier.txt}` inside workspace `scratch/` so sandboxed read-only subagents can open them cleanly).

Audit every changed sentence/paragraph on 6 points:
1. **Claim strength & anti-inflation:** No silent strengthening, weakening, dropped scope/caveats, hedged→exclusive or association→causal upgrades, inconclusive→equivalence (`parity`/`matched`/`identical`) edits, or dropped threshold polarity/units.
2. **Number, sign, provenance & math/code binding:** Values, CIs, complements, thresholds, signs, units, bare *P*-values, statistical test/estimator/retraction provenance clauses (`humanizer` §25 lock), `$...$`/`$$...$$` math spans, and backticked identifiers stay identical and bound to exact cohorts/estimands/comparators.
3. **Controls & qualifiers:** Core negative controls, `NS` flags, exclusions, limitations, and protocol tags stay intact.
4. **Citation, cross-ref, visual-cue & panel anchors:** Every baseline citation, Supplement pointer, inline figure link/caption, literal visual-legend cue (`"highlighting"` for actual plotted bands/callouts), and baseline-cited panel letter defined in untouched Legends retains its coherent Main-Text anchor and order.
5. **Terminology & Layer A warnings:** Adjudicate flagged emphasis `*`/`**`, acronyms, order, mixed spelling (per precedence lock), literal `[AUTHOR ADVISORY]` prose leaks, and AI tells; zero domain distortion.
6. **Cross-pass regressions, cadence & anti-churn:** No prose em dashes, spaced en dashes (` – `), AI staging, paren inflation, awkward seams, `>60w` sentences, gratuitous lateral rewrites, Stress-Position flattening, deleted grounded Discussion closers, archival `SUPPLEMENTARY*.md` Pass-2 touches, or localized style drift.

Require a `PASS`/`FAIL` verdict (`PASS` = `0 BLOCKER` and `0 MAJOR`; `FAIL` = `≥1 BLOCKER` or `MAJOR`) tagging **`BLOCKER`** (factual, numeric, sign, entity, claim-strength, statistical-provenance, citation/ref, math/code, archival-Supplement Pass-2, or dropped-control error), **`MAJOR`** (lost acronym, broken `*`/`**`, mixed spelling, term distortion, churn, or skill regression), or **`MINOR`**.

#### Fix, Revert & Re-Verify (Max 2 Iterations)
Before patching, verify hashes across all edited files portably (`python3 -c 'import hashlib,pathlib,sys; ok=all(hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()==h for h,p in (ln.split("  ",1) for ln in pathlib.Path(sys.argv[1]).read_text().splitlines() if ln.strip())); sys.exit(0 if ok else 1)' "<run_tmp>/layer_a.sha256"`; stop if any file changed externally). Fix every `BLOCKER`/`MAJOR` (using sentence-level reverts for churn), re-run Layer A (refreshing `layer_a.sha256`, diffs, `layer_a.txt`, and `verifier.txt`), and invoke a fresh read-only Layer B subagent (max **2 iterations**). If Iteration 2 still returns `FAIL`, revert the remaining failing hunks (or halt and escalate to the user with exact diagnostics while keeping `<run_tmp>` and `<backup_dir>` intact). Draft the Final Report **before** scratch cleanup; remove `<run_tmp>` **only** when Layer A, Layer B, and local verifiers are green, and **never delete `<backup_dir>`** when files were edited.

## Final Report Format

One table comparing **Baseline -> Final**: chosen section scope and Pre-Flight
pass scopes (`sciwrite` / `humanizer` / `POST_ARCHITECT_RESTORE`), body/full
words, mean & max sentence length (`>60w` count, `% ≤20w`, choppy `≤18w`
triplets, uniform runs), em/spaced-en dashes, AI tells, unique numeric tokens
(invariant unless user-approved Pass-5 fix), Layer A/B verdicts (fixes, reverts,
Pass-5 fixes), persistent `<backup_dir>` path + exact restore command(s) for
every modified file, all `[AUTHOR ADVISORY]` and `[AUTHOR ADVISORY: INTERNAL
CONTRADICTION]` items, any post-polish `build.py` rebuild reminders, and (unless
locked by `/paper-architect`) any advisory recommending `/paper-architect` for
macro-structure or density rebalancing.
