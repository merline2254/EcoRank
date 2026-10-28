"""
Canonical Title Normalizer Module inside app package
"""
import re

def get_canonical_title(title: str) -> str:
    """
    Strips trailing variant qualifiers (colors, finishes, sizes, pack quantities)
    to return a normalized canonical product title.
    """
    if not title:
        return ""
    # Remove pack-size qualifiers before splitting on separators.
    cleaned = re.sub(r'\(.*?\)', '', title)
    cleaned = re.sub(r'\b(?:pack of\s*)?\d+\s*[- ]?\s*(?:packs?|count|ct)\b', '', cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'\bpack of\s*\d+\b', '', cleaned, flags=re.IGNORECASE)
    # Split on common variant separators: " - ", " – ", " | ", ", "
    base = re.split(r'\s*[\-–—|,]\s*', cleaned)[0]
    # Strip common color/finish/size keywords if still attached
    base = re.sub(
        r'\b(matte black|natural finish|stainless steel|black|white|blue|red|green|silver|\d+\s*oz|\d+\s*ml)\b',
        '',
        base,
        flags=re.IGNORECASE
    )
    # Normalize whitespace and lowercase
    return ' '.join(base.split()).lower()
