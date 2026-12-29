#!/usr/bin/env python3.14
"""Dog Rescue — check multiple adoption sites for new dogs matching each
search profile's criteria (breed, gender, age, drive time) and email the
new dogs to that profile's recipient.

Usage:  python3 dog_rescue.py [--dry-run] [--no-email] [--only PROFILE]
Cron:   0 6-22 * * * /path/to/dog-rescue/.venv/bin/python /path/to/dog-rescue/dog_rescue.py
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from distance_lookup import (
    DistanceLookup,
    evaluate_rescue_centers,
    filter_dogs_by_drive,
)
from searches import (
    Search,
    load_cached_urls,
    load_searches,
    save_cached_dogs,
)
from too_far import TooFarList

SCRIPT_DIR = Path(__file__).resolve().parent
DATA_DIR = SCRIPT_DIR / "data"

_HTML_WRAPPER = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
</head>
<body style="margin:0;padding:24px;background:#f5f5f5;
      font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif">
<div style="max-width:520px;margin:0 auto">
<h1 style="font-size:22px;font-weight:700;color:#222;margin:0 0 4px 0">{subject}</h1>
<p style="font-size:13px;color:#888;margin:0 0 24px 0">{criteria}</p>
{content}
<div style="padding:16px 0 0 0;border-top:1px solid #e0e0e0;font-size:11px;color:#aaa;margin-top:8px">
Dog Rescue &mdash; automated notification
</div>
</div>
</body>
</html>"""


def load_env() -> dict[str, str]:
    """Load .env file into a dict. Simple parser, no dependencies."""
    env: dict[str, str] = {}
    env_path = SCRIPT_DIR / ".env"
    if not env_path.exists():
        return env
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def _send_email(
    api_key: str,
    sender: str,
    recipient: str,
    subject: str,
    text_body: str,
    html_body: str,
) -> None:
    """Send one notification email through the SMTP2Go API."""
    payload = {
        "api_key": api_key,
        "to": [recipient],
        "sender": sender,
        "subject": subject,
        "text_body": text_body,
        "html_body": html_body,
    }
    req = urllib.request.Request(
        "https://api.smtp2go.com/v3/email/send",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        result = json.loads(resp.read().decode("utf-8"))
    data = result.get("data", {})
    if data.get("succeeded", 0) < 1:
        raise RuntimeError(
            "; ".join(data.get("failures", [])) or "SMTP2Go accepted no recipients"
        )


def _regenerate_html(search: Search | None = None) -> None:
    """Refresh the permanently-served HTML after new dogs are found."""
    try:
        if search is not None and search.name != "main":
            import list_dogs
            from ignore import IgnoredList

            results = list_dogs.list_cached_for_search(str(DATA_DIR), search)
            out = SCRIPT_DIR / f"dogs-{search.name}.html"
            out.write_text(
                list_dogs.format_html(
                    results,
                    ignored=IgnoredList(str(DATA_DIR)),
                    summary_base=search.criteria_label(),
                )
            )
            print(f"Regenerated {out.name}.")
            return
        subprocess.run(
            [sys.executable, str(SCRIPT_DIR / "list_dogs.py"), "--html", "--cached"],
            cwd=SCRIPT_DIR,
            timeout=120,
        )
        print("Regenerated dogs.html.")
    except Exception as exc:
        print(f"Warning: could not regenerate dogs.html: {exc}", file=sys.stderr)


def _dirty_source_files() -> list[str]:
    """Return uncommitted Python changes in the working tree.

    Cron executes the working tree directly, so a half-edited scraper can
    send a broken or partial email. Real runs therefore refuse to start
    while Python sources are dirty; ``--dry-run`` is exempt.
    """
    try:
        proc = subprocess.Popen(
            ["git", "status", "--porcelain", "--", "*.py"],
            cwd=SCRIPT_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        out, _ = proc.communicate(timeout=10)
    except Exception:
        return []
    if proc.returncode != 0:
        return []
    return [line.rstrip() for line in out.splitlines() if line.strip()]


@contextlib.contextmanager
def _run_lock():
    """Hold an exclusive lock so cron runs cannot overlap."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    lock_path = DATA_DIR / ".dog_rescue.lock"
    with open(lock_path, "w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def main(dry_run: bool = False, no_email: bool = False, only: str | None = None) -> None:
    if not dry_run and not no_email:
        dirty = _dirty_source_files()
        if dirty:
            print(
                "Skipping run: Python sources have uncommitted changes "
                "(cron would otherwise execute a half-edited tree):",
                file=sys.stderr,
            )
            for line in dirty:
                print(f"  {line}", file=sys.stderr)
            return

    with _run_lock() as acquired:
        if not acquired:
            print(
                "Skipping run: another dog_rescue process holds the lock.",
                file=sys.stderr,
            )
            return
        _run(dry_run, no_email=no_email, only=only)


def _run(
    dry_run: bool = False, no_email: bool = False, only: str | None = None
) -> None:
    env = load_env()
    all_searches = load_searches(env)

    if not all_searches:
        print("Error: EMAIL not set in .env", file=sys.stderr)
        sys.exit(1)

    if only:
        searches = [s for s in all_searches if s.name == only]
        if not searches:
            print(f"Error: unknown search profile {only!r}", file=sys.stderr)
            sys.exit(1)
    else:
        searches = all_searches

    api_key = env.get("GOOGLE_MAPS_API_KEY", "")
    smtp_key = env.get("SMTP2GO_API_KEY", "")
    sender = env.get("SMTP2GO_SENDER", "").strip() or all_searches[0].recipient

    # One distance cache per origin (miles +, for drive-time searches, minutes).
    lookups: dict[str, DistanceLookup] = {
        search.name: DistanceLookup(
            str(DATA_DIR),
            api_key=api_key,
            origin=search.origin,
            distance_file=search.distance_file,
            duration_file=search.duration_file,
        )
        for search in all_searches
    }

    # Import site checkers from shared registry
    from sites.registry import get_checkers

    too_far = TooFarList(str(DATA_DIR))
    primary = next(
        (s for s in all_searches if s.name == "main"), all_searches[0]
    )

    for search in searches:
        needs_lookup = (
            search.max_distance_miles is not None
            or search.max_drive_minutes is not None
        )
        if needs_lookup and not api_key:
            print(
                f"Warning: GOOGLE_MAPS_API_KEY not set — the {search.name} "
                f"search can only distance-filter centres already cached.",
                file=sys.stderr,
            )

    # Evaluate single-location rescues that are too far for the primary user.
    if primary.active_only and primary.max_distance_miles is not None:
        newly_excluded = evaluate_rescue_centers(
            str(DATA_DIR), lookups[primary.name], primary.max_distance_miles, too_far
        )
        for site_name, location, distance in newly_excluded:
            print(
                f"Added '{site_name}' to too-far list "
                f"(single location '{location}' at {distance:.1f} mi > "
                f"{primary.max_distance_miles} mi)",
                file=sys.stderr,
            )

    # Only scrape too-far sites when some profile actually wants them.
    all_checkers = get_checkers(str(DATA_DIR))
    active_sites = (
        {c.site_name for c in all_checkers if c.site_name not in too_far}
        if primary.active_only
        else None
    )
    if any(not s.active_only for s in searches):
        checkers = all_checkers
    else:
        checkers = [c for c in all_checkers if c.site_name not in too_far]

    # Scrape every site once; each search filters the same fetched data.
    scraped: list[tuple[object, list]] = []
    total_listed = 0
    for checker in checkers:
        try:
            dogs = checker.get_all()
        except Exception as exc:
            print(f"{checker.site_name}: ✗ Error: {exc}", file=sys.stderr)
            continue
        scraped.append((checker, dogs))
        total_listed += len(dogs)

    for search in searches:
        _run_search(
            search,
            searches,
            scraped,
            total_listed,
            lookups[search.name],
            active_sites,
            smtp_key,
            sender,
            dry_run,
            no_email=no_email,
        )


def _run_search(
    search: Search,
    searches: list[Search],
    scraped: list[tuple[object, list]],
    total_listed: int,
    distance_lookup: DistanceLookup,
    active_sites: set[str] | None,
    smtp_key: str,
    sender: str,
    dry_run: bool,
    no_email: bool = False,
) -> None:
    """Filter the shared scrape for one search and email its new dogs."""
    prefix = "" if len(searches) == 1 else f"[{search.name}] "
    text_sections: list[str] = []
    html_sites: list[tuple[str, list]] = []
    total_matched = 0
    checked = 0
    first_checker = scraped[0][0] if scraped else None

    for checker, all_dogs in scraped:
        if (
            search.active_only
            and active_sites is not None
            and checker.site_name not in active_sites
        ):
            continue

        checked += 1
        listed = len(all_dogs)
        dogs = all_dogs
        parts: list[str] = []

        # Never notify about dogs a rescue has already reserved.
        if dogs:
            before = len(dogs)
            dogs = [
                d for d in dogs if "reserved" not in (d.status or "").lower()
            ]
            removed = before - len(dogs)
            if removed:
                parts.append(f"—{removed} reserved")

        if (
            dogs
            and (
                search.max_distance_miles is not None
                or search.max_drive_minutes is not None
            )
            and not getattr(checker, "bypass_distance_filter", False)
        ):
            before = len(dogs)
            dogs = filter_dogs_by_drive(
                dogs,
                distance_lookup,
                search.max_distance_miles,
                search.max_drive_minutes,
            )
            removed = before - len(dogs)
            if removed:
                parts.append(f"—{removed} far")

        dogs, profile_parts = search.select(dogs)
        parts.extend(profile_parts)

        matched = len(dogs)
        total_matched += matched

        cache_path = search.cache_path(DATA_DIR, checker.data_file)
        previous_urls = load_cached_urls(cache_path)
        new_dogs = [d for d in dogs if d.url not in previous_urls]
        cached_count = matched - len(new_dogs)

        # Save matched dogs so the next run's diff is against this search.
        # A dry run must not consume dogs the next real run should report.
        if (new_dogs or not cache_path.exists()) and not dry_run:
            save_cached_dogs(cache_path, dogs)

        filters = (" " + " ".join(parts)) if parts else ""

        if matched:
            print(
                f"{prefix}{checker.site_name}: {listed} listed{filters} → "
                f"{matched} matched ({cached_count} cached, {len(new_dogs)} new)",
                file=sys.stderr,
            )
            if new_dogs:
                section = checker.format_section(
                    new_dogs,
                    checker.site_name,
                    "Status | Name | Age | Gender | Breed | Location | Link",
                )
                if section:
                    text_sections.append(section)
                    html_sites.append((checker.site_name, new_dogs))
        elif parts:
            print(
                f"{prefix}{checker.site_name}: {listed} listed{filters} → 0 matched",
                file=sys.stderr,
            )
        else:
            print(
                f"{prefix}{checker.site_name}: {listed} listed → 0 matched",
                file=sys.stderr,
            )

    if not text_sections:
        print(
            f"\n{prefix}{total_listed} listed across {checked} rescues, "
            f"{total_matched} matched criteria — none new.",
            file=sys.stderr,
        )
        if no_email:
            _regenerate_html(search)
        return

    print(
        f"\n{prefix}{total_matched} dog(s) matched — "
        f"sending email to {search.recipient}..."
    )

    text_body = (
        "New dogs available for adoption:\n"
        "------------------------------------------------------\n\n"
        + "\n".join(text_sections)
    )

    html_parts: list[str] = []
    for site_name, dogs in html_sites:
        html_parts.append(first_checker.format_section_html(dogs, site_name))
    html_body = _HTML_WRAPPER.format(
        subject=search.subject,
        criteria=search.criteria_label(),
        content="\n".join(html_parts),
    )

    if dry_run:
        print("\n── DRY RUN ──")
        print(f"To: {search.recipient}")
        print(f"From: {sender}")
        print(f"Subject: {search.subject}")
        print(f"\n{text_body}")
        print(f"\nTotal dogs: {sum(len(dogs) for _, dogs in html_sites)}")
        return

    if no_email:
        print(f"\n[{search.name}] cache updated; email skipped (--no-email).")
        _regenerate_html(search)
        return

    if not smtp_key:
        print("Error: SMTP2GO_API_KEY not set in .env", file=sys.stderr)
        sys.exit(1)

    try:
        _send_email(
            smtp_key,
            sender,
            search.recipient,
            search.subject,
            text_body,
            html_body,
        )
        print("Email sent.")
    except urllib.error.HTTPError as exc:
        detail = ""
        with contextlib.suppress(Exception):
            detail = exc.read().decode("utf-8")
        print(f"Error sending email (HTTP {exc.code}): {detail}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"Error sending email: {exc}", file=sys.stderr)
        sys.exit(1)

    _regenerate_html(search)


if __name__ == "__main__":
    only = None
    if "--only" in sys.argv:
        idx = sys.argv.index("--only")
        if idx + 1 >= len(sys.argv):
            print("Error: --only requires a search profile name", file=sys.stderr)
            sys.exit(1)
        only = sys.argv[idx + 1]
    main(
        dry_run="--dry-run" in sys.argv,
        no_email="--no-email" in sys.argv,
        only=only,
    )
