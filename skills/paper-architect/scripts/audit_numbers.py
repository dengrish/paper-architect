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
_SIMPLE_UNIT = (
    r"(?:%|pp|PFU|CFU|rpm|IU|min|hrs?|days?|wks?|yrs?|k?Da|[kMG]?Hz|[kMG]?Pa"
    r"|kbp|Mbp|Gbp|kb|Mb|Gb|bp|nt|aa|[kMGT]?eV|dB|[mkMG]W|[munµ]A|[kM]J|k?cal|kN"
    r"|[munpfµ]?mol|[kcdmunpfµ][gLlmMsV]|[kMGT]B|[gLmMsVhK]|[×xXkMB])"
)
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

UNIT_SUFFIX_RE = re.compile(
    rf"((?:%|pp|PFU|CFU|rpm|IU|min|hrs?|days?|wks?|yrs?|k?Da|[kMG]?Hz|[kMG]?Pa"
    rf"|kbp|Mbp|Gbp|kb|Mb|Gb|bp|nt|aa|[kMGT]?eV|dB|[mkMG]W|[munµ]A|[kM]J|k?cal|kN"
    rf"|[munpfµ]?mol|[kcdmunpfµ][gLlmMsV]|[kMGT]B|[gLmMsVhK]|[xkMB])(?:/{_DENOM_UNIT})?)$"
)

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


_UNSIGNED_NUM = r"(?:(?:[1-9]\d{0,2}(?:,\d{3}){1,6}|\d+)(?:\.\d+)?|\.\d+)"
_SCI_NUM_UNSIGNED = rf"(?:10\^[-+]?\d+|{_UNSIGNED_NUM}(?:\s*[×xX]\s*10\^[-+]?\d+|[eE][-+]?\d+)?)"
_SCI_NUM_SIGNED = rf"(?:[-+])?{_SCI_NUM_UNSIGNED}"
_DIST_FOLD_CHAIN_RE = re.compile(
    rf"(?<![A-Za-z0-9.\^])(?<![\^eE][-+])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)"
    rf"{_SCI_NUM_SIGNED}-(?:,\s*{_SCI_NUM_SIGNED}-){{0,12}}(?:,\s*|\s+)(?:and|or|to)\s+{_SCI_NUM_SIGNED}-fold"
    r"(?![A-Za-z0-9]|_{1,2}[A-Za-z0-9]|-[A-Za-z])",
    re.IGNORECASE,
)
_DIST_FOLD_ITEM_RE = re.compile(rf"({_SCI_NUM_SIGNED})-(?=(?:,|\s+(?:and|or|to)\b))", re.IGNORECASE)
# Unspaced ASCII hyphen ranges propagate unambiguous units (avoiding algebraic `1-2x`, `10-3m`).
_HYPHEN_SAFE_SIMPLE_UNIT = (
    r"(?:%|pp|PFU|CFU|rpm|IU|min|hrs?|days?|wks?|yrs?|k?Da|[kMG]?Hz|[kMG]?Pa"
    r"|kbp|Mbp|Gbp|kb|Mb|Gb|bp|nt|aa|[kMGT]?eV|dB|[mkMG]W|[munµ]A|[kM]J|k?cal|kN"
    r"|[munpfµ]?mol|[kcdmunpfµ][gLlmMsV]|[kMGT]B|×)"
)
_HYPHEN_SAFE_UNIT_ALT = rf"(?:{_HYPHEN_SAFE_SIMPLE_UNIT}(?:/{_DENOM_UNIT})?|{_SIMPLE_UNIT}/{_DENOM_UNIT})"

_SCI_EXP_TAIL = rf"(?:\s*[×xX]\s*10\^[-+]?\d+{_UNIT_ALT}?|[eE][-+]?\d+{_UNIT_ALT}?)"
_RANGE_OR_PM_SCI_EXP_RE = re.compile(
    rf"(?<![A-Za-z0-9.\^])(?<![\^eE][-+])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)"
    rf"((?:[-+])?{_UNSIGNED_NUM})\s*(?:([–]|\bto\b)\s*((?:[-+])?{_UNSIGNED_NUM})|([-±])\s*({_UNSIGNED_NUM}))({_SCI_EXP_TAIL})"
    r"(?!(?:[A-Za-z0-9µ]|\.\d|\^[-+]?\d|_{1,2}[A-Za-z0-9]))"
)
_PM_FOLD_RE = re.compile(
    rf"(?<![A-Za-z0-9.\^])(?<![\^eE][-+])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)({_SCI_NUM_SIGNED})\s*±\s*({_SCI_NUM_UNSIGNED})-fold(?![A-Za-z0-9]|_{{1,2}}[A-Za-z0-9]|-[A-Za-z])",
    re.IGNORECASE,
)
_PM_UNIT_RE = re.compile(
    rf"(?<![A-Za-z0-9.\^])(?<![\^eE][-+])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)({_SCI_NUM_SIGNED})\s*±\s*({_SCI_NUM_UNSIGNED})({_UNIT_ALT})(?!(?:\s*10\^|\d|[A-Za-z0-9µ]|\.\d|_{{1,2}}[A-Za-z0-9]))"
)
_RANGE_FOLD_ENDASH_RE = re.compile(
    rf"(?<![A-Za-z0-9.\^])(?<![\^eE][-+])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)({_SCI_NUM_SIGNED})\s*–\s*({_SCI_NUM_SIGNED})-fold(?![A-Za-z0-9]|_{{1,2}}[A-Za-z0-9]|-[A-Za-z])",
    re.IGNORECASE,
)
_RANGE_FOLD_TO_RE = re.compile(
    rf"(?<![A-Za-z0-9.\^])(?<![\^eE][-+])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)({_SCI_NUM_SIGNED})\s+\bto\b\s+({_SCI_NUM_SIGNED})-fold(?![A-Za-z0-9]|_{{1,2}}[A-Za-z0-9]|-[A-Za-z])",
    re.IGNORECASE,
)
_RANGE_FOLD_HYPHEN_RE = re.compile(
    rf"(?<![A-Za-z0-9.\^])(?<![\^eE][-+])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)({_SCI_NUM_SIGNED})-({_SCI_NUM_SIGNED})-fold(?![A-Za-z0-9]|_{{1,2}}[A-Za-z0-9]|-[A-Za-z])",
    re.IGNORECASE,
)
_RANGE_UNIT_ENDASH_RE = re.compile(
    rf"(?<![A-Za-z0-9.\^])(?<![\^eE][-+])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)({_SCI_NUM_SIGNED})\s*–\s*({_SCI_NUM_SIGNED})({_UNIT_ALT})(?!(?:\s*10\^|\d|[A-Za-z0-9µ]|\.\d|_{{1,2}}[A-Za-z0-9]))"
)
_RANGE_UNIT_TO_RE = re.compile(
    rf"(?<![A-Za-z0-9.\^])(?<![\^eE][-+])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)({_SCI_NUM_SIGNED})\s+\bto\b\s+({_SCI_NUM_SIGNED})({_UNIT_ALT})(?!(?:\s*10\^|\d|[A-Za-z0-9µ]|\.\d|_{{1,2}}[A-Za-z0-9]))"
)
_RANGE_UNIT_HYPHEN_RE = re.compile(
    rf"(?<![A-Za-z0-9.\^])(?<![\^eE][-+])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)({_SCI_NUM_SIGNED})-({_SCI_NUM_SIGNED})({_HYPHEN_SAFE_UNIT_ALT})(?!(?:\s*10\^|\d|[A-Za-z0-9µ]|\.\d|_{{1,2}}[A-Za-z0-9]))"
)
_HYPHEN_ID_PREFIX_RE = re.compile(r"[A-Za-z0-9_]-$")
_NON_RANGE_TO_PREFIX_RE = re.compile(
    r"(?:\b(?:compar(?:e|ed|ing)|map(?:ped|ping)?|align(?:ed|ing)?|appl(?:y|ied|ying)|assign(?:ed|ing)?|match(?:ed|ing)?|link(?:ed|ing)?|add(?:ed|ing)?|relat(?:e|ed|ive)|ratios?\s+of|versus)\s+)$",
    re.IGNORECASE,
)


def _propagate_range_units(text: str) -> str:
    """Propagate shared trailing exponents (`× 10^-5`), `-fold`, or attached units (`%`, `×`, `kb`) across ranges & `±`."""
    def _has_non_range_to_prefix(m: re.Match) -> bool:
        return bool(_NON_RANGE_TO_PREFIX_RE.search(m.string[max(0, m.start() - 32):m.start()]))

    def _sub_sci_exp(m: re.Match) -> str:
        if _HYPHEN_ID_PREFIX_RE.search(m.string[max(0, m.start() - 2):m.start()]):
            return m.group(0)
        sep_raw = m.group(2) or m.group(4)
        rhs = m.group(3) if m.group(2) is not None else m.group(5)
        tail = m.group(6)
        if sep_raw == "to" and _has_non_range_to_prefix(m):
            return m.group(0)
        sep = " ± " if sep_raw == "±" else " "
        return f"{m.group(1)}{tail}{sep}{rhs}{tail}"

    def _sub_fold(m: re.Match) -> str:
        if _HYPHEN_ID_PREFIX_RE.search(m.string[max(0, m.start() - 2):m.start()]):
            return m.group(0)
        return f"{m.group(1)}× {m.group(2)}×"

    def _sub_fold_to(m: re.Match) -> str:
        if _HYPHEN_ID_PREFIX_RE.search(m.string[max(0, m.start() - 2):m.start()]) or _has_non_range_to_prefix(m):
            return m.group(0)
        return f"{m.group(1)}× {m.group(2)}×"

    def _sub_unit(m: re.Match) -> str:
        if _HYPHEN_ID_PREFIX_RE.search(m.string[max(0, m.start() - 2):m.start()]):
            return m.group(0)
        return f"{m.group(1)}{m.group(3)} {m.group(2)}{m.group(3)}"

    def _sub_unit_to(m: re.Match) -> str:
        if _HYPHEN_ID_PREFIX_RE.search(m.string[max(0, m.start() - 2):m.start()]) or _has_non_range_to_prefix(m):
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
    t = _RANGE_FOLD_TO_RE.sub(_sub_fold_to, t)
    t = _RANGE_FOLD_HYPHEN_RE.sub(_sub_fold, t)
    t = _RANGE_UNIT_ENDASH_RE.sub(_sub_unit, t)
    t = _RANGE_UNIT_TO_RE.sub(_sub_unit_to, t)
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
    # Normalize ASCII `+/-` before numbers to `± ` so `+/-0.05` extracts `0.05` rather than `-0.05`
    t = re.sub(r"(?<![A-Za-z0-9])\+/-\s*(?=\d|\.\d)", "± ", t)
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
    t = re.sub(r"(?<=\d)(\$|\*{1,3}|_{1,3}|`|</(?:b|strong|i|em|code)>|\})(%|×)", r"\2\1", t)
    t = re.sub(
        r"(?<=\d)(\$|\*{1,3}|_{1,3}|`|</(?:b|strong|i|em|code)>)-fold(?![A-Za-z0-9]|_{1,2}[A-Za-z0-9]|-[A-Za-z])",
        r"-fold\1",
        t,
        flags=re.IGNORECASE,
    )
    t = re.sub(
        rf"(?<![A-Za-z0-9.\^])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)({_SCI_NUM_SIGNED})(\$|\*{{1,3}}|_{{1,3}}|`)\s*[–\-]\s*\2({_SCI_NUM_SIGNED})(%|×|-fold(?![A-Za-z0-9]|_{{1,2}}[A-Za-z0-9]|-[A-Za-z]))",
        r"\1\4\2–\2\3\4",
        t,
        flags=re.IGNORECASE,
    )
    t = _propagate_range_units(t)
    # Normalize hyphenated `-fold` (including 2- and 3+-element distributed `2.3-, 3.4-, and 4.5-fold`, `10³- and 10⁴-fold`, and `3.4-fold-8.6-fold`)
    # BEFORE dash splitting while leaving spaced `10 fold-dark` untouched (single bounded match to prevent O(N²) lookahead backtracking).
    t = _DIST_FOLD_CHAIN_RE.sub(lambda m: _DIST_FOLD_ITEM_RE.sub(r"\1×", m.group(0)), t)
    t = re.sub(r"(?<=\d)-fold(?![A-Za-z0-9]|_{1,2}[A-Za-z0-9]|-[A-Za-z])", "×", t, flags=re.IGNORECASE)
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
) -> list[dict]:
    """
    Catch silent drops of repeated tokens (e.g. `19 phyla`, `103 phyla`) that survive
    set-based diffing because the same numeral still appears elsewhere in `--new`.
    """
    old_lines = preprocess_for_numbers(old_text).splitlines()
    new_lines = preprocess_for_numbers(new_text).splitlines()
    new_full_text = "\n".join(new_lines)

    hunk_contexts: dict[str, list[tuple[int, str, bool]]] = {}  # (line, ctx, absent_from_full_new)
    sm = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag not in ("replace", "delete"):
            continue
        old_hunk_counts: Counter[str] = Counter()
        old_hunk_locs: dict[str, list[tuple[int, str, str]]] = {}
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
                rk_h = relaxed_key(norm)
                old_hunk_counts[rk_h] += 1
                old_hunk_locs.setdefault(rk_h, []).append((i1 + offset + 1, line[start:end].strip(), win))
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
                    (ln, ctx, win not in new_full_text) for ln, ctx, win in chosen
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
        # Prefer genuinely deleted occurrences (absent from full new_text) ahead of moved paragraphs
        non_moved = [(ln, ctx) for ln, ctx, absent in raw_locs if absent]
        ordered_locs = non_moved if non_moved else [(ln, ctx) for ln, ctx, _ in raw_locs]
        dedup_locs: list[tuple[int, str]] = []
        seen_loc: set[tuple[int, str]] = set()
        for pair in ordered_locs:
            if pair not in seen_loc:
                seen_loc.add(pair)
                dedup_locs.append(pair)
        line_no, ctx = dedup_locs[0] if dedup_locs else (0, old_nums[rep_tok][0])
        in_supp_exact = rep_tok in supp_nums or supp_rk_counts[rk] > 0
        # Check higher-precision matches across all candidate representations (most precise first, e.g. `0.50` before `0.5`)
        prec_cands = sorted(cands, key=lambda t: (-len(t), t))
        hp_matches: list[str] = []
        if not in_supp_exact and supp_round_index:
            seen_hp: set[str] = set()
            for ct in prec_cands:
                for m in find_higher_precision_supp_matches(ct, supp_round_index):
                    if m not in seen_hp:
                        seen_hp.add(m)
                        hp_matches.append(m)
        in_arch_exact = rep_tok in arch_dict or arch_rk_counts[rk] > 0
        arch_hp: list[str] = []
        if not in_arch_exact and archive_round_index:
            seen_ahp: set[str] = set()
            for ct in prec_cands:
                for m in find_higher_precision_supp_matches(ct, archive_round_index):
                    if m not in seen_ahp:
                        seen_ahp.add(m)
                        arch_hp.append(m)
        if in_supp_exact:
            supp_ctxs = supp_rk_ctxs.get(rk, [])[:3]
        elif hp_matches:
            supp_ctxs = [supp_nums[m][0] for m in hp_matches[:3] if m in supp_nums]
        elif in_arch_exact:
            supp_ctxs = arch_rk_ctxs.get(rk, [])[:3]
        elif arch_hp:
            supp_ctxs = [arch_dict[m][0] for m in arch_hp[:3] if m in arch_dict]
        else:
            supp_ctxs = []
        drops.append({
            "token": rep_tok,
            "old_count": c_old,
            "new_count": c_new,
            "in_supp": in_supp_exact or bool(hp_matches),
            "in_archive": in_arch_exact or bool(arch_hp),
            "supp_higher_match": hp_matches[0] if hp_matches else None,
            "supp_higher_matches": hp_matches,
            "archive_higher_matches": arch_hp,
            "supp_delta": supp_delta,
            "archive_delta": arch_delta,
            "line": line_no,
            "context": ctx,
            "locations": [{"line": ln, "context": c} for ln, c in dedup_locs],
            "supp_contexts": supp_ctxs,
        })
    drops.sort(key=lambda d: (d["in_supp"] or d["in_archive"], d["supp_higher_match"] is None, d["token"]))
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
    clean = preprocess_for_numbers(text)
    found: dict[str, list[str]] = {}
    for line in clean.splitlines():
        if line.lstrip().startswith("#"):
            continue
        for m in SCI_RE.finditer(line):
            raw = m.group(0).strip()
            norm = normalize_token(raw)
            if not norm or norm in ("-", "+"):
                continue
            start = max(0, m.start() - 35)
            end = min(len(line), m.end() + 35)
            snippet = line[start:end].strip()
            found.setdefault(norm, []).append(snippet)
    return found


def extract_numbers_from_files(texts: list[str]) -> dict[str, list[str]]:
    merged: dict[str, list[str]] = {}
    for text in texts:
        for tok, ctxs in extract_numbers_with_context(text).items():
            merged.setdefault(tok, []).extend(ctxs)
    return merged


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


def main() -> int:
    ci._configure_utf8_stdio()
    ap = argparse.ArgumentParser(description="Audit prose density and numeric conservation.")
    ap.add_argument("--old", required=True, help="Before file path or git:<rev>:<path>")
    ap.add_argument("--new", required=True, help="After file path or git:<rev>:<path>")
    ap.add_argument("--supp", action="append", default=[], help="Companion supplementary file(s)")
    ap.add_argument("--old-supp", action="append", default=[], help="Optional baseline supplementary file(s) for multiset diffing")
    ap.add_argument("--archive", action="append", default=[], help="Optional non-submitted archive file(s) holding approved cut/reserved findings (e.g. CUT_FINDINGS.md)")
    ap.add_argument("--old-archive", action="append", default=[], help="Optional baseline archive file(s) if CUT_FINDINGS.md existed before this run (allows restoring cut numbers)")
    ap.add_argument(
        "--old-is-archive",
        action="store_true",
        help="Strip archive date/restore metadata lines from --old and --new (use when auditing a pre-existing modified CUT_FINDINGS.md)",
    )
    ap.add_argument(
        "--strict-conservation",
        action="store_true",
        help="Exit 1 if any removed number is unaccounted (neither in --new, --supp, nor --archive)",
    )
    ap.add_argument(
        "--strict-no-add",
        action="store_true",
        help="Exit 1 if any unaccounted drop, new/mutated number, or unarchived (NOT in supp/archive) partial occurrence drop appears",
    )
    ap.add_argument(
        "--strict-architect",
        action="store_true",
        help="Exit 1 if any unaccounted drop OR any novel added/mutated number not present in --supp/--old-supp/--old-archive appears",
    )
    ap.add_argument("--show-all", action="store_true", help="Print all higher-precision matches, Supplement contexts, and partial count drops")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args()

    old_text = load_text(args.old)
    new_text = load_text(args.new)
    supp_texts = [load_text(p) for p in args.supp]
    old_supp_texts = [load_text(p) for p in args.old_supp] if args.old_supp else None
    archive_texts = [load_text(p) for p in args.archive]
    old_archive_texts = [load_text(p) for p in args.old_archive] if args.old_archive else None

    old_metrics = prose_metrics(old_text, body_only=False)
    new_metrics = prose_metrics(new_text, body_only=False)
    old_body_metrics = prose_metrics(old_text, body_only=True)
    new_body_metrics = prose_metrics(new_text, body_only=True)

    old_eff_text = _ARCHIVE_DATE_META_RE.sub(" ", old_text) if args.old_is_archive else old_text
    new_eff_text = _ARCHIVE_DATE_META_RE.sub(" ", new_text) if args.old_is_archive else new_text
    old_nums = extract_numbers_with_context(old_eff_text)
    new_nums = extract_numbers_with_context(new_eff_text)
    supp_nums = extract_numbers_from_files(supp_texts)
    old_supp_nums = extract_numbers_from_files(old_supp_texts) if old_supp_texts is not None else None
    # Strip provenance date/restore metadata lines from archives so dates never mask dropped draft numbers
    archive_nums = extract_numbers_from_files([_ARCHIVE_DATE_META_RE.sub(" ", t) for t in archive_texts])
    old_archive_nums = (
        extract_numbers_from_files([_ARCHIVE_DATE_META_RE.sub(" ", t) for t in old_archive_texts])
        if old_archive_texts is not None
        else None
    )

    old_relaxed = {relaxed_key(k) for k in old_nums}
    new_relaxed = {relaxed_key(k) for k in new_nums}
    supp_relaxed = {relaxed_key(k) for k in supp_nums}
    archive_relaxed = {relaxed_key(k) for k in archive_nums}
    old_archive_relaxed = {relaxed_key(k) for k in old_archive_nums} if old_archive_nums is not None else set()
    supp_rk_counts, supp_rk_ctxs = _build_rk_index(supp_nums)
    archive_rk_counts, archive_rk_ctxs = _build_rk_index(archive_nums)
    old_archive_rk_counts, old_archive_rk_ctxs = (
        _build_rk_index(old_archive_nums) if old_archive_nums is not None else (None, {})
    )
    old_supp_rk_counts: Counter[str] | None = None
    old_supp_rk_ctxs: dict[str, list[str]] = {}
    old_supp_round_index: dict[tuple[bool, str], list[tuple[str, Decimal, int]]] = {}
    if old_supp_nums is not None:
        old_supp_rk_counts, old_supp_rk_ctxs = _build_rk_index(old_supp_nums)
        old_supp_round_index = build_supp_rounding_index(set(old_supp_nums))
    old_archive_round_index = build_supp_rounding_index(set(old_archive_nums)) if old_archive_nums is not None else {}
    supp_round_index = build_supp_rounding_index(set(supp_nums))
    archive_round_index = build_supp_rounding_index(set(archive_nums)) if archive_nums else {}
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
                sigfig_changes.append({
                    "old_token": rep_tok,
                    "new_tokens": inc_toks,
                    "old_count": old_psigs[ps],
                    "new_count": new_psigs.get(ps, 0),
                    "context": old_nums[rep_tok][0],
                })
    archived_in_supp = []
    archived_in_supp_details = []
    archived_in_supp_rounded = []
    archived_in_cut = []
    archived_in_cut_rounded = []
    unaccounted = []

    for tok in removed_exact:
        rk = relaxed_key(tok)
        if rk in new_relaxed:
            equivalent_in_new.append(tok)
        elif tok in supp_nums or rk in supp_relaxed:
            archived_in_supp.append(tok)
            s_delta = (supp_rk_counts[rk] - old_supp_rk_counts[rk]) if old_supp_rk_counts is not None else None
            archived_in_supp_details.append({
                "token": tok,
                "old_context": old_nums[tok][0],
                "supp_delta": s_delta,
                "supp_contexts": supp_rk_ctxs.get(rk, [])[:3],
            })
        else:
            hp_matches = find_higher_precision_supp_matches(tok, supp_round_index)
            if hp_matches:
                archived_in_supp_rounded.append({
                    "token": tok,
                    "supp_match": hp_matches[0],
                    "supp_matches": hp_matches,
                    "supp_context": supp_nums[hp_matches[0]][0] if hp_matches[0] in supp_nums else "",
                    "supp_contexts": [
                        {"match": m, "context": supp_nums[m][0]}
                        for m in hp_matches if m in supp_nums
                    ],
                })
            elif tok in archive_nums or rk in archive_relaxed:
                a_delta = (archive_rk_counts[rk] - old_archive_rk_counts[rk]) if old_archive_rk_counts is not None else None
                archived_in_cut.append({
                    "token": tok,
                    "old_context": old_nums[tok][0],
                    "archive_delta": a_delta,
                    "archive_contexts": archive_rk_ctxs.get(rk, [])[:2],
                })
            else:
                cut_hp = find_higher_precision_supp_matches(tok, archive_round_index) if archive_round_index else []
                if cut_hp:
                    archived_in_cut_rounded.append({
                        "token": tok,
                        "archive_match": cut_hp[0],
                        "archive_matches": cut_hp,
                        "archive_context": archive_nums[cut_hp[0]][0] if cut_hp[0] in archive_nums else "",
                    })
                else:
                    unaccounted.append({
                        "token": tok,
                        "context": old_nums[tok][0],
                    })

    added_exact = sorted(set(new_nums) - set(old_nums))
    added_novel = []
    for tok in added_exact:
        rk = relaxed_key(tok)
        if rk not in old_relaxed:
            # When --old-supp is supplied (e.g. paper-architect), require provenance strictly from BASELINE
            # --old-supp (blocking co-fabrication into both draft_new and supp_new); fall back to --supp only
            # when --old-supp is omitted (read-only companion mode in /paper-polish).
            in_supp_exact = False
            hp_matches: list[str] = []
            from_old_supp = False
            in_old_exact = False
            old_hp_matches: list[str] = []
            if old_supp_nums is not None:
                in_old_exact = tok in old_supp_nums or (old_supp_rk_counts is not None and rk in old_supp_rk_counts)
                if not in_old_exact and old_supp_round_index:
                    old_hp_matches = find_higher_precision_supp_matches(tok, old_supp_round_index)
                from_old_supp = in_old_exact or bool(old_hp_matches)
            else:
                in_supp_exact = bool(supp_nums) and (tok in supp_nums or rk in supp_relaxed)
                hp_matches = [] if (in_supp_exact or not supp_round_index) else find_higher_precision_supp_matches(tok, supp_round_index)
            in_supp = in_supp_exact or bool(hp_matches) or from_old_supp
            from_old_archive = False
            arch_old_exact = False
            arch_old_hp: list[str] = []
            if not in_supp and old_archive_nums is not None:
                if tok in old_archive_nums or rk in old_archive_relaxed:
                    from_old_archive = True
                    arch_old_exact = True
                elif old_archive_round_index:
                    arch_old_hp = find_higher_precision_supp_matches(tok, old_archive_round_index)
                    if arch_old_hp:
                        from_old_archive = True
            draft_hp_matches = (
                []
                if (in_supp or from_old_archive or not old_draft_round_index)
                else find_higher_precision_supp_matches(tok, old_draft_round_index)
            )
            item = {
                "token": tok,
                "in_supp": in_supp,
                "context": new_nums[tok][0],
            }
            if from_old_archive:
                item["from_old_archive"] = True
                if arch_old_exact:
                    item["archive_contexts"] = old_archive_rk_ctxs.get(rk, [])[:2]
                elif arch_old_hp and old_archive_nums is not None:
                    item["archive_higher_match"] = arch_old_hp[0]
                    item["archive_higher_matches"] = arch_old_hp
                    item["archive_contexts"] = [old_archive_nums[m][0] for m in arch_old_hp[:2] if m in old_archive_nums]
            if draft_hp_matches:
                item["from_old_draft_rounded"] = True
                item["draft_higher_match"] = draft_hp_matches[0]
                item["draft_higher_matches"] = draft_hp_matches
            if from_old_supp:
                item["from_old_supp"] = True
            if in_supp_exact:
                item["supp_contexts"] = supp_rk_ctxs.get(rk, [])[:2]
            elif hp_matches:
                item["supp_higher_match"] = hp_matches[0]
                item["supp_higher_matches"] = hp_matches
                item["supp_contexts"] = [supp_nums[m][0] for m in hp_matches[:2] if m in supp_nums]
            elif in_old_exact:
                item["supp_contexts"] = old_supp_rk_ctxs.get(rk, [])[:2]
            elif old_hp_matches and old_supp_nums is not None:
                item["supp_higher_match"] = old_hp_matches[0]
                item["supp_higher_matches"] = old_hp_matches
                item["supp_contexts"] = [old_supp_nums[m][0] for m in old_hp_matches[:2] if m in old_supp_nums]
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
    )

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
            "unaccounted_count": len(unaccounted),
            "unaccounted": unaccounted,
            "added_or_mutated_count": len(added_novel),
            "added_or_mutated": added_novel,
            "partial_count_drops_count": len(partial_drops),
            "partial_count_drops": partial_drops,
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
                print(f"    ~ {item['old_token']:14s} -> {', '.join(item['new_tokens'])} | ...{item['context']}...")
        print(f"  Archived in supplement:    {c['archived_in_supp']}")
        if args.show_all and c["archived_in_supp_details"]:
            preex = [
                item for item in c["archived_in_supp_details"]
                if (item["supp_delta"] is None or item["supp_delta"] <= 0)
                and _is_nontrivial_stat_token(item["token"])
                and item["supp_contexts"]
            ]
            for item in preex:
                print(f"    = {item['token']:14s} | old: ...{item['old_context']}...")
                for sc in item["supp_contexts"][:2]:
                    print(f"      {'':14s}   supp: ...{sc}...")
        print(f"  Archived in supp (higher): {c['archived_in_supp_rounded_count']}")
        if c["archived_in_supp_rounded"]:
            r_limit = None if args.show_all else 10
            c_limit = None if args.show_all else 3
            for item in c["archived_in_supp_rounded"][:r_limit]:
                ctxs = item.get("supp_contexts") or [{"match": item["supp_match"], "context": item.get("supp_context", "")}]
                first = ctxs[0]
                s_ctx = f" | supp: ...{first['context']}..." if first.get("context") else ""
                print(f"    ~ {item['token']:14s} -> {first['match']}{s_ctx}")
                for extra in ctxs[1:c_limit]:
                    e_ctx = f" | supp: ...{extra['context']}..." if extra.get("context") else ""
                    print(f"      {'':14s}    {extra['match']}{e_ctx}")
                if c_limit is not None and len(ctxs) > c_limit:
                    print(f"      {'':14s}    (+{len(ctxs) - c_limit} more; pass --show-all for all)")
        if args.archive:
            print(f"  Archived in cut file:      {c['archived_in_cut']}")
            if args.show_all and c["archived_in_cut_details"]:
                for item in c["archived_in_cut_details"]:
                    if (item.get("archive_delta") is None or item["archive_delta"] <= 0) and _is_nontrivial_stat_token(item["token"]):
                        print(f"    = {item['token']:14s} | old: ...{item['old_context']}...")
                        for ac in item.get("archive_contexts", [])[:2]:
                            print(f"      {'':14s}   cut: ...{ac}...")
            if c["archived_in_cut_rounded_count"]:
                print(f"  Archived in cut (higher):  {c['archived_in_cut_rounded_count']}")
                if args.show_all:
                    for item in c["archived_in_cut_rounded"]:
                        a_ctx = f" | cut: ...{item['archive_context']}..." if item.get("archive_context") else ""
                        print(f"    ~ {item['token']:14s} -> {item['archive_match']}{a_ctx}")
        print(f"  Unaccounted (review!):     {c['unaccounted_count']}")
        for item in c["unaccounted"]:
            print(f"    - {item['token']:14s} | ...{item['context']}...")
        print(f"Added/mutated in main (new): {c['added_or_mutated_count']}")
        for item in c["added_or_mutated"]:
            src = "from old supp" if item.get("from_old_supp") else "in supp"
            if item.get("supp_higher_match"):
                tag = f" [{src} (higher: {item['supp_higher_match']})]"
            elif item.get("in_supp"):
                tag = f" [{src}]"
            elif item.get("from_old_archive"):
                if item.get("archive_higher_match"):
                    tag = f" [restored from old archive (higher: {item['archive_higher_match']})]"
                else:
                    tag = " [restored from old archive]"
            elif item.get("draft_higher_match"):
                tag = f" [rounded from draft (higher: {item['draft_higher_match']})]"
            else:
                tag = ""
            print(f"    + {item['token']:14s}{tag} | ...{item['context']}...")
            if args.show_all and item.get("supp_contexts"):
                for sc in item["supp_contexts"][:2]:
                    print(f"      {'':14s}   supp: ...{sc}...")
            elif args.show_all and item.get("archive_contexts"):
                for ac in item["archive_contexts"][:2]:
                    print(f"      {'':14s}   archive: ...{ac}...")
        if c["partial_count_drops_count"]:
            limit = None if args.show_all else 25
            shown = c["partial_count_drops"][:limit]
            suffix = "" if (args.show_all or len(shown) == c["partial_count_drops_count"]) else f", showing {len(shown)} (pass --show-all for all)"
            print(f"Partial occurrence drops (verify, {c['partial_count_drops_count']} total{suffix}):")
            for item in shown:
                hp_list = item.get("supp_higher_matches") or ([item["supp_higher_match"]] if item.get("supp_higher_match") else [])
                arch_hp_list = item.get("archive_higher_matches") or []
                if hp_list:
                    shown_hp = ", ".join(hp_list if args.show_all else hp_list[:3])
                    if not args.show_all and len(hp_list) > 3:
                        shown_hp += f", +{len(hp_list) - 3} more"
                    presence = f"in supp (higher: {shown_hp})"
                elif item["in_supp"]:
                    presence = "in supp"
                elif arch_hp_list:
                    shown_ahp = ", ".join(arch_hp_list if args.show_all else arch_hp_list[:3])
                    if not args.show_all and len(arch_hp_list) > 3:
                        shown_ahp += f", +{len(arch_hp_list) - 3} more"
                    presence = f"in archive (higher: {shown_ahp})"
                elif item.get("in_archive"):
                    presence = "in archive"
                else:
                    presence = "NOT in supp"
                deltas: list[str] = []
                if item["supp_delta"] is not None and (item["in_supp"] or not item.get("in_archive")):
                    deltas.append(f"supp {item['supp_delta']:+d}")
                if item.get("archive_delta") is not None and item.get("in_archive"):
                    deltas.append(f"archive {item['archive_delta']:+d}")
                supp_info = f"{presence}, {', '.join(deltas)}" if deltas else presence
                loc = f"L{item['line']} " if item["line"] else ""
                print(f"    ~ {item['token']:14s} ({item['old_count']}->{item['new_count']}, {supp_info}) | {loc}...{item['context']}...")
                extra_locs = (item.get("locations") or [])[1:]
                if extra_locs:
                    shown_extra = extra_locs if args.show_all else extra_locs[:2]
                    for el in shown_extra:
                        print(f"      {'':14s}   also L{el['line']}: ...{el['context']}...")
                show_supp_ctx = item["in_supp"] and (item["supp_delta"] is None or item["supp_delta"] <= 0)
                show_arch_ctx = (not item["in_supp"]) and item.get("in_archive") and (item.get("archive_delta") is None or item["archive_delta"] <= 0)
                if (
                    args.show_all
                    and (show_supp_ctx or show_arch_ctx)
                    and _is_nontrivial_stat_token(item["token"])
                    and item.get("supp_contexts")
                ):
                    ctx_lbl = "supp" if show_supp_ctx else "cut"
                    for sc in item["supp_contexts"][:2]:
                        print(f"      {'':14s}   {ctx_lbl}: ...{sc}...")

    if args.strict_conservation and unaccounted:
        return 1
    if args.strict_architect and (
        unaccounted
        or any(
            not item.get("in_supp")
            and not item.get("from_old_archive")
            and not item.get("from_old_draft_rounded")
            for item in added_novel
        )
    ):
        return 1
    if args.strict_no_add and (
        unaccounted
        or added_novel
        or sigfig_changes
        or any(not (d["in_supp"] or d.get("in_archive")) for d in partial_drops)
    ):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
