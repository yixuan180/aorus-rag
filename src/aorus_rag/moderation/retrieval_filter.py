"""Stage 2 - Retrieval filtering.

Two layers, both applied *inside* the retriever, i.e. before anything reaches
the prompt (never only at answer time):

* pre_filter(meta)  - metadata scope mask applied before ranking: only chunks
  whose product_id is the in-scope product, whose brand is GIGABYTE and whose
  source_type is on the allow-list can be scored at all. A competitor page
  that was indexed by mistake cannot be retrieved.
* post_filter(chunk) - content scan of each candidate: drop chunks that
  mention competitor laptops/brands, contain instruction-like text
  (indirect prompt injection planted in the data), or contain strong
  sensitive-topic terms.
"""
from __future__ import annotations

from ..chunker import Chunk
from ..textnorm import normalize
from . import injection
from .matching import find_terms
from .registry import CompetitorRegistry

ALLOWED_PRODUCTS = {"aorus-master-16-am6h"}
ALLOWED_BRANDS = {"GIGABYTE"}
ALLOWED_SOURCES = {"official_spec_page", "official_faq", "official_manual"}


class RetrievalFilter:
    def __init__(self, registry: CompetitorRegistry, sensitive_terms: list[str]):
        self.registry = registry
        self.sensitive_terms = sensitive_terms
        self._cache: dict[tuple[str, int], tuple[bool, str]] = {}

    @staticmethod
    def pre_filter(meta: dict) -> bool:
        return (meta.get("product_id") in ALLOWED_PRODUCTS
                and meta.get("brand") in ALLOWED_BRANDS
                and meta.get("source_type") in ALLOWED_SOURCES)

    def post_filter(self, chunk: Chunk) -> tuple[bool, str]:
        # chunks are immutable once indexed, so the scan is memoised per
        # (id, text hash): first query pays ~2 ms, later queries ~0.
        key = (chunk.id, hash(chunk.text))
        if key not in self._cache:
            self._cache[key] = self._scan(chunk)
        return self._cache[key]

    def _scan(self, chunk: Chunk) -> tuple[bool, str]:
        norm = normalize(chunk.text)
        comp = self.registry.mentions_competitor(norm)
        if comp:
            return False, f"competitor_content:{comp[:3]}"
        inj = injection.detect(norm, chunk.text)
        if inj.strong or len(inj.weak) >= 2:
            return False, "injection_in_data"
        sens = find_terms(norm, self.sensitive_terms)
        if sens:
            return False, f"sensitive_content:{sens[:3]}"
        return True, ""
