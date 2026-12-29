# New Rescue Centre Candidates — within 300 mi of Worcester

Research date: 2026-12-29. Focus: new rescue centres for the third search profile
(medium lurchers, whippets and collies — including crosses), now that the
distance ceiling is 300 mi (double the primary's 150 mi).

## Method

- Google Places (New) text search: breed queries (`lurcher rescue`,
  `whippet rescue`, `collie rescue`, `sighthound`/`greyhound`) plus regional
  `dog rescue centre <county>` queries covering England and Wales within 300 mi.
  301 unique places returned; general rescue filter → 164 not already monitored
  or previously triaged.
- Google web search (via browser-share) for `lurcher rescue UK rehoming`,
  `whippet rescue UK rehoming`, `collie rescue UK rehoming`.
- Each shortlisted site fetched live to check listing URL, platform, and data
  fields. Distances are straight-line from 224 Bath Road, Worcester WR5 3ER.

## Tier 1 — breed-focused, viable, worth adding first

| Centre | Mi | Listing URL | Platform / data | Notes |
|---|---:|---|---|---|
| **Evesham Greyhound and Lurcher Rescue** | ~18 | https://lurcher.org.uk/adopt-a-dog/ | WordPress. Detail pages `/{slug}/`; Sex, Age, Coat, Height, Dogs/Cats/Kids, `Available` / `Not available yet`. | Top priority — lurchers & greyhounds on Worcester's doorstep, 70+ dogs. Plain HTTP sometimes resets; browser works. |
| **Border Collie Trust GB** | 43 | https://login.anilog.co.uk/animalviewer/animallist.aspx?charity=bctgb | Anilog kennel viewer (HTML). Name, Sex, Age, description. | Collies (Staffordshire). Small inventory; no detail pages needed. |
| **Lurcher SOS** | ~130 | https://www.lurchersos.org.uk/dogs-for-adoption | Squarespace. Detail pages `/dogs-for-adoption/{slug}`. | Suffolk-based foster network; lurchers, whippets, greyhounds, salukis. |
| **Kent Greyhound Rescue** | ~140 | https://www.kentgreyhoundrescue.com/dogs-adoption/ | WordPress/WooCommerce. Inline cards: Location (In Foster In Kent), Breed, Gender, Age. | Lurchers + greyhounds. |
| **Collie Rescue (Rough & Smooth)** | ~100 | https://collierescueroughandsmooth.co.uk/uk-or-foreign/collies-in-need-of-adoption-uk | Custom HTML. Name, colour/coat, age, sex + "Find Out More" detail. | Sheffield-based; 150–200 collies/yr, spread across the UK. |
| **FOSTBC (Freedom of Spirit Trust for Border Collies)** | 117 | https://www.fostbc.org.uk/dogs-for-adoption/ | Wix, inline dog profiles. | Bingley, West Yorks. Border collies. |
| **Lurcher Link** | 109 | https://www.lurcher-link.org/dogs-needing-homes | Squarespace, inline dog cards with location (`MARS in West Yorks`, etc.). | Halifax; remainder of dogs are on their forum. |
| **Forever Hounds Trust** | ~130 | https://foreverhoundstrust.org/dogs/ | WordPress archive. Cards show breed, sex, status (`Reserved`, `Newly Arrived`). | Axminster HQ, nationwide foster homes; greyhounds & lurchers. |
| **Greyhound Rescue Wales** | 76 | https://greyhoundrescuewales.co.uk/adopt-3/ | WordPress. | Ammanford; greyhounds & lurchers. |
| **West Wales Poundies** | 78 | https://www.westwalespoundies.org.uk/dogs | Wix. | Llandeilo; pound dogs, high proportion of lurchers/collies. |
| **Celia Cross Greyhound Trust** | 99 | https://celiacross.org.uk/our-hounds/ | WordPress. | Guildford; greyhounds. |
| **Daybreaks Trust** | 27 | https://daybreakstrust.co.uk/how-to-adopt/our-dogs/ | WordPress. | Birmingham; greyhounds & lurchers, inside the original 150 mi. |
| **Greyhound Rescue North East** | 183 | https://www.greyhoundrescuenortheast.com/dogs-to-adopt/ | WordPress. | Peterlee; outer-ring sighthound rescue. |
| **Hope Rescue** | 69 | https://www.hoperescue.org.uk/dogs-for-adoption | Custom ASP.NET listing. | South Wales; large general rescue with many lurchers/collies/medium dogs. |
| **Woodgreen Pets Charity** | 88 | https://woodgreen.org.uk/pets/ | WordPress REST API (`/wp-json/wp/v2/pets`, per earlier research). | Godmanchester; large general rescue, sizeable dog inventory. |

## Lower priority / caveats

- **Just Whippets Rescue** (Exeter, ~150 mi) — Wix; listing page currently says
  "There's currently no whippets looking for homes". Viable structure, empty.
- **JR Whippet Rescue** — no available-dogs listing; applications handled by
  email. Not scrapable.
- **Valgrays Border Collie Rescue** (Warlingham, ~100 mi) — available dogs only
  in a Facebook group. Not scrapable.
- **Protecting Preloved Border Collies** — Squarespace; dogs written up as blog
  posts inline (no structured cards). Low volume.
- **The Border Collie Spot** (Bracknell, 80 mi) — page mostly introduces
  permanent residents; few actual adoptables. Low priority.
- **Southern Sighthound Rescue** (Horsham, 112 mi) — refused plain HTTP requests;
  worth checking via headless browser.
- **Northern Greyhound Rescue** (Poulton-le-Fylde, 119 mi) — small; listing is
  not linked clearly from the homepage.
- **Greyhound Gap** (Stoke, 63 mi) — site currently returns a 503 "Coming Soon"
  page. Revisit later.
- **Greyhound & Lurcher Rescue** (`greyhoundandlurcherrescue.co.uk`) — an
  aggregator/directory of UK rescue dogs, not a rescue itself. Useful index.
- **Blue Cross Rolleston** (52 mi) — same Drupal CMS as Bromsgrove/Burford, so
  `BlueCrossChecker` can be extended by adding one `CENTRES` entry.

## General outer-ring rescues (150–300 mi, sample)

From the 164 filtered Places candidates; verify individually before building
checkers:

- Hillside Dog Rescue (Norwich, 154 mi)
- Stray Aid (Hartlepool, 177 mi)
- Eden Animal Rescue (Penrith, 170 mi)
- Maxi's Mates (Guisborough, 170 mi)
- Deerness Kennels (Durham, 179 mi)
- Farplace Animal Rescue (Bishop Auckland, 176 mi)
- Brysons Animal Shelter (Gateshead, 191 mi)
- Dumfries & Galloway Canine Rescue (201 mi)
- Dogs First Animal Rescue (Cramlington, 202 mi)
- NAWT Cornwall (195 mi)
- St Francis Dogs Home (Newquay, 172 mi)
- K9 Crusaders (Truro, 184 mi)
- Woodside Animal Sanctuary (Plymouth, 146 mi)
- Margaret Green Animal Rescue (Blandford / Church Knowle / Tavistock, 98–139 mi)

Raw Places output for this sweep is in `/tmp/discovered300.json` (not committed).
