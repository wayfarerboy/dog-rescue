"""Base classes for site checkers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

# Ordered field names matching as_line() output
FIELD_NAMES = ["status", "name", "age", "gender", "breed", "location", "photo_url", "url"]
FIELD_COUNT = len(FIELD_NAMES)


@dataclass
class Dog:
    """A dog available for adoption."""

    name: str
    age: str              # "11 Months", "1 Year Old", etc.
    gender: str           # "Female", "Male"
    breed: str
    url: str              # Full profile URL (unique key)
    status: str = ""      # "Available", "For Foster", etc.
    location: str = ""    # Centre / region
    photo_url: str = ""   # Profile image URL

    def as_line(self) -> str:
        """Pipe-separated line for data file storage."""
        return " | ".join(
            [
                self.status,
                self.name,
                self.age,
                self.gender,
                self.breed,
                self.location,
                self.photo_url,
                self.url,
            ]
        )


class SiteChecker(ABC):
    """Abstract base for a site-specific dog checker.

    Subclasses implement fetch() and parse(). The base handles diffing
    against a data file and returning new dogs.
    """

    site_name: str = ""          # Display name for this site
    data_file: str = ""          # Path to data file for change detection
    # Set True for rescues that transport dogs (e.g. from abroad)
    # so distance to their origin location is irrelevant.
    bypass_distance_filter: bool = False

    def __init__(self, data_dir: str) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._data_path = self.data_dir / self.data_file

    @abstractmethod
    def fetch(self) -> str:
        """Fetch raw data from the site. Returns HTML or JSON text."""
        ...

    @abstractmethod
    def parse(self, raw: str) -> list[Dog]:
        """Parse raw data into a list of Dog objects."""
        ...

    @property
    def cached_count(self) -> int:
        """Number of dogs in the cache file (0 if no cache yet)."""
        if not self._data_path.exists():
            return 0
        return len(self._data_path.read_text().strip().splitlines())

    def _load_previous(self) -> set[str]:
        """Load previously seen dog URLs from the data file."""
        if not self._data_path.exists():
            return set()
        urls = set()
        for line in self._data_path.read_text().strip().splitlines():
            # URL is the last field in the pipe-separated line
            parts = line.rsplit(" | ", 1)
            if len(parts) == 2:
                urls.add(parts[1])
            elif line.strip():
                urls.add(line.strip())
        return urls

    def _save_current(self, dogs: list[Dog]) -> None:
        """Save current dogs to the data file."""
        self._data_path.write_text("\n".join(d.as_line() for d in dogs) + "\n")

    def diff(self, current: list[Dog]) -> list[Dog]:
        """Return dogs not seen in the previous run."""
        previous_urls = self._load_previous()
        new_dogs = [d for d in current if d.url not in previous_urls]
        return new_dogs

    def get_all(self) -> list[Dog]:
        """Fetch and parse all current dogs from the site.

        Override in checkers that need extra processing (e.g. detail-page
        scraping) before the dog list is usable.
        """
        raw = self.fetch()
        return self.parse(raw)

    def check(self) -> list[Dog]:
        """Fetch, parse, and return new dogs. Updates data file if any found.

        Always saves the cache on the first run (when no cache file exists)
        so that every site has a baseline cache file.
        """
        raw = self.fetch()
        dogs = self.parse(raw)
        new = self.diff(dogs)
        if new or not self._data_path.exists():
            self._save_current(dogs)
        return new

    def extract_from_profile(self, html: str) -> dict[str, str]:
        """Extract fields from a dog's profile/detail page HTML.

        Subclasses override this to scrape per-site profile pages.
        Return a dict of field_name→value. Only fields you can extract
        need to be present; the repair script fills in whatever is provided.
        """
        return {}

    def format_section(self, new_dogs: list[Dog], heading: str, columns: str) -> str:
        """Format new dogs as a plain-text email section."""
        if not new_dogs:
            return ""
        lines = [f"=== {heading} ===", f"New dogs available ({columns}):", ""]
        for d in new_dogs:
            lines.append(
                f"{d.status} | {d.name} | {d.age} | "
                f"{d.gender} | {d.breed} | {d.location} | {d.url}"
            )
        lines.append("")
        return "\n".join(lines)

    def format_section_html(self, new_dogs: list[Dog], site_name: str) -> str:
        """Format new dogs as an HTML email section (card layout)."""
        if not new_dogs:
            return ""

        cards: list[str] = []
        for d in new_dogs:
            name = _esc(d.name)
            age = _esc(d.age)
            gender = _esc(d.gender)
            breed = _esc(d.breed)
            location = _esc(d.location)
            url = _esc(d.url)

            photo_html = _photo_tag(d.photo_url)

            cards.append(
                '<table cellpadding="0" cellspacing="0" border="0" width="100%" '
                'style="background:#fff;border:1px solid #e0e0e0;'
                'border-radius:10px;overflow:hidden;margin-bottom:14px"><tr>'
                f'<td width="100" style="vertical-align:top">{photo_html}</td>'
                '<td style="vertical-align:top;padding:14px 16px">'
                f'<div style="font-size:16px;font-weight:700;color:#222;'
                f'margin-bottom:2px">{name}</div>'
                f'<div style="font-size:13px;color:#555;margin-bottom:1px">'
                f'{breed or "&mdash;"}</div>'
                f'<div style="font-size:12px;color:#888;margin-bottom:6px">'
                f'{gender or "&mdash;"} &middot; {age or "&mdash;"}</div>'
                f'<div style="font-size:11px;color:#aaa;margin-bottom:10px;'
                f'max-width:280px;white-space:nowrap;overflow:hidden;'
                f'text-overflow:ellipsis" title="{location}">'
                f'📍 {location or "&mdash;"}</div>'
                f'<a href="{url}" style="font-size:12px;font-weight:600;'
                f'color:#1a73e8;text-decoration:none;'
                f'border:1px solid #1a73e8;border-radius:4px;'
                f'padding:5px 12px;display:inline-block">'
                f'View profile →</a>'
                '</td></tr></table>'
            )

        count = len(new_dogs)
        label = "1 new dog matches" if count == 1 else f"{count} new dogs match"

        return (
            '<div style="margin-bottom:24px">'
            f'<h2 style="font-size:17px;font-weight:700;color:#222;'
            f'margin:0 0 2px 0">{_esc(site_name)}</h2>'
            f'<p style="font-size:12px;color:#aaa;margin:0 0 12px 0">'
            f'{label} your criteria</p>'
            + "".join(cards)
            + "</div>"
        )


def _esc(text: str | None) -> str:
    """Escape HTML entities in a string. None is treated as empty."""
    return ((text or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _photo_tag(photo_url: str) -> str:
    """Return an <img> tag if photo_url is set, otherwise a paw-placeholder div."""
    if photo_url:
        safe_url = _esc(photo_url)
        return (
            f'<img src="{safe_url}" alt="🐾" width="100" height="100" '
            'style="border-radius:0;object-fit:cover;display:block" />'
        )
    return (
        '<div style="width:100px;height:100px;background:#f0ede8;'
        'text-align:center;line-height:100px;'
        'font-size:40px">🐾</div>'
    )
