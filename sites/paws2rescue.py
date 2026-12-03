"""Paws2Rescue site checker.

The site moved from WordPress to a static Astro build in late 2025.
Listing cards at ``/dogs/`` carry name, sex and location; age lives on each
dog's ``/dog/<slug>/`` profile page, which ``get_all()`` scrapes.
"""

from __future__ import annotations

import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from .base import Dog, SiteChecker

BASE_URL = "https://paws2rescue.com"
LISTING_URL = f"{BASE_URL}/dogs/"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0 Safari/537.36"
    ),
}

# Live profiles pack several fields into one <p>, e.g.
# "Name: … Gender: … Age: approx. 3 Years old DOB approx. 2023 …".
# Stop each field at the next known label instead of requiring the whole
# paragraph to be that field.
_FIELD_END = (
    r"(?=\s+(?:dob|date\s+of\s+birth|estimated\s+size|size|breed|"
    r"gender|sex|name)\b|$)"
)
_AGE_RE = re.compile(r"\bage\s*:\s*(?P<age>.+?)" + _FIELD_END, re.IGNORECASE)
_BREED_RE = re.compile(r"\bbreed\s*:\s*(?P<breed>.+?)" + _FIELD_END, re.IGNORECASE)
# Some profiles (e.g. Bertie) omit the Age field and only state the age in
# prose: "She is 6-7 years old" / "a gentle 8-year-old girl".
_PROSE_AGE_RE = re.compile(
    r"\b(?:is|aged)\s+(?:approx\.?\s*)?"
    r"(?P<num>\d+(?:\.\d+)?(?:\s*[-\u2013\u2014]\s*\d+(?:\.\d+)?)?)\s*"
    r"(?P<unit>years?|yrs?|months?|weeks?)\s+old\b",
    re.IGNORECASE,
)
_HYPHEN_AGE_RE = re.compile(
    r"\b(?P<num>\d+)\s*[-\u2013\u2014]\s*year\s*[-\u2013\u2014]\s*old\b",
    re.IGNORECASE,
)


class Paws2RescueChecker(SiteChecker):
    site_name = "Paws2Rescue"
    data_file = "paws2rescue.txt"
    bypass_distance_filter = True  # Dogs transported from Romania to UK

    # ── public API ──────────────────────────────────────────────────

    def fetch(self) -> str:
        """Fetch the dog listing page."""
        resp = requests.get(LISTING_URL, headers=_HEADERS, timeout=30)
        resp.raise_for_status()
        resp.encoding = "utf-8"  # server omits charset; 1½ otherwise mojibakes
        return resp.text

    def parse(self, raw: str) -> list[Dog]:
        """Parse listing cards into Dog objects (age comes from detail)."""
        soup = BeautifulSoup(raw, "html.parser")
        dogs: list[Dog] = []

        for tile in soup.select("ul[data-dogs] li.tile"):
            link = tile.select_one("h2 a")
            if not link:
                continue
            href = link.get("href", "")
            if not href:
                continue
            name = " ".join(link.get_text(" ", strip=True).split())

            # Reserved / not-yet-available dogs are dropped from the feed
            # so a status flip back to available is reported as new.
            tile_text = " ".join(tile.get_text(" ", strip=True).lower().split())
            if any(
                marker in tile_text for marker in ("reserved", "available soon", "soon available")
            ):
                continue

            photo_url = ""
            img = tile.select_one(".pic img")
            if img:
                photo_url = img.get("src", "") or img.get("data-src", "") or ""

            # The site marks some dogs "(Senior)" in the title; the detail
            # page often omits an age, so keep the label for age filtering.
            age = "Senior" if "senior" in tile_text else ""

            dogs.append(
                Dog(
                    name=name,
                    age=age,  # Otherwise filled from detail
                    gender=self._normalize_gender(tile.get("data-sex", "")),
                    breed="",  # Filled from detail page
                    url=urljoin(BASE_URL, href),
                    status="Available",
                    location=tile.get("data-location", ""),
                    photo_url=photo_url,
                )
            )

        return dogs

    def get_all(self) -> list[Dog]:
        """Fetch the listing, then fill age/breed from each dog's profile."""
        dogs = self.parse(self.fetch())
        for dog in dogs:
            try:
                detail_html = self._fetch_detail(dog.url)
            except Exception:
                continue
            age, breed, photo_url = self._parse_detail(detail_html)
            if age:
                dog.age = age
            if breed:
                dog.breed = breed
            if photo_url and not dog.photo_url:
                dog.photo_url = photo_url
        return dogs

    def extract_from_profile(self, html: str) -> dict[str, str]:
        """Extract age/breed from a profile page (used by repair_cache)."""
        age, breed, _ = self._parse_detail(html)
        fields: dict[str, str] = {}
        if age:
            fields["age"] = age
        if breed:
            fields["breed"] = breed
        return fields

    # ── internal helpers ────────────────────────────────────────────

    def _fetch_detail(self, url: str) -> str:
        resp = requests.get(url, headers=_HEADERS, timeout=30)
        resp.raise_for_status()
        resp.encoding = "utf-8"
        return resp.text

    def _parse_detail(self, html: str) -> tuple[str, str, str]:
        """Parse age, breed and photo_url from a profile page."""
        soup = BeautifulSoup(html, "html.parser")
        age = ""
        breed = ""
        texts = [" ".join(p.get_text(" ", strip=True).split()) for p in soup.select("p")]
        for text in texts:
            if not age and (m := _AGE_RE.search(text)):
                age = _clean_age(m.group("age"))
            if not breed and (m := _BREED_RE.search(text)):
                breed = m.group("breed").strip()
        if not age:
            age = _age_from_prose(texts)
        return age, breed, self._extract_og_image(soup)

    @staticmethod
    def _extract_og_image(soup) -> str:
        for selector in (
            'meta[property="og:image"]',
            'meta[name="twitter:image"]',
        ):
            meta = soup.select_one(selector)
            if meta and meta.get("content"):
                return meta["content"]
        return ""

    @staticmethod
    def _normalize_gender(raw: str) -> str:
        """Normalise the site's "Good Girl" / "Good Boy" labels."""
        lower = (raw or "").lower()
        if "girl" in lower or "female" in lower:
            return "Female"
        if "boy" in lower or "male" in lower:
            return "Male"
        return raw or ""


def _age_from_prose(texts: list[str]) -> str:
    """Fall back to an age mentioned in a profile's prose."""
    for text in texts:
        if m := _PROSE_AGE_RE.search(text):
            unit = m.group("unit").lower()
            unit = {"yr": "year", "yrs": "years"}.get(unit, unit)
            return f"{m.group('num')} {unit.capitalize()}"
        if m := _HYPHEN_AGE_RE.search(text):
            return f"{m.group('num')} Years"
    return ""


def _clean_age(value: str) -> str:
    """Normalise "2 Years old" / "7 Months" to a compact age label."""
    text = " ".join(value.split())
    text = re.sub(r"^(?:approx\.?|approximately|about)\s+", "", text, flags=re.IGNORECASE)
    for suffix in (" old", "old"):
        if text.lower().endswith(suffix):
            text = text[: -len(suffix)].strip()
    return text
