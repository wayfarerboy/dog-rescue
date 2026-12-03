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

_AGE_RE = re.compile(
    r"age\s*:\s*(?:approx\.?\s*)?(?P<age>.+)", re.IGNORECASE
)
_BREED_RE = re.compile(r"breed\s*:\s*(?P<breed>.+)", re.IGNORECASE)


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
                marker in tile_text
                for marker in ("reserved", "available soon", "soon available")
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
                    age=age,                      # Otherwise filled from detail
                    gender=self._normalize_gender(tile.get("data-sex", "")),
                    breed="",                      # Filled from detail page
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
        for p in soup.select("p"):
            text = " ".join(p.get_text(" ", strip=True).split())
            if not age and (m := _AGE_RE.fullmatch(text)):
                age = _clean_age(m.group("age"))
            elif not breed and (m := _BREED_RE.fullmatch(text)):
                breed = m.group("breed").strip()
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


def _clean_age(value: str) -> str:
    """Normalise "2 Years old" / "7 Months" to a compact age label."""
    text = " ".join(value.split())
    for suffix in (" old", "old"):
        if text.lower().endswith(suffix):
            text = text[: -len(suffix)].strip()
    return text
