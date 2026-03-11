# diversity_matcher.py
"""Utility to select diverse pairs of search result categories for collision analysis.

The function uses a simple TF‑IDF vectorisation (via sklearn) to compute cosine similarity
between concatenated texts of each category and picks the pairs with the lowest similarity.
This is a lightweight placeholder; in production you may replace it with a more sophisticated
semantic similarity model.
"""

from typing import List, Tuple, Dict

def _vectorize(text: str) -> List[float]:
    """Very naive TF‑IDF‑like vectoriser.
    Splits on whitespace and returns term frequency vector.
    """
    words = text.split()
    freq = {}
    for w in words:
        freq[w] = freq.get(w, 0) + 1
    return list(freq.values())

def _cosine_similarity(v1: List[float], v2: List[float]) -> float:
    """Compute cosine similarity between two sparse vectors represented as lists of counts.
    This is a simplified version; for real use consider sklearn.metrics.pairwise.cosine_similarity.
    """
    if len(v1) < len(v2):
        v1 = v1 + [0] * (len(v2) - len(v1))
    elif len(v2) < len(v1):
        v2 = v2 + [0] * (len(v1) - len(v2))
    dot = sum(a * b for a, b in zip(v1, v2))
    norm1 = sum(a * a for a in v1) ** 0.5
    norm2 = sum(b * b for b in v2) ** 0.5
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return dot / (norm1 * norm2)

def select_pairs(search_results: Dict[str, str], n_pairs: int = 3) -> List[Tuple[str, str]]:
    """Select `n_pairs` of categories whose texts are *most dissimilar*.

    Returns a list of tuples of category keys, e.g. [('korea_news', 'art'), ...].
    """
    keys = list(search_results.keys())
    vectors = {k: _vectorize(search_results[k]) for k in keys}
    sims = {}
    for i, k1 in enumerate(keys):
        for k2 in keys[i + 1:]:
            sims[(k1, k2)] = _cosine_similarity(vectors[k1], vectors[k2])
    sorted_pairs = sorted(sims.items(), key=lambda item: item[1])
    selected = []
    for (k1, k2), _ in sorted_pairs:
        if len(selected) >= n_pairs:
            break
        selected.append((k1, k2))
    return selected
