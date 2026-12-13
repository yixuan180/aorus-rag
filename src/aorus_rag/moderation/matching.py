"""Term matcher with language-aware boundaries.

Latin / digit terms must match on token boundaries ("gun" must not hit
"gundam", "hp" must not hit "php"); CJK terms match as substrings because
Chinese has no spaces. All terms are normalised with the same function as the
query, so Simplified spellings and full-width characters match too.
"""
from __future__ import annotations

import re
from functools import lru_cache

from ..textnorm import normalize


@lru_cache(maxsize=8192)
def _pattern(term: str, num_suffix: bool = False) -> re.Pattern:
    t = normalize(term)
    esc = re.escape(t).replace(r"\ ", r"\s*")
    # allow optional whitespace at latin<->CJK boundaries ("a片" ~ "a 片")
    esc = re.sub(r"(?<=[a-z0-9])(?=[\u4e00-\u9fff])|(?<=[\u4e00-\u9fff])(?=[a-z0-9])", r"\\s*", esc)
    if re.search(r"[a-z0-9]", t[:1]) or re.search(r"[a-z0-9]", t[-1:]):
        left = r"(?<![a-z0-9])" if re.match(r"[a-z0-9]", t[:1]) else ""
        right = (r"(?![a-z])" if num_suffix else r"(?![a-z0-9])") if re.match(r"[a-z0-9]", t[-1:]) else ""
        return re.compile(left + esc + right)
    return re.compile(esc)


def find_terms(norm_text: str, terms, num_suffix: bool = False) -> list[str]:
    """num_suffix=True lets a latin term be followed by digits ('galaxy book' ~ 'galaxy book5')."""
    return [t for t in terms if _pattern(t, num_suffix).search(norm_text)]


def spans(norm_text: str, terms) -> list[tuple[int, int, str]]:
    out = []
    for t in terms:
        for m in _pattern(t).finditer(norm_text):
            out.append((m.start(), m.end(), t))
    return out


def mask_spans(norm_text: str, terms) -> str:
    """Blank out benign phrases so their sub-words are not matched later
    (e.g. '殺手級' must not leave a bare '殺')."""
    chars = list(norm_text)
    for s, e, _ in spans(norm_text, terms):
        for i in range(s, e):
            chars[i] = " "
    return "".join(chars)


def find_regex(norm_text: str, patterns) -> list[str]:
    return [p for p in patterns if re.search(p, norm_text)]
