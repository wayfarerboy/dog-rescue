"""Many Tears Rescue site checker."""

import re

import requests
from bs4 import BeautifulSoup

from .base import Dog, SiteChecker


class ManyTearsChecker(SiteChecker):
    site_name = "Many Tears Rescue"
    data_file = "many-tears.txt"

    # Age/gender/breed criteria are applied per search profile, so fetch
    # every dog young enough for any profile (all genders and sizes).
    # 3-7 years is included because the widest profile allows up to 5.
    URL = "https://www.manytearsrescue.org/adopt/dogs/"
    AGE_GROUPS = (
        "six_months_and_under",
        "seven_months_to_two_years",
        "three_years_to_seven_years",
    )

    def _fetch_page(self, url: str) -> str:
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
        return resp.text

    def fetch(self) -> str:
        """Fetch all listing pages for the relevant age groups."""
        cards: list[str] = []
        for group in self.AGE_GROUPS:
            url = f"{self.URL}?age_range_group={group}"
            html = self._fetch_page(url)
            soup = BeautifulSoup(html, "html.parser")
            cards.extend(str(card) for card in soup.select("a.animal-card"))

            pages = [
                int(a.get_text(strip=True))
                for a in soup.select(".pagination__numbers a")
                if a.get_text(strip=True).isdigit()
            ]
            for page in range(2, max(pages, default=1) + 1):
                soup = BeautifulSoup(
                    self._fetch_page(f"{url}&page={page}"), "html.parser"
                )
                cards.extend(str(card) for card in soup.select("a.animal-card"))

        return "<html><body>" + "".join(cards) + "</body></html>"

    def parse(self, raw: str) -> list[Dog]:
        soup = BeautifulSoup(raw, "html.parser")
        dogs: list[Dog] = []

        for card in soup.select("a.animal-card"):
            href = card.get("href", "")
            if not href:
                continue

            url = f"https://www.manytearsrescue.org{href}"
            name = self._text(card, "h3")
            breed = self._text(card, ".icon.breed")
            age = self._text(card, ".icon.age")
            sex = self._text(card, ".icon.sex")
            location = self._text(card, ".icon.location")
            photo_url = self._image_url(card)

            # Fetch detail page for status extraction
            detail_html = self._fetch_detail_page(url)
            profile = self.extract_from_profile(detail_html)
            status = profile.get("status", "")

            # Filter out reserved / home-found dogs
            if status in ("Reserved", "Home Found"):
                continue

            dogs.append(
                Dog(
                    name=name,
                    age=age,
                    gender=sex,
                    breed=breed,
                    url=url,
                    status=status,
                    location=location,
                    photo_url=photo_url,
                )
            )

        return dogs

    def _fetch_detail_page(self, url: str) -> str:
        """Fetch a dog detail page. Overrideable for testing."""
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
        return resp.text

    @staticmethod
    def _text(soup, selector: str) -> str:
        el = soup.select_one(selector)
        return el.get_text(strip=True) if el else ""

    def extract_from_profile(self, html: str) -> dict[str, str]:
        """Extract photo_url and status from a Many Tears profile page."""
        result: dict[str, str] = {}

        # Photo from og:image meta tag
        match = re.search(
            r'<meta\s+property="og:image"\s+content="([^"]+)"',
            html,
        )
        if match:
            path = match.group(1)
            result["photo_url"] = f"https://www.manytearsrescue.org{path}"

        # Status text (e.g. "Available for Adoption", "Reserved")
        status_match = re.search(
            r'(Available for Adoption|Reserved|Foster|Home Found)',
            html,
        )
        if status_match:
            result["status"] = status_match.group(1)

        return result

    @staticmethod
    def _image_url(card) -> str:
        """Extract image URL from background-image style on .animal-card__image."""
        img_div = card.select_one(".animal-card__image")
        if not img_div:
            return ""
        style = img_div.get("style", "")
        match = re.search(r"url\('([^']+)'\)", style)
        if match:
            path = match.group(1)
            return f"https://www.manytearsrescue.org{path}"
        return ""
