#!/usr/bin/env python3
"""
Programmatic density & lossless numeric conservation audit for `paper-architect`
and `paper-polish`.

Compares a before (`--old`) and after (`--new`) scientific manuscript alongside
one or more companion supplementary files (`--supp`), reporting:
  - Word count, parenthetical block count, sentence-length stats (>60w check)
  - Numeric token counts before vs after
  - Exact numeric conservation: tokens removed from Main Text that are present
    in `--supp` vs tokens unaccounted for (with source-line snippets from `--old`)
  - Added/mutated numeric tokens (`new - old`), preserving sign and unit class
    (`%`, fold `×`, `k`/`M`/`B`/`kb`/`Mb`/`bp`/`aa`, or scalar), normalizing
    decimal <-> scientific notation (`0.0054` == `5.4 × 10⁻³`), handling bare
    powers of 10 (`10⁻⁸⁵` == `10^-85` == `10^{-85}` == `1e-85`), and ignoring
    non-data symbol superscripts (`R²`, `χ²`, `σ⁷⁰`).

Usage:
  python3 audit_numbers.py --old git:HEAD:draft.md --new draft.md --supp SUPPLEMENTARY.md
  python3 audit_numbers.py --strict-no-add --old /tmp/pass1.md --new draft.md
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from collections import Counter
from decimal import Decimal, DecimalException, InvalidOperation, ROUND_HALF_EVEN, ROUND_HALF_UP, localcontext
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

import check_integrity as ci

SUP_EXP_TRANS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")
MINUS_TRANS = str.maketrans({"−": "-", "—": " ", "μ": "µ"})

# Strip non-data superscripts/subscripts on statistical/biological symbols (reusing sibling `ci` patterns)
SYMBOL_SUP_UNICODE_RE = re.compile(r"(?<=[A-Za-zα-ωΑ-Ω\*_])[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+")
_ASCII_SUB_BEFORE_SUP_RE = ci._INLINE_ASCII_SUB_BEFORE_SUP_RE
SYMBOL_SUP_ASCII_RE = ci._INLINE_SYMBOL_SUP_RE
_HTML_TEN_SUP_RE = ci._HTML_TEN_SUP_RE
_HTML_SYMBOL_SUP_RE = ci._HTML_SYMBOL_SUP_RE
_HTML_SUB_SPAN_RE = ci._HTML_SUB_SPAN_RE

# Normalize Unicode superscript exponents & LaTeX braces on base 10
LATEX_TIMES_RE = re.compile(r"(?:\\times|\\cdot)(?![A-Za-z])")
LATEX_PM_RE = re.compile(r"\\pm(?![A-Za-z])")
LATEX_TEN_EXP_RE = re.compile(r"(?:(?<![A-Za-z0-9])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)|(?<=\d[×xX]))10\^\{\s*([-+]?\d+)\s*\}")
TEN_UNICODE_EXP_RE = re.compile(r"(?:(?<![A-Za-z0-9])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)|(?<=\d[×xX]))10([⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)")

# Unit suffixes (longest first; supports SI & microbiology/lab/physics units and slash denominators)
_UNIT_CORE = (
    r"%|pp|PFU|CFU|rpm|IU|min|hrs?|days?|wks?|yrs?|k?Da|[kMG]?Hz|[kMG]?Pa"
    r"|kbp|Mbp|Gbp|kb|Mb|Gb|bp|nt|aa|[kMGT]?eV|dB|[mkMG]W|[munµ]A|[kM]J|k?cal|kN"
    r"|[munpfµ]?mol|[kcdmunpfµ][gLlmMsV]|[kMGT]B"
)
_SIMPLE_UNIT = rf"(?:{_UNIT_CORE}|[gLmMsVhK]|[×xXkMB])"
_DENOM_UNIT = r"(?:[kcdmunpfµ][gLlmMsV]|[gLlmMsVhK]|k?Da|mol|min|hrs?|days?|wks?|yrs?|kbp|Mbp|Gbp|bp|kb|Mb|Gb)"
_UNIT_ALT = rf"(?:{_SIMPLE_UNIT}(?:/{_DENOM_UNIT})?)"

_SCI_INT_PART = ci._INLINE_INT_PART
SCI_RE = re.compile(
    r"(?<![A-Za-z0-9.])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)(?<!10\^)"
    r"(?:"
    rf"(?:[-+])?10\^[-+]?\d+{_UNIT_ALT}?(?!(?:[A-Za-z0-9µ]|\.\d|\^[-+]?\d|_{{1,2}}[A-Za-z0-9]))"
    rf"|(?:[-+])?(?:{_SCI_INT_PART}(?:\.\d+)?|\.\d+)(?:\s*[×xX]\s*10\^[-+]?\d+|[eE][-+]?\d+)?{_UNIT_ALT}?"
    r"(?!(?:[A-Za-z0-9µ]|\.\d|(?<=10)\^[-+]?\d|\s*[×xX]\s*10\^[-+]?\d|_{1,2}[A-Za-z0-9]))"
    r")"
)

UNIT_SUFFIX_RE = re.compile(rf"((?:{_UNIT_CORE}|[gLmMsVhK]|[xkMB])(?:/{_DENOM_UNIT})?)$")

LATEX_CITE_RE = re.compile(r"\\cite[a-z]*(?:\[[^\]\n]*\]){0,2}\{[^}]*\}")
CODE_FENCE_RE = ci.CODE_FENCE_RE
MD_LINK_TARGET_RE = ci.MD_LINK_TEXT_RE
_ANY_MD_REF_DEF_RE = re.compile(
    r"(?m)^[ \t]*\[[^\]\n]+\]:[ \t]*(?:<[^>\n]+>|(?:https?://|mailto:|/|#|\./|\.\./)\S+|\S+\.[A-Za-z]{2,}\S*)(?:[ \t]+(?:\"[^\"\n]*\"|'[^'\n]*'|\([^)\n]*\)))?[ \t]*\r?$"
)
BARE_URL_RE = ci.BARE_URL_RE
_XREF_PLURAL_RE = ci.XREF_PLURAL_RE
_XREF_SINGULAR_RE = ci.XREF_SINGULAR_RE
DECADE_AGE_RE = re.compile(
    r"\b(?:1[5-9]\d0|20[0-3]0)s\b|\b(?:their|his|her|early|mid|late)[-\s]+(?:[2-9]0s?\s*[–\-]\s*)?(?:[2-9]0)s\b",
    re.IGNORECASE,
)
_ARCHIVE_DATE_META_RE = re.compile(
    r"(?im)(?:^[ \t]*(?:[-*+>][ \t]*)*|\|[ \t]*)"
    r"(?:"
    r"(?:\*{1,2}|_{1,2})?(?:Date|Archived(?:\s+on)?|Cut\s+date)(?:\*{1,2}|_{1,2})?\s*:\s*(?:\*{1,2}|_{1,2})?\s*"
    r"|Archived\s+on\s+"
    r"|(?:`?T\d+`?|[A-Za-z0-9_.-]+)\s+restored\s+to\s+`?[A-Za-z0-9_.-]+`?\s+on\s+"
    r")"
    r"`?\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?`?(?![0-9])"
)

# Shared Markdown parsers imported directly from sibling `check_integrity.py` (zero drift)
load_text = ci.load_text
strip_yaml_and_comments = ci.strip_yaml_frontmatter
strip_references_section = ci.strip_references_section
_strip_citations_preserving_intervals = ci._strip_citations_preserving_intervals
count_words = ci.count_words
split_sentences = ci.split_sentences
is_structural_paren = ci.is_structural_paren


def strip_urls_and_links(text: str) -> str:
    t = MD_LINK_TARGET_RE.sub(r"\1", text)
    return BARE_URL_RE.sub(" ", t)


def _normalize_dashes_for_numbers(text: str) -> str:
    """Convert Unicode minus to `-`, Greek `μ` to `µ`, em-dashes to space, and en/ASCII range dashes cleanly."""
    t = text.translate(MINUS_TRANS)
    # En-dash inside scientific exponent (`1e–5`) -> `-`
    t = re.sub(r"(?<=[eE])–(?=\d)", "-", t)
    # Range en-dash after digit, Unicode letter/unit (`Å`, `Ω`, `°`, `′`, `″`, `'`), or closing bracket/paren/brace -> space
    t = re.sub(r"(?<=[^\W_])–|(?<=[%×°′″'\)\]}])–", " ", t)
    # Range en-dash / ASCII hyphen after closing inline markup (`**10**–20`, `_10 kb_–_20 kb_`, `` `10kb`–20kb ``, `<b>10</b>–20`, `$10^{-5}$–10^{-3}`) -> space
    t = re.sub(r"(?:(?<=[^\W_])|(?<=[%×°′″'ÅΩ\)\}]))(\*{1,3}|_{1,3}|`|\$)[–\-](?=\d|\.\d|\$|[\*_`])", r"\1 ", t)
    t = re.sub(r"(</(?:b|strong|i|em|code|span)>)[–\-](?=\d|\.\d)", r"\1 ", t, flags=re.IGNORECASE)
    # ASCII hyphen range after `%`, `×`, `°`, primes, `Å`, `Ω`, or closing paren/bracket/brace (`10%-20%`, `$10\text{ kb}-20\text{ kb}$`) -> space
    t = re.sub(r"(?<=[%×°′″'ÅΩ\)\]}])-(?=\d|\.\d)", " ", t)
    # Remaining en-dash immediately before a number (e.g. `(–0.05)`, `**–0.05**`, `= –0.05`) -> unary minus
    t = re.sub(r"–(?=\d|\.\d)", "-", t)
    return t.replace("–", " ")


def _mask_display_xrefs(text: str) -> str:
    """Mask singular and plural Figure/Table/Note/Extended Data cross-references without crossing heading boundaries."""
    def _preserve_nl(m: re.Match) -> str:
        nl = m.group(0).count("\n")
        return "\n" * nl if nl else " "

    out: list[str] = []
    for chunk in ci._split_heading_isolated_chunks(text):
        if chunk.lstrip().startswith("#"):
            out.append(chunk)
        else:
            c = _XREF_PLURAL_RE.sub(_preserve_nl, chunk)
            out.append(_XREF_SINGULAR_RE.sub(_preserve_nl, c))
    return "".join(out)


_NUM_LB = r"(?<![A-Za-z0-9.\^])(?<![\^eE][-+])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)"
_UNSIGNED_NUM = r"(?:(?:[1-9]\d{0,2}(?:,\d{3}){1,6}|\d+)(?:\.\d+)?|\.\d+)"
_SCI_NUM_UNSIGNED = rf"(?:10\^[-+]?\d+|{_UNSIGNED_NUM}(?:\s*[×xX]\s*10\^[-+]?\d+|[eE][-+]?\d+)?)"
_SCI_NUM_SIGNED = rf"(?:[-+])?{_SCI_NUM_UNSIGNED}"
_DIST_FOLD_CHAIN_RE = re.compile(
    rf"{_NUM_LB}{_SCI_NUM_SIGNED}-(?:,\s*{_SCI_NUM_SIGNED}-){{0,12}}(?:,\s*|\s+)(?:and|or|to)\s+{_SCI_NUM_SIGNED}-fold"
    r"(?![A-Za-z0-9]|_{1,2}[A-Za-z0-9]|-[A-Za-z])",
    re.IGNORECASE,
)
_DIST_FOLD_ITEM_RE = re.compile(rf"({_SCI_NUM_SIGNED})-(?=(?:,|\s+(?:and|or|to)\b))", re.IGNORECASE)
# Unspaced ASCII hyphen ranges propagate unambiguous units (avoiding algebraic `1-2x`, `10-3m`).
_HYPHEN_SAFE_SIMPLE_UNIT = rf"(?:{_UNIT_CORE}|×)"
_HYPHEN_SAFE_UNIT_ALT = rf"(?:{_HYPHEN_SAFE_SIMPLE_UNIT}(?:/{_DENOM_UNIT})?|{_SIMPLE_UNIT}/{_DENOM_UNIT})"

# Distribute ONLY explicit `× 10^k` scientific tails (`1.2–3.4 × 10^-5`, `1.2 ± 0.3 × 10^-5`);
# NEVER distribute `e`-notation (`0.842 ± 1e-3`, `0.05–1e-5`, `1.0 - 1e-5`), which binds tightly to its own mantissa.
# Require symmetric spacing around `±` (`(?:[ \t]+±[ \t]+|±)`) so unary `56 ±25%` and `1/26 ±25%` never propagate `%` onto the left integer.
_SCI_EXP_TAIL = rf"\s*[×xX]\s*10\^[-+]?\d+{_UNIT_ALT}?"
_RANGE_OR_PM_SCI_EXP_RE = re.compile(
    rf"{_NUM_LB}((?:[-+])?{_UNSIGNED_NUM})"
    rf"(?:(?:\s*([–])\s*|\s+(\bto\b)\s+)((?:[-+])?{_UNSIGNED_NUM})|(?:(-)|([ \t]+±[ \t]+|±))({_UNSIGNED_NUM}))"
    rf"({_SCI_EXP_TAIL})"
    r"(?!(?:[A-Za-z0-9µ]|\.\d|\^[-+]?\d|_{1,2}[A-Za-z0-9]))"
)
_PM_FOLD_RE = re.compile(
    rf"{_NUM_LB}({_SCI_NUM_SIGNED})(?:[ \t]+±[ \t]+|±)({_SCI_NUM_UNSIGNED})-fold(?![A-Za-z0-9]|_{{1,2}}[A-Za-z0-9]|-[A-Za-z])",
    re.IGNORECASE,
)
_PM_UNIT_RE = re.compile(
    rf"{_NUM_LB}({_SCI_NUM_SIGNED})(?:[ \t]+±[ \t]+|±)({_SCI_NUM_UNSIGNED})({_UNIT_ALT})(?!(?:\s*10\^|\d|[A-Za-z0-9µ]|\.\d|_{{1,2}}[A-Za-z0-9]))"
)
_RANGE_FOLD_ENDASH_RE = re.compile(
    rf"{_NUM_LB}({_SCI_NUM_SIGNED})\s*–\s*({_SCI_NUM_SIGNED})-fold(?![A-Za-z0-9]|_{{1,2}}[A-Za-z0-9]|-[A-Za-z])",
    re.IGNORECASE,
)
_RANGE_FOLD_TO_RE = re.compile(
    rf"{_NUM_LB}({_SCI_NUM_SIGNED})\s+\bto\b\s+({_SCI_NUM_SIGNED})-fold(?![A-Za-z0-9]|_{{1,2}}[A-Za-z0-9]|-[A-Za-z])",
    re.IGNORECASE,
)
_RANGE_FOLD_HYPHEN_RE = re.compile(
    rf"{_NUM_LB}({_SCI_NUM_SIGNED})-({_SCI_NUM_SIGNED})-fold(?![A-Za-z0-9]|_{{1,2}}[A-Za-z0-9]|-[A-Za-z])",
    re.IGNORECASE,
)
_RANGE_UNIT_ENDASH_RE = re.compile(
    rf"{_NUM_LB}({_SCI_NUM_SIGNED})\s*–\s*({_SCI_NUM_SIGNED})({_UNIT_ALT})(?!(?:\s*10\^|\d|[A-Za-z0-9µ]|\.\d|_{{1,2}}[A-Za-z0-9]))"
)
_RANGE_UNIT_TO_RE = re.compile(
    rf"{_NUM_LB}({_SCI_NUM_SIGNED})\s+\bto\b\s+({_SCI_NUM_SIGNED})({_UNIT_ALT})(?!(?:\s*10\^|\d|[A-Za-z0-9µ]|\.\d|_{{1,2}}[A-Za-z0-9]))"
)
_RANGE_UNIT_HYPHEN_RE = re.compile(
    rf"{_NUM_LB}({_SCI_NUM_SIGNED})-({_SCI_NUM_SIGNED})({_HYPHEN_SAFE_UNIT_ALT})(?!(?:\s*10\^|\d|[A-Za-z0-9µ]|\.\d|_{{1,2}}[A-Za-z0-9]))"
)
_HYPHEN_ID_PREFIX_RE = re.compile(r"[A-Za-z0-9_]-$")
_FRAC_DENOM_PREFIX_RE = re.compile(r"\d/$")
_NON_RANGE_TO_PREFIX_RE = re.compile(
    r"(?:\b(?:compar(?:e|ed|ing)|map(?:ped|ping)?|align(?:ed|ing)?|appl(?:y|ied|ying)|assign(?:ed|ing)?|match(?:ed|ing)?|link(?:ed|ing)?|add(?:ed|ing)?|relat(?:e|ed|ive)|ratios?\s+of|versus)\s+)$",
    re.IGNORECASE,
)

# Context guard stopping `0-fold`, `4-fold`, `5-fold`, etc. from normalizing to `0x`/`4x`/`5x`
# when `-fold` denotes CV folds or codon-site degeneracy rather than multiplicative fold-change.
_FOLD_NON_MULT_KEYWORDS = (
    r"(?:CV|cross[-\s]?validat(?:ion|ed|ing)|GC\d*|degenera[a-z]*|non[-\s]?degenera[a-z]*"
    r"|constraints?|sites?|codons?|stratif(?:ied|ication))\b"
)
_FOLD_CHANGE_BLOCK_WORDS = (
    r"(?:in|of|for|on|at|to|by|with|from|into|onto|upon|over|under|above|below|across|between"
    r"|among|through|during|after|before|versus|vs|than|as|and|or|but|that|which|where|when|while"
    r"|the|a|an|this|these|those|their|its|our"
    r"|enrichment|enriched|depletion|depleted|increase|increased|increases|increasing"
    r"|decrease|decreased|decreases|decreasing|gain|gains|drop|drops|loss|losses"
    r"|reduction|reductions|change|changes|difference|differences|shift|shifts|excess"
    r"|improvement|improvements|speedup|faster|slower|higher|lower|more|less|greater|smaller"
    r"|larger|fewer|stronger|weaker|better|worse|wider|narrower|longer|shorter|up|down|rise|fall"
    r"|boost|jump|spike|ratio|effect|bias|skew)\b"
)
_NON_MULT_FOLD_FOLLOW_RE = re.compile(
    r"^(?:\$|\*{1,3}|_{1,3}|`|</(?:b|strong|i|em|code)>)*"
    r"(?:[\s\-]+(?:and|or|to|vs\.?|versus)[\s\-]+\d+(?:\.\d+)?-fold(?:\$|\*{1,3}|_{1,3}|`|</(?:b|strong|i|em|code)>)*)?"
    rf"(?:[\s\-]+(?!{_FOLD_CHANGE_BLOCK_WORDS})[A-Za-z][A-Za-z0-9_-]*){{0,2}}"
    rf"[\s\-]+{_FOLD_NON_MULT_KEYWORDS}",
    re.IGNORECASE,
)


def _is_non_mult_fold_context(text: str, end_pos: int) -> bool:
    """Return True when `-fold` at `end_pos` is followed by CV/degeneracy/site/codon/GC/stratified context."""
    return bool(_NON_MULT_FOLD_FOLLOW_RE.match(text[end_pos : end_pos + 120]))


def _propagate_range_units(text: str) -> str:
    """Propagate shared trailing exponents (`× 10^-5`), `-fold`, or attached units (`%`, `×`, `kb`) across ranges & `±`."""
    def _has_hyphen_id_prefix(m: re.Match) -> bool:
        return bool(_HYPHEN_ID_PREFIX_RE.search(m.string[max(0, m.start() - 2):m.start()]))

    def _has_frac_denom_prefix(m: re.Match) -> bool:
        return bool(_FRAC_DENOM_PREFIX_RE.search(m.string[max(0, m.start() - 2):m.start()]))

    def _has_non_range_to_prefix(m: re.Match) -> bool:
        return bool(_NON_RANGE_TO_PREFIX_RE.search(m.string[max(0, m.start() - 32):m.start()]))

    def _sub_sci_exp(m: re.Match) -> str:
        if _has_hyphen_id_prefix(m) or _has_frac_denom_prefix(m) or (m.group(3) and _has_non_range_to_prefix(m)):
            return m.group(0)
        rhs = m.group(4) if m.group(4) is not None else m.group(7)
        tail = m.group(8)
        sep = " ± " if m.group(6) else " "
        return f"{m.group(1)}{tail}{sep}{rhs}{tail}"

    def _sub_fold(m: re.Match, check_to: bool = False, split_non_mult: bool = False) -> str:
        if _has_hyphen_id_prefix(m) or _has_frac_denom_prefix(m) or (check_to and _has_non_range_to_prefix(m)):
            return m.group(0)
        if _is_non_mult_fold_context(m.string, m.end()):
            return f"{m.group(1)} {m.group(2)}-fold" if split_non_mult else m.group(0)
        return f"{m.group(1)}× {m.group(2)}×"

    def _sub_unit(m: re.Match, check_to: bool = False) -> str:
        if _has_hyphen_id_prefix(m) or _has_frac_denom_prefix(m) or (check_to and _has_non_range_to_prefix(m)):
            return m.group(0)
        return f"{m.group(1)}{m.group(3)} {m.group(2)}{m.group(3)}"

    # Convert ASCII double-hyphen en-dash ranges between positive numbers (`10--20%`, `10%--20%`, `10^-5--10^-3`, `.1--.5%`, `**10**--20`)
    # without touching negative-to-negative ranges (`-10.0--2.5%`, `-5--2`).
    t = re.sub(
        rf"(?<![-\d.A-Za-z])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)({_SCI_NUM_UNSIGNED}{_UNIT_ALT}?(?:\*{{1,3}}|_{{1,3}}|`|\$)?)--(?=\d|\.\d)",
        r"\1–",
        text,
    )
    t = _RANGE_OR_PM_SCI_EXP_RE.sub(_sub_sci_exp, t)
    t = _PM_FOLD_RE.sub(_sub_fold, t)
    t = _PM_UNIT_RE.sub(_sub_unit, t)
    t = _RANGE_FOLD_ENDASH_RE.sub(_sub_fold, t)
    t = _RANGE_FOLD_TO_RE.sub(lambda m: _sub_fold(m, check_to=True), t)
    t = _RANGE_FOLD_HYPHEN_RE.sub(lambda m: _sub_fold(m, split_non_mult=True), t)
    t = _RANGE_UNIT_ENDASH_RE.sub(_sub_unit, t)
    t = _RANGE_UNIT_TO_RE.sub(lambda m: _sub_unit(m, check_to=True), t)
    t = _RANGE_UNIT_HYPHEN_RE.sub(_sub_unit, t)
    return t


def preprocess_for_numbers(text: str) -> str:
    """Strip YAML frontmatter, HTML comments, ## References, code fences, URLs, citations, panel IDs, and symbol-superscripts."""
    t = strip_yaml_and_comments(text)
    t = strip_references_section(t)
    t = CODE_FENCE_RE.sub(lambda m: "\n" * m.group(0).count("\n"), t)
    t = _ANY_MD_REF_DEF_RE.sub("", t)
    t = strip_urls_and_links(t)
    t = _strip_citations_preserving_intervals(t)
    t = LATEX_CITE_RE.sub("", t)
    t = _mask_display_xrefs(t)
    t = DECADE_AGE_RE.sub(" ", t)
    t = t.replace(r"\%", "%")
    t = LATEX_TIMES_RE.sub("×", t)
    t = LATEX_PM_RE.sub("±", t)
    # Normalize ASCII `+/-` before numbers to `±` preserving whitespace so `+/-0.05` extracts `0.05`
    # rather than `-0.05` without turning unary `56 +/-25%` into symmetric binary `56 ± 25%`
    t = re.sub(r"(?<![A-Za-z0-9])\+/-([ \t]*)(?=\d|\.\d)", r"±\1", t)
    # Normalize middle-dot scientific multiplication (`5.4 · 10⁻³`, `5.4 ⋅ 10^-3`) to `×`
    t = re.sub(r"(?<=\d)[ \t]*[·⋅][ \t]*(?=10(?:\^|\{|[⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹]))", "×", t)
    # Normalize Unicode minus, Greek micro, exponent en-dashes, and HTML sub/sup BEFORE symbol-superscript
    # stripping and range-unit propagation so `s^{−1}`, `R<sub>adj</sub><sup>2</sup>`, `Ca<sup>2+</sup>`, `10<sup>-5</sup>`, and `10^–5–10^–3%` parse cleanly
    t = t.translate(MINUS_TRANS)
    t = re.sub(r"(?<=[eE\^])–(?=\d)|(?<=\^\{)–(?=\d)", "-", t)
    t = _HTML_TEN_SUP_RE.sub(lambda m: "10^" + m.group(1).replace("–", "-"), t)
    t = _HTML_SUB_SPAN_RE.sub("", t)
    t = _HTML_SYMBOL_SUP_RE.sub(r"\1", t)
    t = SYMBOL_SUP_UNICODE_RE.sub("", t)
    t = _ASCII_SUB_BEFORE_SUP_RE.sub("", t)
    t = SYMBOL_SUP_ASCII_RE.sub("", t)
    t = LATEX_TEN_EXP_RE.sub(r"10^\1", t)
    t = TEN_UNICODE_EXP_RE.sub(lambda m: "10^" + m.group(1).translate(SUP_EXP_TRANS), t)
    # Keep `%`, `×`, and `-fold` attached to numerals when placed immediately outside closing math/emphasis/code/LaTeX braces
    # (`$45.2$%`, `**45.2**%`, `\textbf{45.2}\%`, `` `17.1`-fold ``, `**3.4**-fold`, `` `17.1`× ``, `` `45.2`% ``, `$10–20$%`, `*10*–*20*%`)
    t = re.sub(r"(?<=\d)(\$|\*{1,3}|_{1,3}|`|</(?:b|strong|i|em|code)>|\})(%|×(?!\s*10\^))", r"\2\1", t)
    t = re.sub(
        r"(?<=\d)(\$|\*{1,3}|_{1,3}|`|</(?:b|strong|i|em|code)>)-fold(?![A-Za-z0-9]|_{1,2}[A-Za-z0-9]|-[A-Za-z])",
        r"-fold\1",
        t,
        flags=re.IGNORECASE,
    )
    def _sub_styled_range(m: re.Match) -> str:
        if m.group(4).lower() == "-fold" and _is_non_mult_fold_context(m.string, m.end()):
            return m.group(0)
        return f"{m.group(1)}{m.group(4)}{m.group(2)}–{m.group(2)}{m.group(3)}{m.group(4)}"

    t = re.sub(
        rf"(?<![A-Za-z0-9.\^])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)({_SCI_NUM_SIGNED})(\$|\*{{1,3}}|_{{1,3}}|`)(?:[ \t]*–[ \t]*|-)\2({_SCI_NUM_SIGNED})(%|×|-fold(?![A-Za-z0-9]|_{{1,2}}[A-Za-z0-9]|-[A-Za-z]))",
        _sub_styled_range,
        t,
        flags=re.IGNORECASE,
    )
    t = _propagate_range_units(t)
    # Normalize hyphenated `-fold` (including 2- and 3+-element distributed `2.3-, 3.4-, and 4.5-fold`, `10³- and 10⁴-fold`, and `3.4-fold-8.6-fold`)
    # BEFORE dash splitting while leaving spaced `10 fold-dark` AND non-multiplicative CV/degeneracy contexts (`5-fold CV`, `4-fold degenerate`) untouched.
    t = _DIST_FOLD_CHAIN_RE.sub(
        lambda m: m.group(0) if _is_non_mult_fold_context(m.string, m.end()) else _DIST_FOLD_ITEM_RE.sub(r"\1×", m.group(0)),
        t,
    )
    t = re.sub(
        r"(?<=\d)-fold(?![A-Za-z0-9]|_{1,2}[A-Za-z0-9]|-[A-Za-z])",
        lambda m: m.group(0) if _is_non_mult_fold_context(m.string, m.end()) else "×",
        t,
        flags=re.IGNORECASE,
    )
    t = _normalize_dashes_for_numbers(t)
    # Split grid dimensions like `3x3`, `3.5x3.5`, `3X3`, `10×10` without splitting scientific notation `5.4×10^-3`
    t = re.sub(r"(?<=\d)[×xX](?=(?!10\^)\d)", " ", t)
    return t


def normalize_token(tok: str) -> str:
    t = _normalize_dashes_for_numbers(tok).replace(",", "").strip()
    t = LATEX_TEN_EXP_RE.sub(r"10^\1", t)
    t = TEN_UNICODE_EXP_RE.sub(lambda m: "10^" + m.group(1).translate(SUP_EXP_TRANS), t)
    t = re.sub(r"(?<=\d)-fold$", "x", t, flags=re.IGNORECASE)
    if t.startswith("+"):
        t = t[1:]
    if t.startswith("."):
        t = "0" + t
    elif t.startswith("-."):
        t = "-0." + t[2:]
    m_bare = re.fullmatch(rf"(-?)10\^([-+]?\d+)({_UNIT_ALT}?)", t)
    if m_bare:
        if len(m_bare.group(2)) > 10:
            return t
        sign, exp, unit = m_bare.group(1), int(m_bare.group(2)), m_bare.group(3)
        unit = re.sub(r"^[×X](?=/|$)", "x", unit)
        return f"{sign}1e{exp}{unit}"
    t = re.sub(r"\s*[×xX]\s*10\^", "e", t)
    t = re.sub(r"[eE]\+?", "e", t)
    t = re.sub(r"(?<=\d)[×X](?=/|$)", "x", t)
    return t


def split_unit(tok: str) -> tuple[str, str]:
    t = normalize_token(tok)
    um = UNIT_SUFFIX_RE.search(t)
    if um:
        return t[:um.start()], um.group(1)
    return t, ""


def parse_decimal_for_rounding(tok: str) -> tuple[bool, str, Decimal, int, bool] | None:
    """Return (is_neg, unit, Decimal_val, decimal_exp, has_decimal_point) or None."""
    num_str, unit = split_unit(tok)
    if not num_str:
        return None
    is_neg = num_str.startswith("-")
    mant = num_str.split("e", 1)[0].split("E", 1)[0]
    has_dp = "." in mant
    try:
        dec = Decimal(num_str)
    except InvalidOperation:
        return None
    exp = dec.as_tuple().exponent
    if not isinstance(exp, int):
        return None
    return is_neg, unit, dec, exp, has_dp


def build_supp_rounding_index(supp_tokens: set[str]) -> dict[tuple[bool, str], list[tuple[str, Decimal, int]]]:
    idx: dict[tuple[bool, str], list[tuple[str, Decimal, int]]] = {}
    for tok in sorted(supp_tokens):
        parsed = parse_decimal_for_rounding(tok)
        if not parsed:
            continue
        is_neg, unit, dec, exp, _ = parsed
        idx.setdefault((is_neg, unit), []).append((tok, dec, exp))
    return idx


def find_higher_precision_supp_matches(
    tok: str,
    supp_index: dict[tuple[bool, str], list[tuple[str, Decimal, int]]],
) -> list[str]:
    """
    Match a removed decimal token against all strictly higher-precision values in `--supp`
    with identical sign and unit (e.g. `-0.0089` <-> `-0.00891`, `65.4%` <-> `65.42%`),
    ordered by numeric proximity so Layer B sees every candidate when multiple values round
    to the same display precision. Rejects bare integers, bare powers of 10, zero, and
    1-significant-digit decimals (`0.5`, `0.05`).
    """
    parsed = parse_decimal_for_rounding(tok)
    if not parsed:
        return []
    is_neg, unit, tok_dec, tok_exp, has_dp = parsed
    if not has_dp or tok_dec == 0:
        return []
    sig_digits = len(tok_dec.as_tuple().digits)
    # Count non-leading significant digits (Decimal.as_tuple().digits has no leading zeros for nonzero)
    if sig_digits < 2:
        return []
    try:
        quant = Decimal(1).scaleb(tok_exp)
    except DecimalException:
        return []
    matches: list[tuple[Decimal, str]] = []
    for cand_tok, cand_dec, cand_exp in supp_index.get((is_neg, unit), ()):
        if cand_exp >= tok_exp:
            continue
        try:
            if (
                cand_dec.quantize(quant, rounding=ROUND_HALF_UP) == tok_dec
                or cand_dec.quantize(quant, rounding=ROUND_HALF_EVEN) == tok_dec
            ):
                matches.append((abs(cand_dec - tok_dec), cand_tok))
        except DecimalException:
            continue
    matches.sort(key=lambda x: (x[0], x[1]))
    return [tok_str for _, tok_str in matches]


def _build_rk_index(nums: dict[str, list[str]]) -> tuple[Counter[str], dict[str, list[str]]]:
    rk_counts: Counter[str] = Counter()
    rk_ctxs: dict[str, list[str]] = {}
    for t, ctxs in nums.items():
        rk = relaxed_key(t)
        rk_counts[rk] += len(ctxs)
        rk_ctxs.setdefault(rk, []).extend(ctxs)
    return rk_counts, rk_ctxs


def _build_rk_windows(win_map: dict[str, list[str]]) -> dict[str, list[str]]:
    rk_wins: dict[str, list[str]] = {}
    for t, wins in win_map.items():
        rk_wins.setdefault(relaxed_key(t), []).extend(wins)
    return rk_wins


_LEXICAL_STOPWORDS = frozenset({
    "that", "this", "with", "from", "were", "have", "been", "into", "over", "than",
    "then", "when", "where", "which", "while", "also", "more", "most", "each", "both",
    "across", "after", "before", "between", "under", "within", "without", "using",
    "used", "show", "shown", "shows", "showed", "results", "result", "table", "tables",
    "note", "notes", "supplementary", "supporting", "extended", "data", "figure", "figures",
    "panel", "panels", "main", "text", "methods", "section", "sections", "about", "only",
    "still", "even", "just", "some", "such", "their", "these", "those", "there", "here",
    "what", "other", "same", "different", "well", "very", "much", "many", "less", "near",
    "true", "false", "versus", "compared", "comparison", "reached", "achieved", "remained",
    "yielded", "gave", "found", "observed", "measured", "reported", "confirmed", "dropped",
    "rose", "fell", "increased", "decreased", "higher", "lower", "fold", "percent",
    "percentage", "points", "significant", "significantly", "value", "values", "total",
})

_LEXICAL_STAT_ACRS = frozenset({
    "AUC", "CI", "FDR", "SD", "SE", "SEM", "OR", "RR", "HR", "IQR", "ROC", "PRC",
    "MSE", "MAE", "CV", "DF", "NS", "NA", "ND", "NR", "BH", "OLS", "GLM", "LMM",
    "MLE", "AIC", "BIC", "VIF", "ICC", "MAD", "STD", "VAR", "AVG", "MIN", "MAX",
    "SUM", "LOG", "EXP", "FIG", "TAB", "SUP", "REF", "EQ", "ED",
})


def _stem_lexical_word(w: str) -> str:
    if len(w) > 5 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        return w[:-1]
    return w


def _lexical_tokens(window: str) -> set[str]:
    """Extract content-bearing lexical tokens from a ±10-word window (excluding stopwords & generic stat acronyms)."""
    if not window:
        return set()
    cleaned = ci._HTML_ANY_TAG_RE.sub(" ", ci.TEMPLATE_TOKEN_RE.sub(" ", window))
    cleaned = re.sub(r"[`*_~|<>()\[\]{}]+", " ", cleaned)
    toks: set[str] = set()
    for w in re.findall(r"[a-z]{4,}", cleaned.lower()):
        if w in _LEXICAL_STOPWORDS:
            continue
        st = _stem_lexical_word(w)
        if st not in _LEXICAL_STOPWORDS:
            toks.add(st)
    for acr in re.findall(r"\b[A-Z][A-Z0-9]{1,5}\b", cleaned):
        if sum(1 for ch in acr if ch.isalpha()) >= 2 and acr not in _LEXICAL_STAT_ACRS:
            toks.add(acr)
    for ident in re.findall(r"\b[a-z]{2,}\d+[a-z0-9]*\b", cleaned.lower()):
        if ident not in _LEXICAL_STOPWORDS:
            toks.add(ident)
    return toks


def has_zero_lexical_overlap(main_windows: list[str], target_windows: list[str]) -> bool:
    """Return True when at least one side has lexical content tokens and the ±10-word windows share zero lexical tokens."""
    main_toks: set[str] = set()
    for w in main_windows:
        main_toks |= _lexical_tokens(w)
    tgt_toks: set[str] = set()
    for w in target_windows:
        tgt_toks |= _lexical_tokens(w)
    if not main_toks and not tgt_toks:
        return False
    return len(main_toks & tgt_toks) == 0


def _word_window_in_lines(lines: list[str], line_idx: int, start: int, end: int, radius: int = 10) -> str:
    """Return a ±`radius`-word window around `lines[line_idx][start:end]`, peeking into wrapped paragraph neighbors."""
    line = lines[line_idx]
    left_words = line[:start].split()
    right_words = line[end:].split()
    is_table_or_list = line.lstrip().startswith(("|", "-", "*", "+"))
    if not is_table_or_list:
        li = line_idx - 1
        while len(left_words) < radius and li >= 0:
            prev = lines[li].strip()
            if not prev or prev.startswith(("#", "|", ">", "-", "*", "+")):
                break
            left_words = prev.split() + left_words
            li -= 1
        ri = line_idx + 1
        while len(right_words) < radius and ri < len(lines):
            nxt = lines[ri].strip()
            if not nxt or nxt.startswith(("#", "|", ">", "-", "*", "+")):
                break
            right_words = right_words + nxt.split()
            ri += 1
    left_slice = left_words[-radius:] if radius > 0 else []
    right_slice = right_words[:radius] if radius > 0 else []
    mid = line[start:end].strip()
    return " ".join([*left_slice, mid, *right_slice]).strip()


def _extract_numbers_and_windows(
    text: str,
    word_radius: int = 10,
) -> tuple[dict[str, list[str]], dict[str, list[str]], list[str]]:
    """Single-pass extractor returning `(contexts_by_tok, windows_by_tok, preprocessed_lines)`."""
    lines = preprocess_for_numbers(text).splitlines()
    ctxs: dict[str, list[str]] = {}
    wins: dict[str, list[str]] = {}
    for idx, line in enumerate(lines):
        if line.lstrip().startswith("#"):
            continue
        for m in SCI_RE.finditer(line):
            raw = m.group(0).strip()
            norm = normalize_token(raw)
            if not norm or norm in ("-", "+"):
                continue
            start = max(0, m.start() - 35)
            end = min(len(line), m.end() + 35)
            ctxs.setdefault(norm, []).append(line[start:end].strip())
            if word_radius > 0:
                wins.setdefault(norm, []).append(_word_window_in_lines(lines, idx, m.start(), m.end(), radius=word_radius))
    return ctxs, wins, lines


def _extract_files_numbers_and_windows(
    texts: list[str],
    word_radius: int = 10,
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    merged_ctxs: dict[str, list[str]] = {}
    merged_wins: dict[str, list[str]] = {}
    for text in texts:
        ctxs, wins, _ = _extract_numbers_and_windows(text, word_radius=word_radius)
        for tok, c_list in ctxs.items():
            merged_ctxs.setdefault(tok, []).extend(c_list)
        for tok, w_list in wins.items():
            merged_wins.setdefault(tok, []).extend(w_list)
    return merged_ctxs, merged_wins


def _normalize_ic_scalar(raw_val: object) -> str:
    """Normalize a single numeric value from an IC resolution entry using audit_numbers' exact tokenizer."""
    if isinstance(raw_val, bool) or raw_val is None:
        return ""
    s = str(raw_val).strip()
    if not s:
        return ""
    extracted = extract_numbers_with_context(s)
    if len(extracted) == 1:
        return next(iter(extracted))
    nt = normalize_token(s)
    return nt if (nt and parse_decimal_for_rounding(nt) is not None) else ""


def _lookup_registry_key(registry: object, key: str) -> tuple[bool, object]:
    """Resolve exact or slash/dot-delimited key path inside a JSON numbers registry."""
    if not isinstance(registry, (dict, list)) or not key:
        return False, None
    if isinstance(registry, dict) and key in registry:
        return True, registry[key]
    # Prefer `/` when present so keys containing dots (`models/v1.2/auroc`, `fig1/cutoff_0.05`) resolve cleanly.
    seps = [s for s in ("/", ".") if s in key]
    for sep in seps:
        cur: object = registry
        ok = True
        for part in key.split(sep):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            elif isinstance(cur, list) and part.isdigit() and 0 <= int(part) < len(cur):
                cur = cur[int(part)]
            else:
                ok = False
                break
        if ok:
            return True, cur
    return False, None


def _add_pct_scaled(toks: set[str], num_str: str) -> None:
    try:
        d = Decimal(num_str)
        if abs(d) <= 1:
            pct = normalize_token(str((d * Decimal(100)).normalize()))
            if pct:
                toks.add(f"{pct}%")
    except DecimalException:
        pass


def _collect_registry_tokens(val: object) -> set[str]:
    """Collect normalized numeric tokens (and percentage-scaled forms) from a registry JSON leaf or subtree."""
    toks: set[str] = set()
    if isinstance(val, bool) or val is None:
        return toks
    if isinstance(val, (int, float)):
        s = str(val)
        n = normalize_token(s)
        if n:
            toks.add(n)
            _add_pct_scaled(toks, s)
        return toks
    if isinstance(val, str):
        for t in extract_numbers_with_context(val):
            toks.add(t)
        nt = normalize_token(val.strip())
        if nt and parse_decimal_for_rounding(nt) is not None:
            toks.add(nt)
            num_s, unit = split_unit(nt)
            if num_s and not unit:
                _add_pct_scaled(toks, num_s)
        return toks
    if isinstance(val, dict):
        for v in val.values():
            toks |= _collect_registry_tokens(v)
        return toks
    if isinstance(val, list):
        for item in val:
            toks |= _collect_registry_tokens(item)
        return toks
    return toks


def _registry_value_matches_token(reg_val: object, new_tok: str) -> bool:
    """Return True if `new_tok` matches `reg_val` (exact, relaxed, scalar-without-unit, or higher-precision rounding)."""
    cand_toks = _collect_registry_tokens(reg_val)
    if not cand_toks:
        return False
    new_rk = relaxed_key(new_tok)
    new_num, new_unit = split_unit(new_tok)
    new_num_rk = relaxed_key(new_num) if new_num else ""
    cand_rks = {relaxed_key(c) for c in cand_toks}
    if new_tok in cand_toks or new_rk in cand_rks:
        return True
    # Allow unitless scalar in registry (e.g. `84.2`) to match unit-bearing display token (`84.2%`, `3.4x`)
    if new_unit and new_num_rk in cand_rks:
        return True
    # Allow higher-precision registry value to match rounded display token (both with unit and unitless scalar)
    cand_round_idx = build_supp_rounding_index(cand_toks)
    if find_higher_precision_supp_matches(new_tok, cand_round_idx):
        return True
    if new_unit and new_num and find_higher_precision_supp_matches(new_num, cand_round_idx):
        return True
    return False


def _parse_ic_token_field(
    raw_val: object,
    *,
    allow_null: bool,
    rid: str,
    field_name: str,
) -> tuple[str | list[str] | None, list[str]]:
    """Parse an IC resolution `old` or `new` field (scalar, non-empty list, or `None` when `allow_null=True`)."""
    if raw_val is None:
        if allow_null:
            return None, []
        raise ValueError(f"IC resolution '{rid}' must provide a non-empty '{field_name}'.")
    if isinstance(raw_val, bool):
        raise ValueError(f"IC resolution '{rid}' has invalid boolean '{field_name}' value ({raw_val!r}).")
    if isinstance(raw_val, list):
        if not raw_val:
            raise ValueError(f"IC resolution '{rid}' has empty list for '{field_name}'.")
        toks: list[str] = []
        for elem in raw_val:
            if isinstance(elem, bool) or elem is None or not str(elem).strip():
                raise ValueError(f"IC resolution '{rid}' has invalid element in '{field_name}': {elem!r}.")
            tok = _normalize_ic_scalar(elem)
            if not tok:
                raise ValueError(f"IC resolution '{rid}' has unparseable numeric token in '{field_name}': {elem!r}.")
            toks.append(tok)
        return toks, toks
    if not str(raw_val).strip():
        raise ValueError(f"IC resolution '{rid}' must provide a non-empty '{field_name}'.")
    tok = _normalize_ic_scalar(raw_val)
    if not tok:
        raise ValueError(f"IC resolution '{rid}' has unparseable numeric token ({field_name}={raw_val!r}).")
    return tok, [tok]


def load_and_verify_ic_resolutions(
    resolutions_path: str,
    registry_path: str | None = None,
) -> tuple[list[dict], list[dict]]:
    """
    Load `--ic-resolutions` JSON entries (`id`, `old`, `new`, `registry_key`) and verify each `new`
    against `--numbers-registry` if supplied. Supports `old: null` (clarifying additions; requires
    `--numbers-registry` verification) and list-valued `old`/`new` arrays (e.g. 1-to-many splits).
    Returns `(accepted, rejected)`. Raises `ValueError` or `OSError` on missing/malformed files.
    """
    raw_res = json.loads(load_text(resolutions_path))
    if isinstance(raw_res, dict) and isinstance(raw_res.get("resolutions"), list):
        entries = raw_res["resolutions"]
    elif isinstance(raw_res, list):
        entries = raw_res
    else:
        raise ValueError("IC resolutions JSON must be a list of objects or {'resolutions': [...]}.")

    registry_obj: object | None = None
    if registry_path:
        registry_obj = json.loads(load_text(registry_path))

    accepted: list[dict] = []
    rejected: list[dict] = []
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"IC resolution entry #{idx} must be a JSON object.")
        rid = str(entry.get("id", "")).strip()
        rkey = str(entry.get("registry_key", "")).strip()
        if not rid or not rkey or "old" not in entry or "new" not in entry:
            raise ValueError(
                f"IC resolution entry #{idx} must provide non-empty 'id', 'registry_key', 'old' (scalar, list, or null), and 'new' (scalar or list)."
            )
        old_disp, old_toks = _parse_ic_token_field(entry.get("old"), allow_null=True, rid=rid, field_name="old")
        new_disp, new_toks = _parse_ic_token_field(entry.get("new"), allow_null=False, rid=rid, field_name="new")
        old_rks = [relaxed_key(t) for t in old_toks]
        new_rks = [relaxed_key(t) for t in new_toks]
        rec: dict = {
            "id": rid,
            "old": old_disp,
            "new": new_disp,
            "old_tokens": old_toks,
            "new_tokens": new_toks,
            "old_rk": old_rks[0] if old_rks else None,
            "new_rk": new_rks[0],
            "old_rks": old_rks,
            "new_rks": new_rks,
            "registry_key": rkey,
            "registry_verified": False,
        }
        if not old_toks and registry_obj is None:
            rec["reason"] = "old: null (addition-only IC resolution) requires --numbers-registry verification"
            rejected.append(rec)
            continue
        if registry_obj is not None:
            found_key, reg_val = _lookup_registry_key(registry_obj, rkey)
            if not found_key:
                rec["reason"] = f"registry_key '{rkey}' not found in --numbers-registry"
                rejected.append(rec)
                continue
            mismatched = [nt for nt in new_toks if not _registry_value_matches_token(reg_val, nt)]
            if mismatched:
                m_lbl = ", ".join(repr(x) for x in mismatched)
                rec["reason"] = f"new value(s) {m_lbl} do not match registry['{rkey}'] = {reg_val!r}"
                rejected.append(rec)
                continue
            rec["registry_verified"] = True
        accepted.append(rec)
    return accepted, rejected


def _pool_match_cands(
    rep_tok: str,
    rk: str,
    prec_cands: list[str],
    pool_nums: dict[str, list[str]],
    pool_rk_counts: Counter[str],
    pool_round_index: dict[tuple[bool, str], list[tuple[str, Decimal, int]]] | None,
) -> tuple[bool, list[str]]:
    """Return `(exact_or_rk_hit, higher_precision_matches)` against one provenance pool."""
    in_exact = rep_tok in pool_nums or pool_rk_counts[rk] > 0
    hp: list[str] = []
    if not in_exact and pool_round_index:
        seen: set[str] = set()
        for ct in prec_cands:
            for m in find_higher_precision_supp_matches(ct, pool_round_index):
                if m not in seen:
                    seen.add(m)
                    hp.append(m)
    return in_exact, hp


def _pick_ic_for_old(
    ic_by_old_rk: dict[str, list[dict]] | None,
    rk: str,
    present_new_rks: set[str],
) -> dict | None:
    """Return a matching IC resolution for removed `rk` ONLY when its replacement `new_rk`(s) actually exist."""
    if not ic_by_old_rk:
        return None
    val = ic_by_old_rk.get(rk)
    if not val:
        return None
    recs = [val] if isinstance(val, dict) else val
    for rec in recs:
        req_rks = rec.get("new_rks") or ([rec["new_rk"]] if rec.get("new_rk") else [])
        if req_rks and all(nrk in present_new_rks for nrk in req_rks):
            return rec
    return None


def find_partial_count_drops(
    old_text: str,
    new_text: str,
    old_nums: dict[str, list[str]],
    new_nums: dict[str, list[str]],
    supp_nums: dict[str, list[str]],
    old_supp_nums: dict[str, list[str]] | None,
    supp_round_index: dict[tuple[bool, str], list[tuple[str, Decimal, int]]] | None = None,
    archive_nums: dict[str, list[str]] | None = None,
    old_archive_nums: dict[str, list[str]] | None = None,
    archive_round_index: dict[tuple[bool, str], list[tuple[str, Decimal, int]]] | None = None,
    figspec_nums: dict[str, list[str]] | None = None,
    figspec_round_index: dict[tuple[bool, str], list[tuple[str, Decimal, int]]] | None = None,
    supp_windows: dict[str, list[str]] | None = None,
    archive_windows: dict[str, list[str]] | None = None,
    figspec_windows: dict[str, list[str]] | None = None,
    ic_resolved_old_rks: dict[str, list[dict]] | None = None,
    old_clean_lines: list[str] | None = None,
    new_clean_lines: list[str] | None = None,
) -> list[dict]:
    """
    Catch silent drops of repeated tokens (e.g. `19 phyla`, `103 phyla`) that survive
    set-based diffing because the same numeral still appears elsewhere in `--new`.
    """
    old_lines = old_clean_lines if old_clean_lines is not None else preprocess_for_numbers(old_text).splitlines()
    new_lines = new_clean_lines if new_clean_lines is not None else preprocess_for_numbers(new_text).splitlines()
    new_full_text = "\n".join(new_lines)

    hunk_contexts: dict[str, list[tuple[int, str, bool, str]]] = {}  # (line, ctx, absent_from_full_new, win10)
    sm = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag not in ("replace", "delete"):
            continue
        old_hunk_counts: Counter[str] = Counter()
        old_hunk_locs: dict[str, list[tuple[int, str, str, str]]] = {}
        for offset, line in enumerate(old_lines[i1:i2]):
            if line.lstrip().startswith("#"):
                continue
            for m in SCI_RE.finditer(line):
                norm = normalize_token(m.group(0).strip())
                if not norm or norm in ("-", "+"):
                    continue
                start = max(0, m.start() - 35)
                end = min(len(line), m.end() + 35)
                win = line[max(0, m.start() - 12):min(len(line), m.end() + 12)]
                win10 = _word_window_in_lines(old_lines, i1 + offset, m.start(), m.end(), radius=10)
                rk_h = relaxed_key(norm)
                old_hunk_counts[rk_h] += 1
                old_hunk_locs.setdefault(rk_h, []).append((i1 + offset + 1, line[start:end].strip(), win, win10))
        new_hunk_joined = "\n".join(new_lines[j1:j2])
        new_hunk_counts: Counter[str] = Counter()
        for line in new_lines[j1:j2]:
            if line.lstrip().startswith("#"):
                continue
            for m in SCI_RE.finditer(line):
                norm = normalize_token(m.group(0).strip())
                if norm and norm not in ("-", "+"):
                    new_hunk_counts[relaxed_key(norm)] += 1
        for rk_h, c_old in old_hunk_counts.items():
            if c_old > new_hunk_counts.get(rk_h, 0):
                locs = old_hunk_locs[rk_h]
                changed = [loc for loc in locs if loc[2] not in new_hunk_joined]
                chosen = changed if changed else locs
                hunk_contexts.setdefault(rk_h, []).extend(
                    (ln, ctx, win not in new_full_text, win10) for ln, ctx, win, win10 in chosen
                )

    old_rk_counts: Counter[str] = Counter()
    old_rk_toks: dict[str, list[str]] = {}
    for t, ctxs in old_nums.items():
        rk = relaxed_key(t)
        old_rk_counts[rk] += len(ctxs)
        old_rk_toks.setdefault(rk, []).append(t)
    new_rk_counts, _ = _build_rk_index(new_nums)
    supp_rk_counts, supp_rk_ctxs = _build_rk_index(supp_nums)
    old_supp_rk_counts = _build_rk_index(old_supp_nums)[0] if old_supp_nums is not None else None
    arch_dict = archive_nums or {}
    arch_rk_counts, arch_rk_ctxs = _build_rk_index(arch_dict)
    old_arch_rk_counts = _build_rk_index(old_archive_nums)[0] if old_archive_nums is not None else None
    fs_dict = figspec_nums or {}
    fs_rk_counts, fs_rk_ctxs = _build_rk_index(fs_dict)

    supp_rk_wins = _build_rk_windows(supp_windows) if supp_windows else {}
    arch_rk_wins = _build_rk_windows(archive_windows) if archive_windows else {}
    fs_rk_wins = _build_rk_windows(figspec_windows) if figspec_windows else {}
    present_new_rks = set(new_rk_counts) | set(supp_rk_counts) | set(arch_rk_counts) | set(fs_rk_counts)

    pool_specs = [
        ("supp", supp_nums, supp_rk_counts, supp_rk_ctxs, supp_round_index, supp_windows or {}, supp_rk_wins),
        ("archive", arch_dict, arch_rk_counts, arch_rk_ctxs, archive_round_index, archive_windows or {}, arch_rk_wins),
        ("figure_spec", fs_dict, fs_rk_counts, fs_rk_ctxs, figspec_round_index, figspec_windows or {}, fs_rk_wins),
    ]

    drops = []
    for rk in sorted(old_rk_counts):
        c_old = old_rk_counts[rk]
        c_new = new_rk_counts.get(rk, 0)
        if c_new == 0 or c_old <= c_new:
            continue
        drop_n = c_old - c_new
        supp_delta: int | None = (supp_rk_counts[rk] - old_supp_rk_counts[rk]) if old_supp_rk_counts is not None else None
        arch_delta: int | None = (arch_rk_counts[rk] - old_arch_rk_counts[rk]) if old_arch_rk_counts is not None else None
        absorbed = max(0, supp_delta or 0) + max(0, arch_delta or 0)
        if (supp_delta is not None or arch_delta is not None) and drop_n <= absorbed:
            continue
        cands = sorted(old_rk_toks[rk])
        rep_tok = next(
            (t for t in cands if len(old_nums[t]) > len(new_nums.get(t, []))),
            cands[0],
        )
        raw_locs = hunk_contexts.get(rk, [])
        non_moved = [(ln, ctx, w10) for ln, ctx, absent, w10 in raw_locs if absent]
        ordered_locs = non_moved if non_moved else [(ln, ctx, w10) for ln, ctx, _, w10 in raw_locs]
        dedup_locs: list[tuple[int, str]] = []
        drop_win10s: list[str] = []
        seen_loc: set[tuple[int, str]] = set()
        for ln, c, w10 in ordered_locs:
            pair = (ln, c)
            if pair not in seen_loc:
                seen_loc.add(pair)
                dedup_locs.append(pair)
                if w10:
                    drop_win10s.append(w10)
        line_no, ctx = dedup_locs[0] if dedup_locs else (0, old_nums[rep_tok][0])
        if not drop_win10s:
            drop_win10s = [ctx]

        prec_cands = sorted(cands, key=lambda t: (-len(t), t))
        pool_hits: dict[str, tuple[bool, list[str]]] = {}
        matched_pool: str | None = None
        matched_tok: str | None = None
        matched_wins: list[str] = []
        supp_ctxs: list[str] = []
        for pname, pnums, prk_cnts, prk_ctxs, prnd, pwins, prk_wins in pool_specs:
            in_ex, hp = _pool_match_cands(rep_tok, rk, prec_cands, pnums, prk_cnts, prnd)
            pool_hits[pname] = (in_ex, hp)
            if matched_pool is None and (in_ex or hp):
                matched_pool = pname
                if in_ex:
                    supp_ctxs = prk_ctxs.get(rk, [])[:3]
                    matched_tok = rep_tok
                    matched_wins = prk_wins.get(rk, []) or supp_ctxs
                else:
                    supp_ctxs = [pnums[m][0] for m in hp[:3] if m in pnums]
                    matched_tok = hp[0]
                    matched_wins = [w for m in hp for w in pwins.get(m, [])] or supp_ctxs

        in_supp_flag = pool_hits["supp"][0] or bool(pool_hits["supp"][1])
        in_arch_flag = pool_hits["archive"][0] or bool(pool_hits["archive"][1])
        in_fs_flag = pool_hits["figure_spec"][0] or bool(pool_hits["figure_spec"][1])
        hp_matches = pool_hits["supp"][1]
        arch_hp = pool_hits["archive"][1]
        fs_hp = pool_hits["figure_spec"][1]
        lex_warn = bool(matched_pool and matched_wins and has_zero_lexical_overlap(drop_win10s, matched_wins))
        ic_rec = _pick_ic_for_old(ic_resolved_old_rks, rk, present_new_rks)

        drop_rec = {
            "token": rep_tok,
            "old_count": c_old,
            "new_count": c_new,
            "in_supp": in_supp_flag,
            "in_archive": in_arch_flag,
            "in_figure_spec": in_fs_flag,
            "not_in_supp": not (in_supp_flag or in_arch_flag),
            "supp_higher_match": hp_matches[0] if hp_matches else None,
            "supp_higher_matches": hp_matches,
            "archive_higher_matches": arch_hp,
            "figure_spec_higher_matches": fs_hp,
            "supp_delta": supp_delta,
            "archive_delta": arch_delta,
            "line": line_no,
            "context": ctx,
            "locations": [{"line": ln, "context": c} for ln, c in dedup_locs],
            "supp_contexts": supp_ctxs,
            "lexical_overlap_warning": lex_warn,
            "matched_pool": matched_pool,
            "matched_token": matched_tok,
        }
        if ic_rec is not None:
            drop_rec["ic_resolved"] = True
            drop_rec["ic_resolution_id"] = ic_rec["id"]
            drop_rec["ic_registry_key"] = ic_rec["registry_key"]
            drop_rec["ic_registry_verified"] = ic_rec["registry_verified"]
        drops.append(drop_rec)
    drops.sort(key=lambda d: (d["in_supp"] or d["in_archive"], d["in_figure_spec"], d["supp_higher_match"] is None, d["token"]))
    return drops


def relaxed_key(tok: str) -> str:
    """Exact format-invariant key preserving full precision, sign, extreme exponents, and unit class."""
    t, unit = split_unit(tok)
    try:
        with localcontext() as ctx:
            ctx.prec = 50
            ctx.Emin = -999999
            ctx.Emax = 999999
            dec = Decimal(t)
            if dec == 0:
                return f"0{unit}"
            norm = dec.normalize()
            if norm == 0:
                return f"{t}{unit}"
            return f"{norm}{unit}"
    except DecimalException:
        return f"{t}{unit}"


def _precision_sig(tok: str) -> tuple[int, int] | None:
    """Return `(significant_digit_count, exponent)` for exact decimal precision checks (`0.50` != `0.5`, `1e-5` == `0.00001`)."""
    num_str, _ = split_unit(tok)
    if not num_str:
        return None
    try:
        dt = Decimal(num_str).as_tuple()
    except InvalidOperation:
        return None
    if not isinstance(dt.exponent, int):
        return None
    return len(dt.digits), dt.exponent


def extract_numbers_with_context(text: str) -> dict[str, list[str]]:
    return _extract_numbers_and_windows(text, word_radius=0)[0]


def iter_paragraphs(text: str, body_only: bool = False) -> list[str]:
    """Paragraph extractor delegated directly to sibling `check_integrity.iter_paragraphs` (zero drift)."""
    return [para for _, para in ci.iter_paragraphs(text, body_only=body_only)]


def _is_nontrivial_stat_token(tok: str) -> bool:
    """True for decimals, scientific notation, unit-bearing values, or large counts (>=100) worth collision-checking."""
    num_str, unit = split_unit(tok)
    if "." in num_str or "e" in num_str or "E" in num_str or bool(unit):
        return True
    try:
        return abs(Decimal(num_str)) >= 100
    except InvalidOperation:
        return False


def prose_metrics(text: str, body_only: bool = False) -> dict:
    paras = iter_paragraphs(text, body_only=body_only)
    total_words = 0
    total_parens = 0
    content_parens = 0
    sent_lens: list[int] = []
    for para in paras:
        clean_p = strip_urls_and_links(para)
        for s in split_sentences(clean_p):
            w = count_words(s)
            if w == 0:
                continue
            all_p = re.findall(r"\(([^)]*)\)", s)
            total_words += w
            total_parens += len(all_p)
            content_parens += sum(1 for inner in all_p if not is_structural_paren(inner))
            sent_lens.append(w)

    return {
        "words": total_words,
        "parentheticals": total_parens,
        "content_parentheticals": content_parens,
        "sentences": len(sent_lens),
        "max_sentence_words": max(sent_lens) if sent_lens else 0,
        "sentences_gt_60w": sum(1 for n in sent_lens if n > 60),
    }


def _are_rounding_compatible(
    a_dec: Decimal,
    a_exp: int,
    b_dec: Decimal,
    b_exp: int,
) -> bool:
    """Return True if two same-sign decimals are equal or one is a valid HALF_UP/HALF_EVEN rounding of the other."""
    if a_dec == b_dec:
        return True
    if a_exp == b_exp:
        return False
    if a_exp > b_exp:
        lo_dec, lo_exp, hi_dec = a_dec, a_exp, b_dec
    else:
        lo_dec, lo_exp, hi_dec = b_dec, b_exp, a_dec
    try:
        quant = Decimal(1).scaleb(lo_exp)
        return (
            hi_dec.quantize(quant, rounding=ROUND_HALF_UP) == lo_dec
            or hi_dec.quantize(quant, rounding=ROUND_HALF_EVEN) == lo_dec
        )
    except DecimalException:
        return False


def _token_matches_registry_pool(
    tok: str,
    reg_toks: set[str],
    reg_rks: set[str],
    reg_round_idx: dict[tuple[bool, str], list[tuple[str, Decimal, int]]],
) -> bool:
    """Return True if `tok` matches any value in a pre-indexed numbers registry."""
    if not reg_toks:
        return False
    rk = relaxed_key(tok)
    if tok in reg_toks or rk in reg_rks:
        return True
    num_s, unit = split_unit(tok)
    if unit and num_s and relaxed_key(num_s) in reg_rks:
        return True
    if find_higher_precision_supp_matches(tok, reg_round_idx):
        return True
    if unit and num_s and find_higher_precision_supp_matches(num_s, reg_round_idx):
        return True
    return False


def run_cross_doc_audit(
    draft_text: str,
    supp_texts: list[str],
    registry_obj: object | None = None,
) -> dict:
    """
    Pre-flight cross-document IC scanner comparing a draft (`--new`) against companion Supplement(s)
    (`--supp`) and optional `--numbers-registry`. Surfaces non-blocking `[CROSS-DOC-IC]` advisories:
      - `sign_flips`: unmatched draft decimal vs opposite-sign Supplement decimal of comparable
        magnitude (<=35% relative magnitude gap) sharing >=2 content lexical tokens.
      - `near_miss_decimals`: unmatched draft decimal vs same-sign Supplement decimal (same unit,
        not rounding-compatible, <=5% relative difference) sharing >=2 content lexical tokens.
      - `draft_only_stats`: non-trivial decimal/unit-bearing draft tokens absent from both
        `--supp` and `--numbers-registry`.
    """
    draft_nums, draft_wins, _ = _extract_numbers_and_windows(draft_text, word_radius=12)
    supp_nums, supp_wins = _extract_files_numbers_and_windows(supp_texts, word_radius=12)

    draft_rks = {relaxed_key(t) for t in draft_nums}
    supp_rks = {relaxed_key(t) for t in supp_nums}
    supp_round_idx = build_supp_rounding_index(set(supp_nums))
    draft_round_idx = build_supp_rounding_index(set(draft_nums))

    reg_toks = _collect_registry_tokens(registry_obj) if registry_obj is not None else set()
    reg_rks = {relaxed_key(t) for t in reg_toks}
    reg_round_idx = build_supp_rounding_index(reg_toks) if reg_toks else {}

    def _norm_lex(window: str) -> set[str]:
        return {t.lower() for t in _lexical_tokens(window)}

    # Pre-index Supplement decimals by unit for fast pairwise comparison.
    supp_by_unit: dict[str, list[tuple[str, str, bool, Decimal, int, list[tuple[str, set[str]]]]]] = {}
    for s_tok in sorted(supp_nums):
        s_parsed = parse_decimal_for_rounding(s_tok)
        if not s_parsed:
            continue
        s_neg, s_unit, s_dec, s_exp, s_has_dp = s_parsed
        if not s_has_dp or s_dec == 0 or len(s_dec.as_tuple().digits) < 2:
            continue
        s_rk = relaxed_key(s_tok)
        s_wlex = [(w, _norm_lex(w)) for w in supp_wins.get(s_tok, supp_nums[s_tok])]
        supp_by_unit.setdefault(s_unit, []).append((s_tok, s_rk, s_neg, s_dec, s_exp, s_wlex))

    sign_flips: list[dict] = []
    near_miss_decimals: list[dict] = []
    draft_only_stats: list[dict] = []

    for d_tok in sorted(draft_nums):
        d_rk = relaxed_key(d_tok)
        in_supp = (
            d_tok in supp_nums
            or d_rk in supp_rks
            or bool(find_higher_precision_supp_matches(d_tok, supp_round_idx))
        )
        if in_supp:
            continue

        d_parsed = parse_decimal_for_rounding(d_tok)
        in_reg = (
            _token_matches_registry_pool(d_tok, reg_toks, reg_rks, reg_round_idx)
            if registry_obj is not None
            else False
        )
        if d_parsed and _is_nontrivial_stat_token(d_tok) and (d_parsed[4] or d_parsed[1]):
            if not in_reg:
                draft_only_stats.append({
                    "token": d_tok,
                    "context": draft_nums[d_tok][0],
                })

        if not d_parsed or not supp_by_unit:
            continue
        d_neg, d_unit, d_dec, d_exp, d_has_dp = d_parsed
        if not d_has_dp or d_dec == 0 or len(d_dec.as_tuple().digits) < 2:
            continue

        d_wlex = [(w, _norm_lex(w)) for w in draft_wins.get(d_tok, draft_nums[d_tok])]
        abs_d = abs(d_dec)
        best_flip: tuple[int, Decimal, dict] | None = None
        best_near: tuple[int, Decimal, dict] | None = None

        for s_tok, s_rk, s_neg, s_dec, s_exp, s_wlex in supp_by_unit.get(d_unit, ()):
            # Skip Supplement tokens that already appear in the draft (prevents range-endpoint false matches)
            if s_rk in draft_rks:
                continue
            # Skip valid rounding in the reverse direction (draft higher precision than Supplement)
            if d_neg == s_neg and _are_rounding_compatible(d_dec, d_exp, s_dec, s_exp):
                continue
            abs_s = abs(s_dec)
            denom = max(abs_d, abs_s)
            if denom == 0:
                continue
            is_flip = (d_neg != s_neg) and (abs(abs_d - abs_s) / denom <= Decimal("0.35"))
            rel_diff = abs(d_dec - s_dec) / denom
            is_near = (d_neg == s_neg) and (Decimal(0) < rel_diff <= Decimal("0.05"))
            if not (is_flip or is_near):
                continue
            # Also ignore Supplement token if it validly rounds to some OTHER draft token
            if is_near and find_higher_precision_supp_matches(s_tok, draft_round_idx):
                continue

            best_ov = 0
            best_shared: list[str] = []
            best_dw = ""
            best_sw = ""
            for dw, dt in d_wlex:
                if not dt:
                    continue
                for sw, st in s_wlex:
                    if not st:
                        continue
                    shared = dt & st
                    if len(shared) > best_ov:
                        best_ov = len(shared)
                        best_shared = sorted(shared)
                        best_dw = dw
                        best_sw = sw
            if best_ov < 2:
                continue

            mag_gap = abs(abs_d - abs_s) / denom
            cand_rec = {
                "tag": "CROSS-DOC-IC",
                "kind": "sign_flip" if is_flip else "near_miss_decimal",
                "draft_token": d_tok,
                "supp_token": s_tok,
                "shared_tokens": best_shared,
                "overlap_count": best_ov,
                "relative_diff": round(float(mag_gap if is_flip else rel_diff), 4),
                "draft_context": draft_nums[d_tok][0],
                "supp_context": supp_nums[s_tok][0],
                "draft_window": best_dw,
                "supp_window": best_sw,
            }
            if registry_obj is not None:
                cand_rec["draft_in_registry"] = in_reg
                cand_rec["supp_in_registry"] = _token_matches_registry_pool(s_tok, reg_toks, reg_rks, reg_round_idx)

            if is_flip:
                if best_flip is None or (-best_ov, mag_gap) < (-best_flip[0], best_flip[1]):
                    best_flip = (best_ov, mag_gap, cand_rec)
            elif is_near:
                if best_near is None or (-best_ov, rel_diff) < (-best_near[0], best_near[1]):
                    best_near = (best_ov, rel_diff, cand_rec)

        if best_flip is not None:
            sign_flips.append(best_flip[2])
        if best_near is not None:
            near_miss_decimals.append(best_near[2])

    sign_flips.sort(key=lambda r: (-r["overlap_count"], r["relative_diff"], r["draft_token"]))
    near_miss_decimals.sort(key=lambda r: (-r["overlap_count"], r["relative_diff"], r["draft_token"]))
    return {
        "mode": "cross_doc_audit",
        "draft_unique_numeric_tokens": len(draft_nums),
        "supp_unique_numeric_tokens": len(supp_nums),
        "registry_enabled": registry_obj is not None,
        "sign_flips_count": len(sign_flips),
        "sign_flips": sign_flips,
        "near_miss_decimals_count": len(near_miss_decimals),
        "near_miss_decimals": near_miss_decimals,
        "draft_only_stats_count": len(draft_only_stats),
        "draft_only_stats": draft_only_stats,
    }


def main() -> int:
    ci._configure_utf8_stdio()
    ap = argparse.ArgumentParser(description="Audit prose density and numeric conservation.")
    ap.add_argument("--old", default=None, help="Before file path or git:<rev>:<path> (required unless --cross-doc-audit is set)")
    ap.add_argument("--new", required=True, help="After file path or git:<rev>:<path>")
    ap.add_argument("--supp", action="append", default=[], help="Companion supplementary file(s) (valid archive target for Main/Methods retention)")
    ap.add_argument("--old-supp", action="append", default=[], help="Optional baseline supplementary file(s) for multiset diffing")
    ap.add_argument("--archive", action="append", default=[], help="Optional non-submitted archive file(s) holding approved cut/reserved findings (e.g. CUT_FINDINGS.md)")
    ap.add_argument("--old-archive", action="append", default=[], help="Optional baseline archive file(s) if CUT_FINDINGS.md existed before this run (allows restoring cut numbers)")
    ap.add_argument(
        "--figure-spec",
        action="append",
        default=[],
        help="Optional companion FIGURE_SPEC.md or spec file(s) added as an explicit provenance pool (tagged separately in reports)",
    )
    ap.add_argument(
        "--ic-resolutions",
        default=None,
        help="Optional JSON path of audited intentional reconciliations ({id, old, new, registry_key} entries; old may be null with --numbers-registry, old/new may be scalar or list)",
    )
    ap.add_argument(
        "--numbers-registry",
        default=None,
        help="Optional verified numeric registry JSON (e.g. numbers.json) used to verify `new` values in --ic-resolutions or cross-check --cross-doc-audit",
    )
    ap.add_argument(
        "--cross-doc-audit",
        action="store_true",
        help="Opt-in pre-flight cross-document IC scanner comparing --new against --supp (and optional --numbers-registry) for sign-flipped matches, near-miss decimals in shared lexical context, and draft-only stats (non-blocking [CROSS-DOC-IC] advisories; --old not required)",
    )
    ap.add_argument(
        "--old-is-archive",
        action="store_true",
        help="Strip archive date/restore metadata lines from --old and --new (use when auditing a pre-existing modified CUT_FINDINGS.md)",
    )
    ap.add_argument(
        "--strict-conservation",
        action="store_true",
        help="Exit 1 if any removed number is unaccounted (neither in --new, --supp, --archive, --figure-spec, nor verified --ic-resolutions)",
    )
    ap.add_argument(
        "--strict-partial-drops",
        action="store_true",
        help="Exit 1 if any partial occurrence drop is absent from --supp and --archive (NOT in supp) and not whitelisted via --ic-resolutions",
    )
    ap.add_argument(
        "--strict-no-add",
        action="store_true",
        help="Exit 1 if any unaccounted drop, unwhitelisted new/mutated number, sig-fig change, or unarchived (NOT in supp/archive) partial occurrence drop appears",
    )
    ap.add_argument(
        "--strict-architect",
        action="store_true",
        help="Exit 1 if any unaccounted drop OR any novel added/mutated number not present in --supp/--old-supp/--old-archive/--figure-spec/draft-rounding/--ic-resolutions appears",
    )
    ap.add_argument("--show-all", action="store_true", help="Print all higher-precision matches, Supplement contexts, and partial count drops")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args()

    if args.cross_doc_audit:
        if not args.supp and not args.numbers_registry:
            ap.error("--cross-doc-audit requires at least one --supp file (or --numbers-registry)")
        reg_obj: object | None = None
        if args.numbers_registry:
            try:
                reg_obj = json.loads(load_text(args.numbers_registry))
            except Exception as exc:
                print(f"ERROR: failed to load --numbers-registry: {exc}", file=sys.stderr)
                return 2
        draft_text = load_text(args.new)
        supp_texts = [load_text(p) for p in args.supp]
        cd_report = run_cross_doc_audit(draft_text, supp_texts, registry_obj=reg_obj)
        if args.json:
            print(json.dumps(cd_report, indent=2))
        else:
            print("=== Cross-Document IC Pre-Flight Audit (non-blocking advisories) ===")
            print(
                f"Scanned: {cd_report['draft_unique_numeric_tokens']} draft tokens vs "
                f"{cd_report['supp_unique_numeric_tokens']} supplement tokens"
                + (" (+ numbers registry)" if cd_report["registry_enabled"] else "")
            )
            limit = None if args.show_all else 20
            for hdr, key in (
                ("[CROSS-DOC-IC] Sign-flip candidates", "sign_flips"),
                ("[CROSS-DOC-IC] Near-miss decimal candidates", "near_miss_decimals"),
            ):
                rows = cd_report[key]
                print(f"\n{hdr}: {len(rows)}")
                for item in rows[:limit]:
                    sh = ", ".join(item["shared_tokens"][:6])
                    reg_tag = ""
                    if cd_report["registry_enabled"]:
                        reg_tag = f" [in_reg: draft={item['draft_in_registry']}, supp={item['supp_in_registry']}]"
                    print(
                        f"  [CROSS-DOC-IC] {item['draft_token']} <-> {item['supp_token']} "
                        f"(shared: {sh}; rel={item['relative_diff']:.4f}){reg_tag}"
                    )
                    print(f"      draft: ...{item['draft_context']}...")
                    print(f"      supp:  ...{item['supp_context']}...")
                if limit is not None and len(rows) > limit:
                    print(f"  (+{len(rows) - limit} more; pass --show-all for all)")
            d_only = cd_report["draft_only_stats"]
            print(f"\n[CROSS-DOC-IC] Draft-only stats absent from --supp{'/registry' if cd_report['registry_enabled'] else ''}: {len(d_only)}")
            for item in d_only[: (None if args.show_all else 15)]:
                print(f"  - {item['token']:14s} | ...{item['context']}...")
            if not args.show_all and len(d_only) > 15:
                print(f"  (+{len(d_only) - 15} more; pass --show-all for all)")
        return 0

    if not args.old:
        ap.error("--old is required unless --cross-doc-audit is set")

    ic_accepted: list[dict] = []
    ic_rejected: list[dict] = []
    if args.ic_resolutions:
        try:
            ic_accepted, ic_rejected = load_and_verify_ic_resolutions(args.ic_resolutions, args.numbers_registry)
        except Exception as exc:
            print(f"ERROR: failed to load --ic-resolutions: {exc}", file=sys.stderr)
            return 2
    elif args.numbers_registry:
        try:
            json.loads(load_text(args.numbers_registry))
        except Exception as exc:
            print(f"ERROR: failed to load --numbers-registry: {exc}", file=sys.stderr)
            return 2

    ic_by_old_rk: dict[str, list[dict]] = {}
    ic_by_new_rk: dict[str, list[dict]] = {}
    ic_exact_pairs: set[tuple[str, str]] = set()
    for rec in ic_accepted:
        for ork in rec["old_rks"]:
            ic_by_old_rk.setdefault(ork, []).append(rec)
        for nrk in rec["new_rks"]:
            ic_by_new_rk.setdefault(nrk, []).append(rec)
        for ot in rec["old_tokens"]:
            for nt in rec["new_tokens"]:
                ic_exact_pairs.add((ot, nt))

    old_text = load_text(args.old)
    new_text = load_text(args.new)
    supp_texts = [load_text(p) for p in args.supp]
    old_supp_texts = [load_text(p) for p in args.old_supp] if args.old_supp else None
    archive_texts = [load_text(p) for p in args.archive]
    old_archive_texts = [load_text(p) for p in args.old_archive] if args.old_archive else None
    figspec_texts = [load_text(p) for p in args.figure_spec]

    old_metrics = prose_metrics(old_text, body_only=False)
    new_metrics = prose_metrics(new_text, body_only=False)
    old_body_metrics = prose_metrics(old_text, body_only=True)
    new_body_metrics = prose_metrics(new_text, body_only=True)

    old_eff_text = _ARCHIVE_DATE_META_RE.sub(" ", old_text) if args.old_is_archive else old_text
    new_eff_text = _ARCHIVE_DATE_META_RE.sub(" ", new_text) if args.old_is_archive else new_text
    # Strip provenance date/restore metadata lines from archives so dates never mask dropped draft numbers
    archive_clean_texts = [_ARCHIVE_DATE_META_RE.sub(" ", t) for t in archive_texts]
    old_archive_clean_texts = (
        [_ARCHIVE_DATE_META_RE.sub(" ", t) for t in old_archive_texts]
        if old_archive_texts is not None
        else None
    )

    old_nums, old_wins, old_clean_lines = _extract_numbers_and_windows(old_eff_text, word_radius=10)
    new_nums, new_wins, new_clean_lines = _extract_numbers_and_windows(new_eff_text, word_radius=10)
    supp_nums, supp_wins = _extract_files_numbers_and_windows(supp_texts, word_radius=10)
    old_supp_nums, old_supp_wins = (
        _extract_files_numbers_and_windows(old_supp_texts, word_radius=10)
        if old_supp_texts is not None
        else (None, {})
    )
    archive_nums, archive_wins = _extract_files_numbers_and_windows(archive_clean_texts, word_radius=10)
    old_archive_nums, old_archive_wins = (
        _extract_files_numbers_and_windows(old_archive_clean_texts, word_radius=10)
        if old_archive_clean_texts is not None
        else (None, {})
    )
    figspec_nums, figspec_wins = _extract_files_numbers_and_windows(figspec_texts, word_radius=10)

    new_rk_wins = _build_rk_windows(new_wins)
    supp_rk_wins = _build_rk_windows(supp_wins)
    old_supp_rk_wins = _build_rk_windows(old_supp_wins)
    archive_rk_wins = _build_rk_windows(archive_wins)
    old_archive_rk_wins = _build_rk_windows(old_archive_wins)
    figspec_rk_wins = _build_rk_windows(figspec_wins)

    supp_rk_counts, supp_rk_ctxs = _build_rk_index(supp_nums)
    archive_rk_counts, archive_rk_ctxs = _build_rk_index(archive_nums)
    old_archive_rk_counts, old_archive_rk_ctxs = (
        _build_rk_index(old_archive_nums) if old_archive_nums is not None else (None, {})
    )
    figspec_rk_counts, figspec_rk_ctxs = _build_rk_index(figspec_nums)
    old_supp_rk_counts: Counter[str] | None = None
    old_supp_rk_ctxs: dict[str, list[str]] = {}
    old_supp_round_index: dict[tuple[bool, str], list[tuple[str, Decimal, int]]] = {}
    if old_supp_nums is not None:
        old_supp_rk_counts, old_supp_rk_ctxs = _build_rk_index(old_supp_nums)
        old_supp_round_index = build_supp_rounding_index(set(old_supp_nums))
    old_archive_round_index = build_supp_rounding_index(set(old_archive_nums)) if old_archive_nums is not None else {}
    supp_round_index = build_supp_rounding_index(set(supp_nums))
    archive_round_index = build_supp_rounding_index(set(archive_nums)) if archive_nums else {}
    figspec_round_index = build_supp_rounding_index(set(figspec_nums)) if figspec_nums else {}
    old_draft_round_index = build_supp_rounding_index(set(old_nums))

    removed_exact = sorted(set(old_nums) - set(new_nums))
    equivalent_in_new = []
    sigfig_changes = []
    old_by_rk: dict[str, list[str]] = {}
    for ot in old_nums:
        old_by_rk.setdefault(relaxed_key(ot), []).append(ot)
    new_by_rk: dict[str, list[str]] = {}
    for nt in new_nums:
        new_by_rk.setdefault(relaxed_key(nt), []).append(nt)
    old_relaxed = set(old_by_rk)
    new_relaxed = set(new_by_rk)
    supp_relaxed = set(supp_rk_counts)
    old_supp_relaxed = set(old_supp_rk_counts) if old_supp_rk_counts is not None else set()
    archive_relaxed = set(archive_rk_counts)
    old_archive_relaxed = set(old_archive_rk_counts) if old_archive_rk_counts is not None else set()
    figspec_relaxed = set(figspec_rk_counts)
    # Catch BOTH full (`0.50 -> 0.5`) and partial (`2x 0.50 -> 1x 0.50 + 1x 0.5`) significant-figure shifts
    for rk in sorted(set(old_by_rk) & set(new_by_rk)):
        old_psigs: Counter[tuple[int, int]] = Counter()
        old_psig_toks: dict[tuple[int, int], list[str]] = {}
        for ot in old_by_rk[rk]:
            psig = _precision_sig(ot)
            if psig is not None:
                old_psigs[psig] += len(old_nums[ot])
                old_psig_toks.setdefault(psig, []).append(ot)
        new_psigs: Counter[tuple[int, int]] = Counter()
        new_psig_toks: dict[tuple[int, int], list[str]] = {}
        for nt in new_by_rk[rk]:
            psig = _precision_sig(nt)
            if psig is not None:
                new_psigs[psig] += len(new_nums[nt])
                new_psig_toks.setdefault(psig, []).append(nt)
        dec_psigs = [ps for ps, cnt in old_psigs.items() if cnt > new_psigs.get(ps, 0)]
        inc_psigs = [ps for ps, cnt in new_psigs.items() if cnt > old_psigs.get(ps, 0)]
        if dec_psigs and inc_psigs:
            inc_toks = sorted({nt for ps in inc_psigs for nt in new_psig_toks[ps]})
            for ps in sorted(dec_psigs):
                rep_tok = sorted(old_psig_toks[ps])[0]
                sf_item = {
                    "old_token": rep_tok,
                    "new_tokens": inc_toks,
                    "old_count": old_psigs[ps],
                    "new_count": new_psigs.get(ps, 0),
                    "context": old_nums[rep_tok][0],
                }
                if any((ot, nt) in ic_exact_pairs for ot in old_psig_toks[ps] for nt in inc_toks):
                    sf_item["ic_resolved"] = True
                sigfig_changes.append(sf_item)

    lexical_collision_warnings: list[dict] = []
    archived_in_supp = []
    archived_in_supp_details = []
    archived_in_supp_rounded = []
    archived_in_cut = []
    archived_in_cut_rounded = []
    archived_in_figure_spec = []
    archived_in_figure_spec_details = []
    archived_in_figure_spec_rounded = []
    ic_resolved_removed = []
    unaccounted = []

    def _record_collision(kind: str, tok: str, matched_tok: str, pool: str, main_ctx: str, matched_ctx: str) -> None:
        lexical_collision_warnings.append({
            "kind": kind,
            "token": tok,
            "matched_token": matched_tok,
            "pool": pool,
            "main_context": main_ctx,
            "matched_context": matched_ctx,
        })

    def _record_ic_removed(tok: str, ic_rec: dict) -> None:
        ic_resolved_removed.append({
            "token": tok,
            "id": ic_rec["id"],
            "old": ic_rec["old"],
            "new": ic_rec["new"],
            "registry_key": ic_rec["registry_key"],
            "registry_verified": ic_rec["registry_verified"],
            "context": old_nums[tok][0],
        })

    # Ordered archive provenance pools for removed draft tokens: (pool_id, nums, relaxed, rk_counts, old_rk_counts, rk_ctxs, rk_wins, wins, round_idx, exact_toks_out, exact_details_out, rounded_out, key_prefix, ctx_limit, delta_key, include_rounded_ctxs_list)
    removed_pools = [
        ("supp", supp_nums, supp_relaxed, supp_rk_counts, old_supp_rk_counts, supp_rk_ctxs, supp_rk_wins, supp_wins, supp_round_index, archived_in_supp, archived_in_supp_details, archived_in_supp_rounded, "supp", 3, "supp_delta", True),
        ("archive", archive_nums, archive_relaxed, archive_rk_counts, old_archive_rk_counts, archive_rk_ctxs, archive_rk_wins, archive_wins, archive_round_index, None, archived_in_cut, archived_in_cut_rounded, "archive", 2, "archive_delta", False),
        ("figure_spec", figspec_nums, figspec_relaxed, figspec_rk_counts, None, figspec_rk_ctxs, figspec_rk_wins, figspec_wins, figspec_round_index, archived_in_figure_spec, archived_in_figure_spec_details, archived_in_figure_spec_rounded, "figure_spec", 3, None, True),
    ]
    bundle_new_rks = new_relaxed | supp_relaxed | archive_relaxed | figspec_relaxed

    for tok in removed_exact:
        rk = relaxed_key(tok)
        main_w = old_wins.get(tok, old_nums[tok])
        if rk in new_relaxed:
            equivalent_in_new.append(tok)
            tgt_w = new_rk_wins.get(rk, [])
            if tgt_w and has_zero_lexical_overlap(main_w, tgt_w):
                matched_toks = new_by_rk.get(rk, [tok])
                _record_collision(
                    "equivalent_in_new", tok, matched_toks[0], "new_draft",
                    old_nums[tok][0], new_nums[matched_toks[0]][0] if matched_toks[0] in new_nums else "",
                )
            continue
        ic_in_new = _pick_ic_for_old(ic_by_old_rk, rk, new_relaxed)
        if ic_in_new is not None:
            _record_ic_removed(tok, ic_in_new)
            continue
        matched_any_pool = False
        for (
            pool_id, p_nums, p_relaxed, p_rk_counts, p_old_rk_counts, p_rk_ctxs, p_rk_wins, p_wins,
            p_round_idx, exact_toks_out, exact_details_out, rounded_out, kpref, ctx_lim, delta_key, with_ctxs_list,
        ) in removed_pools:
            kind_base = "archived_in_cut" if pool_id == "archive" else f"archived_in_{pool_id}"
            if tok in p_nums or rk in p_relaxed:
                if exact_toks_out is not None:
                    exact_toks_out.append(tok)
                tgt_w = p_rk_wins.get(rk, [])
                lex_warn = bool(tgt_w and has_zero_lexical_overlap(main_w, tgt_w))
                p_ctxs = p_rk_ctxs.get(rk, [])[:ctx_lim]
                rec: dict = {
                    "token": tok,
                    "old_context": old_nums[tok][0],
                    f"{kpref}_contexts": p_ctxs,
                    "lexical_overlap_warning": lex_warn,
                }
                if delta_key is not None:
                    rec[delta_key] = (p_rk_counts[rk] - p_old_rk_counts[rk]) if p_old_rk_counts is not None else None
                exact_details_out.append(rec)
                if lex_warn:
                    _record_collision(kind_base, tok, tok, pool_id, old_nums[tok][0], p_ctxs[0] if p_ctxs else "")
                matched_any_pool = True
                break
            hp = find_higher_precision_supp_matches(tok, p_round_idx) if p_round_idx else []
            if hp:
                tgt_w = [w for m in hp for w in p_wins.get(m, [])]
                lex_warn = bool(tgt_w and has_zero_lexical_overlap(main_w, tgt_w))
                ctx0 = p_nums[hp[0]][0] if hp[0] in p_nums else ""
                r_rec: dict = {
                    "token": tok,
                    f"{kpref}_match": hp[0],
                    f"{kpref}_matches": hp,
                    f"{kpref}_context": ctx0,
                    "lexical_overlap_warning": lex_warn,
                }
                if with_ctxs_list:
                    r_rec[f"{kpref}_contexts"] = [{"match": m, "context": p_nums[m][0]} for m in hp if m in p_nums]
                rounded_out.append(r_rec)
                if lex_warn:
                    _record_collision(f"{kind_base}_rounded", tok, hp[0], pool_id, old_nums[tok][0], ctx0)
                matched_any_pool = True
                break
        if matched_any_pool:
            continue
        # Only whitelist an IC removal when its verified replacement actually exists somewhere in the audited bundle.
        ic_in_bundle = _pick_ic_for_old(ic_by_old_rk, rk, bundle_new_rks)
        if ic_in_bundle is not None:
            _record_ic_removed(tok, ic_in_bundle)
        else:
            unaccounted.append({"token": tok, "context": old_nums[tok][0]})

    added_exact = sorted(set(new_nums) - set(old_nums))
    added_novel = []
    for tok in added_exact:
        rk = relaxed_key(tok)
        if rk in old_relaxed:
            continue
        # When --old-supp is supplied (e.g. paper-architect), require provenance strictly from BASELINE
        # --old-supp (blocking co-fabrication into both draft_new and supp_new); fall back to --supp only
        # when --old-supp is omitted (read-only companion mode in /paper-polish).
        item: dict = {"token": tok, "in_supp": False, "in_figure_spec": False, "context": new_nums[tok][0]}
        pool_name: str | None = None
        matched_tok_name = tok
        matched_w: list[str] = []
        matched_ctx_disp = ""

        def _set_collision_target(p_name: str, m_tok: str, m_w: list[str], m_ctx: str) -> None:
            nonlocal pool_name, matched_tok_name, matched_w, matched_ctx_disp
            if pool_name is None:
                pool_name, matched_tok_name, matched_w, matched_ctx_disp = p_name, m_tok, m_w, m_ctx

        def _match_added_pool(
            p_name: str,
            p_nums: dict[str, list[str]],
            p_relaxed: set[str],
            p_rk_ctxs: dict[str, list[str]],
            p_rk_wins: dict[str, list[str]],
            p_wins: dict[str, list[str]],
            p_round_idx: dict[tuple[bool, str], list[tuple[str, Decimal, int]]],
            kpref: str,
            flags: tuple[str, ...],
        ) -> bool:
            in_ex = bool(p_nums) and (tok in p_nums or rk in p_relaxed)
            hp = [] if (in_ex or not p_round_idx) else find_higher_precision_supp_matches(tok, p_round_idx)
            if not (in_ex or hp):
                return False
            for fl in flags:
                item[fl] = True
            if in_ex:
                ctxs_p = p_rk_ctxs.get(rk, [])[:2]
                item[f"{kpref}_contexts"] = ctxs_p
                _set_collision_target(p_name, tok, p_rk_wins.get(rk, []), (ctxs_p or [""])[0])
            else:
                item[f"{kpref}_higher_match"] = hp[0]
                item[f"{kpref}_higher_matches"] = hp
                ctxs_p = [p_nums[m][0] for m in hp[:2] if m in p_nums]
                item[f"{kpref}_contexts"] = ctxs_p
                _set_collision_target(p_name, hp[0], [w for m in hp for w in p_wins.get(m, [])], (ctxs_p or [""])[0])
            return True

        if old_supp_nums is not None:
            _match_added_pool(
                "old_supp", old_supp_nums, old_supp_relaxed, old_supp_rk_ctxs, old_supp_rk_wins,
                old_supp_wins, old_supp_round_index, "supp", ("in_supp", "from_old_supp"),
            )
        else:
            _match_added_pool(
                "supp", supp_nums, supp_relaxed, supp_rk_ctxs, supp_rk_wins,
                supp_wins, supp_round_index, "supp", ("in_supp",),
            )
        if not item["in_supp"] and old_archive_nums is not None:
            _match_added_pool(
                "old_archive", old_archive_nums, old_archive_relaxed, old_archive_rk_ctxs, old_archive_rk_wins,
                old_archive_wins, old_archive_round_index, "archive", ("from_old_archive",),
            )
        _match_added_pool(
            "figure_spec", figspec_nums, figspec_relaxed, figspec_rk_ctxs, figspec_rk_wins,
            figspec_wins, figspec_round_index, "figure_spec", ("in_figure_spec",),
        )

        if not (item["in_supp"] or item.get("from_old_archive") or item["in_figure_spec"]) and old_draft_round_index:
            d_hp = find_higher_precision_supp_matches(tok, old_draft_round_index)
            if d_hp:
                item["from_old_draft_rounded"] = True
                item["draft_higher_match"] = d_hp[0]
                item["draft_higher_matches"] = d_hp
                _set_collision_target(
                    "old_draft", d_hp[0], [w for m in d_hp for w in old_wins.get(m, [])],
                    old_nums[d_hp[0]][0] if d_hp[0] in old_nums else "",
                )

        ic_cands = ic_by_new_rk.get(rk, [])
        ic_rec = next(
            (r for r in ic_cands if not r["old_rks"] or any(ork in old_relaxed for ork in r["old_rks"])),
            ic_cands[0] if ic_cands else None,
        )
        if ic_rec is not None:
            item["ic_resolved"] = True
            item["ic_resolution_id"] = ic_rec["id"]
            item["ic_registry_key"] = ic_rec["registry_key"]
            item["ic_registry_verified"] = ic_rec["registry_verified"]

        new_w = new_wins.get(tok, new_nums[tok])
        if pool_name and matched_w and has_zero_lexical_overlap(new_w, matched_w):
            item["lexical_overlap_warning"] = True
            _record_collision(f"added_in_{pool_name}", tok, matched_tok_name, pool_name, new_nums[tok][0], matched_ctx_disp)
        added_novel.append(item)

    partial_drops = find_partial_count_drops(
        old_eff_text,
        new_eff_text,
        old_nums,
        new_nums,
        supp_nums,
        old_supp_nums,
        supp_round_index,
        archive_nums=archive_nums if archive_nums else None,
        old_archive_nums=old_archive_nums,
        archive_round_index=archive_round_index if archive_round_index else None,
        figspec_nums=figspec_nums if figspec_nums else None,
        figspec_round_index=figspec_round_index if figspec_round_index else None,
        supp_windows=supp_wins if supp_wins else None,
        archive_windows=archive_wins if archive_wins else None,
        figspec_windows=figspec_wins if figspec_wins else None,
        ic_resolved_old_rks=ic_by_old_rk if ic_by_old_rk else None,
        old_clean_lines=old_clean_lines,
        new_clean_lines=new_clean_lines,
    )
    for d_item in partial_drops:
        if d_item.get("lexical_overlap_warning"):
            lexical_collision_warnings.append({
                "kind": f"partial_drop_in_{d_item.get('matched_pool') or 'other'}",
                "token": d_item["token"],
                "matched_token": d_item.get("matched_token") or d_item["token"],
                "pool": d_item.get("matched_pool") or "other",
                "main_context": d_item["context"],
                "matched_context": (d_item.get("supp_contexts") or [""])[0],
            })

    partial_drops_not_in_supp = [d for d in partial_drops if d.get("not_in_supp") and not d.get("ic_resolved")]
    partial_drops_in_supp_count = sum(1 for d in partial_drops if d.get("in_supp"))

    report = {
        "before": {**old_metrics, "unique_numeric_tokens": len(old_nums)},
        "after": {**new_metrics, "unique_numeric_tokens": len(new_nums)},
        "body_before": old_body_metrics,
        "body_after": new_body_metrics,
        "delta": {
            "words": new_metrics["words"] - old_metrics["words"],
            "body_words": new_body_metrics["words"] - old_body_metrics["words"],
            "parentheticals": new_metrics["parentheticals"] - old_metrics["parentheticals"],
            "content_parentheticals": new_metrics["content_parentheticals"] - old_metrics["content_parentheticals"],
            "body_parentheticals": new_body_metrics["parentheticals"] - old_body_metrics["parentheticals"],
            "body_content_parentheticals": new_body_metrics["content_parentheticals"] - old_body_metrics["content_parentheticals"],
            "unique_numeric_tokens": len(new_nums) - len(old_nums),
        },
        "conservation": {
            "supp_archive_enabled": bool(args.supp),
            "figure_spec_enabled": bool(args.figure_spec),
            "removed_from_main_exact": len(removed_exact),
            "present_in_main_relaxed": len(equivalent_in_new),
            "sigfig_changes_count": len(sigfig_changes),
            "sigfig_changes": sigfig_changes,
            "archived_in_supp": len(archived_in_supp),
            "archived_in_supp_details": archived_in_supp_details,
            "archived_in_supp_rounded_count": len(archived_in_supp_rounded),
            "archived_in_supp_rounded": archived_in_supp_rounded,
            "archived_in_cut": len(archived_in_cut),
            "archived_in_cut_details": archived_in_cut,
            "archived_in_cut_rounded_count": len(archived_in_cut_rounded),
            "archived_in_cut_rounded": archived_in_cut_rounded,
            "archived_in_figure_spec": len(archived_in_figure_spec),
            "archived_in_figure_spec_details": archived_in_figure_spec_details,
            "archived_in_figure_spec_rounded_count": len(archived_in_figure_spec_rounded),
            "archived_in_figure_spec_rounded": archived_in_figure_spec_rounded,
            "ic_resolved_removed_count": len(ic_resolved_removed),
            "ic_resolved_removed": ic_resolved_removed,
            "ic_resolutions_rejected_count": len(ic_rejected),
            "ic_resolutions_rejected": ic_rejected,
            "unaccounted_count": len(unaccounted),
            "unaccounted": unaccounted,
            "added_or_mutated_count": len(added_novel),
            "added_or_mutated": added_novel,
            "partial_count_drops_count": len(partial_drops),
            "partial_count_drops": partial_drops,
            "partial_drops_not_in_supp_count": len(partial_drops_not_in_supp),
            "partial_drops_not_in_supp": partial_drops_not_in_supp,
            "partial_drops_in_supp_count": partial_drops_in_supp_count,
            "lexical_collision_warnings_count": len(lexical_collision_warnings),
            "lexical_collision_warnings": lexical_collision_warnings,
        },
    }

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        b, a, d, c = report["before"], report["after"], report["delta"], report["conservation"]
        bb, ba = report["body_before"], report["body_after"]
        print("=== Density Summary ===")
        print(f"Body words (excl. Methods/Legends): {bb['words']:,} -> {ba['words']:,} ({d['body_words']:+,})")
        print(
            f"Body parentheticals (content/tot):  "
            f"{bb['content_parentheticals']}/{bb['parentheticals']} -> "
            f"{ba['content_parentheticals']}/{ba['parentheticals']} ({d['body_content_parentheticals']:+d}/{d['body_parentheticals']:+d})"
        )
        print(f"Body max sentence (>60w):           {bb['max_sentence_words']}w ({bb['sentences_gt_60w']}) -> {ba['max_sentence_words']}w ({ba['sentences_gt_60w']})")
        print(f"Full file words:                    {b['words']:,} -> {a['words']:,} ({d['words']:+,})")
        print(f"Unique numeric tokens:              {b['unique_numeric_tokens']} -> {a['unique_numeric_tokens']} ({d['unique_numeric_tokens']:+d})")
        print("\n=== Numeric Conservation ===")
        print(f"Removed from main (exact):   {c['removed_from_main_exact']}")
        print(f"  Format/rounding in main:   {c['present_in_main_relaxed']}")
        if c.get("sigfig_changes"):
            print(f"  Sig-fig changes (review!): {c['sigfig_changes_count']}")
            for item in c["sigfig_changes"]:
                ic_s = " [IC resolved]" if item.get("ic_resolved") else ""
                print(f"    ~ {item['old_token']:14s} -> {', '.join(item['new_tokens'])}{ic_s} | ...{item['context']}...")
        def _print_pool_exact(details: list[dict], ctx_key: str, tag: str, delta_key: str | None = None, require_ctxs: bool = False) -> None:
            if not (args.show_all and details):
                return
            for item in details:
                if delta_key is not None and item.get(delta_key) is not None and item[delta_key] > 0:
                    continue
                if delta_key is not None and not _is_nontrivial_stat_token(item["token"]):
                    continue
                if require_ctxs and not item.get(ctx_key):
                    continue
                lw = " [COLLISION WARN: 0 lexical overlap]" if item.get("lexical_overlap_warning") else ""
                print(f"    = {item['token']:14s}{lw} | old: ...{item['old_context']}...")
                for sc in item.get(ctx_key, [])[:2]:
                    print(f"      {'':14s}   {tag}: ...{sc}...")

        def _fmt_hp_list(hp_list: list[str]) -> str:
            shown_hp = ", ".join(hp_list if args.show_all else hp_list[:3])
            if not args.show_all and len(hp_list) > 3:
                shown_hp += f", +{len(hp_list) - 3} more"
            return shown_hp

        print(f"  Archived in supplement:    {c['archived_in_supp']}")
        _print_pool_exact(c["archived_in_supp_details"], "supp_contexts", "supp", delta_key="supp_delta", require_ctxs=True)
        print(f"  Archived in supp (higher): {c['archived_in_supp_rounded_count']}")
        if c["archived_in_supp_rounded"]:
            r_limit = None if args.show_all else 10
            c_limit = None if args.show_all else 3
            for item in c["archived_in_supp_rounded"][:r_limit]:
                ctxs = item.get("supp_contexts") or [{"match": item["supp_match"], "context": item.get("supp_context", "")}]
                first = ctxs[0]
                s_ctx = f" | supp: ...{first['context']}..." if first.get("context") else ""
                lw = " [COLLISION WARN: 0 lexical overlap]" if item.get("lexical_overlap_warning") else ""
                print(f"    ~ {item['token']:14s} -> {first['match']}{lw}{s_ctx}")
                for extra in ctxs[1:c_limit]:
                    e_ctx = f" | supp: ...{extra['context']}..." if extra.get("context") else ""
                    print(f"      {'':14s}    {extra['match']}{e_ctx}")
                if c_limit is not None and len(ctxs) > c_limit:
                    print(f"      {'':14s}    (+{len(ctxs) - c_limit} more; pass --show-all for all)")
        for enabled, exact_lbl, rnd_lbl, c_key, d_key, r_cnt_key, r_key, kpref, tag, d_delta in (
            (args.archive, "Archived in cut file:     ", "Archived in cut (higher): ", "archived_in_cut", "archived_in_cut_details", "archived_in_cut_rounded_count", "archived_in_cut_rounded", "archive", "cut", "archive_delta"),
            (args.figure_spec, "Archived in figure spec:  ", "Archived in figspec (hi): ", "archived_in_figure_spec", "archived_in_figure_spec_details", "archived_in_figure_spec_rounded_count", "archived_in_figure_spec_rounded", "figure_spec", "figspec", None),
        ):
            if not enabled:
                continue
            print(f"  {exact_lbl} {c[c_key]}")
            _print_pool_exact(c[d_key], f"{kpref}_contexts", tag, delta_key=d_delta)
            if c[r_cnt_key]:
                print(f"  {rnd_lbl} {c[r_cnt_key]}")
                if args.show_all:
                    for item in c[r_key]:
                        p_ctx = f" | {tag}: ...{item[f'{kpref}_context']}..." if item.get(f"{kpref}_context") else ""
                        lw = " [COLLISION WARN: 0 lexical overlap]" if item.get("lexical_overlap_warning") else ""
                        print(f"    ~ {item['token']:14s} -> {item[f'{kpref}_match']}{lw}{p_ctx}")
        if c["ic_resolved_removed_count"]:
            print(f"  Resolved by IC ledger:     {c['ic_resolved_removed_count']}")
            for item in c["ic_resolved_removed"]:
                vtag = "verified" if item["registry_verified"] else "unverified-no-registry"
                new_disp = ", ".join(item["new"]) if isinstance(item["new"], list) else item["new"]
                print(f"    * {item['token']:14s} -> {new_disp} [{item['id']}, key={item['registry_key']}, {vtag}]")
        if c["ic_resolutions_rejected_count"]:
            print(f"  REJECTED IC resolutions:   {c['ic_resolutions_rejected_count']}")
            for item in c["ic_resolutions_rejected"]:
                old_disp = "null" if item["old"] is None else (", ".join(item["old"]) if isinstance(item["old"], list) else item["old"])
                new_disp = ", ".join(item["new"]) if isinstance(item["new"], list) else item["new"]
                print(f"    ! {item['id']} ({old_disp} -> {new_disp}, key={item['registry_key']}): {item['reason']}")
        print(f"  Unaccounted (review!):     {c['unaccounted_count']}")
        for item in c["unaccounted"]:
            print(f"    - {item['token']:14s} | ...{item['context']}...")
        print(f"Added/mutated in main (new): {c['added_or_mutated_count']}")
        for item in c["added_or_mutated"]:
            src = "from old supp" if item.get("from_old_supp") else "in supp"
            if item.get("ic_resolved"):
                vtag = "registry-verified" if item.get("ic_registry_verified") else "unverified"
                tag = f" [IC resolved: {item['ic_resolution_id']}, {item['ic_registry_key']}, {vtag}]"
            elif item.get("in_supp"):
                hi = item.get("supp_higher_match")
                tag = f" [{src} (higher: {hi})]" if hi else f" [{src}]"
            elif item.get("from_old_archive"):
                hi = item.get("archive_higher_match")
                tag = f" [restored from old archive (higher: {hi})]" if hi else " [restored from old archive]"
            elif item.get("in_figure_spec"):
                hi = item.get("figure_spec_higher_match")
                tag = f" [in figure spec (higher: {hi})]" if hi else " [in figure spec]"
            elif item.get("draft_higher_match"):
                tag = f" [rounded from draft (higher: {item['draft_higher_match']})]"
            else:
                tag = ""
            if item.get("lexical_overlap_warning"):
                tag += " [COLLISION WARN: 0 lexical overlap]"
            print(f"    + {item['token']:14s}{tag} | ...{item['context']}...")
            if args.show_all:
                for ck, lbl in (("supp_contexts", "supp"), ("archive_contexts", "archive"), ("figure_spec_contexts", "figspec")):
                    if item.get(ck):
                        for sc in item[ck][:2]:
                            print(f"      {'':14s}   {lbl}: ...{sc}...")
                        break
        if c["partial_count_drops_count"]:
            limit = None if args.show_all else 25
            shown = c["partial_count_drops"][:limit]
            suffix = "" if (args.show_all or len(shown) == c["partial_count_drops_count"]) else f", showing {len(shown)} (pass --show-all for all)"
            print(
                f"Partial occurrence drops (verify, {c['partial_count_drops_count']} total | "
                f"{c['partial_drops_not_in_supp_count']} NOT in supp/archive, "
                f"{c['partial_drops_in_supp_count']} archived in supp{suffix}):"
            )
            for item in shown:
                hp_list = item.get("supp_higher_matches") or ([item["supp_higher_match"]] if item.get("supp_higher_match") else [])
                arch_hp_list = item.get("archive_higher_matches") or []
                fs_hp_list = item.get("figure_spec_higher_matches") or []
                if hp_list:
                    presence = f"in supp (higher: {_fmt_hp_list(hp_list)})"
                elif item["in_supp"]:
                    presence = "in supp"
                elif arch_hp_list:
                    presence = f"in archive (higher: {_fmt_hp_list(arch_hp_list)})"
                elif item.get("in_archive"):
                    presence = "in archive"
                elif fs_hp_list:
                    presence = f"in figure spec (higher: {_fmt_hp_list(fs_hp_list)}; NOT in supp)"
                elif item.get("in_figure_spec"):
                    presence = "in figure spec (NOT in supp)"
                elif item.get("ic_resolved"):
                    presence = f"IC resolved: {item['ic_resolution_id']}"
                else:
                    presence = "NOT in supp"
                deltas: list[str] = []
                if item["supp_delta"] is not None and (item["in_supp"] or not item.get("in_archive")):
                    deltas.append(f"supp {item['supp_delta']:+d}")
                if item.get("archive_delta") is not None and item.get("in_archive"):
                    deltas.append(f"archive {item['archive_delta']:+d}")
                supp_info = f"{presence}, {', '.join(deltas)}" if deltas else presence
                if item.get("lexical_overlap_warning"):
                    supp_info += " [COLLISION WARN: 0 lexical overlap]"
                loc = f"L{item['line']} " if item["line"] else ""
                print(f"    ~ {item['token']:14s} ({item['old_count']}->{item['new_count']}, {supp_info}) | {loc}...{item['context']}...")
                extra_locs = (item.get("locations") or [])[1:]
                if extra_locs:
                    shown_extra = extra_locs if args.show_all else extra_locs[:2]
                    for el in shown_extra:
                        print(f"      {'':14s}   also L{el['line']}: ...{el['context']}...")
                show_supp_ctx = item["in_supp"] and (item["supp_delta"] is None or item["supp_delta"] <= 0)
                show_arch_ctx = (not item["in_supp"]) and item.get("in_archive") and (item.get("archive_delta") is None or item["archive_delta"] <= 0)
                show_fs_ctx = (not item["in_supp"]) and (not item.get("in_archive")) and item.get("in_figure_spec")
                if (
                    args.show_all
                    and (show_supp_ctx or show_arch_ctx or show_fs_ctx)
                    and _is_nontrivial_stat_token(item["token"])
                    and item.get("supp_contexts")
                ):
                    ctx_lbl = "supp" if show_supp_ctx else ("cut" if show_arch_ctx else "figspec")
                    for sc in item["supp_contexts"][:2]:
                        print(f"      {'':14s}   {ctx_lbl}: ...{sc}...")
            if c["partial_drops_not_in_supp_count"]:
                print(
                    f"  WARNING: {c['partial_drops_not_in_supp_count']} partial drop(s) are NOT in --supp/--archive "
                    f"(verify or pass --strict-partial-drops to gate)."
                )
        if c["lexical_collision_warnings_count"]:
            w_limit = None if args.show_all else 15
            print(
                f"\nWARNING: Lexical-overlap collisions (zero ±10w lexical overlap — review for false cross-match!): "
                f"{c['lexical_collision_warnings_count']}"
            )
            for cw in c["lexical_collision_warnings"][:w_limit]:
                print(
                    f"    ! {cw['token']:14s} <-> {cw['matched_token']} [{cw['kind']} / {cw['pool']}] "
                    f"| main: ...{cw['main_context']}... | match: ...{cw['matched_context']}..."
                )
            if w_limit is not None and c["lexical_collision_warnings_count"] > w_limit:
                print(f"    (+{c['lexical_collision_warnings_count'] - w_limit} more; pass --show-all for all)")

    if args.strict_conservation and (unaccounted or ic_rejected):
        return 1
    if args.strict_partial_drops and (partial_drops_not_in_supp or ic_rejected):
        return 1
    if args.strict_architect and (
        unaccounted
        or ic_rejected
        or any(
            not item.get("in_supp")
            and not item.get("from_old_archive")
            and not item.get("in_figure_spec")
            and not item.get("from_old_draft_rounded")
            and not item.get("ic_resolved")
            for item in added_novel
        )
    ):
        return 1
    if args.strict_no_add and (
        unaccounted
        or ic_rejected
        or any(not item.get("ic_resolved") for item in added_novel)
        or any(not item.get("ic_resolved") for item in sigfig_changes)
        or bool(partial_drops_not_in_supp)
    ):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
