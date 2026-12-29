# Dog Rescue — Domain Glossary

## Core concepts

- **Checker** — A Python class that scrapes one rescue website. Fetches listing page(s), optionally visits detail pages, produces `Dog` objects.
- **Listing page** — A rescue site's main dog listing. May span multiple pages. Shows cards with partial dog data.
- **Detail page** — An individual dog's profile page. Contains full data (breed, age, gender, location, photo).
- **Dog** — One adoptable dog entry. Eight fields: `status`, `name`, `age`, `gender`, `breed`, `location`, `photo_url`, `url`.
- **Cache** — A pipe-separated text file (`data/<checker>.txt`) storing every dog the checker has seen. One line per dog, 8 pipe-separated fields. Overwritten each run with current results.
- **Diff** — Comparing the current scrape against the cache. URLs in current but not in cache → new dogs → email notification.
- **Status flip** — When a dog goes available→reserved→available. Because the cache is overwritten each run and reserved dogs are filtered out of `parse()`, a flipped dog reappears in `parse()` as "new" and triggers notification.
- **Reserved filter** — A checker must exclude dogs that are reserved / home-found / applications-closed from its `parse()` output. This ensures they drop from cache so a status flip is detected.
- **Center distance** — Google Maps driving distance from home (224 Bath Road, Worcester WR5 3ER) to a rescue center. Cached in a lookup table so the API is only called once per center.
- **Too-far list** — Centers beyond the maximum acceptable driving distance. Kept so future rescue research doesn't re-evaluate them.
- **Ignored dog** — A dog the user has looked at and decided not to pursue. Tracked by profile URL in `data/ignored.txt` (`ignore.py::IgnoredList`). Listed dogs that are ignored are tagged `[I]` (terminal) / dimmed with a badge (HTML) so new dogs stand out.

## Decisions

See `docs/adr/` for architectural decisions (e.g. **ADR-0001** ignored-dog tracking).

## Additional decisions

- **Age bounds** — `max_age_months` is inclusive by default; the primary
  profile sets `max_age_exclusive` so exactly-18-month dogs do not match
  "under 18 months" (`MAX_AGE_MONTHS`, default 18). The primary profile keeps
  the original female-only filter (`GENDER`, default `Female`) — widening it
  once leaked males into an email. The second profile's
  60-month ceiling stays inclusive.
- **Size class from breed text** — `Dog` has no size field, so size is inferred
  from the free-text breed (`filters.py::breed_size`): longest matching keyword
  wins (ties go to the smaller class), e.g. "miniature dachshund" beats
  "dachshund", "staffordshire bull terrier" beats "terrier". Blank/unknown/
  mixed breeds are unclassified and therefore kept, like unparseable ages.
  Lurchers and whippets are medium; "collie cross"/"collie x" classify as
  medium while plain/rough "collie" stays large, so the collie keyword search
  still keeps medium collie types. The third search matches the breed keywords
  as substrings, so crosses ("Lurcher Cross", "Whippet x", "Collie Crossbreed")
  match too.
- **Third profile** — `THIRD_*` clones the primary search (recipient, gender,
  age, size, origin) with the distance doubled by default, its own breed focus
  and cache (`data/third/`), and `active_only=False` so centres beyond the
  primary too-far list are still considered. It shares the primary distance
  cache because the origin is the same.
- **Distance bypass is checker-level** — Amicii and Paws2Rescue transport dogs
  from abroad, so their listed location is not the adopter's drive. Their
  `bypass_distance_filter` applies to every search profile; the distance limit
  is meaningless for them.
- **Reserved filtering** — checkers drop reserved/home-found dogs in `parse()`
  and the orchestrator drops any `Reserved` status again before selection, so a
  reserved dog never reaches an email. A status flip back to available shows up
  as new.
- **Cron safety** — real runs refuse to start with dirty `.py` sources and hold
  `data/.dog_rescue.lock`. `--dry-run` skips both guards.
