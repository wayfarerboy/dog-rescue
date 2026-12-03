"""Wild Acre Rescue site checker.

The site (rebuilt in late 2025) lists pets at ``/pets?pet_type[]=dog``.
Each listing card carries name, gender, breed and location; the estimated
age and status live on the pet's detail page, so ``get_all()`` enriches
each dog from its profile.
"""

from __future__ import annotations

import requests
from bs4 import BeautifulSoup

from .base import Dog, SiteChecker

LISTING_URL = "https://wildacrerescue.co.uk/pets?pet_type%5B%5D=dog"
LOCATION = "West Midlands"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0 Safari/537.36"
    ),
}


class WildAcreChecker(SiteChecker):
    site_name = "Wild Acre Rescue"
    data_file = "wild-acre.txt"

    def fetch(self) -> str:
        resp = requests.get(LISTING_URL, headers=_HEADERS, timeout=30)
        resp.raise_for_status()
        return resp.text

    def parse(self, raw: str) -> list[Dog]:
        """Parse the listing page into Dog objects (age comes from detail)."""
        soup = BeautifulSoup(raw, "html.parser")
        dogs: list[Dog] = []

        for card in soup.select(".animal__item"):
            title_el = card.select_one(".animal__content h4.title a")
            if not title_el:
                continue
            name = title_el.get_text(" ", strip=True)
            href = title_el.get("href", "")
            if not name or not href:
                continue

            info = self._card_fields(card)

            location_el = card.select_one(".location span")
            location = (
                location_el.get_text(" ", strip=True)
                if location_el
                else LOCATION
            )

            photo_url = ""
            img_el = card.select_one(".animal__thumb img")
            if img_el:
                photo_url = img_el.get("src", "") or img_el.get("data-src", "") or ""

            status = "Reserved" if "reserved" in card.get_text(" ").lower() else "Available"

            dogs.append(
                Dog(
                    name=name,
                    age="",
                    gender=info.get("Gender", ""),
                    breed=info.get("Breed", ""),
                    url=href,
                    status=status,
                    location=location or LOCATION,
                    photo_url=photo_url,
                )
            )

        return dogs

    def get_all(self) -> list[Dog]:
        """Fetch the listing, then enrich each dog from its profile page."""
        dogs = self.parse(self.fetch())
        for dog in dogs:
            try:
                fields = self.extract_from_profile(self._fetch_detail(dog.url))
            except Exception:
                continue
            dog.age = fields.get("age", "") or dog.age
            dog.breed = fields.get("breed", "") or dog.breed
            dog.gender = fields.get("gender", "") or dog.gender
            dog.status = fields.get("status", "") or dog.status
        return dogs

    def extract_from_profile(self, html: str) -> dict[str, str]:
        """Extract age/breed/gender/status from a pet detail page."""
        soup = BeautifulSoup(html, "html.parser")
        fields: dict[str, str] = {}
        for li in soup.select("li"):
            label_el = li.find("span")
            if not label_el:
                continue
            label = label_el.get_text(" ", strip=True).rstrip(":").strip().lower()
            value = li.get_text(" ", strip=True)[len(label_el.get_text(" ", strip=True)):].strip()
            if label in {"estimated age", "age"}:
                fields["age"] = _clean_age(value)
            elif label == "breed":
                fields["breed"] = value
            elif label == "gender":
                fields["gender"] = value
            elif label == "status":
                fields["status"] = value
        return fields

    def _fetch_detail(self, url: str) -> str:
        resp = requests.get(url, headers=_HEADERS, timeout=30)
        resp.raise_for_status()
        return resp.text

    @staticmethod
    def _card_fields(card) -> dict[str, str]:
        """Extract "Gender: Female"-style fields from a listing card."""
        fields: dict[str, str] = {}
        for li in card.select(".pet-info li"):
            text = li.get_text(" ", strip=True)
            if ":" not in text:
                continue
            label, _, value = text.partition(":")
            fields[label.strip()] = value.strip()
        return fields


def _clean_age(value: str) -> str:
    """Normalise "Approx. 4 months old" -> "4 months"."""
    text = value.strip()
    for prefix in ("approx.", "approximately", "about"):
        if text.lower().startswith(prefix):
            text = text[len(prefix):].strip()
    for suffix in ("old",):
        if text.lower().endswith(suffix):
            text = text[: -len(suffix)].strip()
    return text
