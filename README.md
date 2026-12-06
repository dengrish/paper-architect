# Paper Architect

[![CI](https://github.com/dengrish/paper-architect/actions/workflows/ci.yml/badge.svg)](https://github.com/dengrish/paper-architect/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)

**Multi-agent computational biology manuscript architect** for Antigravity (and Agent Skills–compatible coding agents).

`paper-architect` optimizes **macro-structure, section-by-section presentation, cross-section result placement, figure–text alignment, and statistical density** for computational biology manuscripts targeting *Nature*, *Science*, *Cell*, *Nature Methods*, *Nature Biotechnology*, *Nature Communications*, and *PLOS Computational Biology*—while treating all empirical findings and numbers as **assumed correct** and proving **100% lossless numeric and structural conservation**.

---

## How It Works (5 Phases, 2 Human Gates)

1. **Phase 0 — Discovery, Deterministic Split & Gate 1:** Discovers the manuscript bundle (`draft.md`, `SUPPLEMENTARY*.md`, `REFERENCES*.md`, `FIGURE_SPEC.md`, `COVER_LETTER.md`, local `verify_*.py`, and any sibling `*.template.md`), splits into individually owned section files with **byte-exact SHA-256 round-trip verification** and immutable per-section baselines (`baseline_sections/`), extracts a **Paragraph-Level Reverse Outline** (`MONOLITH >200w`, `1-SENT WALL`, one-off acronym diagnostics), assigns disjoint majority-vote Figure Legend ownership, and initializes a resumable **Material Passport** (`passport.json`).
2. **Phase 1 — Read-Only Diagnosis, Peer Negotiation & Gate 2:** Specialist section agents (`abstract`, `intro`, `results-1..K`, `discussion`, read-only `supp-curator`) diagnose their sections against computational biology rubrics and propose cross-section moves/promotions/demotions. `chief-editor` synthesizes a lean 4-section `MASTER_BLUEPRINT.md` containing:
   - **Active Venue Row, Archetype & Altitude** (injecting only the active journal's caps so workers skip irrelevant journals)
   - **Section Word-Budget Allocation & Subheading Spine** (with exceptions-only Desk-Reject Presentation flags)
   - **Author-Locked Canonical Glossary & Claim-Strength Boundaries**
   - **Structural Actions, Figure Advisories & Transfer Ledger** (`transfer_ledger.json`)
3. **Phase 2 — Phased Restructuring & Integrated `scidedense`:** Executes approved edits in strict narrative dependency waves (`Wave 1A: Results` → `Wave 1B: Abstract / Intro / Discussion` → `Wave 2: Methods / Supplement / References`), pulling cross-section transfers strictly from immutable verbatim excerpts.
4. **Phase 3 — Staged Assembly, Overseer Coherence & Approved Renumbering:** Reassembles into staged `assembled/` files (never touching live files yet), generates `reverse_outline_diff.md`, runs `chief-editor` global coherence, runs optional bijection-verified sequential citation & Supplementary Note renumbering (`renumber_manuscript.py`, auto-skipping Supplements with independent `## References`), and locks staged audit hashes + `verify_shadow/`.
5. **Phase 4 — Independent Audit, Anti-Churn Review & Safe Staged Apply:** A fresh read-only `integrity-auditor` runs **Layer A** deterministic gates (`audit_numbers.py --strict-architect`, `check_integrity.py` including `{{placeholder}}` template conservation, `transfer_ledger.py verify --assembled`, local `verify_*.py`), **Layer B** adversarial mistake audit, and **Layer C** Before → After Anti-Churn & Improvement Review (per-section `IMPROVED` / `NEUTRAL` / `REGRESSED` verdicts with transfer-safe `manifest_ops.py revert-section` rollback and top concrete wins saved to `FINAL_REVIEW.md`). Only after `AUDIT-PASS` does `assemble_manuscript.py --apply-staged --write-revision-diff` atomically apply the exact audited bytes and export a coauthor-friendly **`REVISION_DIFF.md`** with `FINAL_REVIEW.md` and Companion Sync Check embedded.

---

## Core Guarantees

- **Assumed-Correct Findings Contract:** Never critiques statistical validity, reruns analyses, invents missing parameters/citations, or alters empirical numbers, signs, tests, or claim strength. Genuine cross-section numeric conflicts are left untouched and logged as `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`.
- **Zero-Dependency Cross-Platform Python Tooling:** All scripts in `skills/paper-architect/scripts/` use only the Python 3.10+ standard library (shared `_pa_shared.py` for POSIX `fcntl` / Windows `msvcrt` locks, atomic `os.replace()` writes, and BOM/YAML/fence-safe Markdown scanning; `audit_numbers.py` & `check_integrity.py` paired as standalone verification scripts). Tested on Linux, macOS, and Windows.
- **100% Lossless Transfer Ledger & Cut/Reserve Archive:** Every `move`, `demote_to_supp`, `promote_to_main`, `copy_promote`, or Gate-2-approved `cut_to_archive` is tracked by `T-ID` (`SENT` + `RECEIVED`) with exact target-section numeric & `{{placeholder}}` multiplicity verification. Approved cuts or findings held back for peer-review revisions are saved verbatim in a non-submitted `CUT_FINDINGS.md` archive (never auto-cut; excluded from `verify_shadow/`; restorable in later runs via `--archive` / `--old-archive`).
- **Template-Generated Manuscript Support:** Detects sibling `*.template.md` sources and enforces 100% `{{placeholder}}` conservation (zero dropped, typo'd, fabricated, or unclosed tokens).
- **Resumable Multi-Session Runs:** Interrupt and resume large 20–50+ section manuscripts via `passport.py verify-resume` + `passport.py status`, detecting any external edits to live files or `MASTER_BLUEPRINT.md`.

---

## Installation

### Google Antigravity Plugin (Recommended)
Clone directly into your Antigravity plugins directory:

```bash
git clone https://github.com/dengrish/paper-architect.git ~/.gemini/config/plugins/paper-architect
```

Restart or reload plugins in Antigravity, then invoke `/paper-architect` on any Markdown manuscript bundle.

### Standalone Agent Skill (Claude Code / Codex / Cursor / Gemini CLI)
Copy or symlink `skills/paper-architect` into your agent's skills directory (for example `~/.claude/skills/paper-architect` or `~/.codex/skills/paper-architect`). When native `swarm` orchestration is unavailable, `/paper-architect` automatically falls back to its hub-and-spoke subagent protocol (`references/editorial_protocol.md` §4).

---

## Recommended 2-Stage Workflow

1. **`/paper-architect`** — Macro-structure, section presentation, cross-section result transfer, figure–text alignment, and lossless `scidedense` statistical density rebalancing.
2. **Sentence-level phrasing polish** (e.g., `/paper-polish` running `sciwrite` → `humanizer`) — Uses `/paper-architect`'s Final Editorial Report Handoff Block to polish prose rhythm and voice under a strict zero-number-mutation lock.

---

## Repository Structure

```text
paper-architect/
├── plugin.json                                # Antigravity plugin manifest
├── assets/logo.svg                            # Plugin icon
├── .github/workflows/ci.yml                   # Python 3.10–3.12 regression CI
└── skills/paper-architect/
    ├── SKILL.md                               # 5-phase Coordinator runbook
    ├── references/
    │   ├── editorial_protocol.md              # Swarm Turn-1 checklist, barrier table, briefs & fallback
    │   ├── scidedense_rules.md                # Lossless density governance & Hard Invariants
    │   ├── venue_profiles.md                  # Nature/Science/Cell/PLOS caps, 3 archetypes & Altitude check
    │   └── sections/                          # Gold-standard comp-bio rubrics (Mensh & Kording,
    │       ├── abstract.md                    #   Swales CARS, Gopen & Swan, Schimel, Rougier)
    │       ├── introduction.md
    │       ├── results.md
    │       ├── discussion.md
    │       ├── methods.md
    │       ├── supplement.md
    │       ├── references.md
    │       └── tables_backmatter.md
    ├── scripts/                               # Stdlib-only deterministic Python CLI suite
    │   ├── _pa_shared.py                      # Shared locks, atomic I/O & BOM/YAML/fence line scanner
    │   ├── split_manuscript.py                # Fence/YAML/blockquote-safe splitter + Reverse Outline
    │   ├── assemble_manuscript.py             # Staged apply, verify_shadow staging & REVISION_DIFF.md
    │   ├── manifest_ops.py                    # Atomic reorder / add-section / add-source / revert-section
    │   ├── transfer_ledger.py                 # Flock-safe cross-section transfer tracker & verifier
    │   ├── passport.py                        # Resumable checkpoint state & external-tamper guard
    │   ├── renumber_manuscript.py             # Bijection-verified citation & Supplementary Note renumberer
    │   ├── audit_numbers.py                   # Numeric conservation & --strict-architect mutation blocker
    │   └── check_integrity.py                 # Citations, xrefs, markup, tables, {{placeholders}} & hygiene
    └── tests/
        └── test_paper_architect_scripts.py    # 13-suite automated regression test suite
```

---

## Running Tests

```bash
python3 -m unittest discover -s skills/paper-architect/tests -v
```

Requires only Python 3.10+ (and `git` for word-diff output, with automatic `difflib` fallback).

## License

[MIT](LICENSE)
