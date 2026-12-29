"""Shared filters for dog results — age, gender, size, distance.

Usage:
    from filters import filter_dogs_by_age, filter_dogs_by_gender

    dogs = filter_dogs_by_age(dogs, max_months=12)
    dogs = filter_dogs_by_gender(dogs, keep="Female")
"""

from __future__ import annotations

import re

from sites.base import Dog

# ---------------------------------------------------------------------------
# age parsing
# ---------------------------------------------------------------------------

# Mapping of Unicode bold/mathematical characters to plain ASCII
_UNICODE_BOLD_MAP: dict[int, str] = {}
for _i in range(26):
    _UNICODE_BOLD_MAP[0x1D5D4 + _i] = chr(ord("A") + _i)  # bold caps
    _UNICODE_BOLD_MAP[0x1D5EE + _i] = chr(ord("a") + _i)  # bold small

# Weeks in an average month (365.25 / 12 / 7)
_WEEKS_PER_MONTH = 4.345


def _unbold(text: str) -> str:
    """Normalize Unicode bold characters to plain ASCII."""
    return "".join(_UNICODE_BOLD_MAP.get(ord(ch), ch) for ch in text)


def parse_age_months(age_str: str) -> int | None:
    """Parse an age string into total months.

    Returns None if unparseable (so callers can decide: keep or skip).

    Handles:
      "6 months", "6 Months", "11 Months Old", "18 Month Old"
      "1 year", "1 Year old", "2.5 Year Old", "0 years 9 months"
      "11 weeks", "12 Week Old"
      "1-2 years"          → lower bound
      "6 & 10 Year Old"    → lower bound
      "approx. 7 Months old", Unicode bold prefixes
      "1 year approx.", "1 year old approx"
    """
    if not age_str:
        return None

    text = _unbold(age_str).lower().strip()
    # Collapse whitespace and non-breaking spaces
    text = re.sub(r"\s+", " ", text)

    # Strip leading "approx." / "approx" noise
    text = re.sub(r"^approx\.?\s*", "", text)

    months = 0
    matched = False

    # Pattern for range/pair: take lower bound.
    # "6 & 10 Year Old" → first number, unit from full text
    # "1-2 years" → first number, unit from full text
    parts = re.split(r"\s*(?:&|–|—|-|to)\s*", text)
    lower_text = parts[0].strip()

    # Try to find number in lower part
    num_match = re.search(r"(\d+(?:\.\d+)?)", lower_text)
    if not num_match:
        # "Senior" has no number but is safely older than any puppy/adult
        # ceiling the search profiles use.
        if re.search(r"\bsenior\b", text):
            return 120
        return None
    count = float(num_match.group(1))

    # Unit: check lower part first, then full text (for ranges like
    # "6 & 10 Year Old" where unit only appears after the separator)
    if re.search(r"years?\b", lower_text):
        months = int(count * 12)
        matched = True
    elif re.search(r"months?\b", lower_text):
        months = int(count)
        matched = True
    elif re.search(r"weeks?\b", lower_text):
        months = round(count / _WEEKS_PER_MONTH)
        matched = True
    elif re.search(r"years?\b", text):
        months = int(count * 12)
        matched = True
    elif re.search(r"months?\b", text):
        months = int(count)
        matched = True
    elif re.search(r"weeks?\b", text):
        months = round(count / _WEEKS_PER_MONTH)
        matched = True

    return months if matched else None


# ---------------------------------------------------------------------------
# size classification
# ---------------------------------------------------------------------------

SIZE_ORDER = {"small": 0, "medium": 1, "large": 2, "giant": 3}

# Free-text breed -> UK Kennel Club-ish size class. Matching takes the
# *longest* keyword found, so "miniature dachshund" (small) beats "dachshund",
# "french bulldog" (small) beats "bulldog", and "staffordshire bull terrier"
# (medium) beats "terrier". Breeds with no keyword are unknown, not small.
BREED_SIZE_KEYWORDS: dict[str, str] = {
    # ── giant (>45kg) ──────────────────────────────────────────────
    "mastiff": "giant",
    "presa": "giant",
    "corso": "giant",
    "great dane": "giant",
    "newfoundland": "giant",
    "saint bernard": "giant",
    "st bernard": "giant",
    "st. bernard": "giant",
    "leonberger": "giant",
    "bernese": "giant",
    "pyrenean": "giant",
    "great pyrenees": "giant",
    "wolfhound": "giant",
    "deerhound": "giant",
    "anatolian": "giant",
    "akita": "giant",
    "malamute": "giant",
    "rottweiler": "giant",
    "bloodhound": "giant",
    "borzoi": "giant",
    # ── large (25-45kg) ────────────────────────────────────────────
    "labrador": "large",
    "retriever": "large",
    "golden": "large",
    "labradoodle": "large",
    "goldendoodle": "large",
    "german shepherd": "large",
    "alsatian": "large",
    "gsd": "large",
    "husky": "large",
    "samoyed": "large",
    "boxer": "large",
    "doberman": "large",
    "dobermann": "large",
    "ridgeback": "large",
    "weimaraner": "large",
    "vizsla": "large",
    "pointer": "large",
    "setter": "large",
    "greyhound": "large",
    "saluki": "large",
    "dalmatian": "large",
    "chow": "large",
    "rough collie": "large",
    "collie": "large",
    "old english sheepdog": "large",
    "sheepdog": "large",
    "poodle": "large",
    # ── medium (10-25kg) ───────────────────────────────────────────
    "staffordshire bull terrier": "medium",
    "staffie": "medium",
    "bull terrier": "medium",
    "bully": "medium",
    "collie cross": "medium",
    "collie x": "medium",
    "border collie": "medium",
    "bearded collie": "medium",
    "australian shepherd": "medium",
    "aussie": "medium",
    "kelpie": "medium",
    "heeler": "medium",
    "beagle": "medium",
    "harrier": "medium",
    "hound": "medium",
    "whippet": "medium",
    "lurcher": "medium",
    "corgi": "medium",
    "bulldog": "medium",
    "spaniel": "medium",
    "sprocker": "medium",
    "springador": "medium",
    "springerdor": "medium",
    "cockapoo": "medium",
    "cocker": "medium",
    "schnauzer": "medium",
    "terrier": "medium",
    "sproodle": "medium",
    "shiba": "medium",
    # ── small (<10kg) ──────────────────────────────────────────────
    "cavalier king charles spaniel": "small",
    "king charles spaniel": "small",
    "miniature schnauzer": "small",
    "miniature poodle": "small",
    "miniature dachshund": "small",
    "french bulldog": "small",
    "shetland sheepdog": "small",
    "west highland terrier": "small",
    "jack russell": "small",
    "yorkshire terrier": "small",
    "border terrier": "small",
    "dachshund": "small",
    "chihuahua": "small",
    "pomeranian": "small",
    "shih tzu": "small",
    "cavapoo": "small",
    "boston": "small",
    "toy poodle": "small",
    "bichon": "small",
    "maltese": "small",
    "lhasa": "small",
    "papillon": "small",
    "shetland": "small",
    "sheltie": "small",
    "yorkie": "small",
    "pug": "small",
}


def breed_size(breed: str) -> str | None:
    """Best-effort size class for a free-text breed.

    Returns ``"small"`` / ``"medium"`` / ``"large"`` / ``"giant"``, or
    ``None`` when the breed is blank or unrecognised (mixed breeds, crosses,
    "Unknown").
    """
    text = (breed or "").lower()
    if not text.strip():
        return None
    best_keyword = ""
    best_size: str | None = None
    for keyword, size in BREED_SIZE_KEYWORDS.items():
        if keyword not in text:
            continue
        if len(keyword) > len(best_keyword) or (
            len(keyword) == len(best_keyword)
            and best_size is not None
            and SIZE_ORDER[size] < SIZE_ORDER[best_size]
        ):
            best_keyword = keyword
            best_size = size
    return best_size


# ---------------------------------------------------------------------------
# filters
# ---------------------------------------------------------------------------

def filter_dogs_by_size(
    dogs: list[Dog],
    max_size: str,
) -> list[Dog]:
    """Keep only dogs whose breed is at most `max_size`.

    Dogs whose breed cannot be classified are kept (conservative — don't hide
    a dog just because we can't tell how big it is).
    """
    ceiling = SIZE_ORDER[max_size]
    result: list[Dog] = []
    for dog in dogs:
        size = breed_size(dog.breed)
        if size is None or SIZE_ORDER[size] <= ceiling:
            result.append(dog)
    return result

def filter_dogs_by_age(
    dogs: list[Dog],
    max_months: int,
) -> list[Dog]:
    """Keep only dogs whose age parses to ≤ max_months.

    Dogs with unparseable ages are kept (conservative — don't hide a dog
    just because we can't parse its age).
    """
    result: list[Dog] = []
    for dog in dogs:
        age_months = parse_age_months(dog.age)
        if age_months is None or age_months <= max_months:
            result.append(dog)
    return result


def filter_dogs_by_gender(
    dogs: list[Dog],
    keep: str = "Female",
) -> list[Dog]:
    """Keep only dogs whose gender matches (case-insensitive).

    Dogs with empty gender are kept (conservative).
    """
    keep_lower = keep.lower()
    result: list[Dog] = []
    for dog in dogs:
        if not dog.gender or dog.gender.lower() == keep_lower:
            result.append(dog)
    return result
