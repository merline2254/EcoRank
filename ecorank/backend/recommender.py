"""
Canonical Title Normalizer and Recommender Utility Module
"""
import re

def get_canonical_title(title: str) -> str:
    """
    Strips trailing variant qualifiers (colors, finishes, sizes, pack quantities)
    to return a normalized canonical product title.
    """
    if not title:
        return ""
    # Remove parenthetical details: e.g. "(Pack of 2)", "(32 oz)"
    cleaned = re.sub(r'\(.*?\)', '', title)
    # Split on common variant separators: " - ", " – ", " | ", ", "
    base = re.split(r'\s*[\-–—|,]\s*', cleaned)[0]
    # Strip common color/finish/size keywords if still attached
    base = re.sub(
        r'\b(matte black|natural finish|stainless steel|black|white|blue|red|green|silver|\d+\s*oz|\d+\s*ml)\b',
        '',
        base,
        flags=re.IGNORECASE
    )
    # Normalize whitespace and lowercase/
    return ' '.join(base.split()).lower()
