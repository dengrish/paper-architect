#!/usr/bin/env python3
"""Comprehensive regression test suite for `paper-architect` and revised `paper-polish`."""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

PA_REPO_ROOT = Path(__file__).resolve().parents[3]
PA_SKILL_DIR = Path(__file__).resolve().parents[1]
PA_SCRIPTS = PA_SKILL_DIR / "scripts"
PA_REFS = PA_SKILL_DIR / "references"
PP_SKILL_DIR = PA_REPO_ROOT / "skills" / "paper-polish"

if str(PA_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(PA_SCRIPTS))

_CLI_MOD_CACHE: dict[str, object] = {}


def run_subproc(script: Path, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    """Invoke a CLI script in an isolated child Python process."""
    use_env = dict(os.environ) if env is None else dict(env)
    if env is None:
        use_env["PYTHONUTF8"] = "1"
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=use_env,
        check=False,
    )


def run_py(script: Path, *args: str) -> subprocess.CompletedProcess:
    """Fast in-process CLI runner calling `<script>.main()` with captured stdout/stderr (use `run_subproc` for process-isolation tests)."""
    if script.resolve().parent != PA_SCRIPTS.resolve():
        return run_subproc(script, *args)
    mod_name = script.stem
    mod = _CLI_MOD_CACHE.get(mod_name)
    if mod is None:
        mod = importlib.import_module(mod_name)
        _CLI_MOD_CACHE[mod_name] = mod
    out_buf = io.StringIO()
    err_buf = io.StringIO()
    old_argv = sys.argv
    sys.argv = [str(script), *args]
    try:
        with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
            try:
                rc = mod.main()
                rc_int = 0 if rc is None else int(rc)
            except SystemExit as exc:
                if isinstance(exc.code, int):
                    rc_int = exc.code
                elif exc.code is None:
                    rc_int = 0
                else:
                    err_buf.write(str(exc.code) + "\n")
                    rc_int = 1
    finally:
        sys.argv = old_argv
    return subprocess.CompletedProcess(
        args=[str(script), *args],
        returncode=rc_int,
        stdout=out_buf.getvalue(),
        stderr=err_buf.getvalue(),
    )


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


SYNTHETIC_DRAFT = """---
title: Synthetic Computational Biology Study
tags: [2, 1]
---

# Phage receptor architecture governs host range

## Abstract

Bacteriophages shape microbial ecosystems across biomes [1]. Here we show that receptor-binding protein (RBP) folding predicts host family with 84.2% accuracy across 12,400 genomes (Fig. 1a) [2].

## Introduction

Phage–host interactions remain difficult to predict from sequence alone [1, 3]. However, structural determinants across taxonomic scales remain unresolved.

<!--
## Commented Out Heading That Must Not Split
-->

## Results

### Structural embeddings outperform sequence homology

Across 12,400 phage genomes, protein language model (PLM) embeddings achieved 84.2% accuracy (95% CI [82.1%, 86.3%], *P* = 1.4 × 10⁻¹², *n* = 1,240; replicate B: 83.7%, *P* = 2.1 × 10⁻¹¹; replicate C: 82.9%, *P* = 4.8 × 10⁻¹⁰; sensitivity threshold 0.0089; Fig. 1a, b; Extended Data Fig. 1; Supplementary Note 1) [2, 4–5].

```python
## Fake heading inside fenced code block
# Must not trigger split [9]
x = [1, 2]
```

### Receptor-binding swaps explain cross-genus jumps

Chimaeric tail swaps accounted for 61.5% of recent host jumps (18 of 29 clades, *P* = 0.0031, Fig. 2a; Supplementary Note 2) [6].

## Discussion

Our results establish structural receptor modularity as a primary axis of phage host range [1, 6].

### Limitations

Sampling remains biased toward *Pseudomonadota* isolates.

## Methods

### Viral genome curation

We filtered 12,400 genomes at >=90% completeness [1].

### Protein language model evaluation

We evaluated frozen embeddings using 5-fold cluster cross-validation (`alpha = 0.01`, interval `[0.05, 0.10]`, ``foo `bar` [2]``) and scored $x[2] + y[1]$ with $$A[2, 1] = 0$$ [2]. Median latency across cohorts 15.0 ms [12, 18].

## Data availability

Data are deposited in [Zenodo][2] (see [archive](https://example.org/data/1)).

[2]: https://zenodo.org/record/12345

## Main Figure Legends

**Fig. 1 | Structural embeddings outperform homology.** **a**, Cross-family accuracy across 12,400 genomes. **b**, Replicate consistency.

**Fig. 2 | Receptor-binding swaps across jumps.** **a**, Tail chimaerism across 29 clades.

## Extended Data Figure Legends

**Extended Data Fig. 1 | Quality control and provenance.** **a**, Genome completeness distribution.
"""

SYNTHETIC_SUPP = """# Supplementary Information

## Supplementary Table 1 | Cohort summary

| Cohort | Genomes | Accuracy (%) |
|---|---:|---:|
| Discovery | 12,400 | 84.2% |
| Held-out | 1,240 | 83.7% |
| External | 500 | 91.5% |

## Supplementary Note 1 | Replicate sensitivity analyses

Initial sensitivity analyses confirmed stable performance across thresholds (threshold 0.00891) [2].

## Supplementary Note 2 | Tail chimaerism clade catalog

Detailed breakdown of all 29 host-jump clades [6].

## Supplementary Note 3 | Unmentioned archival verification

Additional unmentioned control record.
"""

SYNTHETIC_REFS = """# References

1. Alpha, A. Ecosystem roles of bacteriophages. Nature 600, 1–10 (2024).
2. Beta, B. Protein language models for viral genomics. Nat. Methods 21, 11–20 (2024).
3. Gamma, G. Sequence homology limits in viromics. PLOS Comput. Biol. 20, e101 (2024).
4. Delta, D. Statistical calibration of genomic classifiers. Bioinformatics 40, 100 (2024).
5. Epsilon, E. Cross-validation under phylogenetic structure. Genome Biol. 25, 50 (2024).
6. Zeta, Z. Tail fibre recombination in bacteriophages. Cell 187, 200–215 (2024).
7. Eta, E. Uncited reference entry preserved cleanly. Science 380, 10 (2023).
"""

SYNTHETIC_FIGSPEC = """# Figure Specification

## Visual Standards
Use Okabe–Ito palettes.

### Fig. 1 | Structural embeddings outperform homology (panels a–b)
- **1a**: Accuracy bars across 12,400 genomes.
- **1b**: Replicate scatter.

### Fig. 2 | Receptor-binding swaps across jumps (panel a)
- **2a**: Clade fraction bar chart.

---

## Extended Data Figures

- **ED Fig. 1 | Quality control:** Completeness histogram.
"""


class _BasePaperArchitectTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="pa_hard_test_"))
        self._orig_backup_env = os.environ.get("PAPER_ARCHITECT_BACKUP_DIR")
        os.environ["PAPER_ARCHITECT_BACKUP_DIR"] = str(self.tmp / "pa_backups")

    def tearDown(self) -> None:
        if self._orig_backup_env is None:
            os.environ.pop("PAPER_ARCHITECT_BACKUP_DIR", None)
        else:
            os.environ["PAPER_ARCHITECT_BACKUP_DIR"] = self._orig_backup_env
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_synthetic_bundle(self, crlf: bool = False) -> dict[str, Path]:
        bdir = self.tmp / ("bundle_crlf" if crlf else "bundle")
        bdir.mkdir(exist_ok=True)
        eol_fn = (lambda s: s.replace("\n", "\r\n")) if crlf else (lambda s: s)
        paths = {
            "draft": bdir / "draft.md",
            "supp": bdir / "SUPPLEMENTARY.md",
            "refs": bdir / "REFERENCES.md",
            "figspec": bdir / "FIGURE_SPEC.md",
        }
        paths["draft"].write_bytes(eol_fn(SYNTHETIC_DRAFT).encode("utf-8"))
        paths["supp"].write_bytes(eol_fn(SYNTHETIC_SUPP).encode("utf-8"))
        paths["refs"].write_bytes(eol_fn(SYNTHETIC_REFS).encode("utf-8"))
        paths["figspec"].write_bytes(eol_fn(SYNTHETIC_FIGSPEC).encode("utf-8"))
        return paths

    def load_manifest(self, run_dir: Path) -> dict:
        return json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))

    def load_passport(self, run_dir: Path) -> dict:
        return json.loads((run_dir / "passport.json").read_text(encoding="utf-8"))

    def load_ledger(self, run_dir: Path) -> dict:
        return json.loads((run_dir / "transfer_ledger.json").read_text(encoding="utf-8"))

    def section_rec(self, run_dir: Path, sec_id: str) -> dict:
        return next(s for s in self.load_manifest(run_dir)["sections"] if s["id"] == sec_id)

    def section_path(self, run_dir: Path, sec_id: str) -> Path:
        return run_dir / self.section_rec(run_dir, sec_id)["file"]

    @staticmethod
    def _make_legend(lead: str, total_words: int) -> str:
        body_n = max(1, total_words - len(lead.split()))
        toks = [
            ("Tok" if (i - 1) % 15 == 0 else "tok") + str(i) + ("." if (i % 15 == 0 or i == body_n) else "")
            for i in range(1, body_n + 1)
        ]
        return f"{lead} {' '.join(toks)}\n"

    def run_ok(self, script: Path, *args: str) -> subprocess.CompletedProcess:
        res = run_py(script, *args)
        self.assertEqual(res.returncode, 0, msg=f"{script.name} {' '.join(args)} failed:\n{res.stdout}\n{res.stderr}")
        return res

    def run_json(
        self,
        script: Path,
        *args: str,
        fail: bool = False,
        expect_rc: int | None = None,
        msg: str | None = None,
    ) -> dict:
        if fail or expect_rc is not None:
            res = self.run_fail(script, *args, expect_rc=expect_rc, msg=msg)
        else:
            res = self.run_ok(script, *args)
        return json.loads(res.stdout)

    def run_fail(
        self,
        script: Path,
        *args: str,
        expect_in: str | tuple[str, ...] | None = None,
        expect_rc: int | None = None,
        msg: str | None = None,
    ) -> subprocess.CompletedProcess:
        res = run_py(script, *args)
        if expect_rc is not None:
            self.assertEqual(
                res.returncode,
                expect_rc,
                msg=msg or f"{script.name} {' '.join(args)} expected rc={expect_rc}, got {res.returncode}:\n{res.stdout}\n{res.stderr}",
            )
        else:
            self.assertNotEqual(
                res.returncode,
                0,
                msg=msg or f"{script.name} {' '.join(args)} unexpectedly succeeded:\n{res.stdout}\n{res.stderr}",
            )
        if expect_in is not None:
            combined = res.stdout + "\n" + res.stderr
            needles = (expect_in,) if isinstance(expect_in, str) else expect_in
            self.assertTrue(
                any(n in combined for n in needles),
                msg=f"Expected one of {needles!r} in output of {script.name} {' '.join(args)}; got:\n{combined}",
            )
        return res


class TestPackagingAndDocs(_BasePaperArchitectTest):
    # 1. Packaging, rubrics, links, standalone isolation & script zero-drift
    def test_packaging_rubrics_and_script_sync(self) -> None:
        expected_refs = [
            "editorial_protocol.md",
            "scidedense_rules.md",
            "venue_profiles.md",
            "sections/abstract.md",
            "sections/introduction.md",
            "sections/results.md",
            "sections/discussion.md",
            "sections/figure_legends.md",
            "sections/methods.md",
            "sections/supplement.md",
            "sections/references.md",
            "sections/tables_backmatter.md",
        ]
        for rel in expected_refs:
            p = PA_REFS / rel
            self.assertTrue(p.is_file() and p.stat().st_size > 400, msg=f"Missing/empty reference: {p}")

        # Validate plugin.json schema, semver version, LICENSE, logo.svg, and frontmatter name parity
        plugin_meta = json.loads((PA_REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))
        self.assertIn("$schema", plugin_meta)
        self.assertRegex(plugin_meta["version"], r"^\d+\.\d+\.\d+$")
        self.assertEqual(plugin_meta["name"], "paper-architect")
        self.assertTrue((PA_REPO_ROOT / plugin_meta["logo"]).is_file())
        self.assertTrue((PA_REPO_ROOT / "LICENSE").is_file())
        skill_txt = (PA_SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(skill_txt.startswith("---\n"), msg="paper-architect/SKILL.md must open with YAML frontmatter delimiter")
        fm_end = skill_txt.find("\n---", 4)
        self.assertGreater(fm_end, 4, msg="paper-architect/SKILL.md YAML frontmatter is unclosed")
        fm_block = skill_txt[4:fm_end]
        self.assertRegex(fm_block, r"(?m)^name:\s*paper-architect\s*$")
        self.assertRegex(fm_block, r"(?m)^description:\s*\S+")

        # Validate bundled paper-polish skill frontmatter, shared script wiring, and zero duplicate scripts/
        pp_skill_path = PP_SKILL_DIR / "SKILL.md"
        self.assertTrue(pp_skill_path.is_file(), msg=f"Missing bundled paper-polish skill: {pp_skill_path}")
        self.assertFalse((PP_SKILL_DIR / "scripts").exists(), msg="paper-polish must use shared ../paper-architect/scripts/ without duplicating scripts/")
        pp_skill_txt = pp_skill_path.read_text(encoding="utf-8")
        self.assertTrue(pp_skill_txt.startswith("---\n"), msg="paper-polish/SKILL.md must open with YAML frontmatter delimiter")
        pp_fm_end = pp_skill_txt.find("\n---", 4)
        self.assertGreater(pp_fm_end, 4, msg="paper-polish/SKILL.md YAML frontmatter is unclosed")
        pp_fm_block = pp_skill_txt[4:pp_fm_end]
        self.assertRegex(pp_fm_block, r"(?m)^name:\s*paper-polish\s*$")
        self.assertRegex(pp_fm_block, r"(?m)^description:\s*\S+")

        # Every relative markdown link across README.md, both SKILL.md files, and references/**/*.md must resolve on disk
        all_md_files = [PA_REPO_ROOT / "README.md", PA_SKILL_DIR / "SKILL.md", pp_skill_path, *sorted(PA_REFS.rglob("*.md"))]
        for md_p in all_md_files:
            raw_md = md_p.read_text(encoding="utf-8")
            # Strip fenced code blocks and inline code so placeholder examples (`![Fig. K](...)`) aren't checked
            no_code = re.sub(r"```[\s\S]*?```", "", raw_md)
            no_code = re.sub(r"`[^`\n]+`", "", no_code)
            for m in re.finditer(r"\]\(([^)#\s]+)(?:#[^)\s]*)?\)", no_code):
                href = m.group(1)
                if href.startswith(("http://", "https://", "mailto:", "file://")) or href == "...":
                    continue
                resolved = (md_p.parent / href).resolve()
                self.assertTrue(resolved.exists(), msg=f"Broken relative link in {md_p}: {href}")

        # Privacy hygiene scan across docs, scripts, tests, plugin.json, and CI workflow
        priv_path_re = re.compile(
            r"(?:/home/|/Users/|/mnt/disks/|C:\\Users\\|/jupyter/|gs://|s3://)",  # privacy-scan-allow
            re.IGNORECASE,
        )
        home_user = Path.home().name
        generic_users = {
            "runner", "ubuntu", "vscode", "codespace", "actions", "admin",
            "default", "docker", "github", "python", "jupyter", "root", "user",
        }
        user_leak_re = (
            re.compile(rf"(?:[/\\~@]{re.escape(home_user)}(?:[/\\]|$|\b))", re.IGNORECASE)
            if len(home_user) >= 6 and home_user.lower() not in generic_users
            else None
        )
        privacy_targets = [
            *all_md_files,
            *sorted(PA_SCRIPTS.glob("*.py")),
            *sorted((PA_SKILL_DIR / "tests").glob("*.py")),
            PA_REPO_ROOT / "plugin.json",
            PA_REPO_ROOT / ".github" / "workflows" / "ci.yml",
        ]
        for scan_p in privacy_targets:
            if not scan_p.is_file():
                continue
            for lno, ln in enumerate(scan_p.read_text(encoding="utf-8").splitlines(), 1):
                if "# privacy-scan-allow" in ln:
                    continue
                self.assertNotRegex(ln, priv_path_re, msg=f"Private path/bucket leaked in {scan_p}:{lno}")
                if user_leak_re is not None and "github.com/" not in ln.lower():
                    self.assertNotRegex(ln, user_leak_re, msg=f"Local username path leaked in {scan_p}:{lno}")

        # Standalone isolation & CLI --help checks via real OS subprocesses (deduplicated & concurrent)
        iso_dir = self.tmp / "standalone_iso"
        iso_dir.mkdir()
        for name in ("audit_numbers.py", "check_integrity.py"):
            shutil.copy2(PA_SCRIPTS / name, iso_dir / name)
        iso_old = iso_dir / "old.md"
        iso_new = iso_dir / "new.md"
        iso_sec = iso_dir / "sec.md"
        iso_sample = "# T\n\n## Results\n\nAccuracy reached 84.2% (n = 120) [1].\n\n## References\n\n1. Alpha (2024).\n"
        iso_old.write_text(iso_sample, encoding="utf-8")
        iso_new.write_text(iso_sample.replace("reached", "was"), encoding="utf-8")
        iso_sec.write_text("**Fig. 1 | Overview.** " + ("word " * 310) + "Done.\n", encoding="utf-8")
        subproc_jobs: list[tuple[str, Path, tuple[str, ...]]] = [
            ("Standalone audit_numbers.py --help", iso_dir / "audit_numbers.py", ("--help",)),
            ("Standalone check_integrity.py --help", iso_dir / "check_integrity.py", ("--help",)),
            ("Standalone audit_numbers.py run", iso_dir / "audit_numbers.py", ("--old", str(iso_old), "--new", str(iso_new))),
            ("Standalone check_integrity.py run", iso_dir / "check_integrity.py", ("--old", str(iso_old), "--new", str(iso_new))),
            ("Standalone audit_numbers.py --show-all --strict-no-add", iso_dir / "audit_numbers.py", ("--show-all", "--strict-no-add", "--old", str(iso_old), "--new", str(iso_new))),
            ("Standalone check_integrity.py --preflight", iso_dir / "check_integrity.py", ("--preflight", "--show-all", "--new", str(iso_old))),
            ("Standalone check_integrity.py --hard-only", iso_dir / "check_integrity.py", ("--hard-only", "--max-main-words", "500", "--max-abstract-words", "250", "--old", str(iso_old), "--new", str(iso_new))),
            ("Standalone check_integrity.py --section-check", iso_dir / "check_integrity.py", ("--section-check", "--max-legend-words", "350", "--new", str(iso_sec))),
            ("Standalone check_integrity.py --word-diff", iso_dir / "check_integrity.py", ("--word-diff", "--old", str(iso_old), "--new", str(iso_new))),
            *(
                (f"CLI --help for {cli_name}", PA_SCRIPTS / cli_name, ("--help",))
                for cli_name in (
                    "split_manuscript.py", "assemble_manuscript.py", "manifest_ops.py",
                    "transfer_ledger.py", "defect_register.py", "passport.py", "renumber_manuscript.py",
                )
            ),
        ]
        with ThreadPoolExecutor(max_workers=min(8, len(subproc_jobs))) as pool:
            futs = [(label, pool.submit(run_subproc, script, *args)) for label, script, args in subproc_jobs]
            for label, fut in futs:
                res = fut.result()
                self.assertEqual(res.returncode, 0, msg=f"{label} failed:\n{res.stdout}\n{res.stderr}")

        # New scripts & streamlined rubric wiring checks
        self.assertTrue((PA_SCRIPTS / "_pa_shared.py").is_file())
        self.assertTrue((PA_SCRIPTS / "defect_register.py").is_file())
        self.assertTrue((PA_SCRIPTS / "passport.py").is_file())
        vp_txt = (PA_REFS / "venue_profiles.md").read_text(encoding="utf-8")
        ep_txt = (PA_REFS / "editorial_protocol.md").read_text(encoding="utf-8")
        self.assertIn("Altitude Calibration & Anti-Defensive Writing Check", vp_txt)
        self.assertIn("Author-Locked Canonical Glossary", ep_txt)
        self.assertIn("Word-Budget Allocation", ep_txt)
        self.assertIn("Desk-Reject Presentation", ep_txt)
        self.assertIn("reverse_outline_diff.md", skill_txt)
        self.assertIn("--write-revision-diff", skill_txt)
        self.assertIn("passport.py", skill_txt)
        self.assertIn("revert-section", skill_txt)
        self.assertIn("--restore-backup", skill_txt)
        self.assertIn("FINAL_REVIEW.md", skill_txt)
        self.assertIn("Layer C", ep_txt)
        self.assertIn("REGRESSED", ep_txt)
        self.assertIn("--allow-new-target", ep_txt)
        # No stale Phase 1A labels anywhere in docs/rubrics
        for md_p in list(PA_REFS.rglob("*.md")) + [PA_SKILL_DIR / "SKILL.md"]:
            self.assertNotIn("Phase 1A", md_p.read_text(encoding="utf-8"), msg=f"Stale Phase 1A label in {md_p}")
        res_txt = (PA_REFS / "sections/results.md").read_text(encoding="utf-8")
        self.assertIn("Gopen & Swan", res_txt)
        self.assertIn("Schimel", res_txt)
        self.assertIn("detected_template_source", skill_txt)
        # Bundled paper-polish skill invariants (always verified locally and in CI)
        self.assertIn("{{placeholder}}", pp_skill_txt)
        self.assertIn("--old-supp", pp_skill_txt)
        self.assertIn("--strict-no-add", pp_skill_txt)
        self.assertIn("BACKUP_DIR=", pp_skill_txt)
        self.assertIn("PAPER_POLISH_BACKUP_DIR", pp_skill_txt)
        self.assertIn("CUT_FINDINGS.md", pp_skill_txt)
        self.assertIn("--ic-resolutions", pp_skill_txt)
        self.assertIn("--max-legend-words", pp_skill_txt)
        self.assertIn("--word-diff", pp_skill_txt)
        self.assertIn("../paper-architect/scripts/check_integrity.py", pp_skill_txt)
        self.assertIn("../paper-architect/scripts/audit_numbers.py", pp_skill_txt)
        self.assertTrue((PP_SKILL_DIR / "../paper-architect/scripts/audit_numbers.py").resolve().is_file())
        self.assertTrue((PP_SKILL_DIR / "../paper-architect/scripts/check_integrity.py").resolve().is_file())
        self.assertNotIn("<paper_polish_dir>/scripts/", pp_skill_txt)
        for md_p in all_md_files:
            self.assertNotIn("~/.gemini/config/skills/paper-polish", md_p.read_text(encoding="utf-8"), msg=f"Stale paper-polish path in {md_p}")
        # Feature & workflow doc wiring checks
        self.assertIn("phase3_word_diff.md", skill_txt)
        self.assertIn("POST_ARCHITECT_RESTORE", skill_txt)
        self.assertIn("POST_ARCHITECT_RESTORE", pp_skill_txt)
        self.assertIn("--figure-spec", skill_txt)
        self.assertIn("--ic-resolutions", skill_txt)
        self.assertIn("--numbers-registry", skill_txt)
        self.assertIn("--shadow-subdir", skill_txt)
        self.assertIn("--sync-companion-titles", skill_txt)
        self.assertIn("--lock-backmatter", skill_txt)
        self.assertIn("set-editable", skill_txt)
        self.assertIn("legend-harmonizer", ep_txt)
        # Canonical structural restructuring CLI/doc sync checks (SKILL.md, editorial_protocol.md, README.md)
        readme_txt = (PA_REPO_ROOT / "README.md").read_text(encoding="utf-8")
        for tok in (
            "merge-sections", "split-section", "demote-paragraph", "execute-demotion",
            "--restructure-mode", "--figure-renumber-policy", "--repoint-transfers",
            "--keep-subheadings", "--after-paragraph", "--at-pattern", "--heading-level",
            "merged_from", "split_from",
        ):
            self.assertIn(tok, skill_txt, msg=f"Missing structural token {tok!r} in SKILL.md")
            self.assertIn(tok, ep_txt, msg=f"Missing structural token {tok!r} in editorial_protocol.md")
        for tok in (
            "merge-sections", "split-section", "demote-paragraph", "execute-demotion",
            "--restructure-mode", "--figure-renumber-policy", "merged_from", "split_from",
        ):
            self.assertIn(tok, readme_txt, msg=f"Missing structural token {tok!r} in README.md")
        self.assertIn("Paragraph-Level Story Triage", ep_txt)
        self.assertIn("Two-Option Gate 2", ep_txt)
        self.assertIn("DEMOTE_TO_SUPP", res_txt)

        # Inspect live argparse parsers across all 9 CLI scripts: check all 27 subcommands --help & doc flag drift
        class _CapturedParser(Exception):
            def __init__(self, parser: argparse.ArgumentParser) -> None:
                self.parser = parser

        def _introspect_parser(script_name: str) -> tuple[set[str], set[str], dict[str, set[str]]]:
            mod = _CLI_MOD_CACHE.get(script_name[:-3]) or importlib.import_module(script_name[:-3])
            _CLI_MOD_CACHE[script_name[:-3]] = mod

            def _grab(self_ap: argparse.ArgumentParser, *_a: object, **_kw: object) -> None:
                raise _CapturedParser(self_ap)

            captured_ap: argparse.ArgumentParser | None = None
            with patch.object(argparse.ArgumentParser, "parse_args", _grab):
                try:
                    mod.main()
                except _CapturedParser as exc:
                    captured_ap = exc.parser
            self.assertIsNotNone(captured_ap, msg=f"Failed to capture ArgumentParser from {script_name}")
            assert captured_ap is not None
            sub_map: dict[str, set[str]] = {}

            def _collect(ap_obj: argparse.ArgumentParser) -> set[str]:
                opts: set[str] = set()
                for act in ap_obj._actions:
                    for opt in act.option_strings:
                        if opt.startswith("--"):
                            opts.add(opt)
                    if isinstance(act, argparse._SubParsersAction):
                        for s_name, s_parser in act.choices.items():
                            sub_map[s_name] = _collect(s_parser)
                return opts

            top_opts = _collect(captured_ap)
            all_opts = set(top_opts)
            for s_opts in sub_map.values():
                all_opts |= s_opts
            return top_opts, all_opts, sub_map

        all_cli_names = (
            "split_manuscript.py", "assemble_manuscript.py", "manifest_ops.py",
            "transfer_ledger.py", "defect_register.py", "passport.py",
            "renumber_manuscript.py", "audit_numbers.py", "check_integrity.py",
        )
        parser_specs = {name: _introspect_parser(name) for name in all_cli_names}

        expected_subcommands: dict[str, tuple[str, ...]] = {
            "manifest_ops.py": (
                "reorder", "add-section", "add-source", "set-editable",
                "revert-section", "merge-sections", "split-section",
            ),
            "transfer_ledger.py": (
                "init", "propose", "decide", "mark", "verify",
                "settle-unchanged", "render", "demote-paragraph", "execute-demotion",
            ),
            "defect_register.py": (
                "init", "add", "decide", "render", "check-scope", "verify",
            ),
            "passport.py": (
                "init", "status", "verify-resume", "set-phase", "mark-section",
            ),
        }
        for cli_name, expected_subs in expected_subcommands.items():
            discovered = set(parser_specs[cli_name][2].keys())
            self.assertEqual(discovered, set(expected_subs), msg=f"Subcommand mismatch in {cli_name}")
            for subcmd in expected_subs:
                self.run_ok(PA_SCRIPTS / cli_name, subcmd, "--help")

        # Dynamic doc-flag drift check: every `--flag` cited with a script name in docs must exist in its argparse spec
        script_re = re.compile(r"\b(" + "|".join(re.escape(k) for k in all_cli_names) + r")\b")
        bare_cmd_re = re.compile(r"^\s*(?:python3?\s+)?[\"']?(?:\S+/)?(?:" + "|".join(re.escape(k) for k in all_cli_names) + r")\b")
        flag_re = re.compile(r"(?<![A-Za-z0-9_-])(--[a-z][a-z0-9-]*)")
        flag_checks = 0
        drift_errors: list[str] = []

        def _audit_cmd_flags(cmd: str, loc: str) -> None:
            nonlocal flag_checks
            for part in re.split(r"\s*(?:&&|\|\||;)\s*", cmd):
                matches = list(script_re.finditer(part))
                if not matches:
                    continue
                for idx, m in enumerate(matches):
                    sname = m.group(1)
                    seg = part[m.end() : (matches[idx + 1].start() if idx + 1 < len(matches) else len(part))]
                    seg = seg.lstrip("\"'")
                    seg_nq = re.sub(r"\"[^\"]*\"|'[^']*'", " ", seg)
                    top_f, all_f, subs = parser_specs[sname]
                    m_sub = re.match(r"\s+([a-z][a-z0-9-]*)", seg_nq)
                    sub = m_sub.group(1) if (m_sub and m_sub.group(1) in subs) else None
                    valid_flags = (top_f | subs[sub]) if sub else all_f
                    for fl in flag_re.findall(seg_nq):
                        flag_checks += 1
                        if fl not in valid_flags:
                            sub_lbl = f" {sub}" if sub else ""
                            drift_errors.append(f"{loc} [{sname}{sub_lbl}] unknown flag {fl!r} in: {part.strip()[:120]}")

        for md_p in all_md_files:
            raw_md = md_p.read_text(encoding="utf-8")
            rel = str(md_p.relative_to(PA_REPO_ROOT))

            def _scan_fence(m: re.Match[str], _rel: str = rel) -> str:
                lang = m.group(2).strip().lower()
                body = m.group(3)
                if lang in ("bash", "sh", "shell"):
                    for ln in re.sub(r"\\\r?\n", " ", body).splitlines():
                        ls = ln.strip()
                        if ls and not ls.startswith("#"):
                            _audit_cmd_flags(ls, f"{_rel} [bash]")
                    return ""
                for ln in body.splitlines():
                    if bare_cmd_re.match(ln):
                        _audit_cmd_flags(ln, f"{_rel} [text-cmd]")
                return body

            processed_md = re.sub(r"^(`{3,})([^\n]*)\n([\s\S]*?)^\1[ \t]*$", _scan_fence, raw_md, flags=re.M)
            for m_code in re.finditer(r"`([^`\n]+)`", processed_md):
                _audit_cmd_flags(m_code.group(1), f"{rel} [inline]")

        self.assertGreaterEqual(flag_checks, 100, msg=f"Doc-flag drift check inspected too few flags ({flag_checks})")
        self.assertEqual(drift_errors, [], msg="Doc CLI flag drift detected:\n" + "\n".join(drift_errors))

        # Metadata length & workflow flag sync checks
        self.assertLessEqual(len(plugin_meta["description"]), 260)
        fig_leg_txt = (PA_REFS / "sections/figure_legends.md").read_text(encoding="utf-8")
        for tok in ("--max-legend-words", "--word-diff", "KEEP"):
            self.assertIn(tok, skill_txt, msg=f"Missing token {tok!r} in SKILL.md")
            self.assertIn(tok, ep_txt, msg=f"Missing token {tok!r} in editorial_protocol.md")
        self.assertIn("--max-legend-words", fig_leg_txt)
        self.assertIn("--allow-no-supp-file", skill_txt)

        # v2.0 3-mode routing, Hard Invariants vs Style Diagnostics & Defect Register doc-wiring checks
        for tok in (
            "--mode", "defect_register.py", "SURGICAL_UNIFIED_PASS",
            "--hard-only", "--max-main-words", "--max-abstract-words",
            "HARD_INVARIANTS", "STYLE_DIAGNOSTICS",
        ):
            self.assertIn(tok, skill_txt, msg=f"Missing v2.0 token {tok!r} in SKILL.md")
            self.assertIn(tok, ep_txt, msg=f"Missing v2.0 token {tok!r} in editorial_protocol.md")
            self.assertIn(tok, pp_skill_txt, msg=f"Missing v2.0 token {tok!r} in paper-polish/SKILL.md")
            self.assertIn(tok, readme_txt, msg=f"Missing v2.0 token {tok!r} in README.md")
        for tok in ("--check-scope", "--lock-approved-defects"):
            self.assertIn(tok, skill_txt, msg=f"Missing v2.0 token {tok!r} in SKILL.md")
            self.assertIn(tok, ep_txt, msg=f"Missing v2.0 token {tok!r} in editorial_protocol.md")
            self.assertIn(tok, readme_txt, msg=f"Missing v2.0 token {tok!r} in README.md")
        for tok in ("--include-style-diagnostics",):
            self.assertIn(tok, skill_txt, msg=f"Missing v2.0 token {tok!r} in SKILL.md")
            self.assertIn(tok, readme_txt, msg=f"Missing v2.0 token {tok!r} in README.md")


class TestSplitter(_BasePaperArchitectTest):
    # 2. Splitter torture test: CRLF, YAML ##, inline `<!--`, duplicate roles, FIGURE_SPEC divider trim
    def test_splitter_torture_crlf_duplicates_yaml_and_figspec(self) -> None:
        # 2a. CRLF byte-exact round-trip
        paths = self._write_synthetic_bundle(crlf=True)
        run_crlf = self.tmp / "run_crlf"
        res = self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(paths["draft"]),
            "--supp", str(paths["supp"]),
            "--refs", str(paths["refs"]),
            "--figure-spec", str(paths["figspec"]),
            "--out", str(run_crlf),
        )
        self.assertIn("ROUNDTRIP OK [draft]", res.stdout)
        self.assertIn("ROUNDTRIP OK [supp_01]", res.stdout)
        # Ensure FIGURE_SPEC Fig. 2 slice did NOT leak `## Extended Data Figures` divider
        f2_txt = (run_crlf / "context/figure_spec_fig_2.md").read_text(encoding="utf-8")
        self.assertNotIn("## Extended Data Figures", f2_txt)

        # 2b. Tricky markdown: YAML ## comment, inline `<!--`, inline ```foo```, duplicate Discussion+Conclusions, mixed Fig+ED in one legends block
        tricky = self.tmp / "tricky.md"
        tricky.write_text(
            "---\ntitle: Test\n## yaml comment must not split\n---\n\n"
            "# Title\n\n## **Results** ##\n\n"
            "### Methods comparison of classifiers\n\n"
            "Inline `<!--` and ```foo``` must not swallow headings (Fig. 1a; Extended Data Fig. 1a).\n\n"
            "## Discussion\n\nFirst discussion block.\n\n"
            "## Conclusions\n\nSecond discussion-role block must not overwrite first.\n\n"
            "## Figure Legends\n\n"
            "**Fig. 1.** Main figure legend.\n\n"
            "**Extended Data Fig. 1.** Extended data figure legend.\n\n"
            "**Extended Data Table 1.** Extended data table.\n",
            encoding="utf-8",
        )
        run_tricky = self.tmp / "run_tricky"
        r2 = self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(tricky), "--out", str(run_tricky))
        self.assertIn("ROUNDTRIP OK [draft]", r2.stdout)

        m = self.load_manifest(run_tricky)
        ids = [s["id"] for s in m["sections"]]
        files = [s["file"] for s in m["sections"]]
        self.assertEqual(len(ids), len(set(ids)), msg="Duplicate section IDs found!")
        self.assertEqual(len(files), len(set(files)), msg="Duplicate section files found!")
        # Discussion + Conclusions both preserved distinctly
        disc_secs = [s for s in m["sections"] if s["role"] == "discussion"]
        self.assertEqual(len(disc_secs), 2)
        # Mixed Fig. 1, Extended Data Fig. 1, Extended Data Table 1 split cleanly without collision
        self.assertIn("legend_main_01", ids)
        self.assertIn("legend_ed_01", ids)
        self.assertIn("table_ed_01", ids)
        # Results `### Methods comparison...` did NOT get skipped as 0 words!
        res_sec = next(s for s in m["sections"] if s["role"] == "results")
        self.assertGreater(res_sec["metrics"]["words"], 5)

        # 2c. UTF-8 BOM + YAML frontmatter + no-H2 single-body draft Reverse Outline
        bom_d = self.tmp / "bom_yaml.md"
        bom_d.write_bytes(
            b"\xef\xbb\xbf---\ntitle: BOM Test\n## yaml_h2_must_not_split\n---\n\n"
            b"# BOM Manuscript Title\n\n## Abstract\n\nSummary 42%.\n\n## Results\n\n### First\n\nData 42%.\n"
        )
        run_bom = self.tmp / "run_bom"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(bom_d), "--out", str(run_bom))
        m_bom = self.load_manifest(run_bom)
        self.assertFalse(any("yaml_h2_must_not_split" in s["heading"] for s in m_bom["sections"]))
        self.assertIn("**Title:** BOM Manuscript Title", (run_bom / "context/reverse_outline_baseline.md").read_text(encoding="utf-8"))

        no_h2 = self.tmp / "single_body.md"
        no_h2.write_bytes(b"\xef\xbb\xbf# Single Block Paper\n\nOne concise body paragraph reaching 84.2%.\n")
        run_nh2 = self.tmp / "run_nh2"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(no_h2), "--out", str(run_nh2))
        ro_nh2 = (run_nh2 / "context/reverse_outline_baseline.md").read_text(encoding="utf-8")
        self.assertIn("**Title:** Single Block Paper", ro_nh2)
        self.assertIn("One concise body paragraph reaching 84.2%.", ro_nh2)

    # 3. Complex multi-architecture layouts: shared ED legends, unheaded Intro + ED Tables, H3 container Supplements
    def test_complex_multi_architecture_manuscripts(self) -> None:
        # 3a. Multi-section Nature layout: shared Extended Data Fig. 3 (1x in results_02, 2x in results_03) + FIGURE_SPEC divider
        nat_dir = self.tmp / "nat_article"
        nat_dir.mkdir()
        (nat_dir / "draft.md").write_text(
            "# Multi-Scale Determinants of Viral Host Range\n\n"
            "## Abstract\n\nSummary across scales.\n\n"
            "## Results\n\n"
            "### First milestone\n\nPrimary overview (Fig. 1a; Extended Data Fig. 1).\n\n"
            "### Second milestone\n\nSecondary result (Fig. 2a; Extended Data Fig. 2; brief preview in Extended Data Fig. 3).\n\n"
            "### Third milestone\n\nDeep dissection (Fig. 3a, Extended Data Fig. 3). Further controls confirm mechanism (Fig. 3b, Extended Data Fig. 3).\n\n"
            "### Fourth milestone\n\nScaling law (Fig. 4a).\n\n"
            "### Fifth milestone\n\nExternal validation (Fig. 5a).\n\n"
            "## Main Figure Legends\n\n"
            "**Fig. 1 | Overview.** Panel a.\n\n"
            "**Fig. 2 | Mechanism.** Panel a.\n\n"
            "**Fig. 3 | Dissection.** Panels a–b.\n\n"
            "**Fig. 4 | Scaling.** Panel a.\n\n"
            "**Fig. 5 | Validation.** Panel a.\n\n"
            "## Extended Data Figure Legends\n\n"
            "**Extended Data Fig. 1 | QC.** Panel a.\n\n"
            "**Extended Data Fig. 2 | Controls.** Panel a.\n\n"
            "**Extended Data Fig. 3 | Shared control.** Panels a–b.\n",
            encoding="utf-8",
        )
        (nat_dir / "FIGURE_SPEC.md").write_text(
            "# Figure Spec\n\n"
            "### Fig. 1 | Overview\n- 1a: bar\n\n"
            "### Fig. 5 | Validation\n- 5a: scatter\n\n"
            "---\n\n"
            "## Extended Data Figures\n\n"
            "- **ED Fig. 1 | QC:** hist\n"
            "- **ED Fig. 3 | Shared control:** heatmap\n",
            encoding="utf-8",
        )
        run_nat = self.tmp / "run_nat"
        r = self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(nat_dir / "draft.md"),
            "--figure-spec", str(nat_dir / "FIGURE_SPEC.md"),
            "--out", str(run_nat),
        )
        m = self.load_manifest(run_nat)
        all_owned: list[str] = []
        for p in m["figure_pairing"].values():
            all_owned.extend(p["owned_legend_sections"])
        self.assertEqual(len(all_owned), len(set(all_owned)), msg="Legend ownership overlap detected!")
        self.assertIn("legend_ed_03", m["figure_pairing"]["results_03"]["owned_legend_sections"])
        self.assertIn("legend_ed_03", m["figure_pairing"]["results_02"]["readonly_legend_sections"])
        self.assertNotIn("legend_ed_03", m["figure_pairing"]["results_02"]["owned_legend_sections"])
        f5 = (run_nat / "context/figure_spec_fig_5.md").read_text(encoding="utf-8")
        self.assertNotIn("## Extended Data Figures", f5)

        # 3b. Unheaded Nature-style Intro inside ## Abstract + inline ![Fig. K] + Extended Data Tables 1..4
        nm_draft = self.tmp / "unheaded_intro_draft.md"
        nm_draft.write_text(
            "# Predicting Host Taxonomy Across Metagenomes\n\n"
            "## Abstract\n\n"
            "Summary paragraph describing core findings across 10,000 genomes.\n\n"
            "Unheaded introduction paragraph one establishing broad territory.\n\n"
            "Unheaded introduction paragraph two stating the knowledge gap.\n\n"
            "## Results\n\n"
            "### Hierarchical classification\n\n"
            "Accuracy reached 88.4% (Fig. 1a; Extended Data Fig. 1; Extended Data Table 1).\n\n"
            "![Fig. 1](figures/fig1.png)\n\n"
            "**Fig. 1 | Hierarchical classification.** Panel a.\n\n"
            "## Extended Data\n\n"
            "**Extended Data Fig. 1 | Calibration.** Panel a.\n\n"
            "**Extended Data Table 1 | Benchmark summary.**\n\n| Model | Acc |\n|---|---:|\n| A | 88.4% |\n\n"
            "**Extended Data Table 2 | Ablations.**\n\n| Variant | Acc |\n|---|---:|\n| B | 85.1% |\n\n"
            "**Extended Data Table 3 | Novelty splits.**\n\n| Bin | Acc |\n|---|---:|\n| Low | 79.2% |\n\n"
            "**Extended Data Table 4 | Runtime.**\n\n| Tool | Sec |\n|---|---:|\n| A | 12.0 |\n",
            encoding="utf-8",
        )
        run_nm = self.tmp / "run_nm"
        r = self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(nm_draft), "--out", str(run_nm))
        m = self.load_manifest(run_nm)
        self.assertTrue(m["layout_flags"]["has_unheaded_intro"])
        self.assertTrue(m["layout_flags"]["inline_figures_in_results"])
        ed_tables = [s for s in m["sections"] if s["role"] == "tables_ed"]
        self.assertEqual(len(ed_tables), 4, msg="Extended Data Tables 1..4 should be split separately!")
        self.assertTrue(all(not s["editable"] for s in ed_tables))

        # 3c. Container-grouped H3 Supplement (## Supplementary Notes -> ### Supplementary Note S1..S4 & Tables S1..S4)
        c_draft = self.tmp / "container_draft.md"
        c_supp = self.tmp / "container_supp.md"
        c_draft.write_text("# Study\n\n## Results\n\nSee Supplementary Note S1 and Supplementary Table S1.\n", encoding="utf-8")
        c_supp.write_text(
            "# Supplementary Information\n\n"
            "## Supplementary Notes\n\n"
            "### Supplementary Note S1: Model architecture\n\nDetails one.\n\n"
            "### Supplementary Note S2: Leakage audit\n\nDetails two.\n\n"
            "### Supplementary Note S3: Calibration\n\nDetails three.\n\n"
            "### Supplementary Note S4: Runtime\n\nDetails four.\n\n"
            "## Supplementary Tables\n\n"
            "### Supplementary Table S1: Cohorts\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n"
            "### Supplementary Table S2: Splits\n\n| A | B |\n|---|---|\n| 3 | 4 |\n\n"
            "### Supplementary Table S3: Ablations\n\n| A | B |\n|---|---|\n| 5 | 6 |\n\n"
            "### Supplementary Table S4: External\n\n| A | B |\n|---|---|\n| 7 | 8 |\n",
            encoding="utf-8",
        )
        run_c = self.tmp / "run_c"
        r = self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(c_draft), "--supp", str(c_supp), "--out", str(run_c))
        m = self.load_manifest(run_c)
        supp_labels = [s.get("supp_label") for s in m["sections"] if s["role"] == "supplement" and s.get("supp_label")]
        self.assertEqual(len(supp_labels), 8, msg=f"Expected 8 H3 Supp Notes & Tables split; got {supp_labels}")

    def test_sixth_audit_splitter_edge_cases(self) -> None:
        import split_manuscript as sm

        # 1. --overwrite rejects input inside --out (never deletes source!) & pre-validates --figure-spec before wiping --out
        ow_run = self.tmp / "ow_run"
        ow_run.mkdir()
        inner_draft = ow_run / "inner_draft.md"
        inner_draft.write_text("# Inner\n\n## Results\n\nBody.\n", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(inner_draft), "--out", str(ow_run), "--overwrite",
            expect_in="inside",
        )
        self.assertTrue(inner_draft.is_file(), msg="--overwrite must not delete draft inside --out")

        ext_draft = self.tmp / "ext_ow_draft.md"
        ext_draft.write_text("# Ext\n\n## Results\n\n### One\n\nAccuracy 84.2%.\n", encoding="utf-8")
        run_ow = self.tmp / "run_ow"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(ext_draft), "--out", str(run_ow))
        for stale_name in ("FINAL_REVIEW.md", "REVISION_DIFF.md", "MASTER_BLUEPRINT.md"):
            (run_ow / stale_name).write_text("stale artifact\n", encoding="utf-8")
        # Missing --figure-spec must abort BEFORE wiping existing run_ow!
        self.run_fail(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(ext_draft), "--figure-spec", str(self.tmp / "no_such_figspec.md"),
            "--out", str(run_ow), "--overwrite",
            expect_in="not found",
        )
        self.assertTrue((run_ow / "manifest.json").is_file(), msg="Pre-validation failure must not wipe existing --out")
        # Valid --overwrite cleans stale artifacts
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(ext_draft), "--out", str(run_ow), "--overwrite")
        for stale_name in ("FINAL_REVIEW.md", "REVISION_DIFF.md", "MASTER_BLUEPRINT.md"):
            self.assertFalse((run_ow / stale_name).exists(), msg=f"Stale {stale_name} survived --overwrite")

        # 2. Legend heading variants: plain Fig. 1. right after H2, ### **Fig. 1.**, ***Fig. 2.***, hard-wrapped *Fig. 2*—
        plain_leg_lines = (
            "## Main Figure Legends\n"
            "Fig. 1. Plain opening legend referencing\n*Fig. 2*—in a wrapped continuation.\n\n"
            "Fig. 2. Second plain legend.\n"
        ).splitlines(keepends=True)
        plain_chunks = sm.split_legend_block(plain_leg_lines, default_ed=False)
        self.assertEqual([c[3] for c in plain_chunks if c[3] is not None], ["Fig. 1", "Fig. 2"])
        fig1_plain = next(c for c in plain_chunks if c[3] == "Fig. 1")
        self.assertIn("*Fig. 2*—in a wrapped continuation", "".join(plain_leg_lines[fig1_plain[0]:fig1_plain[1]]))

        struct_leg_lines = (
            "## Main Figure Legends\n\n"
            "### **Fig. 1.** Subheading bold legend referencing\n*Fig. 2*—in a wrapped continuation.\n\n"
            "***Fig. 2.*** Bold-italic legend.\n"
        ).splitlines(keepends=True)
        struct_chunks = sm.split_legend_block(struct_leg_lines, default_ed=False)
        self.assertEqual([c[3] for c in struct_chunks if c[3] is not None], ["Fig. 1", "Fig. 2"])
        fig1_struct = next(c for c in struct_chunks if c[3] == "Fig. 1")
        self.assertIn("*Fig. 2*—in a wrapped continuation", "".join(struct_leg_lines[fig1_struct[0]:fig1_struct[1]]))

        # 3. classify_h2, _parse_supp_label numeric prefixes, SUPP_CONTAINER_H2_RE subtitles, comment-only pre-H3, Discussion density
        self.assertEqual(sm.classify_h2("Summary and Conclusions"), "discussion")
        self.assertEqual(sm.classify_h2("Summary of Key Findings"), "other")
        self.assertEqual(sm.classify_h2("Extended Data Legends"), "figure_legends_ed")
        self.assertEqual(sm._parse_supp_label("1. Table S1: Cohort counts"), ("table", "Supplementary Table S1"))

        edge_d = self.tmp / "edge_split_d.md"
        edge_s = self.tmp / "edge_split_s.md"
        edge_d.write_text(
            "# Edge\n\n## Results\n\n<!-- only a comment before H3 -->\n\n"
            "### Finding One\n\nMetric 84.2% (Fig. 1a).\n\n"
            "## Discussion\n\n<!-- keep comment -->\nMain discussion paragraph with 42.1% and 19.3%.\n\n"
            "### Ethics considerations\n\nEthics statement.\n\n"
            "## Main Figure Legends\n\n### **Fig. 1.** Title.\n",
            encoding="utf-8",
        )
        edge_s.write_text(
            "# SI\n\n## Supplementary Tables (S1–S2)\n\n"
            "### 1. Table S1: Discovery\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n"
            "### 2. Table S2: Held-out\n\n| A | B |\n|---|---|\n| 3 | 4 |\n",
            encoding="utf-8",
        )
        run_edge = self.tmp / "run_edge_split"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(edge_d), "--supp", str(edge_s), "--out", str(run_edge))
        m_edge = self.load_manifest(run_edge)
        sec_ids = [s["id"] for s in m_edge["sections"]]
        self.assertNotIn("results_intro", sec_ids, msg="Comment-only pre-H3 text must not emit spurious results_intro")
        supp_lbls = [s.get("supp_label") for s in m_edge["sections"] if s["role"] == "supplement" and s.get("supp_label")]
        self.assertEqual(supp_lbls, ["Supplementary Table S1", "Supplementary Table S2"])
        disc_sec = next(s for s in m_edge["sections"] if s["role"] == "discussion")
        self.assertGreater(disc_sec["metrics"]["words"], 0)
        self.assertIn("<!-- keep comment -->", (run_edge / disc_sec["file"]).read_text(encoding="utf-8"))
        # Byte-exact round-trip
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_edge), "--verify-roundtrip")

    # 3c. Seventh-audit splitter checks: default backmatter editable/backmatter_lock vs --lock-backmatter,
    #     and count_words + whitespace (>60w) metrics across backmatter, supplement notes, and body prose
    def test_seventh_audit_backmatter_default_lock_and_all_role_ws_stats(self) -> None:
        # Construct an operator-heavy sentence where count_words <= 60 (standalone operators skipped by _HAS_WORD_CHAR_RE)
        # while whitespace-delimited len(s.split()) > 60 (45 words + 11 numbers = 56 count_words; + 11 operators = 67 ws tokens).
        op_heavy_sent = (
            " ".join(f"term{i}" for i in range(1, 46))
            + " = 1 ± 2 + 3 – 4 = 5 ± 6 + 7 – 8 = 9 ± 10 + 11."
        )
        gt60_both_sent = " ".join(f"word{i}" for i in range(1, 66)) + "."
        bm_draft = self.tmp / "bm_ws_draft.md"
        bm_supp = self.tmp / "bm_ws_supp.md"
        bm_draft.write_text(
            "# Backmatter and Whitespace Metrics Study\n\n"
            "## Abstract\n\nConcise abstract sentence [1].\n\n"
            "## Results\n\n### Operator-heavy analysis\n\n"
            f"{op_heavy_sent}\n\n"
            "## Table 1 | Summary\n\n| Col | Val |\n|---|---|\n"
            f"| Row | {gt60_both_sent} |\n\n"
            "## Data availability\n\n"
            f"{gt60_both_sent}\n\n"
            "## Code availability\n\n"
            f"{op_heavy_sent}\n\n"
            "## References\n\n"
            f"1. Alpha, A. {gt60_both_sent}\n",
            encoding="utf-8",
        )
        bm_supp.write_text(
            "# Supplementary Information\n\n"
            "## Supplementary Note 1 | Extended provenance\n\n"
            f"{gt60_both_sent}\n\n"
            f"{op_heavy_sent}\n",
            encoding="utf-8",
        )

        # Default split: backmatter is editable=True with lock_mode="backmatter_lock"
        run_def = self.tmp / "run_bm_default"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(bm_draft), "--supp", str(bm_supp), "--out", str(run_def),
        )
        m_def = self.load_manifest(run_def)
        bms = [s for s in m_def["sections"] if s["role"] == "backmatter"]
        self.assertEqual(len(bms), 2)
        for s in bms:
            self.assertTrue(s["editable"], msg=f"Backmatter {s['id']} must default to editable=True")
            self.assertEqual(s.get("lock_mode"), "backmatter_lock")

        # Verify both count_words and whitespace >60w stats across body, backmatter, and supplement notes
        res_sec = next(s for s in m_def["sections"] if s["role"] == "results")
        self.assertLessEqual(res_sec["metrics"]["max_sentence_words"], 60)
        self.assertEqual(res_sec["metrics"]["sentences_gt_60w"], 0)
        self.assertGreater(res_sec["metrics"]["ws_max_sentence_words"], 60)
        self.assertEqual(res_sec["metrics"]["ws_sentences_gt_60w"], 1)

        bm_data = next(s for s in bms if "Data" in s["heading"])
        self.assertGreater(bm_data["metrics"]["max_sentence_words"], 60)
        self.assertEqual(bm_data["metrics"]["sentences_gt_60w"], 1)
        self.assertGreater(bm_data["metrics"]["ws_max_sentence_words"], 60)
        self.assertEqual(bm_data["metrics"]["ws_sentences_gt_60w"], 1)

        bm_code = next(s for s in bms if "Code" in s["heading"])
        self.assertLessEqual(bm_code["metrics"]["max_sentence_words"], 60)
        self.assertEqual(bm_code["metrics"]["sentences_gt_60w"], 0)
        self.assertGreater(bm_code["metrics"]["ws_max_sentence_words"], 60)
        self.assertEqual(bm_code["metrics"]["ws_sentences_gt_60w"], 1)

        supp_note = next(s for s in m_def["sections"] if s["role"] == "supplement" and "Note 1" in s["heading"])
        self.assertGreater(supp_note["metrics"]["max_sentence_words"], 60)
        self.assertEqual(supp_note["metrics"]["sentences_gt_60w"], 1)
        self.assertEqual(supp_note["metrics"]["ws_sentences_gt_60w"], 2)

        # Non-prose roles (`references`, `tables`) stay excluded from prose >60w tracking
        ref_sec = next(s for s in m_def["sections"] if s["role"] == "references")
        tbl_sec = next(s for s in m_def["sections"] if s["role"] == "tables")
        for non_prose in (ref_sec, tbl_sec):
            self.assertEqual(non_prose["metrics"]["sentences_gt_60w"], 0)
            self.assertEqual(non_prose["metrics"]["ws_sentences_gt_60w"], 0)

        # manuscript_map.md renders Backmatter lock note and `(ws:...)` discrepancy badge
        map_txt = (run_def / "context" / "manuscript_map.md").read_text(encoding="utf-8")
        self.assertIn("Backmatter lock (`backmatter_lock`)", map_txt)
        self.assertIn("(ws:1)", map_txt)
        self.assertIn("(ws:2)", map_txt)

        # --lock-backmatter hard-locks backmatter (editable=False, lock_mode="locked")
        run_locked = self.tmp / "run_bm_locked"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(bm_draft), "--out", str(run_locked), "--lock-backmatter",
        )
        m_locked = self.load_manifest(run_locked)
        bms_locked = [s for s in m_locked["sections"] if s["role"] == "backmatter"]
        self.assertEqual(len(bms_locked), 2)
        for s in bms_locked:
            self.assertFalse(s["editable"])
            self.assertEqual(s.get("lock_mode"), "locked")
        map_locked = (run_locked / "context" / "manuscript_map.md").read_text(encoding="utf-8")
        self.assertNotIn("Backmatter lock (`backmatter_lock`)", map_locked)

    def test_v16_splitter_ed_pairing_lists_headings_and_map(self) -> None:
        import split_manuscript as sm

        # 1. ED Fig. normalization + HTML-comment exclusion in figure pairing, combined Results & Discussion,
        #    Materials & Methods, Main Figures, and unheaded Intro words in manuscript_map.md
        d = self.tmp / "v16_split.md"
        fs = self.tmp / "v16_figspec.md"
        d.write_text(
            "# Study Title\n\n"
            "## Abstract\n\n"
            "Short summary sentence here.\n\n"
            "Unheaded introduction paragraph has ten words across this line here.\n\n"
            "## Results & Discussion\n\n"
            "### First finding\n\n"
            "Core result cites ED Fig. 1a and Fig. 1a.\n"
            "<!-- Fig. 2a Fig. 2b Fig. 2c commented out must not count -->\n\n"
            "### Second finding\n\n"
            "Secondary finding cites Fig. 2a.\n\n"
            "## Materials & Methods\n\n"
            "Pipeline details.\n\n"
            "## Main Figures\n\n"
            "**Fig. 1 | First figure.** Panel a.\n\n"
            "**Fig. 2 | Second figure.** Panel a.\n\n"
            "**Extended Data Fig. 1 | Extra plot.** Panel a.\n\n"
            "## Data availability\n\n"
            "Code is archived.\n",
            encoding="utf-8",
        )
        fs.write_text(
            "### **Fig. 1** | First figure\n- Panel a.\n\n"
            "#### **Extended Data Fig. 1** | Extra plot\n- Panel a.\n",
            encoding="utf-8",
        )
        run_d = self.tmp / "v16_split_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(d), "--figure-spec", str(fs), "--out", str(run_d))
        m = self.load_manifest(run_d)
        self.assertTrue(m["layout_flags"]["combined_results_discussion"])
        self.assertTrue(m["layout_flags"]["has_unheaded_intro"])
        roles_by_heading = {s["heading"]: s["role"] for s in m["sections"]}
        self.assertEqual(roles_by_heading.get("Materials & Methods"), "methods")
        self.assertEqual(roles_by_heading.get("First finding"), "results")
        # Fig. 1 and ED Fig. 1 owned by results_01; Fig. 2 owned by results_02 (HTML comment did NOT steal Fig. 2!)
        r1 = next(s for s in m["sections"] if s["heading"] == "First finding")
        r2 = next(s for s in m["sections"] if s["heading"] == "Second finding")
        leg_roles = ("figure_legends_main", "figure_legends_ed")
        leg1 = next(s["id"] for s in m["sections"] if s["role"] in leg_roles and "Fig. 1" in s["heading"] and "Extended" not in s["heading"])
        leg2 = next(s["id"] for s in m["sections"] if s["role"] in leg_roles and "Fig. 2" in s["heading"])
        ed1 = next(s["id"] for s in m["sections"] if s["role"] in leg_roles and "Extended Data Fig. 1" in s["heading"])
        self.assertIn(leg1, m["figure_pairing"][r1["id"]]["owned_legend_sections"])
        self.assertIn(ed1, m["figure_pairing"][r1["id"]]["owned_legend_sections"])
        self.assertIn(leg2, m["figure_pairing"][r2["id"]]["owned_legend_sections"])
        self.assertEqual(m["unassigned_legends"], [])
        # FIGURE_SPEC bold-heading slicing
        self.assertTrue((run_d / "context/figure_spec_fig_1.md").is_file())
        self.assertTrue((run_d / "context/figure_spec_extended_data_fig_1.md").is_file())
        # manuscript_map includes unheaded intro words in Main body total
        map_txt = (run_d / "context/manuscript_map.md").read_text(encoding="utf-8")
        abs_sec = next(s for s in m["sections"] if s["role"] == "abstract")
        unheaded_w = abs_sec["metrics"]["unheaded_intro_words"]
        self.assertGreater(unheaded_w, 0)
        res_w = sum(s["metrics"]["words"] for s in m["sections"] if s["role"] == "results")
        self.assertIn(f"{res_w + unheaded_w:,}", map_txt)

        # 2. Discussion fallback legend pairing when Results does not cite a figure
        d2 = self.tmp / "v16_disc_pair.md"
        d2.write_text(
            "# T\n\n## Results\n\n### Core\n\nOnly Fig. 1 is here.\n\n"
            "## Discussion\n\nSynthesis model is summarized in Fig. 2.\n\n"
            "## Figure Legends\n\n**Fig. 1 | Core.** Panel a.\n\n**Fig. 2 | Model.** Schematic.\n",
            encoding="utf-8",
        )
        run_d2 = self.tmp / "v16_disc_pair_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(d2), "--out", str(run_d2))
        m2 = self.load_manifest(run_d2)
        disc_sec = next(s for s in m2["sections"] if s["role"] == "discussion")
        leg2_id = next(s["id"] for s in m2["sections"] if s["role"] in leg_roles and "Fig. 2" in s["heading"])
        self.assertIn(leg2_id, m2["figure_pairing"][disc_sec["id"]]["owned_legend_sections"])
        self.assertEqual(m2["unassigned_legends"], [])

        # 3. raw_prose_stats: wrapped list item stays joined as 1 sentence (no premature flush!)
        list_md = "Intro paragraph.\n\n- Bullet one wrapped\n  onto second line.\n- Bullet two.\n"
        stats_list = sm.raw_prose_stats(list_md)
        self.assertEqual(stats_list["sentences"], 3)
        self.assertEqual(stats_list["max_sentence_words"], 6)

    def test_splitter_no_verify_and_exit2_input_guards(self) -> None:
        paths = self._write_synthetic_bundle()
        arch = self.tmp / "cut_arch.md"
        arch.write_text("# Cut Archive\n\n## Archived Finding\n\nMetric 42.1%.\n", encoding="utf-8")

        # --no-verify skips automatic SHA-256 round-trip check cleanly
        run_nv = self.tmp / "run_no_verify"
        r_nv = self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(paths["draft"]), "--out", str(run_nv), "--no-verify",
        )
        self.assertIn("Split complete:", r_nv.stdout)
        self.assertNotIn("ROUNDTRIP OK", r_nv.stdout)
        self.assertTrue((run_nv / "manifest.json").is_file())

        # Missing input files all exit 2 cleanly
        missing = self.tmp / "does_not_exist.md"
        for bad_args, needle in (
            (("--draft", str(missing)), "draft file not found"),
            (("--draft", str(paths["draft"]), "--supp", str(missing)), "supplement file not found"),
            (("--draft", str(paths["draft"]), "--refs", str(missing)), "refs file not found"),
            (("--draft", str(paths["draft"]), "--archive", str(missing)), "archive file not found"),
            (("--draft", str(paths["draft"]), "--figure-spec", str(missing)), "figure spec file not found"),
        ):
            self.run_fail(
                PA_SCRIPTS / "split_manuscript.py", *bad_args, "--out", str(self.tmp / "run_miss"),
                expect_rc=2, expect_in=needle,
            )

        # Duplicate resolved source paths all exit 2 cleanly
        for dup_args in (
            ("--draft", str(paths["draft"]), "--supp", str(paths["draft"])),
            ("--draft", str(paths["draft"]), "--refs", str(paths["draft"])),
            ("--draft", str(paths["draft"]), "--supp", str(paths["supp"]), "--archive", str(paths["supp"])),
        ):
            self.run_fail(
                PA_SCRIPTS / "split_manuscript.py", *dup_args, "--out", str(self.tmp / "run_dup"),
                expect_rc=2, expect_in="duplicate source path",
            )


class TestTransferLedger(_BasePaperArchitectTest):
    # 4. Concurrent transfer_ledger + target-section check + Counter multiplicity + copy_promote source retention
    def test_transfer_ledger_concurrency_target_section_and_copy_promote(self) -> None:
        paths = self._write_synthetic_bundle()
        run_dir = self.tmp / "run_tl"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(paths["draft"]), "--supp", str(paths["supp"]), "--out", str(run_dir))

        # Require --excerpt unless --allow-empty-numbers
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_dir), "--id", "T_BAD", "--kind", "move",
            "--from", "results_01", "--to", "results_02", "--summary", "Missing excerpt",
            expect_in="--excerpt",
        )

        # Register 8 transfers and mark all 8 concurrently across 8 OS processes (tests fcntl.flock + atomic os.replace!)
        for i in range(1, 9):
            tid = f"TC{i:02d}"
            self.run_ok(
                    PA_SCRIPTS / "transfer_ledger.py", "propose",
                    "--run-dir", str(run_dir), "--id", tid, "--kind", "move",
                    "--from", "results_01", "--to", "results_02",
                    "--summary", f"Concurrent move {i}", "--allow-empty-numbers",
                )
            self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_dir), "--id", tid, "--status", "approved")

        procs = [
            subprocess.Popen(
                [
                    sys.executable, str(PA_SCRIPTS / "transfer_ledger.py"), "mark",
                    "--run-dir", str(run_dir), "--id", f"TC{i:02d}", "--event", "sent", "--agent", f"worker-{i}",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            for i in range(1, 9)
        ]
        for p in procs:
            out, err = p.communicate()
            self.assertEqual(p.returncode, 0, msg=out + err)

        ledger = self.load_ledger(run_dir)
        sent_agents = {t["id"]: t["sent_by"] for t in ledger["transfers"]}
        for i in range(1, 9):
            self.assertEqual(sent_agents[f"TC{i:02d}"], f"worker-{i}", msg="Lost concurrent ledger update!")

        # Fresh ledger for targeted section + multiplicity + copy_promote checks
        self.run_fail(PA_SCRIPTS / "transfer_ledger.py", "init", "--run-dir", str(run_dir), expect_in="--overwrite")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "init", "--run-dir", str(run_dir), "--overwrite")

        # Unmoved intra-draft move (`results_01 -> results_02`): 84.2% is STILL in results_01 (and thus in assembled draft),
        # NOT in results_02 -> verify --assembled MUST FAIL!
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_dir), "--id", "T_MOVE", "--kind", "move",
            "--from", "results_01", "--to", "results_02",
            "--summary", "Move 84.2% to results_02", "--excerpt", "PLM achieved 84.2% and replicated 84.2%.",
        )
        # Undecided 'proposed' must fail verify
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "verify", "--run-dir", str(run_dir),
            expect_in="undecided 'proposed'",
        )

        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_dir), "--id", "T_MOVE", "--status", "approved")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(run_dir), "--id", "T_MOVE", "--event", "sent", "--agent", "results-1")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(run_dir), "--id", "T_MOVE", "--event", "received", "--agent", "results-2")

        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir))
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "verify", "--run-dir", str(run_dir), "--assembled",
            expect_in="84.2%",
            msg="Unmoved intra-draft transfer falsely passed!",
        )

        # Paste only ONE copy of 84.2% into results_02 (excerpt had TWO occurrences -> Counter multiplicity check MUST FAIL!)
        manifest = self.load_manifest(run_dir)
        r2_file = self.section_path(run_dir, "results_02")
        r2_file.write_text(r2_file.read_text(encoding="utf-8") + "\nMoved once: 84.2%.\n", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "verify", "--run-dir", str(run_dir),
            expect_in="need 2, found 1",
            msg="Multiplicity drop falsely passed!",
        )

        # Add second occurrence -> now passes!
        r2_file.write_text(r2_file.read_text(encoding="utf-8") + "Confirmed twice: 84.2%.\n", encoding="utf-8")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "verify", "--run-dir", str(run_dir))

        # copy_promote must verify source retained 91.5%!
        supp_tbl1 = next(s for s in manifest["sections"] if s.get("supp_label") == "Supplementary Table 1")
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_dir), "--id", "T_CP", "--kind", "copy_promote",
            "--from", supp_tbl1["id"], "--to", "results_02",
            "--summary", "Copy-promote external 91.5%", "--excerpt", "External cohort 91.5%",
        )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_dir), "--id", "T_CP", "--status", "approved")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(run_dir), "--id", "T_CP", "--event", "received", "--agent", "results-2")
        r2_file.write_text(r2_file.read_text(encoding="utf-8") + "External validation reached 91.5%.\n", encoding="utf-8")
        # Delete 91.5 from source Supplement Table 1 -> MUST FAIL copy_promote source retention!
        st1_file = run_dir / supp_tbl1["file"]
        orig_st1 = st1_file.read_text(encoding="utf-8")
        st1_file.write_text(orig_st1.replace("91.5%", "0.0%"), encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "verify", "--run-dir", str(run_dir),
            expect_in="copy_promote deleted provenance",
        )
        # Restore source -> passes!
        st1_file.write_text(orig_st1, encoding="utf-8")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "verify", "--run-dir", str(run_dir))

    def test_sixth_audit_transfer_ledger_and_archive(self) -> None:
        import transfer_ledger as tl

        proj = self.tmp / "tl6_proj"
        proj.mkdir()
        d_p = proj / "draft.template.md"
        s_p = proj / "SUPPLEMENTARY.md"
        a_p = proj / "CUT_FINDINGS.md"
        d_p.write_text(
            "---\ntitle: TL6\n---\n\n# TL6\n\n## Results\n\n### One\n\n"
            "Cohort 2026 achieved {{acc_main}} with sensitivity 84.2%.\n\n"
            "### Two\n\nUnrelated protein stability benchmark text.\n\n"
            "## References\n\n1. Alpha (2024).\n",
            encoding="utf-8",
        )
        s_p.write_text("# SI\n\n## Supplementary Note 1\n\nBaseline 51.0%.\n", encoding="utf-8")
        a_p.write_text("# Cut Findings\n\n## Cut 1: Cohort\n\n- **Date:** 2026-12-06\n\nNo cohort text here.\n", encoding="utf-8")
        run_d = self.tmp / "tl6_run"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(d_p), "--supp", str(s_p), "--archive", str(a_p), "--out", str(run_d),
        )

        # 1. Stat-only uppercase acronyms return 0.0 overlap; {{token}} cannot bypass lexical overlap!
        self.assertEqual(tl._excerpt_lexical_overlap("AUC CI FDR SD OR HR IQR 0.85", "Completely different text AUC CI FDR SD 0.85"), 0.0)
        self.assertLess(
            tl._excerpt_lexical_overlap(
                "Phage receptor modularity predicted cross-genus host jumps ({{acc_main}}).",
                "Unrelated thermal denaturation assay using {{acc_main}}.",
            ),
            0.50,
        )

        # 2. Read-only (editable=False) target rejected at propose AND decide
        m = self.load_manifest(run_d)
        ro_sec = next(s["id"] for s in m["sections"] if s.get("editable") is False)
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_d), "--id", "T_RO", "--kind", "move",
            "--from", "results_01", "--to", ro_sec, "--summary", "To read-only", "--excerpt", "sensitivity 84.2%.",
            expect_in="read-only",
        )

        # 3. --excerpt-file + render CLI + archive Date metadata stripped in _build_file_pool
        arch_sec_id = next(s["id"] for s in m["sections"] if s["role"] == "archive")
        ex_f = self.tmp / "excerpt.txt"
        ex_f.write_text("Cohort 2026 achieved {{acc_main}} with sensitivity 84.2%.\n", encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_d), "--id", "T_ARC", "--kind", "cut_to_archive",
            "--from", "results_01", "--to", arch_sec_id, "--summary", "Cut cohort 2026",
            "--excerpt-file", str(ex_f),
        )
        r_ren = self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "render", "--run-dir", str(run_d))
        self.assertIn("| `T_ARC` |", r_ren.stdout)
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_d), "--id", "T_ARC", "--status", "approved")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(run_d), "--id", "T_ARC", "--event", "sent", "--agent", "r1")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(run_d), "--id", "T_ARC", "--event", "received", "--agent", "a1")
        # Archive has `- **Date:** 2026-12-06` and ONLY `{{acc_main}}` + `84.2%` (NOT cohort `2026`) -> MUST FAIL because Date metadata is stripped!
        a_sec = self.section_path(run_d, arch_sec_id)
        a_sec.write_text("# Cut Findings\n\n- **Date:** 2026-12-06\n\nCohort achieved {{acc_main}} with sensitivity 84.2%.\n", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "verify", "--run-dir", str(run_d),
            expect_in="2026",
        )
        # Put real `2026` in archive prose -> passes and populates verified_at with --mark-verified!
        a_sec.write_text("# Cut Findings\n\n## Cut 1: Cohort\n\n- **Date:** 2026-12-06\n\nCohort 2026 achieved {{acc_main}} with sensitivity 84.2%.\n", encoding="utf-8")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "verify", "--run-dir", str(run_d), "--mark-verified")
        led = self.load_ledger(run_d)
        self.assertTrue(led["transfers"][0].get("verified_at"))

        # 4. decide --status rejected clears verified_at AND warns on rejecting already-marked transfer
        r_rej = self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_d), "--id", "T_ARC", "--status", "rejected")
        self.assertIn("WARNING", r_rej.stdout + r_rej.stderr)
        led2 = self.load_ledger(run_d)
        self.assertIsNone(led2["transfers"][0].get("verified_at"))

        # 5. "references" role is included in settle-unchanged w2_roles
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_d), "--id", "T_REF", "--kind", "move",
            "--from", "results_01", "--to", "references", "--summary", "Move ref note", "--excerpt", "Alpha 2024.",
        )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_d), "--id", "T_REF", "--status", "approved")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "settle-unchanged", "--run-dir", str(run_d))
        led3 = self.load_ledger(run_d)
        t_ref = next(t for t in led3["transfers"] if t["id"] == "T_REF")
        self.assertIsNone(t_ref.get("received_by"), msg="references is a Wave 2 role and must not be auto-marked unchanged")

    def test_v15_demote_paragraph_ripples_and_render(self) -> None:
        proj = self.tmp / "v15_demote_proj"
        proj.mkdir()
        draft_p = proj / "draft.md"
        supp_p = proj / "SUPPLEMENTARY.md"
        arch_p = proj / "CUT_FINDINGS.md"
        draft_p.write_text(
            "# Structural Restructuring Ripple Benchmark\n\n"
            "## Introduction\n\n"
            "We define Earlier Acronym (ERT) upfront and preview Fig. 1a in context [1].\n\n"
            "## Results\n\n"
            "### Core embeddings and tangents\n\n"
            "Opening core paragraph reports 90.1% accuracy (Fig. 1a) [1].\n\n"
            "Off-story tangent evaluates Protein Language Model (PLM), Single Nucleotide Polymorphism (SNP), "
            "Earlier Acronym (ERT), Code Only Metric (COM), and Redefined Term (RDT) with accuracy 84.2% "
            "(95% CI [82.1%, 86.3%] (unclosed(; Fig. 1a; Extended Data Fig. 1; Extended Data Fig. 2; Fig. 2) "
            "and links [repo][8] citing [1, 2, 4, 5].\n\n"
            "Closing core paragraph confirms replicate accuracy 83.7% (Fig. 1b) [2].\n\n"
            "### Downstream validation\n\n"
            "Bare PLM and plural SNPs plus bare ERT recur downstream alongside Extended Data Fig. 1, "
            "while `COM` and $COM$ appear only in code or math and Redefined Term (RDT) is redefined before bare RDT [2].\n\n"
            "**Fig. 2 | Inline caption must not count as prose anchor.** Panel a.\n\n"
            "## Data availability\n\n"
            "Code lives in [repo][8].\n\n"
            "[8]: https://example.org/repo\n\n"
            "## Main Figure Legends\n\n"
            "**Fig. 1 | Overview.** Panels a–b.\n\n"
            "**Fig. 2 | Secondary panel.** Panel a.\n\n"
            "## Extended Data Figure Legends\n\n"
            "**Extended Data Fig. 1 | Shared QC.** Panel a.\n\n"
            "**Extended Data Fig. 2 | Sole tangent QC.** Panel a.\n\n"
            "## References\n\n"
            "1. Alpha (2024).\n"
            "2. Beta (2024).\n"
            "3. Gamma (2024).\n"
            "4. Delta (2024).\n"
            "5. Epsilon (2024).\n",
            encoding="utf-8",
        )
        supp_p.write_text(
            "# Supplementary Information\n\n"
            "## Supplementary Note 1 | Off-story analyses\n\n"
            "Baseline note 10.0%.\n",
            encoding="utf-8",
        )
        arch_p.write_text(
            "# Cut Findings\n\n"
            "## Cut 1: Reserved\n\n"
            "Reserved placeholder.\n",
            encoding="utf-8",
        )
        run_dir = self.tmp / "v15_demote_run"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(draft_p), "--supp", str(supp_p), "--archive", str(arch_p), "--out", str(run_dir),
        )
        m = self.load_manifest(run_dir)
        supp_sec = next(s["id"] for s in m["sections"] if s["role"] == "supplement")
        arch_sec = next(s["id"] for s in m["sections"] if s["role"] == "archive")
        r1_path = self.section_path(run_dir, "results_01")
        r1_before_bytes = r1_path.read_bytes()

        # 1. Verify legacy render table has NO Demotion Ripple Summary when no transfer carries `ripples`
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_dir), "--id", "T_LEG", "--kind", "move",
            "--from", "results_01", "--to", "results_02",
            "--summary", "Legacy move", "--excerpt", "replicate accuracy 83.7%",
        )
        r_leg_render = self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "render", "--run-dir", str(run_dir))
        self.assertIn("| T-ID | Kind | Source | Target | Status | Sent By | Received By | Numbers | Summary |", r_leg_render.stdout)
        self.assertIn("| `T_LEG` | `move` | `results_01` | `results_02` | **proposed** | — | — | 1 | Legacy move |", r_leg_render.stdout)
        self.assertNotIn("Demotion Ripple Summary", r_leg_render.stdout)
        legacy_table_lines = r_leg_render.stdout.splitlines()

        # 2. demote-paragraph --paragraph 2 --json: exact 3-way ripple detection, source file UNTOUCHED!
        r_dem = self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_DEM1",
            "--from", "results_01", "--to", supp_sec,
            "--paragraph", "2", "--summary", "Demote tangent paragraph", "--json",
        )
        self.assertEqual(r1_path.read_bytes(), r1_before_bytes, msg="demote-paragraph must NOT mutate source section file!")
        payload = json.loads(r_dem.stdout)
        self.assertEqual(payload["id"], "T_DEM1")
        self.assertEqual(payload["kind"], "demote_to_supp")
        self.assertEqual(payload["paragraph_index"], 2)
        self.assertEqual(payload["status"], "proposed")
        self.assertGreater(payload["word_count"], 20)
        rip = payload["ripples"]
        self.assertEqual(rip["all_citations"], [1, 2, 4, 5])
        self.assertEqual(rip["unique_citations"], [4, 5])
        self.assertEqual(rip["all_display_mentions"], ["Extended Data Fig. 1", "Extended Data Fig. 2", "Fig. 1", "Fig. 2"])
        self.assertEqual(rip["sole_display_anchors"], ["Extended Data Fig. 2", "Fig. 2"])
        self.assertEqual(rip["first_display_anchors"], ["Extended Data Fig. 1", "Extended Data Fig. 2", "Fig. 2"])
        self.assertEqual(rip["orphaned_acronyms"], ["PLM", "SNP"])

        # 3. --match regex AND --match literal fallback (with unclosed parens/brackets), --allow-new-target, --kind cut_to_archive
        p_rx = self.run_json(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_DEM_RX",
            "--from", "results_01", "--to", "supp_01_planned_new",
            "--match", r"replicate\s+accuracy\s+83\.7%", "--summary", "Regex match to planned target",
            "--allow-new-target", "--json",
        )
        self.assertEqual(p_rx["paragraph_index"], 3)
        self.assertEqual(p_rx["ripples"]["unique_citations"], [])
        self.assertEqual(p_rx["ripples"]["sole_display_anchors"], [])
        self.assertEqual(p_rx["ripples"]["first_display_anchors"], [])
        self.assertEqual(p_rx["ripples"]["orphaned_acronyms"], [])

        p_lit = self.run_json(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_DEM_LIT",
            "--from", "results_01", "--to", arch_sec,
            "--kind", "cut_to_archive",
            "--match", "95% CI [82.1%, 86.3%] (unclosed(",
            "--summary", "Literal fallback cut to archive", "--json",
        )
        self.assertEqual(p_lit["kind"], "cut_to_archive")
        self.assertEqual(p_lit["paragraph_index"], 2)
        self.assertEqual(r1_path.read_bytes(), r1_before_bytes)

        # 4. render preserves exact legacy table header/rows and appends Demotion Ripple Summary
        r_ren2 = self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "render", "--run-dir", str(run_dir))
        ren2_lines = r_ren2.stdout.splitlines()
        self.assertEqual(ren2_lines[:3], legacy_table_lines[:3])
        self.assertIn("**Demotion Ripple Summary:**", r_ren2.stdout)
        self.assertIn("unique cites: [4, 5]", r_ren2.stdout)
        self.assertIn("sole anchors: Extended Data Fig. 2, Fig. 2", r_ren2.stdout)
        self.assertIn("first anchors: Extended Data Fig. 1", r_ren2.stdout)
        self.assertIn("orphaned acronyms: PLM, SNP", r_ren2.stdout)
        self.assertIn("no citation, display-anchor, or acronym ripples", r_ren2.stdout)

        # 5. Fail-closed checks on demote-paragraph
        # Out-of-range --paragraph (0 and 99)
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_OOR0", "--from", "results_01", "--to", supp_sec,
            "--paragraph", "0", "--summary", "Zero", expect_in="out of range",
        )
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_OOR99", "--from", "results_01", "--to", supp_sec,
            "--paragraph", "99", "--summary", "Too high", expect_in="out of range",
        )
        # 0 matches and >1 matches on --match
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_NOMATCH", "--from", "results_01", "--to", supp_sec,
            "--match", "nonexistent_sentinel_phrase", "--summary", "No hit", expect_in="matched 0",
        )
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_DUPMATCH", "--from", "results_01", "--to", supp_sec,
            "--match", "accuracy", "--summary", "Ambiguous", expect_in="matched 3 paragraphs",
        )
        # Duplicate T-ID
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_DEM1", "--from", "results_01", "--to", supp_sec,
            "--paragraph", "1", "--summary", "Dup ID", expect_in="already exists",
        )
        # Self-transfer
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_SELF", "--from", "results_01", "--to", "results_01",
            "--paragraph", "1", "--summary", "Self", expect_in="self-transfer",
        )
        # Unknown target without --allow-new-target
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_UNK", "--from", "results_01", "--to", "supp_missing",
            "--paragraph", "1", "--summary", "Unknown dst", expect_in="unknown target section ID",
        )
        # Archive kind mismatch (both directions)
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_ARCH_BAD1", "--from", "results_01", "--to", arch_sec,
            "--kind", "demote_to_supp", "--paragraph", "1", "--summary", "Wrong kind",
            expect_in="cannot target archive section",
        )
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_ARCH_BAD2", "--from", "results_01", "--to", supp_sec,
            "--kind", "cut_to_archive", "--paragraph", "1", "--summary", "Wrong kind",
            expect_in="must belong to an archive source",
        )
        # Read-only source section
        ro_sec = next(s["id"] for s in m["sections"] if s.get("editable") is False)
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_RO_SRC", "--from", ro_sec, "--to", supp_sec,
            "--paragraph", "1", "--summary", "Read-only source", expect_in="read-only",
        )

    def test_v15_execute_demotion_e2e_and_guards(self) -> None:
        # 1. Fail-closed guards + sequential removal of first/middle/last paragraphs + only paragraph + full verify E2E
        proj = self.tmp / "v15_exec_proj"
        proj.mkdir()
        draft_p = proj / "draft.md"
        supp_p = proj / "SUPPLEMENTARY.md"
        draft_p.write_text(
            "# Execute Demotion Study\n\n"
            "## Results\n\n"
            "### Multi-paragraph section\n\n"
            "First paragraph reports 11.1% precision.\n\n"
            "Second paragraph reports 22.2% recall.\n\n"
            "Third paragraph stays anchored at 33.3% F1.\n\n"
            "Fourth paragraph reports 44.4% specificity.\n\n"
            "### Single-paragraph section\n\n"
            "Sole body paragraph reports 55.5% gain.\n\n"
            "### Duplicate-paragraph section\n\n"
            "Identical paragraph 66.6%.\n\n"
            "Identical paragraph 66.6%.\n",
            encoding="utf-8",
        )
        supp_p.write_text(
            "# Supplementary Information\n\n"
            "## Supplementary Note 1 | Demoted blocks\n\n"
            "Initial note 9.9%.\n",
            encoding="utf-8",
        )
        run_dir = self.tmp / "v15_exec_run"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(draft_p), "--supp", str(supp_p), "--out", str(run_dir),
        )
        m = self.load_manifest(run_dir)
        supp_sec = next(s["id"] for s in m["sections"] if s["role"] == "supplement")
        r1_p = self.section_path(run_dir, "results_01")
        r2_p = self.section_path(run_dir, "results_02")
        r3_p = self.section_path(run_dir, "results_03")
        s1_p = self.section_path(run_dir, supp_sec)

        # Register 3 sequential demotions from results_01 (first=¶1, middle=¶2, last=¶4) + 1 from single-para results_02
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_FIRST", "--from", "results_01", "--to", supp_sec,
            "--paragraph", "1", "--summary", "Demote first para",
        )
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_MID", "--from", "results_01", "--to", supp_sec,
            "--paragraph", "2", "--summary", "Demote middle para",
        )
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_LAST", "--from", "results_01", "--to", supp_sec,
            "--paragraph", "4", "--summary", "Demote last para",
        )
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_dir), "--id", "T_ONLY", "--from", "results_02", "--to", supp_sec,
            "--paragraph", "1", "--summary", "Demote only para",
        )

        # Fail-closed: unknown T-ID, proposed (unapproved), rejected
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "execute-demotion",
            "--run-dir", str(run_dir), "--id", "T_NO_SUCH", "--agent", "results-1", expect_in="not found",
        )
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "execute-demotion",
            "--run-dir", str(run_dir), "--id", "T_FIRST", "--agent", "results-1", expect_in="expected 'approved'",
        )
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_dir), "--id", "T_REJ", "--kind", "demote_to_supp",
            "--from", "results_01", "--to", supp_sec, "--summary", "Rejected", "--excerpt", "First paragraph reports 11.1% precision.",
        )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_dir), "--id", "T_REJ", "--status", "rejected")
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "execute-demotion",
            "--run-dir", str(run_dir), "--id", "T_REJ", "--agent", "results-1", expect_in="expected 'approved'",
        )

        # Fail-closed: copy_promote, missing excerpt, duplicated excerpt (>1), mid-paragraph substring, heading line
        for tid, kind, src, ex, needle in (
            ("T_CP", "copy_promote", "results_01", "First paragraph reports 11.1% precision.", "copy_promote"),
            ("T_MISS", "demote_to_supp", "results_01", "Totally absent paragraph 99.9%.", "not found in source"),
            ("T_DUP", "demote_to_supp", "results_03", "Identical paragraph 66.6%.", "matched 2 locations"),
            ("T_MIDSUB", "demote_to_supp", "results_01", "reports 11.1% precision", "whole paragraph boundaries"),
            ("T_HDR", "demote_to_supp", "results_01", "### Multi-paragraph section", "Markdown heading"),
        ):
            self.run_ok(
                PA_SCRIPTS / "transfer_ledger.py", "propose",
                "--run-dir", str(run_dir), "--id", tid, "--kind", kind,
                "--from", src, "--to", supp_sec, "--summary", tid, "--excerpt", ex,
            )
            self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_dir), "--id", tid, "--status", "approved")
            self.run_fail(
                PA_SCRIPTS / "transfer_ledger.py", "execute-demotion",
                "--run-dir", str(run_dir), "--id", tid, "--agent", "results-1", expect_in=needle,
            )
            self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_dir), "--id", tid, "--status", "rejected")

        # Approve all 4 real demotions and execute sequentially (middle -> first -> last -> only)
        for tid in ("T_FIRST", "T_MID", "T_LAST", "T_ONLY"):
            self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_dir), "--id", tid, "--status", "approved")

        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "execute-demotion", "--run-dir", str(run_dir), "--id", "T_MID", "--agent", "results-1")
        # Already sent -> fails closed!
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "execute-demotion",
            "--run-dir", str(run_dir), "--id", "T_MID", "--agent", "results-1", expect_in="already marked SENT",
        )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "execute-demotion", "--run-dir", str(run_dir), "--id", "T_FIRST", "--agent", "results-1")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "execute-demotion", "--run-dir", str(run_dir), "--id", "T_LAST", "--agent", "results-1")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "execute-demotion", "--run-dir", str(run_dir), "--id", "T_ONLY", "--agent", "results-2")

        r1_after = r1_p.read_text(encoding="utf-8")
        self.assertEqual(r1_after, "### Multi-paragraph section\n\nThird paragraph stays anchored at 33.3% F1.\n")
        self.assertNotIn("\n\n\n", r1_after)
        r2_after = r2_p.read_text(encoding="utf-8")
        self.assertEqual(r2_after, "### Single-paragraph section\n")
        self.assertNotIn("\n\n\n", r2_after)
        self.assertIn("Identical paragraph 66.6%.", r3_p.read_text(encoding="utf-8"))

        # Land all 4 verbatim excerpts into supp_sec, mark received, assemble, and verify ledger!
        led = self.load_ledger(run_dir)
        by_tid = {t["id"]: t for t in led["transfers"]}
        s1_extra = "\n\n".join(by_tid[tid]["verbatim_excerpt"] for tid in ("T_FIRST", "T_MID", "T_LAST", "T_ONLY"))
        s1_p.write_text(s1_p.read_text(encoding="utf-8").rstrip("\n") + "\n\n" + s1_extra + "\n", encoding="utf-8")
        for tid in ("T_FIRST", "T_MID", "T_LAST", "T_ONLY"):
            self.assertEqual(by_tid[tid]["sent_by"], "results-2" if tid == "T_ONLY" else "results-1")
            self.assertTrue(by_tid[tid]["sent_at"])
            self.run_ok(
                PA_SCRIPTS / "transfer_ledger.py", "mark",
                "--run-dir", str(run_dir), "--id", tid, "--event", "received", "--agent", "supp-1",
            )
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir))
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "verify", "--run-dir", str(run_dir), "--assembled", "--mark-verified")

        # 2. UTF-8 BOM + CRLF preservation during execute-demotion
        crlf_d = self.tmp / "bom_crlf_exec.md"
        crlf_s = self.tmp / "bom_crlf_supp.md"
        crlf_d.write_bytes(
            b"\xef\xbb\xbf# BOM CRLF Study\r\n\r\n"
            b"## Results\r\n\r\n"
            b"### CRLF block\r\n\r\n"
            b"Keep first paragraph 70.1%.\r\n\r\n"
            b"Demote middle CRLF paragraph 71.2%.\r\n\r\n"
            b"Keep final paragraph 72.3%.\r\n"
        )
        crlf_s.write_bytes(b"# SI\r\n\r\n## Supplementary Note 1\r\n\r\nBase 1.0%.\r\n")
        run_crlf = self.tmp / "v15_exec_crlf"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(crlf_d), "--supp", str(crlf_s), "--out", str(run_crlf),
        )
        m_c = self.load_manifest(run_crlf)
        c_supp = next(s["id"] for s in m_c["sections"] if s["role"] == "supplement")
        c_r1 = self.section_path(run_crlf, "results_01")
        # Inject UTF-8 BOM directly onto results_01 so we verify BOM + CRLF preservation on the mutated file
        c_r1.write_bytes(b"\xef\xbb\xbf" + c_r1.read_bytes())
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_crlf), "--id", "T_CRLF", "--from", "results_01", "--to", c_supp,
            "--paragraph", "2", "--summary", "Demote CRLF para",
        )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_crlf), "--id", "T_CRLF", "--status", "approved")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "execute-demotion", "--run-dir", str(run_crlf), "--id", "T_CRLF", "--agent", "results-1")
        raw_after = c_r1.read_bytes()
        self.assertTrue(raw_after.startswith(b"\xef\xbb\xbf"), msg="UTF-8 BOM must be preserved!")
        self.assertIn(b"\r\n", raw_after)
        self.assertNotIn(b"\n", raw_after.replace(b"\r\n", b""), msg="Bare LF introduced into CRLF file!")
        self.assertNotIn(b"\r\n\r\n\r\n", raw_after)
        self.assertNotIn(b"71.2%", raw_after)
        self.assertIn(b"70.1%", raw_after)
        self.assertIn(b"72.3%", raw_after)

    def test_v16_transfer_ledger_guards_acronyms_captions_and_backmatter(self) -> None:
        # 1. Destructive transfer from editable=False source (locked table) rejected; copy_promote allowed
        d = self.tmp / "v16_tl.md"
        s = self.tmp / "v16_tl_supp.md"
        d.write_text(
            "# T\n\n## Results\n\n### Main finding\n\n"
            "![Fig. 1](fig1.png)\n\n"
            "**Fig. 1 | Wrapped inline caption\ncontinuing across two lines with Fig. 1 reference.**\n\n"
            "First real body paragraph reports CI and OR for DNA/RNA accuracy (84.2%, SD = 1.1) in Fig. 1a [1].\n\n"
            "Second body paragraph reports stable recall (91.0%) [1].\n\n"
            "## Main Tables\n\n"
            "| Metric | Value |\n|---|---|\n| AUROC | 0.91 |\n\n"
            "## Data availability\n\n"
            "Data are available at repository X.\n\n"
            "## References\n\n1. Alpha (2024).\n",
            encoding="utf-8",
        )
        s.write_text("# SI\n\n## Supplementary Note 1 | Archive\n\nExisting note.\n", encoding="utf-8")
        run_d = self.tmp / "v16_tl_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(d), "--supp", str(s), "--out", str(run_d))
        m = self.load_manifest(run_d)
        tbl_id = next(x["id"] for x in m["sections"] if x["role"] == "tables")
        res_id = next(x["id"] for x in m["sections"] if x["role"] == "results")
        supp_id = next(x["id"] for x in m["sections"] if x["role"] == "supplement")
        bm_id = next(x["id"] for x in m["sections"] if x["role"] == "backmatter")

        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_d), "--id", "T_LOCK_FAIL", "--kind", "move",
            "--from", tbl_id, "--to", supp_id, "--summary", "Illegal move from locked table",
            "--excerpt", "| AUROC | 0.91 |",
            expect_in=("editable", "copy_promote", "read-only"),
        )
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_d), "--id", "T_COPY_OK", "--kind", "copy_promote",
            "--from", tbl_id, "--to", res_id, "--summary", "Allowed copy_promote from table",
            "--excerpt", "| AUROC | 0.91 |",
        )

        # 2. demote-paragraph skips ![Fig. 1] and wrapped inline caption so --paragraph 1 hits real body ¶1,
        #    detects Fig. 1 as sole_display_anchor (not masked by inline caption/image!), AND skips CI/OR/SD/DNA/RNA
        dp = self.run_json(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph", "--json",
            "--run-dir", str(run_d), "--id", "T_DP1", "--from", res_id, "--to", supp_id,
            "--paragraph", "1", "--summary", "Demote first prose paragraph",
        )
        led_dp = self.load_ledger(run_d)
        t_dp = next(t for t in led_dp["transfers"] if t["id"] == "T_DP1")
        self.assertIn("First real body paragraph", t_dp["verbatim_excerpt"])
        rip = dp["ripples"]
        self.assertIn("Fig. 1", rip["sole_display_anchors"], msg=f"Inline caption/image masked sole display anchor: {rip}")
        for short_skip in ("CI", "OR", "SD", "DNA", "RNA"):
            self.assertNotIn(short_skip, rip.get("orphaned_acronyms", []))

        # 3. settle-unchanged covers backmatter role (Wave 2 pending transfer reported!)
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_d), "--id", "T_COPY_OK", "--status", "rejected")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_d), "--id", "T_DP1", "--status", "rejected")
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_d), "--id", "T_BM", "--kind", "move",
            "--from", res_id, "--to", bm_id, "--summary", "Move repo accession note to backmatter",
            "--excerpt", "Second body paragraph reports stable recall (91.0%) [1].",
        )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_d), "--id", "T_BM", "--status", "approved")
        r_su = self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "settle-unchanged", "--run-dir", str(run_d))
        self.assertIn(bm_id, r_su.stdout)

    def test_transfer_ledger_comment_fence_and_single_newline_boundaries(self) -> None:
        import transfer_ledger as tl

        # 1. _parse_body_paragraphs skips multiline HTML comments, preserves fenced code blocks with internal
        #    blank lines as one atomic block, and captures trailing prose after `-->`
        body_md = (
            "### Analysis\n\n"
            "<!--\n"
            "Multiline editorial note 1\n"
            "Multiline editorial note 2\n"
            "-->\n\n"
            "First real paragraph (84.2%).\n\n"
            "```python\n"
            "x = 99.9\n\n"
            "y = 12.3\n"
            "```\n\n"
            "<!--\n"
            "comment head\n"
            "--> Trailing prose after comment close (71.5%).\n"
        )
        paras = tl._parse_body_paragraphs(body_md)
        texts = [p[2] for p in paras]
        self.assertEqual(len(texts), 3, msg=f"Unexpected parsed paragraphs: {texts!r}")
        self.assertEqual(texts[0], "First real paragraph (84.2%).")
        self.assertIn("x = 99.9\n\ny = 12.3", texts[1])
        self.assertIn("Trailing prose after comment close (71.5%).", texts[2])

        # 2. _is_valid_boundary_before / _is_valid_boundary_after accept single-newline heading, HR, and HTML comment
        for ok_before in ("", "### Heading\n", "---\n", "<!-- end -->\n", "...\n", "prev\n\n"):
            self.assertTrue(tl._is_valid_boundary_before(ok_before), msg=f"Should accept before={ok_before!r}")
        for bad_before in ("inline text ", "plain prev line\n"):
            self.assertFalse(tl._is_valid_boundary_before(bad_before), msg=f"Should reject before={bad_before!r}")

        for ok_after in ("", "\n", "\n\nnext", "\n### Next heading", "\n---", "\n<!-- next -->"):
            self.assertTrue(tl._is_valid_boundary_after(ok_after), msg=f"Should accept after={ok_after!r}")
        for bad_after in (" trailing", "\nplain next line"):
            self.assertFalse(tl._is_valid_boundary_after(bad_after), msg=f"Should reject after={bad_after!r}")

        # End-to-end single-newline removal between heading and comment
        tight_md = "### Tight Heading\nTarget paragraph 55.1%.\n<!-- trailing comment -->\n"
        ok_rm, updated_tight, _ = tl._remove_unique_paragraph(tight_md, "Target paragraph 55.1%.")
        self.assertTrue(ok_rm)
        self.assertNotIn("Target paragraph 55.1%.", updated_tight)
        self.assertIn("### Tight Heading", updated_tight)
        self.assertIn("<!-- trailing comment -->", updated_tight)


class TestAssemblerAndBackup(_BasePaperArchitectTest):
    # 5. assemble_manuscript --apply-staged, audit-hash lock, blank lines & manifest_ops
    def test_assemble_staged_apply_blank_lines_and_manifest_ops(self) -> None:
        paths = self._write_synthetic_bundle()
        if os.name != "nt":
            os.chmod(paths["draft"], 0o640)
        run_dir = self.tmp / "run_asm"
        # Split WITHOUT supp first so we test manifest_ops add-source creating a brand-new SUPPLEMENTARY.md!
        self.run_ok(
                PA_SCRIPTS / "split_manuscript.py",
                "--draft", str(paths["draft"]),
                "--refs", str(paths["refs"]),
                "--out", str(run_dir),
            )

        # Reorder results_02 before results_01 via manifest_ops
        self.run_ok(
                PA_SCRIPTS / "manifest_ops.py", "reorder",
                "--run-dir", str(run_dir), "--source", "draft", "--ids", "results_02,results_01",
            )
        # Register brand-new SUPPLEMENTARY_NEW.md via manifest_ops add-source + add-section
        new_supp_dest = self.tmp / "new_subdir/SUPPLEMENTARY_NEW.md"
        self.run_ok(
                PA_SCRIPTS / "manifest_ops.py", "add-source",
                "--run-dir", str(run_dir), "--kind", "supplement", "--path", str(new_supp_dest),
            )
        self.run_ok(
                PA_SCRIPTS / "manifest_ops.py", "add-section",
                "--run-dir", str(run_dir), "--source", "supp_01",
                "--id", "supp_01_01", "--role", "supplement",
                "--heading", "Supplementary Note 1 | Archival notes",
                "--supp-kind", "note", "--supp-label", "Supplementary Note 1",
                "--content", "## Supplementary Note 1 | Archival notes\n\nArchived content.",
            )
        # Verify manifest_ops automatically refreshed context/manuscript_map.md!
        refreshed_map = (run_dir / "context/manuscript_map.md").read_text(encoding="utf-8")
        self.assertIn("`supp_01_01`", refreshed_map)
        self.assertLess(refreshed_map.index("`results_02`"), refreshed_map.index("`results_01`"))

        # Verify manifest_ops add-source --kind references gets id='refs', prefix 99_, role='references' (no supp_01 collision!)
        run_norefs = self.tmp / "run_norefs"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(paths["draft"]), "--out", str(run_norefs))
        new_refs_dest = self.tmp / "new_subdir/REFERENCES_NEW.md"
        self.run_ok(
                PA_SCRIPTS / "manifest_ops.py", "add-source",
                "--run-dir", str(run_norefs), "--kind", "references", "--path", str(new_refs_dest),
            )
        m_nr = self.load_manifest(run_norefs)
        ref_src = next(s for s in m_nr["sources"] if s["kind"] == "references")
        self.assertEqual(ref_src["id"], "refs")
        self.assertEqual(ref_src["assembled_file"], "assembled/99_REFERENCES_NEW.md")
        ref_sec = next(s for s in m_nr["sections"] if s["source_id"] == "refs")
        self.assertEqual(ref_sec["role"], "references")

        # Strip trailing blank line from results_02 to test blank-line boundary protection on assembly!
        r2_p = self.section_path(run_dir, "results_02")
        r2_p.write_text(r2_p.read_text(encoding="utf-8").rstrip("\n") + "\n", encoding="utf-8")

        # Assemble staged
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir))
        asm_draft = run_dir / "assembled/00_draft.md"
        asm_refs = run_dir / "assembled/99_REFERENCES.md"
        asm_txt = asm_draft.read_text(encoding="utf-8")
        # Verify blank line separated results_02 and results_01 (`\n\n### Structural`)!
        self.assertIn("\n\n### Structural embeddings outperform sequence homology", asm_txt)
        # Verify results_02 now appears before results_01!
        self.assertLess(asm_txt.index("### Receptor-binding swaps"), asm_txt.index("### Structural embeddings"))

        # Run renumber_manuscript on STAGED assembled files (simulating Phase 3 after coherence!)
        self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(asm_draft), "--refs", str(asm_refs), "--renumber-citations",
        )
        renumbered_sha = sha256(asm_draft)

        # Record audit hashes (before Phase 4)
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir), "--write-audit-hashes")

        # Incompatible --apply-staged --write-audit-hashes MUST be rejected (cannot overwrite lock before checking it!)
        r_incompat = self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py",
            "--run-dir", str(run_dir), "--apply-staged", "--write-audit-hashes",
        )
        self.assertIn("cannot be combined", r_incompat.stderr)

        # Tampering with staged file after --write-audit-hashes MUST cause --apply-staged to abort!
        orig_asm = asm_draft.read_bytes()
        asm_draft.write_bytes(orig_asm + b"TAMPER")
        r_tamp = self.run_fail(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir), "--apply-staged")
        self.assertIn("changed after audit hash", r_tamp.stdout)
        asm_draft.write_bytes(orig_asm)

        # Real --apply-staged preserves exact renumbered bytes, preserves 0o640 mode (POSIX), and creates new_subdir/SUPPLEMENTARY_NEW.md!
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir), "--apply-staged")
        self.assertEqual(sha256(paths["draft"]), renumbered_sha)
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(paths["draft"].stat().st_mode), 0o640)
        self.assertTrue(new_supp_dest.is_file())
        self.assertIn("Archived content.", new_supp_dest.read_text(encoding="utf-8"))

    def test_sixth_audit_assembler_backup_and_rollback(self) -> None:
        import assemble_manuscript as am

        proj = self.tmp / "am6_proj"
        proj.mkdir()
        d_p = proj / "draft.md"
        s_p = proj / "SUPPLEMENTARY.md"
        d_p.write_text("# T\n\n## Results\n\n### One\n\nOriginal draft 84.2%.\n", encoding="utf-8")
        s_p.write_text("# SI\n\n## Supplementary Note 1\n\nOriginal supp 51.0%.\n", encoding="utf-8")
        run_d = self.tmp / "am6_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(d_p), "--supp", str(s_p), "--out", str(run_d))
        r1 = self.section_path(run_d, "results_01")
        r1.write_text("### One\n\nUpdated draft 84.2%.\n", encoding="utf-8")
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d))
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d), "--write-audit-hashes")

        # 1. Pre-flight CLI rejections: --export-staged + --write-audit-hashes, empty --export-staged, overlapping dests, --write-revision-diff <dir>
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d),
            "--export-staged", str(self.tmp / "exp_combo"), "--write-audit-hashes",
            expect_in="--export-staged",
        )
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d), "--export-staged", "   ",
            expect_in="non-empty",
        )
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d), "--export-staged", str(proj),
            expect_in="overlap",
        )
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d), "--export-staged", str(run_d / "exp_inside"),
            expect_in="run_dir",
        )
        diff_dir = self.tmp / "diff_is_dir"
        diff_dir.mkdir()
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d), "--write-revision-diff", str(diff_dir),
            expect_in="directory",
        )

        # 2. BatchRollbackError double-failure MUST PRESERVE persistent backup_dir on disk!
        bk_double = self.tmp / "bk_double_fail"
        orig_replace = os.replace
        draft_replaced = {"done": False}
        def _fail_second_and_rollback(src_p, dst_p):
            dst_r = Path(dst_p).resolve()
            if dst_r == s_p.resolve():
                raise OSError("Simulated write error on second file")
            if dst_r == d_p.resolve():
                if draft_replaced["done"]:
                    raise OSError("Simulated rollback failure on first file")
                draft_replaced["done"] = True
            return orig_replace(src_p, dst_p)
        with patch.object(os, "replace", _fail_second_and_rollback):
            ok_df, df_msgs = am.apply_staged(run_d, force=False, backup=True, backup_dir=bk_double)
        self.assertFalse(ok_df)
        self.assertIn("rollback failed", "\n".join(df_msgs).lower())
        self.assertIn("PERSISTENT BACKUP PRESERVED AT:", "\n".join(df_msgs))
        self.assertTrue(bk_double.is_dir(), msg="Persistent backup MUST be preserved when rollback fails!")
        self.assertTrue((bk_double / "backup_manifest.json").is_file())
        # Restore original draft via our preserved backup!
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--restore-backup", str(bk_double), "--force")
        self.assertEqual(d_p.read_text(encoding="utf-8"), "# T\n\n## Results\n\n### One\n\nOriginal draft 84.2%.\n")

        # 3. Multiple applies -> restoring EARLIER backup_history entry still syncs passport.json!
        #    Also test --remove-created abort on modified created file & restore mid-flight rollback!
        new_cut = proj / "CUT_FINDINGS.md"
        self.run_ok(PA_SCRIPTS / "manifest_ops.py", "add-source", "--run-dir", str(run_d), "--kind", "archive", "--path", str(new_cut))
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d))
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d), "--write-audit-hashes")
        bk1 = self.tmp / "bk_hist_1"
        bk2 = self.tmp / "bk_hist_2"
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d), "--apply-staged", "--backup-dir", str(bk1))
        # Modify newly created CUT_FINDINGS.md -> --remove-created must abort without --force!
        new_cut.write_text("# User edited cut file\n", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py", "--restore-backup", str(bk1), "--remove-created",
            expect_in="modified after --apply-staged",
        )
        # Apply a second time with --force to create bk2, then restore bk1 (earlier history entry) with --force --remove-created
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d), "--apply-staged", "--force", "--backup-dir", str(bk2))
        # Mid-flight rollback during restore_backup when 2nd file fails!
        def _fail_supp_restore(src_p, dst_p):
            if Path(dst_p).resolve() == s_p.resolve():
                raise OSError("Simulated restore failure on supp")
            return orig_replace(src_p, dst_p)
        pre_restore_draft = d_p.read_text(encoding="utf-8")
        with patch.object(os, "replace", _fail_supp_restore):
            ok_rr, rr_msgs = am.restore_backup(bk1, force=True, remove_created=False)
        self.assertFalse(ok_rr)
        self.assertIn("rolled back cleanly", "\n".join(rr_msgs))
        self.assertEqual(d_p.read_text(encoding="utf-8"), pre_restore_draft)

        r_hist = self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--restore-backup", str(bk1), "--force", "--remove-created")
        self.assertIn("PASSPORT UPDATED", r_hist.stdout)
        self.assertFalse(new_cut.exists())
        pp_hist = self.load_passport(run_d)
        self.assertFalse(pp_hist["applied"])
        self.assertEqual(pp_hist["phase"], "phase_3_staged_locked")

        # 4. _extract_draft_fig_titles em-dash & ### **Fig. 3.** + write_revision_diff FAIL warning
        self.assertEqual(
            am._extract_draft_fig_titles(
                "**Fig. 1 — Em-dash title.** Panel a.\n\n"
                "### **Fig. 3.** Subheading bold title.\n\n"
                "**Extended Data Fig. 2 — ED title.** Panel b.\n"
            ),
            {"Fig. 1": "Em-dash title", "Fig. 3": "Subheading bold title", "Extended Data Fig. 2": "ED title"},
        )
        self.run_ok(PA_SCRIPTS / "passport.py", "set-phase", "--run-dir", str(run_d), "--phase", "phase_3_staged_locked", "--audit-verdict", "FAIL")
        r_rd_fail = self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d), "--write-revision-diff")
        self.assertIn("audit_verdict='FAIL'", r_rd_fail.stdout)
        self.assertIn("audit_verdict='FAIL'", (run_d / "REVISION_DIFF.md").read_text(encoding="utf-8"))

        # 5. Symlink target resolution symmetry (POSIX)
        if os.name != "nt":
            sym_proj = self.tmp / "sym_proj"
            sym_real = self.tmp / "sym_real"
            sym_proj.mkdir()
            sym_real.mkdir()
            real_d = sym_real / "real_draft.md"
            real_d.write_text("# Sym\n\n## Results\n\nOld 84.2%.\n", encoding="utf-8")
            link_d = sym_proj / "draft.md"
            link_d.symlink_to(real_d)
            sym_run = self.tmp / "sym_run"
            self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(link_d), "--out", str(sym_run))
            sym_res_id = next(s["id"] for s in self.load_manifest(sym_run)["sections"] if s["role"] == "results")
            self.section_path(sym_run, sym_res_id).write_text("## Results\n\nNew 84.2%.\n", encoding="utf-8")
            self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(sym_run))
            self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(sym_run), "--write-audit-hashes")
            sym_bk = self.tmp / "sym_bk"
            self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(sym_run), "--apply-staged", "--backup-dir", str(sym_bk))
            self.assertIn("New 84.2%", real_d.read_text(encoding="utf-8"))
            self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--restore-backup", str(sym_bk))
            self.assertIn("Old 84.2%", real_d.read_text(encoding="utf-8"))

    # 5c. Seventh-audit assembler checks: auto-emitted context/phase3_word_diff.md (+ _python_word_diff fallback),
    #     --stage-verify-shadow --shadow-subdir + traversal rejection, and --apply-staged --sync-companion-titles + rollback
    def test_seventh_audit_phase3_diff_shadow_subdir_and_companion_sync(self) -> None:
        import assemble_manuscript as am

        # Build a multi-study layout: <repo>/docs/phage_study/{draft.md, SUPPLEMENTARY.md, REFERENCES.md, FIGURE_SPEC.md, COVER_LETTER.md}
        # plus <repo>/docs/shared/EXT_SUPP.md, <repo>/src/render_figures.py, and <repo>/results/Source_Data_Fig1.xlsx
        repo_dir = self.tmp / "multi_repo"
        study_dir = repo_dir / "docs" / "phage_study"
        shared_dir = repo_dir / "docs" / "shared"
        src_dir = repo_dir / "src"
        res_dir = repo_dir / "results"
        for d in (study_dir, shared_dir, src_dir, res_dir):
            d.mkdir(parents=True)

        draft_p = study_dir / "draft.md"
        supp_p = study_dir / "SUPPLEMENTARY.md"
        ext_supp_p = shared_dir / "EXT_SUPP.md"
        refs_p = study_dir / "REFERENCES.md"
        figspec_p = study_dir / "FIGURE_SPEC.md"
        cover_p = study_dir / "COVER_LETTER.md"
        render_p = src_dir / "render_figures.py"
        xlsx_p = res_dir / "Source_Data_Fig1.xlsx"

        draft_p.write_text(SYNTHETIC_DRAFT, encoding="utf-8")
        supp_p.write_text(SYNTHETIC_SUPP, encoding="utf-8")
        ext_supp_p.write_text("# Shared Supp\n\n## Supplementary Note 4 | Sibling\n\nSibling metric 77.1%.\n", encoding="utf-8")
        refs_p.write_text(SYNTHETIC_REFS, encoding="utf-8")
        figspec_orig = (
            "# Figure Specification\r\n\r\n"
            "Manuscript: Phage receptor architecture governs host range\r\n\r\n"
            "### Fig. 1 | Structural embeddings outperform homology (panels a–b)\r\n"
            "- **1a**: Accuracy bars across 12,400 genomes.\r\n\r\n"
            "### Fig. 2 | Receptor-binding swaps across jumps (panel a)\r\n"
            "- **2a**: Clade fraction bar chart.\r\n\r\n"
            "## Extended Data Figures\r\n\r\n"
            "- **ED Fig. 1 | Quality control and provenance:** Completeness histogram.\r\n"
        )
        figspec_p.write_bytes(figspec_orig.encode("utf-8"))
        cover_orig = (
            "Dear Editors,\n\n"
            "We submit our manuscript titled \"Phage receptor architecture governs host range\" for consideration.\n"
            "In Fig. 1 (Structural embeddings outperform homology) we quantify accuracy, and in Fig. 2 "
            "(Receptor-binding swaps across jumps) we evaluate jumps.\n"
        )
        cover_p.write_text(cover_orig, encoding="utf-8")
        render_orig = (
            "FIG1_TITLE = 'Structural embeddings outperform homology'\n"
            "FIG2_TITLE = 'Receptor-binding swaps across jumps'\n"
        )
        render_p.write_text(render_orig, encoding="utf-8")
        with zipfile.ZipFile(xlsx_p, "w") as zf:
            zf.writestr(
                "xl/sharedStrings.xml",
                "<sst><si><t>Structural embeddings outperform homology</t></si></sst>",
            )
        xlsx_orig_bytes = xlsx_p.read_bytes()

        run_dir = self.tmp / "run_p3_sync"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(draft_p),
            "--supp", str(supp_p),
            "--supp", str(ext_supp_p),
            "--refs", str(refs_p),
            "--figure-spec", str(figspec_p),
            "--out", str(run_dir),
        )

        # Lock Fig. 2 legend so --sync-companion-titles MUST skip its title even if modified
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "set-editable",
            "--run-dir", str(run_dir), "--id", "legend_main_02", "--editable", "false",
        )

        # Edit frontmatter H1, Results_01 (long paragraph to test sentence cropping), unlocked Fig. 1,
        # locked Fig. 2 (to verify skip), and unlocked Extended Data Fig. 1
        fm_p = self.section_path(run_dir, "frontmatter")
        fm_p.write_text(
            fm_p.read_text(encoding="utf-8").replace(
                "Phage receptor architecture governs host range",
                "Structural phage receptor architecture predicts host range",
            ),
            encoding="utf-8",
        )
        r1_p = self.section_path(run_dir, "results_01")
        r1_p.write_text(
            "### Structural embeddings outperform sequence homology\n\n"
            "Background opening sentence establishing long unchanged context across dozens of phage families so cropping drops distant unchanged context cleanly. "
            "Across 12,400 phage genomes, protein language model (PLM) embeddings reached 84.2% accuracy (95% CI [82.1%, 86.3%], *P* = 1.4 × 10⁻¹², *n* = 1,240; Fig. 1a, b; Extended Data Fig. 1; Supplementary Note 1) [2, 4–5]. "
            "Closing unchanged verification sentence that should stay compact in the cropped word diff.\n",
            encoding="utf-8",
        )
        l1_p = self.section_path(run_dir, "legend_main_01")
        l1_p.write_text(
            l1_p.read_text(encoding="utf-8").replace(
                "Structural embeddings outperform homology.",
                "Protein language embeddings exceed sequence homology.",
            ),
            encoding="utf-8",
        )
        l2_p = self.section_path(run_dir, "legend_main_02")
        l2_p.write_text(
            l2_p.read_text(encoding="utf-8").replace(
                "Receptor-binding swaps across jumps.",
                "Locked Fig 2 title that must NOT sync.",
            ),
            encoding="utf-8",
        )
        led1_p = self.section_path(run_dir, "legend_ed_01")
        led1_p.write_text(
            led1_p.read_text(encoding="utf-8").replace(
                "Quality control and provenance.",
                "Quality control and genome completeness.",
            ),
            encoding="utf-8",
        )

        # 1. Auto-emitted context/phase3_word_diff.md on non-roundtrip assembly
        r_asm = self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir))
        self.assertIn("PHASE3 WORD DIFF WRITTEN", r_asm.stdout)
        p3_path = run_dir / "context" / "phase3_word_diff.md"
        self.assertTrue(p3_path.is_file())
        p3_txt = p3_path.read_text(encoding="utf-8")
        self.assertIn("# Phase 3 Word-Level Diff", p3_txt)
        self.assertIn("`results_01`", p3_txt)
        self.assertIn("`frontmatter`", p3_txt)
        self.assertNotIn("## `abstract`", p3_txt)  # unchanged section omitted
        self.assertTrue("[-achieved-]" in p3_txt or "{+reached+}" in p3_txt)

        # 2. Pure-Python `_python_word_diff` fallback when git is unavailable
        with patch.object(shutil, "which", return_value=None):
            p3_fb = am.write_phase3_word_diff(run_dir)
        self.assertIsNotNone(p3_fb)
        fb_txt = p3_path.read_text(encoding="utf-8")
        self.assertIn("`results_01`", fb_txt)
        self.assertIn("{+reached+}", fb_txt)
        self.assertIn("[-achieved-]", fb_txt)
        py_diff = am._python_word_diff("Alpha beta gamma.\n", "Alpha delta gamma.\n", "old", "new")
        self.assertIn("[-beta-]{+delta+}", py_diff)

        # 3. `--stage-verify-shadow --shadow-subdir <relpath>` + traversal / invalid CLI rejections
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir), "--write-audit-hashes")
        r_sh = self.run_ok(
            PA_SCRIPTS / "assemble_manuscript.py",
            "--run-dir", str(run_dir),
            "--stage-verify-shadow",
            "--shadow-subdir", "docs/phage_study",
        )
        self.assertIn("subdir=docs/phage_study", r_sh.stdout)
        sh_leaf = run_dir / "verify_shadow" / "docs" / "phage_study"
        self.assertTrue((sh_leaf / "draft.md").is_file())
        self.assertTrue((sh_leaf / "SUPPLEMENTARY.md").is_file())
        self.assertTrue((sh_leaf / ".pa_verify_shadow").is_file())
        # Sibling multi-study source (`docs/shared/EXT_SUPP.md`) mirrored under `verify_shadow/docs/shared/EXT_SUPP.md`
        self.assertTrue((run_dir / "verify_shadow" / "docs" / "shared" / "EXT_SUPP.md").is_file())

        # Rejection of traversal, absolute, empty/dot --shadow-subdir, and standalone --shadow-subdir without --stage-verify-shadow
        for bad_sub in ("../escape", "docs/../../escape", "/tmp/abs_shadow", ".", ""):
            self.run_fail(
                PA_SCRIPTS / "assemble_manuscript.py",
                "--run-dir", str(run_dir),
                "--stage-verify-shadow",
                "--shadow-subdir", bad_sub,
                expect_in="ABORT",
            )
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py",
            "--run-dir", str(run_dir),
            "--shadow-subdir", "docs/phage_study",
            expect_in="--stage-verify-shadow",
        )

        # CLI guards for --sync-companion-titles / --figure-spec / --cover-letter
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py",
            "--run-dir", str(run_dir),
            "--sync-companion-titles",
            expect_in="--apply-staged",
        )
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py",
            "--run-dir", str(run_dir),
            "--apply-staged",
            "--figure-spec", str(figspec_p),
            expect_in="--sync-companion-titles",
        )
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py",
            "--run-dir", str(run_dir),
            "--apply-staged", "--sync-companion-titles",
            "--figure-spec", str(self.tmp / "nonexistent_figspec.md"),
            expect_in="not found",
        )

        # 4. `--apply-staged --sync-companion-titles` + non-destructive advisories + `--restore-backup` round-trip
        bk_dir = self.tmp / "sync_bk"
        r_apply = self.run_ok(
            PA_SCRIPTS / "assemble_manuscript.py",
            "--run-dir", str(run_dir),
            "--apply-staged",
            "--sync-companion-titles",
            "--backup-dir", str(bk_dir),
        )
        self.assertIn("SYNCED COMPANION [companion_figure_spec]", r_apply.stdout)
        self.assertIn("SYNCED COMPANION [companion_cover_letter]", r_apply.stdout)
        self.assertIn("ADVISORY [stale title]", r_apply.stdout)
        self.assertIn("render_figures.py", r_apply.stdout)
        self.assertIn("Source_Data_Fig1.xlsx", r_apply.stdout)

        # FIGURE_SPEC.md: unlocked H1, Fig. 1, ED Fig. 1 synced preserving `(panels a–b)`, bold/bullet markup & CRLF; locked Fig. 2 skipped!
        fs_after_bytes = figspec_p.read_bytes()
        self.assertIn(b"\r\n", fs_after_bytes)
        fs_after = fs_after_bytes.decode("utf-8")
        self.assertIn("Manuscript: Structural phage receptor architecture predicts host range", fs_after)
        self.assertIn("### Fig. 1 | Protein language embeddings exceed sequence homology (panels a–b)", fs_after)
        self.assertIn("### Fig. 2 | Receptor-binding swaps across jumps (panel a)", fs_after)
        self.assertNotIn("Locked Fig 2 title", fs_after)
        self.assertIn("- **ED Fig. 1 | Quality control and genome completeness:** Completeness histogram.", fs_after)

        # COVER_LETTER.md: unlocked H1 & Fig. 1 synced; locked Fig. 2 untouched!
        cl_after = cover_p.read_text(encoding="utf-8")
        self.assertIn("Structural phage receptor architecture predicts host range", cl_after)
        self.assertIn("Protein language embeddings exceed sequence homology", cl_after)
        self.assertIn("Receptor-binding swaps across jumps", cl_after)
        self.assertNotIn("Locked Fig 2 title", cl_after)

        # Nearby render_figures.py & Source_Data_Fig1.xlsx were NOT modified (advisory only)
        self.assertEqual(render_p.read_text(encoding="utf-8"), render_orig)
        self.assertEqual(xlsx_p.read_bytes(), xlsx_orig_bytes)

        # Full `--restore-backup` round-trip restores draft AND synced companions byte-for-byte!
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--restore-backup", str(bk_dir))
        self.assertEqual(draft_p.read_text(encoding="utf-8"), SYNTHETIC_DRAFT)
        self.assertEqual(figspec_p.read_bytes(), figspec_orig.encode("utf-8"))
        self.assertEqual(cover_p.read_text(encoding="utf-8"), cover_orig)

    def test_v15_assemble_merged_and_split_e2e(self) -> None:
        # Live E2E: split_manuscript -> manifest_ops merge-sections (surgical edit + --keep-subheadings verbatim)
        # -> manifest_ops split-section -> assemble_manuscript -> --write-revision-diff
        draft_p = self.tmp / "v15_asm_draft.md"
        draft_p.write_text(
            "# Composite Baseline Diff Study\n\n"
            "## Results\n\n"
            "### First milestone\n\n"
            "Primary discovery achieved 84.2% accuracy across discovery cohorts.\n\n"
            "### Second milestone\n\n"
            "Absorbed validation confirmed 83.7% accuracy on independent isolates without batch drift.\n\n"
            "### Third milestone\n\n"
            "Long section opening paragraph establishes baseline calibration at 79.4%.\n\n"
            "Second theme explores cross-genus robustness across 29 clades.\n\n"
            "## Discussion\n\n"
            "### Core implications\n\n"
            "First discussion paragraph synthesizes structural receptor modularity.\n\n"
            "### Extended horizon\n\n"
            "Second discussion paragraph outlines translational phage engineering.\n",
            encoding="utf-8",
        )
        run_dir = self.tmp / "v15_asm_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(draft_p), "--out", str(run_dir))

        m0 = self.load_manifest(run_dir)
        r2_sec_path = self.section_path(run_dir, "results_02")
        r2_base_path = run_dir / next(s["baseline_section_file"] for s in m0["sections"] if s["id"] == "results_02")

        # 1. Merge results_02 into results_01 (strip absorbed heading) + 1-word surgical edit on absorbed half
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "merge-sections",
            "--run-dir", str(run_dir), "--into", "results_01", "--from", "results_02",
        )
        self.assertFalse(r2_sec_path.exists(), msg="Absorbed sections/ file must be deleted")
        self.assertTrue(r2_base_path.is_file(), msg="baseline_sections/ file must stay intact")
        r1_p = self.section_path(run_dir, "results_01")
        r1_p.write_text(r1_p.read_text(encoding="utf-8").replace("confirmed 83.7%", "verified 83.7%"), encoding="utf-8")

        # 2. Split results_03 into results_03 + results_03b via --at-pattern
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "split-section",
            "--run-dir", str(run_dir), "--id", "results_03", "--new-id", "results_03b",
            "--heading", "Cross-genus robustness", "--at-pattern", "^Second theme",
        )

        # 3. Assemble staged (must succeed with absorbed sections/ deleted!) + --write-revision-diff
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir))
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir), "--write-revision-diff")

        asm_txt = (run_dir / self.load_manifest(run_dir)["sources"][0]["assembled_file"]).read_text(encoding="utf-8")
        self.assertIn("verified 83.7% accuracy", asm_txt)
        self.assertIn("### Cross-genus robustness", asm_txt)

        # Check context/phase3_word_diff.md: surgical diff (NOT whole absorbed half added!), lineage tags, zero temp-path leaks
        p3_txt = (run_dir / "context/phase3_word_diff.md").read_text(encoding="utf-8")
        self.assertIn("(merged from: results_02)", p3_txt)
        self.assertIn("--- baseline/results_01+results_02", p3_txt)
        self.assertIn("[-confirmed-]{+verified+}", p3_txt)
        self.assertNotIn("{+Absorbed validation", p3_txt, msg="Merged half was falsely flagged as wholly added!")
        self.assertIn("(split from: results_03)", p3_txt)
        self.assertIn("--- baseline/results_03 (split)", p3_txt)
        self.assertNotIn("pa_vbase_", p3_txt)

        # Check reverse_outline_assembled.md & reverse_outline_diff.md
        ro_asm = (run_dir / "context/reverse_outline_assembled.md").read_text(encoding="utf-8")
        ro_diff = (run_dir / "context/reverse_outline_diff.md").read_text(encoding="utf-8")
        self.assertIn("(merged from: results_02)", ro_asm)
        self.assertIn("(split from: results_03)", ro_asm)
        self.assertIn("_Structural lineage:", ro_diff)
        self.assertIn("(merged from: results_02)", ro_diff)
        self.assertIn("(split from: results_03)", ro_diff)

        # Check REVISION_DIFF.md
        rev_diff = (run_dir / "REVISION_DIFF.md").read_text(encoding="utf-8")
        self.assertIn("--- baseline/results_01+results_02", rev_diff)
        self.assertIn("(merged from: results_02)", rev_diff)
        self.assertIn("[-confirmed-]{+verified+}", rev_diff)
        self.assertNotIn("{+Absorbed validation", rev_diff)
        self.assertIn("(split from: results_03)", rev_diff)
        self.assertNotIn("pa_vbase_", rev_diff)

        # 4. Exact verbatim merge (`--keep-subheadings` on tail sections) -> `# Merged verbatim (no textual delta)`
        v_draft = self.tmp / "v15_verbatim_merge.md"
        v_draft.write_text(
            "# Verbatim Merge\n\n## Results\n\n"
            "### Part A\n\nFirst part 10.0%.\n\n"
            "### Part B\n\nSecond part 20.0%.\n",
            encoding="utf-8",
        )
        v_run = self.tmp / "v15_verbatim_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(v_draft), "--out", str(v_run))
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "merge-sections",
            "--run-dir", str(v_run), "--into", "results_01", "--from", "results_02", "--keep-subheadings",
        )
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(v_run))
        v_p3 = (v_run / "context/phase3_word_diff.md").read_text(encoding="utf-8")
        self.assertIn("(merged from: results_02)", v_p3)
        self.assertIn("# Merged verbatim (no textual delta)", v_p3)

    def test_v16_assembler_porcelain_diff_companion_sync_and_rollback(self) -> None:
        import assemble_manuscript as am
        import _pa_shared as ps

        # 1. Porcelain word-diff handles negative CIs `[-0.12, 0.02]` cleanly without mangling brackets
        old_ci_f = self.tmp / "ci_old.md"
        new_ci_f = self.tmp / "ci_new.md"
        old_ci_f.write_text("Effect was -0.05 (95% CI [-0.12, 0.02]) across cohorts.\n", encoding="utf-8")
        new_ci_f.write_text("Effect was -0.04 (95% CI [-0.11, 0.03]) across cohorts.\n", encoding="utf-8")
        wd = am._compact_word_diff(old_ci_f, new_ci_f, "old", "new")
        self.assertIn("[-0.12,", wd)
        self.assertIn("[-0.11,", wd)

        # 2. Companion title sync: shortened title, dual-italic `*E. coli* and *K. pneumoniae*`,
        #    trailing italic `*E. coli***`, `.`/`-` bullet separators, and UTF-8 BOM on line 0
        proj_d = self.tmp / "proj"
        proj_d.mkdir()
        d = proj_d / "v16_comp_draft.md"
        fs = proj_d / "v16_comp_figspec.md"
        cl = proj_d / "v16_comp_cover.md"
        d.write_text(
            "# T\n\n## Results\n\n### Core\n\n"
            "First paragraph text (Fig. 1a).\n\n"
            "Second paragraph text (Fig. 2a; Extended Data Fig. 1a).\n\n"
            "## Figure Legends\n\n"
            "**Fig. 1 | Very long initial figure title with extra clauses.** Panel a.\n\n"
            "**Fig. 2 | Comparison of *E. coli* and *K. pneumoniae* isolates.** Panel a.\n\n"
            "**Extended Data Fig. 1 | Original long ED title for *E. coli***\nPanel a.\n",
            encoding="utf-8",
        )
        fs.write_bytes(
            (
                "\ufeff### Fig. 1 | Very long initial figure title with extra clauses (panel a)\n"
                "- **1a**: Plot.\n\n"
                "### Fig. 2 | Comparison of *E. coli* and *K. pneumoniae* isolates\n"
                "- **2a**: Plot.\n\n"
                "- **ED Fig. 1 | Original long ED title for *E. coli*.** Panel a.\n"
            ).encode("utf-8")
        )
        cl.write_text(
            "Dear Editor,\n\nFig. 1 (Very long initial figure title with extra clauses) shows our main result.\n",
            encoding="utf-8",
        )
        run_d = self.tmp / "v16_comp_run"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(d), "--figure-spec", str(fs), "--out", str(run_d),
        )
        # Split results_01 so we also verify post-split REVISION_DIFF.md parent delta!
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "split-section",
            "--run-dir", str(run_d), "--id", "results_01", "--new-id", "results_02",
            "--heading", "Second part", "--after-paragraph", "1",
        )
        # Edit Fig. 1 (shorten!), Fig. 2 (keep dual-italic + shorten), ED Fig. 1 (change title with trailing italic)
        m = self.load_manifest(run_d)
        for s in m["sections"]:
            if s["role"] in ("figure_legends_main", "figure_legends_ed"):
                p = run_d / s["file"]
                txt = p.read_text(encoding="utf-8")
                txt = txt.replace("Very long initial figure title with extra clauses", "Short new title")
                txt = txt.replace("Comparison of *E. coli* and *K. pneumoniae* isolates", "*E. coli* and *K. pneumoniae* comparison")
                txt = txt.replace("Original long ED title for *E. coli*", "Updated ED title for *E. coli*")
                p.write_text(txt, encoding="utf-8")
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d))
        self.run_ok(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d),
            "--apply-staged", "--sync-companion-titles", "--figure-spec", str(fs), "--cover-letter", str(cl),
            "--write-revision-diff",
        )
        fs_after = fs.read_bytes().decode("utf-8")
        self.assertTrue(fs_after.startswith("\ufeff"), msg="UTF-8 BOM must survive companion sync")
        self.assertIn("Short new title", fs_after)
        self.assertNotIn("Very long initial figure title with extra clauses", fs_after)
        self.assertIn("*E. coli* and *K. pneumoniae* comparison", fs_after)
        self.assertIn("Updated ED title for *E. coli*", fs_after)
        cl_after = cl.read_text(encoding="utf-8")
        self.assertIn("Short new title", cl_after)
        rev_diff = (run_d / "REVISION_DIFF.md").read_text(encoding="utf-8")
        self.assertIn("results_01", rev_diff)
        self.assertIn("Second paragraph text", rev_diff)

        # 3. Verbatim --keep-subheadings merge with CRLF vs LF trailing newline emits no bogus hunk
        v2_d = self.tmp / "v16_verb_crlf.md"
        v2_d.write_bytes(
            "# T\r\n\r\n## Results\r\n\r\n### Part A\r\n\r\nAlpha.\r\n\r\n### Part B\r\n\r\nBeta.\r\n".encode("utf-8")
        )
        v2_run = self.tmp / "v16_verb_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(v2_d), "--out", str(v2_run))
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "merge-sections",
            "--run-dir", str(v2_run), "--into", "results_01", "--from", "results_02", "--keep-subheadings",
        )
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(v2_run))
        v2_p3 = (v2_run / "context/phase3_word_diff.md").read_text(encoding="utf-8")
        self.assertIn("# Merged verbatim (no textual delta)", v2_p3)

        # 4. restore_backup catches ps.BatchRollbackError distinctly
        bk_dirs = sorted((self.tmp / "pa_backups").iterdir())
        self.assertTrue(bk_dirs)

        def _raise_rb(_items, **_kwargs):
            raise ps.BatchRollbackError(RuntimeError("disk full"), [(d, RuntimeError("restore err"))])

        with patch.object(ps, "atomic_write_batch", _raise_rb):
            ok_rb, rb_msgs = am.restore_backup(bk_dirs[-1], force=True)
        self.assertFalse(ok_rb)
        joined_rb = "\n".join(rb_msgs)
        self.assertIn("disk full", joined_rb)
        self.assertIn("PARTIAL ROLLBACK FAILURE", joined_rb)
        self.assertIn(d.name, joined_rb)

    def test_assembler_wrapped_figspec_sync_and_restore_backup_guards(self) -> None:
        import assemble_manuscript as am

        # 1. _sync_figure_spec_titles preserves wrapped body emphasis (`### Fig. 1 | **Title**` and `*Title* (panels a-b)`)
        fs_in = (
            "# Figure Spec\n\n"
            "### Fig. 1 | **Original bold title**\n- 1a: Plot.\n\n"
            "### Fig. 2 | *Original italic title (panels a–b)*\n- 2a: Scatter.\n"
        )
        fs_out, upd = am._sync_figure_spec_titles(
            fs_in,
            h1_change=None,
            fig_changes={
                "Fig. 1": ("Original bold title", "Updated bold title"),
                "Fig. 2": ("Original italic title", "Updated italic title"),
            },
        )
        self.assertEqual(upd, ["Fig. 1", "Fig. 2"])
        self.assertIn("### Fig. 1 | **Updated bold title**", fs_out)
        self.assertIn("### Fig. 2 | *Updated italic title (panels a–b)*", fs_out)

        # 2. restore_backup error guards: missing manifest, corrupt JSON, non-object/bad-list manifest,
        #    missing backup file, and restoring a deleted live file
        empty_bk = self.tmp / "bk_empty"
        empty_bk.mkdir()
        ok, msgs = am.restore_backup(empty_bk)
        self.assertFalse(ok)
        self.assertIn("not found", "\n".join(msgs))

        corrupt_bk = self.tmp / "bk_corrupt"
        corrupt_bk.mkdir()
        (corrupt_bk / "backup_manifest.json").write_text("{broken json", encoding="utf-8")
        ok, msgs = am.restore_backup(corrupt_bk)
        self.assertFalse(ok)
        self.assertIn("failed to read", "\n".join(msgs))

        for tag, payload, needle in (
            ("not_obj", json.dumps([1, 2, 3]), "expected JSON object"),
            ("bad_lists", json.dumps({"overwritten_files": "oops", "created_files": []}), "invalid file lists"),
            ("bad_entry", json.dumps({"overwritten_files": [{"source_id": "draft"}], "created_files": []}), "malformed overwritten_files"),
        ):
            bd = self.tmp / f"bk_{tag}"
            bd.mkdir()
            (bd / "backup_manifest.json").write_text(payload, encoding="utf-8")
            ok, msgs = am.restore_backup(bd)
            self.assertFalse(ok)
            self.assertIn(needle, "\n".join(msgs))

        # Missing backup file in overwritten_files
        miss_bk = self.tmp / "bk_missing_file"
        miss_bk.mkdir()
        live_target = self.tmp / "live_deleted_restore.md"
        (miss_bk / "backup_manifest.json").write_text(
            json.dumps({
                "overwritten_files": [{
                    "source_id": "draft",
                    "original_path": str(live_target),
                    "backup_file": "missing.md",
                    "pre_apply_sha256": "0" * 64,
                }],
                "created_files": [],
            }),
            encoding="utf-8",
        )
        ok, msgs = am.restore_backup(miss_bk)
        self.assertFalse(ok)
        self.assertIn("backup file missing", "\n".join(msgs))

        # Restoring a deleted live file recreates it cleanly with original bytes
        orig_bytes = b"# Restored From Deleted Live\n\nMetric 84.2%.\n"
        (miss_bk / "saved.md").write_bytes(orig_bytes)
        (miss_bk / "backup_manifest.json").write_text(
            json.dumps({
                "overwritten_files": [{
                    "source_id": "draft",
                    "original_path": str(live_target),
                    "backup_file": "saved.md",
                    "pre_apply_sha256": hashlib.sha256(orig_bytes).hexdigest(),
                    "applied_sha256": "f" * 64,
                }],
                "created_files": [],
            }),
            encoding="utf-8",
        )
        self.assertFalse(live_target.exists())
        ok, msgs = am.restore_backup(miss_bk)
        self.assertTrue(ok, msg="\n".join(msgs))
        self.assertTrue(live_target.is_file())
        self.assertEqual(live_target.read_bytes(), orig_bytes)

    def test_v161_assembler_title_sync_word_diff_and_guards(self) -> None:
        import assemble_manuscript as am

        # 1. Companion title sync: `### **Fig. 1 | Title of *E. coli***` (zero `*****` corruption!),
        #    hyphen heading `### Fig. 2 - Title`, split-bold `### **Fig. 3** | Title`, and `_has_stale_title`
        proj = self.tmp / "v161_comp_proj"
        proj.mkdir()
        d_p = proj / "draft.md"
        fs_p = proj / "FIGURE_SPEC.md"
        cl_p = proj / "COVER_LETTER.md"
        d_p.write_text(
            "# T\n\n## Results\n\n### Core\n\nSee Fig. 1, Fig. 2, and Fig. 3.\n\n"
            "## Figure Legends\n\n"
            "### **Fig. 1 | Original title of *E. coli***\nPanel a.\n\n"
            "### Fig. 2 - Original hyphen title\nPanel a.\n\n"
            "### **Fig. 3** | Original split bold title\nPanel a.\n",
            encoding="utf-8",
        )
        fs_p.write_text(
            "# Figure Spec\n\n"
            "### **Fig. 1 | Original title of *E. coli***\n- 1a: Plot.\n\n"
            "### Fig. 2 - Original hyphen title\n- 2a: Plot.\n\n"
            "### **Fig. 3** | Original split bold title\n- 3a: Plot.\n",
            encoding="utf-8",
        )
        cl_p.write_text(
            "Dear Editor,\n\nFig. 1 (Original title of *E. coli*) and Fig. 2 (Original hyphen title) lead the paper.\n",
            encoding="utf-8",
        )
        # Direct extraction check: zero trailing `**` leak
        old_extracted = am._extract_draft_fig_titles(d_p.read_text(encoding="utf-8"))
        self.assertEqual(old_extracted["Fig. 1"], "Original title of *E. coli*")
        self.assertEqual(old_extracted["Fig. 2"], "Original hyphen title")
        self.assertEqual(old_extracted["Fig. 3"], "Original split bold title")

        run_d = self.tmp / "v161_comp_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(d_p), "--figure-spec", str(fs_p), "--out", str(run_d))
        for s in self.load_manifest(run_d)["sections"]:
            if s["role"] == "figure_legends_main":
                sp = run_d / s["file"]
                txt = sp.read_text(encoding="utf-8")
                txt = txt.replace("Original title of *E. coli*", "New title of *E. coli*")
                txt = txt.replace("Original hyphen title", "New hyphen title")
                txt = txt.replace("Original split bold title", "New split bold title")
                sp.write_text(txt, encoding="utf-8")
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d))
        self.run_ok(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d),
            "--apply-staged", "--sync-companion-titles", "--figure-spec", str(fs_p), "--cover-letter", str(cl_p),
        )
        fs_after = fs_p.read_text(encoding="utf-8")
        self.assertIn("### **Fig. 1 | New title of *E. coli***", fs_after)
        self.assertNotIn("****", fs_after, msg=f"Markdown emphasis corruption in FIGURE_SPEC:\n{fs_after}")
        self.assertIn("### Fig. 2 - New hyphen title", fs_after)
        self.assertIn("### **Fig. 3** | New split bold title", fs_after)
        cl_after = cl_p.read_text(encoding="utf-8")
        self.assertIn("New title of *E. coli*", cl_after)
        self.assertIn("New hyphen title", cl_after)
        self.assertNotIn("Original title of *E. coli*", cl_after)

        # Emphasis closing before outer `(panels ...)` metadata extracts without trailing `**` and syncs cleanly
        meta_fs_in = (
            "### **Fig. 1 | Old title** (panels a–b)\n"
            "### **Fig. 2 | Old title of *E. coli*** (panels a–b)\n"
            "### Fig. 3 | **Old title** (panels a–b)\n"
        )
        self.assertEqual(
            am._extract_figspec_titles(meta_fs_in),
            {"Fig. 1": "Old title", "Fig. 2": "Old title of *E. coli*", "Fig. 3": "Old title"},
        )
        meta_fs_out, meta_upd = am._sync_figure_spec_titles(
            meta_fs_in,
            h1_change=None,
            fig_changes={
                "Fig. 1": ("Old title", "New title"),
                "Fig. 2": ("Old title of *E. coli*", "New title of *E. coli*"),
                "Fig. 3": ("Old title", "New title"),
            },
        )
        self.assertEqual(meta_upd, ["Fig. 1", "Fig. 2", "Fig. 3"])
        self.assertIn("### **Fig. 1 | New title** (panels a–b)\n", meta_fs_out)
        self.assertIn("### **Fig. 2 | New title of *E. coli*** (panels a–b)\n", meta_fs_out)
        self.assertIn("### Fig. 3 | **New title** (panels a–b)\n", meta_fs_out)

        # _has_stale_title catches stale old_t even when new_t already appears elsewhere in haystack
        self.assertTrue(am._has_stale_title("Header: New title.\nBody still cites Old title.", "Old title", "New title"))
        self.assertFalse(am._has_stale_title("Header: New title.\nBody cites New title only.", "Old title", "New title"))

        # 2. Pure paragraph split/merge emits `# (whitespace / line-break change only)` (no orphan empty `@@` hunk)
        #    in BOTH git porcelain mode AND pure-Python fallback, and multi-line Python diff balances `[-...-]/{+...+}` per line
        ws_old = self.tmp / "v161_ws_old.md"
        ws_new = self.tmp / "v161_ws_new.md"
        ws_old.write_text("First sentence. Second sentence.\n", encoding="utf-8")
        ws_new.write_text("First sentence.\n\nSecond sentence.\n", encoding="utf-8")
        wd_git = am._compact_word_diff(ws_old, ws_new, "old", "new")
        self.assertIn("# (whitespace / line-break change only)", wd_git)
        for ln in wd_git.splitlines():
            if ln.startswith("@@"):
                idx_l = wd_git.splitlines().index(ln)
                self.assertLess(idx_l + 1, len(wd_git.splitlines()))
                self.assertFalse(wd_git.splitlines()[idx_l + 1].startswith("@@"))
        with patch.object(shutil, "which", return_value=None):
            wd_py = am._compact_word_diff(ws_old, ws_new, "old", "new")
        self.assertIn("# (whitespace / line-break change only)", wd_py)

        # Multi-line replace in pure-Python word diff keeps `[-...-]` and `{+...+}` balanced on every single line
        ml_old = "Alpha old one\nBeta old two\n"
        ml_new = "Alpha new one\nBeta new two\n"
        py_ml = am._python_word_diff(ml_old, ml_new, "old", "new")
        for ln in py_ml.splitlines():
            if ln.startswith(("---", "+++", "@@")):
                continue
            self.assertEqual(ln.count("[-"), ln.count("-]"), msg=f"Unbalanced [- -] on line: {ln!r}")
            self.assertEqual(ln.count("{+"), ln.count("+}"), msg=f"Unbalanced {{+ +}} on line: {ln!r}")

        # 3. Empty `--stage-verify-shadow ""` rejected; missing manifest.json exits 1 cleanly (no traceback)
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d),
            "--stage-verify-shadow", "",
            expect_in="non-empty",
        )
        no_man = self.tmp / "v161_no_manifest"
        no_man.mkdir()
        for flag_args in (
            ("--stage-verify-shadow",),
            ("--write-audit-hashes",),
            ("--apply-staged",),
            ("--export-staged", str(self.tmp / "v161_exp_missing")),
        ):
            r_nm = self.run_fail(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(no_man), *flag_args, expect_in="ERROR:")
            self.assertNotIn("Traceback", r_nm.stderr)


class TestRenumberer(_BasePaperArchitectTest):
    # 6. Renumberer torture test: prose numbers after Note, unmentioned Note tail, thematic H2 refs, YAML/math/CI/ref-links, post-Refs
    def test_renumber_torture_notes_thematic_refs_math_yaml(self) -> None:
        paths = self._write_synthetic_bundle()
        # Inject the exact prose-number trap that broke v1 (`12,400 phages`, `2 independent cohorts`, `Notes 1 and 2`)
        d_txt = paths["draft"].read_text(encoding="utf-8")
        d_txt = d_txt.replace("[1]. Here", "[6]. Here").replace("[6].\n", "[1].\n")
        d_txt = d_txt.replace(
            "Supplementary Note 1",
            "Supplementary Note 2",
        ).replace(
            "Supplementary Note 2) [1].",
            "Supplementary Note 1) [1]. In Supplementary Note 2, 12,400 phages and 34% of hosts were screened. "
            "See Supplementary Note 1 and 2 independent cohorts. See Supplementary Notes 1 and 2.",
        )
        paths["draft"].write_text(d_txt, encoding="utf-8")
        # Add a preamble TOC citing Supplementary Notes to verify the TOC order advisory fires
        s_txt = paths["supp"].read_text(encoding="utf-8").replace(
            "# Supplementary Information\n",
            "# Supplementary Information\n\n- Supplementary Note 1 | Replicate sensitivity\n- Supplementary Note 2 | Clade catalog\n",
        )
        paths["supp"].write_text(s_txt, encoding="utf-8")

        r = self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(paths["draft"]),
            "--refs", str(paths["refs"]),
            "--supp", str(paths["supp"]),
            "--renumber-citations", "--renumber-supp-notes",
        )
        self.assertIn("BIJECTION VERIFIED", r.stdout)
        self.assertIn("NOTE BIJECTION VERIFIED", r.stdout)
        self.assertIn("ADVISORY [SUPPLEMENTARY.md]: preamble/TOC references Supplementary Note(s)", r.stdout)

        nd = paths["draft"].read_text(encoding="utf-8")
        ns = paths["supp"].read_text(encoding="utf-8")
        # Empirical numbers MUST NOT be corrupted!
        self.assertIn("In Supplementary Note 1, 12,400 phages and 34% of hosts were screened.", nd)
        self.assertIn("See Supplementary Note 2 and 2 independent cohorts.", nd)
        # Sorted "and" list (`1 and 2`, never `2 and 1`)!
        self.assertIn("See Supplementary Notes 1 and 2.", nd)
        # YAML, math, multi-backtick, ref-link, and 60-char CI MUST remain untouched!
        self.assertIn("tags: [2, 1]", nd)
        self.assertIn("$x[2] + y[1]$", nd)
        self.assertIn("$$A[2, 1] = 0$$", nd)
        self.assertIn("``foo `bar` [2]``", nd)
        self.assertIn("[Zenodo][2]", nd)
        self.assertIn("15.0 ms [12, 18].", nd)
        # Unmentioned Note 3 kept collision-free as Note 3, and Note 1/2 swapped cleanly
        self.assertIn("## Supplementary Note 1 | Tail chimaerism clade catalog", ns)
        self.assertIn("## Supplementary Note 2 | Replicate sensitivity analyses", ns)
        self.assertIn("## Supplementary Note 3 | Unmentioned archival verification", ns)
        self.assertLess(ns.index("## Supplementary Note 1"), ns.index("## Supplementary Note 2"))
        self.assertLess(ns.index("## Supplementary Note 2"), ns.index("## Supplementary Note 3"))
        # Supplement citations synced cleanly (`[6]` -> `[1]` inside Note 1!)
        self.assertIn("29 host-jump clades [1].", ns)

        # Thematic H2 headings inside REFERENCES.md MUST fail closed (never drag H2 between refs 1 & 2!)
        th_draft = self.tmp / "th_draft.md"
        th_refs = self.tmp / "th_refs.md"
        th_draft.write_text("# T\n\n## Results\n\nSecond [2] then first [1].\n", encoding="utf-8")
        th_refs.write_text("# Refs\n\n## Group A\n\n1. Alpha (2024).\n\n## Group B\n\n2. Beta (2024).\n", encoding="utf-8")
        r_th = self.run_fail(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(th_draft), "--refs", str(th_refs), "--renumber-citations")
        self.assertIn("thematic subheadings", r_th.stdout)

        # Alternate `[1]` reference format + embedded ## References followed by ## Methods (Nature order!)
        emb = self.tmp / "emb.md"
        emb.write_text(
            "# T\n\n## Results\n\nClaim B [2]. Claim A [1].\n\n"
            "## References\n\n[1] Alpha Paper (2024).\n[2] Beta Paper (2024).\n\n"
            "## Methods\n\nMethod cites Beta [2] and Alpha [1].\n",
            encoding="utf-8",
        )
        self.run_ok(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(emb), "--renumber-citations")
        emb_new = emb.read_text(encoding="utf-8")
        self.assertIn("Claim B [1]. Claim A [2].", emb_new)
        self.assertIn("[1] Beta Paper (2024).", emb_new)
        self.assertIn("[2] Alpha Paper (2024).", emb_new)
        self.assertIn("Method cites Beta [1] and Alpha [2].", emb_new)

    def test_sixth_audit_renumberer_and_parser(self) -> None:
        import _pa_shared as sh
        import check_integrity as ci
        import renumber_manuscript as rm

        # 1. _pa_shared.iter_markdown_lines comment fall-through (`--> text \`<!--\` <!-- next`, `--> \`\`\`python` non-fence, next-line fence)
        tricky = (
            "<!-- open\n"
            "end --> visible `<!--` <!-- second\n"
            "still_comment --> ```python\n"
            "## Visible after comment-closing line\n"
            "```python\n"
            "## Fake inside real fence\n"
            "```\n"
            "## Real heading\n"
        )
        parsed = list(sh.iter_markdown_lines(tricky.splitlines(keepends=True), ci._fence_toggle))
        visible = [s for _, _, s in parsed]
        self.assertTrue(any("visible" in x for x in visible))
        self.assertFalse(any("still_comment" in x for x in visible))
        self.assertTrue(any("## Visible after comment-closing line" in x for x in visible))
        self.assertFalse(any("Fake inside real fence" in x for x in visible))
        self.assertTrue(any("## Real heading" in x for x in visible))

        # 2. Single-pass _protected_spans (`<!--\n```python\n-->` AND ```` ```html\n<!--\n``` ````) + MD_REF_LINK_RE trailing `[1]` only
        prot_d = self.tmp / "prot_d.md"
        prot_s = self.tmp / "prot_s.md"
        prot_r = self.tmp / "prot_r.md"
        prot_d.write_text(
            "# T\n\n## Results\n\n"
            "<!--\n```python\n[2] Supplementary Note 2\n-->\n"
            "Real citation [2] and [Supplementary Note 2][1] link.\n\n"
            "```html\n<!--\n```\n"
            "After html fence cite [1] and Supplementary Note 1.\n\n"
            "[1]: https://example.org/note2\n",
            encoding="utf-8",
        )
        prot_s.write_text("# SI\n\n## Supplementary Note 1: One\n\nBody 1.\n\n## Supplementary Note 2: Two\n\nBody 2.\n", encoding="utf-8")
        prot_r.write_text("# References\n\n1. Watson, J. Molecular structure of nucleic acids.\n   1953. Vol 171, pp 737-738.\n2. Crick, F. Structural biology.\n", encoding="utf-8")
        # Dry-run leaves files unchanged
        orig_d_bytes = prot_d.read_bytes()
        self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(prot_d), "--supp", str(prot_s), "--refs", str(prot_r),
            "--renumber-citations", "--renumber-supp-notes", "--dry-run",
        )
        self.assertEqual(prot_d.read_bytes(), orig_d_bytes)
        # Real run renumbers citations + Notes cleanly, keeps wrapped `1953.` attached to Watson, and preserves `[1]` ref-link target!
        self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(prot_d), "--supp", str(prot_s), "--refs", str(prot_r),
            "--renumber-citations", "--renumber-supp-notes",
        )
        d_after = prot_d.read_text(encoding="utf-8")
        r_after = prot_r.read_text(encoding="utf-8")
        self.assertIn("Real citation [1] and [Supplementary Note 1][1] link.", d_after)
        self.assertIn("After html fence cite [2] and Supplementary Note 2.", d_after)
        self.assertIn("1. Crick, F. Structural biology.\n2. Watson, J. Molecular structure of nucleic acids.\n   1953. Vol 171, pp 737-738.", r_after)

        # 3. Live shared-bib --supp FAILS CLOSED on unmapped [99], while --archive warns & skips unmapped [99] and excludes archive embedded ## References!
        sb_d = self.tmp / "sb_d.md"
        sb_r = self.tmp / "sb_r.md"
        sb_s_bad = self.tmp / "sb_s_bad.md"
        sb_a = self.tmp / "sb_a.md"
        sb_d.write_text("# T\n\n## Results\n\nCite [2] then [1].\n", encoding="utf-8")
        sb_r.write_text("1. Ref Alpha.\n2. Ref Beta.\n", encoding="utf-8")
        sb_s_bad.write_text("# SI\n\n## Supplementary Note 1\n\nBad dangling cite [99].\n", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(sb_d), "--supp", str(sb_s_bad), "--refs", str(sb_r),
            "--renumber-citations",
            expect_in="unmapped",
        )
        sb_a_unm = self.tmp / "sb_a_unm.md"
        sb_a_unm.write_text("# Cut Findings\n\nCut cites [2] and stale [99].\n", encoding="utf-8")
        sb_a_emb = self.tmp / "sb_a_emb.md"
        sb_a_emb.write_text(
            "# Cut Findings\n\nCut cites [2].\n\n"
            "## References\n\n1. Embedded archive ref [2] untouched.\n",
            encoding="utf-8",
        )
        r_arc = self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(sb_d), "--refs", str(sb_r),
            "--archive", str(sb_a_unm), "--archive", str(sb_a_emb),
            "--renumber-citations",
        )
        self.assertIn("WARNING: SKIPPED citation sync for archive", r_arc.stdout)
        self.assertIn("Cut cites [2] and stale [99].", sb_a_unm.read_text(encoding="utf-8"))
        a_emb_after = sb_a_emb.read_text(encoding="utf-8")
        self.assertIn("Cut cites [1].", a_emb_after)
        self.assertIn("1. Embedded archive ref [2] untouched.", a_emb_after)

        # 4. Split Note range (`Supplementary Notes 1–3` -> `1, 2, and 4`) + leading `-->` & unclosed `<!--` on Note heading
        sp_d = self.tmp / "sp_note_d.md"
        sp_s = self.tmp / "sp_note_s.md"
        sp_d.write_text(
            "# T\n\n## Results\n\n"
            "First Supplementary Note 4, then Supplementary Notes 1–3 describe cohorts.\n",
            encoding="utf-8",
        )
        sp_s.write_text(
            "# SI\n\n"
            "<!-- wrap --> ## Supplementary Note 1: One\n\nBody 1.\n\n"
            "## Supplementary Note 2: Two <!-- open\nstill comment -->\n\nBody 2.\n\n"
            "## Supplementary Note 3: Three\n\nBody 3.\n\n"
            "## Supplementary Note 4: Four\n\nBody 4.\n",
            encoding="utf-8",
        )
        self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(sp_d), "--supp", str(sp_s), "--renumber-supp-notes",
        )
        sp_d_after = sp_d.read_text(encoding="utf-8")
        self.assertIn("First Supplementary Note 1, then Supplementary Notes 2–4 describe cohorts.", sp_d_after)
        # Direct unit check of split non-contiguous range formatting (`1–3` mapped to {1:1, 2:2, 3:4} -> `1, 2, and 4`)
        self.assertEqual(rm._format_note_list([("", 1), ("", 2), ("", 4)], "1–3"), "1, 2, and 4")
        # Also test non-contiguous split end-to-end: cite Note 3, Note 4, then Notes 1–3 -> old {3->1, 4->2, 1->3, 2->4} => `1–3` becomes [3, 4, 1] -> `1, 3, and 4`!
        sp2_d = self.tmp / "sp2_d.md"
        sp2_s = self.tmp / "sp2_s.md"
        sp2_d.write_text("# T\n\n## Results\n\nFirst Supplementary Note 3 and Supplementary Note 4, then Supplementary Notes 1–3.\n", encoding="utf-8")
        sp2_s.write_text(
            "# SI\n\n## Supplementary Note 1: A\n\nA.\n\n## Supplementary Note 2: B\n\nB.\n\n"
            "## Supplementary Note 3: C\n\nC.\n\n## Supplementary Note 4: D\n\nD.\n",
            encoding="utf-8",
        )
        self.run_ok(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(sp2_d), "--supp", str(sp2_s), "--renumber-supp-notes")
        self.assertIn("Supplementary Notes 1, 3, and 4.", sp2_d.read_text(encoding="utf-8"))

        # 5. Uncovered CLI flags: --flatten-ref-headings & --allow-no-refs-file
        fl_d = self.tmp / "fl_d.md"
        fl_r = self.tmp / "fl_r.md"
        fl_d.write_text("# T\n\n## Results\n\nCite [2] then [1].\n", encoding="utf-8")
        fl_r.write_text("# References\n\n1. Main Alpha.\n\n## Methods References\n\n2. Method Beta.\n", encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(fl_d), "--refs", str(fl_r), "--renumber-citations", "--flatten-ref-headings",
        )
        self.assertIn("1. Method Beta.", fl_r.read_text(encoding="utf-8"))
        self.assertNotIn("## Methods References", fl_r.read_text(encoding="utf-8"))
        nor_d = self.tmp / "nor_d.md"
        nor_d.write_text("# T\n\n## Results\n\nCite [2] then [1].\n", encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(nor_d), "--renumber-citations", "--allow-no-refs-file",
        )
        self.assertIn("Cite [1] then [2].", nor_d.read_text(encoding="utf-8"))

    # 6c. Seventh-audit renumberer checks: compact >=100 citation renumbering + fail-closed coverage guard
    def test_seventh_audit_compact_ge100_and_fail_closed_guard(self) -> None:
        # Build a 149-ref manuscript where ref 141 appears first, followed by compact >=100 citations,
        # table citations, spaced citations, AND thousands/CI/count brackets that MUST stay untouched.
        refs_lines = ["# References\n\n"]
        for i in range(1, 150):
            refs_lines.append(f"{i}. Author{i}, A. Distinct paper number {i} title. J. Virol. {i}, 1–10 (2024).\n")
        refs_txt = "".join(refs_lines)

        # Cite all 149 refs in an order that forces non-trivial renumbering across >=100 compact lists
        draft_txt = (
            "# Compact >=100 Citations and Count Brackets\n\n"
            "## Results\n\n"
            "First appearance cites compact high refs [141,142] and [39,101,102] and ref. [23]. "
            "Complex mixed range [4–7,21,41–45,49,105–132] follows alongside remaining citations "
            "[1–3,8–20,22,24–38], [40,46–48,50–85], and [86–100,103–104,133–140,143–149].\n\n"
            "| Regime | Source |\n|---|---|\n| Core | [109,110] |\n| LOPO [23] | [141,142] |\n\n"
            "Non-citation literals preserved: cohort counts [1,005], array [1,200, 1,450], "
            "95% CI [1, 2], and legend `CB2` = Topology/LOPO [2] and `CB23` = Topology/LOPO [23].\n"
        )
        supp_txt = (
            "# Supplementary Information\n\n"
            "## Supplementary Note 1 | Shared Bib Check\n\n"
            "Shared bibliography cites [141,142] and [39,101,102], while keeping [1,005] and `CB2` = Topology/LOPO [2].\n"
        )

        d_p = self.tmp / "c149_draft.md"
        r_p = self.tmp / "c149_refs.md"
        s_p = self.tmp / "c149_supp.md"
        d_p.write_text(draft_txt, encoding="utf-8")
        r_p.write_text(refs_txt, encoding="utf-8")
        s_p.write_text(supp_txt, encoding="utf-8")

        res = self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(d_p), "--refs", str(r_p), "--supp", str(s_p), "--renumber-citations",
        )
        self.assertIn("BIJECTION VERIFIED", res.stdout)
        new_d = d_p.read_text(encoding="utf-8")
        new_r = r_p.read_text(encoding="utf-8")
        new_s = s_p.read_text(encoding="utf-8")
        # Old [141,142] became [1,2] (or [1–2]) and Author141 moved to slot 1; old [39,101,102] became [3–5]
        self.assertIn("1. Author141, A.", new_r)
        self.assertIn("2. Author142, A.", new_r)
        self.assertIn("3. Author39, A.", new_r)
        self.assertIn("4. Author101, A.", new_r)
        self.assertIn("5. Author102, A.", new_r)
        self.assertIn("6. Author23, A.", new_r)
        self.assertIn("ref. [6]", new_d)
        # Non-citation thousands/CI/count brackets completely untouched in both draft and supp
        for lit in ("[1,005]", "[1,200, 1,450]", "95% CI [1, 2]", "`CB2` = Topology/LOPO [2]", "`CB23` = Topology/LOPO [23]", "| LOPO [23] |"):
            self.assertIn(lit, new_d)
        self.assertIn("[1,005]", new_s)
        self.assertIn("`CB2` = Topology/LOPO [2]", new_s)
        self.assertNotIn("[141,142]", new_s)
        # Verify check_integrity reports 149/149 sequential with 0 uncited and 0 out-of-order
        ci_cites = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--preflight", "--json",
            "--new", str(d_p), "--refs", str(r_p),
        )["citations"]
        self.assertEqual(ci_cites["new_unique"], 149)
        self.assertEqual(ci_cites["uncited_refs"], [])
        self.assertEqual(ci_cites["out_of_order_first_appearance"], [])

        # Fail-closed abort on unmapped citation-like brackets (`[1; 2]` and word-attached `studies[1–60]`)
        # without modifying live files
        bad_refs = self.tmp / "fc_refs.md"
        bad_refs.write_text("".join(f"{i}. Ref{i}.\n" for i in range(1, 71)), encoding="utf-8")

        bad_semi = self.tmp / "fc_semi.md"
        semi_orig = "# T\n\n## Results\n\nValid [2] and [1], plus unmapped semicolon cite [1; 2].\n"
        bad_semi.write_text(semi_orig, encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(bad_semi), "--refs", str(bad_refs), "--renumber-citations",
            expect_in="bracket-coverage guard",
        )
        self.assertEqual(bad_semi.read_text(encoding="utf-8"), semi_orig)

        bad_att = self.tmp / "fc_att.md"
        att_orig = "# T\n\n## Results\n\nValid [2] and [1], plus wide attached studies[1–60].\n"
        bad_att.write_text(att_orig, encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(bad_att), "--refs", str(bad_refs), "--renumber-citations",
            expect_in="bracket-coverage guard",
        )
        self.assertEqual(bad_att.read_text(encoding="utf-8"), att_orig)

        # Fail-closed abort on unmapped citation-like bracket inside live shared-bib --supp companion
        good_d = self.tmp / "fc_good_d.md"
        good_d.write_text("# T\n\n## Results\n\nValid [2] then [1].\n", encoding="utf-8")
        bad_s = self.tmp / "fc_bad_s.md"
        bad_s_orig = "# SI\n\n## Supplementary Note 1\n\nCompanion unmapped [1; 2].\n"
        bad_s.write_text(bad_s_orig, encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(good_d), "--refs", str(bad_refs), "--supp", str(bad_s), "--renumber-citations",
            expect_in="bracket-coverage guard",
        )
        self.assertEqual(good_d.read_text(encoding="utf-8"), "# T\n\n## Results\n\nValid [2] then [1].\n")
        self.assertEqual(bad_s.read_text(encoding="utf-8"), bad_s_orig)

    def test_v16_renumberer_lcms_notes_s_and_guards(self) -> None:
        # 1. LC/MS [2] and WGS/PCR [1] renumber end-to-end + flush-left wrapped year `1995.` in REFERENCES.md!
        d = self.tmp / "v16_rn_draft.md"
        r = self.tmp / "v16_rn_refs.md"
        d.write_text(
            "# T\n\n## Results\n\n"
            "Proteomics by LC/MS [2] complemented WGS/PCR [1] and cryo-EM/NMR [2].\n",
            encoding="utf-8",
        )
        r.write_text(
            "# References\n\n"
            "1. Alpha, A. Genomic screening across isolates. Nature 375, 10–15\n"
            "1995.\n"
            "2. Beta, B. Mass spectrometry atlas. Science 380, 20–25 (2024).\n",
            encoding="utf-8",
        )
        self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(d), "--refs", str(r), "--renumber-citations",
        )
        d_after = d.read_text(encoding="utf-8")
        self.assertIn("LC/MS [1]", d_after)
        self.assertIn("WGS/PCR [2]", d_after)
        self.assertIn("cryo-EM/NMR [1]", d_after)
        r_after = r.read_text(encoding="utf-8")
        self.assertIn("1. Beta, B.", r_after)
        self.assertIn("2. Alpha, A.", r_after)
        self.assertIn("1995.", r_after)

        # 2. Note S1 / Notes S1-S3 + ## Note S2 headings renumber cleanly; omitting --supp fails closed unless --allow-no-supp-file
        d_ns = self.tmp / "v16_ns_draft.md"
        s_ns = self.tmp / "v16_ns_supp.md"
        d_ns_orig = "# T\n\n## Results\n\nFirst see Note S2, then Notes S1–S2, and all Notes S1–S3.\n"
        s_ns_orig = (
            "# SI\n\n## Note S1 | Beta analysis\n\nBeta body.\n\n"
            "## Note S2 | Alpha analysis\n\nAlpha body.\n\n"
            "## Note S3 | Gamma analysis\n\nGamma body.\n"
        )
        d_ns.write_text(d_ns_orig, encoding="utf-8")
        s_ns.write_text(s_ns_orig, encoding="utf-8")
        # Omitting --supp fails closed
        self.run_fail(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(d_ns), "--renumber-supp-notes",
            expect_in="--allow-no-supp-file",
        )
        # With --allow-no-supp-file (dry-run) succeeds
        self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(d_ns), "--renumber-supp-notes", "--allow-no-supp-file", "--dry-run",
        )
        # Real renumbering with --supp swaps Note S2 -> Note S1 and Note S1 -> Note S2
        self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(d_ns), "--supp", str(s_ns), "--renumber-supp-notes",
        )
        d_ns_after = d_ns.read_text(encoding="utf-8")
        s_ns_after = s_ns.read_text(encoding="utf-8")
        self.assertIn("First see Note S1", d_ns_after)
        self.assertIn("Notes S1 and S2", d_ns_after)
        self.assertIn("Notes S1–S3", d_ns_after)
        self.assertIn("## Note S1 | Alpha analysis", s_ns_after)
        self.assertIn("## Note S2 | Beta analysis", s_ns_after)
        self.assertIn("## Note S3 | Gamma analysis", s_ns_after)

        # 3. Lettered `Supplementary Note 2a` aborts fail-closed!
        d_let = self.tmp / "v16_let_draft.md"
        s_let = self.tmp / "v16_let_supp.md"
        d_let.write_text("# T\n\n## Results\n\nSee Supplementary Note 2a and Supplementary Note 1.\n", encoding="utf-8")
        s_let.write_text("# SI\n\n## Supplementary Note 1 | A\n\nA.\n\n## Supplementary Note 2 | B\n\nB.\n", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(d_let), "--supp", str(s_let), "--renumber-supp-notes",
            expect_in=("unparseable", "lettered", "2a"),
        )

    def test_v161_renumberer_fail_closed_and_missing_file_guards(self) -> None:
        # 1. --supp with 0 parsed H2/H3 Note headings (`#### Supplementary Note 1`, `## S1:`) fails closed
        #    without modifying files, unless --allow-no-supp-file is explicitly passed
        d_p = self.tmp / "v161_rn_draft.md"
        s_p = self.tmp / "v161_rn_supp_h4.md"
        d_orig = "# T\n\n## Results\n\nFirst see Supplementary Note 2 then Supplementary Note 1.\n"
        s_orig = "# SI\n\n#### Supplementary Note 1: Alpha\n\nAlpha.\n\n#### Supplementary Note 2: Beta\n\nBeta.\n"
        d_p.write_text(d_orig, encoding="utf-8")
        s_p.write_text(s_orig, encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(d_p), "--supp", str(s_p), "--renumber-supp-notes",
            expect_in="failed to parse any H2/H3 Supplementary Note headings",
        )
        self.assertEqual(d_p.read_text(encoding="utf-8"), d_orig)
        self.assertEqual(s_p.read_text(encoding="utf-8"), s_orig)

        # Explicit --allow-no-supp-file permits dry-run/override
        self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(d_p), "--supp", str(s_p), "--renumber-supp-notes", "--allow-no-supp-file", "--dry-run",
        )

        # 2. Missing --draft / --refs / --supp / --archive exit 1 cleanly with ERROR: (no traceback)
        miss = self.tmp / "v161_missing_file.md"
        for bad_args in (
            ("--draft", str(miss), "--renumber-citations"),
            ("--draft", str(d_p), "--refs", str(miss), "--renumber-citations"),
            ("--draft", str(d_p), "--supp", str(miss), "--renumber-supp-notes"),
            ("--draft", str(d_p), "--archive", str(miss), "--renumber-citations"),
        ):
            r_miss = self.run_fail(PA_SCRIPTS / "renumber_manuscript.py", *bad_args, expect_rc=1, expect_in="ERROR:")
            self.assertNotIn("Traceback", r_miss.stderr)

class TestAuditAndIntegrity(_BasePaperArchitectTest):
    # 7. audit_numbers --strict-architect & check_integrity (--old-refs, --section-check, short-draft guard)
    def test_strict_architect_and_integrity_modes(self) -> None:
        paths = self._write_synthetic_bundle()

        # 7a. Mutating 84.2% -> 84.7% when 84.2% also exists in SUPPLEMENTARY.md:
        # --strict-conservation exits 0, but --strict-architect MUST EXIT 1!
        mut = self.tmp / "mutated_draft.md"
        mut.write_text(paths["draft"].read_text(encoding="utf-8").replace("84.2%", "84.7%"), encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "audit_numbers.py", "--strict-conservation",
            "--old", str(paths["draft"]), "--new", str(mut),
            "--old-supp", str(paths["supp"]), "--supp", str(paths["supp"]),
        )
        self.run_fail(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect",
            "--old", str(paths["draft"]), "--new", str(mut),
            "--old-supp", str(paths["supp"]), "--supp", str(paths["supp"]),
            expect_in="84.7%",
            msg="--strict-architect failed to block mutated 84.7%!",
        )

        # Promoting 91.5% from SUPPLEMENTARY.md -> --strict-architect MUST PASS (exit 0)!
        promo = self.tmp / "promo_draft.md"
        promo.write_text(paths["draft"].read_text(encoding="utf-8").replace("Fig. 2a", "reaching 91.5% in external validation, Fig. 2a"), encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect",
            "--old", str(paths["draft"]), "--new", str(promo),
            "--old-supp", str(paths["supp"]), "--supp", str(paths["supp"]),
        )

        # 7b. check_integrity --old-refs passes after citation gap compaction ([1, 3] -> [1, 2])!
        d_old = self.tmp / "d_old.md"
        r_old = self.tmp / "r_old.md"
        d_new = self.tmp / "d_new.md"
        r_new = self.tmp / "r_new.md"
        d_old.write_text("# T\n\n## Results\n\nAlpha [1] and Gamma [3].\n", encoding="utf-8")
        r_old.write_text("1. Alpha paper.\n2. Uncited Beta.\n3. Gamma paper.\n", encoding="utf-8")
        d_new.write_text("# T\n\n## Results\n\nAlpha [1] and Gamma [2].\n", encoding="utf-8")
        r_new.write_text("1. Alpha paper.\n2. Gamma paper.\n3. Uncited Beta.\n", encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "check_integrity.py",
            "--old", str(d_old), "--new", str(d_new),
            "--old-refs", str(r_old), "--refs", str(r_new),
        )

        # 7c. check_integrity --section-check: fails on unbalanced backtick, passes cleanly on `### Methods comparison...`
        sec_ok = self.tmp / "sec_ok.md"
        sec_ok.write_text("### Methods comparison of embeddings\n\nEmbedding accuracy reached 84.2% [5].\n", encoding="utf-8")
        r_sok = self.run_ok(PA_SCRIPTS / "check_integrity.py", "--section-check", "--new", str(sec_ok))
        self.assertNotIn("0 body words", r_sok.stdout)
        self.assertNotIn("Out-of-order", r_sok.stdout)

        sec_bad = self.tmp / "sec_bad.md"
        sec_bad.write_text("### Results\n\nBroken `backtick here.\n", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "check_integrity.py", "--section-check", "--new", str(sec_bad),
            expect_in="backtick",
        )

        # 7d. Short standalone Abstract (<5 sentences) does NOT false-trigger /paper-architect advisory in preflight!
        short_abs = self.tmp / "short_abs.md"
        short_abs.write_text("## Abstract\n\nAcross 12,400 genomes, 44 HMMs, 19 clades, and 5 folds, accuracy hit 84.2% (95% CI 82.1–86.3%).\n", encoding="utf-8")
        r_abs = self.run_ok(PA_SCRIPTS / "check_integrity.py", "--preflight", "--new", str(short_abs))
        self.assertNotIn("CONSIDER /paper-architect", r_abs.stdout)

    def test_sixth_audit_audit_numbers_science(self) -> None:
        import audit_numbers as an

        # 1. --old-is-archive + --show-all on modified CUT_FINDINGS.md with ISO timestamp, blockquote Date, Archived on, restore stub
        arch_old = self.tmp / "arch6_old.md"
        arch_new = self.tmp / "arch6_new.md"
        arch_old.write_text(
            "# Cut Findings\n\n"
            "- **Date:** 2026-12-06T14:30:00.123+00:00\n"
            "> **Date:** 2026-12-05\n"
            "Archived on 2026-12-04.\n\n"
            "Accuracy was 73.4%.\n",
            encoding="utf-8",
        )
        arch_new.write_text(
            "# Cut Findings\n\n"
            "- **T-ID:** T01 restored to results_01 | **Date:** 2026-12-07\n\n"
            "Accuracy was 73.4%.\n",
            encoding="utf-8",
        )
        r_oia = self.run_ok(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect", "--old-is-archive", "--show-all",
            "--old", str(arch_old), "--new", str(arch_new),
        )
        self.assertIn("ARCHIVED", r_oia.stdout.upper())

        # 2. ± / \pm / +/- and sci-notation range propagation + scientific notation fixes + attached units + decade age ranges
        sci_old = self.tmp / "sci6_old.md"
        sci_new = self.tmp / "sci6_new.md"
        sci_old.write_text(
            "# Sci\n\n## Results\n\n"
            "Mean was 84.2 ± 1.3% (range 1.2–3.4 × 10⁻⁵; 3.4 ± 0.5-fold; delta +/-0.05). "
            "Product 10⁻³ × 10⁻² and 10^3×10^4 and 2^-5 and $1.4 \\cdot 10^{-5}$ and 1.4 · 10⁻⁵ and $10^{ -5 }$. "
            "Lengths 10–50kbp, 10Mbp, 3Gbp, 10keV, 20dB, 50mW, 10µA, 12kJ, 400kcal, 5kN, 14days, 6wks, 2yrs. "
            "Patients in their 40s-50s vs controls 40s-50s.\n",
            encoding="utf-8",
        )
        sci_new.write_text(
            "# Sci\n\n## Results\n\n"
            "Mean was 84.2% ± 1.3% (range 1.2×10^-5 to 3.4×10^-5; 3.4-fold ± 0.5-fold; delta ±0.05). "
            "Product 10^-3 × 10^-2 and 10^3 × 10^4 and 2^-5 and 1.4e-5 and 1.4e-5 and 1e-5. "
            "Lengths 10kbp to 50kbp, 10Mbp, 3Gbp, 10keV, 20dB, 50mW, 10µA, 12kJ, 400kcal, 5kN, 14days, 6wks, 2yrs. "
            "Controls 40s-50s.\n",
            encoding="utf-8",
        )
        self.run_ok(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect", "--strict-no-add",
            "--old", str(sci_old), "--new", str(sci_new),
        )
        # Verify bare `40s-50s` never yields negative `-50s`, `±` spreads `%`/`-fold`, and attached units are extracted
        toks_sci = set(an.extract_numbers_with_context(sci_old.read_text(encoding="utf-8")).keys())
        for expected_tok in ("84.2%", "1.3%", "1.2e-5", "3.4e-5", "3.4x", "0.5x", "10kbp", "50kbp", "10Mbp", "3Gbp", "10keV", "20dB", "50mW", "10µA", "12kJ", "400kcal", "5kN", "14days", "6wks", "2yrs"):
            self.assertIn(expected_tok, toks_sci)
        self.assertNotIn("-50s", toks_sci)

        # 3. find_partial_count_drops: moved-paragraph filtering + locations + highest-precision tie-break + archive_higher_match
        pd_old = self.tmp / "pd6_old.md"
        pd_new = self.tmp / "pd6_new.md"
        pd_arch_old = self.tmp / "pd6_arch_old.md"
        pd_arch_new = self.tmp / "pd6_arch_new.md"
        pd_old.write_text(
            "# T\n\n## Results\n\n"
            "First cohort achieved 0.50 accuracy and 0.5 recall.\n\n"
            "Second cohort achieved 0.50 accuracy in independent validation.\n",
            encoding="utf-8",
        )
        pd_new.write_text(
            "# T\n\n## Results\n\n"
            "First cohort achieved 0.50 accuracy and 0.5 recall. Restored 84.2%.\n",
            encoding="utf-8",
        )
        pd_arch_old.write_text("# Cut\n\nArchived exact 84.18%.\n", encoding="utf-8")
        pd_arch_new.write_text("# Cut\n\n- **T-ID:** T01 restored to results_01 | **Date:** 2026-12-06\n", encoding="utf-8")
        pd_rep = self.run_json(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect", "--json",
            "--old", str(pd_old), "--new", str(pd_new),
            "--old-archive", str(pd_arch_old), "--archive", str(pd_arch_new),
        )
        drops = pd_rep["conservation"]["partial_count_drops"]
        self.assertTrue(any(d["token"] == "0.50" and d.get("locations") for d in drops), msg=f"Unexpected partial drops: {drops}")
        added = pd_rep["conservation"]["added_or_mutated"]
        rest_84 = next(item for item in added if item["token"] == "84.2%")
        self.assertTrue(rest_84.get("from_old_archive"))
        self.assertEqual(rest_84.get("archive_higher_match"), "84.18%")
        self.assertTrue(rest_84.get("archive_contexts"))

    def test_sixth_audit_check_integrity_verifiers(self) -> None:
        import check_integrity as ci

        # 1. Leading-comment headings (`<!-- c --> ## References` / `## Methods` / `## Results`)
        lc_txt = (
            "# T\n\n<!-- a --> ## Results\n\nBody prose with 84.2% [1].\n\n"
            "<!-- b --> ## Methods\n\nMethods text.\n\n"
            "<!-- c --> ## References\n\n1. Alpha (2024).\n"
        )
        self.assertEqual(ci.parse_citations(lc_txt), [1])
        self.assertIn("Body prose", "\n".join(p for _, p in ci.body_lines_with_numbers(lc_txt)))
        self.assertNotIn("Methods text", "\n".join(p for _, p in ci.body_lines_with_numbers(lc_txt)))

        # 2. DOI + title-anchored Kuhn bipartite citation matching:
        #    (a) author expansion + preprint->journal + wrapped continuation + trailing ### Reference Notes -> PASS
        c_old = self.tmp / "c6_old.md"
        c_new = self.tmp / "c6_new.md"
        r_old = self.tmp / "r6_old.md"
        r_new = self.tmp / "r6_new.md"
        c_old.write_text("# T\n\n## Results\n\nCites [1], [2], and [3].\n", encoding="utf-8")
        c_new.write_text("# T\n\n## Results\n\nCites [1], [2], and [3].\n", encoding="utf-8")
        r_old.write_text(
            "# References\n\n"
            "1. Smith et al. Protein language models decode phage receptor specificity.\n"
            "   bioRxiv (2023). doi:10.1101/2023.01.001\n"
            "2. Doe, J. Structural viromics of tail fibres. Nature 600, 1–10 (2024).\n"
            "3. Doe, J. Structural viromics of tail fibres in marine phages. Nature 601, 11–20 (2024).\n\n"
            "### Reference Notes\n\nAll DOIs verified.\n",
            encoding="utf-8",
        )
        # Swap 2<->3 (greedy slot-steal trap!) and expand authors + promote preprint->journal on #1
        r_new.write_text(
            "# References\n\n"
            "1. Smith, A., Jones, B., Lee, C. & Patel, D. Protein language models decode phage receptor specificity.\n"
            "   Nature Biotechnology 42, 100–110 (2024). doi:10.1101/2023.01.001\n"
            "2. Doe, J. Structural viromics of tail fibres in marine phages. Nature 601, 11–20 (2024).\n"
            "3. Doe, J. Structural viromics of tail fibres. Nature 600, 1–10 (2024).\n",
            encoding="utf-8",
        )
        kuhn_rep = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--json",
            "--old", str(c_old), "--new", str(c_new), "--old-refs", str(r_old), "--refs", str(r_new),
        )
        self.assertEqual(kuhn_rep["blockers"], [])
        self.assertNotIn("_first_heading", json.dumps(kuhn_rep))

        #    (b) Consortium title swap (same 12 authors, different title) -> MUST BLOCK!
        con_authors = "Alpha, A., Beta, B., Gamma, G., Delta, D., Epsilon, E., Zeta, Z., Eta, H., Theta, T., Iota, I., Kappa, K., Lambda, L., Mu, M."
        r_con_old = self.tmp / "r6_con_old.md"
        r_con_new = self.tmp / "r6_con_new.md"
        r_con_old.write_text(f"1. {con_authors} Pan-phylum phage receptor atlas. Nature 600, 1 (2024).\n", encoding="utf-8")
        r_con_new.write_text(f"1. {con_authors} Global soil fungal metabolomics survey. Nature 600, 50 (2024).\n", encoding="utf-8")
        c_con = self.tmp / "c6_con.md"
        c_con.write_text("# T\n\n## Results\n\nCite [1].\n", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "check_integrity.py",
            "--old", str(c_con), "--new", str(c_con), "--old-refs", str(r_con_old), "--refs", str(r_con_new),
            expect_in="BLOCKER",
        )

        # 3. Supplementary Note 2.1 does NOT clobber Note 2; H1/H4 Note headings recognized
        nm = ci._extract_supp_note_body_map(
            "# Supplementary Note 1: Alpha\n\nAlpha body.\n\n"
            "## Supplementary Note 2: Beta\n\nBeta body.\n\n"
            "### Supplementary Note 2.1: Sub-beta\n\nSub-beta body.\n\n"
            "#### Supplementary Note 3: Gamma\n\nGamma body.\n"
        )
        self.assertEqual(set(nm.keys()), {"Supplementary Note 1", "Supplementary Note 2", "Supplementary Note 3"})
        self.assertIn("beta", nm["Supplementary Note 2"][0])

        # 4. Non-mutating --section-check (`-->### Methods comparison`, broken [99]/Supp BLOCKER, no `(pre-existing)` tag, --show-all)
        sec_lead = self.tmp / "sec6_lead.md"
        sec_lead.write_text("<!-- c --> ### Methods comparison of models\n\nAccuracy was 84.2% [1] (Supplementary Note 1).\n", encoding="utf-8")
        self.run_ok(PA_SCRIPTS / "check_integrity.py", "--section-check", "--show-all", "--new", str(sec_lead), "--refs", str(r_con_old))
        sec_brk = self.tmp / "sec6_brk.md"
        sec_brk.write_text("### Results\n\nUsed RBP before receptor-binding protein (RBP). Broken [99] and Supplementary Note 9.\n", encoding="utf-8")
        s_one = self.tmp / "s6_one.md"
        s_one.write_text("# SI\n\n## Supplementary Note 1\n\nOnly one.\n", encoding="utf-8")
        r_sb = self.run_fail(
            PA_SCRIPTS / "check_integrity.py", "--section-check", "--new", str(sec_brk),
            "--refs", str(r_con_old), "--supp", str(s_one),
            expect_in="BLOCKER",
        )
        self.assertIn("[99]", r_sb.stdout)
        self.assertIn("Supplementary Note 9", r_sb.stdout)
        self.assertNotIn("(pre-existing)", r_sb.stdout)

        # 5. Nested :::: fenced div + ::: $$ reset in body_only=False + $$ skipped in iter_paragraphs(body_only=True)
        div_txt = (
            "# T\n\n## Results\n\n"
            "::::outer\n:::inner\n$$\nx = 1\n:::\nStill inside outer—ignored.\n::::\n\n"
            "$$\ny = 2\n$$\n\n"
            "Real paragraph—dash.\n"
        )
        self.assertEqual(ci.count_em_dashes_prose(div_txt, body_only=True)[0], 1)
        # With body_only=False, `:::` resets unclosed `$$` inside `:::inner` so BOTH outer-div and body em-dashes are counted (not swallowed!)
        self.assertEqual(ci.count_em_dashes_prose(div_txt, body_only=False)[0], 2)
        body_paras = [p for _, p in ci.iter_paragraphs(div_txt, body_only=True)]
        self.assertFalse(any("y = 2" in p for p in body_paras))

        # 6. BARE_URL_RE quote exclusion, unified _mask_non_acronym_markup in UBD, Note S1, reversed Figs. 3–1, Fig. 0, malformed table suppression, pruned allowlist
        self.assertEqual(ci.BARE_URL_RE.findall('<a href="https://example.org/p">link</a>'), ["https://example.org/p"])
        ubd_clean = "# T\n\n## Results\n\nTemplate {{FOO}} and &AMP; and <SUP>2</SUP> before foo bar (FOO).\n"
        self.assertEqual(ci.find_used_before_defined(ubd_clean, {"FOO": ubd_clean.index("(FOO)")}), [])
        self.assertEqual(ci.extract_xref_bases("# T\n\n## Results\n\nSee Note S1, Figs. 3–1, and Fig. 0.\n"), {"Supplementary Note 1", "Fig. 3", "Fig. 1"})
        self.assertIn("Fig.", ci.find_out_of_order_xrefs("# T\n\n## Results\n\nSee Figs. 3–1.\n"))
        mal_t = "# T\n\n## Results\n\n| A | B |\n|---|---|\n| broken `cell |\n"
        hyg = ci.check_hygiene(mal_t, mal_t)
        self.assertTrue(hyg["malformed_tables"])
        self.assertEqual(hyg["markup_unbalanced"], [])
        for pruned in ("PHAGE", "HOST", "LEDGER", "AUTHOR", "MAJOR", "MINOR", "SENT"):
            self.assertNotIn(pruned, ci._UNDEF_ACR_ALLOWLIST)

    def test_paper_polish_audit_verifier_fixes(self) -> None:
        import check_integrity as ci

        # 1. Markdown `---` section horizontal rules MUST NOT count as ai_tell_hits or force Pass 2 FULL!
        hr_d = self.tmp / "hr_polish.md"
        hr_d.write_text(
            "# Study\n\n## Abstract\n\nClean summary.\n\n---\n\n"
            "## Introduction\n\nClean intro.\n\n---\n\n"
            "## Results\n\nClean result.\n\n---\n\n"
            "## Discussion\n\nClean discussion.\n",
            encoding="utf-8",
        )
        hr_rep = self.run_json(PA_SCRIPTS / "check_integrity.py", "--preflight", "--json", "--new", str(hr_d))
        self.assertEqual(hr_rep["hygiene"]["ai_tell_hits"], [])
        self.assertTrue(hr_rep["preflight_recommendations"]["pass2_humanizer"].startswith("SURGICAL_OR_SKIP"))

        # 2. check_template_tokens(): math-embedded `$n = {{n_total}}$`, repeated `2 -> 1` drop, and `--old-supp` partial drop warning
        tm_old = self.tmp / "tm_old.template.md"
        tm_new_ok = self.tmp / "tm_new_ok.template.md"
        tm_new_pdrop = self.tmp / "tm_new_pdrop.template.md"
        tm_new_mathdrop = self.tmp / "tm_new_mathdrop.template.md"
        tm_supp = self.tmp / "tm_supp.template.md"
        tm_old.write_text(
            "# T\n\n## Abstract\n\nAUROC {{auroc}} ($n = {{n_total}}$).\n\n"
            "## Results\n\nAUROC {{auroc}} using `{{cli}}` and $\\hat{{y}}$ and $x_{{i}}$.\n",
            encoding="utf-8",
        )
        tm_new_ok.write_text(
            "# T\n\n## Abstract\n\nAUROC {{auroc}} ($n = {{n_total}}$).\n\n"
            "## Results\n\nAUROC {{auroc}} using `{{other_cli}}` and $\\mathrm{{kg}}$.\n",
            encoding="utf-8",
        )
        tm_new_pdrop.write_text(
            "# T\n\n## Abstract\n\nAUROC dropped ($n = {{n_total}}$).\n\n"
            "## Results\n\nAUROC {{auroc}}.\n",
            encoding="utf-8",
        )
        tm_new_mathdrop.write_text(
            "# T\n\n## Abstract\n\nAUROC {{auroc}} ($n = 100$).\n\n"
            "## Results\n\nAUROC {{auroc}}.\n",
            encoding="utf-8",
        )
        tm_supp.write_text("# SI\n\n## Supplementary Note 1\n\nAUROC {{auroc}} ($n = {{n_total}}$).\n", encoding="utf-8")
        # Math placeholder conserved & LaTeX `\hat{{y}}`/`\mathrm{{kg}}` ignored -> PASS
        self.run_ok(PA_SCRIPTS / "check_integrity.py", "--old", str(tm_old), "--new", str(tm_new_ok))
        # Dropping `$n = {{n_total}}$` -> BLOCKED!
        self.run_fail(PA_SCRIPTS / "check_integrity.py", "--old", str(tm_old), "--new", str(tm_new_mathdrop), expect_in="{{n_total}}")
        # Dropping 1 of 2 `{{auroc}}` in single-draft mode -> BLOCKED!
        self.run_fail(PA_SCRIPTS / "check_integrity.py", "--old", str(tm_old), "--new", str(tm_new_pdrop), expect_in="{{auroc}}")
        # Dropping `{{auroc}}` from draft completely when already in `--old-supp` -> emits explicit partial_dropped_tokens warning with draft_zeroed=True!
        tm_draft_zero = self.tmp / "tm_draft_zero.template.md"
        tm_draft_zero.write_text("# T\n\n## Abstract\n\nSummary ($n = {{n_total}}$).\n", encoding="utf-8")
        dz_rep = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--json",
            "--old", str(tm_old), "--new", str(tm_draft_zero),
            "--old-supp", str(tm_supp), "--supp", str(tm_supp),
        )
        pds = dz_rep["template_tokens"]["partial_dropped_tokens"]
        self.assertTrue(any(p["token"] == "{{auroc}}" and p["draft_zeroed"] for p in pds), msg=f"Got: {pds}")

        # 3. audit_numbers.py --strict-no-add catches sig-fig stripping (`0.50` -> `0.5`, `3.00%` -> `3%`, `0.00` -> `0`)
        #    while allowing `1e-5` <-> `0.00001`, `10–20%` <-> `10 to 20%`, and `3.4–8.6-fold` <-> `3.4 to 8.6-fold`!
        sf_old = self.tmp / "sf_old.md"
        sf_bad = self.tmp / "sf_bad.md"
        sf_ok = self.tmp / "sf_ok.md"
        sf_old.write_text("# T\n\n## Results\n\nScore 0.50, gain 3.00%, bias 0.00, P = 1e-5, range 10–20%, 3.4–8.6-fold.\n", encoding="utf-8")
        sf_bad.write_text("# T\n\n## Results\n\nScore 0.5, gain 3%, bias 0, P = 0.00001, range 10 to 20%, 3.4 to 8.6-fold.\n", encoding="utf-8")
        sf_ok.write_text("# T\n\n## Results\n\nScore 0.50, gain 3.00%, bias 0.00, P = 0.00001, range 10 to 20%, 3.4 to 8.6-fold.\n", encoding="utf-8")
        self.run_ok(PA_SCRIPTS / "audit_numbers.py", "--strict-no-add", "--old", str(sf_old), "--new", str(sf_ok))
        r_sf_fail = self.run_fail(
            PA_SCRIPTS / "audit_numbers.py", "--strict-no-add", "--json", "--old", str(sf_old), "--new", str(sf_bad),
            expect_in="sigfig_changes",
        )
        sf_toks = {x["old_token"] for x in json.loads(r_sf_fail.stdout)["conservation"]["sigfig_changes"]}
        self.assertEqual(sf_toks, {"0.50", "3.00%", "0.00"})
        # --strict-architect still allows precision equivalence (`0.50` -> `0.5`)
        self.run_ok(PA_SCRIPTS / "audit_numbers.py", "--strict-architect", "--old", str(sf_old), "--new", str(sf_bad))

        # 4. Inline HTML `<div align="center">` ignored in UK/US spelling; `### Methods comparison` inside `## Results` NOT skipped as non-body!
        html_uk = (
            '# T\n\n## Results\n\n<div align="center">The centre showed clear colour.</div>\n\n'
            '### Methods comparison of classifiers\n\nAccuracy reached 84.2%—with one em dash.\n\n'
            '### Methods\n\nSkipped standalone H3 methods—dash.\n'
        )
        hyg_uk = ci.check_hygiene(html_uk, html_uk)
        self.assertEqual(hyg_uk["mixed_uk_us_spelling"], [])
        self.assertEqual(hyg_uk["em_dashes_body_new"], 1)
        self.assertGreater(hyg_uk["density"]["body_words"], 8)

        # 5. Same-basename Supplements get disambiguated labels AND Extended Data targets defined in `--supp` are validated!
        s_dir1 = self.tmp / "part1"
        s_dir2 = self.tmp / "part2"
        s_dir1.mkdir()
        s_dir2.mkdir()
        si1 = s_dir1 / "SI.md"
        si2 = s_dir2 / "SI.md"
        si1.write_text("# SI 1\n\n## Extended Data Table 1 | Cohorts\n\n| A | B |\n|---|---|\n| 1 |\n", encoding="utf-8")
        si2.write_text("# SI 2\n\n## Supplementary Note 1\n\nBroken `backtick here.\n", encoding="utf-8")
        ed_d = self.tmp / "ed_draft.md"
        ed_d.write_text("# T\n\n## Results\n\nSee Extended Data Table 1 and Extended Data Table 9.\n", encoding="utf-8")
        ed_rep = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--preflight", "--json",
            "--new", str(ed_d), "--supp", str(si1), "--supp", str(si2),
        )
        self.assertIn("Extended Data Table 9", ed_rep["cross_references"]["missing_supp_targets"])
        supp_files_seen = {
            x.get("file") for x in (ed_rep["supp_integrity"]["malformed_tables"] + ed_rep["supp_integrity"]["markup_unbalanced"])
        }
        self.assertEqual(supp_files_seen, {"part1/SI.md", "part2/SI.md"})

        # 6. Second paper-polish audit regressions:
        #    (a) Math-embedded binary-op / script / italic / quoted placeholders extracted while `\frac{{a}}{{b}}` & `\hat{{y}}` stripped
        tok_mix = ci.extract_template_tokens(
            "# T\n\n## Results\n\n"
            "Prose _{{n_total}}_ and `{{code_ignore}}` and `$x {{in_code}}$`. "
            "Math $x \\approx {{val}}$, $P \\le {{p_cut}}$, $4.2 \\pm {{sd}}$, $2 \\times {{fold}}$, "
            "$10^{{exp}}$, $n_{{cohort}}$, $\\text{``a''} = {{qval}} \\text{``b''}$, "
            "$\\frac{{a}}{{b}}$, $\\frac{1}{{n}}$, $\\hat{{y}}$, $x_{{i}}$, $10^{{-5}}$.\n"
        )
        self.assertEqual(
            set(tok_mix.keys()),
            {"{{n_total}}", "{{val}}", "{{p_cut}}", "{{sd}}", "{{fold}}", "{{exp}}", "{{cohort}}", "{{qval}}"},
        )
        self.assertEqual(ci._count_inline_numbers("Model $\\hat{{y}}$ achieved 84.2%."), 1)

        #    (b) Fabricated `{{typo}}` on previously non-templated draft caught; pre-existing `--old-archive` cannot mask draft drop;
        #        structural macro drop NOT double-reported in partial_dropped_tokens
        fab_tpl = ci.check_template_tokens("# T\n\nPlain text.\n", "# T\n\nPlain text {{typo}}.\n")
        self.assertEqual(fab_tpl["novel_tokens"], ["{{typo}}"])
        pre_arch = ci.check_template_tokens(
            "# T\n\nValue {{m}}.\n", "# T\n\nValue gone.\n",
            old_archive_files=[("CUT.md", "# Cut\n\nOld {{m}}.\n")],
            archive_files=[("CUT.md", "# Cut\n\nOld {{m}}.\n")],
        )
        self.assertEqual(pre_arch["dropped_tokens"], ["{{m}}"])
        self.assertEqual(pre_arch["archived_in_cut"], [])
        no_dbl = ci.check_template_tokens(
            "# T\n\n{{fig:1}}\n", "# T\n\nRemoved.\n",
            old_supp_files=[("S.md", "{{fig:1}}\n")],
            supp_files=[("S.md", "{{fig:1}}\n")],
        )
        self.assertIn("{{fig:1}}", no_dbl["dropped_tokens"])
        self.assertEqual(no_dbl["partial_dropped_tokens"], [])

        #    (c) audit_numbers.py: unescaped _{1,2} fixed, partial sig-fig shift caught, non-range `to` prose preserved,
        #        `10–20k` <-> `10 to 20k`, negative sci-range `from -1.2 to -0.5 × 10^-3`, `\cite[p. 12]{k}` & `\textbf{45.2}\%`
        import audit_numbers as an
        for rx in (an._RANGE_FOLD_ENDASH_RE, an._RANGE_FOLD_HYPHEN_RE, an._RANGE_UNIT_ENDASH_RE, an._RANGE_UNIT_HYPHEN_RE):
            self.assertNotIn("_(1, 2)", rx.pattern)
        toks_id = set(an.extract_numbers_with_context("Id 10–20%_foo and 2–5-fold_change and 10–20kb_bar.").keys())
        self.assertFalse(toks_id & {"10%", "20%", "2x", "5x", "10kb", "20kb"}, msg=f"Unexpected unit propagation: {toks_id}")
        # Under the k-fold CV context guard, `5-fold CV` intentionally stays scalar `"5"` (not `"5x"`)
        self.assertEqual(
            sorted(an.extract_numbers_with_context("We compared 10 to 20% and applied 2 to 5-fold CV.").keys()),
            ["10", "2", "20%", "5"],
        )
        self.assertEqual(
            sorted(an.extract_numbers_with_context("From 10 to 20k and 2 to 5h and from -1.2 to -0.5 × 10^-3.").keys()),
            ["-0.5e-3", "-1.2e-3", "10k", "20k", "2h", "5h"],
        )
        self.assertEqual(
            sorted(an.extract_numbers_with_context(r"See \cite[p. 12]{jones2021} with \textbf{45.2}\% accuracy.").keys()),
            ["45.2%"],
        )
        psf_old = self.tmp / "psf_old.md"
        psf_new = self.tmp / "psf_new.md"
        psf_old.write_text("# T\n\n## Results\n\nAbstract 0.50 and Results 0.50.\n", encoding="utf-8")
        psf_new.write_text("# T\n\n## Results\n\nAbstract 0.50 and Results 0.5.\n", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "audit_numbers.py", "--strict-no-add", "--json", "--old", str(psf_old), "--new", str(psf_new),
            expect_in="sigfig_changes",
        )

        #    (d) `_HTML_ANY_TAG_RE` does not swallow `<y + 1 ... a>` inequalities in spelling or acronym checks
        ineq_txt = (
            "# T\n\n## Results\n\n"
            "The `x<y + 1` check sets color while `a>b` sets colour. "
            "For $x<n + 1$ we saw color, and for $y>0$ colour. "
            "For k<n samples, ZXYWV was observed when m>0.\n"
        )
        hyg_ineq = ci.check_hygiene(ineq_txt, ineq_txt)
        self.assertTrue(hyg_ineq["mixed_uk_us_spelling"])
        self.assertEqual([x["acronym"] for x in ci.extract_undefined_acronyms(ineq_txt, {})], ["ZXYWV"])

        #    (e) H3 prose headings (`### Methods-based`, `### Ethics considerations`, `### Data availability bottlenecks`) stay in body;
        #        exact `# Methods` and `### Methods ###` skipped
        h3_txt = (
            "# Study\n\n## Results\n\n"
            "### Methods-based comparison\n\nBody one—dash.\n\n"
            "### Ethics considerations\n\nBody two—dash.\n\n"
            "### Data availability bottlenecks limit generalization\n\nBody three—dash.\n\n"
            "### Methods ###\n\nSkipped H3—dash.\n"
        )
        self.assertEqual(ci.count_em_dashes_prose(h3_txt, body_only=True)[0], 3)
        h1_txt = "# Methods for phage analysis\n\nTitle body—dash.\n\n# Methods\n\nSkipped H1—dash.\n"
        self.assertEqual(ci.count_em_dashes_prose(h1_txt, body_only=True)[0], 1)

        #    (f) Split draft+supp Extended Data Figs no false positive + uppercase/paired ED definitions + deep same-basename labels
        ed_split_d = self.tmp / "ed_split_d.md"
        ed_split_s = self.tmp / "ed_split_s.md"
        ed_split_d.write_text(
            "# T\n\n## Results\n\nSee Extended Data Fig. 1 and Extended Data Fig. 2 and Extended Data Table 1.\n\n"
            "## Extended Data Figure Legends\n\n**Extended Data Fig. 2.** Draft-defined ED fig.\n",
            encoding="utf-8",
        )
        ed_split_s.write_text(
            "# SI\n\n## EXTENDED DATA FIG. 1 | Supp ED fig\n\nDetails.\n\n"
            "**Extended Data Fig. 1 and Extended Data Table 1.** Paired summary.\n",
            encoding="utf-8",
        )
        self.run_ok(
            PA_SCRIPTS / "check_integrity.py",
            "--old", str(ed_split_d), "--new", str(ed_split_d), "--supp", str(ed_split_s),
        )
        deep1 = self.tmp / "a" / "si" / "SI.md"
        deep2 = self.tmp / "b" / "si" / "SI.md"
        deep1.parent.mkdir(parents=True)
        deep2.parent.mkdir(parents=True)
        deep1.write_text("# SI A\n\nBroken `tick1.\n", encoding="utf-8")
        deep2.write_text("# SI B\n\nBroken `tick2.\n", encoding="utf-8")
        deep_files = {x.get("file") for x in self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--preflight", "--json",
            "--new", str(ed_split_d), "--supp", str(deep1), "--supp", str(deep2),
        )["supp_integrity"]["markup_unbalanced"]}
        self.assertEqual(deep_files, {"a/si/SI.md", "b/si/SI.md"})

    # 7e. Seventh-audit citation parser & thousands/count-bracket acceptance/rejection matrix
    def test_seventh_audit_citation_parser_thousands_and_count_brackets(self) -> None:
        import audit_numbers as an
        import check_integrity as ci

        # ACCEPTED citation brackets
        accepted_cases = [
            ("39,101,102", "previous work", ".", 149, [39, 101, 102]),
            ("39,101,102", "previous work ", ".", 149, [39, 101, 102]),
            ("40,103,104", "phage taxonomy ", ".", 149, [40, 103, 104]),
            (
                "4–7,21,41–45,49,105–132",
                "broad survey ",
                ".",
                149,
                [4, 5, 6, 7, 21, 41, 42, 43, 44, 45, 49, *range(105, 133)],
            ),
            ("12,134,135", "studies ", ".", 149, [12, 134, 135]),
            ("141,142", "models ", ".", 149, [141, 142]),
            ("109,110", "| ", " |", 149, [109, 110]),
            ("23", "see ref. ", ".", 149, [23]),
            ("23", "prior studies ", ".", 149, [23]),
            ("121", "Noonan et al. ", ".", 149, [121]),
        ]
        for grp, before, after, max_ref, expected in accepted_cases:
            got = ci._parse_valid_cite_group(grp, before, after, max_ref=max_ref)
            self.assertEqual(got, expected, msg=f"Expected ACCEPT for [{grp}] with before={before!r}, after={after!r}")

        # REJECTED thousands, spaced arrays, non-ascending, out-of-range, and count-label brackets
        rejected_cases = [
            ("1,005", "cohort size ", ".", 149),
            ("10,000", "genomes ", ".", 149),
            ("1,000–2,000", "range ", ".", 149),
            ("1,000, 2,000", "thresholds ", ".", 149),
            ("1,200–1,450", "window ", ".", 149),
            ("1,200, 1,450", "counts ", ".", 149),
            ("500, 1,200", "counts ", ".", 149),
            ("1,234", "genomes ", ".", 149),      # exceeds max_ref=149
            ("1,234", "", ".", None),              # standalone (empty before)
            ("234,100", "counts ", ".", None),     # space-preceded non-ascending
            ("23", "`CB23` = Topology/LOPO ", ";", 149),
            ("23", "CB23 = Topology/LOPO ", ";", 149),
            ("18", "LG18 = Cross-viral-genus LOGO ", ";", 149),
            ("20", "M20 = Breadth meta ", ";", 149),
            ("23", "Topology/LOPO ", ".", 149),
            ("23", "| LOPO ", " |", 149),
            ("23", "Flags: LOPO ", ".", 149),
        ]
        for grp, before, after, max_ref in rejected_cases:
            got = ci._parse_valid_cite_group(grp, before, after, max_ref=max_ref)
            self.assertIsNone(got, msg=f"Expected REJECT for [{grp}] with before={before!r}, after={after!r}, got {got!r}")

        # End-to-end stripping + parse_citations + audit_numbers check (no bogus `39101102` or `49105`)
        doc = (
            "# T\n\n## Results\n\n"
            "Evidence [39,101,102] and [4–7,21,41–45,49,105–132] and [141,142] and ref. [23].\n\n"
            "| Regime | Ref |\n|---|---|\n| LOPO [23] | [109,110] |\n\n"
            "Counts [1,005], [10,000], [1,200, 1,450], [1,234], [234,100], and CB23 = Topology/LOPO [23].\n"
        )
        cites = set(ci.parse_citations(doc, max_ref=149))
        for expected_id in (39, 101, 102, 4, 7, 21, 41, 45, 49, 105, 132, 141, 142, 109, 110, 23):
            self.assertIn(expected_id, cites)
        self.assertNotIn(234, cites)
        self.assertNotIn(100, cites)
        nums = set(an.extract_numbers_with_context(doc).keys())
        self.assertIn("1005", nums)
        self.assertIn("10000", nums)
        self.assertIn("1200", nums)
        self.assertIn("1450", nums)
        self.assertIn("1234", nums)
        self.assertNotIn("39101102", nums)
        self.assertNotIn("49105", nums)

    # 7f. Seventh-audit check_integrity cadence metrics, POST_ARCHITECT_RESTORE, Main legend thresholds,
    #     --section-check on Backmatter/Legends, and PHROG acronym double-bug
    def test_seventh_audit_cadence_restore_legends_section_check_and_phrog(self) -> None:
        import check_integrity as ci

        # 1. Cadence metrics + POST_ARCHITECT_RESTORE trigger vs non-trigger
        staccato_txt = (
            "# Cadence Study\n\n## Results\n\n"
            "Phage genomes vary widely across ecosystems. "                                    # 6w (<=14, <=18, <=20)
            "Tail fibers mediate early host adsorption. "                                      # 6w
            "Structural folding separates major receptor classes. "                            # 6w -> choppy triplet #1
            "We trained models across diverse bacterial hosts. "                               # 7w (all 4 within ±4w -> uniform run #1)
            "Accuracy remained stable under held-out clade splits (n = 12) (Fig. 1) (P = 0.01).\n\n"  # >=3 total parens
            "Second paragraph uses crisp short statements. "                                   # 6w
            "Receptor switching tracks envelope composition closely. "                         # 6w
            "Control splits confirmed low leakage rates. "                                     # 6w -> choppy triplet #2
            "External cohorts validated this primary trend.\n"                                 # 6w -> uniform run #2
        )
        dens = ci.compute_density(staccato_txt)
        self.assertGreaterEqual(dens["pct_short_le20"], 40.0)
        self.assertGreaterEqual(dens["short_le14_count"], 8)
        self.assertEqual(dens["choppy_le18_triplets"], 2)
        self.assertEqual(dens["uniform_runs"], 2)
        self.assertEqual(dens["heavy_total_paren_sents"], 1)

        stac_p = self.tmp / "staccato.md"
        stac_p.write_text(staccato_txt, encoding="utf-8")
        r_stac_txt = self.run_ok(PA_SCRIPTS / "check_integrity.py", "--preflight", "--new", str(stac_p))
        self.assertIn("Cadence:", r_stac_txt.stdout)
        self.assertIn("POST_ARCHITECT_RESTORE", r_stac_txt.stdout)
        stac_rep = self.run_json(PA_SCRIPTS / "check_integrity.py", "--preflight", "--json", "--new", str(stac_p))
        recs = stac_rep["preflight_recommendations"]
        self.assertTrue(recs["pass1_sciwrite"].startswith("POST_ARCHITECT_RESTORE"))
        self.assertTrue(recs["pass2_humanizer"].startswith("POST_ARCHITECT_RESTORE"))
        self.assertIsNotNone(recs["cadence_restore_advisory"])
        self.assertIn("POST_ARCHITECT_RESTORE", recs["cadence_restore_advisory"])

        # When pass2_humanizer is already FULL (body em-dash present), pass1 & cadence_restore_advisory still emit POST_ARCHITECT_RESTORE
        stac_em_p = self.tmp / "staccato_em.md"
        stac_em_p.write_text(staccato_txt.replace("across ecosystems.", "across—ecosystems."), encoding="utf-8")
        recs_em = json.loads(
            self.run_ok(PA_SCRIPTS / "check_integrity.py", "--preflight", "--json", "--new", str(stac_em_p)).stdout
        )["preflight_recommendations"]
        self.assertTrue(recs_em["pass1_sciwrite"].startswith("POST_ARCHITECT_RESTORE"))
        self.assertTrue(recs_em["pass2_humanizer"].startswith("FULL"))
        self.assertIn("POST_ARCHITECT_RESTORE", recs_em["cadence_restore_advisory"])

        # Non-trigger on <5-sentence short draft, standalone Abstract, and normal varied-cadence draft
        short_p = self.tmp / "short_4sent.md"
        short_p.write_text(
            "# Short\n\n## Results\n\nOne short line. Two short line. Three short line. Four short line.\n",
            encoding="utf-8",
        )
        recs_short = json.loads(
            self.run_ok(PA_SCRIPTS / "check_integrity.py", "--preflight", "--json", "--new", str(short_p)).stdout
        )["preflight_recommendations"]
        self.assertIsNone(recs_short["cadence_restore_advisory"])
        self.assertNotIn("POST_ARCHITECT_RESTORE", recs_short["pass1_sciwrite"])

        abs_only_p = self.tmp / "abs_only.md"
        abs_only_p.write_text(
            "## Abstract\n\n"
            "Short sentence one. Short sentence two. Short sentence three. "
            "Short sentence four. Short sentence five. Short sentence six.\n",
            encoding="utf-8",
        )
        recs_abs = json.loads(
            self.run_ok(PA_SCRIPTS / "check_integrity.py", "--preflight", "--json", "--new", str(abs_only_p)).stdout
        )["preflight_recommendations"]
        self.assertIsNone(recs_abs["cadence_restore_advisory"])

        varied_p = self.tmp / "varied.md"
        varied_p.write_text(
            "# Varied\n\n## Results\n\n"
            "Across twelve independent viral collections representing broad taxonomic diversity, structural embeddings separated host genera cleanly while controlling for sequence similarity and sampling depth across all cohorts. "
            "Tail swaps drove jumps. "
            "Furthermore, when we stratified predictions by bacterial envelope architecture and restricted evaluation to strictly held-out genera without shared reference relatives, cross-family accuracy stayed strong across both Gram-positive and Gram-negative hosts. "
            "Additional control evaluations excluding paralogous receptor clusters confirmed that classification performance did not stem from sequence memorization, phylogenetic leakage, or uneven database coverage across sampling campaigns. "
            "Taken together, these orthogonal validation experiments indicate that folded receptor geometry provides a transferable structural signal for inferring host range across uncultured bacteriophage lineages.\n",
            encoding="utf-8",
        )
        recs_var = json.loads(
            self.run_ok(PA_SCRIPTS / "check_integrity.py", "--preflight", "--json", "--new", str(varied_p)).stdout
        )["preflight_recommendations"]
        self.assertIsNone(recs_var["cadence_restore_advisory"])
        self.assertNotIn("POST_ARCHITECT_RESTORE", recs_var["pass1_sciwrite"])

        # 2. Main figure legend thresholds: 240w PASS, 285w soft WARN (exit 0), 305w hard FAIL (exit 1 on --section-check),
        #    plus ED legend 320w non-interference
        leg_240 = self.tmp / "leg_240.md"
        leg_285 = self.tmp / "leg_285.md"
        leg_305 = self.tmp / "leg_305.md"
        leg_ed_320 = self.tmp / "leg_ed_320.md"
        leg_240.write_text("## Main Figure Legends\n\n" + self._make_legend("**Fig. 1 | Clean title.**", 240), encoding="utf-8")
        leg_285.write_text("## Main Figure Legends\n\n" + self._make_legend("**Fig. 1 | Crowded title.**", 285), encoding="utf-8")
        leg_305.write_text("## Main Figure Legends\n\n" + self._make_legend("**Fig. 1 | Overcap title.**", 305), encoding="utf-8")
        leg_ed_320.write_text(
            "## Extended Data Figure Legends\n\n" + self._make_legend("**Extended Data Fig. 1 | Long ED title.**", 320),
            encoding="utf-8",
        )

        j240 = self.run_json(PA_SCRIPTS / "check_integrity.py", "--section-check", "--json", "--new", str(leg_240))
        self.assertEqual(j240["verdict"], "PASS")
        self.assertEqual(j240["hygiene"]["main_figure_legends"]["crowded_276_300w"], [])
        self.assertEqual(j240["hygiene"]["main_figure_legends"]["over_300w"], [])

        # Default --section-check enforces Hard Invariants ONLY (no cap-25 soft-warn / density / cadence noise)
        j285 = self.run_json(PA_SCRIPTS / "check_integrity.py", "--section-check", "--json", "--new", str(leg_285))
        self.assertEqual(j285["schema_version"], 2)
        self.assertEqual(j285["verdict"], "PASS")
        self.assertEqual(j285["warnings"], [])
        self.assertFalse(j285["include_style_diagnostics"])
        self.assertIsNone(j285["style_diagnostics"])
        self.assertEqual(len(j285["hygiene"]["main_figure_legends"]["crowded_276_300w"]), 1)
        self.assertEqual(j285["hygiene"]["main_figure_legends"]["over_300w"], [])
        t285 = self.run_ok(PA_SCRIPTS / "check_integrity.py", "--section-check", "--new", str(leg_285))
        self.assertIn("=== HARD INVARIANTS ===", t285.stdout)
        for soft_tok in ("STYLE DIAGNOSTICS", "nums/sent", "Cadence:", "crowded (276–300w"):
            self.assertNotIn(soft_tok, t285.stdout)

        # Opting in via --include-style-diagnostics exposes legend soft-warn in style_diagnostics & warnings
        j285_st = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--section-check", "--include-style-diagnostics", "--json", "--new", str(leg_285),
        )
        self.assertEqual(j285_st["verdict"], "PASS_WITH_WARNINGS")
        self.assertTrue(j285_st["include_style_diagnostics"])
        self.assertIsNotNone(j285_st["style_diagnostics"])
        self.assertEqual(len(j285_st["style_diagnostics"]["legend_soft_warnings"]["main"]), 1)
        self.assertEqual(j285_st["hard_invariants"]["verdict"], "PASS")
        self.assertEqual(j285_st["hard_invariants"]["warnings"], [])
        self.assertTrue(any("crowded (276–300w" in w for w in j285_st["warnings"]))

        r305 = self.run_fail(
            PA_SCRIPTS / "check_integrity.py", "--section-check", "--json", "--new", str(leg_305),
            expect_in="exceed 300w hard cap",
        )
        j305 = json.loads(r305.stdout)
        self.assertEqual(j305["verdict"], "FAIL")
        self.assertEqual(len(j305["hygiene"]["main_figure_legends"]["over_300w"]), 1)

        # Preflight reports verdict=FAIL for >300w while keeping diagnostic exit 0; audit mode blocks newly >300w
        self.assertEqual(self.run_json(PA_SCRIPTS / "check_integrity.py", "--preflight", "--json", "--new", str(leg_305))["verdict"], "FAIL")
        self.run_fail(
            PA_SCRIPTS / "check_integrity.py", "--old", str(leg_240), "--new", str(leg_305),
            expect_in="exceed 300w hard cap",
        )
        # Pre-existing unchanged >300w in audit mode stays non-blocking (preexisting)
        self.assertTrue(self.run_json(PA_SCRIPTS / "check_integrity.py", "--json", "--old", str(leg_305), "--new", str(leg_305))["preexisting"])

        # Extended Data legend (320w) is NOT flagged as Main figure legend and passes --section-check!
        jed320 = self.run_json(PA_SCRIPTS / "check_integrity.py", "--section-check", "--json", "--new", str(leg_ed_320))
        self.assertEqual(jed320["verdict"], "PASS")
        self.assertEqual(jed320["warnings"], [])
        self.assertIsNone(jed320["style_diagnostics"])
        self.assertEqual(jed320["hygiene"]["main_figure_legends"]["legends"], [])
        self.assertGreater(jed320["hygiene"]["density"]["body_words"], 300)

        # 3. `--section-check` on `## Data availability` Backmatter & Main/ED Legends:
        #    Default enforces Hard Invariants ONLY (catches mixed_uk_us_spelling, suppresses >60w/em-dash/AI tells);
        #    --include-style-diagnostics opts into style_diagnostics (>60w, em_dashes, spaced_en_dashes, ai_tell_hits).
        gt60_line = " ".join(f"item{i}" for i in range(1, 65)) + "."
        bm_soft = self.tmp / "sec_backmatter_soft_only.md"
        bm_soft.write_text(
            "## Data availability\n\n"
            "We delve into pivotal archival color datasets—with spaced – en dash.\n\n"
            f"{gt60_line}\n\n"
            "## References\n\n1. Embedded ref with em—dash must stay skipped.\n",
            encoding="utf-8",
        )
        j_bm_soft = self.run_json(PA_SCRIPTS / "check_integrity.py", "--section-check", "--json", "--new", str(bm_soft))
        self.assertEqual(j_bm_soft["verdict"], "PASS")
        self.assertEqual(j_bm_soft["warnings"], [])
        self.assertIsNone(j_bm_soft["style_diagnostics"])

        bm_chk = self.tmp / "sec_backmatter.md"
        bm_chk.write_text(
            "## Data availability\n\n"
            "We delve into pivotal archival color and colour datasets—with spaced – en dash.\n\n"
            f"{gt60_line}\n\n"
            "## References\n\n1. Embedded ref with em—dash must stay skipped.\n",
            encoding="utf-8",
        )
        j_bm = self.run_json(PA_SCRIPTS / "check_integrity.py", "--section-check", "--json", "--new", str(bm_chk))
        self.assertEqual(j_bm["verdict"], "PASS_WITH_WARNINGS")
        self.assertIsNone(j_bm["style_diagnostics"])
        self.assertEqual(len(j_bm["warnings"]), 1)
        self.assertIn("Mixed UK/US spelling", j_bm["warnings"][0])
        self.assertTrue(j_bm["hygiene"]["mixed_uk_us_spelling"])

        j_bm_st = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--section-check", "--include-style-diagnostics", "--json", "--new", str(bm_chk),
        )
        self.assertEqual(j_bm_st["verdict"], "PASS_WITH_WARNINGS")
        self.assertIsNotNone(j_bm_st["style_diagnostics"])
        self.assertGreater(j_bm_st["style_diagnostics"]["density"]["body_words"], 70)
        self.assertEqual(len(j_bm_st["style_diagnostics"]["cadence"]["body_sentences_gt_60w"]), 1)
        self.assertEqual(j_bm_st["style_diagnostics"]["em_dashes"]["body_new"], 1)  # embedded ## References em-dash skipped!
        self.assertEqual(j_bm_st["style_diagnostics"]["spaced_en_dashes"]["body"], 1)
        self.assertTrue(j_bm_st["style_diagnostics"]["ai_tell_hits"])
        self.assertGreaterEqual(len(j_bm_st["style_diagnostics"]["advisories"]), 4)
        self.assertEqual(len(j_bm_st["hard_invariants"]["warnings"]), 1)

        for fname, hdr in (
            ("sec_legend_main.md", "**Fig. 1 | Legend defects.**"),
            ("sec_legend_ed.md", "**Extended Data Fig. 1 | ED legend defects.**"),
        ):
            leg_chk = self.tmp / fname
            leg_chk.write_text(
                "![Fig. 1](fig1.png)\n\n"
                "{{fig:1}}\n\n"
                f"{hdr} This legend delves into pivotal color and colour bars—with spaced – dash. "
                f"{gt60_line}\n",
                encoding="utf-8",
            )
            j_lg = self.run_json(PA_SCRIPTS / "check_integrity.py", "--section-check", "--json", "--new", str(leg_chk))
            self.assertEqual(j_lg["verdict"], "PASS_WITH_WARNINGS")
            self.assertIsNone(j_lg["style_diagnostics"])
            self.assertEqual(len(j_lg["warnings"]), 1)
            self.assertIn("Mixed UK/US spelling", j_lg["warnings"][0])
            self.assertTrue(j_lg["hygiene"]["mixed_uk_us_spelling"])

            j_lg_st = self.run_json(
                PA_SCRIPTS / "check_integrity.py", "--section-check", "--include-style-diagnostics", "--json", "--new", str(leg_chk),
            )
            self.assertEqual(j_lg_st["verdict"], "PASS_WITH_WARNINGS")
            self.assertIsNotNone(j_lg_st["style_diagnostics"])
            self.assertGreater(j_lg_st["style_diagnostics"]["density"]["body_words"], 70)
            self.assertEqual(len(j_lg_st["style_diagnostics"]["cadence"]["body_sentences_gt_60w"]), 1)
            self.assertEqual(j_lg_st["style_diagnostics"]["em_dashes"]["body_new"], 1)
            self.assertEqual(j_lg_st["style_diagnostics"]["spaced_en_dashes"]["body"], 1)
            self.assertTrue(j_lg_st["style_diagnostics"]["ai_tell_hits"])

        # 4. PHROG acronym double-bug fix
        good_phrog = (
            "# T\n\n## Results\n\n"
            "Annotations used Prokaryotic Virus Remote Homologous Groups (PHROG) profiles. "
            "Later PHROG clusters (PHROG 37889) were inspected alongside Protenix alignment (Protenix-MSA) "
            "and probabilistic (PROB) models.\n"
        )
        defs_ok = ci.extract_defined_acronyms(good_phrog)
        self.assertIn("PHROG", defs_ok)
        self.assertIn("Protenix-MSA", defs_ok)
        self.assertIn("PROB", defs_ok)
        self.assertEqual(ci.find_used_before_defined(good_phrog, defs_ok), [])
        self.assertEqual(ci.extract_undefined_acronyms(good_phrog, defs_ok), [])

        # Reject `(PHROG 37889)`, verbatim echoes, non-pure transposed `(PHROG = 5)`, and low-initial transposed `Single longword (SLDW)`
        for bad_txt, bad_acr in (
            ("# T\n\n## Results\n\nCluster hits (PHROG 37889) appeared.\n", "PHROG"),
            ("# T\n\n## Results\n\nPHROG PeiP/PeiW (PHROG) appeared.\n", "PHROG"),
            ("# T\n\n## Results\n\nPHROG family (PHROG = 37889) appeared.\n", "PHROG"),
            ("# T\n\n## Results\n\nProkaryotic Virus Remote Homologous Groups (PHROG = 5) appeared.\n", "PHROG"),
            ("# T\n\n## Results\n\nSingle longword (SLDW) appeared.\n", "SLDW"),
        ):
            self.assertNotIn(
                bad_acr,
                ci.extract_defined_acronyms(bad_txt),
                msg=f"Must reject false definition of {bad_acr} in: {bad_txt!r}",
            )

    # 7g. Seventh-audit audit_numbers checks: k-fold context guard, --figure-spec, lexical-overlap collisions,
    #     --strict-partial-drops, and --ic-resolutions + --numbers-registry
    def test_seventh_audit_numbers_kfold_figspec_collisions_partial_and_ic(self) -> None:
        import audit_numbers as an

        # 1. k-fold context guard: non-multiplicative CV/degeneracy/GC/constraint/stratified vs multiplicative fold-changes
        non_mult_txt = (
            "We ran 5-fold CV, 5-fold cluster cross-validation, 4-fold degenerate sites, "
            "0-fold constraint, 4-fold GC, 0- and 4-fold degenerate codons, 2–5-fold CV, "
            "2-5-fold stratified splits, and **5-fold** CV."
        )
        nm_toks = set(an.extract_numbers_with_context(non_mult_txt).keys())
        self.assertFalse(nm_toks & {"0x", "2x", "4x", "5x"}, msg=f"Unexpected fold->x normalization: {nm_toks}")
        self.assertTrue({"0", "2", "4", "5"}.issubset(nm_toks))

        mult_txt = (
            "We observed 3.4-fold enrichment, 5-fold enrichment in CV, 2.5-fold higher GC, "
            "and 2.3-, 3.4-, and 4.5-fold gain."
        )
        m_toks = set(an.extract_numbers_with_context(mult_txt).keys())
        for tok in ("3.4x", "5x", "2.5x", "2.3x", "4.5x"):
            self.assertIn(tok, m_toks, msg=f"Multiplicative {tok} missing from {m_toks}")

        # 2. --figure-spec explicit provenance pool (distinct from --supp) + accepted by --strict-architect
        fs_old = self.tmp / "fs_old.md"
        fs_new = self.tmp / "fs_new.md"
        fs_spec = self.tmp / "fs_spec.md"
        fs_old.write_text("# T\n\n## Results\n\nReceptor accuracy was 84.2% and burst latency 17.4 ms.\n", encoding="utf-8")
        fs_new.write_text("# T\n\n## Results\n\nReceptor accuracy was 84.2% and plaque diameter 2.6 mm.\n", encoding="utf-8")
        fs_spec.write_text(
            "# Figure Spec\n\n"
            "### Fig. 1 | Receptor kinetics\n"
            "- Panel a: burst latency 17.42 ms and plaque diameter 2.61 mm across assays.\n",
            encoding="utf-8",
        )
        c_fs = self.run_json(
            PA_SCRIPTS / "audit_numbers.py",
            "--strict-architect", "--show-all", "--json",
            "--old", str(fs_old), "--new", str(fs_new), "--figure-spec", str(fs_spec),
        )["conservation"]
        self.assertTrue(c_fs["figure_spec_enabled"])
        self.assertFalse(c_fs["supp_archive_enabled"])
        self.assertEqual(c_fs["archived_in_supp"], 0)
        self.assertEqual(c_fs["archived_in_figure_spec_rounded_count"], 1)
        self.assertEqual(c_fs["unaccounted_count"], 0)
        added_26 = next(x for x in c_fs["added_or_mutated"] if x["token"] == "2.6")
        self.assertTrue(added_26["in_figure_spec"])
        self.assertFalse(added_26["in_supp"])
        self.assertEqual(added_26["figure_spec_higher_match"], "2.61")
        # Text output tags `[in figure spec]`
        r_fs_txt = self.run_ok(
            PA_SCRIPTS / "audit_numbers.py",
            "--strict-architect", "--old", str(fs_old), "--new", str(fs_new), "--figure-spec", str(fs_spec),
        )
        self.assertIn("[in figure spec", r_fs_txt.stdout)

        # 3. Lexical-overlap collision warning: unrelated `0.393` (lysis latency) vs `0.3927` (modularity)
        col_old = self.tmp / "col_old.md"
        col_new = self.tmp / "col_new.md"
        col_supp_bad = self.tmp / "col_supp_bad.md"
        col_supp_good = self.tmp / "col_supp_good.md"
        col_old.write_text("# T\n\n## Results\n\nPlaque lysis latency coefficient reached 0.393 across temperate phages.\n", encoding="utf-8")
        col_new.write_text("# T\n\n## Results\n\nPlaque lysis latency stayed consistent across temperate phages.\n", encoding="utf-8")
        col_supp_bad.write_text("# SI\n\n## Supplementary Note 1\n\nBipartite community network modularity Q equaled 0.3927.\n", encoding="utf-8")
        col_supp_good.write_text("# SI\n\n## Supplementary Note 1\n\nPlaque lysis latency coefficient equaled 0.3927 in temperate phages.\n", encoding="utf-8")

        c_col_bad = self.run_json(
            PA_SCRIPTS / "audit_numbers.py", "--json",
            "--old", str(col_old), "--new", str(col_new), "--supp", str(col_supp_bad),
        )["conservation"]
        self.assertGreaterEqual(c_col_bad["lexical_collision_warnings_count"], 1)
        self.assertTrue(c_col_bad["archived_in_supp_rounded"][0]["lexical_overlap_warning"])
        r_col_bad_txt = self.run_ok(
            PA_SCRIPTS / "audit_numbers.py",
            "--old", str(col_old), "--new", str(col_new), "--supp", str(col_supp_bad),
        )
        self.assertIn("WARNING: Lexical-overlap collisions", r_col_bad_txt.stdout)

        c_col_good = self.run_json(
            PA_SCRIPTS / "audit_numbers.py", "--json",
            "--old", str(col_old), "--new", str(col_new), "--supp", str(col_supp_good),
        )["conservation"]
        self.assertEqual(c_col_good["lexical_collision_warnings_count"], 0)
        self.assertFalse(c_col_good["archived_in_supp_rounded"][0]["lexical_overlap_warning"])

        # 4. `--strict-partial-drops`: fail on `NOT in supp` vs pass when cleanly archived in `--supp`
        pd_old = self.tmp / "pd_old.md"
        pd_new = self.tmp / "pd_new.md"
        pd_supp = self.tmp / "pd_supp.md"
        pd_old.write_text("# T\n\n## Results\n\nCohort A tested 19 phyla.\n\nCohort B tested 19 phyla.\n", encoding="utf-8")
        pd_new.write_text("# T\n\n## Results\n\nCohort A tested 19 phyla.\n\nCohort B remained consistent.\n", encoding="utf-8")
        pd_supp.write_text("# SI\n\n## Supplementary Note 1\n\nCohort B tested 19 phyla.\n", encoding="utf-8")

        r_pd_fail = self.run_fail(
            PA_SCRIPTS / "audit_numbers.py", "--strict-partial-drops", "--json",
            "--old", str(pd_old), "--new", str(pd_new),
            expect_in="partial_drops_not_in_supp",
        )
        c_pd_fail = json.loads(r_pd_fail.stdout)["conservation"]
        self.assertEqual(c_pd_fail["partial_drops_not_in_supp_count"], 1)
        self.assertTrue(c_pd_fail["partial_count_drops"][0]["not_in_supp"])

        c_pd_ok = self.run_json(
            PA_SCRIPTS / "audit_numbers.py", "--strict-partial-drops", "--json",
            "--old", str(pd_old), "--new", str(pd_new), "--supp", str(pd_supp),
        )["conservation"]
        self.assertTrue(c_pd_ok["supp_archive_enabled"])
        self.assertEqual(c_pd_ok["partial_drops_not_in_supp_count"], 0)
        self.assertEqual(c_pd_ok["partial_drops_in_supp_count"], 1)

        # 5. `--ic-resolutions` + `--numbers-registry`: verified pass, mismatched/missing-key reject, malformed exit 2
        ic_old = self.tmp / "ic_old.md"
        ic_new = self.tmp / "ic_new.md"
        ic_reg = self.tmp / "numbers.json"
        ic_res_ok = self.tmp / "ic_ok.json"
        ic_res_bad = self.tmp / "ic_bad.json"
        ic_res_mal = self.tmp / "ic_mal.json"

        ic_old.write_text(
            "# T\n\n## Results\n\nAccuracy 84.1%, gain 3.2-fold, and sensitivity 71.0%.\n",
            encoding="utf-8",
        )
        ic_new.write_text(
            "# T\n\n## Results\n\nAccuracy 84.2%, gain 3.4-fold, and sensitivity 71.5%.\n",
            encoding="utf-8",
        )
        ic_reg.write_text(
            json.dumps({
                "main": {"accuracy_frac": 0.84184, "gain": 3.4},
                "sensitivity_pct": "71.52%",
            }),
            encoding="utf-8",
        )
        ic_res_ok.write_text(
            json.dumps({
                "resolutions": [
                    {"id": "IC-1", "old": "84.1%", "new": "84.2%", "registry_key": "main.accuracy_frac"},
                    {"id": "IC-2", "old": "3.2x", "new": "3.4x", "registry_key": "main/gain"},
                    {"id": "IC-3", "old": "71.0%", "new": "71.5%", "registry_key": "sensitivity_pct"},
                ]
            }),
            encoding="utf-8",
        )
        for flag in ("--strict-architect", "--strict-no-add"):
            c_ic = self.run_json(
                PA_SCRIPTS / "audit_numbers.py", flag, "--json",
                "--old", str(ic_old), "--new", str(ic_new),
                "--ic-resolutions", str(ic_res_ok), "--numbers-registry", str(ic_reg),
            )["conservation"]
            self.assertEqual(c_ic["ic_resolved_removed_count"], 3)
            self.assertEqual(c_ic["ic_resolutions_rejected_count"], 0)
            self.assertEqual(c_ic["unaccounted_count"], 0)
            self.assertTrue(all(x.get("registry_verified") for x in c_ic["ic_resolved_removed"]))
            self.assertTrue(all(x.get("ic_resolved") and x.get("ic_registry_verified") for x in c_ic["added_or_mutated"]))

        # Mismatched value and missing registry key are rejected -> strict mode exits 1
        ic_res_bad.write_text(
            json.dumps([
                {"id": "IC-1", "old": "84.1%", "new": "84.2%", "registry_key": "main.missing_key"},
                {"id": "IC-2", "old": "3.2x", "new": "3.4x", "registry_key": "sensitivity_pct"},
            ]),
            encoding="utf-8",
        )
        r_ic_bad = self.run_fail(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect", "--json",
            "--old", str(ic_old), "--new", str(ic_new),
            "--ic-resolutions", str(ic_res_bad), "--numbers-registry", str(ic_reg),
            expect_in="ic_resolutions_rejected",
        )
        c_ic_bad = json.loads(r_ic_bad.stdout)["conservation"]
        self.assertEqual(c_ic_bad["ic_resolutions_rejected_count"], 2)

        # Malformed --ic-resolutions (missing required fields or invalid JSON) fails closed with exit 2
        ic_res_mal.write_text(json.dumps([{"id": "IC-9", "old": "1", "new": "2"}]), encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "audit_numbers.py",
            "--old", str(ic_old), "--new", str(ic_new), "--ic-resolutions", str(ic_res_mal),
            expect_rc=2,
        )
        ic_res_mal.write_text("{not valid json", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "audit_numbers.py",
            "--old", str(ic_old), "--new", str(ic_new), "--ic-resolutions", str(ic_res_mal),
            expect_rc=2,
        )
        bad_reg = self.tmp / "bad_reg.json"
        bad_reg.write_text("{broken", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "audit_numbers.py",
            "--old", str(ic_old), "--new", str(ic_new), "--numbers-registry", str(bad_reg),
            expect_rc=2,
        )

    def test_v16_integrity_count_brackets_legends_word_diff_and_hygiene(self) -> None:
        import check_integrity as ci
        import audit_numbers as an

        # 1. Negative prose-citation cases for _COUNT_BRACKET_* (must be parsed as real citations!)
        prose_cites = (
            "# T\n\n## Results\n\n"
            "Assays used LC/MS [9], WGS/PCR [19], cryo-EM/NMR [6], DNA/RNA [5], ROC/AUC [8], "
            "Adam/SGD [11], sequence/MSA [12], and mode = train/test split [13]. "
            "Validation under LOPO [23], LOOCV [14]; and (LOO [15]). "
            "Columns: alpha, beta [16]. Regimes: high, low [17].\n\n"
            "| Regime | Value |\n|---|---|\n| LOPO [24] | 0.91 |\n\n"
            "Legend: CB23 = Topology/LOPO [25]; Topology/LOPO [26]. Flags: LOPO [27]. CB28 = foo [28];\n"
        )
        cites = set(ci.parse_citations(prose_cites, max_ref=50))
        for must_keep in (5, 6, 8, 9, 11, 12, 13, 14, 15, 16, 17, 19, 23):
            self.assertIn(must_keep, cites, msg=f"Legitimate prose citation [{must_keep}] was falsely dropped!")
        for must_drop in (24, 25, 26, 27, 28):
            self.assertNotIn(must_drop, cites, msg=f"Count-label bracket [{must_drop}] was falsely treated as citation!")

        # 2. Bracketed thousands preserved when max_ref=None (audit_numbers.py)
        k_nums = set(an.extract_numbers_with_context("Values [1,234], [2,500], and [1,499].\n").keys())
        for tok in ("1234", "2500", "1499"):
            self.assertIn(tok, k_nums)

        # 3. --max-legend-words (default 300, custom 350, advisory-only 0), legend formats, and growth vs shrinkage
        leg_old = self.tmp / "v16_leg_old.md"
        leg_new = self.tmp / "v16_leg_new.md"
        leg_old.write_text(
            "# T\n\n## Results\n\nSee Fig. 1 and Fig. 2.\n\n## Figure Legends\n\n"
            + self._make_legend("### **Fig. 1.** Title one.", 250) + "\n"
            + self._make_legend("**Fig. 2 - Title two.**", 320),
            encoding="utf-8",
        )
        leg_new.write_text(
            "# T\n\n## Results\n\nSee Fig. 1 and Fig. 2.\n\n## Figure Legends\n\n"
            + self._make_legend("### **Fig. 1.** Title one.", 310) + "\n"
            + self._make_legend("**Fig. 2 - Title two.**", 310),
            encoding="utf-8",
        )
        # Default 300w: Fig. 1 grew from 250 -> 310 (FAILS!), whereas Fig. 2 shrunk 320 -> 310 (only Fig. 1 in new_over_300w)
        rep_300 = self.run_json(PA_SCRIPTS / "check_integrity.py", "--json", "--old", str(leg_old), "--new", str(leg_new), fail=True)
        self.assertEqual([x["figure"] for x in rep_300["hygiene"]["main_figure_legends"]["new_over_300w"]], ["Fig. 1"])
        # Custom 350w: both 310w legends PASS (soft warn = 325)
        rep_350 = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--json", "--max-legend-words", "350",
            "--old", str(leg_old), "--new", str(leg_new),
        )
        self.assertEqual(rep_350["hygiene"]["main_figure_legends"]["max_legend_words"], 350)
        self.assertEqual(rep_350["hygiene"]["main_figure_legends"]["soft_warn_words"], 325)
        self.assertEqual(rep_350["hygiene"]["main_figure_legends"]["over_300w"], [])
        # Advisory-only 0: even 360w legend exits 0 with warning only
        leg_360 = self.tmp / "v16_leg_360.md"
        leg_360.write_text(
            "# T\n\n## Results\n\nSee Fig. 1.\n\n## Figure Legends\n\n"
            + self._make_legend("### Fig. 1 | Multi-paragraph legend.", 200) + "\nSecond paragraph " + ("term " * 159) + "end.\n",
            encoding="utf-8",
        )
        rep_adv0 = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--json", "--max-legend-words", "0",
            "--old", str(leg_360), "--new", str(leg_360),
        )
        self.assertEqual(rep_adv0["hygiene"]["main_figure_legends"]["max_legend_words"], 0)
        self.assertEqual(len(rep_adv0["hygiene"]["main_figure_legends"]["crowded_276_300w"]), 1)
        self.assertEqual(rep_adv0["hygiene"]["main_figure_legends"]["over_300w"], [])
        # Split plain-text `Fig. 2.` file under --section-check
        sec_plain_leg = self.tmp / "v16_plain_leg.md"
        sec_plain_leg.write_text("Fig. 2. Plain split legend " + ("word " * 310) + "end.\n", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "check_integrity.py", "--section-check", "--new", str(sec_plain_leg),
            expect_in="Fig. 2",
        )
        self.run_ok(
            PA_SCRIPTS / "check_integrity.py", "--section-check", "--max-legend-words", "350",
            "--new", str(sec_plain_leg),
        )

        # 4. --word-diff CLI mode (modified & identical)
        wd_a = self.tmp / "wd_a.md"
        wd_b = self.tmp / "wd_b.md"
        wd_a.write_text("# T\n\nAccuracy was 84.2% in old cohorts.\n", encoding="utf-8")
        wd_b.write_text("# T\n\nAccuracy reached 84.2% in held-out cohorts.\n", encoding="utf-8")
        r_wd = self.run_ok(PA_SCRIPTS / "check_integrity.py", "--word-diff", "--old", str(wd_a), "--new", str(wd_b))
        self.assertIn("[-was-]{+reached+}", r_wd.stdout)
        self.assertIn("[-old-]{+held-out+}", r_wd.stdout)
        r_wd_same = self.run_ok(PA_SCRIPTS / "check_integrity.py", "--word-diff", "--old", str(wd_a), "--new", str(wd_a))
        self.assertIn("(no differences)", r_wd_same.stdout)

        # 5. [AUTHOR ADVISORY] prose leak detection (warns in prose; ignores HTML comment & fenced code)
        adv_old = self.tmp / "adv_old.md"
        adv_new = self.tmp / "adv_new.md"
        adv_old.write_text("# T\n\n## Results\n\nClean sentence.\n", encoding="utf-8")
        adv_new.write_text(
            "# T\n\n## Results\n\n"
            "Clean sentence. [AUTHOR ADVISORY: verify sample size].\n\n"
            "<!-- [AUTHOR ADVISORY: comment ok] -->\n\n"
            "```\n[AUTHOR ADVISORY: code ok]\n```\n",
            encoding="utf-8",
        )
        rep_adv = self.run_json(PA_SCRIPTS / "check_integrity.py", "--json", "--old", str(adv_old), "--new", str(adv_new))
        self.assertEqual(len(rep_adv["hygiene"]["author_advisory_leaks"]), 1)
        self.assertTrue(any("AUTHOR ADVISORY" in w for w in rep_adv["warnings"]))

        # 6. Inline code `$$` / `$a` must NOT corrupt subsequent math template tokens `$\text{``a''} = {{val}} \text{``b''}$`
        tpl_old = "# T\n\n## Results\n\nUse `$$` and `$a` then $\\text{``a''} = {{val}} \\text{``b''}$.\n"
        tpl_res = ci.check_template_tokens(tpl_old, tpl_old)
        self.assertEqual(tpl_res["dropped_tokens"], [])
        self.assertEqual(tpl_res["novel_tokens"], [])
        self.assertEqual(tpl_res["old_unique"], 1)
        tpl_dropped = ci.check_template_tokens(tpl_old, "# T\n\n## Results\n\nUse `$$` and `$a` then $\\text{``a''} = 1 \\text{``b''}$.\n")
        self.assertIn("{{val}}", tpl_dropped["dropped_tokens"])

        # 7. Paired uppercase/ED supplement definitions normalize cleanly
        supp_paired = (
            "# SI\n\n"
            "**EXTENDED DATA FIG. 1 and EXTENDED DATA TABLE 1.** Details.\n\n"
            "**TABLE S1 and NOTE S1.** More details.\n"
        )
        defs = ci._extract_defined_supp_targets(supp_paired)
        for target in ("Extended Data Fig. 1", "Extended Data Table 1", "Supplementary Table 1", "Supplementary Note 1"):
            self.assertIn(target, defs, msg=f"Missing paired supp def {target!r} in {defs}")

        # 8. H1/H3 non-body backmatter headings (Declaration of competing interests, Additional information, Funding)
        bm_doc = (
            "# T\n\n## Results\n\nClean body prose.\n\n"
            "### Declaration of competing interests\n\nAuthor A—consultant.\n\n"
            "# Additional information\n\nCorrespondence—details.\n"
        )
        self.assertEqual(ci.count_em_dashes_prose(bm_doc, body_only=True)[0], 0)

    def test_v16_audit_numbers_sci_exp_ic_and_html_tokens(self) -> None:
        import audit_numbers as an

        # 1. _SCI_EXP_TAIL strictness: `0.842 ± 1e-3`, `0.05–1e-5`, `1.0 - 1e-5` do NOT corrupt left operand!
        sci_txt = (
            "Score 0.842 ± 1e-3, range 0.05–1e-5, delta 1.0 - 1e-5, "
            "and valid shared power 1.2 ± 0.3 × 10^-5.\n"
        )
        sci_nums = set(an.extract_numbers_with_context(sci_txt).keys())
        for expected in ("0.842", "0.05", "1.0", "1e-3", "1e-5", "1.2e-5", "0.3e-5"):
            self.assertIn(expected, sci_nums, msg=f"Missing expected {expected!r} in {sci_nums}")
        for corrupted in ("0.842e-3", "0.05e-5", "1.0e-5"):
            self.assertNotIn(corrupted, sci_nums, msg=f"Corrupted scientific expansion {corrupted!r} in {sci_nums}")

        # 2. HTML tags in _lexical_tokens do not trigger spurious collision mismatch (`<strong>0.842</strong>` vs `0.842`)
        self.assertEqual(
            an._lexical_tokens("accuracy reached <strong>0.842</strong> across cohorts"),
            an._lexical_tokens("accuracy reached 0.842 across cohorts"),
        )

        # 3. --ic-resolutions hardening:
        #    (a) Silent deletion bypass blocked when replacement `new` is absent from bundle
        #    (b) Slash-dot key `models/v1.2/auroc` and `fig1/cutoff_0.05` resolve cleanly
        #    (c) Non-numeric/bool values (`"N/A"`, True) rejected cleanly
        #    (d) Duplicate old_rk (`0.81 -> 0.82` and `0.81 -> 0.83`) both honored without overwrite
        #    (e) Rejected IC entry fails strict exit and prints reason in text mode
        reg_p = self.tmp / "v16_reg.json"
        reg_p.write_text(
            json.dumps({
                "models/v1.2/auroc": 0.82,
                "fig1/cutoff_0.05": 0.83,
                "models": {"v2": {"acc": 0.95}},
            }),
            encoding="utf-8",
        )
        # (a) Silent deletion bypass: old has 0.81, new deletes 0.81 completely without adding 0.82 -> MUST FAIL!
        ic_del_old = self.tmp / "v16_ic_del_old.md"
        ic_del_new = self.tmp / "v16_ic_del_new.md"
        ic_del_json = self.tmp / "v16_ic_del.json"
        ic_del_old.write_text("# T\n\n## Results\n\nAUROC was 0.81 and recall was 0.90.\n", encoding="utf-8")
        ic_del_new.write_text("# T\n\n## Results\n\nRecall was 0.90.\n", encoding="utf-8")
        ic_del_json.write_text(
            json.dumps([{"id": "IC-1", "old": "0.81", "new": "0.82", "registry_key": "models/v1.2/auroc"}]),
            encoding="utf-8",
        )
        self.run_fail(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect",
            "--old", str(ic_del_old), "--new", str(ic_del_new),
            "--ic-resolutions", str(ic_del_json), "--numbers-registry", str(reg_p),
            expect_in="0.81",
        )
        # (b) + (d) Slash-dot keys + duplicate old_rk both accepted and honored when both replacements appear!
        ic_dup_old = self.tmp / "v16_ic_dup_old.md"
        ic_dup_new = self.tmp / "v16_ic_dup_new.md"
        ic_dup_json = self.tmp / "v16_ic_dup.json"
        ic_dup_old.write_text("# T\n\n## Results\n\nMetric A was 0.81 and Metric B was 0.81.\n", encoding="utf-8")
        ic_dup_new.write_text("# T\n\n## Results\n\nMetric A was 0.82 and Metric B was 0.83.\n", encoding="utf-8")
        ic_dup_json.write_text(
            json.dumps([
                {"id": "IC-1", "old": "0.81", "new": "0.82", "registry_key": "models/v1.2/auroc"},
                {"id": "IC-2", "old": "0.81", "new": "0.83", "registry_key": "fig1/cutoff_0.05"},
            ]),
            encoding="utf-8",
        )
        r_dup = self.run_ok(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect", "--show-all",
            "--old", str(ic_dup_old), "--new", str(ic_dup_new),
            "--ic-resolutions", str(ic_dup_json), "--numbers-registry", str(reg_p),
        )
        self.assertIn("IC-1", r_dup.stdout)
        self.assertIn("IC-2", r_dup.stdout)

        # (c) Non-numeric and bool IC tokens rejected cleanly with exit 2
        for bad_val in ("N/A", True):
            bad_ic_p = self.tmp / f"v16_bad_ic_{type(bad_val).__name__}.json"
            bad_ic_p.write_text(
                json.dumps([{"id": "IC-BAD", "old": "0.81", "new": bad_val, "registry_key": "models/v1.2/auroc"}]),
                encoding="utf-8",
            )
            self.run_fail(
                PA_SCRIPTS / "audit_numbers.py",
                "--old", str(ic_dup_old), "--new", str(ic_dup_new),
                "--ic-resolutions", str(bad_ic_p),
                expect_rc=2,
            )

        # (e) Rejected IC entry (wrong registry value) causes strict failure + prints rejection in text mode
        ic_rej_p = self.tmp / "v16_ic_rej.json"
        ic_rej_p.write_text(
            json.dumps([{"id": "IC-WRONG", "old": "0.81", "new": "0.99", "registry_key": "models/v1.2/auroc"}]),
            encoding="utf-8",
        )
        r_rej = self.run_fail(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect",
            "--old", str(ic_dup_old), "--new", str(ic_dup_old),
            "--ic-resolutions", str(ic_rej_p), "--numbers-registry", str(reg_p),
            expect_in="IC-WRONG",
        )
        self.assertIn("REJECTED", r_rej.stdout + r_rej.stderr)

    def test_integrity_word_diff_tables_preflight_and_audit_text_printers(self) -> None:
        import audit_numbers as an
        import check_integrity as ci

        # 1. format_word_diff: identical, pure delete/insert lines, unequal replace blocks, and inline delete/insert
        self.assertEqual(ci.format_word_diff("Same line.\n", "Same line.\n"), "(no differences)")
        wd_del_add = ci.format_word_diff(
            "Keep A.\nRemoved standalone line.\nKeep B.\nAlpha old extra gamma.\nKeep C.\n",
            "Keep A.\nKeep B.\nAlpha gamma.\nKeep C.\nAdded standalone line.\n",
        )
        self.assertIn("(del): [-Removed standalone line.-]", wd_del_add)
        self.assertIn("(add): {+Added standalone line.+}", wd_del_add)
        self.assertIn("[-old extra -]", wd_del_add)
        wd_ins = ci.format_word_diff("Alpha gamma.\n", "Alpha beta gamma.\nExtra added line.\n")
        self.assertIn("{+beta +}", wd_ins)
        self.assertIn("(add): {+Extra added line.+}", wd_ins)
        wd_uneq_del = ci.format_word_diff("Line A old.\nLine B dropped.\n", "Line A new.\n")
        self.assertIn("(del): [-Line B dropped.-]", wd_uneq_del)

        # 2. _find_malformed_md_tables_with_fp: missing trailing `|` on header/sep/body and header/sep col mismatch
        tbl_cases = (
            ("| A | B\n|---|---|\n| 1 | 2 |\n", "missing trailing |"),
            ("| A | B |\n|---|---\n| 1 | 2 |\n", "missing trailing |"),
            ("| A | B |\n|---|---|\n| 1 | 2\n", "missing trailing |"),
            ("| A | B |\n|---|---|---|\n| 1 | 2 |\n", "3 cols vs 2"),
        )
        for md_tbl, exp_sub in tbl_cases:
            found = [item["issue"] for item, _ in ci._find_malformed_md_tables_with_fp(md_tbl)]
            self.assertTrue(
                any(exp_sub in iss for iss in found),
                msg=f"Expected {exp_sub!r} in malformed table issues {found!r} for:\n{md_tbl}",
            )

        # 3. preflight_recommendations: positive CONSIDER /paper-architect (with & without supp),
        #    SURGICAL spelling path, SURGICAL spaced en-dash / AI-tell path, and SURGICAL_OR_SKIP Methods/Legends note
        base_density = {
            "body_sentences": 20, "mean_sentence_words": 26.0, "body_sentences_gt_60w": [],
            "numbers_per_sentence": 1.2, "parens_per_sentence": 0.2,
            "sents_4plus_parens": 0, "sents_3plus_pvals": 0,
            "dense_trigger_sentences": [], "crowded_sections": [],
            "pct_short_le20": 15.0, "choppy_le18_triplets": 0, "uniform_runs": 0,
            "short_le14_count": 0, "heavy_total_paren_sents": 0,
        }
        high_density = {
            **base_density, "numbers_per_sentence": 5.2, "parens_per_sentence": 1.1,
            "dense_trigger_sentences": [{"sent": "s1"}, {"sent": "s2"}, {"sent": "s3"}],
            "crowded_sections": [{"section": "Results"}],
        }
        clean_hyg = {
            "density": base_density,
            "em_dashes_new": 0, "em_dashes_body_new": 0, "spaced_en_dashes_body": 0,
            "ai_tell_hits": [], "mixed_uk_us_spelling": [],
        }
        rec_no_supp = ci.preflight_recommendations({**clean_hyg, "density": high_density}, has_supp=False)
        self.assertIn("CONSIDER /paper-architect", rec_no_supp["structure_density_advisory"])
        self.assertIn("no companion Supplement detected yet", rec_no_supp["structure_density_advisory"])
        rec_with_supp = ci.preflight_recommendations({**clean_hyg, "density": high_density}, has_supp=True)
        self.assertIn("CONSIDER /paper-architect", rec_with_supp["structure_density_advisory"])
        self.assertNotIn("no companion Supplement detected yet", rec_with_supp["structure_density_advisory"])

        rec_spell = ci.preflight_recommendations(
            {
                **clean_hyg,
                "mixed_uk_us_spelling": [{"us": "modeling", "uk": "modelling"}],
                "spaced_en_dashes_body": 1,
                "ai_tell_hits": [{"hit": "delve"}],
            },
            has_supp=True,
        )
        self.assertTrue(rec_spell["pass1_sciwrite"].startswith("SURGICAL"))
        self.assertIn("mixed UK/US spelling", rec_spell["pass1_sciwrite"])
        self.assertTrue(rec_spell["pass2_humanizer"].startswith("SURGICAL ("))
        self.assertIn("spaced en-dash", rec_spell["pass2_humanizer"])
        self.assertIn("AI-tell", rec_spell["pass2_humanizer"])

        rec_nb = ci.preflight_recommendations(
            {**clean_hyg, "em_dashes_new": 2, "em_dashes_body_new": 0},
            has_supp=True,
        )
        self.assertIn("Methods/Legends", rec_nb["pass2_humanizer"])

        # 4. _collect_registry_tokens handles nested dict and list structures
        reg_toks = an._collect_registry_tokens({"summary": [0.842, {"ci": ["82.1%", "86.3%"], "count": 1240}]})
        for expected in ("0.842", "84.2%", "82.1%", "86.3%", "1240"):
            self.assertIn(expected, reg_toks)

        # 5. Text-mode `--show-all` pool printers (`_print_pool_exact` and `_fmt_hp_list` truncation vs full)
        tp_old = self.tmp / "tp_old.md"
        tp_new = self.tmp / "tp_new.md"
        tp_old_supp = self.tmp / "tp_old_supp.md"
        tp_supp = self.tmp / "tp_supp.md"
        tp_old.write_text(
            "# T\n\n## Results\n\n"
            "Discovery cohort achieved 84.2% and held-out reached 84.2% while ablation scored 73.9%.\n",
            encoding="utf-8",
        )
        tp_new.write_text(
            "# T\n\n## Results\n\n"
            "Discovery cohort achieved 84.2%.\n",
            encoding="utf-8",
        )
        supp_body = (
            "# SI\n\n## Supplementary Note 1 | Exact tables\n\n"
            "Unrelated table row recorded 73.9%.\n"
            "Higher precision values: 84.21%, 84.22%, 84.23%, and 84.24%.\n"
        )
        tp_old_supp.write_text(supp_body, encoding="utf-8")
        tp_supp.write_text(supp_body, encoding="utf-8")

        r_trunc = self.run_ok(
            PA_SCRIPTS / "audit_numbers.py",
            "--old", str(tp_old), "--new", str(tp_new),
            "--old-supp", str(tp_old_supp), "--supp", str(tp_supp),
        )
        self.assertIn("+1 more", r_trunc.stdout)

        r_all = self.run_ok(
            PA_SCRIPTS / "audit_numbers.py", "--show-all",
            "--old", str(tp_old), "--new", str(tp_new),
            "--old-supp", str(tp_old_supp), "--supp", str(tp_supp),
        )
        self.assertIn("= 73.9%", r_all.stdout)
        self.assertIn("supp: ...", r_all.stdout)
        self.assertIn("84.24%", r_all.stdout)
        self.assertNotIn("+1 more", r_all.stdout)

    def test_v161_verifiers_regressions(self) -> None:
        import audit_numbers as an
        import check_integrity as ci

        # 1. Spaced subtraction before `× 10^k` and styled `**10** - **20**%` never corrupt left operand
        sub_txt = (
            "Difference 1 - 3.4 × 10^-5, residual 1.0 − 2.3 × 10⁻⁴, "
            "and offset 100 − 5.0 × 10⁻² with styled **10** - **20**%.\n"
            "Valid ranges: 1.2-3.4 × 10^-5, 1.0 ± 0.2 × 10^-3, and 10-20%.\n"
        )
        sub_nums = set(an.extract_numbers_with_context(sub_txt).keys())
        for expected in ("1", "3.4e-5", "1.0", "2.3e-4", "100", "5.0e-2", "10", "20%", "1.2e-5", "1.0e-3", "0.2e-3", "10%"):
            self.assertIn(expected, sub_nums, msg=f"Missing expected {expected!r} in {sub_nums}")
        for corrupted in ("1e-5", "1.0e-4", "100e-2"):
            self.assertNotIn(corrupted, sub_nums, msg=f"Corrupted spaced subtraction operand {corrupted!r} in {sub_nums}")
        # Ensure `**10** - **20**%` alone does NOT turn 10 into 10%
        styled_only = set(an.extract_numbers_with_context("Gap **10** - **20**%.\n").keys())
        self.assertIn("10", styled_only)
        self.assertIn("20%", styled_only)
        self.assertNotIn("10%", styled_only)

        # 2. `**5.4**×10^-3` / `$5.4$×10^-3` never corrupt into fold-multiplier `5.4x` (while `**5.4×10^-3**` keeps `5.4e-3`);
        #    sigfig IC resolution checks all `old_psig_toks` (`0.001` + `1e-3` -> `0.0010` passes `--strict-no-add`)
        sci_markup = set(an.extract_numbers_with_context("Bold **5.4**×10^-3 and math $5.4$×10^-3.\n").keys())
        self.assertNotIn("5.4x", sci_markup)
        self.assertIn("5.4", sci_markup)
        self.assertIn("1e-3", sci_markup)
        self.assertIn("5.4e-3", an.extract_numbers_with_context("Bold **5.4×10^-3** and $5.4 \\times 10^{-3}$.\n"))

        sf_old = self.tmp / "v161_sf_old.md"
        sf_new = self.tmp / "v161_sf_new.md"
        sf_ic = self.tmp / "v161_sf_ic.json"
        sf_reg = self.tmp / "v161_sf_reg.json"
        sf_old.write_text("# T\n\n## Results\n\nAlpha was 0.001 and beta was 1e-3.\n", encoding="utf-8")
        sf_new.write_text("# T\n\n## Results\n\nAlpha was 0.001 and beta was 0.0010.\n", encoding="utf-8")
        sf_ic.write_text(json.dumps([{"id": "IC-SF1", "old": "1e-3", "new": "0.0010", "registry_key": "beta_p"}]), encoding="utf-8")
        sf_reg.write_text(json.dumps({"beta_p": "0.0010"}), encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "audit_numbers.py", "--strict-no-add",
            "--old", str(sf_old), "--new", str(sf_new),
            "--ic-resolutions", str(sf_ic), "--numbers-registry", str(sf_reg),
        )

        # 3. _collect_registry_tokens rejects raw prose strings and scales string proportions ×100%
        prose_toks = an._collect_registry_tokens("10 samples (auroc=0.91)")
        self.assertNotIn("10 samples (auroc=0.91)", prose_toks)
        self.assertIn("10", prose_toks)
        self.assertIn("0.91", prose_toks)
        prop_toks = an._collect_registry_tokens("0.842")
        self.assertIn("0.842", prop_toks)
        self.assertIn("84.2%", prop_toks)

        # 4. `## Note S1` / `### **Note S1.**` / `## 1. Supplementary Note 1` compaction passes cleanly
        for tag, old_s_txt, new_s_txt, old_d_txt, new_d_txt in (
            (
                "note_s",
                "# SI\n\n## Note S1 | Alpha\n\nUnique alpha calibration details across 120 cohorts.\n\n"
                "### **Note S3.** Gamma\n\nUnique gamma validation details across 45 isolates.\n",
                "# SI\n\n## Note S1 | Alpha\n\nUnique alpha calibration details across 120 cohorts.\n\n"
                "### **Note S2.** Gamma\n\nUnique gamma validation details across 45 isolates.\n",
                "# T\n\n## Results\n\nSee Note S1 and Note S3.\n",
                "# T\n\n## Results\n\nSee Note S1 and Note S2.\n",
            ),
            (
                "numbered_note",
                "# SI\n\n## 1. Supplementary Note 1 | Alpha\n\nUnique alpha calibration details across 120 cohorts.\n\n"
                "## 2. Supplementary Note 3 | Gamma\n\nUnique gamma validation details across 45 isolates.\n",
                "# SI\n\n## 1. Supplementary Note 1 | Alpha\n\nUnique alpha calibration details across 120 cohorts.\n\n"
                "## 2. Supplementary Note 2 | Gamma\n\nUnique gamma validation details across 45 isolates.\n",
                "# T\n\n## Results\n\nSee Supplementary Note 1 and Supplementary Note 3.\n",
                "# T\n\n## Results\n\nSee Supplementary Note 1 and Supplementary Note 2.\n",
            ),
        ):
            od = self.tmp / f"v161_{tag}_od.md"
            nd = self.tmp / f"v161_{tag}_nd.md"
            os_p = self.tmp / f"v161_{tag}_os.md"
            ns_p = self.tmp / f"v161_{tag}_ns.md"
            od.write_text(old_d_txt, encoding="utf-8")
            nd.write_text(new_d_txt, encoding="utf-8")
            os_p.write_text(old_s_txt, encoding="utf-8")
            ns_p.write_text(new_s_txt, encoding="utf-8")
            rep_ns = self.run_json(
                PA_SCRIPTS / "check_integrity.py", "--json",
                "--old", str(od), "--new", str(nd), "--old-supp", str(os_p), "--supp", str(ns_p),
            )
            self.assertEqual(rep_ns["cross_references"]["dropped_figure_or_supp_refs"], [], msg=f"False dropped xref on {tag}: {rep_ns}")

        # 5. _COUNT_BRACKET_* preserves legitimate prose citations (`Key:`, `Flag:`, `p53 =`, `H3K27 =`, `IL-12 =`)
        prose_cites = ci.parse_citations(
            "Key: host specificity [12].\n"
            "Flag: false positive [7].\n"
            "p53 = tumor suppressor [3].\n"
            "H3K27 = histone mark [7].\n"
            "IL-12 = cytokine [2].\n"
        )
        for cid in (2, 3, 7, 12):
            self.assertIn(cid, prose_cites, msg=f"Legitimate prose citation [{cid}] dropped: {prose_cites}")

        # 6. Unified code/math scanner: display math after `\\`, escaped backtick + code, `$PATH:`code`:$USER`,
        #    math-wrapped LaTeX ``quotes'' (no false odd_backticks, no swallowed [1])
        self.assertEqual(
            dict(ci.extract_template_tokens("\\\\$$\nx = \\hat{{y}} + {{real}}\n$$\n")),
            {"{{real}}": 1},
        )
        self.assertEqual(
            dict(ci.extract_template_tokens(r"\``{{in_code}}` and {{real}}" + "\n")),
            {"{{real}}": 1},
        )
        self.assertEqual(
            dict(ci.extract_template_tokens("$PATH:`{{code_tok}}`:$USER and {{real}}\n")),
            {"{{real}}": 1},
        )
        self.assertEqual(ci._check_markup_issues_in_span(r"$\text{``precision''} = 0.91$"), [])
        self.assertIn(1, ci.parse_citations(r"$\text{``a''}$ and [1] and $\text{``b''}$"))
        for math_bt_case in (
            r"Math $\text{``a''}$ uses `{{in_code}}` and $\text{``b''}$ with {{real}}.",
            r"Math $\text{``a''}$ uses ``code `x` {{in_code}}`` and {{real}}.",
        ):
            self.assertEqual(dict(ci.extract_template_tokens(math_bt_case)), {"{{real}}": 1})
            self.assertEqual(ci._check_markup_issues_in_span(math_bt_case), [])

        # 7. check_main_figure_legends: `|` table commits active legend; multi-para bold under --section-check;
        #    Pandoc fenced div `::: {#fig-1}`; blockquoted `> **Figure 1.**`; italic `*Figure 1.*` / `_Figure 1._`
        tbl_leg = self.tmp / "v161_tbl_leg.md"
        tbl_leg.write_text(
            "# T\n\n## Results\n\nSee Figure 1.\n\n## Figure Legends\n\n"
            "**Figure 1. Compact legend title.** Panel a shows overview.\n\n"
            "| Metric | Value |\n|---|---|\n| AUROC | 0.91 |\n\n"
            + ("prose " * 310) + "end.\n",
            encoding="utf-8",
        )
        j_tbl_leg = self.run_json(PA_SCRIPTS / "check_integrity.py", "--preflight", "--json", "--new", str(tbl_leg))
        self.assertEqual(j_tbl_leg["hygiene"]["main_figure_legends"]["over_300w"], [])

        mp_bold = self.tmp / "v161_mp_bold.md"
        mp_bold.write_text(
            self._make_legend("**Figure 1. Multi-paragraph overview.**", 170)
            + "\n"
            + self._make_legend("**a**, Secondary panel details.", 160),
            encoding="utf-8",
        )
        j_mp = self.run_json(PA_SCRIPTS / "check_integrity.py", "--section-check", "--json", "--new", str(mp_bold), fail=True)
        self.assertEqual(len(j_mp["hygiene"]["main_figure_legends"]["over_300w"]), 1)
        self.assertGreater(j_mp["hygiene"]["main_figure_legends"]["over_300w"][0]["words"], 300)

        fmt_leg = self.tmp / "v161_fmt_leg.md"
        fmt_leg.write_text(
            "# T\n\n## Results\n\nSee Figures 1–4.\n\n## Figure Legends\n\n"
            "::: {#fig-1}\n"
            "**Figure 1.** Pandoc div legend body.\n"
            ":::\n\n"
            "> **Figure 2.** Blockquoted legend body.\n\n"
            "*Figure 3.*\n\n"
            "Panel a details for figure three.\n\n"
            "_Figure 4._\n\n"
            "Panel a details for figure four.\n",
            encoding="utf-8",
        )
        j_fmt = self.run_json(PA_SCRIPTS / "check_integrity.py", "--preflight", "--json", "--new", str(fmt_leg))
        self.assertEqual(
            [x["figure"] for x in j_fmt["hygiene"]["main_figure_legends"]["legends"]],
            ["Fig. 1", "Fig. 2", "Fig. 3", "Fig. 4"],
        )

        # 8. load_text("/dev/null"), wrapped/mixed-case advisory leak, _count_inline_numbers on {{fig:1}},
        #    _iter_prose_lines skipping single-line $$a — b$$, and audit text mode `Cadence restore:` line
        self.assertEqual(ci.load_text("/dev/null"), "")
        self.assertEqual(an.load_text("/dev/null"), "")
        adv_leaks = ci._find_author_advisory_leaks("Body prose [Author Advisory:\ncheck exact N] here.\n")
        self.assertEqual(len(adv_leaks), 1)
        self.assertEqual(ci._count_inline_numbers("See {{fig:1}} for details."), 0)
        self.assertEqual(ci.count_em_dashes_prose("# T\n\n## Results\n\n$$a — b$$\n\nClean sentence.\n", body_only=True)[0], 0)

        choppy_doc = self.tmp / "v161_cadence_audit.md"
        choppy_sents = " ".join(f"Short finding {i} held cleanly." for i in range(1, 13))
        choppy_doc.write_text(f"# T\n\n## Results\n\n{choppy_sents}\n", encoding="utf-8")
        r_aud_txt = self.run_ok(
            PA_SCRIPTS / "check_integrity.py",
            "--old", str(choppy_doc), "--new", str(choppy_doc),
        )
        self.assertIn("Cadence restore: POST_ARCHITECT_RESTORE", r_aud_txt.stdout)

class TestPassportAndWorkflow(_BasePaperArchitectTest):
    # 8. Reverse Outline, Resumable Material Passport (flock concurrency + resume tampering), and REVISION_DIFF.md export
    def test_reverse_outline_passport_and_revision_diff(self) -> None:
        paths = self._write_synthetic_bundle()
        # Inject an inline image + caption in Results to verify Reverse Outline skips both cleanly
        d_txt = paths["draft"].read_text(encoding="utf-8")
        d_txt = d_txt.replace(
            "### Receptor-binding swaps",
            "![Fig. 1](figs/fig1.png)\n\n**Fig. 1 | Inline figure caption that must be skipped.** Panel a details.\n\n### Receptor-binding swaps",
        )
        paths["draft"].write_text(d_txt, encoding="utf-8")

        run_dir = self.tmp / "run_enh"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(paths["draft"]),
            "--supp", str(paths["supp"]),
            "--refs", str(paths["refs"]),
            "--figure-spec", str(paths["figspec"]),
            "--out", str(run_dir),
        )

        # 8a. Verify baseline Reverse Outline
        ro_base_p = run_dir / "context/reverse_outline_baseline.md"
        self.assertTrue(ro_base_p.is_file())
        ro_base = ro_base_p.read_text(encoding="utf-8")
        self.assertIn("**Title:** Phage receptor architecture governs host range", ro_base)
        self.assertIn("## `abstract`", ro_base)
        self.assertIn("## `results_01`", ro_base)
        self.assertIn("[¶1,", ro_base)
        for forbidden in ("Fake heading inside fenced code block", "tags: [2, 1]", "Commented Out", "Inline figure caption", "![Fig. 1]"):
            self.assertNotIn(forbidden, ro_base)

        # 8b. Verify passport.json init, set-phase, concurrent flock mark-section, status, and verify-resume tamper detection
        pp_path = run_dir / "passport.json"
        self.assertTrue(pp_path.is_file())
        pp_data = json.loads(pp_path.read_text(encoding="utf-8"))
        self.assertEqual(pp_data["phase"], "phase_0_split_done")

        self.run_ok(
                PA_SCRIPTS / "passport.py", "set-phase",
                "--run-dir", str(run_dir), "--phase", "gate_1_confirmed",
                "--venue", "Nature", "--archetype", "Biological Discovery",
                "--spelling", "uk", "--renumber-policy", "allowed",
            )
        bp_path = run_dir / "MASTER_BLUEPRINT.md"
        bp_path.write_text("# Master Blueprint\n\n## Canonical Glossary\n- PLM: protein language model\n", encoding="utf-8")
        self.run_ok(
                PA_SCRIPTS / "passport.py", "set-phase",
                "--run-dir", str(run_dir), "--phase", "gate_2_approved",
                "--blueprint-path", str(bp_path),
            )

        # Concurrent 6-process mark-section stress test (verifies flock + atomic replace)
        manifest = self.load_manifest(run_dir)
        editable_ids = [s["id"] for s in manifest["sections"] if s["editable"]]
        self.assertGreaterEqual(len(editable_ids), 6)
        target_six = editable_ids[:6]
        procs = [
            subprocess.Popen(
                [
                    sys.executable, str(PA_SCRIPTS / "passport.py"), "mark-section",
                    "--run-dir", str(run_dir), "--section", sid, "--agent", f"worker-{idx}",
                ],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
            )
            for idx, sid in enumerate(target_six, start=1)
        ]
        for p in procs:
            out, err = p.communicate(timeout=20)
            self.assertEqual(p.returncode, 0, msg=out + err)

        # Unknown section ID must fail closed
        self.run_fail(
            PA_SCRIPTS / "passport.py", "mark-section",
            "--run-dir", str(run_dir), "--section", "nonexistent_sec", "--agent", "worker-x",
            expect_in="unknown section ID",
        )

        # status --json reports exact completed vs pending counts
        st_json = self.run_json(PA_SCRIPTS / "passport.py", "status", "--run-dir", str(run_dir), "--json")
        self.assertEqual(st_json["completed_count"], 6)
        self.assertEqual(len(st_json["pending_sections"]), len(editable_ids) - 6)
        for sid in target_six:
            self.assertNotIn(sid, st_json["pending_sections"])

        # verify-resume passes cleanly before any external tampering
        self.run_ok(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_dir))

        # Tampering with MASTER_BLUEPRINT.md must block resume!
        orig_bp = bp_path.read_bytes()
        bp_path.write_bytes(orig_bp + b"\nUnapproved edit\n")
        r_vr_bp = self.run_fail(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_dir))
        self.assertIn("MASTER_BLUEPRINT.md changed", r_vr_bp.stderr)
        bp_path.write_bytes(orig_bp)

        # Tampering with live draft file must block resume!
        orig_draft = paths["draft"].read_bytes()
        paths["draft"].write_bytes(orig_draft + b"\nExternal coauthor edit\n")
        r_vr_live = self.run_fail(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_dir))
        self.assertIn("Live file modified externally", r_vr_live.stderr)
        paths["draft"].write_bytes(orig_draft)
        self.run_ok(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_dir))

        # 8c. Create sibling COVER_LETTER.md quoting original Title, update Title + results_01, assemble -> verify Reverse Outline diff, verify_shadow, Companion Sync Check, and auto-passport!
        cover_p = paths["draft"].parent / "COVER_LETTER.md"
        cover_p.write_text(
            "# Cover Letter\n\nWe submit \"Phage receptor architecture governs host range\" featuring Fig. 1 and Fig. 2.\n",
            encoding="utf-8",
        )
        fm_p = self.section_path(run_dir, "frontmatter")
        fm_p.write_text(
            fm_p.read_text(encoding="utf-8").replace(
                "# Phage receptor architecture governs host range",
                "# Structural receptor modularity governs phage host range",
            ),
            encoding="utf-8",
        )
        r1_p = self.section_path(run_dir, "results_01")
        r1_orig = r1_p.read_text(encoding="utf-8")
        r1_p.write_text(
            r1_orig.replace(
                "Across 12,400 phage genomes, protein language model (PLM) embeddings achieved 84.2% accuracy",
                "Frozen protein language model (PLM) embeddings accurately predicted host family across 12,400 phage genomes, reaching 84.2% accuracy",
            ),
            encoding="utf-8",
        )
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir))

        ro_diff_p = run_dir / "context/reverse_outline_diff.md"
        self.assertTrue(ro_diff_p.is_file())
        ro_diff = ro_diff_p.read_text(encoding="utf-8")
        self.assertIn("-- **[¶1,", ro_diff)
        self.assertIn("+- **[¶1,", ro_diff)
        self.assertIn("Frozen protein language model (PLM)", ro_diff)

        # Simulate Phase 3 renumbering on staged assembled/ + combined --write-audit-hashes --stage-verify-shadow
        asm_draft = run_dir / "assembled/00_draft.md"
        asm_refs = run_dir / "assembled/99_REFERENCES.md"
        self.run_ok(
                PA_SCRIPTS / "renumber_manuscript.py",
                "--draft", str(asm_draft), "--refs", str(asm_refs),
                "--supp", str(run_dir / "assembled/01_SUPPLEMENTARY.md"),
                "--renumber-citations",
            )
        staged_sha = sha256(asm_draft)
        self.run_ok(
            PA_SCRIPTS / "assemble_manuscript.py",
            "--run-dir", str(run_dir), "--write-audit-hashes", "--stage-verify-shadow",
        )
        self.assertEqual(sha256(asm_draft), staged_sha)
        shadow_dir = run_dir / "verify_shadow" / paths["draft"].parent.name
        self.assertTrue((shadow_dir / "COVER_LETTER.md").is_file())
        self.assertTrue((shadow_dir / ".pa_verify_shadow").is_file())
        self.assertEqual(sha256(shadow_dir / "draft.md"), staged_sha)

        # Safety guard: --stage-verify-shadow MUST refuse to wipe live draft dir or arbitrary non-shadow existing dir!
        r_sh_live = self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py",
            "--run-dir", str(run_dir), "--stage-verify-shadow", str(paths["draft"].parent),
        )
        self.assertIn("cannot be the live manuscript directory", r_sh_live.stdout)
        innocent_dir = self.tmp / "innocent_existing_dir"
        innocent_dir.mkdir()
        (innocent_dir / "keep_me.txt").write_text("important", encoding="utf-8")
        r_sh_inn = self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py",
            "--run-dir", str(run_dir), "--stage-verify-shadow", str(innocent_dir),
        )
        self.assertIn("refusing to overwrite pre-existing directory", r_sh_inn.stdout)
        self.assertTrue((innocent_dir / "keep_me.txt").is_file())

        # Combined --apply-staged --write-revision-diff applies exact bytes, auto-updates passport.json, and runs Companion Sync Check!
        self.run_ok(
            PA_SCRIPTS / "assemble_manuscript.py",
            "--run-dir", str(run_dir), "--apply-staged", "--write-revision-diff",
        )
        self.assertEqual(sha256(paths["draft"]), staged_sha)
        rev_diff = (run_dir / "REVISION_DIFF.md").read_text(encoding="utf-8")
        self.assertIn("## File Summary (Baseline -> Assembled)", rev_diff)
        self.assertIn("## Section Architecture & Density Delta (Baseline -> Final)", rev_diff)
        self.assertIn("| `results_01` | results |", rev_diff)
        self.assertIn("## Reverse Outline Comparison (Before -> After)", rev_diff)
        self.assertIn("## Cross-Section Transfer Ledger", rev_diff)
        self.assertIn("## Companion Sync Check (Read-Only)", rev_diff)
        self.assertIn("COVER_LETTER.md", rev_diff)
        self.assertIn("Title updated", rev_diff)
        self.assertIn("## Per-File Word Diffs", rev_diff)
        self.assertIn("Frozen", rev_diff)

        # Custom --write-revision-diff output path works too
        custom_diff = self.tmp / "coauthor_diff.md"
        self.run_ok(
            PA_SCRIPTS / "assemble_manuscript.py",
            "--run-dir", str(run_dir), "--write-revision-diff", str(custom_diff),
        )
        self.assertTrue(custom_diff.is_file())

        # passport.json was automatically updated by --apply-staged (without fabricating audit_verdict!)
        pp_final = json.loads(pp_path.read_text(encoding="utf-8"))
        self.assertEqual(pp_final["phase"], "applied")
        self.assertTrue(pp_final["applied"])
        self.assertIsNone(pp_final["audit_verdict"])
        # verify-resume stays OK after applied (live files now match assembled, not baseline)
        self.run_ok(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_dir))

    def test_sixth_audit_passport_and_manifest_ops(self) -> None:
        proj = self.tmp / "pp6_proj"
        proj.mkdir()
        d_p = proj / "draft.md"
        d_p.write_text("# T\n\n## Results\n\n### One\n\nMetric 84.2%.\n\n### Two\n\nMetric 51.0%.\n", encoding="utf-8")
        run_d = self.tmp / "pp6_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(d_p), "--out", str(run_d))

        # 1. passport.py init --overwrite guard + status missing passport fail-closed
        self.run_fail(PA_SCRIPTS / "passport.py", "init", "--run-dir", str(run_d), expect_in="--overwrite")
        self.run_ok(PA_SCRIPTS / "passport.py", "init", "--run-dir", str(run_d), "--overwrite")
        empty_run = self.tmp / "pp6_empty"
        empty_run.mkdir()
        self.run_fail(PA_SCRIPTS / "passport.py", "status", "--run-dir", str(empty_run), expect_in="passport.json")

        # 2. passport.py mark-section fails closed when section file missing on disk
        r2_p = self.section_path(run_d, "results_02")
        r2_bak = r2_p.read_bytes()
        r2_p.unlink()
        self.run_fail(
            PA_SCRIPTS / "passport.py", "mark-section", "--run-dir", str(run_d), "--section", "results_02", "--agent", "w1",
            expect_in="missing",
        )
        r2_p.write_bytes(r2_bak)

        # 3. passport.py verify-resume in phase_3_staged_locked detects tampered or missing assembled/ files!
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d))
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d), "--write-audit-hashes")
        self.run_ok(PA_SCRIPTS / "passport.py", "set-phase", "--run-dir", str(run_d), "--phase", "phase_3_staged_locked", "--audit-verdict", "PASS")
        self.run_ok(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_d))
        asm_d = run_d / "assembled" / "00_draft.md"
        asm_orig = asm_d.read_bytes()
        asm_d.write_text("# Tampered staged file\n", encoding="utf-8")
        self.run_fail(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_d), expect_in="changed after audit hash")
        asm_d.unlink()
        self.run_fail(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_d), expect_in="missing")
        asm_d.write_bytes(asm_orig)

        # 4. manifest_ops.py add-section invalid --role rejection + --content-file + revert-section re-mark warning
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "add-section",
            "--run-dir", str(run_d), "--source", "draft", "--id", "results_03",
            "--role", "bogus_role", "--heading", "Bad Role",
            expect_in="invalid --role",
        )
        cf_p = self.tmp / "sec3.md"
        cf_p.write_text("### Three\n\nLoaded via content file.\n", encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "add-section",
            "--run-dir", str(run_d), "--source", "draft", "--id", "results_03",
            "--role", "results", "--heading", "Three", "--content-file", str(cf_p),
        )
        self.assertIn("Loaded via content file.", self.section_path(run_d, "results_03").read_text(encoding="utf-8"))
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_d), "--id", "T_RV", "--kind", "move",
            "--from", "results_01", "--to", "results_02", "--summary", "Move 84.2%", "--excerpt", "Metric 84.2%.",
        )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_d), "--id", "T_RV", "--status", "approved")
        r_rev = self.run_ok(PA_SCRIPTS / "manifest_ops.py", "revert-section", "--run-dir", str(run_d), "--section", "results_02", "--force")
        self.assertIn("transfer_ledger.py mark --event received", r_rev.stdout + r_rev.stderr)

    # 8c. Seventh-audit manifest_ops.py set-editable checks (--role backmatter, --role legend_ed alias,
    #     repeatable --id, atomic write + manuscript_map.md update, add-section backmatter lock, and error cases)
    def test_seventh_audit_manifest_ops_set_editable(self) -> None:
        paths = self._write_synthetic_bundle()
        run_d = self.tmp / "run_set_editable"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(paths["draft"]), "--supp", str(paths["supp"]),
            "--refs", str(paths["refs"]), "--out", str(run_d),
        )

        # 1. --role backmatter false -> editable=False, lock_mode="locked"; back to true -> lock_mode="backmatter_lock"
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "set-editable",
            "--run-dir", str(run_d), "--role", "backmatter", "--editable", "false",
        )
        bm = next(s for s in self.load_manifest(run_d)["sections"] if s["role"] == "backmatter")
        self.assertFalse(bm["editable"])
        self.assertEqual(bm.get("lock_mode"), "locked")
        self.assertNotIn("Backmatter lock (`backmatter_lock`)", (run_d / "context" / "manuscript_map.md").read_text(encoding="utf-8"))

        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "set-editable",
            "--run-dir", str(run_d), "--role", "backmatter", "--editable", "true",
        )
        bm2 = next(s for s in self.load_manifest(run_d)["sections"] if s["role"] == "backmatter")
        self.assertTrue(bm2["editable"])
        self.assertEqual(bm2.get("lock_mode"), "backmatter_lock")
        self.assertIn("Backmatter lock (`backmatter_lock`)", (run_d / "context" / "manuscript_map.md").read_text(encoding="utf-8"))

        # 2. --role legend_ed alias resolves to figure_legends_ed
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "set-editable",
            "--run-dir", str(run_d), "--role", "legend_ed", "--editable", "false",
        )
        ed_sec = next(s for s in self.load_manifest(run_d)["sections"] if s["role"] == "figure_legends_ed")
        self.assertFalse(ed_sec["editable"])

        # 3. Repeatable --id + explicit --lock-mode + clearing lock_mode with 'none'
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "set-editable",
            "--run-dir", str(run_d), "--editable", "false",
            "--id", "results_01", "--id", "results_02", "--lock-mode", "frozen_for_review",
        )
        m_ids = {s["id"]: s for s in self.load_manifest(run_d)["sections"]}
        self.assertFalse(m_ids["results_01"]["editable"])
        self.assertFalse(m_ids["results_02"]["editable"])
        self.assertEqual(m_ids["results_01"].get("lock_mode"), "frozen_for_review")
        self.assertEqual(m_ids["results_02"].get("lock_mode"), "frozen_for_review")

        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "set-editable",
            "--run-dir", str(run_d), "--editable", "true",
            "--id", "results_01", "--lock-mode", "none",
        )
        m_ids2 = {s["id"]: s for s in self.load_manifest(run_d)["sections"]}
        self.assertTrue(m_ids2["results_01"]["editable"])
        self.assertNotIn("lock_mode", m_ids2["results_01"])

        # 4. add-section --role backmatter gets lock_mode="backmatter_lock"
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "add-section",
            "--run-dir", str(run_d), "--source", "draft",
            "--id", "backmatter_02", "--role", "backmatter", "--heading", "Acknowledgements",
        )
        bm_added = self.section_rec(run_d, "backmatter_02")
        self.assertEqual(bm_added.get("lock_mode"), "backmatter_lock")

        # 5. Error cases (exit != 0, manifest unchanged)
        before_bytes = (run_d / "manifest.json").read_bytes()
        # Missing both --id and --role
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "set-editable",
            "--run-dir", str(run_d), "--editable", "false",
            expect_in="requires at least one --id or --role",
        )
        # Unknown --id
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "set-editable",
            "--run-dir", str(run_d), "--editable", "false", "--id", "no_such_section",
            expect_in="unknown section ID",
        )
        # Invalid --role
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "set-editable",
            "--run-dir", str(run_d), "--editable", "false", "--role", "bogus_role",
            expect_in="invalid --role",
        )
        # Valid --role with zero matching sections (`archive` not present)
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "set-editable",
            "--run-dir", str(run_d), "--editable", "false", "--role", "archive",
            expect_in="no sections matched",
        )
        self.assertEqual((run_d / "manifest.json").read_bytes(), before_bytes)

    def test_v15_passport_restructure_mode_and_figure_policy(self) -> None:
        paths = self._write_synthetic_bundle()
        run_d = self.tmp / "run_v15_passport"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(paths["draft"]), "--out", str(run_d))

        # 1. Default unset state in status (human & JSON)
        r_st0 = self.run_ok(PA_SCRIPTS / "passport.py", "status", "--run-dir", str(run_d))
        self.assertIn("restructure_mode=unset", r_st0.stdout)
        self.assertIn("figure_renumber_policy=unset", r_st0.stdout)
        j0 = self.run_json(PA_SCRIPTS / "passport.py", "status", "--run-dir", str(run_d), "--json")
        self.assertIsNone(j0["restructure_mode"])
        self.assertIsNone(j0["figure_renumber_policy"])

        # 2. All valid combinations for --restructure-mode and --figure-renumber-policy
        for rmode in ("spine-locked", "merge-and-demote", "full-rearchitecture"):
            for fpol in ("locked", "allowed"):
                self.run_ok(
                    PA_SCRIPTS / "passport.py", "set-phase",
                    "--run-dir", str(run_d), "--phase", "gate_1_confirmed",
                    "--restructure-mode", rmode, "--figure-renumber-policy", fpol,
                )
                j_cur = self.run_json(PA_SCRIPTS / "passport.py", "status", "--run-dir", str(run_d), "--json")
                self.assertEqual(j_cur["restructure_mode"], rmode)
                self.assertEqual(j_cur["figure_renumber_policy"], fpol)

        # 3. Invalid choices fail closed without mutating passport.json
        self.run_ok(
            PA_SCRIPTS / "passport.py", "set-phase",
            "--run-dir", str(run_d), "--phase", "gate_1_confirmed",
            "--restructure-mode", "merge-and-demote", "--figure-renumber-policy", "locked",
        )
        pp_before = (run_d / "passport.json").read_bytes()
        self.run_fail(
            PA_SCRIPTS / "passport.py", "set-phase",
            "--run-dir", str(run_d), "--phase", "gate_1_confirmed",
            "--restructure-mode", "freeform", expect_in="invalid choice",
        )
        self.run_fail(
            PA_SCRIPTS / "passport.py", "set-phase",
            "--run-dir", str(run_d), "--phase", "gate_1_confirmed",
            "--figure-renumber-policy", "always", expect_in="invalid choice",
        )
        self.assertEqual((run_d / "passport.json").read_bytes(), pp_before)

        # 4. Persistence across subsequent set-phase calls without passing the flags
        self.run_ok(PA_SCRIPTS / "passport.py", "set-phase", "--run-dir", str(run_d), "--phase", "phase_1_blueprint_ready")
        self.run_ok(PA_SCRIPTS / "passport.py", "set-phase", "--run-dir", str(run_d), "--phase", "gate_2_approved")
        r_st1 = self.run_ok(PA_SCRIPTS / "passport.py", "status", "--run-dir", str(run_d))
        self.assertIn("Structure:  restructure_mode=merge-and-demote | figure_renumber_policy=locked", r_st1.stdout)
        j1 = self.run_json(PA_SCRIPTS / "passport.py", "status", "--run-dir", str(run_d), "--json")
        self.assertEqual(j1["phase"], "gate_2_approved")
        self.assertEqual(j1["restructure_mode"], "merge-and-demote")
        self.assertEqual(j1["figure_renumber_policy"], "locked")

        # 5. Backward compatibility with legacy passport.json lacking both keys
        legacy_pp = self.load_passport(run_d)
        legacy_pp.pop("restructure_mode", None)
        legacy_pp.pop("figure_renumber_policy", None)
        (run_d / "passport.json").write_text(json.dumps(legacy_pp, indent=2), encoding="utf-8")
        r_leg_st = self.run_ok(PA_SCRIPTS / "passport.py", "status", "--run-dir", str(run_d))
        self.assertIn("restructure_mode=unset", r_leg_st.stdout)
        self.assertIn("figure_renumber_policy=unset", r_leg_st.stdout)
        j_leg = self.run_json(PA_SCRIPTS / "passport.py", "status", "--run-dir", str(run_d), "--json")
        self.assertIsNone(j_leg["restructure_mode"])
        self.assertIsNone(j_leg["figure_renumber_policy"])
        self.run_ok(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_d))
        self.run_ok(PA_SCRIPTS / "passport.py", "set-phase", "--run-dir", str(run_d), "--phase", "phase_2_wave1a_done")

    def test_v15_manifest_ops_merge_sections_happy_and_guards(self) -> None:
        draft_p = self.tmp / "v15_merge_draft.md"
        supp_p = self.tmp / "v15_merge_supp.md"
        draft_p.write_text(
            "# Merge Sections Test Study\n\n"
            "## Abstract\n\nAbstract summary.\n\n"
            "## Results\n\n"
            "### First finding\n\nFirst body cites Fig. 1a (84.2%).\n\n"
            "### Second finding\n\nSecond body cites Fig. 2a (61.5%).\n\n"
            "### Third finding\n\nThird body cites Extended Data Fig. 1 (73.0%).\n\n"
            "## Discussion\n\nDiscussion synthesis ties all three findings together.\n\n"
            "## Methods\n\n### Pipeline\n\nMethod details.\n\n"
            "## Main Figure Legends\n\n"
            "**Fig. 1 | First.** Panel a.\n\n"
            "**Fig. 2 | Second.** Panel a.\n\n"
            "## Extended Data Figure Legends\n\n"
            "**Extended Data Fig. 1 | Third.** Panel a.\n\n"
            "## References\n\n1. Alpha (2024).\n",
            encoding="utf-8",
        )
        supp_p.write_text("# SI\n\n## Supplementary Note 1\n\nSupp text 10.0%.\n", encoding="utf-8")

        # 1. Happy path: multi-`--from`, `--heading` preserving `###`, legend ownership merge,
        #    baseline_sections preserved, absorbed sections/ deleted, passport invalidation + verify-resume PASS,
        #    then chained results+discussion merge with --keep-subheadings -> combined_results_discussion
        run_d = self.tmp / "run_v15_merge"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(draft_p), "--supp", str(supp_p), "--out", str(run_d))
        m0 = self.load_manifest(run_d)
        by0 = {s["id"]: s for s in m0["sections"]}
        r2_sec = run_d / by0["results_02"]["file"]
        r3_sec = run_d / by0["results_03"]["file"]
        r1_base = run_d / by0["results_01"]["baseline_section_file"]
        r2_base = run_d / by0["results_02"]["baseline_section_file"]
        r3_base = run_d / by0["results_03"]["baseline_section_file"]
        disc_base = run_d / by0["discussion"]["baseline_section_file"]

        # Checkpoint sections in passport.json before merge
        self.run_ok(
            PA_SCRIPTS / "passport.py", "mark-section",
            "--run-dir", str(run_d), "--section", "results_01,results_02,results_03,discussion", "--agent", "worker-1",
        )
        # Also test direct section-level ownership merging when present
        m0_mut = self.load_manifest(run_d)
        for s in m0_mut["sections"]:
            if s["id"] == "results_01":
                s["owned_legend_sections"] = ["legend_main_01"]
                s["readonly_legend_sections"] = ["legend_main_02"]
            elif s["id"] == "results_02":
                s["owned_legend_sections"] = ["legend_main_02"]
        (run_d / "manifest.json").write_text(json.dumps(m0_mut, indent=2), encoding="utf-8")

        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "merge-sections",
            "--run-dir", str(run_d), "--into", "results_01",
            "--from", "results_02", "--from", "results_03",
            "--heading", "Unified structural findings",
        )
        r1_txt = self.section_path(run_d, "results_01").read_text(encoding="utf-8")
        self.assertTrue(r1_txt.startswith("### Unified structural findings\n\n"), msg=f"### prefix not preserved: {r1_txt[:80]!r}")
        self.assertNotIn("### Second finding", r1_txt)
        self.assertNotIn("### Third finding", r1_txt)
        self.assertIn("First body cites Fig. 1a", r1_txt)
        self.assertIn("Second body cites Fig. 2a", r1_txt)
        self.assertIn("Third body cites Extended Data Fig. 1", r1_txt)

        # baseline_sections/ preserved; absorbed working files in sections/ deleted
        self.assertTrue(r1_base.is_file() and r2_base.is_file() and r3_base.is_file())
        self.assertFalse(r2_sec.exists())
        self.assertFalse(r3_sec.exists())

        m1 = self.load_manifest(run_d)
        sec_ids1 = [s["id"] for s in m1["sections"]]
        self.assertNotIn("results_02", sec_ids1)
        self.assertNotIn("results_03", sec_ids1)
        r1_rec = self.section_rec(run_d, "results_01")
        self.assertEqual(r1_rec["heading"], "Unified structural findings")
        self.assertEqual(r1_rec["merged_from"], ["results_02", "results_03"])
        self.assertEqual(
            r1_rec["merged_from_files"],
            [by0["results_02"]["baseline_section_file"], by0["results_03"]["baseline_section_file"]],
        )
        # Legend ownership merged onto results_01 (both figure_pairing and direct section keys!)
        self.assertEqual(
            set(m1["figure_pairing"]["results_01"]["owned_legend_sections"]),
            {"legend_main_01", "legend_main_02", "legend_ed_01"},
        )
        self.assertEqual(r1_rec["owned_legend_sections"], ["legend_main_01", "legend_main_02"])
        self.assertEqual(r1_rec["readonly_legend_sections"], [])

        # Passport dropped absorbed IDs AND invalidated dst checkpoint; untouched discussion stays; verify-resume PASSES
        pp1 = self.load_passport(run_d)
        for dropped in ("results_01", "results_02", "results_03"):
            self.assertNotIn(dropped, pp1["completed_sections"])
        self.assertIn("discussion", pp1["completed_sections"])
        self.run_ok(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_d))

        # Chained merge: results + discussion with --keep-subheadings -> combined_results_discussion
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "merge-sections",
            "--run-dir", str(run_d), "--into", "results_01", "--from", "discussion", "--keep-subheadings",
        )
        r1_txt2 = self.section_path(run_d, "results_01").read_text(encoding="utf-8")
        self.assertIn("## Discussion", r1_txt2)
        self.assertIn("Discussion synthesis ties all three findings together.", r1_txt2)
        m2 = self.load_manifest(run_d)
        r1_rec2 = self.section_rec(run_d, "results_01")
        self.assertTrue(r1_rec2.get("combined_results_discussion"))
        self.assertTrue(m2["layout_flags"]["combined_results_discussion"])
        self.assertFalse(m2["layout_flags"]["has_separate_discussion"])
        self.assertEqual(r1_rec2["merged_from"], ["results_02", "results_03", "discussion"])
        self.assertEqual(
            r1_rec2["merged_from_files"],
            [
                by0["results_02"]["baseline_section_file"],
                by0["results_03"]["baseline_section_file"],
                by0["discussion"]["baseline_section_file"],
            ],
        )
        self.assertTrue(disc_base.is_file())
        self.run_ok(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_d))

        # 2. Transitive nested merge: results_03 -> results_02, then results_02 -> results_01 accumulates both!
        run_nest = self.tmp / "run_v15_merge_nested"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(draft_p), "--out", str(run_nest))
        mn0 = {s["id"]: s for s in self.load_manifest(run_nest)["sections"]}
        self.run_ok(PA_SCRIPTS / "manifest_ops.py", "merge-sections", "--run-dir", str(run_nest), "--into", "results_02", "--from", "results_03")
        self.run_ok(PA_SCRIPTS / "manifest_ops.py", "merge-sections", "--run-dir", str(run_nest), "--into", "results_01", "--from", "results_02")
        r1_nest = self.section_rec(run_nest, "results_01")
        self.assertEqual(r1_nest["merged_from"], ["results_02", "results_03"])
        self.assertEqual(
            r1_nest["merged_from_files"],
            [mn0["results_02"]["baseline_section_file"], mn0["results_03"]["baseline_section_file"]],
        )

        # 3. Transfer Ledger guards & --repoint-transfers + self-transfer collision vs allowed after rejected
        run_rep = self.tmp / "run_v15_merge_repoint"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(draft_p), "--supp", str(supp_p), "--out", str(run_rep))
        m_rep = self.load_manifest(run_rep)
        supp_id = next(s["id"] for s in m_rep["sections"] if s["role"] == "supplement")
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_rep), "--id", "T_OUT", "--kind", "demote_to_supp",
            "--from", "results_02", "--to", supp_id, "--summary", "Out", "--excerpt", "61.5%",
        )
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_rep), "--id", "T_IN", "--kind", "move",
            "--from", "results_03", "--to", "results_02", "--summary", "In", "--excerpt", "73.0%",
        )
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_rep), "--id", "T_SELF_COL", "--kind", "move",
            "--from", "results_01", "--to", "results_02", "--summary", "Collision", "--excerpt", "84.2%",
        )
        m_rep_before = (run_rep / "manifest.json").read_bytes()
        # Active transfer without --repoint-transfers -> ABORT
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "merge-sections",
            "--run-dir", str(run_rep), "--into", "results_01", "--from", "results_02",
            expect_in="--repoint-transfers",
        )
        # Active self-transfer collision under --repoint-transfers -> ABORT
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "merge-sections",
            "--run-dir", str(run_rep), "--into", "results_01", "--from", "results_02", "--repoint-transfers",
            expect_in="self-transfer collision",
        )
        self.assertEqual((run_rep / "manifest.json").read_bytes(), m_rep_before)
        # Reject T_SELF_COL -> now --repoint-transfers SUCCEEDS and rewrites T_OUT source & T_IN target!
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_rep), "--id", "T_SELF_COL", "--status", "rejected")
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "merge-sections",
            "--run-dir", str(run_rep), "--into", "results_01", "--from", "results_02", "--repoint-transfers",
        )
        led_rep = {t["id"]: t for t in self.load_ledger(run_rep)["transfers"]}
        self.assertEqual(led_rep["T_OUT"]["source_section"], "results_01")
        self.assertEqual(led_rep["T_IN"]["target_section"], "results_01")
        self.assertEqual(led_rep["T_SELF_COL"]["target_section"], "results_02")

        # 4. All remaining fail-closed guards (zero disk mutation verified)
        run_g = self.tmp / "run_v15_merge_guards"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(draft_p), "--supp", str(supp_p), "--out", str(run_g))
        mg = self.load_manifest(run_g)
        g_supp = next(s["id"] for s in mg["sections"] if s["role"] == "supplement")
        g_meth = next(s["id"] for s in mg["sections"] if s["role"] == "methods")
        g_hdr = next(s["id"] for s in mg["sections"] if s["role"] == "results_header")
        # Unlock forbidden structural roles to prove role guard rejects them even when editable=True!
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "set-editable",
            "--run-dir", str(run_g), "--editable", "true",
            "--id", "frontmatter", "--id", "references", "--id", "legend_main_01", "--id", g_hdr,
        )
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "set-editable",
            "--run-dir", str(run_g), "--editable", "false", "--id", "results_03",
        )
        mg_before = (run_g / "manifest.json").read_bytes()
        for extra_args, needle in (
            (["--into", "results_01", "--from", "results_01"], "cannot also appear in --from"),
            (["--into", "results_01", "--from", "results_02", "--from", "results_02"], "duplicate section IDs"),
            (["--into", "results_01", "--from", g_supp], "differs from --into"),
            (["--into", "results_01", "--from", "results_03"], "not editable"),
            (["--into", "results_01", "--from", "frontmatter"], "non-body/structural role"),
            (["--into", "results_01", "--from", "references"], "non-body/structural role"),
            (["--into", "results_01", "--from", "legend_main_01"], "non-body/structural role"),
            (["--into", "results_01", "--from", g_hdr], "non-body/structural role"),
            (["--into", "results_01", "--from", g_meth], "incompatible roles"),
            (["--into", "results_01", "--from", "results_02", "--heading", "   "], "--heading must be non-empty"),
        ):
            self.run_fail(
                PA_SCRIPTS / "manifest_ops.py", "merge-sections",
                "--run-dir", str(run_g), *extra_args, expect_in=needle,
            )
        self.assertEqual((run_g / "manifest.json").read_bytes(), mg_before)

    def test_v15_manifest_ops_split_section_happy_and_guards(self) -> None:
        draft_p = self.tmp / "v15_split_draft.md"
        draft_text = (
            "# Split Section Test Study\n\n"
            "## Results\n\n"
            "### Composite section\n\n"
            "First paragraph establishes primary accuracy 84.2% (Fig. 1a).\n\n"
            "```python\n"
            "def keep_intact():\n"
            "    x = 1\n"
            "\n"
            "    return x + 1\n"
            "```\n\n"
            "| Metric | Score |\n"
            "|---|---:|\n"
            "| AUROC | 0.91 |\n"
            "| AUPRC | 0.88 |\n\n"
            "Extended controls verify stability across cohorts (Extended Data Fig. 1).\n\n"
            "### Single block section\n\n"
            "Only one paragraph exists here.\n\n"
            "## Discussion\n\n"
            "Opening discussion paragraph frames biological scope.\n\n"
            "Second theme addresses methodological boundaries.\n\n"
            "## Main Figure Legends\n\n"
            "**Fig. 1 | Primary accuracy.** Panel a.\n\n"
            "## Extended Data Figure Legends\n\n"
            "**Extended Data Fig. 1 | Stability controls.** Panel a.\n\n"
            "## References\n\n1. Alpha (2024).\n"
        )
        draft_p.write_text(draft_text, encoding="utf-8")
        run_d = self.tmp / "run_v15_split"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(draft_p), "--out", str(run_d))

        # 1. --after-paragraph 3 keeps para 1 + fenced code block (with internal blank line!) + Markdown table intact;
        #    inherits ### heading; splits legend ownership (Fig. 1 vs Extended Data Fig. 1); invalidates passport
        self.run_ok(
            PA_SCRIPTS / "passport.py", "mark-section",
            "--run-dir", str(run_d), "--section", "results_01,discussion", "--agent", "worker-1",
        )
        # Seed direct section-level owned_legend_sections too to verify direct partitioning
        m_pre = self.load_manifest(run_d)
        for s in m_pre["sections"]:
            if s["id"] == "results_01":
                s["owned_legend_sections"] = ["legend_main_01", "legend_ed_01"]
                s["readonly_legend_sections"] = []
        (run_d / "manifest.json").write_text(json.dumps(m_pre, indent=2), encoding="utf-8")

        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "split-section",
            "--run-dir", str(run_d), "--id", "results_01", "--new-id", "results_01b",
            "--heading", "Stability controls", "--after-paragraph", "3",
        )
        m1 = self.load_manifest(run_d)
        ids1 = [s["id"] for s in m1["sections"]]
        self.assertEqual(ids1.index("results_01b"), ids1.index("results_01") + 1)
        r1_rec = self.section_rec(run_d, "results_01")
        r1b_rec = self.section_rec(run_d, "results_01b")
        self.assertEqual(r1b_rec["split_from"], "results_01")
        self.assertTrue(r1b_rec["is_new"])
        self.assertEqual(r1b_rec["start_line"], 0)
        self.assertEqual(r1b_rec["end_line"], 0)

        r1_txt = self.section_path(run_d, "results_01").read_text(encoding="utf-8")
        r1b_txt = self.section_path(run_d, "results_01b").read_text(encoding="utf-8")
        self.assertIn("    x = 1\n\n    return x + 1\n```", r1_txt, msg="Fenced code block internal blank line must stay intact!")
        self.assertIn("| Metric | Score |\n|---|---:|\n| AUROC | 0.91 |\n| AUPRC | 0.88 |", r1_txt, msg="Markdown table must stay intact!")
        self.assertNotIn("Extended Data Fig. 1", r1_txt)
        self.assertTrue(r1b_txt.startswith("### Stability controls\n\n"), msg=f"Inherited ### level failed: {r1b_txt[:60]!r}")
        self.assertIn("Extended Data Fig. 1", r1b_txt)

        # Legend ownership split cleanly (both figure_pairing and direct section keys)
        self.assertEqual(m1["figure_pairing"]["results_01"]["owned_legend_sections"], ["legend_main_01"])
        self.assertEqual(m1["figure_pairing"]["results_01b"]["owned_legend_sections"], ["legend_ed_01"])
        self.assertEqual(r1_rec["owned_legend_sections"], ["legend_main_01"])
        self.assertEqual(r1b_rec["owned_legend_sections"], ["legend_ed_01"])

        # Passport invalidated results_01 while keeping discussion; verify-resume PASSES
        pp1 = self.load_passport(run_d)
        self.assertNotIn("results_01", pp1["completed_sections"])
        self.assertIn("discussion", pp1["completed_sections"])
        self.run_ok(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_d))

        # 2. --at-pattern + --heading-level override (## discussion -> ### override) vs inherited level
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "split-section",
            "--run-dir", str(run_d), "--id", "discussion", "--new-id", "discussion_02",
            "--heading", "Methodological boundaries", "--at-pattern", "^Second theme", "--heading-level", "3",
        )
        d2_txt = self.section_path(run_d, "discussion_02").read_text(encoding="utf-8")
        self.assertTrue(d2_txt.startswith("### Methodological boundaries\n\n"))
        self.assertIn("Second theme addresses methodological boundaries.", d2_txt)
        # Also test --heading-level 2 override on a ### results section (split results_01 between para 1 and fenced block)
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "split-section",
            "--run-dir", str(run_d), "--id", "results_01", "--new-id", "results_01_code",
            "--heading", "Implementation artifacts", "--at-pattern", "def keep_intact", "--heading-level", "2",
        )
        self.assertTrue(self.section_path(run_d, "results_01_code").read_text(encoding="utf-8").startswith("## Implementation artifacts\n\n"))

        # 3. CRLF preservation on both halves
        crlf_p = self.tmp / "v15_split_crlf.md"
        crlf_p.write_bytes(draft_text.replace("\n", "\r\n").encode("utf-8"))
        run_crlf = self.tmp / "run_v15_split_crlf"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(crlf_p), "--out", str(run_crlf))
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "split-section",
            "--run-dir", str(run_crlf), "--id", "discussion", "--new-id", "discussion_crlf",
            "--heading", "CRLF Second", "--after-paragraph", "1",
        )
        for sid in ("discussion", "discussion_crlf"):
            raw = self.section_path(run_crlf, sid).read_bytes()
            self.assertIn(b"\r\n", raw)
            self.assertNotIn(b"\n", raw.replace(b"\r\n", b""), msg=f"Bare LF leaked in {sid}")
        # Inherited ## level on discussion -> discussion_crlf
        self.assertTrue(self.section_path(run_crlf, "discussion_crlf").read_bytes().startswith(b"## CRLF Second\r\n\r\n"))

        # 4. Fail-closed guards (zero disk mutation)
        g_hdr = next(s["id"] for s in self.load_manifest(run_d)["sections"] if s["role"] == "results_header")
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "set-editable",
            "--run-dir", str(run_d), "--editable", "true",
            "--id", "frontmatter", "--id", "references", "--id", "legend_main_01", "--id", g_hdr,
        )
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "set-editable",
            "--run-dir", str(run_d), "--editable", "false", "--id", "results_01",
        )
        m_guard_before = (run_d / "manifest.json").read_bytes()
        for extra_args, needle in (
            (["--id", "results_01_code", "--new-id", "../evil", "--heading", "Bad", "--after-paragraph", "1"], "invalid --new-id"),
            (["--id", "results_01_code", "--new-id", "bad.id", "--heading", "Bad", "--after-paragraph", "1"], "invalid --new-id"),
            (["--id", "results_01_code", "--new-id", "results_01b", "--heading", "Dup", "--after-paragraph", "1"], "already exists"),
            (["--id", "results_01", "--new-id", "r1_locked", "--heading", "Locked", "--after-paragraph", "1"], "not editable"),
            (["--id", "frontmatter", "--new-id", "fm_2", "--heading", "Bad role", "--after-paragraph", "1"], "non-splittable role"),
            (["--id", "references", "--new-id", "ref_2", "--heading", "Bad role", "--after-paragraph", "1"], "non-splittable role"),
            (["--id", "legend_main_01", "--new-id", "leg_2", "--heading", "Bad role", "--after-paragraph", "1"], "non-splittable role"),
            (["--id", g_hdr, "--new-id", "hdr_2", "--heading", "Bad role", "--after-paragraph", "1"], "non-splittable role"),
            (["--id", "results_02", "--new-id", "r2b", "--heading", "Too short", "--after-paragraph", "1"], "at least 2 are required"),
            (["--id", "results_01_code", "--new-id", "r_oor0", "--heading", "OOR 0", "--after-paragraph", "0"], "out of range"),
            (["--id", "results_01_code", "--new-id", "r_oor2", "--heading", "OOR 2", "--after-paragraph", "2"], "out of range"),
            (["--id", "results_01_code", "--new-id", "r_nomatch", "--heading", "No match", "--at-pattern", "does_not_exist"], "did not match"),
            (["--id", "results_01_code", "--new-id", "r_p0", "--heading", "Para 0", "--at-pattern", "def keep_intact"], "matched paragraph 0"),
            (["--id", "results_01_code", "--new-id", "r_badrx", "--heading", "Bad regex", "--at-pattern", "[unclosed"], "invalid --at-pattern"),
        ):
            self.run_fail(
                PA_SCRIPTS / "manifest_ops.py", "split-section",
                "--run-dir", str(run_d), *extra_args, expect_in=needle,
            )
        self.assertEqual((run_d / "manifest.json").read_bytes(), m_guard_before)

    def test_v16_manifest_ops_split_repoint_and_revert_guards(self) -> None:
        # 1. Flat `## Results` (H2) split defaults child heading to H3; trailing `---` / HTML comment is NOT a bogus 0-word paragraph;
        #    split-section aborts on active outgoing transfer moving to new child unless --repoint-transfers is passed;
        #    boundary-spanning transfer aborts even with --repoint-transfers; revert-section fails closed on merged/split children!
        d = self.tmp / "v16_mo.md"
        s = self.tmp / "v16_mo_supp.md"
        d.write_text(
            "# T\n\n## Results\n\n"
            "First paragraph reports core discovery (84.2%).\n\n"
            "Second paragraph reports secondary validation (71.5%) to move later.\n\n"
            "---\n\n"
            "<!-- trailing html comment -->\n",
            encoding="utf-8",
        )
        s.write_text("# SI\n\n## Supplementary Note 1 | Archive\n\nBaseline note.\n", encoding="utf-8")
        run_d = self.tmp / "v16_mo_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(d), "--supp", str(s), "--out", str(run_d))
        m0 = self.load_manifest(run_d)
        res_id = next(x["id"] for x in m0["sections"] if x["role"] == "results")
        supp_id = next(x["id"] for x in m0["sections"] if x["role"] == "supplement")

        # Trailing `---` + comment must NOT count as a 3rd paragraph (--after-paragraph 2 must fail out of range!)
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "split-section",
            "--run-dir", str(run_d), "--id", res_id, "--new-id", "results_bogus",
            "--heading", "Bogus empty split", "--after-paragraph", "2",
            expect_in="out of range",
        )

        # Register outgoing transfer on paragraph 2
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_d), "--id", "T_SPLIT_1", "--from", res_id, "--to", supp_id,
            "--paragraph", "2", "--summary", "Demote secondary validation",
        )
        # Split without --repoint-transfers MUST abort!
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "split-section",
            "--run-dir", str(run_d), "--id", res_id, "--new-id", "results_02",
            "--heading", "Secondary validation", "--after-paragraph", "1",
            expect_in="--repoint-transfers",
        )
        # Also test boundary-spanning transfer abort (excerpt spanning ¶1 + ¶2)
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_d), "--id", "T_SPAN", "--kind", "move",
            "--from", res_id, "--to", supp_id, "--summary", "Spanning move",
            "--excerpt", "First paragraph reports core discovery (84.2%).\n\nSecond paragraph reports secondary validation (71.5%) to move later.",
        )
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "split-section",
            "--run-dir", str(run_d), "--id", res_id, "--new-id", "results_02",
            "--heading", "Secondary validation", "--after-paragraph", "1", "--repoint-transfers",
            expect_in="cuts across",
        )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_d), "--id", "T_SPAN", "--status", "rejected")

        # Now split WITH --repoint-transfers succeeds, defaults heading to `###`, and repoints T_SPLIT_1 to results_02!
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "split-section",
            "--run-dir", str(run_d), "--id", res_id, "--new-id", "results_02",
            "--heading", "Secondary validation", "--after-paragraph", "1", "--repoint-transfers",
        )
        child_txt = self.section_path(run_d, "results_02").read_text(encoding="utf-8")
        self.assertTrue(child_txt.startswith("### Secondary validation\n"), msg=f"Expected H3 default, got: {child_txt[:60]!r}")
        self.assertIn("<!-- trailing html comment -->", child_txt)
        led = self.load_ledger(run_d)
        t1 = next(t for t in led["transfers"] if t["id"] == "T_SPLIT_1")
        self.assertEqual(t1["source_section"], "results_02")

        # revert-section fails closed on split parent (`res_id`) while split_from child `results_02` exists,
        # AND rejects new child `results_02` (no Phase-0 baseline snapshot)
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "revert-section",
            "--run-dir", str(run_d), "--section", res_id,
            expect_in=("split", "results_02", "--force"),
        )
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "revert-section",
            "--run-dir", str(run_d), "--section", "results_02",
            expect_in="no Phase-0 baseline snapshot",
        )
        # Merge results_02 back into res_id and verify revert-section fails closed on merged_from target without --force
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_d), "--id", "T_SPLIT_1", "--status", "rejected")
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "merge-sections",
            "--run-dir", str(run_d), "--into", res_id, "--from", "results_02",
        )
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "revert-section",
            "--run-dir", str(run_d), "--section", res_id,
            expect_in=("merged_from", "--force"),
        )
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "revert-section",
            "--run-dir", str(run_d), "--section", res_id, "--force",
        )

    def test_manifest_ops_and_passport_coverage_guards(self) -> None:
        paths = self._write_synthetic_bundle()
        run_d = self.tmp / "cov_wf_run"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(paths["draft"]), "--supp", str(paths["supp"]), "--out", str(run_d),
        )

        # 1. cmd_reorder all 4 error guards: empty, duplicate, unknown, cross-source
        for bad_ids, needle in (
            ("", "at least one section ID"),
            ("results_01,results_01", "duplicate section IDs"),
            ("results_01,no_such_sec", "unknown section ID"),
            ("results_01,supp_01_01", "belongs to source"),
        ):
            self.run_fail(
                PA_SCRIPTS / "manifest_ops.py", "reorder",
                "--run-dir", str(run_d), "--source", "draft", "--ids", bad_ids,
                expect_in=needle,
            )

        # 2. cmd_add_source --title, second archive (`archive_02`), and section-ID collision increment
        new_supp = self.tmp / "SUPP_EXTRA.md"
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "add-source",
            "--run-dir", str(run_d), "--kind", "supplement",
            "--path", str(new_supp), "--title", "Custom Extra Supplement",
        )
        self.assertTrue(
            self.section_path(run_d, "supp_02_00_preamble").read_text(encoding="utf-8").startswith("# Custom Extra Supplement\n\n")
        )
        cut1 = self.tmp / "CUT_ONE.md"
        cut2 = self.tmp / "CUT_TWO.md"
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "add-source",
            "--run-dir", str(run_d), "--kind", "archive",
            "--path", str(cut1), "--title", "Custom Cut Archive",
        )
        self.assertTrue(
            self.section_path(run_d, "archive_00_preamble").read_text(encoding="utf-8").startswith("# Custom Cut Archive\n\n")
        )
        # Pre-seed an existing section with id == "archive_02_00_preamble" to trigger collision increment (`_02`)
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "add-section",
            "--run-dir", str(run_d), "--source", "archive", "--id", "archive_02_00_preamble",
            "--role", "archive", "--heading", "Collision sentinel",
        )
        r_a2 = self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "add-source",
            "--run-dir", str(run_d), "--kind", "archive", "--path", str(cut2),
        )
        self.assertIn("ADDED SOURCE [archive_02]", r_a2.stdout)
        self.assertIn("initial_section=archive_02_00_preamble_02", r_a2.stdout)

        # 3. cmd_merge_sections no-ledger path (runs cleanly when transfer_ledger.json is absent)
        (run_d / "transfer_ledger.json").unlink()
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "merge-sections",
            "--run-dir", str(run_d), "--into", "results_01", "--from", "results_02",
        )
        self.assertIn("results_02", self.section_rec(run_d, "results_01")["merged_from"])

        # 4. passport.py set-phase --renumbered & cmd_verify_resume missing-file guards
        bp = run_d / "MASTER_BLUEPRINT.md"
        bp.write_text("# Master Blueprint\n\nApproved.\n", encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "passport.py", "set-phase",
            "--run-dir", str(run_d), "--phase", "phase_2_wave1a_done",
            "--blueprint-path", str(bp), "--renumbered",
        )
        self.assertTrue(self.load_passport(run_d)["renumbered"])
        self.run_ok(
            PA_SCRIPTS / "passport.py", "mark-section",
            "--run-dir", str(run_d), "--section", "results_01", "--agent", "results-1",
        )
        # (a) Deleted checkpointed section file on disk
        r1_p = self.section_path(run_d, "results_01")
        r1_saved = r1_p.read_bytes()
        r1_p.unlink()
        self.run_fail(
            PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_d),
            expect_in="Checkpointed section file missing",
        )
        r1_p.write_bytes(r1_saved)
        # (b) Deleted locked blueprint
        bp.unlink()
        self.run_fail(
            PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_d),
            expect_in="Locked blueprint file is missing",
        )
        bp.write_text("# Master Blueprint\n\nApproved.\n", encoding="utf-8")
        # (c) Deleted live draft source file
        draft_saved = paths["draft"].read_bytes()
        paths["draft"].unlink()
        self.run_fail(
            PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_d),
            expect_in="Live source file missing",
        )
        paths["draft"].write_bytes(draft_saved)
        # (d) Checkpointed section ID no longer present in manifest.json
        pp_d = self.load_passport(run_d)
        pp_d["completed_sections"]["ghost_section_99"] = {"agent": "ghost", "sha256": "0" * 64}
        (run_d / "passport.json").write_text(json.dumps(pp_d, indent=2), encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_d),
            expect_in="no longer present in manifest.json",
        )

    def test_v161_workflow_comments_split_transfers_revert_and_h3(self) -> None:
        import _pa_shared as ps
        import split_manuscript as sm
        import transfer_ledger as tl

        # 1. Sandwiched HTML comments (`<!-- start -->\nProse\n<!-- end -->`) preserved as real prose
        #    in BOTH manifest_ops split-section AND transfer_ledger demote-paragraph!
        sandwiched = "<!-- start -->\nImportant finding (n = 50).\n<!-- end -->"
        self.assertFalse(ps.is_only_html_comments(sandwiched))
        self.assertTrue(ps.is_only_html_comments("<!-- a -->\n<!-- b -->"))

        d_sw = self.tmp / "v161_sw_draft.md"
        s_sw = self.tmp / "v161_sw_supp.md"
        d_sw.write_text(
            "# T\n\n## Results\n\n### Sandwiched Findings\n\n"
            f"{sandwiched}\n\n"
            "Second paragraph reports validation (84.2%).\n",
            encoding="utf-8",
        )
        s_sw.write_text("# SI\n\n## Supplementary Note 1 | Details\n\nBaseline.\n", encoding="utf-8")
        run_sw = self.tmp / "v161_sw_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(d_sw), "--supp", str(s_sw), "--out", str(run_sw))
        # demote-paragraph --paragraph 1 must capture the sandwiched finding (NOT skip it to paragraph 2!)
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph",
            "--run-dir", str(run_sw), "--id", "T_SW1", "--from", "results_01", "--to", "supp_01_01",
            "--paragraph", "1", "--summary", "Sandwiched prose check",
        )
        t_sw1 = next(t for t in self.load_ledger(run_sw)["transfers"] if t["id"] == "T_SW1")
        self.assertIn("Important finding (n = 50).", t_sw1["verbatim_excerpt"])
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_sw), "--id", "T_SW1", "--status", "rejected")
        # split-section --after-paragraph 1 keeps sandwiched prose in results_01 and puts validation in results_02!
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "split-section",
            "--run-dir", str(run_sw), "--id", "results_01", "--new-id", "results_02",
            "--heading", "Validation Split", "--after-paragraph", "1",
        )
        self.assertIn("Important finding (n = 50).", self.section_path(run_sw, "results_01").read_text(encoding="utf-8"))
        self.assertIn("Second paragraph reports validation (84.2%).", self.section_path(run_sw, "results_02").read_text(encoding="utf-8"))

        # 2. split-section Transfer Ledger soundness:
        #    (a) self-transfer collision (`target_section == new_clean`)
        #    (b) spanning copy_promote even when `sent_by` is set (`auto-copy-promote`)
        #    (c) incoming (`target_section == src_clean`) already-received transfer repointed to `new_clean`
        d_tr = self.tmp / "v161_tr_draft.md"
        s_tr = self.tmp / "v161_tr_supp.md"
        d_tr.write_text(
            "# T\n\n## Results\n\n### Primary\n\n"
            "First paragraph core metric 84.2%.\n\n"
            "Second paragraph received metric 77.7% from supplement.\n\n"
            "### Secondary\n\n"
            "Secondary source metric 63.4%.\n",
            encoding="utf-8",
        )
        s_tr.write_text("# SI\n\n## Supplementary Note 1 | Source\n\nOriginal source metric 77.7%.\n", encoding="utf-8")
        run_tr = self.tmp / "v161_tr_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(d_tr), "--supp", str(s_tr), "--out", str(run_tr))

        # (a) Self-transfer collision via propose --allow-new-target targeting planned `results_01b`
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_tr), "--id", "T_SELF", "--kind", "move",
            "--from", "results_01", "--to", "results_01b", "--allow-new-target",
            "--summary", "Move ¶2 to future split", "--excerpt", "Second paragraph received metric 77.7% from supplement.",
        )
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "split-section",
            "--run-dir", str(run_tr), "--id", "results_01", "--new-id", "results_01b",
            "--heading", "Split B", "--after-paragraph", "1", "--repoint-transfers",
            expect_in="self-transfer collision",
        )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_tr), "--id", "T_SELF", "--status", "rejected")

        # (b) Spanning copy_promote even when sent_by is already set (auto-copy-promote)
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_tr), "--id", "T_CP_SPAN", "--kind", "copy_promote",
            "--from", "results_01", "--to", "supp_01_01",
            "--summary", "Spanning copy promote",
            "--excerpt", "First paragraph core metric 84.2%.\n\nSecond paragraph received metric 77.7% from supplement.",
        )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_tr), "--id", "T_CP_SPAN", "--status", "approved")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(run_tr), "--id", "T_CP_SPAN", "--event", "sent", "--agent", "auto-copy-promote")
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "split-section",
            "--run-dir", str(run_tr), "--id", "results_01", "--new-id", "results_01b",
            "--heading", "Split B", "--after-paragraph", "1", "--repoint-transfers",
            expect_in="cuts across",
        )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_tr), "--id", "T_CP_SPAN", "--status", "rejected")

        # (c) Incoming already-received transfer (`supp_01_01 -> results_01`) whose text lands in split-off ¶2
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_tr), "--id", "T_IN", "--kind", "copy_promote",
            "--from", "supp_01_01", "--to", "results_01",
            "--summary", "Incoming metric 77.7%", "--excerpt", "Original source metric 77.7%.",
        )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_tr), "--id", "T_IN", "--status", "approved")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(run_tr), "--id", "T_IN", "--event", "sent", "--agent", "supp-1")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(run_tr), "--id", "T_IN", "--event", "received", "--agent", "results-1")
        # Without --repoint-transfers -> ABORTS!
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "split-section",
            "--run-dir", str(run_tr), "--id", "results_01", "--new-id", "results_01b",
            "--heading", "Split B", "--after-paragraph", "1",
            expect_in=("--repoint-transfers", "target_section"),
        )
        # With --repoint-transfers -> repoints T_IN.target_section -> results_01b and transfer_ledger verify passes!
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "split-section",
            "--run-dir", str(run_tr), "--id", "results_01", "--new-id", "results_01b",
            "--heading", "Split B", "--after-paragraph", "1", "--repoint-transfers",
        )
        t_in = next(t for t in self.load_ledger(run_tr)["transfers"] if t["id"] == "T_IN")
        self.assertEqual(t_in["target_section"], "results_01b")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "verify", "--run-dir", str(run_tr))

        # 3. revert-section --force on a merged section clears stale merged_from/merged_from_files & restores baseline_heading
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "merge-sections",
            "--run-dir", str(run_tr), "--into", "results_01", "--from", "results_02",
            "--heading", "Merged Temporary Heading",
        )
        merged_rec = self.section_rec(run_tr, "results_01")
        self.assertIn("results_02", merged_rec.get("merged_from", []))
        self.assertEqual(merged_rec["heading"], "Merged Temporary Heading")
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "revert-section",
            "--run-dir", str(run_tr), "--section", "results_01", "--force",
        )
        rev_rec = self.section_rec(run_tr, "results_01")
        self.assertNotIn("merged_from", rev_rec)
        self.assertNotIn("merged_from_files", rev_rec)
        self.assertEqual(rev_rec["heading"], "Primary")

        # 4. transfer_ledger._strip_inline_caption_paragraphs stops at `#` heading and `---` HR without blank line
        cap_no_blank = (
            "**Fig. 1 | Inline caption.** Continued caption line.\n"
            "### Immediate Heading\n"
            "Real prose after heading 91.5%.\n"
            "**Fig. 2 | Second caption.**\n"
            "---\n"
            "Real prose after HR 82.4%.\n"
        )
        stripped = tl._strip_inline_caption_paragraphs(cap_no_blank)
        self.assertIn("### Immediate Heading", stripped)
        self.assertIn("Real prose after heading 91.5%.", stripped)
        self.assertIn("---", stripped)
        self.assertIn("Real prose after HR 82.4%.", stripped)
        self.assertNotIn("Inline caption", stripped)

        # 5. Disk-aware filename collision in manifest_ops add-section & add-source
        stray_sec = run_tr / "sections" / "06_results_stray_stray_test.md"
        stray_sec.write_text("PRECIOUS STRAY ON DISK\n", encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "add-section",
            "--run-dir", str(run_tr), "--source", "draft", "--id", "results_stray",
            "--role", "results", "--heading", "Stray Test",
        )
        self.assertEqual(stray_sec.read_text(encoding="utf-8"), "PRECIOUS STRAY ON DISK\n")
        self.assertNotEqual(Path(self.section_rec(run_tr, "results_stray")["file"]).name, stray_sec.name)

        stray_src = run_tr / "sections" / "08_supp_02_00_preamble.md"
        stray_src.write_text("PRECIOUS STRAY SUPP\n", encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "add-source",
            "--run-dir", str(run_tr), "--kind", "supplement", "--path", str(self.tmp / "SUPP_DISK_COL.md"),
        )
        self.assertEqual(stray_src.read_text(encoding="utf-8"), "PRECIOUS STRAY SUPP\n")
        self.assertNotEqual(Path(self.section_rec(run_tr, "supp_02_00_preamble")["file"]).name, stray_src.name)

        # 6. split_manuscript._safe_body_density recognizes `###\tMethods comparison` via H3_RE (not treated as non-body!)
        tab_h3 = "###\tMethods comparison\n\nBody sentence with 84.2% accuracy.\n"
        dens_tab = sm._safe_body_density(tab_h3, "results")
        self.assertEqual(dens_tab["body_sentences"], 1)
        self.assertGreater(dens_tab["numbers_per_sentence"], 0.0)


class TestMultiComponentRegressions(_BasePaperArchitectTest):
    # 9. Template {{placeholder}} conservation, majority-vote legends, blockquotes, orphan legends, monoliths & one-off acronyms
    def test_templates_smart_legends_monoliths_and_one_off_acronyms(self) -> None:
        # 9a. Templated manuscript: split detection, template-aware density, Transfer Ledger {{token}} verification, check_integrity conservation
        tpl_draft = self.tmp / "tpl.template.md"
        tpl_supp = self.tmp / "tpl_supp.template.md"
        tpl_draft.write_text(
            "# Templated Study\n\n## Abstract\n\nAccuracy reached {{acc_main}} across cohorts.\n\n"
            "## Results\n\n### Primary evaluation\n\n"
            "Model reached {{acc_main}} ({{ci_main}}) on discovery, {{acc_ext}} ({{ci_ext}}) on external, and {{acc_rep}} ({{ci_rep}}) on replicates (Fig. 1a).\n\n"
            "Secondary ablation gave {{abl_a}} versus {{abl_b}}, {{abl_c}}, {{abl_d}}, and {{abl_e}}.\n\n"
            "Third check scored {{chk_1}}, {{chk_2}}, {{chk_3}}, {{chk_4}}, and {{chk_5}}.\n\n"
            "Fourth check scored {{chk_6}}, {{chk_7}}, {{chk_8}}, {{chk_9}}, and {{chk_10}}.\n\n"
            "Fifth check scored {{chk_11}}, {{chk_12}}, {{chk_13}}, {{chk_14}}, and {{chk_15}}.\n\n"
            "{{compfig:1}}\n\n"
            "**Fig. 1 | Inline templated caption.** Panel a shows {{acc_main}}.\n",
            encoding="utf-8",
        )
        tpl_supp.write_text(
            "# Supplement\n\n## Supplementary Note 1 | Ablations\n\nBaseline ablation summary.\n",
            encoding="utf-8",
        )
        run_tpl = self.tmp / "run_tpl"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(tpl_draft), "--supp", str(tpl_supp), "--out", str(run_tpl),
        )
        m_tpl = self.load_manifest(run_tpl)
        self.assertTrue(m_tpl["layout_flags"]["has_template_tokens"])
        self.assertTrue(m_tpl["layout_flags"]["inline_figures_in_results"])
        r1_rec = self.section_rec(run_tpl, "results_01")
        self.assertGreater(r1_rec["metrics"]["numbers_per_sentence"], 4.5)
        self.assertTrue(r1_rec["metrics"]["crowded"])
        ro_tpl = (run_tpl / "context/reverse_outline_baseline.md").read_text(encoding="utf-8")
        self.assertNotIn("{{compfig:1}}", ro_tpl)
        self.assertNotIn("Inline templated caption", ro_tpl)

        # Transfer Ledger verifies {{placeholder}} tokens (even with 0 literal digits!)
        excerpt_tpl = "Secondary ablation gave {{abl_a}} versus {{abl_b}}, {{abl_c}}, {{abl_d}}, and {{abl_e}}."
        self.run_ok(
                PA_SCRIPTS / "transfer_ledger.py", "propose",
                "--run-dir", str(run_tpl), "--id", "T01", "--kind", "demote_to_supp",
                "--from", "results_01", "--to", "supp_01_01",
                "--summary", "Move templated ablations", "--excerpt", excerpt_tpl,
            )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_tpl), "--id", "T01", "--status", "approved")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(run_tpl), "--id", "T01", "--event", "sent", "--agent", "r1")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(run_tpl), "--id", "T01", "--event", "received", "--agent", "s1")
        # Missing {{abl_a}}..{{abl_e}} in target section MUST FAIL!
        r_tl_fail = self.run_fail(PA_SCRIPTS / "transfer_ledger.py", "verify", "--run-dir", str(run_tpl))
        self.assertIn("{{abl_a}}", r_tl_fail.stdout)
        # Move sentence cleanly into supp_01_01 -> Transfer Ledger & check_integrity BOTH PASS!
        r1_f = run_tpl / r1_rec["file"]
        s1_f = self.section_path(run_tpl, "supp_01_01")
        r1_f.write_text(r1_f.read_text(encoding="utf-8").replace(excerpt_tpl, "Ablations stayed stable (Supplementary Note 1)."), encoding="utf-8")
        s1_f.write_text(s1_f.read_text(encoding="utf-8") + "\n" + excerpt_tpl + "\n", encoding="utf-8")
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_tpl), "--check-ledger")

        asm_d = run_tpl / "assembled/00_tpl.template.md"
        asm_s = run_tpl / "assembled/01_tpl_supp.template.md"
        self.run_ok(
            PA_SCRIPTS / "check_integrity.py",
            "--old", str(tpl_draft), "--new", str(asm_d),
            "--old-supp", str(tpl_supp), "--supp", str(asm_s),
        )

        # Mutating {{acc_main}} -> {{acc_typo}} MUST FAIL as BLOCKER!
        bad_tpl = self.tmp / "bad_tpl.template.md"
        bad_tpl.write_text(asm_d.read_text(encoding="utf-8").replace("{{acc_main}}", "{{acc_typo}}"), encoding="utf-8")
        r_ci_bad = self.run_fail(
            PA_SCRIPTS / "check_integrity.py",
            "--old", str(tpl_draft), "--new", str(bad_tpl),
            "--old-supp", str(tpl_supp), "--supp", str(asm_s),
        )
        self.assertIn("Dropped template placeholder", r_ci_bad.stdout)
        self.assertIn("Unknown/mutated template placeholder", r_ci_bad.stdout)

        # Unclosed {{broken in --section-check MUST FAIL!
        unclosed = self.tmp / "unclosed.md"
        unclosed.write_text("### Results\n\nBroken {{acc_main token here.\n", encoding="utf-8")
        r_unc = self.run_fail(PA_SCRIPTS / "check_integrity.py", "--section-check", "--new", str(unclosed))
        self.assertIn("unbalanced_template_braces", r_unc.stdout)

        # 9b. Smart majority-vote legend ownership, blockquote filtering, orphan legend, monoliths, list items & one-off acronyms
        mono_para = " ".join(f"word{i}" for i in range(215)) + "."
        wall_1s = " ".join(f"token{i}" for i in range(58)) + "."
        smart_d = self.tmp / "smart.md"
        smart_d.write_text(
            "# Smart Split Test\n\n## Introduction\n\n"
            "We analyze clustered regularly interspaced short palindromic repeats (CRISPR), "
            "zeta folding regimes (ZFRs), and quantitative zeta xeno yields (QZXY). "
            "ZFRs generalize well, and ZFRs scale across cohorts.\n\n"
            "## Results\n\n### First subsection\n\n"
            "> **Editorial note:** Retaining Figs. 1 and 2 in this version.\n\n"
            "Primary signal appears in Fig. 1a and Fig. 1b (passing preview of Fig. 2a).\n\n"
            f"{mono_para}\n\n"
            "### Second subsection\n\n"
            f"{wall_1s}\n\n"
            "Detailed breakdown in Fig. 2a, Fig. 2b, and Fig. 2c:\n\n"
            "1. **Regime 1:** First regime description.\n"
            "2. **Regime 2:** Second regime description.\n\n"
            "## Main Figure Legends\n\n"
            "**Fig. 1 | First figure.** Panel a.\n\n"
            "**Fig. 2 | Second figure.** Panels a–c.\n\n"
            "## Extended Data Figure Legends\n\n"
            "**Extended Data Fig. 9 | Orphan extended figure.** Uncited panel.\n",
            encoding="utf-8",
        )
        run_sm = self.tmp / "run_smart"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(smart_d), "--out", str(run_sm))
        m_sm = self.load_manifest(run_sm)
        # Majority vote gives legend_main_02 to results_02 (3 mentions vs 1 in results_01)!
        self.assertEqual(m_sm["figure_pairing"]["results_01"]["owned_legend_sections"], ["legend_main_01"])
        self.assertEqual(m_sm["figure_pairing"]["results_01"]["readonly_legend_sections"], ["legend_main_02"])
        self.assertEqual(m_sm["figure_pairing"]["results_02"]["owned_legend_sections"], ["legend_main_02"])
        # Orphan Extended Data Fig. 9 detected!
        self.assertEqual([u["figure_key"] for u in m_sm["unassigned_legends"]], ["Extended Data Fig. 9"])
        # One-off acronym flags QZXY ONLY (skips universal CRISPR and non-universal 3-use ZFRs)!
        oo_names = [x["acronym"] for x in m_sm["one_off_acronyms"]]
        self.assertIn("QZXY", oo_names)
        self.assertNotIn("CRISPR", oo_names)
        self.assertNotIn("ZFRs", oo_names)
        # Reverse Outline tags Blockquote, MONOLITH >200w, 1-SENT WALL, and clean numbered list items
        ro_sm = (run_sm / "context/reverse_outline_baseline.md").read_text(encoding="utf-8")
        self.assertIn("_[Blockquote / Note,", ro_sm)
        self.assertIn("MONOLITH >200w", ro_sm)
        self.assertIn("1-SENT WALL", ro_sm)
        self.assertIn("1. **Regime 1:** First regime description.", ro_sm)
        self.assertIn("2. **Regime 2:** Second regime description.", ro_sm)

        # 9c. Portable sibling template source detection (docs/<study>/draft.md -> src/<study>/draft.template.md)
        docs_dir = self.tmp / "proj/docs/demo_study"
        src_dir = self.tmp / "proj/src/demo_study"
        docs_dir.mkdir(parents=True)
        src_dir.mkdir(parents=True)
        ren_draft = docs_dir / "draft.md"
        tpl_src = src_dir / "draft.template.md"
        ren_draft.write_text("# Rendered Draft\n\n## Results\n\nAccuracy reached 88.4%.\n", encoding="utf-8")
        tpl_src.write_text("# Rendered Draft\n\n## Results\n\nAccuracy reached {{acc_main}}.\n", encoding="utf-8")
        run_det = self.tmp / "run_det"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(ren_draft), "--out", str(run_det))
        m_det = self.load_manifest(run_det)
        self.assertEqual(m_det["detected_template_source"], str(tpl_src.resolve()))
        self.assertIn("Template source detected", (run_det / "context/manuscript_map.md").read_text(encoding="utf-8"))

    # 10. Release-audit hardening: all 15 script bug fixes + Phase 4 Layer C FINAL_REVIEW.md embedding
    def test_release_audit_hardening_and_final_review(self) -> None:
        import assemble_manuscript as am

        # 10a. Independent SI ## References must NOT be rewritten with Main Text citation permutation (#1)
        si_dir = self.tmp / "indep_si"
        si_dir.mkdir()
        d_indep = si_dir / "draft.md"
        s_indep = si_dir / "SUPPLEMENTARY.md"
        d_indep.write_text(
            "# Study\n\n## Results\n\nFirst claim [2] and second claim [1].\n\n"
            "## References\n\n1. Main Alpha.\n2. Main Beta.\n",
            encoding="utf-8",
        )
        s_indep_orig = (
            "# Supplementary Information\n\n## Supplementary Note 1: Controls\n\n"
            "SI cites local refs [1] and [2].\n\n## References\n\n1. SI Local One.\n2. SI Local Two.\n"
        )
        s_indep.write_text(s_indep_orig, encoding="utf-8")
        r_indep = self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(d_indep), "--supp", str(s_indep), "--renumber-citations",
        )
        self.assertIn("SKIPPED citation sync", r_indep.stdout)
        self.assertEqual(s_indep.read_text(encoding="utf-8"), s_indep_orig)
        self.assertIn("First claim [1] and second claim [2].", d_indep.read_text(encoding="utf-8"))

        # 10b. Embedded ## References compaction ([1, 3] -> [1, 2]) passes check_integrity without --refs (#6a)
        emb_old = si_dir / "emb_old.md"
        emb_new = si_dir / "emb_new.md"
        emb_old.write_text(
            "# Study\n\n## Results\n\nClaims [1, 3].\n\n## References\n\n1. Ref One.\n2. Uncited Ref Two.\n3. Ref Three.\n",
            encoding="utf-8",
        )
        shutil.copy2(emb_old, emb_new)
        self.run_ok(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(emb_new), "--renumber-citations")
        self.assertIn("Claims [1, 2].", emb_new.read_text(encoding="utf-8"))
        self.run_ok(PA_SCRIPTS / "check_integrity.py", "--old", str(emb_old), "--new", str(emb_new))

        # 10c. Supplementary Note compaction + Supporting/UPPERCASE heading + fenced `# comment` + sticky S1, 2, and 3 (#6b, #10)
        sn_dir = self.tmp / "supp_notes_rn"
        sn_dir.mkdir()
        sn_d_old = sn_dir / "draft_old.md"
        sn_s_old = sn_dir / "supp_old.md"
        sn_d_new = sn_dir / "draft_new.md"
        sn_s_new = sn_dir / "supp_new.md"
        sn_d_old.write_text(
            "# Study\n\n## Results\n\nDetails in Supplementary Note 3 and Supplementary Note 1.\n",
            encoding="utf-8",
        )
        sn_s_old.write_text(
            "# Supplementary Information\n\n"
            "## SUPPLEMENTARY NOTE 1: Baseline Protocol\n\nBody alpha text with fenced snippet:\n\n"
            "```bash\n# shell comment that must not truncate note body\necho ok\n```\n\nTrailing line.\n\n"
            "## Supporting Note 2: Uncited Appendix\n\nUnused appendix text.\n\n"
            "## Supporting Note 3: Sensitivity Calibration\n\nBody gamma referencing Supplementary Note 1.\n",
            encoding="utf-8",
        )
        shutil.copy2(sn_d_old, sn_d_new)
        shutil.copy2(sn_s_old, sn_s_new)
        r_sn_rn = self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(sn_d_new), "--supp", str(sn_s_new), "--renumber-supp-notes",
        )
        self.assertIn("NOTE BIJECTION VERIFIED", r_sn_rn.stdout)
        self.assertIn("Supplementary Note 1 and Supplementary Note 2", sn_d_new.read_text(encoding="utf-8"))
        self.assertIn("## Supporting Note 1: Sensitivity Calibration", sn_s_new.read_text(encoding="utf-8"))
        self.assertIn("## SUPPLEMENTARY NOTE 2: Baseline Protocol", sn_s_new.read_text(encoding="utf-8"))
        # check_integrity reconciles renumbered Supplementary Note 3 -> Note 1 cleanly (0 BLOCKER!)
        self.run_ok(
            PA_SCRIPTS / "check_integrity.py",
            "--old", str(sn_d_old), "--new", str(sn_d_new),
            "--old-supp", str(sn_s_old), "--supp", str(sn_s_new),
        )
        # Genuine drop of a Supplementary Note MUST still FAIL
        sn_d_drop = sn_dir / "draft_drop.md"
        sn_d_drop.write_text("# Study\n\n## Results\n\nDetails in Supplementary Note 1 only.\n", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "check_integrity.py",
            "--old", str(sn_d_old), "--new", str(sn_d_drop),
            "--old-supp", str(sn_s_old), "--supp", str(sn_s_new),
            expect_in="Supplementary Note",
        )
        # Sticky `S` prefix in `Supplementary Notes S1, 2, and 3`
        sticky_d = sn_dir / "sticky_d.md"
        sticky_s = sn_dir / "sticky_s.md"
        sticky_d.write_text("# Study\n\n## Results\n\nSee Supplementary Note S2 and Supplementary Notes S1, 2, and 3.\n", encoding="utf-8")
        sticky_s.write_text(
            "# SI\n\n## Supplementary Note S1: First\n\nA.\n\n## Supplementary Note S2: Second\n\nB.\n\n## Supplementary Note S3: Third\n\nC.\n",
            encoding="utf-8",
        )
        self.run_ok(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(sticky_d), "--supp", str(sticky_s), "--renumber-supp-notes")
        self.assertIn("Supplementary Notes S1–S3", sticky_d.read_text(encoding="utf-8"))

        # 10d. stage_verify_shadow safety + subdir preservation, export_staged passport non-mutation,
        #      transfer_ledger --allow-new-target, manifest_ops safety, audit-hash missing-source & rollback,
        #      --check-ledger --write-audit-hashes pure_staged_only, ED Fig. companion sync, FINAL_REVIEW.md (#2,#3,#4,#9,#12,#13,#14)
        sub_proj = self.tmp / "sub_proj"
        (sub_proj / "supplement").mkdir(parents=True)
        ext_dir = self.tmp / "ext_shared"
        ext_dir.mkdir()
        d_sub = sub_proj / "draft.md"
        s_sub = sub_proj / "supplement" / "SUPPLEMENTARY.md"
        s_ext = ext_dir / "SUPPLEMENTARY.md"  # duplicate basename outside draft_parent
        d_sub.write_text(
            "# Subdir Study\n\n## Results\n\nAccuracy was 84.2% (Extended Data Fig. 1a) [2] and [1].\n\n"
            "## References\n\n1. Alpha.\n2. Beta.\n",
            encoding="utf-8",
        )
        s_sub.write_text("# Supplement\n\n## Supplementary Note 1\n\nExtra value 19.5%.\n", encoding="utf-8")
        s_ext.write_text("# External Supp\n\n## Supplementary Note 2\n\nExternal value 41.2%.\n", encoding="utf-8")
        (sub_proj / "FIGURE_SPEC.md").write_text("# Figure Spec\n\n## ED Fig. 1\nPanels a–b.\n", encoding="utf-8")
        run_sub = self.tmp / "run_sub"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(d_sub), "--supp", str(s_sub), "--supp", str(s_ext), "--out", str(run_sub),
        )
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_sub))

        # #2: stage_verify_shadow MUST refuse run_dir, run_dir/baseline, run_dir/verify_shadow, and ancestor of draft
        for bad_dest in (run_sub, run_sub / "baseline", run_sub / "verify_shadow", sub_proj.parent):
            self.run_fail(
                PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_sub), "--stage-verify-shadow", str(bad_dest),
                expect_in="ABORT:",
                msg=f"Should have refused {bad_dest}",
            )
        self.assertTrue((run_sub / "baseline").is_dir())
        # Valid default stage_verify_shadow preserves `supplement/SUPPLEMENTARY.md` and disambiguates external duplicate
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_sub), "--stage-verify-shadow")
        sh_root = run_sub / "verify_shadow" / sub_proj.name
        self.assertTrue((sh_root / "supplement" / "SUPPLEMENTARY.md").is_file())
        self.assertIn("19.5%", (sh_root / "supplement" / "SUPPLEMENTARY.md").read_text(encoding="utf-8"))
        self.assertTrue((sh_root / "SUPPLEMENTARY.md").is_file())
        self.assertIn("41.2%", (sh_root / "SUPPLEMENTARY.md").read_text(encoding="utf-8"))

        # #4: export_staged MUST NOT mark passport.json applied=True
        exp_dir = self.tmp / "preview_export"
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_sub), "--export-staged", str(exp_dir))
        p_after_exp = self.load_passport(run_sub)
        self.assertFalse(p_after_exp["applied"])
        self.assertNotEqual(p_after_exp["phase"], "applied")

        # #12: manifest_ops invalid --after leaves zero orphan files, and add-source rejects existing file
        secs_before = set(os.listdir(run_sub / "sections"))
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "add-section",
            "--run-dir", str(run_sub), "--source", "supp_01", "--id", "supp_01_bad",
            "--role", "supplement", "--heading", "Bad After", "--after", "no_such_sec",
            expect_in="no_such_sec",
        )
        self.assertEqual(set(os.listdir(run_sub / "sections")), secs_before)
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "add-source",
            "--run-dir", str(run_sub), "--path", str(sub_proj / "FIGURE_SPEC.md"),
            expect_in=("already exists", "exists"),
        )

        # #3: transfer_ledger propose --allow-new-target -> decide fails before add-section, succeeds after!
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_sub), "--id", "T99", "--kind", "demote_to_supp",
            "--from", "results_01", "--to", "supp_01_new_note", "--summary", "Move stat", "--excerpt", "Accuracy was 84.2%.",
            expect_in="--allow-new-target",
        )
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_sub), "--id", "T99", "--kind", "demote_to_supp",
            "--from", "results_01", "--to", "supp_01_new_note", "--summary", "Move stat",
            "--excerpt", "Accuracy was 84.2%.", "--allow-new-target",
        )
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "decide",
            "--run-dir", str(run_sub), "--id", "T99", "--status", "approved",
            expect_in="supp_01_new_note",
        )
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "add-section",
            "--run-dir", str(run_sub), "--source", "supp_01", "--id", "supp_01_new_note",
            "--role", "supplement", "--heading", "Supplementary Note 3",
            "--content", "## Supplementary Note 3\n\nAccuracy was 84.2%.\n",
        )
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "decide",
            "--run-dir", str(run_sub), "--id", "T99", "--status", "approved",
        )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(run_sub), "--id", "T99", "--event", "sent", "--agent", "results-1")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(run_sub), "--id", "T99", "--event", "received", "--agent", "supp-1")

        # #13: --check-ledger --write-audit-hashes MUST stay pure_staged_only (not clobber renumbered assembled/)
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_sub))
        asm_d_sub = run_sub / "assembled" / "00_draft.md"
        self.run_ok(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(asm_d_sub), "--renumber-citations")
        rn_sha = sha256(asm_d_sub)
        self.run_ok(
            PA_SCRIPTS / "assemble_manuscript.py",
            "--run-dir", str(run_sub), "--check-ledger", "--write-audit-hashes",
        )
        self.assertEqual(sha256(asm_d_sub), rn_sha)

        # #9a: missing source in assembled_audit.sha256.json MUST abort apply_staged
        ah_p = run_sub / "assembled_audit.sha256.json"
        ah_data = json.loads(ah_p.read_text(encoding="utf-8"))
        ah_data["hashes"].pop("supp_02")
        ah_p.write_text(json.dumps(ah_data), encoding="utf-8")
        self.run_fail(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_sub), "--apply-staged", expect_in="missing from assembled_audit.sha256.json")

        # #14 & Layer C: ED Fig. 1 in FIGURE_SPEC.md matches Extended Data Fig. 1, and FINAL_REVIEW.md embeds in REVISION_DIFF.md
        (run_sub / "FINAL_REVIEW.md").write_text(
            "# Final Editorial Review\n\n- Narrative Arc: 3 -> 5 (IMPROVED)\n- `results_01`: IMPROVED\n",
            encoding="utf-8",
        )
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_sub), "--write-revision-diff")
        rd_txt = (run_sub / "REVISION_DIFF.md").read_text(encoding="utf-8")
        self.assertIn("## Final Editorial Improvement Review (Before -> After)", rd_txt)
        self.assertIn("Narrative Arc: 3 -> 5 (IMPROVED)", rd_txt)
        self.assertIn("Figure inventory and titles match assembled draft.", rd_txt)

        # #9b: apply_staged --force rollback restores pre-existing is_new=True file bytes (and unlinks genuinely new file)
        # AND cleans up newly created pre-apply backup dir when atomic_write_batch fails!
        rb_dir = self.tmp / "rollback_test"
        rb_dir.mkdir()
        rb_d = rb_dir / "draft.md"
        rb_d.write_text("# Rollback\n\n## Results\n\nOriginal draft.\n", encoding="utf-8")
        rb_run = self.tmp / "run_rb"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(rb_d), "--out", str(rb_run))
        rb_new_supp = rb_dir / "NEW_SUPP.md"
        self.run_ok(PA_SCRIPTS / "manifest_ops.py", "add-source", "--run-dir", str(rb_run), "--path", str(rb_new_supp))
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(rb_run))
        rb_new_supp.write_text("PRECIOUS USER CONTENT\n", encoding="utf-8")
        m_rb = self.load_manifest(rb_run)
        m_rb["sources"] = list(reversed(m_rb["sources"]))
        (rb_run / "manifest.json").write_text(json.dumps(m_rb), encoding="utf-8")
        orig_replace = os.replace
        rb_bk_dir = self.tmp / "rb_aborted_backup"
        def _fail_on_draft(src_p, dst_p):
            if Path(dst_p).resolve() == rb_d.resolve():
                raise OSError("Simulated disk error on second live file")
            return orig_replace(src_p, dst_p)
        with patch.object(os, "replace", _fail_on_draft):
            ok_rb, rb_msgs = am.apply_staged(rb_run, force=True, backup=True, backup_dir=rb_bk_dir)
        self.assertFalse(ok_rb)
        self.assertIn("rolled back cleanly", "\n".join(rb_msgs))
        self.assertFalse(rb_bk_dir.exists(), msg="Rolled-back apply must clean up newly created backup dir!")
        self.assertTrue(rb_new_supp.is_file(), msg="Rollback MUST NOT unlink pre-existing user file!")
        self.assertEqual(rb_new_supp.read_text(encoding="utf-8"), "PRECIOUS USER CONTENT\n")

        # Also verify atomic_write_batch unlinks a genuinely new (prev=None) file on second-write failure!
        rb_new_supp.unlink()
        with patch.object(os, "replace", _fail_on_draft):
            ok_rb2, rb_msgs2 = am.apply_staged(rb_run, force=True, backup=False)
        self.assertFalse(ok_rb2)
        self.assertIn("rolled back cleanly", "\n".join(rb_msgs2))
        self.assertFalse(rb_new_supp.exists(), msg="Rollback MUST unlink a newly created file when apply fails!")

        # #5: check_template_tokens without --old-supp and with inline code/math `{{arg}}` / `$\hat{{y}}$`
        t5_old = self.tmp / "t5_old.md"
        t5_new = self.tmp / "t5_new.md"
        t5_supp = self.tmp / "t5_supp.md"
        t5_old.write_text("# T\n\n## Results\n\nValue {{val_a}}.\n", encoding="utf-8")
        t5_new.write_text("# T\n\n## Results\n\nValue {{val_a}} using `{{cli_arg}}` and $\\hat{{y}}$.\n", encoding="utf-8")
        t5_supp.write_text("# S\n\n## Supplementary Note 1\n\nExtra {{supp_val}}.\n", encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "check_integrity.py",
            "--old", str(t5_old), "--new", str(t5_new), "--supp", str(t5_supp),
        )

        # #7: UTF-8 BOM + YAML frontmatter across renumber_manuscript, audit_numbers, check_integrity
        bom_old = self.tmp / "bom_old.md"
        bom_new = self.tmp / "bom_new.md"
        bom_txt = (
            "\ufeff---\ntitle: BOM Study\ntags: [2, 1]\nversion: 999\n---\n\n"
            "# BOM Study\n\n## Results\n\nEffect was −0.84 (ρ = 0.91, P = 10⁻¹²) [2] and [1].\n\n"
            "## References\n\n1. Ref One.\n2. Ref Two.\n"
        )
        bom_old.write_bytes(bom_txt.encode("utf-8"))
        bom_new.write_bytes(bom_txt.encode("utf-8"))
        self.run_ok(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(bom_new), "--renumber-citations")
        bom_after = bom_new.read_bytes().decode("utf-8")
        self.assertTrue(bom_after.startswith("\ufeff---\n"))
        self.assertIn("tags: [2, 1]", bom_after)
        self.assertIn("[1] and [2].", bom_after)
        # #8: Run check_integrity and audit_numbers WITHOUT PYTHONUTF8=1 on Unicode output
        env_no_utf8 = {k: v for k, v in os.environ.items() if k != "PYTHONUTF8"}
        r_bom_ci = run_subproc(PA_SCRIPTS / "check_integrity.py", "--old", str(bom_old), "--new", str(bom_new), env=env_no_utf8)
        self.assertEqual(r_bom_ci.returncode, 0, msg=r_bom_ci.stdout + r_bom_ci.stderr)
        r_bom_an = run_subproc(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect", "--json", "--old", str(bom_old), "--new", str(bom_new),
            env=env_no_utf8,
        )
        self.assertEqual(r_bom_an.returncode, 0, msg=r_bom_an.stdout + r_bom_an.stderr)
        an_json = json.loads(r_bom_an.stdout)
        self.assertNotIn("999", json.dumps(an_json))

        # #11: _join_sections_clean mixed CRLF/LF and leading-\n heading boundary
        self.assertEqual(
            am._join_sections_clean([b"Para.\n\n", b"## Head\r\n"], b"\r\n"),
            b"Para.\n\n## Head\r\n",
        )
        self.assertEqual(
            am._join_sections_clean([b"Para.", b"\n## Head\n"], b"\n"),
            b"Para.\n\n## Head\n",
        )

    # 11. Second-pass audit hardening: all 18 verified bugs & transfer-safe revert-section
    def test_second_audit_18_bugs_and_revert_section(self) -> None:
        import assemble_manuscript as am
        import split_manuscript as sm

        # Bug #1: Mid-section fenced code block (and trailing-space / indented closing fences) MUST NOT swallow rest of section!
        fence_d = self.tmp / "fence_mid.md"
        fence_d.write_text(
            "# Fence Study\n\n## Results\n\n### Subsection one\n\n"
            "Before code: Fig. 1a.\n\n"
            "```python\nx = 1\n```   \n\n"
            "After code: Fig. 2a, Fig. 2b, and Extended Data Fig. 1a.\n\n"
            "  ```bash\n  echo hi\n  ```\n\n"
            "### Subsection two\n\nSecond section body.\n\n"
            "## Main Figure Legends\n\n"
            "**Fig. 1 | First.** Panel a.\n\n"
            "**Fig. 2 | Second.** Panels a–b.\n\n"
            "## Extended Data Figure Legends\n\n"
            "**Extended Data Fig. 1 | ED one.** Panel a.\n",
            encoding="utf-8",
        )
        run_f = self.tmp / "run_fence"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(fence_d), "--out", str(run_f))
        m_f = self.load_manifest(run_f)
        sec_ids = [s["id"] for s in m_f["sections"]]
        self.assertIn("results_02", sec_ids)  # trailing-space/indented fence did NOT swallow `### Subsection two`!
        r1_metrics = next(s["metrics"] for s in m_f["sections"] if s["id"] == "results_01")
        self.assertEqual(r1_metrics["xref_counts"].get("Fig. 2"), 2)
        self.assertEqual(r1_metrics["xref_counts"].get("Extended Data Fig. 1"), 1)
        self.assertEqual(m_f["unassigned_legends"], [])

        # Bug #2: S-prefixed Supplementary Note compaction (S1, S3 -> S1, S2) MUST pass check_integrity!
        s_dir = self.tmp / "s_prefix_compact"
        s_dir.mkdir()
        sd_old = s_dir / "d_old.md"
        ss_old = s_dir / "s_old.md"
        sd_new = s_dir / "d_new.md"
        ss_new = s_dir / "s_new.md"
        sd_old.write_text("# S Study\n\n## Results\n\nSee Supplementary Note S1 and Supplementary Note S3.\n", encoding="utf-8")
        ss_old.write_text(
            "# SI\n\n## Supplementary Note S1: Alpha\n\nAlpha body.\n\n"
            "## Supplementary Note S2: Uncited\n\nUnused.\n\n"
            "## Supplementary Note S3: Gamma\n\nGamma body.\n",
            encoding="utf-8",
        )
        shutil.copy2(sd_old, sd_new)
        shutil.copy2(ss_old, ss_new)
        self.run_ok(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(sd_new), "--supp", str(ss_new), "--renumber-supp-notes")
        self.assertIn("Supplementary Note S1 and Supplementary Note S2", sd_new.read_text(encoding="utf-8"))
        self.run_ok(
            PA_SCRIPTS / "check_integrity.py",
            "--old", str(sd_old), "--new", str(sd_new), "--old-supp", str(ss_old), "--supp", str(ss_new),
        )

        # Bug #3: `$$` inside bash code fence + later equation `$$E=mc^2$$` MUST NOT swallow intermediate citations!
        bash_d = self.tmp / "bash_dollar.md"
        bash_d.write_text(
            "# Bash\n\n```bash\necho \"PID=$$\"\n```\n\n"
            "## Results\n\nClaim [2] then claim [1].\n\n$$E = mc^2$$\n\n"
            "## References\n\n1. Ref One.\n2. Ref Two.\n",
            encoding="utf-8",
        )
        self.run_ok(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(bash_d), "--renumber-citations")
        self.assertIn("Claim [1] then claim [2].", bash_d.read_text(encoding="utf-8"))

        # Bug #4 & Bug #10: Minor formatting edit to embedded reference MUST NOT false-BLOCK; dangling [99] MUST BLOCK!
        ref_old = self.tmp / "ref_fmt_old.md"
        ref_new = self.tmp / "ref_fmt_new.md"
        ref_bad = self.tmp / "ref_dangling.md"
        ref_old.write_text(
            "# Ref Study\n\n## Results\n\nClaims [1] and [2].\n\n"
            "## References\n\n1. Alpha, A. Title (2024)\n2. Beta, B. E. coli study (2024).\n",
            encoding="utf-8",
        )
        ref_new.write_text(
            "# Ref Study\n\n## Results\n\nClaims [1] and [2].\n\n"
            "## References\n\n1. Alpha, A. Title (2024).\n2. Beta, B. *E. coli* study (2024).\n",
            encoding="utf-8",
        )
        ref_bad.write_text(
            "# Ref Study\n\n## Results\n\nClaims [1], [2], and [99].\n\n"
            "## References\n\n1. Alpha, A. Title (2024).\n2. Beta, B. *E. coli* study (2024).\n",
            encoding="utf-8",
        )
        self.run_ok(PA_SCRIPTS / "check_integrity.py", "--old", str(ref_old), "--new", str(ref_new))
        r_dang = self.run_fail(PA_SCRIPTS / "check_integrity.py", "--old", str(ref_old), "--new", str(ref_bad))
        self.assertIn("Unresolved citation numbers", r_dang.stdout)

        # Bug #5 & Bug #12c: baseline_sections/ + manifest_ops.py revert-section (guarded on incoming transfers) + passport SHA verify
        rev_proj = self.tmp / "rev_proj"
        rev_proj.mkdir()
        rev_d = rev_proj / "draft.md"
        rev_d.write_text(
            "# Revert Study\n\n## Abstract\n\nSummary text.\n\n"
            "## Results\n\n### Part A\n\nAlpha metric 84.2%.\n\n### Part B\n\nBeta metric 91.5%.\n",
            encoding="utf-8",
        )
        run_rev = self.tmp / "run_rev"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(rev_d), "--out", str(run_rev))
        r1_rec = self.section_rec(run_rev, "results_01")
        r2_rec = self.section_rec(run_rev, "results_02")
        self.assertTrue((run_rev / r1_rec["baseline_section_file"]).is_file())
        # Edit results_01 and checkpoint comma-separated sections in passport.py (#12c)
        r1_p = run_rev / r1_rec["file"]
        r1_orig_bytes = r1_p.read_bytes()
        r1_p.write_text("### Part A\n\nChoppier rewritten alpha 84.2%.\n", encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "passport.py", "mark-section",
            "--run-dir", str(run_rev), "--section", "frontmatter,results_01", "--agent", "results-1",
        )
        self.run_ok(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_rev))
        # Modifying checkpointed section externally MUST fail verify-resume (#12c)
        r1_p.write_text("### Part A\n\nExternally tampered.\n", encoding="utf-8")
        r_vr_bad = self.run_fail(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_rev))
        self.assertIn("modified after mark-section", r_vr_bad.stderr)
        # Revert results_01 cleanly (no incoming transfers) -> restores exact baseline bytes & clears checkpoint!
        self.run_ok(PA_SCRIPTS / "manifest_ops.py", "revert-section", "--run-dir", str(run_rev), "--section", "results_01")
        self.assertEqual(r1_p.read_bytes(), r1_orig_bytes)
        p_rev = self.load_passport(run_rev)
        self.assertNotIn("results_01", p_rev["completed_sections"])
        # Incoming approved transfer to results_02 MUST block revert-section without --force!
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_rev), "--id", "T1", "--kind", "move",
            "--from", "results_01", "--to", "results_02", "--summary", "Move alpha", "--excerpt", "Alpha metric 84.2%.",
        )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_rev), "--id", "T1", "--status", "approved")
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "revert-section", "--run-dir", str(run_rev), "--section", "results_02",
            expect_in="approved incoming transfer",
        )
        # Missing passport.json MUST fail verify-resume (#12c)
        (run_rev / "passport.json").unlink()
        self.run_fail(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(run_rev), expect_in="passport.json")

        # Bug #6: Mixed S-prefix mismatch & intra-file duplicate Note headings MUST fail closed!
        mix_d = self.tmp / "mix_d.md"
        mix_s = self.tmp / "mix_s.md"
        mix_d.write_text("# M\n\n## Results\n\nSee Supplementary Note 2 and Supplementary Note 1.\n", encoding="utf-8")
        mix_s.write_text("# SI\n\n## Supplementary Note S1\n\nA.\n\n## Supplementary Note S2\n\nB.\n", encoding="utf-8")
        r_mix = self.run_fail(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(mix_d), "--supp", str(mix_s), "--renumber-supp-notes")
        self.assertIn("S-prefix mismatch", r_mix.stdout)
        dup_s = self.tmp / "dup_s.md"
        dup_s.write_text("# SI\n\n## Supplementary Note 1\n\nA.\n\n## Supplementary Note 1\n\nB.\n", encoding="utf-8")
        r_dup = self.run_fail(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(mix_d), "--supp", str(dup_s), "--renumber-supp-notes")
        self.assertIn("duplicate Supplementary Note", r_dup.stdout)

        # Bug #7: `---` HR before thematic `## Methods References` MUST NOT bypass `--flatten-ref-headings`!
        hr_d = self.tmp / "hr_d.md"
        hr_r = self.tmp / "hr_r.md"
        hr_d.write_text("# H\n\n## Results\n\nText [2] then [1].\n", encoding="utf-8")
        hr_r.write_text("# References\n\n1. Alpha (2024).\n\n---\n\n## Methods References\n\n2. Beta (2024).\n", encoding="utf-8")
        r_hr = self.run_fail(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(hr_d), "--refs", str(hr_r), "--renumber-citations")
        self.assertIn("thematic subheadings", r_hr.stdout)

        # Bug #8: Mid-file BOM prevented in renumber_manuscript & _join_sections_clean; underscore/plain legends padded!
        bom_n_d = self.tmp / "bom_n_d.md"
        bom_n_s = self.tmp / "bom_n_s.md"
        bom_n_d.write_text("# B\n\n## Results\n\nSee Supplementary Note 2 then Supplementary Note 1.\n", encoding="utf-8")
        bom_n_s.write_bytes("\ufeff## Supplementary Note 1: Alpha\n\nAlpha.\n\n## Supplementary Note 2: Beta\n\nBeta.\n".encode("utf-8"))
        self.run_ok(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(bom_n_d), "--supp", str(bom_n_s), "--renumber-supp-notes")
        bn_after = bom_n_s.read_bytes().decode("utf-8")
        self.assertTrue(bn_after.startswith("\ufeff## Supplementary Note 1: Beta"))
        self.assertEqual(bn_after.count("\ufeff"), 1)
        joined_bom = am._join_sections_clean([b"## Second\n\nBody.\n", b"\xef\xbb\xbf## First\n\nBody.\n"], b"\n")
        self.assertTrue(joined_bom.startswith(b"\xef\xbb\xbf## Second"))
        self.assertEqual(joined_bom.count(b"\xef\xbb\xbf"), 1)
        self.assertIn(b"Body.\n\n## First", joined_bom)
        self.assertEqual(
            am._join_sections_clean([b"__Fig. 1.__ One.\n", b"__Fig. 2.__ Two.\n"], b"\n"),
            b"__Fig. 1.__ One.\n\n__Fig. 2.__ Two.\n",
        )
        self.assertEqual(
            am._join_sections_clean([b"Fig. 1. One.\n", b"Fig. 2. Two.\n"], b"\n"),
            b"Fig. 1. One.\n\nFig. 2. Two.\n",
        )

        # Bug #9: audit_numbers --strict-architect allows valid intra-draft rounding (84.18% -> 84.2%), still blocks 84.7%, skips {{compfig:...}}
        an_old = self.tmp / "an_round_old.md"
        an_ok = self.tmp / "an_round_ok.md"
        an_bad = self.tmp / "an_round_bad.md"
        an_old.write_text(
            "# Study\n\n## Abstract\n\nAccuracy was 84.18%.\n\n"
            "{{compfig:fig1}}\n\n## Main Tables\n\n| Metric | Value |\n|---|---|\n| Acc | 84.18% |\n",
            encoding="utf-8",
        )
        an_ok.write_text(
            "# Study\n\n## Abstract\n\nAccuracy was 84.2%.\n\n"
            "{{compfig:fig1}}\n\n## Main Tables\n\n| Metric | Value |\n|---|---|\n| Acc | 84.18% |\n",
            encoding="utf-8",
        )
        an_bad.write_text(
            "# Study\n\n## Abstract\n\nAccuracy was 84.7%.\n\n"
            "{{compfig:fig1}}\n\n## Main Tables\n\n| Metric | Value |\n|---|---|\n| Acc | 84.18% |\n",
            encoding="utf-8",
        )
        an_rep = self.run_json(PA_SCRIPTS / "audit_numbers.py", "--strict-architect", "--json", "--old", str(an_old), "--new", str(an_ok))
        self.assertEqual(an_rep["body_before"]["words"], 3)  # {{compfig:fig1}} excluded from body words!
        self.run_fail(PA_SCRIPTS / "audit_numbers.py", "--strict-architect", "--old", str(an_old), "--new", str(an_bad))

        # Bug #11: Deleting {{acc_main}} from draft.template.md when --supp also has it MUST FAIL when --old-supp omitted;
        #          deleting structural {{compfig:fig1}} MUST FAIL even when --old-supp IS passed!
        t11_old = self.tmp / "t11_old.template.md"
        t11_drop = self.tmp / "t11_drop.template.md"
        t11_supp = self.tmp / "t11_supp.template.md"
        t11_old.write_text("# T\n\n## Results\n\nAccuracy {{acc_main}}.\n\n{{compfig:fig1}}\n", encoding="utf-8")
        t11_drop.write_text("# T\n\n## Results\n\nAccuracy dropped.\n\n{{compfig:fig1}}\n", encoding="utf-8")
        t11_supp.write_text("# S\n\n## Supplementary Note 1\n\nShared {{acc_main}} and {{compfig:fig1}}.\n", encoding="utf-8")
        r_t11_pp = self.run_fail(
            PA_SCRIPTS / "check_integrity.py",
            "--old", str(t11_old), "--new", str(t11_drop), "--supp", str(t11_supp),
        )
        self.assertIn("Dropped template placeholder", r_t11_pp.stdout)
        t11_drop_fig = self.tmp / "t11_drop_fig.template.md"
        t11_drop_fig.write_text("# T\n\n## Results\n\nAccuracy {{acc_main}}.\n", encoding="utf-8")
        r_t11_fig = self.run_fail(
            PA_SCRIPTS / "check_integrity.py",
            "--old", str(t11_old), "--new", str(t11_drop_fig),
            "--old-supp", str(t11_supp), "--supp", str(t11_supp),
        )
        self.assertIn("{{compfig:fig1}}", r_t11_fig.stdout)

        # Bug #14: ALL-CAPS `## TABLE S1` and `**FIGURE S1.**` recognized in check_integrity
        caps_d = self.tmp / "caps_d.md"
        caps_s = self.tmp / "caps_s.md"
        caps_d.write_text("# C\n\n## Results\n\nSee Table S1 and Fig. S1.\n", encoding="utf-8")
        caps_s.write_text("# SI\n\n## TABLE S1: Cohorts\n\nData.\n\n**FIGURE S1.** Distribution.\n", encoding="utf-8")
        self.run_ok(PA_SCRIPTS / "check_integrity.py", "--old", str(caps_d), "--new", str(caps_d), "--supp", str(caps_s))

        # Bug #15: Prose opening with bold `**Fig. 1** summarizes...` is NOT dropped as a caption
        paras = sm._extract_prose_paragraphs("### Sub\n\n**Fig. 1** summarizes the benchmark across 12,400 genomes.\n")
        self.assertEqual(len(paras), 1)
        self.assertIn("summarizes", paras[0])

        # Bug #16: transfer_ledger mixed exact + higher-precision multiplicity AND relaxed_key grouping
        import transfer_ledger as tl
        import audit_numbers as an_mod
        from collections import Counter
        # Need 84.2% twice; target has 84.2% once + 84.21% once -> MUST PASS (1 + 1 = 2)!
        ex_c = Counter({"84.2%": 1, "84.21%": 1})
        rel_c = Counter({an_mod.relaxed_key("84.2%"): 1, an_mod.relaxed_key("84.21%"): 1})
        r_idx = an_mod.build_supp_rounding_index(set(ex_c.keys()))
        self.assertEqual(tl._missing_tokens_for_counts({"84.2%": 2}, ex_c, rel_c, r_idx), [])
        # Need 84.2% (1x) AND 84.20% (1x); target has only single 84.2% -> MUST FAIL (need 2, found 1)!
        ex_1 = Counter({"84.2%": 1})
        rel_1 = Counter({an_mod.relaxed_key("84.2%"): 1})
        self.assertTrue(tl._missing_tokens_for_counts({"84.2%": 1, "84.20%": 1}, ex_1, rel_1, {}))

        # Bug #17: Lettered `Supplementary Notes 1a, 2` fails closed (not silently truncated), missing Note 99 aborts,
        # and two-pass renumber is atomic (pass 1 MUST NOT have mutated at_d on disk on either abort)!
        at_d = self.tmp / "at_d.md"
        at_s = self.tmp / "at_s.md"
        at_orig = "# A\n\n## Results\n\nCite [2] then [1]; see Supplementary Notes 1a, 2 and Supplementary Note 99.\n\n## References\n\n1. R1.\n2. R2.\n"
        at_d.write_text(at_orig, encoding="utf-8")
        at_s.write_text("# SI\n\n## Supplementary Note 1\n\nBody.\n", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(at_d), "--supp", str(at_s), "--renumber-citations", "--renumber-supp-notes",
            expect_in="unparseable/lettered",
        )
        self.assertEqual(at_d.read_text(encoding="utf-8"), at_orig)
        at_miss_orig = "# A\n\n## Results\n\nCite [2] then [1]; see Supplementary Note 1 and Supplementary Note 99.\n\n## References\n\n1. R1.\n2. R2.\n"
        at_d.write_text(at_miss_orig, encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(at_d), "--supp", str(at_s), "--renumber-citations", "--renumber-supp-notes",
            expect_in="missing=['99']",
        )
        self.assertEqual(at_d.read_text(encoding="utf-8"), at_miss_orig)

        # Bug #18 & Bug #13: stage_verify_shadow file-at-dest abort + companion collision guard + 4-backtick diff fence
        sh_proj = self.tmp / "sh18_proj"
        sh_ext = self.tmp / "sh18_ext"
        sh_proj.mkdir()
        sh_ext.mkdir()
        (sh_proj / "draft.md").write_text("# S\n\n## Results\n\n```python\nx = 1\n```\n", encoding="utf-8")
        (sh_proj / "NOTES.md").write_text("COMPANION NOTES\n", encoding="utf-8")
        (sh_ext / "NOTES.md").write_text("# External Supp\n\n## Supplementary Note 1\n\nExt.\n", encoding="utf-8")
        run_sh = self.tmp / "run_sh18"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(sh_proj / "draft.md"), "--supp", str(sh_ext / "NOTES.md"), "--out", str(run_sh))
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_sh))
        file_dest = run_sh / "verify_shadow" / "not_a_dir"
        file_dest.parent.mkdir(parents=True, exist_ok=True)
        file_dest.write_text("file\n", encoding="utf-8")
        r_file_sh = self.run_fail(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_sh), "--stage-verify-shadow", str(file_dest))
        self.assertIn("not a directory", r_file_sh.stdout)
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_sh), "--stage-verify-shadow")
        sh_out = run_sh / "verify_shadow" / sh_proj.name
        self.assertEqual((sh_out / "NOTES.md").read_text(encoding="utf-8"), "COMPANION NOTES\n")
        self.assertTrue((sh_out / "supp_01_NOTES.md").is_file())
        # Verify 4-backtick diff fence & BOM-stripped FINAL_REVIEW.md in REVISION_DIFF.md
        (run_sh / "assembled" / "00_draft.md").write_text("# S\n\n## Results\n\n```python\nx = 2\n```\n", encoding="utf-8")
        (run_sh / "FINAL_REVIEW.md").write_bytes("\ufeff# Final Review\n\n- `results_01`: IMPROVED\n".encode("utf-8"))
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_sh), "--write-revision-diff")
        rd18 = (run_sh / "REVISION_DIFF.md").read_text(encoding="utf-8")
        self.assertIn("````diff", rd18)
        self.assertNotIn("\ufeff", rd18)
        self.assertIn("`results_01`: IMPROVED", rd18)

    # 12. Live dry-run polish: backticked -fold/% normalization, live Reverse Outline subheadings, FIGURE_SPEC title sync
    def test_dry_run_polish_fold_outline_and_figspec_sync(self) -> None:
        # 12a. audit_numbers.py normalizes backticked/styled `-fold`, `×`, `%` (`17.1`-fold <-> 17.1-fold, `3.4–8.6`-fold)
        f_old = self.tmp / "fold_old.md"
        f_new = self.tmp / "fold_new.md"
        f_old.write_text(
            "# Study\n\n## Results\n\nDepletion reached `17.1`-fold (`3.4–8.6`-fold across strata) with `45.2`% coverage and `2.5`× gain.\n",
            encoding="utf-8",
        )
        f_new.write_text(
            "# Study\n\n## Results\n\nDepletion reached 17.1-fold (3.4–8.6-fold across strata) with 45.2% coverage and 2.5× gain.\n",
            encoding="utf-8",
        )
        self.run_ok(PA_SCRIPTS / "audit_numbers.py", "--strict-architect", "--strict-no-add", "--old", str(f_old), "--new", str(f_new))

        # 12b. Live Reverse Outline subheadings + FIGURE_SPEC.md title sync (Main & ED Figs, zero false positives on unchanged)
        p_dir = self.tmp / "dryrun_sync_proj"
        p_dir.mkdir()
        d_p = p_dir / "draft.md"
        fs_p = p_dir / "FIGURE_SPEC.md"
        d_p.write_text(
            "# Original Study Title\n\n## Abstract\n\nSummary text.\n\n"
            "## Results\n\n### Old topic heading\n\nFinding shown in Fig. 1a and Extended Data Fig. 1a and Extended Data Fig. 2a.\n\n"
            "## Main Figure Legends\n\n"
            "**Fig. 1 | Original main figure title.** Panel a.\n\n"
            "## Extended Data Figure Legends\n\n"
            "**Extended Data Fig. 1 | Unchanged ED title.** Panel a.\n\n"
            "**Extended Data Fig. 2 | Original ED two title.** Panel a.\n",
            encoding="utf-8",
        )
        fs_p.write_text(
            "# Figure Spec — Original Study Title\n\n"
            "### Fig. 1 | Original main figure title (panels **a–b**)\n- **1a**: Details.\n\n"
            "## Extended Data Figures\n\n"
            "- **ED Fig. 1 | Unchanged ED title (`exp1`):** Panel a.\n"
            "- **ED Fig. 2 | Original ED two title (`exp2`):** Panel a.\n",
            encoding="utf-8",
        )
        run_d = self.tmp / "run_dryrun_sync"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(d_p), "--figure-spec", str(fs_p), "--out", str(run_d))
        r1_p = self.section_path(run_d, "results_01")
        lm1_p = self.section_path(run_d, "legend_main_01")
        le2_p = self.section_path(run_d, "legend_ed_02")
        r1_p.write_text(
            "### New declarative heading\n\nFinding shown in Fig. 1a and Extended Data Fig. 1a and Extended Data Fig. 2a.\n",
            encoding="utf-8",
        )
        lm1_p.write_text("**Fig. 1 | Improved declarative main title.** Panel a.\n", encoding="utf-8")
        le2_p.write_text("**Extended Data Fig. 2 | Improved declarative ED two title.** Panel a.\n", encoding="utf-8")
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d))
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d), "--write-revision-diff")
        ro_diff = (run_d / "context/reverse_outline_diff.md").read_text(encoding="utf-8")
        self.assertIn("-## `results_01` — Old topic heading", ro_diff)
        self.assertIn("+## `results_01` — New declarative heading", ro_diff)
        rd = (run_d / "REVISION_DIFF.md").read_text(encoding="utf-8")
        self.assertIn("**`FIGURE_SPEC.md` (ACTION NEEDED):** 2 figure title(s) differ from assembled draft (Fig. 1, Extended Data Fig. 2)", rd)
        self.assertNotIn("Extended Data Fig. 1)", rd)

    # 13. Gate-2-approved cut_to_archive -> non-submitted CUT_FINDINGS.md + verify_shadow exclusion + restore round-trip
    def test_cut_to_archive_and_restore(self) -> None:
        proj = self.tmp / "cut_archive_proj"
        proj.mkdir()
        draft_p = proj / "draft.template.md"
        supp_p = proj / "SUPPLEMENTARY.md"
        cut_p = proj / "CUT_FINDINGS.md"
        cut_excerpt = (
            "An exploratory secondary cohort (n = 47) scored 73.4% with {{cut_metric}} "
            "(Extended Data Fig. 2a) [2].\n\n{{compfig:2}}"
        )
        draft_p.write_text(
            "# Cut Archive Study\n\n## Abstract\n\nCore accuracy reached 88.1% [1].\n\n"
            "## Results\n\n### Core prediction\n\n"
            "Core accuracy reached 88.1% across 120 samples (Fig. 1a) [1].\n\n"
            f"{cut_excerpt}\n\n"
            "## Main Figure Legends\n\n**Fig. 1 | Main benchmark.** Panel a.\n\n"
            "## References\n\n1. Alpha Study (2024).\n2. Beta Exploratory Study (2024).\n",
            encoding="utf-8",
        )
        supp_p.write_text(
            "# Supplementary Information\n\n## Supplementary Note 1 | Baseline\n\nBaseline value 51.0%.\n",
            encoding="utf-8",
        )

        # 13a. Split, propose cut_to_archive, reject non-archive target, approve archive target, assemble & verify
        run1 = self.tmp / "run_cut1"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(draft_p), "--supp", str(supp_p), "--out", str(run1),
        )

        # Propose cut_to_archive to planned new archive section (--allow-new-target)
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run1), "--id", "T01", "--kind", "cut_to_archive",
            "--from", "results_01", "--to", "archive_01",
            "--summary", "Reserve exploratory cohort for peer-review revisions [saved-for-revision]",
            "--excerpt", cut_excerpt, "--allow-new-target",
        )

        # Verify cut_to_archive targeting a non-archive section (supp_01_01) is rejected fail-fast at propose AND caught by verify!
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run1), "--id", "T99", "--kind", "cut_to_archive",
            "--from", "results_01", "--to", "supp_01_01",
            "--summary", "Invalid non-archive target", "--excerpt", "Baseline value 51.0%.",
            expect_in="must belong to an archive source",
        )
        # Defense-in-depth: verify also catches a manually injected/corrupted archive-kind mismatch in ledger JSON
        ledger_p1 = run1 / "transfer_ledger.json"
        orig_ledger1 = ledger_p1.read_text(encoding="utf-8")
        led1 = json.loads(orig_ledger1)
        led1["transfers"].append({
            "id": "T99", "kind": "cut_to_archive", "source_section": "results_01", "target_section": "supp_01_01",
            "summary": "Injected non-archive target", "verbatim_excerpt": "Baseline value 51.0%.",
            "status": "approved", "sent_by": "r1", "received_by": "s1",
            "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z",
        })
        ledger_p1.write_text(json.dumps(led1, indent=2), encoding="utf-8")
        r_bad_ver = self.run_fail(PA_SCRIPTS / "transfer_ledger.py", "verify", "--run-dir", str(run1))
        self.assertIn("must belong to an archive source", r_bad_ver.stdout)
        ledger_p1.write_text(orig_ledger1, encoding="utf-8")

        # Gate 2: create brand-new CUT_FINDINGS.md archive source + section, then approve T01
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "add-source",
            "--run-dir", str(run1), "--kind", "archive", "--path", str(cut_p),
        )
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "add-section",
            "--run-dir", str(run1), "--source", "archive", "--id", "archive_01",
            "--role", "archive", "--heading", "Cut 1: Exploratory secondary cohort (T01)",
            "--content", (
                "## Cut 1: Exploratory secondary cohort (T01)\n\n"
                "- **Origin:** `results_01`\n- **Category:** `saved-for-revision`\n\n"
                f"{cut_excerpt}\n"
            ),
        )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run1), "--id", "T01", "--status", "approved")

        m1 = self.load_manifest(run1)
        arch_src = next(s for s in m1["sources"] if s["kind"] == "archive")
        self.assertEqual(arch_src["id"], "archive")
        r1_file = self.section_path(run1, "results_01")
        r1_file.write_text(
            r1_file.read_text(encoding="utf-8").replace(f"\n\n{cut_excerpt}", ""),
            encoding="utf-8",
        )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(run1), "--id", "T01", "--event", "sent", "--agent", "results-1")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(run1), "--id", "T01", "--event", "received", "--agent", "supp-1")

        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run1), "--check-ledger")
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run1), "--write-audit-hashes", "--stage-verify-shadow")

        # verify_shadow MUST contain draft + supp, and MUST EXCLUDE non-submitted CUT_FINDINGS.md!
        sh1 = run1 / "verify_shadow" / proj.name
        self.assertTrue((sh1 / "draft.template.md").is_file())
        self.assertTrue((sh1 / "SUPPLEMENTARY.md").is_file())
        self.assertFalse((sh1 / "CUT_FINDINGS.md").exists())

        base_d1 = run1 / "baseline/00_draft.template.md"
        asm_d1 = run1 / "assembled/00_draft.template.md"
        base_s1 = run1 / "baseline/01_SUPPLEMENTARY.md"
        asm_s1 = run1 / "assembled/01_SUPPLEMENTARY.md"
        asm_a1 = run1 / arch_src["assembled_file"]
        self.assertTrue(asm_a1.is_file())

        # audit_numbers --strict-architect PASSES with --archive, FAILS without --archive, FAILS on fabricated number!
        an_rep = self.run_json(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect", "--json",
            "--old", str(base_d1), "--new", str(asm_d1),
            "--old-supp", str(base_s1), "--supp", str(asm_s1),
            "--archive", str(asm_a1),
        )
        cons1 = an_rep["conservation"]
        self.assertEqual(cons1["unaccounted"], [])
        self.assertEqual(cons1["added_or_mutated"], [])
        cut_toks = {item["token"] for item in cons1["archived_in_cut_details"]}
        self.assertIn("73.4%", cut_toks)
        self.assertIn("47", cut_toks)

        self.run_fail(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect",
            "--old", str(base_d1), "--new", str(asm_d1),
            "--old-supp", str(base_s1), "--supp", str(asm_s1),
            expect_in="73.4%",
        )

        fab_d = self.tmp / "fab_draft.md"
        fab_a = self.tmp / "fab_archive.md"
        fab_d.write_text(
            asm_d1.read_text(encoding="utf-8").replace(
                "across 120 samples (Fig. 1a) [1].",
                "across 120 samples with fabricated 99.9% (Fig. 1a) [1].",
            ),
            encoding="utf-8",
        )
        fab_a.write_text(asm_a1.read_text(encoding="utf-8") + "\nFabricated 99.9%.\n", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect",
            "--old", str(base_d1), "--new", str(fab_d),
            "--old-supp", str(base_s1), "--supp", str(asm_s1),
            "--archive", str(fab_a),
            expect_in="99.9%",
        )

        # check_integrity PASSES with --archive (archived_in_cut warnings, 0 BLOCKER), FAILS without --archive or on broken table!
        ci_rep = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--json",
            "--old", str(base_d1), "--new", str(asm_d1),
            "--old-supp", str(base_s1), "--supp", str(asm_s1),
            "--archive", str(asm_a1),
        )
        self.assertEqual(ci_rep["blockers"], [])
        self.assertIn(2, ci_rep["citations"]["archived_in_cut"])
        self.assertIn("Extended Data Fig. 2", ci_rep["cross_references"]["archived_in_cut"])
        self.assertIn("{{cut_metric}}", ci_rep["template_tokens"]["archived_in_cut"])
        self.assertIn("{{compfig:2}}", ci_rep["template_tokens"]["archived_in_cut"])

        self.run_fail(
            PA_SCRIPTS / "check_integrity.py",
            "--old", str(base_d1), "--new", str(asm_d1),
            "--old-supp", str(base_s1), "--supp", str(asm_s1),
            expect_in="BLOCKER",
        )

        bad_arch = self.tmp / "bad_table_archive.md"
        bad_arch.write_text(asm_a1.read_text(encoding="utf-8") + "\n| A | B |\n|---|---|\n| 1 | 2 | 3 |\n", encoding="utf-8")
        r_ci_bad_tbl = self.run_fail(
            PA_SCRIPTS / "check_integrity.py",
            "--old", str(base_d1), "--new", str(asm_d1),
            "--old-supp", str(base_s1), "--supp", str(asm_s1),
            "--archive", str(bad_arch),
        )
        self.assertIn("Malformed Markdown table rows in --archive", r_ci_bad_tbl.stdout)

        # Apply staged -> creates live CUT_FINDINGS.md cleanly
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run1), "--apply-staged", "--write-revision-diff")
        self.assertTrue(cut_p.is_file())
        self.assertIn("73.4%", cut_p.read_text(encoding="utf-8"))
        self.assertNotIn("73.4%", draft_p.read_text(encoding="utf-8"))

        # 13b. Second-run RESTORE flow: split with pre-existing --archive, restore finding into draft, verify via --old-archive!
        run2 = self.tmp / "run_restore2"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py",
            "--draft", str(draft_p), "--supp", str(supp_p), "--archive", str(cut_p), "--out", str(run2),
        )
        m2 = self.load_manifest(run2)
        arch_src2 = next(s for s in m2["sources"] if s["kind"] == "archive")
        self.assertIn("archive_01", [s["id"] for s in m2["sections"]])

        # Restore cut_excerpt back into draft results_01 and clear archive_01 body
        r1_f2 = self.section_path(run2, "results_01")
        a1_f2 = self.section_path(run2, "archive_01")
        r1_f2.write_text(r1_f2.read_text(encoding="utf-8").rstrip("\n") + f"\n\n{cut_excerpt}\n", encoding="utf-8")
        a1_f2.write_text("## Cut 1: Exploratory secondary cohort (T01)\n\n_Restored to Main Text._\n", encoding="utf-8")
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run2))

        # verify_shadow MUST STILL exclude pre-existing CUT_FINDINGS.md even though it now exists in draft_parent!
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run2), "--stage-verify-shadow")
        self.assertFalse((run2 / "verify_shadow" / proj.name / "CUT_FINDINGS.md").exists())

        base_d2 = run2 / "baseline/00_draft.template.md"
        asm_d2 = run2 / "assembled/00_draft.template.md"
        base_s2 = run2 / "baseline/01_SUPPLEMENTARY.md"
        asm_s2 = run2 / "assembled/01_SUPPLEMENTARY.md"
        base_a2 = run2 / arch_src2["baseline_file"]
        asm_a2 = run2 / arch_src2["assembled_file"]

        rest_rep = self.run_json(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect", "--json",
            "--old", str(base_d2), "--new", str(asm_d2),
            "--old-supp", str(base_s2), "--supp", str(asm_s2),
            "--old-archive", str(base_a2), "--archive", str(asm_a2),
        )
        rest_added = rest_rep["conservation"]["added_or_mutated"]
        rest_from_arch = {item["token"] for item in rest_added if item.get("from_old_archive")}
        self.assertIn("73.4%", rest_from_arch)
        self.assertIn("47", rest_from_arch)
        self.assertTrue(all(item.get("from_old_archive") for item in rest_added))

        self.run_ok(
            PA_SCRIPTS / "check_integrity.py",
            "--old", str(base_d2), "--new", str(asm_d2),
            "--old-supp", str(base_s2), "--supp", str(asm_s2),
            "--old-archive", str(base_a2), "--archive", str(asm_a2),
        )

    # 14. Third-audit fixes: citation compaction drop catch, cut+renumber --archive, co-fab guard,
    #     strict archive ledger/role guards, 4-space fence, `<!--` inline code, Supporting prose xrefs,
    #     bold-label legends, C# headings, settle-unchanged, Intro legend pairing, windowed section diff
    def test_third_audit_fixes_archive_renumber_and_ux(self) -> None:
        import assemble_manuscript as am
        import audit_numbers as an
        import check_integrity as ci
        import split_manuscript as sm

        # 14a. Bug #1: Silent citation deletion masked by renumber_manuscript compaction MUST BLOCK!
        c1_dir = self.tmp / "cite_compact_drop"
        c1_dir.mkdir()
        cd_old = c1_dir / "old.md"
        cd_new = c1_dir / "new.md"
        cd_old.write_text(
            "# Study\n\n## Results\n\nClaims [1], [2], and [3].\n\n"
            "## References\n\n1. Alpha (2024).\n2. Beta (2024).\n3. Gamma (2024).\n",
            encoding="utf-8",
        )
        cd_new.write_text(
            "# Study\n\n## Results\n\nClaims [1] and [3].\n\n"
            "## References\n\n1. Alpha (2024).\n2. Beta (2024).\n3. Gamma (2024).\n",
            encoding="utf-8",
        )
        self.run_ok(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(cd_new), "--renumber-citations")
        self.assertIn("Claims [1] and [2].", cd_new.read_text(encoding="utf-8"))
        r_drop_blk = self.run_fail(PA_SCRIPTS / "check_integrity.py", "--old", str(cd_old), "--new", str(cd_new), msg="Failed to catch dropped [2] after compaction!")
        self.assertIn("Dropped citations vs baseline: [2]", r_drop_blk.stdout)

        # Variant: [2] deleted AND [4] added -> compacted [1, 2, 3] (raw_dropped == []) MUST ALSO BLOCK!
        cd_swap = c1_dir / "swap.md"
        cd_swap.write_text(
            "# Study\n\n## Results\n\nClaims [1], [3], and [4].\n\n"
            "## References\n\n1. Alpha (2024).\n2. Beta (2024).\n3. Gamma (2024).\n4. Delta (2024).\n",
            encoding="utf-8",
        )
        self.run_ok(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(cd_swap), "--renumber-citations")
        r_swap_blk = self.run_fail(PA_SCRIPTS / "check_integrity.py", "--old", str(cd_old), "--new", str(cd_swap))
        self.assertIn("Dropped citations vs baseline: [2]", r_swap_blk.stdout)

        # 14b. Bug #2: cut_to_archive + renumber_manuscript --archive (citations AND Supp Notes) -> check_integrity PASSES!
        rn_dir = self.tmp / "cut_renum_sync"
        rn_dir.mkdir()
        rn_d_old = rn_dir / "d_old.md"
        rn_s_old = rn_dir / "s_old.md"
        rn_d_new = rn_dir / "d_new.md"
        rn_s_new = rn_dir / "s_new.md"
        rn_arch = rn_dir / "CUT_FINDINGS.md"
        rn_d_old.write_text(
            "# Study\n\n## Results\n\nAlpha [1] (Supplementary Note 1). Beta [2] (Supplementary Note 2). Gamma [3] (Supplementary Note 3).\n\n"
            "## References\n\n1. Alpha Ref (2024).\n2. Beta Ref (2024).\n3. Gamma Ref (2024).\n",
            encoding="utf-8",
        )
        rn_s_old.write_text(
            "# SI\n\n## Supplementary Note 1: Alpha\n\nAlpha body.\n\n"
            "## Supplementary Note 2: Beta\n\nBeta body.\n\n"
            "## Supplementary Note 3: Gamma\n\nGamma body.\n",
            encoding="utf-8",
        )
        rn_d_new.write_text(
            "# Study\n\n## Results\n\nAlpha [1] (Supplementary Note 1). Gamma [3] (Supplementary Note 3).\n\n"
            "## References\n\n1. Alpha Ref (2024).\n2. Beta Ref (2024).\n3. Gamma Ref (2024).\n",
            encoding="utf-8",
        )
        shutil.copy2(rn_s_old, rn_s_new)
        rn_arch.write_text(
            "# Cut Findings\n\n## Cut 1\n\nBeta [2] (Supplementary Note 2).\n",
            encoding="utf-8",
        )
        self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(rn_d_new), "--supp", str(rn_s_new), "--archive", str(rn_arch),
            "--renumber-citations", "--renumber-supp-notes",
        )
        arch_after = rn_arch.read_text(encoding="utf-8")
        self.assertIn("Beta [3] (Supplementary Note 3).", arch_after)
        ci_rn_rep = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--json",
            "--old", str(rn_d_old), "--new", str(rn_d_new),
            "--old-supp", str(rn_s_old), "--supp", str(rn_s_new),
            "--archive", str(rn_arch),
        )
        self.assertEqual(ci_rn_rep["blockers"], [])
        self.assertIn(2, ci_rn_rep["citations"]["archived_in_cut"])
        self.assertIn("Supplementary Note 2", ci_rn_rep["cross_references"]["archived_in_cut"])
        self.assertIn("archive_integrity", ci_rn_rep)

        # 14c. Bug #3: Co-fabricating a number in BOTH draft_new and supp_new MUST FAIL --strict-architect!
        cf_d_old = self.tmp / "cf_d_old.md"
        cf_d_new = self.tmp / "cf_d_new.md"
        cf_s_old = self.tmp / "cf_s_old.md"
        cf_s_new = self.tmp / "cf_s_new.md"
        cf_d_old.write_text("# T\n\n## Results\n\nAccuracy 84.2%.\n", encoding="utf-8")
        cf_d_new.write_text("# T\n\n## Results\n\nAccuracy 84.2% and hallucinated 99.9%.\n", encoding="utf-8")
        cf_s_old.write_text("# S\n\n## Supplementary Note 1\n\nBaseline 51.0%.\n", encoding="utf-8")
        cf_s_new.write_text("# S\n\n## Supplementary Note 1\n\nBaseline 51.0% and hallucinated 99.9%.\n", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect",
            "--old", str(cf_d_old), "--new", str(cf_d_new),
            "--old-supp", str(cf_s_old), "--supp", str(cf_s_new),
            expect_in="99.9%",
            msg="--strict-architect allowed co-fabricated 99.9%!",
        )

        # 14d. Bug #6 (archive template typo), Bug #7 (4-space fence), Bug #8 (`<!--` in inline code), Bug #11 (Supporting prose)
        tp_old = self.tmp / "tp_old.template.md"
        tp_new = self.tmp / "tp_new.template.md"
        tp_arch = self.tmp / "tp_arch.md"
        tp_old.write_text("# T\n\n## Results\n\nKeep {{a}} and cut {{b}}.\n", encoding="utf-8")
        tp_new.write_text("# T\n\n## Results\n\nKeep {{a}}.\n", encoding="utf-8")
        tp_arch.write_text("# Cut\n\nCut {{b}} with {{TYPO_IN_ARCHIVE}}.\n", encoding="utf-8")
        r_tp_typo = self.run_fail(
            PA_SCRIPTS / "check_integrity.py", "--old", str(tp_old), "--new", str(tp_new), "--archive", str(tp_arch)
        )
        self.assertIn("{{TYPO_IN_ARCHIVE}}", r_tp_typo.stdout)

        # Bug #7: 4-space indented fence MUST NOT toggle code block in check_integrity
        f4_p = self.tmp / "fence4.md"
        f4_p.write_text("# T\n\n## Results\n\n    ```python\n\nAccuracy reached 84.2% (Fig. 1a) [1].\n\n## References\n\n1. R1.\n", encoding="utf-8")
        self.assertEqual(ci.parse_citations(f4_p.read_text(encoding="utf-8")), [1])
        self.assertIn("Fig. 1", ci.extract_xref_bases(f4_p.read_text(encoding="utf-8")))

        # Bug #8: `` `<!--` `` inline code before later `<!-- comment -->` MUST NOT swallow intermediate prose
        ic_p = self.tmp / "inline_comment.md"
        ic_p.write_text(
            "# T\n\n## Results\n\nWe escape `<!--` tokens here.\n\n"
            "Accuracy hit 84.2% (Fig. 1a) [2].\n\n<!-- Real comment -->\n\nBaseline [1].\n\n"
            "## References\n\n1. R1.\n2. R2.\n",
            encoding="utf-8",
        )
        ic_txt = ic_p.read_text(encoding="utf-8")
        self.assertIn("84.2%", an.extract_numbers_with_context(ic_txt))
        self.assertEqual(ci.parse_citations(ic_txt), [2, 1])
        self.assertIn("Fig. 1", ci.extract_xref_bases(ic_txt))
        self.run_ok(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(ic_p), "--renumber-citations")
        self.assertIn("Accuracy hit 84.2% (Fig. 1a) [1].", ic_p.read_text(encoding="utf-8"))

        # Bug #9 & #20: Archive ISO Date metadata strip, `"in archive"` partial drop, and `**3.4**–**8.6**-fold`
        d_date_old = self.tmp / "d_date_old.md"
        d_date_new = self.tmp / "d_date_new.md"
        a_date = self.tmp / "a_date.md"
        d_date_old.write_text("# T\n\n## Results\n\nCohort from 2026 scored 51.0% twice: 51.0% and **3.4**–**8.6**-fold.\n", encoding="utf-8")
        d_date_new.write_text("# T\n\n## Results\n\nCohort scored 51.0% and 3.4–8.6-fold.\n", encoding="utf-8")
        a_date.write_text("# Cut\n\n- **Date:** 2026-12-06\n\nCut 51.0%.\n", encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect",
            "--old", str(d_date_old), "--new", str(d_date_new), "--archive", str(a_date),
            expect_in="2026",
            msg="Date: 2026-12-06 should NOT mask dropped 2026!",
        )
        d_part_old = self.tmp / "d_part_old.md"
        d_part_old.write_text("# T\n\n## Results\n\nScored 51.0% twice: 51.0% and **3.4**–**8.6**-fold.\n", encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "audit_numbers.py", "--strict-no-add",
            "--old", str(d_part_old), "--new", str(d_date_new), "--archive", str(a_date),
        )

        # Bug #11: `Supporting Note 2` & `Supporting Table 1` in prose
        sup_prose = "# T\n\n## Results\n\nSee Supporting Note 2 and Supporting Table 1 for details.\n"
        self.assertEqual(ci.extract_xref_bases(sup_prose), {"Supplementary Note 2", "Supplementary Table 1"})
        self.assertNotIn("2", an.extract_numbers_with_context(sup_prose))

        # Bug #12 & C# headings: bold-label-only legend title & CommonMark ATX closing hash
        self.assertEqual(
            am._extract_draft_fig_titles("**Fig. 1.** Main figure title. Second sentence. **a**, Panel a.\n"),
            {"Fig. 1": "Main figure title"},
        )
        self.assertEqual(sm._extract_first_heading("### Benchmark in C#\n\nBody.\n"), "Benchmark in C#")

        # 14e. Bug #4, #10, #13 + Dry-Run UX: Intro-cited legend ownership, pre-existing CUT_FINDINGS detection &
        #      verify_shadow exclusion, strict role/archive guards, settle-unchanged, section-scoped windowed REVISION_DIFF,
        #      undefined bare acronym advisory, and audit_verdict guard
        ux_proj = self.tmp / "ux_proj"
        ux_proj.mkdir()
        ux_d = ux_proj / "draft.md"
        ux_s = ux_proj / "SUPPLEMENTARY.md"
        ux_cut = ux_proj / "CUT_FINDINGS.md"
        long_bullet = "- " + ("alpha " * 300) + "TARGET_OLD_TOKEN " + ("beta " * 300) + "\n"
        ux_d.write_text(
            "# UX Study\n\n## Abstract\n\nSummary text with PABAK score 82.5%.\n\n"
            "## Introduction\n\nWorkflow overview (Extended Data Fig. 1a) with PABAK.\n\n"
            "## Results\n\n### Core result\n\nAccuracy reached 82.5% (Fig. 1a). Secondary 41.3%.\n\n"
            "## Main Figure Legends\n\n**Fig. 1 | Main benchmark.** Panel a.\n\n"
            "## Extended Data Figure Legends\n\n**Extended Data Fig. 1 | Intro overview.** Panel a.\n",
            encoding="utf-8",
        )
        ux_s.write_text(
            "# SI\n\n## Supplementary Note 1 | Details\n\n"
            f"Secondary 41.3% and buried validation 93.7%.\n\n{long_bullet}",
            encoding="utf-8",
        )
        ux_cut.write_text("# Cut Findings\n\nOld cut.\n", encoding="utf-8")

        run_ux = self.tmp / "run_ux"
        # Deliberately omit --archive to verify detected_archive_source + verify_shadow exclusion!
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(ux_d), "--supp", str(ux_s), "--out", str(run_ux))
        m_ux = self.load_manifest(run_ux)
        self.assertEqual(m_ux["detected_archive_source"], str(ux_cut.resolve()))
        # Intro-cited Extended Data Fig. 1 is owned by `intro` (0 unassigned_legends)!
        self.assertEqual(m_ux["unassigned_legends"], [])
        self.assertEqual(m_ux["figure_pairing"]["intro"]["owned_legend_sections"], ["legend_ed_01"])

        # Bug #4: manifest_ops rejects --role archive on non-archive source!
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "add-section",
            "--run-dir", str(run_ux), "--source", "supp_01", "--id", "bad_arch",
            "--role", "archive", "--heading", "Bad Role",
            expect_in="archive",
        )

        # settle-unchanged auto-marks copy_promote source AND already-satisfied demote_to_supp target!
        self.run_ok(
                PA_SCRIPTS / "transfer_ledger.py", "propose",
                "--run-dir", str(run_ux), "--id", "T01", "--kind", "copy_promote",
                "--from", "supp_01_01", "--to", "results_01",
                "--summary", "Promote 93.7%", "--excerpt", "buried validation 93.7%.",
            )
        self.run_ok(
                PA_SCRIPTS / "transfer_ledger.py", "propose",
                "--run-dir", str(run_ux), "--id", "T02", "--kind", "demote_to_supp",
                "--from", "results_01", "--to", "supp_01_01",
                "--summary", "Demote 41.3% (already in SI)", "--excerpt", "Secondary 41.3%.",
            )
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_ux), "--id", "T01", "--status", "approved")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_ux), "--id", "T02", "--status", "approved")
        r_settle = self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "settle-unchanged", "--run-dir", str(run_ux))
        self.assertIn("auto-copy-promote", r_settle.stdout)
        self.assertIn("auto-verified-target", r_settle.stdout)

        # Complete results_01 edit + long_bullet 1-word edit in supp_01_01
        r1_ux = self.section_path(run_ux, "results_01")
        s1_ux = self.section_path(run_ux, "supp_01_01")
        r1_ux.write_text("### Core result\n\nAccuracy reached 82.5% and validation hit 93.7% (Fig. 1a; Supplementary Note 1).\n", encoding="utf-8")
        s1_ux.write_text(s1_ux.read_text(encoding="utf-8").replace("TARGET_OLD_TOKEN", "TARGET_NEW_TOKEN"), encoding="utf-8")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(run_ux), "--id", "T01", "--event", "received", "--agent", "results-1")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(run_ux), "--id", "T02", "--event", "sent", "--agent", "results-1")
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_ux), "--check-ledger")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "verify", "--run-dir", str(run_ux), "--assembled", "--mark-verified")
        led_after = self.load_ledger(run_ux)
        self.assertTrue(all(t["status"] == "verified" for t in led_after["transfers"]))

        # verify_shadow excludes pre-existing CUT_FINDINGS.md even though --archive was omitted!
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_ux), "--stage-verify-shadow")
        self.assertFalse((run_ux / "verify_shadow" / ux_proj.name / "CUT_FINDINGS.md").exists())

        # REVISION_DIFF.md: section-scoped headers, no abs paths, windowed long bullet, omitted unchanged sections!
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_ux), "--write-revision-diff")
        rd_ux = (run_ux / "REVISION_DIFF.md").read_text(encoding="utf-8")
        self.assertIn("--- baseline/results_01", rd_ux)
        self.assertIn("+++ final/results_01", rd_ux)
        self.assertNotIn(str(run_ux), rd_ux)
        self.assertIn("TARGET_NEW_TOKEN", rd_ux)
        self.assertIn("unchanged editable section(s) omitted", rd_ux)
        # Windowing kept the 3,600-char Supplement bullet diff line compact (<800 chars)!
        target_line = next(ln for ln in rd_ux.splitlines() if "TARGET_NEW_TOKEN" in ln)
        self.assertLess(len(target_line), 800)

        # Undefined bare acronym `PABAK` produces non-blocking advisory warning (exit 0)
        undef_rep = self.run_json(PA_SCRIPTS / "check_integrity.py", "--preflight", "--json", "--new", str(ux_d))
        self.assertIn("PABAK", [x["acronym"] for x in undef_rep["acronyms"]["undefined_acronyms"]])

        # Bug #13: apply_staged without assembled_audit.sha256.json does NOT stamp audit_verdict="PASS"!
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_ux), "--apply-staged")
        pp_no_hash = self.load_passport(run_ux)
        self.assertIsNone(pp_no_hash["audit_verdict"])
        self.run_ok(PA_SCRIPTS / "passport.py", "set-phase", "--run-dir", str(run_ux), "--phase", "applied", "--audit-verdict", "PASS")
        self.assertEqual(self.load_passport(run_ux)["audit_verdict"], "PASS")

        # Reverse archive guard: propose rejects demote_to_supp targeting an archive section fail-fast, AND verify catches it too!
        ux_cut2 = ux_proj / "CUT_FINDINGS_2.md"
        self.run_ok(PA_SCRIPTS / "manifest_ops.py", "add-source", "--run-dir", str(run_ux), "--kind", "archive", "--path", str(ux_cut2))
        self.run_ok(PA_SCRIPTS / "manifest_ops.py", "add-section", "--run-dir", str(run_ux), "--source", "archive", "--id", "arch_rev", "--role", "archive", "--heading", "Cut Rev")
        self.run_fail(
            PA_SCRIPTS / "transfer_ledger.py", "propose",
            "--run-dir", str(run_ux), "--id", "T_BAD", "--kind", "demote_to_supp",
            "--from", "results_01", "--to", "arch_rev",
            "--summary", "Illegal non-cut to archive", "--excerpt", "Accuracy reached 82.5%.",
            expect_in="cannot target archive section",
        )
        # Defense-in-depth: verify also rejects an injected non-cut transfer targeting an archive section
        ledger_ux = run_ux / "transfer_ledger.json"
        orig_ledger_ux = ledger_ux.read_text(encoding="utf-8") if ledger_ux.exists() else None
        ledger_ux.write_text(
            json.dumps({
                "version": 1,
                "transfers": [{
                    "id": "T_BAD", "kind": "demote_to_supp", "source_section": "results_01", "target_section": "arch_rev",
                    "summary": "Illegal non-cut to archive", "verbatim_excerpt": "Accuracy reached 82.5%.",
                    "status": "approved", "sent_by": "r1", "received_by": "s1",
                    "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z",
                }],
            }, indent=2),
            encoding="utf-8",
        )
        r_rev_arch = self.run_fail(PA_SCRIPTS / "transfer_ledger.py", "verify", "--run-dir", str(run_ux))
        self.assertIn("cannot target archive section", r_rev_arch.stdout)
        if orig_ledger_ux is not None:
            ledger_ux.write_text(orig_ledger_ux, encoding="utf-8")

    # 15. Fourth-audit fixes: archive renumber bypasses, ref bijection, settle-unchanged hardening, HTML comments, tables, titles, apply FAIL guard
    def test_fourth_audit_critical_archive_bypasses_and_edge_cases(self) -> None:
        import _pa_shared as sh
        import assemble_manuscript as am
        import audit_numbers as an
        import check_integrity as ci

        # 15a. Critical Bug #1: cutting [1] (Alpha) + renumbering 1->3 in CUT_FINDINGS.md MUST NOT mask accidentally dropped [3] (Gamma)!
        d_c_old = self.tmp / "c_old.md"
        d_c_new = self.tmp / "c_new.md"
        r_c_old = self.tmp / "r_old.md"
        r_c_new = self.tmp / "r_new.md"
        a_c = self.tmp / "a_cut.md"
        r_c_old.write_text(
            "# References\n\n"
            "1. Alpha, A. Ecosystem roles of bacteriophages. Nature 600, 1–10 (2024).\n"
            "2. Beta, B. Protein language models for viral genomics. Nat. Methods 21, 11–20 (2024).\n"
            "3. Gamma, G. Sequence homology limits in viromics. PLOS Comput. Biol. 20, e101 (2024).\n",
            encoding="utf-8",
        )
        r_c_new.write_text(
            "# References\n\n"
            "1. Beta, B. Protein language models for viral genomics. Nat. Methods 21, 11–20 (2024).\n"
            "2. Delta, D. Statistical calibration of genomic classifiers. Bioinformatics 40, 100 (2024).\n"
            "3. Alpha, A. Ecosystem roles of bacteriophages. Nature 600, 1–10 (2024).\n",
            encoding="utf-8",
        )
        d_c_old.write_text("# T\n\n## Results\n\nClaims [1], [2], [3].\n", encoding="utf-8")
        d_c_new.write_text("# T\n\n## Results\n\nClaims [1].\n", encoding="utf-8")
        a_c.write_text("# Cut\n\nCut finding citing renumbered Alpha [3].\n", encoding="utf-8")
        rep_c = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--json",
            "--old", str(d_c_old), "--new", str(d_c_new),
            "--old-refs", str(r_c_old), "--refs", str(r_c_new),
            "--archive", str(a_c),
            msg="Renumbered archived [1->3] must NOT rescue dropped [3] Gamma!",
            fail=True,
        )
        self.assertEqual(rep_c["citations"]["dropped_from_old"], [3])
        self.assertEqual(rep_c["citations"]["archived_in_cut"], [1])

        # 15b. Critical Bug #2: cutting Note 1 (Alpha) + renumbering Note 1->3 in CUT_FINDINGS.md MUST NOT rescue accidentally dropped Note 3 (Gamma)!
        s_n_old = self.tmp / "sn_old.md"
        s_n_new = self.tmp / "sn_new.md"
        d_n_old = self.tmp / "dn_old.md"
        d_n_new = self.tmp / "dn_new.md"
        a_n = self.tmp / "an_cut.md"
        s_n_old.write_text(
            "# SI\n\n"
            "## Supplementary Note 1 | Alpha ecology sensitivity analysis\n\nAlpha detailed results across 14 cohorts.\n\n"
            "## Supplementary Note 2 | Beta language model calibration\n\nBeta cross-validation calibration curves.\n\n"
            "## Supplementary Note 3 | Gamma sequence homology ablation\n\nGamma baseline sequence clustering evaluation.\n",
            encoding="utf-8",
        )
        s_n_new.write_text(
            "# SI\n\n"
            "## Supplementary Note 1 | Beta language model calibration\n\nBeta cross-validation calibration curves.\n\n"
            "## Supplementary Note 2 | Delta newly added control\n\nDelta independent replication protocol.\n\n"
            "## Supplementary Note 3 | Alpha ecology sensitivity analysis\n\nAlpha detailed results across 14 cohorts.\n",
            encoding="utf-8",
        )
        d_n_old.write_text("# T\n\n## Results\n\nSee Supplementary Note 1, Supplementary Note 2, and Supplementary Note 3.\n", encoding="utf-8")
        d_n_new.write_text("# T\n\n## Results\n\nSee Supplementary Note 1.\n", encoding="utf-8")
        a_n.write_text("# Cut\n\nCut finding referencing renumbered Supplementary Note 3.\n", encoding="utf-8")
        rep_n = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--json",
            "--old", str(d_n_old), "--new", str(d_n_new),
            "--old-supp", str(s_n_old), "--supp", str(s_n_new),
            "--archive", str(a_n),
            msg="Renumbered archived Note 1->3 must NOT rescue dropped Note 3 Gamma!",
            fail=True,
        )
        self.assertEqual(rep_n["cross_references"]["dropped_figure_or_supp_refs"], ["Supplementary Note 3"])
        self.assertEqual(rep_n["cross_references"]["archived_in_cut"], ["Supplementary Note 1"])

        # 15c. Bug #5: (a) renumbered + hygiene-edited refs PASS; (b) 1 pre-existing unresolved [99] keeps bijection active; (c) silent same-slot replacement BLOCKS!
        r_hyg_new = self.tmp / "r_hyg_new.md"
        r_hyg_new.write_text(
            "# References\n\n"
            "1. Beta, B. Protein language models for viral genomics. Nature Methods 21, 11–20 (2024). doi:10.1038/nmeth\n"
            "2. Gamma, G. Sequence homology limits in viromics. PLOS Computational Biology 20, e101 (2024).\n"
            "3. Alpha, A. Ecosystem roles of bacteriophages. Nature 600, 1–10 (2024). doi:10.1038/nat\n",
            encoding="utf-8",
        )
        d_hyg_new = self.tmp / "d_hyg_new.md"
        d_hyg_new.write_text("# T\n\n## Results\n\nClaims [1], [2], [3].\n", encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "check_integrity.py", "--json",
            "--old", str(d_c_old), "--new", str(d_hyg_new),
            "--old-refs", str(r_c_old), "--refs", str(r_hyg_new),
        )

        # (b) Pre-existing unresolved [99] must NOT disable bijection when [1] is dropped and [2]->[1]
        d_u_old = self.tmp / "du_old.md"
        d_u_new = self.tmp / "du_new.md"
        d_u_old.write_text("# T\n\n## Results\n\nClaims [1], [2], [99].\n", encoding="utf-8")
        d_u_new.write_text("# T\n\n## Results\n\nClaims [1], [99].\n", encoding="utf-8")
        res_u_blk = self.run_fail(
            PA_SCRIPTS / "check_integrity.py", "--json",
            "--old", str(d_u_old), "--new", str(d_u_new),
            "--old-refs", str(r_c_old), "--refs", str(r_c_new),
            msg="Unresolved [99] must not disable bijection on dropped [1]!",
        )
        self.assertIn(1, json.loads(res_u_blk.stdout)["citations"]["dropped_from_old"])

        # (c) Silent same-slot replacement of [1] Alpha with unrelated Zeta BLOCKS!
        r_rep_new = self.tmp / "r_rep_new.md"
        r_rep_new.write_text(
            "# References\n\n"
            "1. Zeta, Z. Quantum superconducting qubits for error correction. Science 390, 55–61 (2025).\n"
            "2. Beta, B. Protein language models for viral genomics. Nat. Methods 21, 11–20 (2024).\n"
            "3. Gamma, G. Sequence homology limits in viromics. PLOS Comput. Biol. 20, e101 (2024).\n",
            encoding="utf-8",
        )
        res_rep_blk = self.run_fail(
            PA_SCRIPTS / "check_integrity.py", "--json",
            "--old", str(d_c_old), "--new", str(d_c_old),
            "--old-refs", str(r_c_old), "--refs", str(r_rep_new),
            msg="Silent same-slot ref replacement must BLOCK!",
        )
        self.assertEqual(json.loads(res_rep_blk.stdout)["citations"]["dropped_from_old"], [1])

        # 15d. Bug #4 & #20: renumber_manuscript --archive collision guard + Markdown link label [Supplementary Note 2](#note-2)
        rn_d = self.tmp / "rn4_draft.md"
        rn_r = self.tmp / "rn4_refs.md"
        rn_s = self.tmp / "rn4_supp.md"
        rn_a = self.tmp / "rn4_cut.md"
        rn_d.write_text(
            "# T\n\n## Results\n\nFirst [3] then [1]. See [Supplementary Note 2](#note-2) and Supplementary Note 1.\n",
            encoding="utf-8",
        )
        rn_r.write_text(
            "# References\n\n"
            "1. Alpha A. Paper one. Nature (2021).\n"
            "3. Gamma G. Paper three. Cell (2023).\n",
            encoding="utf-8",
        )
        rn_s.write_text(
            "# SI\n\n"
            "## Supplementary Note 1 | First\n\nBody one.\n\n"
            "## Supplementary Note 2 | Second\n\nBody two.\n",
            encoding="utf-8",
        )
        rn_a.write_text("# Cut\n\nDeleted sole-cited ref [2] and deleted Supplementary Note 3.\n", encoding="utf-8")
        res_rn4 = self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(rn_d), "--refs", str(rn_r), "--supp", str(rn_s), "--archive", str(rn_a),
            "--renumber-citations", "--renumber-supp-notes",
        )
        self.assertIn("WARNING: SKIPPED citation sync for archive", res_rn4.stdout)
        self.assertIn("WARNING: SKIPPED Note sync for archive", res_rn4.stdout)
        # Archive untouched (no silent collision!) and Markdown link label rewritten cleanly!
        self.assertIn("[2]", rn_a.read_text(encoding="utf-8"))
        self.assertIn("Supplementary Note 3", rn_a.read_text(encoding="utf-8"))
        self.assertIn("[Supplementary Note 1](#note-2)", rn_d.read_text(encoding="utf-8"))

        # 15e. Bug #3 & #14: settle-unchanged hardening (generic tokens, cumulative multiplicity, Wave-2 restore source) + mark on verified
        st_dir = self.tmp / "st_proj"
        st_dir.mkdir()
        st_d = st_dir / "draft.md"
        st_s = st_dir / "SUPPLEMENTARY.md"
        st_a = st_dir / "CUT_FINDINGS.md"
        st_d.write_text(
            "# T\n\n## Results\n\n### First\n\nCohort 2 showed P < 0.05. Metric A hit 41.3%. Metric B also hit 41.3%.\n\n"
            "## Tables\n\n| Metric | Value |\n|---|---:|\n| Accuracy | 84.2% |\n",
            encoding="utf-8",
        )
        st_s.write_text(
            "# SI\n\n## Supplementary Note 1 | Unrelated controls\n\n"
            "Unrelated yeast assay used 2 replicates with P < 0.05. Metric A hit 41.3%.\n",
            encoding="utf-8",
        )
        st_a.write_text("# Cut Findings\n\n## Cut 1 | Saved analysis\n\nSaved correlation 0.771 across 19 strains.\n", encoding="utf-8")
        st_run = self.tmp / "st_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(st_d), "--supp", str(st_s), "--archive", str(st_a), "--out", str(st_run))
        m_st = self.load_manifest(st_run)
        # Bug #11: GFM table section reports real non-zero words!
        tbl_sec = next(s for s in m_st["sections"] if s["role"] == "tables")
        self.assertGreater(tbl_sec["metrics"]["words"], 0)
        # Bug #12: manifest carries undefined_acronyms list
        self.assertIn("undefined_acronyms", m_st)

        # Generic token transfer (2, 0.05 on unrelated text) must NOT auto-settle;
        # Two 41.3% transfers sharing 1 pre-existing 41.3% settle AT MOST ONE (even on repeat call);
        # Restore from archive_01 -> results_01 must list archive_01 as pending Wave-2 source!
        for tid, kind, src, dst, summ, exc in [
            ("T01", "demote_to_supp", "results_01", "supp_01_01", "Generic P<0.05", "Cohort 2 showed P < 0.05."),
            ("T02", "demote_to_supp", "results_01", "supp_01_01", "Metric A 41.3%", "Metric A hit 41.3%."),
            ("T03", "demote_to_supp", "results_01", "supp_01_01", "Metric B 41.3%", "Metric A replicate hit 41.3%."),
            ("T04", "promote_to_main", "archive_01", "results_01", "Restore 0.771", "Saved correlation 0.771 across 19 strains."),
        ]:
            self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "propose", "--run-dir", str(st_run), "--id", tid, "--kind", kind, "--from", src, "--to", dst, "--summary", summ, "--excerpt", exc)
            self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(st_run), "--id", tid, "--status", "approved")
        r_st_settle = self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "settle-unchanged", "--run-dir", str(st_run))
        settled_part = r_st_settle.stdout.split("WAVE-2")[0]
        self.assertNotIn("T01", settled_part)
        self.assertIn("T02", settled_part)
        self.assertNotIn("T03", settled_part)
        self.assertIn("archive_01", r_st_settle.stdout)
        self.assertIn("supp_01_01", r_st_settle.stdout)
        # Repeat settle-unchanged must stay idempotent (T03 still must not hijack T02's 41.3%!)
        r_st_settle2 = self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "settle-unchanged", "--run-dir", str(st_run))
        self.assertNotIn("T03", r_st_settle2.stdout.split("WAVE-2")[0])

        # Bug #14: mark accepts status == "verified" (e.g. Round-2 repair re-mark)
        led_p = st_run / "transfer_ledger.json"
        led_d = json.loads(led_p.read_text(encoding="utf-8"))
        led_d["transfers"][0]["status"] = "verified"
        led_p.write_text(json.dumps(led_d, indent=2), encoding="utf-8")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(st_run), "--id", "T01", "--event", "sent", "--agent", "results-1")
        self.assertEqual(json.loads(led_p.read_text(encoding="utf-8"))["transfers"][0]["status"], "approved")

        # 15f. Bug #6, #8, #10, #15: apply_staged aborts on FAIL; section reorder diff block; _window_long_diff_line wording; _extract_draft_fig_titles formats
        self.run_ok(PA_SCRIPTS / "passport.py", "set-phase", "--run-dir", str(st_run), "--phase", "phase_3_staged_locked", "--audit-verdict", "FAIL")
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(st_run))
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(st_run), "--apply-staged",
            expect_in="FAIL",
            msg="apply_staged must abort when audit_verdict == FAIL!",
        )

        # Reorder two unchanged Results sections -> REVISION_DIFF.md emits explicit section-order diff block!
        ro_d = self.tmp / "ro_draft.md"
        ro_d.write_text("# T\n\n## Results\n\n### Alpha\n\nAlpha body.\n\n### Beta\n\nBeta body.\n", encoding="utf-8")
        ro_run = self.tmp / "ro_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(ro_d), "--out", str(ro_run))
        self.run_ok(PA_SCRIPTS / "manifest_ops.py", "reorder", "--run-dir", str(ro_run), "--source", "draft", "--ids", "results_02,results_01")
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(ro_run))
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(ro_run), "--write-revision-diff")
        ro_diff = (ro_run / "REVISION_DIFF.md").read_text(encoding="utf-8")
        self.assertIn("reordered", ro_diff)
        self.assertIn("section order", ro_diff)

        # _window_long_diff_line never labels `+` line length as "unchanged"
        win_added = am._window_long_diff_line("+" + "x" * 1200)
        self.assertIn("total", win_added)
        self.assertNotIn("unchanged", win_added)

        # _extract_draft_fig_titles handles *E. coli*, vs., bold title, pipe, and heading formats
        fig_titles_text = (
            "**Fig. 1.** *E. coli* host range. **a**, Panel a.\n\n"
            "**Fig. 2:** Phage vs. bacterial diversity. **a**, Panel a.\n\n"
            "**Fig. 3.** **Global atlas.** **a**, Panel a.\n\n"
            "**Fig. 4** | Receptor architecture. **a**, Panel a.\n\n"
            "### Fig. 5. Phylogeny of tail fibers\n"
        )
        ft = am._extract_draft_fig_titles(fig_titles_text)
        self.assertEqual(ft.get("Fig. 1"), "*E. coli* host range")
        self.assertEqual(ft.get("Fig. 2"), "Phage vs. bacterial diversity")
        self.assertEqual(ft.get("Fig. 3"), "Global atlas")
        self.assertEqual(ft.get("Fig. 4"), "Receptor architecture")
        self.assertEqual(ft.get("Fig. 5"), "Phylogeny of tail fibers")

        # 15g. Bug #7: 0-byte baseline sentinel treated as is_brand_new_supp
        s_zero = self.tmp / "zero_supp.md"
        s_new_b = self.tmp / "new_supp_b.md"
        d_b = self.tmp / "d_brand.md"
        s_zero.write_text("", encoding="utf-8")
        s_new_b.write_text("# SI\n\n## Supplementary Note 1 | Added\n\nDetails.\n", encoding="utf-8")
        d_b.write_text("# T\n\n## Results\n\nSee Supplementary Note 1.\n", encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "check_integrity.py",
            "--old", str(d_b), "--new", str(d_b),
            "--old-supp", str(s_zero), "--supp", str(s_new_b),
        )

        # 15h. Bug #9: inline archive Date strip preserves same-line stats AND partial drop without --old-archive not suppressed
        ad_old = self.tmp / "ad_old.md"
        ad_new = self.tmp / "ad_new.md"
        ad_arch = self.tmp / "ad_arch.md"
        ad_old.write_text("# T\n\n## Results\n\nCohort 2026 had n = 1,420 isolates and 55.5% twice: 55.5%.\n", encoding="utf-8")
        ad_new.write_text("# T\n\n## Results\n\nCohort had 55.5%.\n", encoding="utf-8")
        ad_arch.write_text(
            "# Cut\n\n- **T-ID:** T01 | **Date:** 2026-12-06\n- Date: 2021-03-15 cohort (n = 1,420 isolates) and 55.5%.\n",
            encoding="utf-8",
        )
        rep_ad = self.run_json(
            PA_SCRIPTS / "audit_numbers.py", "--json", "--strict-architect",
            "--old", str(ad_old), "--new", str(ad_new), "--archive", str(ad_arch),
            msg="Inline **Date:** 2026-12-06 must NOT mask dropped 2026!",
            fail=True,
        )
        self.assertEqual([x["token"] for x in rep_ad["conservation"]["unaccounted"]], ["2026"])
        self.assertIn("1420", [x["token"] for x in rep_ad["conservation"]["archived_in_cut_details"]])
        # Without --old-archive, partial count drop of 55.5% (2->1) must still be reported (archive_delta is None)!
        p55 = [x for x in rep_ad["conservation"]["partial_count_drops"] if x["token"] == "55.5%"]
        self.assertEqual(len(p55), 1)
        self.assertIsNone(p55[0]["archive_delta"])

        # 15i. Bugs #12, #13, #16, #17, #18: HTML comment with unmatched backtick, math/compbio acronyms, Supporting Table, $$ # heading, inline comment + H2, preserve_mode=False, unheaded intro legend ownership
        tricky_c = "<!-- note `foo --> Real prose with `bar` [1] 99.9% <!-- end -->\n"
        self.assertEqual(ci.parse_citations(tricky_c), [1])
        self.assertIn("99.9%", an.extract_numbers_with_context(tricky_c))

        acr_t = "# T\n\n## Results\n\nWe measured PFU, MOI, ANI, and $\\text{NLL}$ alongside undefined PABAK.\n"
        undef_a = [x["acronym"] for x in ci.extract_undefined_acronyms(acr_t, {})]
        self.assertEqual(undef_a, ["PABAK"])

        self.assertEqual(
            ci._extract_defined_supp_targets("**Supporting Table 1 and Supporting Table 2.** Summary tables.\n"),
            {"Supplementary Table 1", "Supplementary Table 2"},
        )

        em_math = "# T\n\n## Results\n\n$$\n## Methods\n$$\n\nBody prose—dash.\n"
        self.assertEqual(ci.count_em_dashes_prose(em_math, body_only=True)[0], 1)

        il_lines = [
            s
            for _, _, s in sh.iter_markdown_lines(
                "<!-- a --> ## Results\n\n<!-- multi\nend --> ## Methods\n".splitlines(keepends=True),
                ci._fence_toggle,
            )
        ]
        self.assertTrue(any("## Results" in x for x in il_lines))
        self.assertTrue(any("## Methods" in x for x in il_lines))

        if os.name != "nt":
            pm_f = self.tmp / "pm_test.txt"
            pm_f.write_text("old", encoding="utf-8")
            os.chmod(pm_f, 0o600)
            sh.atomic_write_bytes(pm_f, b"new", preserve_mode=False)
            self.assertEqual(stat.S_IMODE(pm_f.stat().st_mode), 0o644)

        uh_d = self.tmp / "uh_nature.md"
        uh_d.write_text(
            "# Nature Study\n\n"
            "## Abstract\n\n"
            "Summary paragraph.\n\n"
            "Unheaded introduction paragraph citing Extended Data Fig. 1a.\n\n"
            "## Results\n\n### Finding\n\nResult citing Fig. 1a.\n\n"
            "## Main Figure Legends\n\n**Fig. 1 | Main.** Panel a.\n\n"
            "## Extended Data Figure Legends\n\n**Extended Data Fig. 1 | Intro.** Panel a.\n",
            encoding="utf-8",
        )
        uh_run = self.tmp / "uh_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(uh_d), "--out", str(uh_run))
        m_uh = self.load_manifest(uh_run)
        self.assertTrue(m_uh["layout_flags"]["has_unheaded_intro"])
        self.assertEqual(m_uh["unassigned_legends"], [])
        self.assertEqual(m_uh["figure_pairing"]["abstract"]["owned_legend_sections"], ["legend_ed_01"])

    # 16. Persistent pre-apply backups & standalone --restore-backup (survives run_dir deletion!)
    def test_persistent_pre_apply_backup_and_restore(self) -> None:
        proj = self.tmp / "bk_proj"
        proj.mkdir()
        d_p = proj / "draft.md"
        s_p = proj / "SUPPLEMENTARY.md"
        cut_p = proj / "CUT_FINDINGS.md"
        orig_draft = "# Original Title\n\n## Results\n\n### Finding\n\nOriginal accuracy 84.2%.\n"
        orig_supp = "# SI\n\n## Supplementary Note 1 | Details\n\nOriginal SI text.\n"
        d_p.write_text(orig_draft, encoding="utf-8")
        s_p.write_text(orig_supp, encoding="utf-8")
        orig_draft_sha = sha256(d_p)
        orig_supp_sha = sha256(s_p)

        run_dir = self.tmp / "bk_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(d_p), "--supp", str(s_p), "--out", str(run_dir))
        # Add a brand-new archive source (CUT_FINDINGS.md) and edit draft + supp sections
        self.run_ok(PA_SCRIPTS / "manifest_ops.py", "add-source", "--run-dir", str(run_dir), "--kind", "archive", "--path", str(cut_p))
        self.run_ok(PA_SCRIPTS / "manifest_ops.py", "add-section", "--run-dir", str(run_dir), "--source", "archive", "--id", "arch_01", "--role", "archive", "--heading", "Cut 1")
        r1 = self.section_path(run_dir, "results_01")
        s1 = self.section_path(run_dir, "supp_01_01")
        a1 = self.section_path(run_dir, "arch_01")
        r1.write_text("### Finding\n\nRevised accuracy 84.2% (Supplementary Note 1).\n", encoding="utf-8")
        s1.write_text("## Supplementary Note 1 | Details\n\nRevised SI text.\n", encoding="utf-8")
        a1.write_text("## Cut 1\n\nArchived excerpt.\n", encoding="utf-8")

        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir))
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir), "--write-audit-hashes")

        # Default --apply-staged creates persistent backup under PAPER_ARCHITECT_BACKUP_DIR, prints restore command, records backup_dir in passport.json
        res_apply = self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir), "--apply-staged")
        self.assertIn("BACKUP SAVED:", res_apply.stdout)
        self.assertIn("RESTORE COMMAND:", res_apply.stdout)
        self.assertIn("Revised accuracy 84.2%", d_p.read_text(encoding="utf-8"))
        self.assertTrue(cut_p.is_file())

        pp = self.load_passport(run_dir)
        self.assertTrue(pp.get("backup_dir"))
        bk_dir = Path(pp["backup_dir"])
        self.assertTrue((bk_dir / "backup_manifest.json").is_file())
        bman = json.loads((bk_dir / "backup_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(bman["overwritten_files"]), 2)
        self.assertEqual(len(bman["created_files"]), 1)
        self.assertEqual(Path(bman["created_files"][0]["original_path"]).resolve(), cut_p.resolve())

        # passport.py status surfaces Backup path
        st_out = self.run_ok(PA_SCRIPTS / "passport.py", "status", "--run-dir", str(run_dir))
        self.assertIn("Backup:", st_out.stdout)
        self.assertIn(str(bk_dir), st_out.stdout)

        # Simulate /tmp cleanup / reboot by deleting run_dir completely!
        shutil.rmtree(run_dir)
        self.assertFalse(run_dir.exists())

        # Post-apply manual edit guard: modifying live draft after apply must block --restore-backup without --force
        d_p.write_text("# User edited after apply\n", encoding="utf-8")
        r_blk = self.run_fail(PA_SCRIPTS / "assemble_manuscript.py", "--restore-backup", str(bk_dir), msg="Must refuse to clobber post-apply manual edit without --force!")
        self.assertIn("modified after --apply-staged", r_blk.stdout)

        # --restore-backup --force restores exact pre-apply bytes and leaves newly created CUT_FINDINGS.md intact by default
        r_rst = self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--restore-backup", str(bk_dir), "--force")
        self.assertEqual(sha256(d_p), orig_draft_sha)
        self.assertEqual(sha256(s_p), orig_supp_sha)
        self.assertTrue(cut_p.is_file(), msg="Created file should be left intact unless --remove-created is passed!")
        self.assertIn("--remove-created", r_rst.stdout)

        # Re-running --restore-backup --remove-created is idempotent on already-restored files AND removes unmodified created file!
        r_rm = self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--restore-backup", str(bk_dir), "--remove-created")
        self.assertFalse(cut_p.exists())
        self.assertIn("REMOVED CREATED", r_rm.stdout)

        # Corrupting a backed-up file aborts restore on SHA-256 mismatch without touching live files
        bk_file0 = bk_dir / bman["overwritten_files"][0]["backup_file"]
        bk_file0.write_text("CORRUPTED", encoding="utf-8")
        r_corrupt = self.run_fail(PA_SCRIPTS / "assemble_manuscript.py", "--restore-backup", str(bk_dir), "--force")
        self.assertIn("SHA-256 integrity check", r_corrupt.stdout)
        self.assertEqual(sha256(d_p), orig_draft_sha)

        # Custom --backup-dir works, refuses to overwrite an existing snapshot, and --no-backup skips backup cleanly
        run_dir2 = self.tmp / "bk_run2"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(d_p), "--out", str(run_dir2))
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir2))
        custom_bk = self.tmp / "my_custom_backup"
        self.run_ok(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir2),
            "--apply-staged", "--backup-dir", str(custom_bk),
        )
        self.assertTrue((custom_bk / "backup_manifest.json").is_file())
        # Reusing custom_bk with existing backup_manifest.json must abort!
        r_reuse = self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir2),
            "--apply-staged", "--backup-dir", str(custom_bk),
        )
        self.assertIn("existing backup snapshot", r_reuse.stdout)

        # --no-backup skips creating any backup dir
        run_dir3 = self.tmp / "bk_run3"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(d_p), "--out", str(run_dir3))
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir3))
        r_nobk = self.run_ok(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir3),
            "--apply-staged", "--no-backup",
        )
        self.assertNotIn("BACKUP SAVED:", r_nobk.stdout)
        self.assertIsNone(self.load_passport(run_dir3)["backup_dir"])

    # 17. Fifth-audit fixes & high-risk coverage gaps (HTML-comment offsets, ref-links, 1-to-1 cites, backup hardening, --strict-no-add, tables)
    def test_fifth_audit_fixes_and_coverage_gaps(self) -> None:
        import _pa_shared as sh
        import assemble_manuscript as am
        import audit_numbers as an
        import check_integrity as ci
        import split_manuscript as sm
        import transfer_ledger as tl

        # 17a. Critical #1: inline code + HTML comment on heading MUST NOT truncate on disk or strip comment!
        raw_hdr = "## Supplementary Note 2: `CheckV` benchmark <!-- note-2 -->"
        clean_hdr, in_c = sh._strip_line_html_comments(raw_hdr, False)
        self.assertFalse(in_c)
        self.assertEqual(clean_hdr.strip(), "## Supplementary Note 2: `CheckV` benchmark")
        # Cross-comment unmatched backticks must NOT corrupt second comment
        c2, in_c2 = sh._strip_line_html_comments("## Results <!-- `a --> middle <!-- b` -->", False)
        self.assertFalse(in_c2)
        self.assertEqual(c2.strip(), "## Results  middle")

        d_nc = self.tmp / "nc_draft.md"
        s_nc = self.tmp / "nc_supp.md"
        d_nc.write_text("# T\n\n## Results\n\nSee Supplementary Note 2 and Supplementary Note 1.\n", encoding="utf-8")
        s_nc.write_text(
            "# SI\n\n"
            "## Supplementary Note 1\n\n---\nHorizontal divider body.\n---\n\n"
            f"{raw_hdr}\n\nBenchmark details.\n",
            encoding="utf-8",
        )
        # Also test duplicate --supp deduplication + untitled Note starting with `---` (Medium #9 & #10)
        r_nc = self.run_ok(
            PA_SCRIPTS / "renumber_manuscript.py",
            "--draft", str(d_nc), "--supp", str(s_nc), "--supp", str(s_nc), "--renumber-supp-notes",
        )
        s_after = s_nc.read_text(encoding="utf-8")
        self.assertIn("## Supplementary Note 1: `CheckV` benchmark <!-- note-2 -->", s_after)
        self.assertIn("NOTE BIJECTION VERIFIED", r_nc.stdout)

        # 17b. Critical #2: http(s):// Markdown reference links `[repo][1]` + `[1]: https://...` stay protected during renumbering!
        d_rl = self.tmp / "rl_draft.md"
        d_rl.write_text(
            "# T\n\n## Results\n\nSee [repo][1] and cite [2] then [1].\n\n"
            "[1]: https://github.com/org/repo\n\n"
            "## References\n\n1. Alpha, A. First paper. Nature (2021).\n2. Beta, B. Second paper. Science (2022).\n",
            encoding="utf-8",
        )
        self.run_ok(PA_SCRIPTS / "renumber_manuscript.py", "--draft", str(d_rl), "--renumber-citations")
        rl_after = d_rl.read_text(encoding="utf-8")
        self.assertIn("See [repo][1] and cite [1] then [2].", rl_after)
        self.assertIn("[1]: https://github.com/org/repo", rl_after)

        # 17c. High #6: check_citations 1-to-1 matching blocks deleting 1 of 2 closely related citations!
        r_sim_old = self.tmp / "sim_refs.md"
        r_sim_old.write_text(
            "# References\n\n"
            "1. Smith J, Jones A, Lee K. Phage host prediction benchmark in Nature Methods (2023).\n"
            "2. Smith J, Jones A, Lee K. Phage host prediction benchmark in Nature Biotechnology (2024).\n",
            encoding="utf-8",
        )
        d_sim_old = self.tmp / "sim_old.md"
        d_sim_new = self.tmp / "sim_new.md"
        d_sim_old.write_text("# T\n\n## Results\n\nPrior work [1, 2].\n", encoding="utf-8")
        d_sim_new.write_text("# T\n\n## Results\n\nPrior work [1].\n", encoding="utf-8")
        r_sim_blk = self.run_fail(
            PA_SCRIPTS / "check_integrity.py", "--json",
            "--old", str(d_sim_old), "--new", str(d_sim_new),
            "--old-refs", str(r_sim_old), "--refs", str(r_sim_old),
            msg="Deleting 1 of 2 closely related refs must BLOCK!",
        )
        self.assertEqual(json.loads(r_sim_blk.stdout)["citations"]["dropped_from_old"], [2])

        # 17d. High #4: backup privacy (0o700/0o600), non-empty/run_dir/live-dir guards, missing live file abort, dir target,
        # restore passport sync, backup_history, path-traversal guard, modified-created guard, CLI flag rejections
        b_proj = self.tmp / "bk5_proj"
        b_proj.mkdir()
        b_d = b_proj / "draft.md"
        b_d.write_text("# T\n\n## Results\n\n### One\n\nOriginal 84.2%.\n", encoding="utf-8")
        b_run = self.tmp / "bk5_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(b_d), "--out", str(b_run))
        # split_manuscript refuses overwriting existing run_dir without --overwrite, succeeds with --overwrite!
        self.run_fail(PA_SCRIPTS / "split_manuscript.py", "--draft", str(b_d), "--out", str(b_run), expect_in="--overwrite")
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(b_d), "--out", str(b_run), "--overwrite")

        # External live-file tamper aborts apply_staged without --force!
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(b_run))
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(b_run), "--write-audit-hashes")
        b_d.write_text("# External tamper\n", encoding="utf-8")
        r_tamp = self.run_fail(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(b_run), "--apply-staged")
        self.assertIn("modified externally", r_tamp.stdout)
        # Missing live file aborts without --force!
        b_d.unlink()
        r_miss = self.run_fail(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(b_run), "--apply-staged")
        self.assertIn("missing on disk", r_miss.stdout)
        # Restore original file before clean apply + backup guards
        b_d.write_text("# T\n\n## Results\n\n### One\n\nOriginal 84.2%.\n", encoding="utf-8")

        # Reject non-empty backup dir, backup dir inside run_dir, and backup dir = live dir
        non_empty = self.tmp / "non_empty_bk"
        non_empty.mkdir()
        (non_empty / "existing.txt").write_text("keep", encoding="utf-8")
        self.run_fail(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(b_run), "--apply-staged", "--backup-dir", str(non_empty), expect_in="non-empty")
        self.run_fail(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(b_run), "--apply-staged", "--backup-dir", str(b_run / "bk_in_run"), expect_in="run_dir")
        self.run_fail(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(b_run), "--apply-staged", "--backup-dir", str(b_proj), expect_in=("live", "overlap"))

        # Reject stray/contradictory CLI flags
        self.run_fail(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(b_run), "--no-backup", expect_in="--apply-staged")
        self.run_fail(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(b_run), "--remove-created", expect_in="--restore-backup")
        self.run_fail(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(b_run), "--restore-backup", str(non_empty), expect_in="must be run on its own")

        # Clean apply creates 0o700 dir + 0o600 files on POSIX, updates passport + backup_history; restore resets applied=False!
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(b_run), "--apply-staged")
        pp5 = self.load_passport(b_run)
        bk5 = Path(pp5["backup_dir"])
        self.assertEqual(pp5["backup_history"], [str(bk5)])
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(bk5.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((bk5 / "backup_manifest.json").stat().st_mode), 0o600)
        r_rst5 = self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--restore-backup", str(bk5))
        self.assertIn("PASSPORT UPDATED: restored -> phase=phase_3_staged_locked (applied=False)", r_rst5.stdout)
        pp5_after = self.load_passport(b_run)
        self.assertFalse(pp5_after["applied"])
        self.assertEqual(pp5_after["phase"], "phase_3_staged_locked")

        # Path traversal in backup_manifest.json aborts restore cleanly!
        bad_bk = self.tmp / "bad_trav_bk"
        bad_bk.mkdir()
        (bad_bk / "backup_manifest.json").write_text(
            json.dumps({"overwritten_files": [{"source_id": "draft", "original_path": str(b_d), "backup_file": "../escape.md", "pre_apply_sha256": "0"}], "created_files": []}),
            encoding="utf-8",
        )
        r_trav = self.run_fail(PA_SCRIPTS / "assemble_manuscript.py", "--restore-backup", str(bad_bk))
        self.assertIn("escapes backup directory", r_trav.stdout)

        # export_staged aborts when passport records FAIL
        self.run_ok(PA_SCRIPTS / "passport.py", "set-phase", "--run-dir", str(b_run), "--phase", "phase_3_staged_locked", "--audit-verdict", "FAIL")
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(b_run), "--export-staged", str(self.tmp / "exp_fail"),
            expect_in="FAIL",
        )

        # 17e. High #7 & #8: manifest_ops rejects bad sec_id; transfer_ledger fail-fast + stat-only overlap=0.0 + revert-section clears marks
        for bad_id in ("../../evil", "supp/01", "note:1"):
            self.run_fail(PA_SCRIPTS / "manifest_ops.py", "add-section", "--run-dir", str(b_run), "--source", "draft", "--id", bad_id, "--role", "results", "--heading", "Bad")
        self.assertEqual(tl._excerpt_lexical_overlap("P = 0.001, r = 0.42, n = 150", "Unrelated: 150 phages, r = 0.42, P = 0.001"), 0.0)
        # Self-transfer rejected at propose!
        self.run_fail(PA_SCRIPTS / "transfer_ledger.py", "propose", "--run-dir", str(b_run), "--id", "T_SELF", "--kind", "move", "--from", "results_01", "--to", "results_01", "--summary", "Self", "--excerpt", "Original 84.2%.")
        # Unmarked SENT/RECEIVED fail verify_ledger, and revert-section --force clears received_by!
        self.run_ok(PA_SCRIPTS / "manifest_ops.py", "add-section", "--run-dir", str(b_run), "--source", "draft", "--id", "results_02", "--role", "results", "--heading", "Two")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "propose", "--run-dir", str(b_run), "--id", "T_U1", "--kind", "move", "--from", "results_01", "--to", "results_02", "--summary", "Move", "--excerpt", "Original 84.2%.")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(b_run), "--id", "T_U1", "--status", "approved")
        r_unm = self.run_fail(PA_SCRIPTS / "transfer_ledger.py", "verify", "--run-dir", str(b_run))
        self.assertIn("NOT marked SENT", r_unm.stdout)
        self.assertIn("NOT marked RECEIVED", r_unm.stdout)
        # Mark sent/received, then revert source results_01 -> sent_by cleared!
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(b_run), "--id", "T_U1", "--event", "sent", "--agent", "r1")
        self.run_ok(PA_SCRIPTS / "transfer_ledger.py", "mark", "--run-dir", str(b_run), "--id", "T_U1", "--event", "received", "--agent", "r2")
        self.run_ok(PA_SCRIPTS / "manifest_ops.py", "revert-section", "--run-dir", str(b_run), "--section", "results_01", "--force")
        led_rev = self.load_ledger(b_run)
        self.assertIsNone(led_rev["transfers"][0]["sent_by"])

        # 17f. Medium #11, #12, #13, #14, #15, #16, #18: hard-wrapped legends, ### Table S1, Key Resources Table, Note 02, $$ in :::figure, {{BENCH}}/<SUP>, prose Cutoff date, Main Fig. 1
        wrap_leg = "**Fig. 1 | Overview.** Similar to\nFig. 2. Panel b shows accuracy.\n\n**Fig. 2 | Benchmarks.** Panel a.\n"
        chunks = sm.split_legend_block(wrap_leg.splitlines(keepends=True), default_ed=False)
        self.assertEqual([c[3] for c in chunks], ["Fig. 1", "Fig. 2"])
        self.assertEqual(sm._parse_supp_label("Table S1: Summary"), ("table", "Supplementary Table S1"))
        self.assertEqual(sm.classify_h2("Key Resources Table"), "tables")
        self.assertEqual(
            am._extract_figspec_titles("### Main Fig. 1: Architecture\n### Fig. 2 — Benchmarks\n"),
            {"Fig. 1": "Architecture", "Fig. 2": "Benchmarks"},
        )
        nm = ci._extract_supp_note_body_map("<!-- a --> ## Supplementary Note 02: Beta\n\nBody beta.\n")
        self.assertIn("Supplementary Note 2", nm)
        div_math = "# T\n\n## Results\n\n:::figure\n$$\nx = 1\n:::\n\nReal body—dash.\n"
        self.assertEqual(ci.count_em_dashes_prose(div_math, body_only=True)[0], 1)
        self.assertEqual(
            [x["acronym"] for x in ci.extract_undefined_acronyms("# T\n\n## Results\n\nWe saw {{BENCH}} and <SUP>2</SUP> and PABAK.\n", {})],
            ["PABAK"],
        )
        self.assertEqual(
            ci.find_used_before_defined("# T\n\n## Results\n\nEquation $D_{\\text{KL}}$ uses Kullback-Leibler divergence (KL).\n", {"KL": 65}),
            [],
        )
        # _ARCHIVE_DATE_META_RE preserves prose `Cutoff date: 2024-05-01` and does not munch `2026-12-065`
        self.assertIn("2024-05-01", an._ARCHIVE_DATE_META_RE.sub("", "Cutoff date: 2024-05-01 yielded 120 genomes."))
        self.assertIn("2026-12-065", an._ARCHIVE_DATE_META_RE.sub("", "- Date: 2026-12-065"))

        # 17g. High-risk uncovered branches: --strict-no-add exit 1, --strict-conservation exit 1, git:-flag guard, missing Supp target BLOCKER, malformed table BLOCKER, stars/currency/spelling/preflight/difflib fallback
        a_old = self.tmp / "an5_old.md"
        a_new = self.tmp / "an5_new.md"
        a_sup = self.tmp / "an5_sup.md"
        a_old.write_text("# T\n\n## Results\n\nRange 13.6–37.5% and +12% and .05 and 10⁻⁸⁵ and 84.2%.\n", encoding="utf-8")
        a_new.write_text("# T\n\n## Results\n\nRange 13.6% to 37.5% and 12% and 0.05 and 10^-85 and 99.1%.\n", encoding="utf-8")
        a_sup.write_text("# SI\n\n## Supplementary Note 1 | Exact\n\nExact value 84.18%.\n", encoding="utf-8")
        self.run_fail(PA_SCRIPTS / "audit_numbers.py", "--strict-no-add", "--old", str(a_old), "--new", str(a_new), "--supp", str(a_sup))
        self.run_fail(PA_SCRIPTS / "audit_numbers.py", "--strict-conservation", "--old", str(a_old), "--new", str(a_new))
        self.assertEqual(self.run_json(PA_SCRIPTS / "audit_numbers.py", "--json", "--strict-conservation", "--old", str(a_old), "--new", str(a_new), "--supp", str(a_sup))["conservation"]["archived_in_supp_rounded_count"], 1)

        with self.assertRaises(ValueError):
            ci.load_text("git:--exec:draft.md")

        # Missing Supp target BLOCKER + malformed draft table BLOCKER + unbalanced $$ BLOCKER
        ci_old = self.tmp / "ci5_old.md"
        ci_new = self.tmp / "ci5_new.md"
        ci_old.write_text("# T\n\n## Results\n\nClean text.\n", encoding="utf-8")
        ci_new.write_text("# T\n\n## Results\n\nSee Supplementary Note 9.\n\n| A | B |\n|---|---|\n| 1 |\n\nUnclosed $$x + y.\n", encoding="utf-8")
        ci_rep = self.run_json(PA_SCRIPTS / "check_integrity.py", "--json", "--old", str(ci_old), "--new", str(ci_new), "--supp", str(a_sup), fail=True)
        self.assertIn("Supplementary Note 9", ci_rep["cross_references"]["missing_supp_targets"])
        self.assertTrue(ci_rep["hygiene"]["new_malformed_tables"])
        self.assertTrue(ci_rep["hygiene"]["new_markup_unbalanced"])

        # Stars, currency vs math, mixed UK/US spelling + surname exemption, Intro overview OOO, combined Results & Discussion, difflib fallback
        self.assertEqual(ci._check_markup_issues_in_span("HLA-B*27 showed P < 0.01** ($50–100 per genome) in *Figure 1*."), [])
        self.assertEqual(ci.count_prose_spelling("gray", "Gray et al. reported gray colonies."), 1)
        ooo = ci.find_out_of_order_xrefs("# T\n\n## Introduction\n\nOverview in Figs. 1–3.\n\n## Results\n\nFirst Fig. 1, then Fig. 3, then Fig. 2.\n")
        self.assertIn("Fig.", ooo)
        crd_d = self.tmp / "crd.md"
        crd_d.write_text("# T\n\n## Results and Discussion\n\n### Finding\n\nBody.\n", encoding="utf-8")
        crd_run = self.tmp / "crd_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(crd_d), "--out", str(crd_run))
        self.assertTrue(self.load_manifest(crd_run)["layout_flags"]["combined_results_discussion"])
        with patch.object(shutil, "which", return_value=None):
            fb_diff = am._word_or_unified_diff(ci_old, ci_new, "a", "b")
        self.assertIn("Supplementary Note 9", fb_diff)

    def test_v16_paper_polish_e2e_workflow(self) -> None:
        # Full /paper-polish workflow end-to-end using shared sibling scripts:
        # Step 0 preflight -> backup -> body phrasing polish + Pass-1 Supp footnote edit ->
        # Layer A audit_numbers --strict-no-add + check_integrity --old-supp --supp + --word-diff
        work = self.tmp / "polish_e2e"
        work.mkdir()
        draft = work / "draft.md"
        supp = work / "SUPPLEMENTARY.md"
        bk = work / "backup"
        bk.mkdir()
        draft.write_text(
            "# Structural modeling of protein complexes\n\n"
            "## Abstract\n\n"
            "Protein complexes drive cellular signalling across kingdoms [1]. "
            "Here we show that structure-aware scoring achieves 84.2% accuracy across 1,240 complexes (Fig. 1a) [2].\n\n"
            "## Results\n\n"
            "### Structure-aware scoring outperforms sequence baselines\n\n"
            "Importantly, it should be noted that across 1,240 complexes, the model—trained without leakage—achieved 84.2% accuracy (95% CI [82.1%, 86.3%], *P* = 1.4 × 10⁻¹²; Fig. 1a; Supplementary Table 1) [2].\n\n"
            "## Figure Legends\n\n"
            "**Fig. 1 | Structure-aware scoring outperforms baselines.** **a**, Accuracy across 1,240 complexes.\n\n"
            "## References\n\n"
            "1. Alpha, A. Cellular complexes. Nature 600, 1–5 (2024).\n"
            "2. Beta, B. Structure-aware scoring. Nat. Methods 21, 10–18 (2024).\n",
            encoding="utf-8",
        )
        supp.write_text(
            "# Supplementary Information\n\n"
            "## Supplementary Table 1 | Benchmark summary\n\n"
            "| Cohort | Complexes | Accuracy (%) |\n|---|---:|---:|\n| Held-out | 1,240 | 84.2% |\n\n"
            "*Note:* Accuracy—computed across held-out complexes—uses exact splits.\n",
            encoding="utf-8",
        )
        # Step 0: preflight spots AI tell + body em-dashes
        pre = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--preflight", "--show-all", "--json",
            "--new", str(draft), "--supp", str(supp),
        )
        self.assertEqual(pre["hygiene"]["em_dashes_body_new"], 2)
        self.assertTrue(pre["hygiene"]["ai_tell_hits"])

        # Save baseline backups
        bk_draft = bk / "baseline_draft.md"
        bk_supp = bk / "baseline_supp_01.md"
        shutil.copy2(draft, bk_draft)
        shutil.copy2(supp, bk_supp)

        # Passes 1-2: polish body prose (zero number mutation!) + Pass-1-only Supp footnote em-dash cleanup
        draft.write_text(
            draft.read_text(encoding="utf-8").replace(
                "Importantly, it should be noted that across 1,240 complexes, the model—trained without leakage—achieved 84.2% accuracy",
                "Across 1,240 complexes, the leakage-free model achieved 84.2% accuracy",
            ),
            encoding="utf-8",
        )
        supp.write_text(
            supp.read_text(encoding="utf-8").replace(
                "Accuracy—computed across held-out complexes—uses exact splits.",
                "Accuracy, computed across held-out complexes, uses exact splits.",
            ),
            encoding="utf-8",
        )

        # Pass 3 Layer A: strict zero-number-mutation lock on BOTH draft and modified Supplement
        self.run_ok(
            PA_SCRIPTS / "audit_numbers.py", "--show-all", "--strict-no-add",
            "--old", str(bk_draft), "--new", str(draft),
        )
        self.run_ok(
            PA_SCRIPTS / "audit_numbers.py", "--show-all", "--strict-no-add",
            "--old", str(bk_supp), "--new", str(supp),
        )
        ci_rep = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--show-all", "--json",
            "--old", str(bk_draft), "--new", str(draft),
            "--old-supp", str(bk_supp), "--supp", str(supp),
        )
        self.assertEqual(ci_rep["hygiene"]["em_dashes_body_new"], 0)
        self.assertEqual(ci_rep["hygiene"]["ai_tell_hits"], [])
        self.assertEqual(ci_rep["blockers"], [])

        # Layer B diff via shared check_integrity.py --word-diff
        r_wd = self.run_ok(
            PA_SCRIPTS / "check_integrity.py", "--word-diff",
            "--old", str(bk_draft), "--new", str(draft),
        )
        self.assertIn("[-Importantly,", r_wd.stdout)
        self.assertIn("{+leakage-free+}", r_wd.stdout)

    def test_p0_1_backmatter_h3_under_methods_and_llm_regex(self) -> None:
        import check_integrity as ci
        import split_manuscript as sm

        # 1. All aligned Nature backmatter + AI/LLM disclosure headers classify as backmatter
        for bm_h in (
            "Ethics and human-data governance",
            "Data availability",
            "Code availability",
            "Use of large language models",
            "Use of AI",
            "Generative AI disclosure",
            "AI/LLM disclosure",
            "Reporting summary",
            "Acknowledgements",
            "Funding",
            "Author contributions",
            "Competing interests",
            "Peer review information",
            "Reprints and permissions",
            "Open access",
            "Materials and correspondence",
            "Publisher's note",
        ):
            self.assertEqual(sm.classify_h2(bm_h), "backmatter", msg=f"Failed to classify {bm_h!r} as backmatter")

        draft_p = self.tmp / "p01_nature_methods.md"
        draft_p.write_text(
            "# Governance Lock Study\n\n"
            "## Results\n\n"
            "### Data availability bottlenecks in cohorts\n\n"
            "Results prose stays editable and in body (84.2%).\n\n"
            "## Online Methods\n\n"
            "### Cohort processing\n\n"
            "Processed 1,000 samples.\n\n"
            "### Statistical modeling\n\n"
            "Block bootstrap with B = 4,000.\n\n"
            "### Ethics and human-data governance\n\n"
            "Secondary analysis only.\n\n"
            "### Data availability\n\n"
            "Archived at Zenodo.\n\n"
            "### Code availability\n\n"
            "MIT license.\n\n"
            "### Use of large language models\n\n"
            "LLM assistants were used—with author review.\n\n"
            "### Reporting summary\n\n"
            "Linked to article.\n\n"
            "### Acknowledgements\n\n"
            "We thank collaborators.\n\n"
            "### Funding\n\n"
            "Grant 12345.\n\n"
            "### Author contributions\n\n"
            "D.G. and A.G. wrote the manuscript.\n\n"
            "### Competing interests\n\n"
            "None declared.\n\n"
            "## Use of large language models\n\n"
            "Standalone H2 AI disclosure—must be skipped from body.\n",
            encoding="utf-8",
        )

        # Default split: all 9 Methods-nested backmatter H3s become backmatter with backmatter_lock;
        # methods_sub_counter stays 2; Results H3 stays results_01
        run_def = self.tmp / "p01_run_def"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(draft_p), "--out", str(run_def))
        m_def = self.load_manifest(run_def)
        res_secs = [s for s in m_def["sections"] if s["role"] == "results"]
        meth_secs = [s for s in m_def["sections"] if s["role"] == "methods"]
        bm_secs = [s for s in m_def["sections"] if s["role"] == "backmatter"]
        self.assertEqual([s["id"] for s in res_secs], ["results_01"])
        self.assertEqual([s["id"] for s in meth_secs], ["methods_01", "methods_02"])
        self.assertEqual(len(bm_secs), 10)  # 9 nested H3s + 1 standalone H2
        for bm in bm_secs:
            self.assertTrue(bm["editable"])
            self.assertEqual(bm.get("lock_mode"), "backmatter_lock")
            self.assertIn("06_backmatter_", bm["file"])

        # --lock-backmatter locks all 10 backmatter sections while keeping methods_01..02 editable
        run_lck = self.tmp / "p01_run_lck"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(draft_p), "--lock-backmatter", "--out", str(run_lck))
        m_lck = self.load_manifest(run_lck)
        for s in m_lck["sections"]:
            if s["role"] == "backmatter":
                self.assertFalse(s["editable"], msg=f"Backmatter {s['id']} should be locked")
                self.assertEqual(s.get("lock_mode"), "locked")
            elif s["role"] == "methods":
                self.assertTrue(s["editable"], msg=f"Methods {s['id']} should stay editable")

        # check_integrity.py skips ## Use of large language models and ### Use of large language models as non-body
        llm_doc = (
            "# Study\n\n## Results\n\nClean body prose.\n\n"
            "## Use of large language models\n\nSkipped H2—dash.\n\n"
            "## Discussion\n\nMore clean body prose.\n\n"
            "### Generative AI disclosure\n\nSkipped H3—dash.\n"
        )
        self.assertEqual(ci.count_em_dashes_prose(llm_doc, body_only=True)[0], 0)

    def test_p0_2_inline_table_h3_split_and_footnote_exclusion(self) -> None:
        import check_integrity as ci

        long_fn_words = " ".join(f"term{i}" for i in range(1, 66))
        draft_p = self.tmp / "p02_inline_tables.md"
        draft_p.write_text(
            "# Inline Tables Study\n\n"
            "## Introduction\n\n"
            "Intro paragraph one introduces the study (Table 1).\n\n"
            "Intro paragraph two outlines findings.\n\n"
            "### Table 1 | Audit dimensions\n\n"
            "| Dim | Check |\n|---|---|\n| 1 | Ascertainment |\n\n"
            "*Dimensions 1–3 audit label artifacts; Abbreviations: AP, average precision; CI, confidence interval.*\n\n"
            "## Results\n\n"
            "### Primary benchmark\n\n"
            "Model A achieved 0.84 AUROC on cohort one (Table 2).\n\n"
            "### Table 2 | Summary of results\n\n"
            "| Cohort | Score |\n|---|---:|\n| EUR | 0.84 |\n\n"
            f"*ChromBPNet uses out-of-fold splits with 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 and {long_fn_words}. "
            "Abbreviations: AUROC, area under ROC curve; CBP, ChromBPNet.*\n\n"
            "## Discussion\n\n"
            "Discussion paragraph one.\n\n"
            "| ColA | ColB |\n|---|---|\n| x | 1 |\n\n"
            "*Unheaded table footnote—with em dash and 1 2 3 4 5 6 7 8 9 10 numbers.*\n\n"
            "*E. coli* strains achieved 91.2% accuracy—retained as body prose.\n\n"
            "## Online Methods\n\n"
            "### Core pipeline\n\n"
            "Pipeline details.\n\n"
            "### Extended Data Table 1 | Cohort roster\n\n"
            "| Study | N |\n|---|---:|\n| Kumasaka | 91 |\n",
            encoding="utf-8",
        )
        run_d = self.tmp / "p02_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(draft_p), "--out", str(run_d))
        m = self.load_manifest(run_d)
        by_id = {s["id"]: s for s in m["sections"]}

        # Inline tables split cleanly without inflating results_sub_counter or methods_sub_counter
        self.assertEqual([s["id"] for s in m["sections"] if s["role"] == "results"], ["results_01"])
        self.assertEqual([s["id"] for s in m["sections"] if s["role"] == "methods"], ["methods_01"])
        for tid, role, tkey in (
            ("table_main_01", "tables", "Table 1"),
            ("table_main_02", "tables", "Table 2"),
            ("table_ed_01", "tables_ed", "Extended Data Table 1"),
        ):
            self.assertIn(tid, by_id, msg=f"Missing split table {tid}")
            self.assertEqual(by_id[tid]["role"], role)
            self.assertFalse(by_id[tid]["editable"])
            self.assertEqual(by_id[tid].get("table_key"), tkey)
        self.assertEqual(m["figure_pairing"]["results_01"]["readonly_table_sections"], ["table_main_02"])

        # Reverse outline excludes Table 1 & Table 2 footnotes and unheaded table footnote, while keeping *E. coli* prose
        ro = (run_d / "context/reverse_outline_baseline.md").read_text(encoding="utf-8")
        self.assertIn("## `intro` — Introduction (2 ¶)", ro)
        for leaked in ("Dimensions 1–3", "ChromBPNet uses out-of-fold", "Unheaded table footnote"):
            self.assertNotIn(leaked, ro)
        self.assertIn("*E. coli* strains achieved", ro)

        # check_integrity.py excludes Table 1/2 sections & unheaded table footnote from body density/em-dashes/>60w
        # while keeping real prose `*E. coli* strains...` after the unheaded table
        d_txt = draft_p.read_text(encoding="utf-8")
        hyg = ci.check_hygiene(d_txt, d_txt, is_preflight=True)
        self.assertEqual(hyg["body_sentences_gt_60w"], [])
        self.assertEqual(hyg["density"]["crowded_sections"], [])
        self.assertEqual(hyg["em_dashes_body_new"], 1)  # ONLY the `*E. coli*` body line, NOT the table footnote!
        body_joined = " ".join(p for _, p in ci.iter_paragraphs(d_txt, body_only=True))
        self.assertNotIn("ChromBPNet uses out-of-fold", body_joined)
        self.assertNotIn("Dimensions 1–3", body_joined)
        self.assertNotIn("Unheaded table footnote", body_joined)
        self.assertIn("*E. coli* strains achieved", body_joined)

    def test_p0_3_audit_numbers_fraction_and_unary_pm_guards(self) -> None:
        import audit_numbers as an

        # Blocked phantom propagation on fraction denominators & unary ±N% / +/-N%
        bad_cases = (
            ("Asterisk marks 1/26 ±25% shift.", {"1", "26", "25%"}, {"26%"}),
            ("Marks 10/37 ±25% external flips.", {"10", "37", "25%"}, {"37%"}),
            ("Invariant across all 56 ±25% moves.", {"56", "25%"}, {"56%"}),
            ("Ratio 1/2 ± 0.1% on test set.", {"1", "2", "0.1%"}, {"2%"}),
            ("Scale 1/26 ±2.5 × 10^-3 residual.", {"1", "26", "2.5e-3"}, {"26e-3"}),
            ("Ratio 1/26 ±2-fold sensitivity.", {"1", "26", "2x"}, {"26x"}),
            ("Invariant across all 56 +/-25% moves.", {"56", "25%"}, {"56%"}),
        )
        for text, must_have, must_not_have in bad_cases:
            toks = set(an.extract_numbers_with_context(text).keys())
            for exp in must_have:
                self.assertIn(exp, toks, msg=f"Missing {exp!r} in {toks} for {text!r}")
            for bad in must_not_have:
                self.assertNotIn(bad, toks, msg=f"Phantom token {bad!r} leaked in {toks} for {text!r}")

        # Preserved valid binary ± / +/- propagation
        good_cases = (
            ("Mean 84.2 ± 1.3% accuracy.", {"84.2%", "1.3%"}),
            ("Mean 84.2±1.3% accuracy.", {"84.2%", "1.3%"}),
            ("Mean 84.2 +/- 1.3% accuracy.", {"84.2%", "1.3%"}),
            ("Rate 1.2 ± 0.3 × 10^-5 per site.", {"1.2e-5", "0.3e-5"}),
            ("Gain 3.4 ± 0.5-fold enrichment.", {"3.4x", "0.5x"}),
            ("Tolerance delta +/-0.05 threshold.", {"0.05"}),
        )
        for text, must_have in good_cases:
            toks = set(an.extract_numbers_with_context(text).keys())
            for exp in must_have:
                self.assertIn(exp, toks, msg=f"Missing valid propagated {exp!r} in {toks} for {text!r}")

    def test_p0_4_gfm_table_code_math_pipes_and_majority_cols(self) -> None:
        import check_integrity as ci

        # 1. si_v20.md L445-462 pattern: `|` inside balanced backticks & inline math produces 0 false positives
        clean_tbl = (
            "# SI\n\n## Note 14\n\n"
            "| Cohort | BEFORE (`B0+|s| − B0`, *P*) | AFTER | Stand. `model − B0` | Incr. `B0+|s| − B0` |\n"
            "|---|---|---|---|---|\n"
            "| Hepatocyte | +0.02 | 0.63 | +0.12 | +0.20 |\n"
            "| PBMC | +0.06 | 0.74 | $|s| > 0$ | `a|b` |\n"
        )
        hyg_ok = ci.check_hygiene(clean_tbl, clean_tbl, is_preflight=True)
        self.assertEqual(hyg_ok["malformed_tables"], [])
        self.assertEqual(hyg_ok["markup_unbalanced"], [])

        # 2. Cross-cell unclosed backtick (`raw_cols == exp_cols`) MUST still be caught!
        cross_bt = "# T\n\n| A | B |\n|---|---|\n| a `b | c `d |\n"
        hyg_bt = ci.check_hygiene(cross_bt, cross_bt, is_preflight=True)
        self.assertEqual(hyg_bt["malformed_tables"], [])
        self.assertTrue(any("odd_backticks" in x["issue"] for x in hyg_bt["markup_unbalanced"]))

        # 3. Genuine broken header with valid sep & majority 2-col body rows flags ONLY the header line!
        bad_hdr = "# T\n\n| A | B | C |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n"
        mal_hdr = ci._find_malformed_md_tables_with_fp(bad_hdr)
        self.assertEqual(len(mal_hdr), 1)
        self.assertEqual(mal_hdr[0][0]["line"], 3)
        self.assertIn("3 cols vs 2", mal_hdr[0][0]["issue"])

        # 4. Existing broken sep (`3 cols vs 2`) with matching 2-col header & body still flags ONLY sep!
        bad_sep = "# T\n\n| A | B |\n|---|---|---|\n| 1 | 2 |\n"
        mal_sep = ci._find_malformed_md_tables_with_fp(bad_sep)
        self.assertEqual(len(mal_sep), 1)
        self.assertEqual(mal_sep[0][0]["line"], 4)
        self.assertIn("3 cols vs 2", mal_sep[0][0]["issue"])

    def test_p1_5_acronyms_placeholders_and_escaped_email(self) -> None:
        import check_integrity as ci

        doc = (
            "# Study Title\n\n"
            "**Author A**¹\\*\n\n"
            "¹Institute Name.\n\n"
            "\\*e-mail: [AUTHOR TO INSERT: corresponding author email]\n\n"
            "## Results\n\n"
            "Across European (EUR), African (AFR), and Yoruba (YRI) ENCODE cohorts, "
            "alternate-allele (ALT) ChromBPNet (CBP) importance scores (IPS) evaluated "
            "promoter-like (PLS) probabilistic (PROB) models. "
            "EUR, AFR, YRI, ALT, CBP, IPS, PLS, and PROB agreed with ENCODE [AUTHOR TO CONFIRM: cohort count] "
            "[TODO: add URL] [PLACEHOLDER: grant].\n"
        )
        # Escaped \*e-mail: excluded from body prose; editorial placeholders masked from undefined acronyms
        body_paras = [p for _, p in ci.iter_paragraphs(doc, body_only=True)]
        self.assertFalse(any("e-mail" in p for p in body_paras))
        defs = ci.extract_defined_acronyms(doc)
        for acr in ("EUR", "AFR", "YRI", "ALT", "CBP", "IPS", "PLS", "PROB"):
            self.assertIn(acr, defs, msg=f"Expected {acr!r} in defined acronyms {sorted(defs)}")
        undef = [x["acronym"] for x in ci.extract_undefined_acronyms(doc, defs)]
        self.assertEqual(undef, [], msg=f"Unexpected undefined acronyms: {undef}")
        # Editorial placeholders must NOT trigger [AUTHOR ADVISORY] leak detector
        self.assertEqual(ci._find_author_advisory_leaks(doc), [])
        self.assertEqual(len(ci._find_author_advisory_leaks(doc + "\n[AUTHOR ADVISORY: verify N].\n")), 1)

        # Negative guards: non-definitions must NOT register
        neg_cases = (
            ("Cluster hits (PHROG 37889) appeared.", "PHROG"),
            ("Single longword (SLDW) appeared.", "SLDW"),
            ("Collected in Boston, MA (USA) cohorts.", "USA"),
            ("Evaluated cancer genomics (TCGA) cohorts.", "TCGA"),
            ("Deep neural network (CNN) baseline.", "CNN"),
            ("Funded by the agency (NIH) grant.", "NIH"),
            ("Crystal structure (PDB) entry.", "PDB"),
        )
        for sent, bad_acr in neg_cases:
            got = ci.extract_defined_acronyms(f"# T\n\n## Results\n\n{sent}\n")
            self.assertNotIn(bad_acr, got, msg=f"False acronym definition {bad_acr!r} for {sent!r}")

    def test_p1_6_supp_tables_index_recognition_and_toc_guard(self) -> None:
        import check_integrity as ci

        # 1. Bullet-list Supplementary Tables Index (single + en-dash ranges + backticks) + TOC-leak guard
        supp_bullets = (
            "# Supplementary Information\n\n"
            "## Contents\n\n"
            "- Supplementary Note 99: TOC-only entry must never register\n"
            "- Supplementary Table 99: TOC-only table must never register\n\n"
            "## Supplementary Note 1: Study overview\n\nDetails.\n\n"
            "## Supplementary Tables Index (`Supplementary Tables 1–23`)\n\n"
            "All tables are archived externally:\n"
            "- **`Supplementary Table 1`** (`Table_1`, 23 rows): Master index mapping Supplementary Notes 1–16 and Supplementary Note 88.\n"
            "- **`Supplementary Tables 2–4`** (`Table_2`–`Table_4`, 1,400 rows): Discovery audits.\n"
            "- **`Supplementary Tables 5–23`** (`Table_5`–`Table_23`): Remaining audits.\n"
        )
        defs_b = ci._extract_defined_supp_targets(supp_bullets)
        for n in range(1, 24):
            self.assertIn(f"Supplementary Table {n}", defs_b)
        self.assertNotIn("Supplementary Table 24", defs_b)
        self.assertNotIn("Supplementary Table 99", defs_b)
        self.assertNotIn("Supplementary Note 99", defs_b)
        self.assertNotIn("Supplementary Note 88", defs_b)
        missing = ci.find_missing_supp_targets(
            {"Supplementary Table 1", "Supplementary Table 23", "Supplementary Table 24", "Supplementary Note 1", "Supplementary Note 99"},
            supp_bullets,
        )
        self.assertEqual(missing, ["Supplementary Note 99", "Supplementary Table 24"])

        # 2. GFM-table Supplementary Table Descriptions col-1 parsing
        supp_tbl = (
            "# SI\n\n## Supplementary Table Descriptions\n\n"
            "| Table | Description |\n|---|---|\n"
            "| **Supplementary Table 1** | Cohorts |\n"
            "| `Supplementary Tables 2–3` | Controls |\n"
            "| Supplementary Note 77 | Ignored non-table row |\n"
        )
        defs_t = ci._extract_defined_supp_targets(supp_tbl)
        self.assertEqual(defs_t, {"Supplementary Table 1", "Supplementary Table 2", "Supplementary Table 3"})

        # 3. Heading-range fallback when no itemized bullets/rows exist
        supp_fb = (
            "# SI\n\n## Supporting Tables Overview (Supplementary Tables 1–5)\n\n"
            "All five tables are provided in the companion Excel workbook.\n"
        )
        defs_fb = ci._extract_defined_supp_targets(supp_fb)
        self.assertEqual(defs_fb, {f"Supplementary Table {i}" for i in range(1, 6)})

    def test_p1_7_unified_paragraph_indexing_and_indivisible_inline_figure(self) -> None:
        import manifest_ops as mo
        import split_manuscript as sm
        import transfer_ledger as tl

        sec_body = (
            "### Unified indexing section\n\n"
            "Opening prose paragraph introduces metric 84.2% (Fig. 1a).\n\n"
            "- Bullet point one reports 71.5%.\n"
            "- Bullet point two reports 68.3%.\n\n"
            "![Figure 1](../figures/Fig1.png)\n\n"
            "**Figure 1 | Inline caption title.** Panel a details 84.2%.\n\n"
            "| Metric | Value |\n|---|---:|\n| AUROC | 0.84 |\n\n"
            "*Abbreviations: AUROC, area under ROC curve.*\n\n"
            "Closing prose paragraph confirms replication at 91.0%.\n"
        )
        # 1. Exact parity between split_manuscript and transfer_ledger (3 prose paragraphs; table footnote skipped!)
        sm_paras = sm._extract_prose_paragraphs(sec_body)
        tl_paras = tl._parse_body_paragraphs(sec_body)
        self.assertEqual(len(sm_paras), 3, msg=f"split_manuscript paras: {sm_paras!r}")
        self.assertEqual(len(tl_paras), 3, msg=f"transfer_ledger paras: {tl_paras!r}")
        self.assertIn("Opening prose paragraph", sm_paras[0])
        self.assertIn("Opening prose paragraph", tl_paras[0][2])
        self.assertIn("Bullet point one", sm_paras[1])
        self.assertIn("Bullet point two", sm_paras[1])
        self.assertIn("Bullet point one", tl_paras[1][2])
        self.assertIn("Bullet point two", tl_paras[1][2])
        self.assertIn("Closing prose paragraph", sm_paras[2])
        self.assertIn("Closing prose paragraph", tl_paras[2][2])

        # 2. Exact 3-way parity on prose + 2-bullet list + inline ![Figure 1] + **Figure 1 | ...** + closing prose
        sec_fig_only = (
            "### Inline figure section\n\n"
            "Opening prose paragraph introduces metric 84.2% (Fig. 1a).\n\n"
            "- Bullet point one reports 71.5%.\n"
            "- Bullet point two reports 68.3%.\n\n"
            "![Figure 1](../figures/Fig1.png)\n\n"
            "**Figure 1 | Inline caption title.** Panel a details 84.2%.\n\n"
            "Closing prose paragraph confirms replication at 91.0%.\n"
        )
        self.assertEqual(len(sm._extract_prose_paragraphs(sec_fig_only)), 3)
        self.assertEqual(len(tl._parse_body_paragraphs(sec_fig_only)), 3)
        _, _, _, _, _, mo_blocks = mo._split_heading_and_blocks(sec_fig_only)
        self.assertEqual(len(mo_blocks), 3, msg=f"manifest_ops blocks drifted: {mo_blocks!r}")

        # 3. End-to-end split-section NEVER separates ![Figure 1] from **Figure 1 | ...**
        draft_p = self.tmp / "p17_draft.md"
        draft_p.write_text(f"# Study\n\n## Results\n\n{sec_fig_only}", encoding="utf-8")
        for split_after in ("1", "2"):
            run_d = self.tmp / f"p17_run_{split_after}"
            self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(draft_p), "--out", str(run_d))
            self.run_ok(
                PA_SCRIPTS / "manifest_ops.py", "split-section",
                "--run-dir", str(run_d), "--id", "results_01", "--new-id", "results_02",
                "--heading", "Split tail", "--after-paragraph", split_after,
            )
            r1 = self.section_path(run_d, "results_01").read_text(encoding="utf-8")
            r2 = self.section_path(run_d, "results_02").read_text(encoding="utf-8")
            # Whichever half owns ![Figure 1] MUST also own **Figure 1 | Inline caption title.**!
            self.assertEqual("![Figure 1]" in r1, "**Figure 1 |" in r1)
            self.assertEqual("![Figure 1]" in r2, "**Figure 1 |" in r2)
            if split_after == "2":
                self.assertIn("![Figure 1]", r1)
                self.assertIn("**Figure 1 |", r1)
                self.assertIn("Closing prose paragraph", r2)
                self.assertNotIn("Closing prose paragraph", r1)

    def test_p1_8_extended_data_legends_and_cap_agnostic_keys(self) -> None:
        # 1. Standalone Extended Data legend files under --section-check --max-legend-words 250
        ed_240 = self.tmp / "07_legend_ed_03_240.md"
        ed_280 = self.tmp / "07_legend_ed_03_280.md"
        ed_240.write_text(
            "![Extended Data Figure 3](../figures/ED_Fig3.png)\n\n"
            + self._make_legend("**Extended Data Fig. 3 | Near-indel bias.**", 240),
            encoding="utf-8",
        )
        ed_280.write_text(
            "![Extended Data Figure 3](../figures/ED_Fig3.png)\n\n"
            + self._make_legend("**Extended Data Fig. 3 | Near-indel bias.**", 280),
            encoding="utf-8",
        )
        # Default --section-check enforces Hard Invariants ONLY (cap-25 crowded soft-warn suppressed)
        rep_240 = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--section-check", "--max-legend-words", "250", "--json",
            "--new", str(ed_240),
        )
        self.assertEqual(rep_240["verdict"], "PASS")
        self.assertEqual(rep_240["warnings"], [])
        self.assertIsNone(rep_240["style_diagnostics"])
        ed_l240 = rep_240["hygiene"]["extended_data_figure_legends"]
        self.assertEqual(ed_l240["hard_cap"], 250)
        self.assertEqual(ed_l240["soft_warn_threshold"], 225)
        self.assertEqual(ed_l240["max_legend_words"], 250)
        self.assertEqual(ed_l240["soft_warn_words"], 225)
        self.assertEqual(len(ed_l240["crowded"]), 1)
        self.assertEqual(ed_l240["over_cap"], [])

        # Opting in via --include-style-diagnostics surfaces ED legend crowded soft-warn
        rep_240_st = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--section-check", "--include-style-diagnostics",
            "--max-legend-words", "250", "--json", "--new", str(ed_240),
        )
        self.assertEqual(rep_240_st["verdict"], "PASS_WITH_WARNINGS")
        self.assertIsNotNone(rep_240_st["style_diagnostics"])
        self.assertEqual(len(rep_240_st["style_diagnostics"]["legend_soft_warnings"]["ed"]), 1)
        self.assertTrue(any("Extended Data figure legend(s) crowded (226–250w" in w for w in rep_240_st["warnings"]))

        # Hard cap (>250w) STILL fails under default --section-check!
        r_280 = self.run_fail(
            PA_SCRIPTS / "check_integrity.py", "--section-check", "--max-legend-words", "250", "--json",
            "--new", str(ed_280),
            expect_in="Extended Data figure legend(s) exceed 250w hard cap",
        )
        rep_280 = json.loads(r_280.stdout)
        self.assertEqual(len(rep_280["hygiene"]["extended_data_figure_legends"]["over_cap"]), 1)

        # Explicit --max-ed-legend-words 300 overrides --max-legend-words 250 on standalone ED legend
        rep_ovr = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--section-check",
            "--max-legend-words", "250", "--max-ed-legend-words", "300", "--json",
            "--new", str(ed_280),
        )
        self.assertEqual(rep_ovr["verdict"], "PASS")
        self.assertEqual(rep_ovr["warnings"], [])
        self.assertIsNone(rep_ovr["style_diagnostics"])
        self.assertEqual(rep_ovr["hygiene"]["extended_data_figure_legends"]["hard_cap"], 300)
        self.assertEqual(rep_ovr["hygiene"]["extended_data_figure_legends"]["soft_warn_threshold"], 275)
        self.assertEqual(len(rep_ovr["hygiene"]["extended_data_figure_legends"]["crowded"]), 1)

        rep_ovr_st = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--section-check", "--include-style-diagnostics",
            "--max-legend-words", "250", "--max-ed-legend-words", "300", "--json",
            "--new", str(ed_280),
        )
        self.assertEqual(rep_ovr_st["verdict"], "PASS_WITH_WARNINGS")
        self.assertEqual(len(rep_ovr_st["style_diagnostics"]["legend_soft_warnings"]["ed"]), 1)

        # 2. Full manuscript reports Main vs ED legends separately
        full_ms = self.tmp / "p18_full.md"
        full_ms.write_text(
            "# Study\n\n## Results\n\nSee Fig. 1 and Extended Data Fig. 1.\n\n"
            "## Figure Legends\n\n"
            + self._make_legend("**Fig. 1 | Main title.**", 240) + "\n"
            "## Extended Data Figure Legends\n\n"
            + self._make_legend("**Extended Data Fig. 1 | ED title.**", 280),
            encoding="utf-8",
        )
        rep_full_def = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--preflight", "--max-legend-words", "250", "--json",
            "--new", str(full_ms),
        )
        self.assertEqual(rep_full_def["verdict"], "PASS_WITH_WARNINGS")
        self.assertEqual(len(rep_full_def["hygiene"]["main_figure_legends"]["crowded"]), 1)
        self.assertEqual(len(rep_full_def["hygiene"]["extended_data_figure_legends"]["legends"]), 1)
        self.assertEqual(rep_full_def["hygiene"]["extended_data_figure_legends"]["hard_cap"], 0)
        self.assertEqual(rep_full_def["hygiene"]["extended_data_figure_legends"]["over_cap"], [])

        rep_full_cap = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--preflight",
            "--max-legend-words", "250", "--max-ed-legend-words", "250", "--json",
            "--new", str(full_ms),
        )
        self.assertEqual(rep_full_cap["verdict"], "FAIL")
        self.assertEqual(len(rep_full_cap["hygiene"]["extended_data_figure_legends"]["over_cap"]), 1)

    def test_p2_9_and_p1_10_companions_inline_lock_ic_arrays_and_cross_doc_audit(self) -> None:
        import assemble_manuscript as am

        # 1. assemble_manuscript.py: unique case-insensitive glob fallback + locked inline Results figure guard
        comp_dir = self.tmp / "p29_comp"
        comp_dir.mkdir()
        draft_p = comp_dir / "ms_v20.md"
        cover_p = comp_dir / "cover_letter_nm_v20.md"
        figspec_p = comp_dir / "figure_spec_nm_v20.md"
        draft_p.write_text(
            "# Original Study Title\n\n"
            "## Results\n\n"
            "### First analysis\n\n"
            "Findings for Fig. 1.\n\n"
            "![Figure 1](Fig1.png)\n\n"
            "**Figure 1 | Original locked inline title.** Panel a.\n\n"
            "### Second analysis\n\n"
            "Findings for Fig. 2.\n\n"
            "![Figure 2](Fig2.png)\n\n"
            "**Figure 2 | Original unlocked inline title.** Panel a.\n",
            encoding="utf-8",
        )
        cover_p.write_text(
            "Dear Editors,\n\nWe submit Original Study Title featuring Fig. 1 and Fig. 2.\n",
            encoding="utf-8",
        )
        figspec_p.write_text(
            "# Figure Spec for Original Study Title\n\n"
            "## Figure 1 | Original locked inline title\nDetails.\n\n"
            "## Figure 2 | Original unlocked inline title\nDetails.\n",
            encoding="utf-8",
        )
        run_d = self.tmp / "p29_run"
        self.run_ok(PA_SCRIPTS / "split_manuscript.py", "--draft", str(draft_p), "--out", str(run_d))
        # Lock results_01 (which hosts inline Figure 1), keep results_02 unlocked, edit H1 + Fig 2 title
        self.run_ok(PA_SCRIPTS / "manifest_ops.py", "set-editable", "--run-dir", str(run_d), "--id", "results_01", "--editable", "false")
        fm_p = self.section_path(run_d, "frontmatter")
        fm_p.write_text(fm_p.read_text(encoding="utf-8").replace("Original Study Title", "Updated Study Title"), encoding="utf-8")
        r2_p = self.section_path(run_d, "results_02")
        r2_p.write_text(r2_p.read_text(encoding="utf-8").replace("Original unlocked inline title", "Updated unlocked inline title"), encoding="utf-8")

        # Verify _find_companion_file resolves unique globs and rejects ambiguous duplicates
        self.assertEqual(am._find_companion_file(comp_dir, "COVER_LETTER.md", "cover_letter"), cover_p.resolve())
        self.assertEqual(am._find_companion_file(comp_dir, "FIGURE_SPEC.md", "figure_spec"), figspec_p.resolve())
        ambig_dir = self.tmp / "p29_ambig"
        ambig_dir.mkdir()
        (ambig_dir / "cover_letter_v1.md").write_text("v1", encoding="utf-8")
        (ambig_dir / "cover_letter_v2.md").write_text("v2", encoding="utf-8")
        self.assertIsNone(am._find_companion_file(ambig_dir, "COVER_LETTER.md", "cover_letter"))

        # Assemble + check companion sync report + apply --sync-companion-titles
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d))
        # Also verify locked results_01 inline Figure 1 is excluded if forged in assembled draft
        m_p29 = self.load_manifest(run_d)
        draft_src_p29 = next(s for s in m_p29["sources"] if s.get("kind") == "draft")
        asm_p = run_d / draft_src_p29["assembled_file"]
        asm_orig = asm_p.read_text(encoding="utf-8")
        asm_p.write_text(asm_orig.replace("Original locked inline title", "Forged locked inline title"), encoding="utf-8")
        h1_chg, fig_chgs = am._collect_unlocked_title_changes(run_d, m_p29)
        self.assertEqual(h1_chg, ("Original Study Title", "Updated Study Title"))
        self.assertNotIn("Fig. 1", fig_chgs)
        self.assertEqual(fig_chgs.get("Fig. 2"), ("Original unlocked inline title", "Updated unlocked inline title"))
        asm_p.write_text(asm_orig, encoding="utf-8")

        self.run_ok(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_d),
            "--apply", "--sync-companion-titles",
        )
        self.assertIn("Updated Study Title", cover_p.read_text(encoding="utf-8"))
        self.assertIn("Updated Study Title", figspec_p.read_text(encoding="utf-8"))
        self.assertIn("Updated unlocked inline title", figspec_p.read_text(encoding="utf-8"))
        self.assertIn("Original locked inline title", figspec_p.read_text(encoding="utf-8"))

        # 2. audit_numbers.py: IC resolutions with `old: null` (IC-3) and list-valued `old`/`new` (IC-4)
        reg_p = self.tmp / "p29_reg.json"
        reg_p.write_text(
            json.dumps({
                "treg_enrich": {"pls_pels": 3.8, "pls_only": 6.5},
                "blind_pruning_seeds": {"min": 1, "max": 59},
                "multi_fix": [0.82, 0.83],
            }),
            encoding="utf-8",
        )
        ic_old = self.tmp / "p29_ic_old.md"
        ic_new = self.tmp / "p29_ic_new.md"
        ic_new_drop = self.tmp / "p29_ic_new_drop.md"
        ic_old.write_text(
            "# T\n\n## Results\n\n"
            "PLS enrichment was 6.5-fold. Blind pruning succeeded in 22/100 seeds. Legacy scores 0.81 and 0.80.\n",
            encoding="utf-8",
        )
        ic_new.write_text(
            "# T\n\n## Results\n\n"
            "PLS+pELS enrichment was 3.8-fold (PLS alone 6.5-fold). Blind pruning succeeded in 1–59/100 seeds. Updated scores 0.82 and 0.83.\n",
            encoding="utf-8",
        )
        ic_new_drop.write_text(
            "# T\n\n## Results\n\n"
            "PLS+pELS enrichment was 3.8-fold (PLS alone 6.5-fold). Blind pruning succeeded in 1/100 seeds. Updated scores 0.82 and 0.83.\n",
            encoding="utf-8",
        )
        ic_json = self.tmp / "p29_ic.json"
        ic_json.write_text(
            json.dumps([
                {"id": "IC-3", "old": None, "new": "3.8-fold", "registry_key": "treg_enrich/pls_pels"},
                {"id": "IC-4", "old": "22", "new": ["1", "59"], "registry_key": "blind_pruning_seeds"},
                {"id": "IC-5", "old": ["0.81", "0.80"], "new": ["0.82", "0.83"], "registry_key": "multi_fix"},
            ]),
            encoding="utf-8",
        )
        # Passes --strict-architect AND --strict-no-add when verified against --numbers-registry
        self.run_ok(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect",
            "--old", str(ic_old), "--new", str(ic_new),
            "--ic-resolutions", str(ic_json), "--numbers-registry", str(reg_p),
        )
        self.run_ok(
            PA_SCRIPTS / "audit_numbers.py", "--strict-no-add",
            "--old", str(ic_old), "--new", str(ic_new),
            "--ic-resolutions", str(ic_json), "--numbers-registry", str(reg_p),
        )
        # Fails strict if `old: null` is passed WITHOUT --numbers-registry (fail-closed!)
        self.run_fail(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect",
            "--old", str(ic_old), "--new", str(ic_new),
            "--ic-resolutions", str(ic_json),
            expect_in="requires --numbers-registry",
        )
        # Fails strict if 1-to-many replacement silently drops one target (`59` absent -> `22` stays unaccounted!)
        self.run_fail(
            PA_SCRIPTS / "audit_numbers.py", "--strict-architect",
            "--old", str(ic_old), "--new", str(ic_new_drop),
            "--ic-resolutions", str(ic_json), "--numbers-registry", str(reg_p),
            expect_in="22",
        )

        # 3. audit_numbers.py --cross-doc-audit (opt-in non-blocking pre-flight [CROSS-DOC-IC] advisories)
        cd_draft = self.tmp / "p29_cd_draft.md"
        cd_supp = self.tmp / "p29_cd_supp.md"
        cd_reg = self.tmp / "p29_cd_reg.json"
        cd_draft.write_text(
            "# Study\n\n## Results\n\n"
            "In TenK10K naive B cells, fixed baseline shift reached -0.096 AUROC. "
            "A TCGA forced-sign high-LD control recovered 0.936 AUROC. "
            "AlphaGenome DNase reached 0.723 AUROC, while stock CLI retained 0.151% of pairs.\n",
            encoding="utf-8",
        )
        cd_supp.write_text(
            "# SI\n\n## Supplementary Note 5\n\n"
            "In TenK10K naive B cells, fixed baseline shift reached +0.0759 AUROC.\n\n"
            "## Supplementary Note 6\n\n"
            "A TCGA forced-sign high-LD control recovered 0.9301 AUROC. "
            "AlphaGenome DNase reached 0.7232 AUROC.\n",
            encoding="utf-8",
        )
        cd_reg.write_text(json.dumps({"tcga_forced_sign": 0.9301, "cli_retained_pct": 0.151}), encoding="utf-8")

        cd_rep = self.run_json(
            PA_SCRIPTS / "audit_numbers.py", "--cross-doc-audit", "--json",
            "--new", str(cd_draft), "--supp", str(cd_supp),
        )
        self.assertEqual(cd_rep["mode"], "cross_doc_audit")
        self.assertTrue(
            any(x["draft_token"] == "-0.096" and x["supp_token"] == "0.0759" for x in cd_rep["sign_flips"]),
            msg=f"Missing sign-flip candidate in {cd_rep['sign_flips']}",
        )
        self.assertTrue(
            any(x["draft_token"] == "0.936" and x["supp_token"] == "0.9301" for x in cd_rep["near_miss_decimals"]),
            msg=f"Missing near-miss decimal in {cd_rep['near_miss_decimals']}",
        )
        # Valid rounding (`0.723` vs `0.7232`) must NOT be flagged!
        self.assertFalse(any(x["draft_token"] == "0.723" for x in cd_rep["near_miss_decimals"]))
        self.assertTrue(any(x["token"] == "0.151%" for x in cd_rep["draft_only_stats"]))

        # With --numbers-registry, 0.151% matches registry and is cleared from draft_only_stats; text mode emits [CROSS-DOC-IC]
        cd_rep_reg = self.run_json(
            PA_SCRIPTS / "audit_numbers.py", "--cross-doc-audit", "--json",
            "--new", str(cd_draft), "--supp", str(cd_supp), "--numbers-registry", str(cd_reg),
        )
        self.assertFalse(any(x["token"] == "0.151%" for x in cd_rep_reg["draft_only_stats"]))
        cd_txt = self.run_ok(
            PA_SCRIPTS / "audit_numbers.py", "--cross-doc-audit",
            "--new", str(cd_draft), "--supp", str(cd_supp), "--numbers-registry", str(cd_reg),
        )
        self.assertIn("[CROSS-DOC-IC]", cd_txt.stdout)


class TestV20SurgicalAndHardInvariants(_BasePaperArchitectTest):
    # v2.0 Pillar 1: HARD_INVARIANTS vs STYLE_DIAGNOSTICS, word caps, schema_version=2 & standalone isolation
    def test_v20_p1_hard_invariants_style_diagnostics_word_caps_and_isolation(self) -> None:
        gt60 = " ".join(f"word{i}" for i in range(1, 65)) + "."
        clean_old = self.tmp / "p1_clean_old.md"
        soft_heavy = self.tmp / "p1_soft_heavy.md"
        clean_old.write_text(
            "# Synthetic Study\n\n"
            "## Abstract\n\n"
            "Phage receptor structure predicts host range across diverse microbial hosts [1].\n\n"
            "## Introduction\n\n"
            "Host prediction from genomic sequences remains challenging across clades [1].\n\n"
            "## Results\n\n"
            "Structural embeddings improved family classification accuracy across tested cohorts [1].\n\n"
            "## Discussion\n\n"
            "These results clarify structural determinants of phage host range [1].\n\n"
            "## Methods\n\n"
            "We evaluated embeddings across curated genomes using standard cross-validation [1].\n\n"
            "## Main Figure Legends\n\n"
            + self._make_legend("**Fig. 1 | Clean overview.**", 240)
            + "\n## References\n\n"
            "1. Alpha, A. Study. Nature 600, 1-10 (2024).\n",
            encoding="utf-8",
        )
        soft_heavy.write_text(
            "# Synthetic Study\n\n"
            "## Abstract\n\n"
            "Phage receptor structure predicts host range across diverse microbial hosts [1].\n\n"
            "## Introduction\n\n"
            "We delve into pivotal dynamics—with spaced – en dashes and ZQX signals [1]. "
            "Rare Test Metric (RTM) was noted once.\n\n"
            "## Results\n\n"
            "Short claim one. Short claim two. Short claim three. Short claim four. "
            "Scores reached 84.2% (n = 120, P = 1.2e-4) and 83.1% (n = 110, P = 2.3e-5) and 81.9% (n = 95, P = 3.4e-6) with (cohort A) and (cohort B) [1]. "
            f"{gt60}\n\n"
            "## Discussion\n\n"
            "These results clarify structural determinants of phage host range [1].\n\n"
            "## Methods\n\n"
            "We evaluated embeddings across curated genomes using standard cross-validation [1].\n\n"
            "## Main Figure Legends\n\n"
            + self._make_legend("**Fig. 1 | Crowded overview.**", 285)
            + "\n## References\n\n"
            "1. Alpha, A. Study. Nature 600, 1-10 (2024).\n",
            encoding="utf-8",
        )

        # 1. --section-check defaults to Hard Invariants ONLY; --include-style-diagnostics opts in (never FAIL)
        sc_def = self.run_json(PA_SCRIPTS / "check_integrity.py", "--section-check", "--json", "--new", str(soft_heavy))
        self.assertEqual(sc_def["schema_version"], 2)
        self.assertEqual(sc_def["mode"], "section_check")
        self.assertFalse(sc_def["include_style_diagnostics"])
        self.assertEqual(sc_def["verdict"], "PASS")
        self.assertEqual(sc_def["blockers"], [])
        self.assertEqual(sc_def["warnings"], [])
        self.assertIsNone(sc_def["style_diagnostics"])
        self.assertIsNone(sc_def["preflight_recommendations"])
        self.assertEqual(sc_def["hard_invariants"]["verdict"], "PASS")

        sc_def_txt = self.run_ok(PA_SCRIPTS / "check_integrity.py", "--section-check", "--new", str(soft_heavy))
        self.assertIn("=== HARD INVARIANTS ===", sc_def_txt.stdout)
        for soft_tok in ("STYLE DIAGNOSTICS", "nums/sent", "Cadence:", "AI tells", "crowded (276–300w"):
            self.assertNotIn(soft_tok, sc_def_txt.stdout)

        sc_st = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--section-check", "--include-style-diagnostics", "--json", "--new", str(soft_heavy),
        )
        self.assertTrue(sc_st["include_style_diagnostics"])
        self.assertEqual(sc_st["verdict"], "PASS_WITH_WARNINGS")
        self.assertEqual(sc_st["blockers"], [])
        self.assertEqual(sc_st["hard_invariants"]["verdict"], "PASS")
        self.assertEqual(sc_st["hard_invariants"]["blockers"], [])
        self.assertEqual(sc_st["hard_invariants"]["warnings"], [])
        sd = sc_st["style_diagnostics"]
        self.assertIsNotNone(sd)
        self.assertEqual(len(sd["legend_soft_warnings"]["main"]), 1)
        self.assertEqual(len(sd["cadence"]["body_sentences_gt_60w"]), 1)
        self.assertGreaterEqual(sd["cadence"]["choppy_le18_triplets"], 1)
        self.assertGreaterEqual(sd["density"]["sents_3plus_pvals"], 1)
        self.assertGreaterEqual(sd["em_dashes"]["body_new"], 1)
        self.assertGreaterEqual(sd["spaced_en_dashes"]["body"], 1)
        self.assertTrue(sd["ai_tell_hits"])
        self.assertTrue(sd["advisories"])

        # 2. --preflight (default includes style diagnostics) vs --preflight --hard-only
        pf_def = self.run_json(PA_SCRIPTS / "check_integrity.py", "--preflight", "--json", "--new", str(soft_heavy))
        self.assertEqual(pf_def["schema_version"], 2)
        self.assertTrue(pf_def["include_style_diagnostics"])
        self.assertEqual(pf_def["verdict"], "PASS_WITH_WARNINGS")
        self.assertEqual(pf_def["blockers"], [])
        self.assertEqual(pf_def["hard_invariants"]["verdict"], "PASS")
        self.assertIsNotNone(pf_def["style_diagnostics"])
        self.assertTrue(pf_def["style_diagnostics"]["one_off_acronyms"])
        self.assertTrue(pf_def["style_diagnostics"]["undefined_acronyms"])
        pf_txt = self.run_ok(PA_SCRIPTS / "check_integrity.py", "--preflight", "--new", str(soft_heavy))
        self.assertIn("=== HARD INVARIANTS ===", pf_txt.stdout)
        self.assertIn("=== STYLE DIAGNOSTICS (HUMAN-ONLY; NON-BLOCKING) ===", pf_txt.stdout)

        pf_hard = self.run_json(PA_SCRIPTS / "check_integrity.py", "--preflight", "--hard-only", "--json", "--new", str(soft_heavy))
        self.assertFalse(pf_hard["include_style_diagnostics"])
        self.assertEqual(pf_hard["verdict"], "PASS")
        self.assertEqual(pf_hard["warnings"], [])
        self.assertIsNone(pf_hard["style_diagnostics"])
        self.assertIsNone(pf_hard["preflight_recommendations"])
        pf_hard_txt = self.run_ok(PA_SCRIPTS / "check_integrity.py", "--preflight", "--hard-only", "--new", str(soft_heavy))
        self.assertNotIn("STYLE DIAGNOSTICS", pf_hard_txt.stdout)

        # 3. --old/--new audit: newly added soft style diagnostics NEVER escalate to BLOCKER/FAIL; --hard-only strips them
        aud_def = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--old", str(clean_old), "--new", str(soft_heavy), "--json",
        )
        self.assertEqual(aud_def["schema_version"], 2)
        self.assertEqual(aud_def["mode"], "audit")
        self.assertTrue(aud_def["include_style_diagnostics"])
        self.assertEqual(aud_def["verdict"], "PASS_WITH_WARNINGS")
        self.assertEqual(aud_def["blockers"], [])
        self.assertEqual(aud_def["hard_invariants"]["verdict"], "PASS")
        self.assertIsNotNone(aud_def["style_diagnostics"])

        aud_hard = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--hard-only", "--old", str(clean_old), "--new", str(soft_heavy), "--json",
        )
        self.assertFalse(aud_hard["include_style_diagnostics"])
        self.assertEqual(aud_hard["verdict"], "PASS")
        self.assertEqual(aud_hard["warnings"], [])
        self.assertIsNone(aud_hard["style_diagnostics"])

        # 4. Mutual exclusion (--hard-only + --include-style-diagnostics) & negative cap validation
        self.run_fail(
            PA_SCRIPTS / "check_integrity.py", "--hard-only", "--include-style-diagnostics",
            "--section-check", "--new", str(clean_old),
            expect_rc=2, expect_in="mutually exclusive",
        )
        self.run_fail(
            PA_SCRIPTS / "check_integrity.py", "--preflight", "--max-main-words", "-1", "--new", str(clean_old),
            expect_rc=2, expect_in="--max-main-words must be >= 0",
        )
        self.run_fail(
            PA_SCRIPTS / "check_integrity.py", "--preflight", "--max-abstract-words", "-5", "--new", str(clean_old),
            expect_rc=2, expect_in="--max-abstract-words must be >= 0",
        )

        # 5. --max-main-words & --max-abstract-words incl. Nature unheaded Intro (¶2..N) & audit newly-exceeded vs preexisting
        def _words_sentence(prefix: str, n_words: int) -> str:
            return " ".join(f"{prefix}{i}" for i in range(1, n_words + 1)) + "."

        nat_base = self.tmp / "p1_nature_base.md"
        nat_over = self.tmp / "p1_nature_over.md"
        nat_shrink = self.tmp / "p1_nature_shrink.md"
        nat_grow = self.tmp / "p1_nature_grow.md"

        def _make_nature_doc(abs_w: int, intro2_w: int, res_w: int, disc_w: int, meth_w: int = 300) -> str:
            return (
                "# Nature Style Study\n\n"
                "## Abstract\n\n"
                f"{_words_sentence('abs', abs_w)}\n\n"
                f"{_words_sentence('introA', intro2_w // 2)}\n\n"
                f"{_words_sentence('introB', intro2_w - intro2_w // 2)}\n\n"
                "## Results\n\n"
                f"{_words_sentence('res', res_w)}\n\n"
                "## Discussion\n\n"
                f"{_words_sentence('disc', disc_w)}\n\n"
                "## Methods\n\n"
                f"{_words_sentence('meth', meth_w)}\n"
            )

        # Abstract=20w, unheaded Intro=40w, Results=30w, Discussion=20w => main_body=90w (Methods 300w excluded!)
        nat_base.write_text(_make_nature_doc(20, 40, 30, 20, 300), encoding="utf-8")
        # Over caps: Abstract=35w (>30), main_body=120w (>100)
        nat_over.write_text(_make_nature_doc(35, 50, 45, 25, 300), encoding="utf-8")
        # Shrunk while still over: Abstract=32w (>30, <35), main_body=110w (>100, <120)
        nat_shrink.write_text(_make_nature_doc(32, 46, 42, 22, 300), encoding="utf-8")
        # Grew while already over: Abstract=38w (>35), main_body=130w (>120)
        nat_grow.write_text(_make_nature_doc(38, 55, 50, 25, 300), encoding="utf-8")

        j_nb = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--preflight", "--hard-only",
            "--max-main-words", "100", "--max-abstract-words", "30", "--json", "--new", str(nat_base),
        )
        self.assertEqual(j_nb["verdict"], "PASS")
        self.assertTrue(j_nb["word_caps"]["main_body"]["has_unheaded_intro"])
        self.assertTrue(j_nb["word_caps"]["abstract"]["has_unheaded_intro"])
        self.assertEqual(j_nb["word_caps"]["abstract"]["words"], 20)
        self.assertEqual(j_nb["word_caps"]["abstract"]["ws_words"], 20)
        self.assertEqual(j_nb["word_caps"]["main_body"]["words"], 90)
        self.assertEqual(j_nb["word_caps"]["main_body"]["ws_words"], 90)

        # Preflight reports FAIL verdict (exit 0) and --section-check exits 1 when over caps
        j_pf_over = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--preflight",
            "--max-main-words", "100", "--max-abstract-words", "30", "--json", "--new", str(nat_over),
        )
        self.assertEqual(j_pf_over["verdict"], "FAIL")
        self.assertTrue(j_pf_over["word_caps"]["main_body"]["over_cap"])
        self.assertTrue(j_pf_over["word_caps"]["abstract"]["over_cap"])
        self.assertEqual(len(j_pf_over["hard_invariants"]["blockers"]), 2)

        self.run_fail(
            PA_SCRIPTS / "check_integrity.py", "--section-check",
            "--max-main-words", "100", "--max-abstract-words", "30", "--new", str(nat_over),
            expect_in="--max-main-words 100w hard cap",
        )

        # Audit mode: newly exceeded -> FAIL (exit 1)
        r_new_over = self.run_fail(
            PA_SCRIPTS / "check_integrity.py", "--old", str(nat_base), "--new", str(nat_over),
            "--max-main-words", "100", "--max-abstract-words", "30", "--json",
        )
        j_new_over = json.loads(r_new_over.stdout)
        self.assertEqual(j_new_over["verdict"], "FAIL")
        self.assertTrue(j_new_over["word_caps"]["main_body"]["new_over_cap"])
        self.assertTrue(j_new_over["word_caps"]["abstract"]["new_over_cap"])
        self.assertEqual(len(j_new_over["blockers"]), 2)

        # Audit mode: pre-existing unchanged OR shrunk while still over -> non-blocking preexisting (exit 0)
        j_pre_same = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--old", str(nat_over), "--new", str(nat_over),
            "--max-main-words", "100", "--max-abstract-words", "30", "--json",
        )
        self.assertEqual(j_pre_same["verdict"], "PASS_WITH_WARNINGS")
        self.assertEqual(j_pre_same["blockers"], [])
        self.assertFalse(j_pre_same["word_caps"]["main_body"]["new_over_cap"])
        self.assertEqual(len(j_pre_same["preexisting"]), 2)

        j_pre_shrunk = self.run_json(
            PA_SCRIPTS / "check_integrity.py", "--old", str(nat_over), "--new", str(nat_shrink),
            "--max-main-words", "100", "--max-abstract-words", "30", "--json",
        )
        self.assertEqual(j_pre_shrunk["verdict"], "PASS_WITH_WARNINGS")
        self.assertEqual(j_pre_shrunk["blockers"], [])
        self.assertEqual(len(j_pre_shrunk["preexisting"]), 2)

        # Audit mode: pre-existing GREW while over -> FAIL (exit 1)
        r_pre_grow = self.run_fail(
            PA_SCRIPTS / "check_integrity.py", "--old", str(nat_over), "--new", str(nat_grow),
            "--max-main-words", "100", "--max-abstract-words", "30", "--json",
        )
        j_pre_grow = json.loads(r_pre_grow.stdout)
        self.assertEqual(j_pre_grow["verdict"], "FAIL")
        self.assertTrue(j_pre_grow["word_caps"]["main_body"]["new_over_cap"])
        self.assertTrue(j_pre_grow["word_caps"]["abstract"]["new_over_cap"])

        # 6. Standalone 2-script isolation WITHOUT _pa_shared.py or defect_register.py
        iso2 = self.tmp / "v20_iso_verifiers"
        iso2.mkdir()
        for nm in ("audit_numbers.py", "check_integrity.py"):
            shutil.copy2(PA_SCRIPTS / nm, iso2 / nm)
        self.assertFalse((iso2 / "_pa_shared.py").exists())
        self.assertFalse((iso2 / "defect_register.py").exists())
        res_iso_ok = run_subproc(
            iso2 / "check_integrity.py", "--hard-only", "--max-main-words", "100",
            "--max-abstract-words", "30", "--json", "--old", str(nat_base), "--new", str(nat_base),
        )
        self.assertEqual(res_iso_ok.returncode, 0, msg=res_iso_ok.stderr)
        j_iso_ok = json.loads(res_iso_ok.stdout)
        self.assertEqual(j_iso_ok["schema_version"], 2)
        self.assertEqual(j_iso_ok["verdict"], "PASS")
        self.assertIsNone(j_iso_ok["style_diagnostics"])
        res_iso_fail = run_subproc(
            iso2 / "check_integrity.py", "--section-check", "--max-main-words", "100", "--new", str(nat_over),
        )
        self.assertEqual(res_iso_fail.returncode, 1)
        self.assertIn("--max-main-words 100w hard cap", res_iso_fail.stdout)

    # v2.0 Pillar 2A: defect_register.py all 6 subcommands, scope lock, paragraph split & renumber normalization
    def test_v20_p2a_defect_register_all_subcommands_and_scope_lock(self) -> None:
        paths = self._write_synthetic_bundle()
        # Add a second paragraph under Discussion so we can test repeatable --paragraph-index cleanly
        draft_txt = paths["draft"].read_text(encoding="utf-8").replace(
            "## Discussion\n\nOur results establish structural receptor modularity as a primary axis of phage host range [1, 6].",
            "## Discussion\n\n"
            "Our results establish structural receptor modularity as a primary axis of phage host range [1, 6].\n\n"
            "Comparative analysis across ecosystems highlights conserved receptor folds [2].",
        )
        paths["draft"].write_text(draft_txt, encoding="utf-8")

        run_dir = self.tmp / "p2a_surgical_run"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py", "--mode", "surgical",
            "--draft", str(paths["draft"]), "--supp", str(paths["supp"]), "--refs", str(paths["refs"]),
            "--out", str(run_dir),
        )

        # 1. init: fails without --overwrite when already initialized; succeeds with --overwrite
        self.run_fail(PA_SCRIPTS / "defect_register.py", "init", "--run-dir", str(run_dir), expect_in="already exists")
        self.run_ok(PA_SCRIPTS / "defect_register.py", "init", "--run-dir", str(run_dir), "--overwrite")

        # 2. add: fail-closed validation guards (zero-match anchor, invalid regex, bad para index, no scope, bad file)
        self.run_fail(
            PA_SCRIPTS / "defect_register.py", "add", "--run-dir", str(run_dir),
            "--severity", "MAJOR", "--category", "clarity", "--file", "draft",
            "--anchor-regex", "NONEXISTENT_ANCHOR_STRING_999",
            "--summary", "Missing anchor", "--proposed-fix", "Fix it",
            expect_in="matched 0 baseline blocks",
        )
        self.run_fail(
            PA_SCRIPTS / "defect_register.py", "add", "--run-dir", str(run_dir),
            "--severity", "MAJOR", "--category", "clarity", "--file", "draft",
            "--anchor-regex", "[unclosed",
            "--summary", "Bad regex", "--proposed-fix", "Fix it",
            expect_in="Invalid --anchor-regex",
        )
        self.run_fail(
            PA_SCRIPTS / "defect_register.py", "add", "--run-dir", str(run_dir),
            "--severity", "MINOR", "--category", "clarity", "--file", "draft",
            "--heading-scope", "Discussion", "--paragraph-index", "99",
            "--summary", "OOB para", "--proposed-fix", "Fix it",
            expect_in="out of range",
        )
        self.run_fail(
            PA_SCRIPTS / "defect_register.py", "add", "--run-dir", str(run_dir),
            "--severity", "MINOR", "--category", "clarity", "--file", "draft",
            "--summary", "Missing scope", "--proposed-fix", "Fix it",
            expect_in="At least one of",
        )

        # Valid add: anchor-regex, repeatable --paragraph-index, custom --id & --whole-file
        d1 = self.run_json(
            PA_SCRIPTS / "defect_register.py", "add", "--run-dir", str(run_dir),
            "--severity", "BLOCKER", "--category", "clarity", "--file", "draft",
            "--anchor-regex", r"protein language model \(PLM\) embeddings",
            "--summary", "Split overloaded Results paragraph", "--proposed-fix", "Split into 2 crisp paragraphs",
            "--owner", "surgical-editor", "--json",
        )
        self.assertEqual(d1["id"], "D-01")
        self.assertEqual(d1["status"], "proposed")

        d2 = self.run_json(
            PA_SCRIPTS / "defect_register.py", "add", "--run-dir", str(run_dir),
            "--severity", "MAJOR", "--category", "voice", "--file", "draft",
            "--heading-scope", "Discussion", "--paragraph-index", "1", "--paragraph-index", "2",
            "--summary", "Tighten both Discussion paragraphs", "--proposed-fix", "Clarify claims in ¶1 and ¶2",
            "--json",
        )
        self.assertEqual(d2["id"], "D-02")
        self.assertEqual(d2["paragraph_indices"], [1, 2])
        self.assertEqual(d2["paragraph_index"], 1)

        d3 = self.run_json(
            PA_SCRIPTS / "defect_register.py", "add", "--run-dir", str(run_dir),
            "--id", "D-05", "--severity", "MINOR", "--category", "other", "--file", "supp_01",
            "--whole-file", "--summary", "Optional supp cleanup", "--proposed-fix", "Skip if unnecessary",
            "--json",
        )
        self.assertEqual(d3["id"], "D-05")
        self.assertTrue(d3["whole_file"])

        # Duplicate --id rejected
        self.run_fail(
            PA_SCRIPTS / "defect_register.py", "add", "--run-dir", str(run_dir),
            "--id", "D-05", "--severity", "MINOR", "--category", "other", "--file", "draft",
            "--whole-file", "--summary", "Dup", "--proposed-fix", "Dup",
            expect_in="already exists",
        )

        # 3. decide: invalid transitions rejected; valid CSV, single, and ALL transitions accepted
        self.run_fail(
            PA_SCRIPTS / "defect_register.py", "decide", "--run-dir", str(run_dir),
            "--id", "D-01", "--status", "fixed",
            expect_in="invalid status transition",
        )
        self.run_ok(
            PA_SCRIPTS / "defect_register.py", "decide", "--run-dir", str(run_dir),
            "--id", "D-05", "--status", "rejected", "--agent", "coordinator", "--notes", "Not needed",
        )
        self.run_fail(
            PA_SCRIPTS / "defect_register.py", "decide", "--run-dir", str(run_dir),
            "--id", "D-05", "--status", "fixed",
            expect_in="invalid status transition",
        )
        self.run_fail(
            PA_SCRIPTS / "defect_register.py", "decide", "--run-dir", str(run_dir),
            "--id", "D-05", "--status", "verified",
            expect_in="invalid status transition",
        )
        # Approve remaining proposed defects via --id ALL
        self.run_ok(
            PA_SCRIPTS / "defect_register.py", "decide", "--run-dir", str(run_dir),
            "--id", "ALL", "--status", "approved", "--agent", "coordinator",
        )

        # 4. render: Markdown and JSON with status filtering
        ren_md = self.run_ok(PA_SCRIPTS / "defect_register.py", "render", "--run-dir", str(run_dir), "--status", "all")
        self.assertIn("`D-01`", ren_md.stdout)
        self.assertIn("`D-02`", ren_md.stdout)
        self.assertIn("`D-05`", ren_md.stdout)
        self.assertLess(ren_md.stdout.index("`D-01`"), ren_md.stdout.index("`D-02`"))
        ren_j = self.run_json(PA_SCRIPTS / "defect_register.py", "render", "--run-dir", str(run_dir), "--status", "approved", "--json")
        self.assertEqual([d["id"] for d in ren_j["defects"]], ["D-01", "D-02"])
        self.assertEqual(ren_j["counts"]["rejected"], 1)

        # 5. check-scope: catches unapproved edit, unapproved insert & 0-defect file change; allows approved paragraph split
        st_draft = run_dir / "staged" / "00_draft.md"
        st_supp = run_dir / "staged" / "01_SUPPLEMENTARY.md"
        st_refs = run_dir / "staged" / "99_REFERENCES.md"
        orig_draft_bytes = st_draft.read_bytes()
        orig_supp_bytes = st_supp.read_bytes()
        orig_refs_bytes = st_refs.read_bytes()

        sc_clean = self.run_json(PA_SCRIPTS / "defect_register.py", "check-scope", "--run-dir", str(run_dir), "--json")
        self.assertEqual(sc_clean["verdict"], "PASS")
        self.assertEqual(sc_clean["untouched_pct"], 100.0)
        self.assertEqual(sc_clean["violations"], [])

        # Unapproved edit to Introduction paragraph
        st_draft.write_text(
            orig_draft_bytes.decode("utf-8").replace(
                "Phage–host interactions remain difficult", "Phage–host links remain hard",
            ),
            encoding="utf-8",
        )
        sc_bad_edit = self.run_json(
            PA_SCRIPTS / "defect_register.py", "check-scope", "--run-dir", str(run_dir), "--json", fail=True,
        )
        self.assertEqual(sc_bad_edit["verdict"], "FAIL")
        self.assertTrue(any(v["code"] == "SCOPE-CREEP" and v["op"] == "replace" for v in sc_bad_edit["violations"]))

        # Unapproved paragraph insert under Introduction
        st_draft.write_text(
            orig_draft_bytes.decode("utf-8").replace(
                "However, structural determinants across taxonomic scales remain unresolved.",
                "However, structural determinants across taxonomic scales remain unresolved.\n\nUnapproved inserted paragraph here.",
            ),
            encoding="utf-8",
        )
        sc_bad_ins = self.run_json(
            PA_SCRIPTS / "defect_register.py", "check-scope", "--run-dir", str(run_dir), "--json", fail=True,
        )
        self.assertTrue(any(v["code"] == "SCOPE-CREEP" and v["op"] == "insert" for v in sc_bad_ins["violations"]))

        # Whitespace/EOL file change on supp_01 (which has 0 approved defects since D-05 was rejected)
        st_draft.write_bytes(orig_draft_bytes)
        st_supp.write_bytes(orig_supp_bytes + b"\n\n")
        sc_bad_file = self.run_json(
            PA_SCRIPTS / "defect_register.py", "check-scope", "--run-dir", str(run_dir), "--json", fail=True,
        )
        self.assertTrue(any(v["code"] == "SCOPE-CREEP" and v["op"] == "file-changed" for v in sc_bad_file["violations"]))
        st_supp.write_bytes(orig_supp_bytes)

        # Valid in-scope edits: split approved D-01 paragraph into TWO paragraphs + edit both D-02 Discussion paragraphs
        edited_txt = orig_draft_bytes.decode("utf-8").replace(
            "Across 12,400 phage genomes, protein language model (PLM) embeddings achieved 84.2% accuracy (95% CI [82.1%, 86.3%], *P* = 1.4 × 10⁻¹², *n* = 1,240; replicate B: 83.7%, *P* = 2.1 × 10⁻¹¹; replicate C: 82.9%, *P* = 4.8 × 10⁻¹⁰; sensitivity threshold 0.0089; Fig. 1a, b; Extended Data Fig. 1; Supplementary Note 1) [2, 4–5].",
            "Across 12,400 phage genomes, protein language model (PLM) embeddings achieved 84.2% accuracy (95% CI [82.1%, 86.3%], *P* = 1.4 × 10⁻¹², *n* = 1,240; Fig. 1a, b; Extended Data Fig. 1) [2, 4–5].\n\n"
            "Replicate analyses remained consistent (replicate B: 83.7%, *P* = 2.1 × 10⁻¹¹; replicate C: 82.9%, *P* = 4.8 × 10⁻¹⁰; sensitivity threshold 0.0089; Supplementary Note 1).",
        ).replace(
            "Our results establish structural receptor modularity as a primary axis of phage host range [1, 6].",
            "These findings establish structural receptor modularity as a primary determinant of phage host range [1, 6].",
        ).replace(
            "Comparative analysis across ecosystems highlights conserved receptor folds [2].",
            "Cross-ecosystem comparisons reveal conserved receptor folds [2].",
        )
        st_draft.write_text(edited_txt, encoding="utf-8")
        sc_split_ok = self.run_json(PA_SCRIPTS / "defect_register.py", "check-scope", "--run-dir", str(run_dir), "--json")
        self.assertEqual(sc_split_ok["verdict"], "PASS")
        self.assertEqual(sc_split_ok["violations"], [])
        self.assertGreater(sc_split_ok["modified_blocks"], 0)

        # 6. Citation & Supplementary Note renumbering normalization (--allow-unregistered-renumber & passport.renumbered=True)
        renum_draft = edited_txt.replace("[1, 3]", "[3, 1]").replace("Supplementary Note 2", "Supplementary Note 1")
        st_draft.write_text(renum_draft, encoding="utf-8")
        st_supp.write_text(
            orig_supp_bytes.decode("utf-8")
            .replace("## Supplementary Note 1 |", "## Supplementary Note __TMP__ |")
            .replace("## Supplementary Note 2 |", "## Supplementary Note 1 |")
            .replace("## Supplementary Note __TMP__ |", "## Supplementary Note 2 |"),
            encoding="utf-8",
        )
        # Swap order/numbering of two reference entries in REFERENCES.md
        ref_lines = orig_refs_bytes.decode("utf-8").splitlines()
        swapped_refs = "\n".join(
            ref_lines[:2]
            + [ref_lines[3].replace("2. ", "1. ", 1), ref_lines[2].replace("1. ", "2. ", 1)]
            + ref_lines[4:]
        ) + "\n"
        st_refs.write_text(swapped_refs, encoding="utf-8")

        # Fails without flag when passport.renumbered is False
        self.run_fail(
            PA_SCRIPTS / "defect_register.py", "check-scope", "--run-dir", str(run_dir),
            expect_in="SCOPE-CREEP",
        )
        # Passes with explicit --allow-unregistered-renumber
        sc_ren_flag = self.run_json(
            PA_SCRIPTS / "defect_register.py", "check-scope", "--run-dir", str(run_dir),
            "--allow-unregistered-renumber", "--json",
        )
        self.assertEqual(sc_ren_flag["verdict"], "PASS")
        self.assertTrue(sc_ren_flag["allow_unregistered_renumber"])

        # Passes automatically without flag when passport.renumbered=True
        self.run_ok(
            PA_SCRIPTS / "passport.py", "set-phase", "--run-dir", str(run_dir),
            "--phase", "surgical_edits_done", "--renumbered",
        )
        sc_ren_pp = self.run_json(PA_SCRIPTS / "defect_register.py", "check-scope", "--run-dir", str(run_dir), "--json")
        self.assertEqual(sc_ren_pp["verdict"], "PASS")
        self.assertTrue(sc_ren_pp["allow_unregistered_renumber"])

        # Real prose change in an unapproved paragraph STILL fails even under renumbering normalization!
        st_draft.write_text(renum_draft.replace("Sampling remains biased", "Sampling stays skewed"), encoding="utf-8")
        self.run_fail(
            PA_SCRIPTS / "defect_register.py", "check-scope", "--run-dir", str(run_dir),
            "--allow-unregistered-renumber", expect_in="SCOPE-CREEP",
        )
        st_draft.write_text(renum_draft, encoding="utf-8")

        # 7. verify --mark-verified: fails closed on undecided (proposed) and unfixed (approved), promotes fixed -> verified
        self.run_ok(
            PA_SCRIPTS / "defect_register.py", "add", "--run-dir", str(run_dir),
            "--id", "D-09", "--severity", "MINOR", "--category", "clarity", "--file", "draft",
            "--anchor-regex", "Sampling remains biased",
            "--summary", "Undecided item", "--proposed-fix", "Leave rejected",
        )
        v_undec = self.run_json(
            PA_SCRIPTS / "defect_register.py", "verify", "--run-dir", str(run_dir), "--mark-verified", "--json", fail=True,
        )
        self.assertEqual(v_undec["verdict"], "FAIL")
        self.assertEqual(v_undec["undecided_ids"], ["D-09"])
        self.assertEqual(set(v_undec["unfixed_approved_ids"]), {"D-01", "D-02"})

        self.run_ok(PA_SCRIPTS / "defect_register.py", "decide", "--run-dir", str(run_dir), "--id", "D-09", "--status", "rejected")
        # Still fails because D-01 and D-02 are approved, not fixed
        v_unfix = self.run_json(
            PA_SCRIPTS / "defect_register.py", "verify", "--run-dir", str(run_dir), "--mark-verified", "--json", fail=True,
        )
        self.assertEqual(v_unfix["undecided_ids"], [])
        self.assertEqual(set(v_unfix["unfixed_approved_ids"]), {"D-01", "D-02"})

        self.run_ok(
            PA_SCRIPTS / "defect_register.py", "decide", "--run-dir", str(run_dir),
            "--id", "D-01,D-02", "--status", "fixed", "--agent", "surgical-editor",
        )
        v_ok = self.run_json(
            PA_SCRIPTS / "defect_register.py", "verify", "--run-dir", str(run_dir), "--mark-verified", "--json",
        )
        self.assertEqual(v_ok["verdict"], "PASS")
        self.assertEqual(v_ok["promoted_to_verified"], ["D-01", "D-02"])
        self.assertEqual(v_ok["counts"]["verified"], 2)
        self.assertEqual(v_ok["counts"]["fixed"], 0)
        reg_after = json.loads((run_dir / "defect_register.json").read_text(encoding="utf-8"))
        st_by_id = {d["id"]: d["status"] for d in reg_after["defects"]}
        self.assertEqual(st_by_id["D-01"], "verified")
        self.assertEqual(st_by_id["D-02"], "verified")
        self.assertEqual(st_by_id["D-05"], "rejected")

    # v2.0 Pillar 2B: --mode auto/surgical/audit-only, --overwrite cleanup, manifest_ops guards & full surgical E2E
    def test_v20_p2b_modes_routing_surgical_e2e_and_guards(self) -> None:
        paths = self._write_synthetic_bundle()

        # 1. --mode auto: <=4500w routes to surgical; >4500w routes to architecture
        auto_short_run = self.tmp / "p2b_auto_short"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py", "--mode", "auto",
            "--draft", str(paths["draft"]), "--supp", str(paths["supp"]), "--refs", str(paths["refs"]),
            "--out", str(auto_short_run),
        )
        m_short = self.load_manifest(auto_short_run)
        self.assertEqual(m_short["version"], 3)
        self.assertEqual(m_short["requested_mode"], "auto")
        self.assertEqual(m_short["run_mode"], "surgical")
        self.assertIn("<= 4500", m_short["mode_reason"])
        self.assertLessEqual(m_short["main_prose_words"], 4500)
        self.assertEqual(m_short["sections"], [])
        self.assertTrue(m_short["heading_index"])
        self.assertTrue((auto_short_run / "staged").is_dir())
        self.assertFalse((auto_short_run / "sections").exists())
        self.assertTrue((auto_short_run / "defect_register.json").is_file())
        self.assertEqual(self.load_passport(auto_short_run)["run_mode"], "surgical")

        # >4500w draft routes to architecture via --mode auto
        long_draft = self.tmp / "p2b_long_draft.md"
        big_para = " ".join(f"token{i}" for i in range(1, 2401)) + "."
        long_draft.write_text(
            "# Large Manuscript\n\n## Abstract\n\nSummary text.\n\n## Introduction\n\nIntro text.\n\n"
            f"## Results\n\n### Part A\n\n{big_para}\n\n### Part B\n\n{big_para}\n\n"
            "## Discussion\n\nClosing thoughts.\n",
            encoding="utf-8",
        )
        auto_long_run = self.tmp / "p2b_auto_long"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py", "--mode", "auto",
            "--draft", str(long_draft), "--out", str(auto_long_run),
        )
        m_long = self.load_manifest(auto_long_run)
        self.assertEqual(m_long["requested_mode"], "auto")
        self.assertEqual(m_long["run_mode"], "architecture")
        self.assertIn("> 4500", m_long["mode_reason"])
        self.assertGreater(m_long["main_prose_words"], 4500)
        self.assertTrue((auto_long_run / "sections").is_dir())
        self.assertFalse((auto_long_run / "staged").exists())
        self.assertTrue((auto_long_run / "defect_register.json").is_file())

        # 2. --overwrite cleans staged/ and defect_register.json when switching modes
        self.run_ok(
            PA_SCRIPTS / "defect_register.py", "add", "--run-dir", str(auto_short_run),
            "--severity", "MINOR", "--category", "clarity", "--file", "draft",
            "--whole-file", "--summary", "Temp defect", "--proposed-fix", "Will be wiped by --overwrite",
        )
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py", "--mode", "architecture", "--overwrite",
            "--draft", str(paths["draft"]), "--out", str(auto_short_run),
        )
        self.assertEqual(self.load_manifest(auto_short_run)["run_mode"], "architecture")
        self.assertFalse((auto_short_run / "staged").exists())
        self.assertTrue((auto_short_run / "sections").is_dir())
        wiped_reg = json.loads((auto_short_run / "defect_register.json").read_text(encoding="utf-8"))
        self.assertEqual(wiped_reg["defects"], [])

        # 3. --mode audit-only: zero staged/ or sections/; assemble_manuscript.py, manifest_ops.py & mark-section exit 1
        audit_run = self.tmp / "p2b_audit_only"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py", "--mode", "audit-only",
            "--draft", str(paths["draft"]), "--supp", str(paths["supp"]), "--out", str(audit_run),
        )
        m_aud = self.load_manifest(audit_run)
        self.assertEqual(m_aud["run_mode"], "audit-only")
        self.assertFalse((audit_run / "staged").exists())
        self.assertFalse((audit_run / "sections").exists())
        self.assertTrue((audit_run / "baseline").is_dir())
        self.assertTrue((audit_run / "defect_register.json").is_file())
        self.assertTrue(all(s["staged_file"] is None and s["assembled_file"] is None for s in m_aud["sources"]))
        self.run_ok(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(audit_run))
        pp_aud = self.run_json(PA_SCRIPTS / "passport.py", "status", "--run-dir", str(audit_run), "--json")
        self.assertEqual(pp_aud["run_mode"], "audit-only")
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(audit_run),
            expect_rc=1, expect_in="audit-only",
        )
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(audit_run), "--apply-staged",
            expect_rc=1, expect_in="audit-only",
        )
        self.run_fail(
            PA_SCRIPTS / "manifest_ops.py", "set-editable", "--run-dir", str(audit_run),
            "--role", "backmatter", "--editable", "false",
            expect_rc=1, expect_in="architecture",
        )
        self.run_fail(
            PA_SCRIPTS / "passport.py", "mark-section", "--run-dir", str(audit_run),
            "--section", "intro", "--agent", "tester",
            expect_rc=1, expect_in="architecture",
        )

        # 4. Full surgical end-to-end lifecycle
        orig_shas = {k: sha256(paths[k]) for k in ("draft", "supp", "refs")}
        surg_run = self.tmp / "p2b_surgical_e2e"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py", "--mode", "surgical",
            "--draft", str(paths["draft"]), "--supp", str(paths["supp"]),
            "--refs", str(paths["refs"]), "--figure-spec", str(paths["figspec"]),
            "--out", str(surg_run),
        )
        m_surg = self.load_manifest(surg_run)
        self.assertEqual(m_surg["run_mode"], "surgical")
        self.assertEqual(m_surg["sections"], [])
        self.assertFalse((surg_run / "sections").exists())
        self.assertTrue((surg_run / "staged").is_dir())
        self.assertTrue(m_surg["heading_index"])
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(surg_run), "--verify-roundtrip")

        # manifest_ops.py rejects ALL 7 section-mutation subcommands in surgical mode
        dummy_new_src = self.tmp / "dummy_new_supp.md"
        for sub_args in (
            ("reorder", "--run-dir", str(surg_run), "--source", "draft", "--ids", "intro"),
            ("add-section", "--run-dir", str(surg_run), "--source", "draft", "--id", "x1", "--role", "results", "--heading", "H"),
            ("add-source", "--run-dir", str(surg_run), "--kind", "supplement", "--path", str(dummy_new_src)),
            ("set-editable", "--run-dir", str(surg_run), "--role", "backmatter", "--editable", "false"),
            ("revert-section", "--run-dir", str(surg_run), "--section", "intro"),
            ("merge-sections", "--run-dir", str(surg_run), "--into", "r1", "--from", "r2"),
            ("split-section", "--run-dir", str(surg_run), "--id", "r1", "--new-id", "r1b", "--heading", "H", "--after-paragraph", "1"),
        ):
            self.run_fail(
                PA_SCRIPTS / "manifest_ops.py", *sub_args,
                expect_rc=1, expect_in="only supported in 'architecture' mode",
            )
        self.run_fail(
            PA_SCRIPTS / "passport.py", "mark-section", "--run-dir", str(surg_run),
            "--section", "intro", "--agent", "tester",
            expect_rc=1, expect_in="architecture",
        )

        # Register defects & approve Gate 2
        self.run_ok(
            PA_SCRIPTS / "defect_register.py", "add", "--run-dir", str(surg_run),
            "--severity", "MAJOR", "--category", "clarity", "--file", "draft",
            "--heading-scope", "Abstract", "--paragraph-index", "1",
            "--summary", "Clarify Abstract phrasing", "--proposed-fix", "Tighten Abstract wording",
            "--owner", "surgical-editor",
        )
        self.run_ok(
            PA_SCRIPTS / "defect_register.py", "add", "--run-dir", str(surg_run),
            "--severity", "MAJOR", "--category", "clarity", "--file", "draft",
            "--anchor-regex", "Chimaeric tail swaps accounted for 61.5%",
            "--summary", "Clarify tail swap sentence", "--proposed-fix", "Refine tail swap sentence",
            "--owner", "surgical-editor",
        )
        self.run_ok(
            PA_SCRIPTS / "defect_register.py", "add", "--run-dir", str(surg_run),
            "--severity", "MINOR", "--category", "voice", "--file", "draft",
            "--anchor-regex", "Sampling remains biased",
            "--summary", "Optional limitations tweak", "--proposed-fix", "Skip at Gate 2",
        )
        self.run_ok(
            PA_SCRIPTS / "defect_register.py", "decide", "--run-dir", str(surg_run),
            "--id", "D-01,D-02", "--status", "approved", "--agent", "coordinator",
        )
        self.run_ok(
            PA_SCRIPTS / "defect_register.py", "decide", "--run-dir", str(surg_run),
            "--id", "D-03", "--status", "rejected", "--agent", "coordinator",
        )

        # Lock approved defects in passport & test post-lock tamper rejection on unauthorized D-99
        self.run_ok(
            PA_SCRIPTS / "passport.py", "set-phase", "--run-dir", str(surg_run),
            "--phase", "surgical_gate_approved", "--lock-approved-defects",
        )
        self.assertEqual(self.load_passport(surg_run)["approved_defect_ids"], ["D-01", "D-02"])
        self.run_ok(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(surg_run))

        self.run_ok(
            PA_SCRIPTS / "defect_register.py", "add", "--run-dir", str(surg_run),
            "--id", "D-99", "--severity", "MINOR", "--category", "clarity", "--file", "draft",
            "--anchor-regex", "Our results establish structural receptor modularity",
            "--summary", "Unauthorized post-lock defect", "--proposed-fix", "Should fail tamper check",
        )
        self.run_ok(
            PA_SCRIPTS / "defect_register.py", "decide", "--run-dir", str(surg_run),
            "--id", "D-99", "--status", "approved", "--agent", "rogue",
        )
        self.run_fail(
            PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(surg_run),
            expect_rc=1, expect_in="D-99",
        )
        # Rejecting D-99 restores valid lock state
        self.run_ok(
            PA_SCRIPTS / "defect_register.py", "decide", "--run-dir", str(surg_run),
            "--id", "D-99", "--status", "rejected", "--agent", "coordinator",
        )
        self.run_ok(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(surg_run))

        # Out-of-scope edit rejected by BOTH --write-audit-hashes and --apply-staged
        st_draft = surg_run / "staged" / "00_draft.md"
        base_draft_txt = (surg_run / "baseline" / "00_draft.md").read_text(encoding="utf-8")
        st_draft.write_text(
            base_draft_txt.replace(
                "Our results establish structural receptor modularity",
                "Our unapproved Discussion rewrite claims structural receptor modularity",
            ),
            encoding="utf-8",
        )
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(surg_run), "--write-audit-hashes",
            expect_rc=1, expect_in="SCOPE-CREEP",
        )
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(surg_run), "--apply-staged",
            expect_rc=1, expect_in="SCOPE-CREEP",
        )

        # Valid in-scope edits to D-01 (Abstract) & D-02 (Results tail swaps) ONLY
        valid_edited = base_draft_txt.replace(
            "Bacteriophages shape microbial ecosystems across biomes [1]. Here we show that receptor-binding protein (RBP) folding predicts host family with 84.2% accuracy across 12,400 genomes (Fig. 1a) [2].",
            "Bacteriophages structure microbial communities across diverse biomes [1]. Here we demonstrate that receptor-binding protein (RBP) folding predicts host family at 84.2% accuracy across 12,400 genomes (Fig. 1a) [2].",
        ).replace(
            "Chimaeric tail swaps accounted for 61.5% of recent host jumps (18 of 29 clades, *P* = 0.0031, Fig. 2a; Supplementary Note 2) [6].",
            "Chimaeric tail-fibre swaps explained 61.5% of recent cross-genus host jumps (18 of 29 clades, *P* = 0.0031, Fig. 2a; Supplementary Note 2) [6].",
        )
        st_draft.write_text(valid_edited, encoding="utf-8")
        self.run_ok(
            PA_SCRIPTS / "defect_register.py", "decide", "--run-dir", str(surg_run),
            "--id", "D-01,D-02", "--status", "fixed", "--agent", "surgical-editor",
        )
        self.run_ok(
            PA_SCRIPTS / "passport.py", "set-phase", "--run-dir", str(surg_run), "--phase", "surgical_edits_done",
        )

        # --check-scope PASS + refresh reverse_outline_diff.md & phase3_word_diff.md (no assembled/ dir!)
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(surg_run), "--check-scope")
        self.assertFalse((surg_run / "assembled").exists())
        self.assertTrue((surg_run / "context" / "reverse_outline_diff.md").is_file())
        self.assertTrue((surg_run / "context" / "phase3_word_diff.md").is_file())

        # --write-audit-hashes --stage-verify-shadow
        self.run_ok(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(surg_run),
            "--write-audit-hashes", "--stage-verify-shadow",
        )
        self.assertTrue((surg_run / "assembled_audit.sha256.json").is_file())
        shadow_draft = surg_run / "verify_shadow" / paths["draft"].parent.name / paths["draft"].name
        self.assertTrue(shadow_draft.is_file())
        self.assertEqual(sha256(shadow_draft), sha256(st_draft))

        self.run_ok(
            PA_SCRIPTS / "passport.py", "set-phase", "--run-dir", str(surg_run),
            "--phase", "phase_3_staged_locked", "--audit-verdict", "PASS",
        )
        self.run_ok(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(surg_run))

        # defect_register verify --mark-verified + passport lock still valid after verified promotion
        ver_j = self.run_json(
            PA_SCRIPTS / "defect_register.py", "verify", "--run-dir", str(surg_run), "--mark-verified", "--json",
        )
        self.assertEqual(ver_j["verdict"], "PASS")
        self.assertEqual(ver_j["promoted_to_verified"], ["D-01", "D-02"])
        self.run_ok(PA_SCRIPTS / "passport.py", "verify-resume", "--run-dir", str(surg_run))

        # --apply-staged --write-revision-diff (asserts embedded defect register & untouched-block stats)
        self.run_ok(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(surg_run),
            "--apply-staged", "--write-revision-diff",
        )
        self.assertEqual(sha256(paths["draft"]), sha256(st_draft))
        self.assertNotEqual(sha256(paths["draft"]), orig_shas["draft"])
        rev_diff = (surg_run / "REVISION_DIFF.md").read_text(encoding="utf-8")
        self.assertIn("## Defect Register & Untouched-Block Conservation", rev_diff)
        self.assertIn("Untouched-block conservation:", rev_diff)
        self.assertIn("Scope lock: **PASS**", rev_diff)
        self.assertIn("`D-01`", rev_diff)
        self.assertIn("`D-02`", rev_diff)

        pp_applied = self.load_passport(surg_run)
        self.assertTrue(pp_applied["applied"])
        self.assertEqual(pp_applied["phase"], "applied")
        backup_dir = pp_applied["backup_dir"]
        self.assertTrue(backup_dir and Path(backup_dir).is_dir())

        # --restore-backup exact SHA-256 restore
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--restore-backup", backup_dir)
        for k, exp_sha in orig_shas.items():
            self.assertEqual(sha256(paths[k]), exp_sha, msg=f"Restore SHA-256 mismatch for {k}")

    # v2.0 Pillar 3: architecture mode scope check unioning D-IDs + transfer_ledger + merge/split lineage vs KEEP guard
    def test_v20_p3_architecture_mode_scope_check_lineage_and_transfers(self) -> None:
        arch_dir = self.tmp / "p3_bundle"
        arch_dir.mkdir()
        draft_p = arch_dir / "draft.md"
        supp_p = arch_dir / "SUPPLEMENTARY.md"
        draft_p.write_text(
            "# Architecture Scope Study\n\n"
            "## Abstract\n\n"
            "Structural embeddings predict phage host families across curated viral genomes [1].\n\n"
            "## Introduction\n\n"
            "This KEEP Introduction paragraph must remain byte-identical throughout the run [1].\n\n"
            "## Results\n\n"
            "### Alpha embeddings separate viral lineages\n\n"
            "First paragraph of Results section one describes baseline clustering (84.2% accuracy) [1].\n\n"
            "Second paragraph of Results section one describes split-target validation (83.7% accuracy) [1].\n\n"
            "### Beta tail swaps drive host expansion\n\n"
            "Tail swaps accounted for 61.5% of recent cross-genus jumps [1].\n\n"
            "### Gamma replicate controls confirm robustness\n\n"
            "Replicate controls retained 82.9% accuracy across held-out families [1].\n\n"
            "## Discussion\n\n"
            "First Discussion paragraph targeted by an approved defect D-01 [1].\n\n"
            "Second Discussion paragraph NOT covered by any defect and must stay untouched.\n\n"
            "## Methods\n\n"
            "### Curation and filtering\n\n"
            "Extra sensitivity parameter sweep detail (threshold 0.0089) will be demoted to Supplement.\n\n"
            "Core curation pipeline retained 12,400 genomes at >=90% completeness [1].\n\n"
            "## References\n\n"
            "1. Alpha, A. Study. Nature 600, 1-10 (2024).\n",
            encoding="utf-8",
        )
        supp_p.write_text(
            "# Supplementary Information\n\n"
            "## Supplementary Note 1 | Sensitivity sweeps\n\n"
            "Baseline sensitivity analysis summary.\n",
            encoding="utf-8",
        )

        run_dir = self.tmp / "p3_arch_run"
        self.run_ok(
            PA_SCRIPTS / "split_manuscript.py", "--mode", "architecture",
            "--draft", str(draft_p), "--supp", str(supp_p), "--out", str(run_dir),
        )
        m = self.load_manifest(run_dir)
        self.assertEqual(m["run_mode"], "architecture")
        res_ids = [s["id"] for s in m["sections"] if s["role"] == "results"]
        self.assertEqual(len(res_ids), 3)
        r1_id, r2_id, r3_id = res_ids
        meth_id = next(s["id"] for s in m["sections"] if s["role"] == "methods")
        supp_note_id = next(
            s["id"] for s in m["sections"]
            if s["role"] == "supplement" and "Supplementary Note" in s.get("heading", "")
        )

        # 1. Register & approve D-01 targeting ONLY paragraph 1 of discussion
        self.run_ok(
            PA_SCRIPTS / "defect_register.py", "add", "--run-dir", str(run_dir),
            "--severity", "MAJOR", "--category", "clarity", "--file", "discussion",
            "--paragraph-index", "1",
            "--summary", "Tighten Discussion ¶1", "--proposed-fix", "Refine Discussion ¶1 wording",
        )
        self.run_ok(
            PA_SCRIPTS / "defect_register.py", "decide", "--run-dir", str(run_dir),
            "--id", "D-01", "--status", "approved", "--agent", "coordinator",
        )

        # 2. Register & approve transfer T01 demoting Methods ¶1 -> Supplementary Note 1
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "demote-paragraph", "--run-dir", str(run_dir),
            "--id", "T01", "--from", meth_id, "--to", supp_note_id,
            "--paragraph", "1", "--summary", "Demote sensitivity sweep detail",
        )
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "decide", "--run-dir", str(run_dir),
            "--id", "T01", "--status", "approved",
        )

        # 3. Gate-2 structural mutations: merge r3 into r2 (merged_from) and split r1 into r1 + r1_split (split_from)
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "merge-sections", "--run-dir", str(run_dir),
            "--into", r2_id, "--from", r3_id, "--keep-subheadings",
        )
        self.run_ok(
            PA_SCRIPTS / "manifest_ops.py", "split-section", "--run-dir", str(run_dir),
            "--id", r1_id, "--new-id", "results_split_child",
            "--heading", "Validation across split cohorts", "--after-paragraph", "1",
        )

        # 4. Perform valid authorized edits across all 3 mechanisms:
        #    (a) D-01 in discussion ¶1
        disc_p = self.section_path(run_dir, "discussion")
        disc_orig = disc_p.read_text(encoding="utf-8")
        disc_valid = disc_orig.replace(
            "First Discussion paragraph targeted by an approved defect D-01 [1].",
            "Refined Discussion opening paragraph resolving approved defect D-01 [1].",
        )
        disc_p.write_text(disc_valid, encoding="utf-8")

        #    (b) T01 demotion execution (edits meth_id ¶1 & appends to supp_note_id)
        self.run_ok(
            PA_SCRIPTS / "transfer_ledger.py", "execute-demotion", "--run-dir", str(run_dir),
            "--id", "T01", "--agent", "methods-1",
        )

        #    (c) Edit merged r2_id + both split parent r1_id and split child results_split_child
        r2_p = self.section_path(run_dir, r2_id)
        r2_p.write_text(
            r2_p.read_text(encoding="utf-8").replace(
                "Tail swaps accounted for 61.5%", "Tail swaps explained 61.5%",
            ),
            encoding="utf-8",
        )
        r1_p = self.section_path(run_dir, r1_id)
        r1_p.write_text(
            r1_p.read_text(encoding="utf-8").replace(
                "describes baseline clustering", "quantifies baseline clustering",
            ),
            encoding="utf-8",
        )
        r1c_p = self.section_path(run_dir, "results_split_child")
        r1c_p.write_text(
            r1c_p.read_text(encoding="utf-8").replace(
                "describes split-target validation", "quantifies split-target validation",
            ),
            encoding="utf-8",
        )

        # Both defect_register.py check-scope AND assemble_manuscript.py --check-scope PASS!
        sc_ok = self.run_json(PA_SCRIPTS / "defect_register.py", "check-scope", "--run-dir", str(run_dir), "--json")
        self.assertEqual(sc_ok["verdict"], "PASS")
        self.assertEqual(sc_ok["run_mode"], "architecture")
        self.assertEqual(sc_ok["violations"], [])
        self.assertGreater(sc_ok["untouched_blocks"], 0)
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir), "--check-scope")

        # 5. Unauthorized edit to KEEP section (intro) caught by BOTH check-scope & assemble_manuscript.py --check-scope
        intro_p = self.section_path(run_dir, "intro")
        intro_orig = intro_p.read_text(encoding="utf-8")
        intro_p.write_text(
            intro_orig.replace("must remain byte-identical", "was silently rewritten out of scope"),
            encoding="utf-8",
        )
        sc_keep_fail = self.run_json(
            PA_SCRIPTS / "defect_register.py", "check-scope", "--run-dir", str(run_dir), "--json", fail=True,
        )
        self.assertEqual(sc_keep_fail["verdict"], "FAIL")
        self.assertTrue(
            any(v["code"] == "SCOPE-CREEP" and v["section_id"] == "intro" for v in sc_keep_fail["violations"]),
            msg=f"Expected KEEP intro SCOPE-CREEP violation, got: {sc_keep_fail['violations']}",
        )
        self.run_fail(
            PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir), "--check-scope",
            expect_rc=1, expect_in="SCOPE-CREEP",
        )
        intro_p.write_text(intro_orig, encoding="utf-8")

        # 6. Unauthorized edit to unapproved paragraph ¶2 inside defect-scoped discussion ALSO caught!
        disc_p.write_text(
            disc_valid.replace(
                "Second Discussion paragraph NOT covered by any defect and must stay untouched.",
                "Second Discussion paragraph modified without an approved D-ID.",
            ),
            encoding="utf-8",
        )
        sc_p2_fail = self.run_json(
            PA_SCRIPTS / "defect_register.py", "check-scope", "--run-dir", str(run_dir), "--json", fail=True,
        )
        self.assertTrue(
            any(v["code"] == "SCOPE-CREEP" and v["section_id"] == "discussion" for v in sc_p2_fail["violations"]),
            msg=f"Expected discussion ¶2 SCOPE-CREEP violation, got: {sc_p2_fail['violations']}",
        )
        disc_p.write_text(disc_valid, encoding="utf-8")

        # Clean again -> PASS
        self.run_ok(PA_SCRIPTS / "defect_register.py", "check-scope", "--run-dir", str(run_dir))
        self.run_ok(PA_SCRIPTS / "assemble_manuscript.py", "--run-dir", str(run_dir), "--check-scope")


if __name__ == "__main__":
    unittest.main()
