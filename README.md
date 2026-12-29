# Dog Rescue

Checks 24 dog adoption websites for new dogs matching each search
profile's criteria, filters by driving distance from each profile's origin,
and sends email notifications via the SMTP2Go API.

## Quick start

```bash
./dogs
```

That single command launches the interactive menu — the one point of entry for
everything (list dogs, browse & mark ignored dogs, daily email check, cache
management, distances, tests). Full walkthrough in [`MANUAL.md`](MANUAL.md);
on-screen help is also one keypress away inside the menu (option **1**).

## Sites monitored

| Site | Method |
|------|--------|
| **All Dogs Matter** | HTML scrape → paginated listing |
| **Amicii Dog Rescue** | HTML scrape → embedded JSON |
| **Blue Cross (Bromsgrove, Burford)** | headless Chromium → detail pages |
| **Brighter Days Rescue** | HTML scrape → detail pages |
| **Cheltenham Animal Shelter** | HTML scrape → detail pages |
| **Cotswolds Dogs & Cats Home** | HTML scrape → detail pages |
| **Dogs Trust** | GraphQL API |
| **East Midlands Dog Rescue** | HTML scrape → detail pages |
| **Forest Dog Rescue** | HTML scrape → detail pages |
| **German Shepherd Rescue (GSDR)** | HTML scrape → detail pages |
| **Jerry Green Dog Rescue** | HTML scrape |
| **Many Tears Rescue** | URL query params → HTML scrape |
| **Paws2Rescue** | HTML scrape → detail pages |
| **Pro Dogs Direct** | HTML scrape |
| **Raystede** | JSON API |
| **RSPCA Brighton** | HTML scrape → detail pages |
| **Second Chance Spaniel Rescue** | HTML scrape |
| **Small Dog Rescue** | HTML scrape |
| **South East Dog Rescue** | HTML scrape → detail pages |
| **Spaniel Aid** | HTML scrape |
| **Starfish Dog Rescue** | HTML scrape → detail pages |
| **Wild Acre Rescue** | HTML scrape → detail pages |
| **Wythall Animal Sanctuary** | HTML scrape → detail pages |

The canonical list lives in `sites/registry.py`. Disabled checkers are
commented out there with the reason (currently Birmingham Dogs Home: 403/timeouts).
Blue Cross needs the optional Playwright dependency (`uv sync --extra playwright`
then `uv run playwright install chromium`); without it the checker falls back to
cloudscraper, which the site's Cloudflare challenge usually rejects.

## Setup

```bash
uv sync
cp .env.example .env   # edit with your email, SMTP2Go key + Google Maps API key
```

### `.env` config

| Variable | Description |
|----------|-------------|
| `EMAIL` | Your email address for notifications |
| `SUBJECT` | Email subject line |
| `GOOGLE_MAPS_API_KEY` | Google Maps Distance Matrix API key |
| `MAX_DISTANCE_MILES` | Max driving distance from Worcester (default: 120) |
| `GENDER` | Gender for the primary search (`Female` by default; `any` for all) |
| `MAX_AGE_MONTHS` | Age ceiling for the primary search, exclusive (default: 18; `any` = no limit) |
| `MAX_SIZE` | Largest acceptable dog size (`small`, `medium`, `large`, `giant`, `any`; default: `medium`) — classified from the listed breed |
| `SECOND_EMAIL` | Optional second recipient — enables a second search |
| `SECOND_ORIGIN` | Address the second search measures from (default: `BB11 4RL, UK`) |
| `SECOND_MAX_DRIVE_MINUTES` | Max driving time in minutes for the second search (default: 120) |
| `SECOND_BREED` | Comma-separated breed keywords, e.g. `labrador` (any gender by default) |
| `SECOND_GENDER` | Gender for the second search (`any`, `Male`, `Female`) |
| `SECOND_MIN_AGE_MONTHS` | Minimum age in months for the second search (default: none) |
| `SECOND_MAX_AGE_MONTHS` | Max age in months for the second search (default: 12; `any` = no age limit) |
| `SECOND_MAX_DISTANCE_MILES` | Optional distance limit (miles) instead of drive time |
| `SECOND_CACHE_DIR` | Cache subdirectory for the second search (default: `second`) |
| `SECOND_MAX_SIZE` | Optional size ceiling for the second search (default: no size filter) |
| `THIRD_EMAIL` | Optional third recipient — a clone of the primary profile with doubled distance by default |
| `THIRD_SUBJECT` | Email subject line for the third search |
| `THIRD_BREED` | Comma-separated breed keywords for the third search, e.g. `lurcher,whippet,collie` |
| `THIRD_ORIGIN` | Address the third search measures from (default: the primary origin) |
| `THIRD_ORIGIN_LABEL` | Short origin label shown in the third search's criteria (default: the primary label) |
| `THIRD_GENDER` | Gender for the third search (`any`, `Male`, `Female`; default: the primary gender) |
| `THIRD_MAX_AGE_MONTHS` | Max age in months for the third search (default: the primary ceiling; `any` = no limit) |
| `THIRD_MAX_DISTANCE_MILES` | Distance ceiling for the third search (default: twice `MAX_DISTANCE_MILES`) |
| `THIRD_MAX_SIZE` | Size ceiling for the third search (default: the primary `MAX_SIZE`) |
| `THIRD_CACHE_DIR` | Cache subdirectory for the third search (default: `third`) |
| `SMTP2GO_API_KEY` | SMTP2Go API key used to send notifications |
| `SMTP2GO_SENDER` | Optional sender address (defaults to the primary recipient) |

## Usage

### Everything through the menu (recommended)

```bash
./dogs
```

Interactive menu covering: daily check + email, listing dogs, browsing & marking
dogs as ignored, cache management, distances, discovery, and tests.

### Daily check + email

```bash
uv run python dog_rescue.py
```

Fetches all sites live, filters by distance, caches results in `data/`,
and emails new dogs. The primary search takes females (`GENDER`), under
`MAX_AGE_MONTHS` (18 by default), medium-sized or smaller (`MAX_SIZE`).
Dogs from centers beyond `MAX_DISTANCE_MILES` are excluded.
Site checkers fetch broadly (all genders, and ages wide enough for any profile) —
gender, age, breed and size criteria are applied per search, not per site.
If `SECOND_EMAIL` is set, a second search runs over the same fetched data with
its own origin, criteria, cache (`data/<SECOND_CACHE_DIR>/`) and email — so each
recipient only sees dogs that are new to them. `THIRD_EMAIL` enables a third
profile cloned from the primary search with doubled distance and its own breed
focus (see `THIRD_*`).

Useful flags: `--dry-run` prints new dogs without saving or emailing;
`--no-email` updates caches and HTML without sending mail; `--only NAME` runs
one profile only (e.g. `--only third`).

### Terminal listing

```bash
uv run python list_dogs.py             # live-fetch all sites
uv run python list_dogs.py --cached    # read from cache files
```

Prints a pipe-delimited table of all available dogs. Dogs you've marked as
ignored are tagged `[I]`.

### HTML web page

```bash
uv run python list_dogs.py --html             # live-fetch → dogs.html
uv run python list_dogs.py --html --cached    # cache → dogs.html
uv run python list_dogs.py --html --cached --search third  # cache → dogs-third.html
```

Writes a self-contained `dogs.html` with styled cards, grouped by rescue,
with photo thumbnails and profile links. No external CSS/JS/fonts needed.
Ignored dogs are dimmed and struck through with a badge; the header shows
`N new / M ignored`.

### Ignored-dog tracking

Mark a dog as "looked at and dismissed" so new dogs stand out next time.
Ignored status is stored locally in `data/ignored.txt` (keyed by URL).

```bash
uv run python list_dogs.py --ignore <url>      # mark a dog as ignored
uv run python list_dogs.py --un-ignore <url>   # un-mark
uv run python list_dogs.py --hide-ignored     # only show unseen dogs
```

Or use the interactive CLI (`uv run python cli.py`):
- **Manage Ignored → Browse & mark** — type a dog's number to copy its URL
  to the clipboard (`pbcopy`/`xclip`/`clip`) so you can open it in a browser
  over SSH, and type `d<num>` to toggle it as ignored.
- **List Dogs → Serve HTML in browser** — opens the page in a browser where
  each card has a **Ignore / Un-ignore** button that saves straight back
  to `data/ignored.txt`, so marking from the page updates the system.
  (`uv run python serve.py` works too; press Ctrl-C to stop.)

### Cache management

```bash
uv run python populate_caches.py           # build baseline caches for all configured sites
uv run python repair_cache.py              # repair entries by scraping profile pages
uv run python repair_cache.py --dry-run    # preview repairs without fetching
```

### Cron

The production crontab runs hourly, 06:00–22:00:

```
0 6-22 * * * /Users/alpagan/Documents/dog-rescue/.venv/bin/python /Users/alpagan/Documents/dog-rescue/dog_rescue.py
```

Cron executes the working tree, so a real run refuses to start when any
`.py` file has uncommitted changes; `--dry-run` is exempt. A lockfile in
`data/` also stops overlapping runs. Develop in a separate worktree or on a
branch when you don't want to pause notifications.

## Structure

```
.
├── dogs                  # Single entry point: ./dogs (launches cli.py)
├── cli.py                # Interactive menu hub
├── MANUAL.md             # User manual
├── dog_rescue.py         # Main orchestrator (fetch → filter → email)
├── list_dogs.py          # Terminal listing + HTML output
├── ignore.py           # Ignored-dog tracking (IgnoreList)
├── serve.py              # Local HTML server with live ignore toggles
├── populate_caches.py    # Build baseline cache files for all sites
├── repair_cache.py       # Repair cached entries via profile scraping
├── distance_lookup.py    # Google Maps Distance Matrix API lookup + cache
├── too_far.py            # Track rescues excluded by distance
├── .env.example          # Example config (commit this)
├── .env                  # Your config (gitignored)
├── sites/
│   ├── base.py           # Dog dataclass + SiteChecker ABC + field names
│   ├── registry.py       # Shared checker registry (get_checkers())
│   ├── ...               # one module per checker (see registry.py)
├── tests/
│   ├── test_*.py         # Per-site tests + script tests
│   └── ...
└── data/
    ├── *.txt             # Per-site cache files (gitignored)
    ├── distances.json    # Center distance cache (gitignored)
    ├── too-far.txt       # Excluded rescues (gitignored)
    └── ignored.txt    # Ignored dog URLs (gitignored)
```
