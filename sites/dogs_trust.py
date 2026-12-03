"""Dogs Trust site checker — uses the GraphQL API.

Fetches every dog aged under 5 years nationally (any size, any gender).
Criteria and distance/drive-time filtering happen per search profile in
dog_rescue.py, so the same feed serves every recipient.
"""

from __future__ import annotations

from datetime import date
import re

import requests

from .base import Dog, SiteChecker


class DogsTrustChecker(SiteChecker):
    site_name = "Dogs Trust"
    data_file = "dogs-trust.txt"

    API_URL = "https://www.dogstrust.org.uk/api/df-search/graphql"

    QUERY = """
    query Search($page: Int!) {
      searchFilterDogs(where: {
        page: $page,
        sort: "NEW",
        age: [
          "Under 6 months", "6 - 12 months",
          "1 - 2 years", "2 - 5 years"
        ],
        noReserved: true,
        isUnderdog: false,
        liveWithCats: false,
        liveWithDogs: false,
        liveWithPreschool: false,
        liveWithPrimary: false,
        liveWithSecondary: false
      }) {
        totalResults
        results {
          name
          url
          dob
          gender
          breed
          frontEndBreedName
          size
          centreName
          status
          location {
            latitude
            longitude
          }
          media {
            images {
              src
            }
          }
        }
      }
    }
    """

    def __init__(self, data_dir: str) -> None:
        super().__init__(data_dir)

    def fetch(self) -> str:
        """Fetch all pages, return combined JSON array string."""
        import json

        all_results: list[dict] = []
        page = 0

        while True:
            payload = {"query": self.QUERY, "variables": {"page": page}}
            resp = requests.post(
                self.API_URL,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()

            sr = data.get("data", {}).get("searchFilterDogs", {})
            total = sr.get("totalResults", 0)
            results = sr.get("results", [])
            if not results:
                break

            all_results.extend(results)

            page += 1
            if total <= len(all_results):
                break

        return json.dumps(all_results)

    def parse(self, raw: str) -> list[Dog]:
        import json

        dogs: list[Dog] = []

        try:
            results = json.loads(raw)
        except json.JSONDecodeError:
            return []

        for d in results:
            name = d.get("name", "")
            dob_str = d.get("dob", "")
            url_path = d.get("url", "")
            url = f"https://www.dogstrust.org.uk{url_path}"
            breed = (
                d.get("frontEndBreedName")
                or d.get("breed")
                or self._breed_from_url(url_path)
                or ""
            )
            centre = d.get("centreName", "")
            status = d.get("status", "")
            gender = "Female" if d.get("gender") == "F" else d.get("gender", "")
            age_str = self._compute_age(dob_str)
            photo_url = self._first_image(d)

            dogs.append(
                Dog(
                    name=name,
                    age=age_str,
                    gender=gender,
                    breed=breed,
                    url=url,
                    status=status,
                    location=centre,
                    photo_url=photo_url,
                )
            )

        return dogs

    @staticmethod
    def _breed_from_url(url: str) -> str:
        """Derive a breed label from the URL slug.

        The API returns null breeds for many dogs, but the URL always
        carries one: ``/rehoming/dogs/retriever-labrador/3668773``.
        """
        m = re.search(r"/dogs/([^/]+)/", url or "")
        if not m:
            return ""
        return m.group(1).replace("-", " ").title()

    @staticmethod
    def _first_image(d: dict) -> str:
        """Return the src of the first image from media, or empty string."""
        media = d.get("media") or {}
        images = media.get("images") or []
        if images:
            return images[0].get("src", "")
        return ""

    def extract_from_profile(self, html: str) -> dict[str, str]:
        """Extract photo_url from a Dogs Trust profile page.

        The page is Gatsby-rendered; the first dog image lives in a
        <picture> inside the hero carousel with path
        /images/800x600/dogs/{refId}/...
        """
        import re

        result: dict[str, str] = {}

        # Match the first dog-specific image in the carousel.
        # The src contains the full image URL; srcSet variants have .webp appended.
        # We want the non-webp version (jpg/png) — look for src (not srcSet).
        match = re.search(
            r'src="(https://www\.dogstrust\.org\.uk/images/800x600/dogs/\d+/[^"]+)"',
            html,
        )
        if match:
            result["photo_url"] = match.group(1)

        return result

    @staticmethod
    def _compute_age(dob_str: str) -> str:
        """Compute a human-readable age from a YYYY-MM-DD date string."""
        if not dob_str:
            return ""
        try:
            d = date.fromisoformat(dob_str)
            today = date.today()
            months = (today.year - d.year) * 12 + (today.month - d.month)
            if months < 12:
                return f"{months} Months"
            years = months // 12
            return f"{years} Year{'s' if years > 1 else ''} Old"
        except (ValueError, TypeError):
            return dob_str
