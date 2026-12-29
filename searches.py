"""Search profiles — each recipient gets their own breed/age/distance criteria.

The primary search is configured with the legacy `EMAIL` / `MAX_DISTANCE_MILES`
/ `MAX_AGE_MONTHS` / `MAX_SIZE` variables — it looks for females (see `GENDER`),
strictly under `MAX_AGE_MONTHS` (18 by default), at most `MAX_SIZE` (medium by
default). An optional second search is configured with `SECOND_*` variables, gets its own
cache directory (so "new" means new *to that recipient*) and its own origin for
distance / drive-time filtering. An optional third search (`THIRD_*`) is cloned
from the primary profile — same recipient, gender, age, size and origin — with
the distance ceiling doubled by default, and its own breed focus
(e.g. lurcher / whippet / collie) and cache directory.

Usage:
    from searches import load_searches

    for search in load_searches(load_env()):
        ...
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from filters import SIZE_ORDER, breed_size, parse_age_months
from sites.base import Dog

WORCESTER_ORIGIN = "224 Bath Road, Worcester WR5 3ER"
DEFAULT_ORIGIN_LABEL = "Worcester"
DEFAULT_SUBJECT = "New dogs available for adoption"
DEFAULT_SECOND_ORIGIN = "BB11 4RL, UK"
DEFAULT_SECOND_SUBJECT = "Labrador puppies near BB11 4RL"
DEFAULT_SECOND_MAX_DRIVE_MINUTES = 120.0
DEFAULT_SECOND_MAX_AGE_MONTHS = 12
DEFAULT_THIRD_SUBJECT = "New medium lurchers, whippets and collies"


@dataclass(frozen=True)
class Search:
    """One recipient's filtering criteria."""

    name: str
    recipient: str
    subject: str = DEFAULT_SUBJECT
    origin: str = WORCESTER_ORIGIN
    origin_label: str = DEFAULT_ORIGIN_LABEL
    gender: str | None = None          # None = any gender
    min_age_months: int | None = None
    max_age_months: int | None = None
    max_age_exclusive: bool = False   # True = strictly under max_age_months
    breed_keywords: tuple[str, ...] = ()
    max_size: str | None = None        # "small"/"medium"/... = at most that
    max_distance_miles: float | None = None
    max_drive_minutes: float | None = None
    cache_dir: str | None = None       # None = main data/ cache files
    distance_file: str = "distances.json"
    duration_file: str | None = None
    active_only: bool = True           # honour the main too-far list

    # ── filtering ───────────────────────────────────────────────────

    def select(self, dogs: list[Dog]) -> tuple[list[Dog], list[str]]:
        """Apply gender, age, breed and size criteria.

        Returns the surviving dogs plus short removal labels for logging,
        e.g. ``["—3 gender", "—8 age", "—2 breed", "—5 size"]``.
        """
        parts: list[str] = []
        result = dogs

        if self.gender:
            before = len(result)
            keep = self.gender.lower()
            result = [
                d
                for d in result
                if not d.gender or keep in _gender_words(d.gender)
            ]
            removed = before - len(result)
            if removed:
                parts.append(f"—{removed} gender")

        if self.min_age_months is not None or self.max_age_months is not None:
            before = len(result)
            result = [d for d in result if self._age_matches(d.age)]
            removed = before - len(result)
            if removed:
                parts.append(f"—{removed} age")

        if self.breed_keywords:
            before = len(result)
            result = [d for d in result if self._breed_matches(d.breed)]
            removed = before - len(result)
            if removed:
                parts.append(f"—{removed} breed")

        if self.max_size:
            before = len(result)
            result = [d for d in result if self._size_matches(d.breed)]
            removed = before - len(result)
            if removed:
                parts.append(f"—{removed} size")

        return result, parts

    def _age_matches(self, age: str) -> bool:
        months = parse_age_months(age)
        if months is None:
            return True  # conservative: don't hide unparseable ages
        if self.min_age_months is not None and months < self.min_age_months:
            return False
        if self.max_age_months is None:
            return True
        if self.max_age_exclusive:
            return months < self.max_age_months
        return months <= self.max_age_months

    def _breed_matches(self, breed: str) -> bool:
        text = (breed or "").lower()
        return any(keyword in text for keyword in self.breed_keywords)

    def _size_matches(self, breed: str) -> bool:
        size = breed_size(breed)
        if size is None:
            return True  # unknown size: keep, same rule as unknown age
        return SIZE_ORDER[size] <= SIZE_ORDER[self.max_size]

    # ── presentation ───────────────────────────────────────────────

    def criteria_label(self) -> str:
        """Human-readable one-liner for the email header."""
        bits: list[str] = []
        if self.breed_keywords:
            bits.append(" / ".join(k.title() for k in self.breed_keywords))
        bits.append(self.gender or "any gender")
        if self.min_age_months and self.max_age_months:
            bits.append(f"{self.min_age_months}-{self.max_age_months} months")
        elif self.max_age_months:
            if self.max_age_months == 12:
                bits.append("under 1 year")
            elif self.max_age_months % 12 == 0:
                years = self.max_age_months // 12
                bits.append(f"under {years} year{'s' if years > 1 else ''}")
            elif self.max_age_exclusive:
                bits.append(f"under {self.max_age_months} months")
            else:
                bits.append(f"up to {self.max_age_months} months")
        elif self.min_age_months:
            bits.append(f"from {self.min_age_months} months")
        if self.max_size:
            bits.append(f"{self.max_size} or smaller")
        if self.max_drive_minutes is not None:
            bits.append(f"within {_hours(self.max_drive_minutes)} of {self.origin_label}")
        elif self.max_distance_miles is not None:
            bits.append(f"within {self.max_distance_miles:g} mi of {self.origin_label}")
        return " · ".join(bits)

    # ── caches ─────────────────────────────────────────────────────

    def cache_path(self, data_dir: str | Path, filename: str) -> Path:
        """Path to this search's cache file for one site."""
        base = Path(data_dir)
        if self.cache_dir:
            base = base / self.cache_dir
        return base / filename


# ---------------------------------------------------------------------------
# cache helpers (same pipe-separated format as SiteChecker)
# ---------------------------------------------------------------------------

def load_cached_urls(path: Path) -> set[str]:
    """Return the profile URLs stored in a cache file."""
    if not path.exists():
        return set()
    urls: set[str] = set()
    for line in path.read_text().strip().splitlines():
        parts = line.rsplit(" | ", 1)
        if len(parts) == 2:
            urls.add(parts[1])
        elif line.strip():
            urls.add(line.strip())
    return urls


def save_cached_dogs(path: Path, dogs: list[Dog]) -> None:
    """Write dogs to a cache file, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(d.as_line() for d in dogs) + "\n")


# ---------------------------------------------------------------------------
# config
# ---------------------------------------------------------------------------

def _float(value: str | None, default: float | None = None) -> float | None:
    if value is None or value.strip() == "":
        return default
    try:
        return float(value)
    except ValueError:
        return default


def _int(value: str | None, default: int | None = None) -> int | None:
    if value is None or value.strip() == "":
        return default
    try:
        return int(float(value))
    except ValueError:
        return default


def _max_age(value: str | None, default: int | None = None) -> int | None:
    """Parse an age ceiling in months; ``any`` disables the filter."""
    if (value or "").strip().lower() in ("any", "all"):
        return None
    return _int(value, default)


def _gender(value: str | None) -> str | None:
    text = (value or "").strip()
    if not text or text.lower() == "any":
        return None
    return text


def _keywords(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(k.strip().lower() for k in value.split(",") if k.strip())


def _size(value: str | None, default: str | None = None) -> str | None:
    """Parse a size ceiling (``small``/``medium``/``large``/``giant``).

    ``any`` disables the size filter; anything unrecognised falls back to
    `default`.
    """
    text = (value or "").strip().lower()
    if text in SIZE_ORDER:
        return text
    if text == "any":
        return None
    return default


def load_searches(env: dict[str, str]) -> list[Search]:
    """Build search profiles from .env values.

    The primary search is always first (when EMAIL is set). The optional
    second search is only enabled when SECOND_EMAIL is set.
    """
    searches: list[Search] = []

    email = env.get("EMAIL", "").strip()
    if email:
        max_miles = env.get("MAX_DISTANCE_MILES", "")
        searches.append(
            Search(
                name="main",
                recipient=email,
                subject=env.get("SUBJECT", "").strip() or DEFAULT_SUBJECT,
                origin=WORCESTER_ORIGIN,
                origin_label=DEFAULT_ORIGIN_LABEL,
                gender=_gender(env.get("GENDER", "Female")),
                max_age_months=_max_age(env.get("MAX_AGE_MONTHS"), 18),
                max_age_exclusive=True,
                max_size=_size(env.get("MAX_SIZE"), "medium"),
                max_distance_miles=(
                    _float(max_miles, 120.0) if max_miles.strip() else None
                ),
                cache_dir=None,
                distance_file="distances.json",
                active_only=True,
            )
        )

    primary = searches[0] if searches else None

    second_email = env.get("SECOND_EMAIL", "").strip()
    if second_email:
        origin = env.get("SECOND_ORIGIN", "").strip() or DEFAULT_SECOND_ORIGIN
        label = env.get("SECOND_ORIGIN_LABEL", "").strip() or origin
        cache_dir = env.get("SECOND_CACHE_DIR", "").strip() or "second"
        searches.append(
            Search(
                name="second",
                recipient=second_email,
                subject=env.get("SECOND_SUBJECT", "").strip()
                or DEFAULT_SECOND_SUBJECT,
                origin=origin,
                origin_label=label,
                gender=_gender(env.get("SECOND_GENDER")),
                min_age_months=_int(env.get("SECOND_MIN_AGE_MONTHS")),
                max_age_months=_max_age(
                    env.get("SECOND_MAX_AGE_MONTHS"),
                    DEFAULT_SECOND_MAX_AGE_MONTHS,
                ),
                breed_keywords=_keywords(env.get("SECOND_BREED", "")),
                max_size=_size(env.get("SECOND_MAX_SIZE")),
                max_distance_miles=_float(env.get("SECOND_MAX_DISTANCE_MILES")),
                max_drive_minutes=_float(
                    env.get("SECOND_MAX_DRIVE_MINUTES"),
                    DEFAULT_SECOND_MAX_DRIVE_MINUTES,
                ),
                cache_dir=cache_dir,
                distance_file=f"distances-{cache_dir}.json",
                duration_file=f"durations-{cache_dir}.json",
                active_only=False,
            )
        )

    third_email = env.get("THIRD_EMAIL", "").strip()
    if third_email:
        origin = env.get("THIRD_ORIGIN", "").strip() or (
            primary.origin if primary else WORCESTER_ORIGIN
        )
        label = env.get("THIRD_ORIGIN_LABEL", "").strip() or (
            primary.origin_label if primary else DEFAULT_ORIGIN_LABEL
        )
        cache_dir = env.get("THIRD_CACHE_DIR", "").strip() or "third"

        gender_raw = env.get("THIRD_GENDER")
        gender = (
            primary.gender
            if gender_raw is None or gender_raw.strip() == ""
            else _gender(gender_raw)
        )

        age_raw = env.get("THIRD_MAX_AGE_MONTHS")
        if age_raw is None or age_raw.strip() == "":
            max_age_months = primary.max_age_months if primary else 18
            max_age_exclusive = primary.max_age_exclusive if primary else True
        else:
            max_age_months = _max_age(age_raw, 18)
            max_age_exclusive = True

        max_size = _size(
            env.get("THIRD_MAX_SIZE"), primary.max_size if primary else "medium"
        )

        distance_raw = env.get("THIRD_MAX_DISTANCE_MILES")
        if distance_raw is None or distance_raw.strip() == "":
            # Clone + extend: double the primary profile's distance ceiling.
            max_distance = (
                primary.max_distance_miles * 2
                if primary and primary.max_distance_miles is not None
                else None
            )
        else:
            max_distance = _float(distance_raw)

        distance_file = (
            "distances.json"
            if primary is not None and origin == primary.origin
            else f"distances-{cache_dir}.json"
        )

        searches.append(
            Search(
                name="third",
                recipient=third_email,
                subject=env.get("THIRD_SUBJECT", "").strip()
                or DEFAULT_THIRD_SUBJECT,
                origin=origin,
                origin_label=label,
                gender=gender,
                max_age_months=max_age_months,
                max_age_exclusive=max_age_exclusive,
                breed_keywords=_keywords(env.get("THIRD_BREED", "")),
                max_size=max_size,
                max_distance_miles=max_distance,
                cache_dir=cache_dir,
                # Same origin as the primary search, so share its cached
                # driving distances instead of re-querying Google.
                distance_file=distance_file,
                active_only=False,
            )
        )

    return searches


def _hours(minutes: float) -> str:
    hours = minutes / 60
    return f"{hours:g}h" if hours != 1 else "1h"


def _gender_words(value: str) -> set[str]:
    """Split a gender string into words, so pairs like
    ``"Male & Female"`` match either gender."""
    return set(re.findall(r"[a-z]+", value.lower()))
