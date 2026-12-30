# My data: people add their own data to OCEAN

Status: approved by the owner on 2026-12-23, with all six recommended choices. Everything planned is built and live; temperature loggers since 2026-12-30.

## Goal

A signed-in person adds their own files, OCEAN checks them, and from then on they can use
them next to OCEAN's data: on the site and species pages, in the comparison page and in
the chat. One tab holds both adding and managing. The first version accepts only data
types OCEAN already understands.

Not in this plan: arbitrary file types, sharing between people, and adding someone's data
to OCEAN's public collection.

## The main idea

**Keep a person's data in their own tables, and add it to OCEAN's data at the moment they
look at something.** Nothing they upload is written into OCEAN's own data.

- OCEAN's data ships inside the API image as seven files and is the same for everyone.
- Each upload is converted into the *same table layout*. The pages and chat tools read
  tables, so most of their calculations work on both without a second version.
- Every row keeps a label for where it came from, so the two are never mixed silently.

Measured on this laptop with OCEAN data standing in for uploads:

| Uploaded eDNA samples | Detections | As CSV | Stored | Time to add at read time |
|---|---|---|---|---|
| 50 | 758 | 118 KB | 41 KB | under 0.01 s |
| 500 | 10,878 | 1.8 MB | 323 KB | under 0.01 s |
| 3,000 (as many as OCEAN has) | 86,779 | 14.8 MB | 2.3 MB | under 0.01 s |

Rebuilding the site list with the added rows takes about 0.3 s, the same as today. Cloud
Run has one slower CPU, so expect more there. A CTD upload of 50 casts is about 290 KB.

## What people see

A new main tab, **My data** (マイデータ), between Context Catalog and the account items.

1. **My data (the list).** Each dataset: name, type, rows, dates, status, size. Space used.
   Empty state explains what can be added and offers the templates.
2. **Add data.** Four steps on one page:
   1. Choose the type and download its template (with an example filled in).
   2. Choose the file or files.
   3. **Check.** Nothing is saved for use yet. Shows what was understood: rows, dates, a map,
      species recognised and not recognised, and problems by row and column in plain words.
      Errors block saving; warnings do not.
   4. Name it, answer the source questions (who collected it, method, may it be shared),
      and save.
3. **One dataset.** Summary, map, the check report, source details, and the actions:
   rename, replace with a new version, turn off without deleting, download the original,
   delete.

## Which data types first

| Type | OCEAN has it today | Used by | Plan |
|---|---|---|---|
| eDNA samples and detections | Yes | Site, species and comparison pages, 6 chat tools | **First.** It lights up the most existing features |
| CTD depth profiles | Yes, three areas | One chat tool and a basic catalogue page | **Second**, together with CTD station pages, which do not exist yet |
| Satellite sea-surface temperature | Yes | Pages and chat | Not uploaded. OCEAN looks it up for each uploaded sample, if the person agrees |
| Metagenome genus tables | Catalogue only; no page or chat tool uses it | Nothing | Later. An upload would have nowhere to go |
| Temperature loggers | No | The person's own pages and one chat tool | **Third.** Live since 2026-12-30 (generation 143), see [Temperature loggers](#temperature-loggers) |
| Other tables | No | Nothing | Later, one type at a time |

### eDNA format

Two tables, each a file of its own or a sheet of the same workbook: Excel (`.xlsx`), CSV or TSV (UTF-8, or Shift-JIS from Japanese Excel):

- **Samples**, one row per water sample. Required: `sample_id`, `site`, `collected_at`.
  `lat`, `lon`. Optional: `water_temp_c`, `salinity`, `volume_ml`, `device`,
  `is_control`, `project`.
- **Detections**, either one row per sample and species (`sample_id`, `taxon`, `reads`), or the
  common wide table with species as rows and samples as columns.

Checks that matter for correct results:

- **Samples with no detections must be in the samples table.** They are the denominator of
  every rate OCEAN shows. Leaving them out makes every species look more common.
- **Time zone** is asked for, never guessed.
- **Coordinates**: swapped latitude and longitude, zero, or a point far inland.
- **Species names** are matched to OCEAN's 1,319 known names. A match fills in the family and
  higher ranks. Names that do not match are kept as written and listed; OCEAN never
  corrects a name by itself.
- **Duplicates**: a repeated `sample_id`, or the same file uploaded twice.
- **Controls** are kept out of rates, as for ANEMONE.

### CTD format

One row per depth: `cast_id`, `station`, `date`, `depth_m`, then any of temperature, salinity,
oxygen, chlorophyll, turbidity, density, pH. Units are confirmed on the check step. Column names
OCEAN already recognises (`CTD_ALIAS_MAP`) are accepted. `lat` and `lon` are optional: today's
CTD tables have none.

## How it maps to today's platform

| Part | Today | Change needed | Size |
|---|---|---|---|
| Main tabs | Home, Ask OCEAN, Context Catalog. A "Tools" tab exists but is hidden | Add `data` to the tab list in both the API and the frontend. The frontend rejects unknown tabs, so both ship together, as they already do | S |
| Permissions | `researcher` and `admin` read data; `viewer` cannot | New permission `data:upload` | S |
| Accepting files | JSON only: 64 KB at the web server, 1 MB at the API. Any other write is refused | One upload route with its own limit (10 MB) in both places. Everything else keeps its limits | M |
| Storage | Only saved chats are per person, in PostgreSQL, deleted with the account | Two tables alongside them | M |
| Reading eDNA and CTD files | `build_data.py` reads ANEMONE's folder layout and three named CTD files. `preprocessing/` has reusable CTD column names | New readers and checks for uploaded files; reuse the column names and the output layout | L |
| Site, species and comparison pages | One shared copy of the data for everyone | Read through a per-person view: OCEAN's data, plus their datasets | M |
| Comparison page | Two OCEAN sites or species | Also "my site against an ANEMONE site". The strongest use of an upload | S |
| Sea-surface temperature | A script run by hand before a data release | The same lookup in small batches, started from the page | M |
| Chat | One shared assistant and tool set for everyone | A tool set per question that knows the person. Tools say which data they used | L |
| Fixed wording | CTD limits, the chat's instructions and source names describe only ANEMONE and three CTD areas | Built from the data in use | M |
| Context Catalog | Sealed collections with fixed counts, "Internally reviewed" | No change to them. A separate "My data" section links to the tab, always marked "Added by you, not reviewed" | S |
| Release notes, evaluation | Describe OCEAN's data only | No change. Uploads never affect them | none |

## Choices compared

### Where uploads are stored

| | PostgreSQL (recommended first) | Cloud Storage bucket |
|---|---|---|
| New access needed | None beyond the new tables | New bucket, write access for both services |
| Dev and live kept apart | Already | A second bucket |
| Deleting an account deletes the data | Automatic | Extra code, and can fail halfway |
| Large files | Poor above tens of MB | Good |
| Fits first types | Yes, see the sizes above | More than needed |

Start with PostgreSQL and limits per person. The code that reads and writes files sits
behind one small module, so moving the file contents to a bucket later stays contained.

### How uploads appear next to OCEAN's data

| | Good | Bad |
|---|---|---|
| Always merged | Simple | A person's 5 samples would change ANEMONE's figures without notice |
| Always apart | Safe | Not "seamless"; no comparison |
| **A switch: OCEAN / My data / Both** (recommended) | Clear, and both are possible | One more control on some pages |

The switch starts on OCEAN, so pages look as they do today. "Both" shows a note: sampling
and laboratory methods differ, so combined rates need care. Uploaded sites always carry a
"My data" mark, even if a name equals an ANEMONE site.

### Checking files: straight away or in the background

Straight away, during the upload. The service runs one instance that sleeps when idle, so
background work would need a new job, queue and permissions. Files of the first types should be
small enough. Temperature lookups are slower and depend on NOAA's server, so the page asks for
them in small batches and shows progress; closing the page only pauses them.

## Storage outline

- `user_dataset`: owner, id, name, type, status (draft, ready, off), source answers, counts,
  dates, check report, version, created, updated.
- `user_dataset_file`: dataset, version, role (samples, detections, profiles, original,
  temperature), name, size, SHA-256, contents.

Both are removed with the account. The key always starts with the owner, as for saved chats.
Proposed limits: 10 MB per file, 20 datasets and 50 MB stored per person. Drafts are deleted
after 7 days, the next time their owner opens the tab.

## Privacy and safety

- **Private to the owner.** The owner's id comes only from the sign-in, never from the request.
  Every route gets a test that a second account sees "not found". Shared caches are the
  main risk: today the pages and the assistant each keep one copy for everyone, so per-person
  data must be kept under the person and dataset version.
- **Administrators** see how much is stored, not the contents. The database operator could still
  technically read it, and the page should say so.
- **The chat sends data to Google's model.** Answers about uploads send the matching rows to
  Gemini. This is off until the person turns it on, per dataset, with a plain explanation.
- **Temperature lookups send places and dates to NOAA.** Asked separately. It matters for
  unpublished or protected sites.
- **Deleting** removes the data at once. Copies can remain in database backups until they expire,
  and in answers already saved in chats. The page says both.
- **Files are only read as tables.** Limits on rows, columns and text length. Of an Excel file only the
  values are read: formulas are never worked out, and macros and links are ignored. Text inside a file is treated as data, never as instructions to the chat.
- **Logs** never contain file contents, file names or site names.

## Phases

Each phase goes through dev first. The size is relative to the comparison page, which was M.

**0. Prepare (S).** Chat format version, so saved chats can carry the new source labels: the API
and page read later formats and still write today's, and must be live before phase 3 writes a new
one. A baseline evaluation run, only needed before phase 3 (billed; needs the owner's OK).

**1. Add and manage eDNA data (L).** The tab, templates, checks, saving, the list, one dataset's
page, and all management actions. Needs a database change that the owner runs. *Dev only:* on its
own, an upload that connects to nothing would disappoint.
Done when: a real file from a user goes in, problems are explained clearly enough to fix without
help, and a second account sees nothing.

*Built so far (2026-12-23):* the tab, templates, private storage (migration `20261223_0024`), checks of
the template layout, the list, rename, turn off, download and delete. Species names are
compared with OCEAN's on the dataset's page: the same name apart from case and spacing matches, a close
one is suggested for the person to accept or decline, and the rest are listed as not in OCEAN. Older
names of the same species (synonyms) are not recognised. *Still to do in this phase:*
finer checks, once real files are available; ANEMONE's own column names.

*Layouts (2026-12-23):* besides the template, the upload reads other usual column names (English,
Japanese, Darwin Core), samples or species as columns, one column per rank, and a lineage in one cell.
It shows how each file was read, and asks when something is unclear. Built and tested with invented files
(`tests/fixtures/my_data_mock`), **not yet with a real one**. Several sequence variants of a species are
added up and the person is told. In a table with one row per detection this needs an ID that tells the
rows apart (variant, sequence or occurrence); without one, or with the same ID twice, they are
reported as repeats, because they may be one row written twice.

*Map on the check step (2026-12-24):* the check shows each site on a map and in a list, before saving and for files waiting to replace
saved ones. A site is drawn at the middle of its samples' coordinates, so one wrong row would not show: samples more than 50 km
from that middle are therefore pointed out (a warning, never an error). Sites not near Japan are named, as the background map covers Japan only.

**2. Connect it to the pages (M–L).** The switch on site and species pages, comparison with
ANEMONE sites, temperature lookup. **First live release.**
Done when: a person with no uploads gets exactly the same results as before, and hand-counted
rates match for a test upload.

*Built so far (2026-12-23):* sites of datasets that are ready can be picked on the comparison page,
against OCEAN's sites or each other. Names not matched to OCEAN's are "Unknown" on OCEAN's side, never
0%. Checked by uploading a copy of three OCEAN sites: every count and share equals OCEAN's own page.
Page addresses carry a key instead of the site's name, as addresses are logged.

Own sites have a page like OCEAN's, with the water temperature from the file. A switch, off until the
person turns it on and only there for someone with a dataset in use, adds their sites to the site list and
their detections to a species page: a panel per dataset with its method, and dashed rings on the map.
Datasets are never added to each other or to OCEAN's numbers. The map of the
site list shows own sites as the same dashed rings; the check report now also keeps where each site is.

*Replacing files (2026-12-24):* a saved dataset's files can be replaced, one or both. New files wait beside
the dataset as its next version and are checked with those that stay; every page and the chat keep the saved ones
until the person chooses to use the new ones. The replaced files are then deleted. Name choices, details and settings stay;
satellite temperatures stay only for samples with the same place and day. Files left waiting go after 7 days.

*Satellite temperature (2026-12-24):* a button on a saved dataset's page, never automatic. It sends NOAA the day and the
place rounded to 0.01 degree (about 1 km); the nearest sea cell is chosen in OCEAN from the exact place, by the same rule
as for OCEAN's samples. Batches of up to 24 places, four at a time for everyone together, at most 1,000 different places
and days per dataset. The values are kept as an extra file of the dataset (no database change) and are deleted with
"Remove", or with the dataset. Days without values in the last two weeks can be asked again. Not given to the chat.
Measured from a laptop with 44 of OCEAN's public samples: about 1.4 s each, 20 in 8.5 s with four at once, no failures,
and every value equal to the stored one. On 2026-12-24 about 07:45 UTC NOAA's server stopped answering, from Cloud Run and
from a laptop alike; it answered again on 2026-12-25, when the first lookup on the live site found all 6 invented samples in 12 seconds. No full second source was found: NOAA's `upwell` address redirects to the same server, its other ERDDAP
servers don't list the product, and the public copy on AWS (`mur-sst`) ends in January 2020. During an outage the lookup now stops after
about 5 to 10 seconds, says so, and logs only the kind of failure.

*Choosing the source (2026-12-27):* the person picks where a dataset's temperatures come from. All are public, need no
account, and are asked with the same rounded place and day:

| Source | Grid | Days | Server |
|---|---|---|---|
| MUR SST v4.1 (default, as for OCEAN's samples) | about 1 km | from June 2002 | `coastwatch.pfeg.noaa.gov`, then NASA's `openveda.cloud` |
| NOAA Geo-Polar Blended, night only | about 5 km | from September 2002; 34 days missing | `oceanwatch.pifsc.noaa.gov`, then `coastwatch.noaa.gov` |
| NOAA OISST v2.1, final | about 25 km | from September 1981; 619 days missing, most in 1993 to 1998 | `coastwatch.pfeg.noaa.gov`, then `www.ncei.noaa.gov` (from 2020) and `erddap.aoml.noaa.gov` (to November 2024) |

*A second server for Geo-Polar Blended (live since 2026-12-27, generation 133).* `coastwatch.noaa.gov` stopped answering in time that evening. NOAA's Pacific Islands
server has the same product (the same id and version, equal to the last digit in 336 cells on 6 days from 2005 to 2026), 24 more days of it, and answered in 1 to 3 seconds. It is
asked first now, the other when it doesn't answer; one that failed is asked last for ten minutes.

*More servers for OISST (live since 2026-12-27, generation 134).* NOAA's archive and its Atlantic laboratory hold the same version (v02r01). They are asked when the first one doesn't
answer or lacks the day, which also fills 578 days, such as 23 to 31 December 2023. Read with OCEAN's own code, the servers gave the same cells and values for 28 of 30 places and days from 1985 to 2026; for the other two the first server answered 503.

*A second server for MUR (live since 2026-12-27, generation 135).* NASA's VEDA service (titiler-cmr) reads NASA's own files and needs no account, so the earlier note that MUR had no
such copy was wrong. It gives the same grid cells as numbers in kelvin; the file is named by its day, so no other day can come back. It also has 20 and 21 February 2021, which NOAA's server
lacks. Compared on 2026-12-27: every cell equal for 52 places and days around the world and at Onagawa for some 300 days spread over 2002 to 2026, except in two periods that NASA made
anew: 1 July to 3 August 2020 and 24 to 28 February 2023 (up to 1.3 °C apart; NOAA's archive has NASA's newer value for the one day checked). NASA isn't asked for those 39 days,
so a dataset never mixes the two and stays comparable with OCEAN's samples. The service is made for NASA's own maps and promises no uptime, so it stays second.

*A day counts as without values only when every server that may have it has answered.* Until then, an older day missing on one server is left open while another is down, and can be looked up later.

One dataset never mixes sources: near the coast they differ (Onagawa, 2024-06-01: 17.3, 16.4 and 17.1 °C). Another source
replaces the values only once it has answered, so an outage loses nothing. Nothing switches by itself. OISST takes the
nearest sea cell within 0.25 degree, the others within 0.055; its final values come two to three weeks late. The server
stays in between because most of these servers don't let other sites' pages read them. Left out: Open-Meteo (from 2022, free
only for non-commercial use), sources that need an account, and addresses people enter themselves, whose units and days
OCEAN couldn't check. The source is kept beside the progress in the dataset's details; values without one are MUR's. An
API from before this choice would go on with MUR in a dataset started with another source.

**3. Connect it to the chat (L).** Per-person tools, source labels, opt-in, "ask about this
dataset" button. **Second live release.**
Done when: the evaluation scores no worse than the baseline without uploads, new questions with
uploads pass, and no answer mixes the two without saying so.

*Built so far (2026-12-23):* a switch per dataset, off until the person turns it on
(kept in the dataset's details, so no database change). Five lookups (`assistant/own_data.py`) are given to the model only
for that person's question, and use the same counting code as OCEAN's data. Results name their dataset, are never added
to each other or to OCEAN's, and appear as "Your data" among the sources. Someone with nothing switched on sends the
model exactly what was sent before (tested), so the check that matters is the usual questions *with* a dataset switched on:
`python -m evaluation.system.run --own`, which uses an invented survey and adds 16 questions about it. The source label
fits today's chat format. "Collected by" and notes are not sent.

*Answer check (2026-12-23, 224 questions, dataset on):* all 14 answerable questions about the invented survey were right,
the 2 unanswerable ones were declined, and no usual question read the person's data. Usual questions scored as on
2026-12-03 (all 176 answerable ones right), except that fewer answers stated a limit (195 of 208, before 205). Asked
again, 14 affected questions stated one in 7 of 28 answers with the dataset on and 18 of 28 without; after one more
instruction, 28 of 28. Two correct refusals in Japanese were missed by the keyword check, which now knows their wording.
The full set was not run again after that instruction. 

*Charts (2026-12-24):* answers from the person's own data now carry charts and maps, drawn from the lookup's result and
not by the model: detections by year, month or season, a map of their sites, and one of their sites beside OCEAN's nearby
samples as two separate shares. There is one chart per dataset, at most three per answer, each headed "Your data" with the
dataset's name and drawn in the colour of the person's own data. The model gets the same instructions and lookups as
before, so its answers are not affected. They are saved as a new kind of chart: a page from before this release leaves them
out instead of showing them as OCEAN's, and an API from before it refuses to save a chat that holds one, so after a
rollback such a chat stays only in the browser.

**4. CTD (L).** CTD upload, plus CTD station pages for OCEAN's data and uploads alike.
**Third live release.**

*Uploads built (2026-12-24):* CTD profiles are a second type beside eDNA: template, checks, saving, replacing, downloading and
deleting go through the same routes, without a database change. The saved dataset's page lists its stations and casts and draws one cast at a
time (`/my-data/casts`), one chart per measurement with depth downwards, and the same numbers as a table. Values are never converted, averaged or filled in.

- *Units.* A unit in the column name ("DO (mg/L)", `temperature_c`) counts as stated. Every other one, depth included, must be chosen before saving.
  A unit OCEAN doesn't know leaves the column unused, with a warning. A plain "DO" beside "DO_mgL" is read as saturation, as in OCEAN's files, and its unit is still asked for.
- *Blocks saving:* negative depth or below 11,000 m, one `cast_id` at two stations or on days 24 hours or more apart, times without a time zone, and a column where more than
  half of the values are impossible in its unit.
- *Only warns:* a repeated depth in a cast, and single impossible values, which the charts leave out. OCEAN's own CTD files have both (273 repeated depths, and
  markers such as 99999, in 98,284 rows), so blocking on them would refuse ordinary instrument files.
- *Not offered for CTD:* species names, site comparison, satellite temperature and own sites on OCEAN's maps. The routes refuse or leave them out too.
- *Not read:* conductivity, PAR, ORP, pressure in place of depth, and files without a `cast_id` column. Sea-Bird's short names: see *Fewer wrong readings* below.

Tried with invented files, and with OCEAN's own CTD table written out under its original column names (534 casts read in under a second on a laptop), **not yet with a
user's real file**. Uploads beside OCEAN's stations: see *Own stations* below.

*In Ask OCEAN, live since 2026-12-25:* the dataset's chat switch now also exists for CTD, off by default, with its own text on what is sent.
Two lookups read a person's casts (`assistant/own_data.py`): `my_casts` lists them, and `my_ctd_profiles` summarizes one measurement by month, cast or
depth, counted like OCEAN's `ctd_profiles` (tested on the same numbers). The unit is always given and never converted; empty cells and impossible
values are left out and counted. A result names OCEAN's matching measurement, or says that the units differ and can't be compared.

- The model is offered, and told about, only the lookups for the kinds switched on. With only eDNA switched on it gets exactly what it got before.
- One chart per lookup by depth or month: mean, lowest and highest. Depth bands are 5 m, and wider only where a cast is deeper than 300 m.
- As for the other charts of own data, an API from before this release refuses to save a chat that holds one, and older pages leave the chart out.
- *Answer check:* before release, 13 questions on invented casts were asked of the real model and read by hand. Three slips were found and
  fixed (a value called left out that wasn't, "falls with depth" where the deepest band was warmer again, and oxygen "only in mg/L");
  five questions asked again showed none. Such questions are now part of the evaluation: `python -m evaluation.system.run --own ctd
  --only-own` asks 14 (7 in each language), and `--own both` switches the invented survey and casts on together. First run
  2026-12-25: all 14 right when read by hand, and none of the three slips came back.

*Station pages, live since 2026-12-25:* OCEAN's own CTD data has a list of its 24 stations by area and
a page per station, opened from the catalogue overview and the catalogue's CTD page. A station's page shows
depth profiles of a chosen cast, one chart per measurement, and one measurement near the surface over time:
the median of each cast's readings from 0 to 2 m, with their number. The chosen cast and measurement are in
the address. A station is an area and a name together, because areas reuse names such as `s1`.

- Positions are not in the data, and the pages say so. Units are shown only where the files state one
  (temperature, oxygen); for salinity, chlorophyll, turbidity and density the page says "unit not stated".
- Values are shown as recorded, with a note that they are not quality-checked. `99999` is treated as no
  reading. It occurs 5 times, all in one Onagawa cast of 2025-08-05.
- `CtdPages` in `assistant/ctd_pages.py` takes any set of casts with its own units, limits and sources, so a
  person's CTD data use the same pages (next entry).

*Own stations, live since 2026-12-25:* with "Also show my stations" on, the station list also lists the stations of the
person's CTD datasets in use, with the dataset's name, and each opens a page like OCEAN's in the units the person chose. On an OCEAN
station's page one own station can be chosen to stand beside it: two charts for each view, never one line, each with its name and colour.

- *One scale only when both units are stated and the same:* at present temperature (°C), oxygen saturation (%) and oxygen in mg/L. For the
  rest each chart has its own axis and the page says why: OCEAN's unit isn't stated, the units differ, or pH, which has no unit and more
  than one scale. An oxygen amount is never set against a share of saturation.
- *Positions:* OCEAN's files give none, and the page says that it can't tell how far apart two stations are.
- *Routes:* `/my-data/stations`, `/my-data/station` and `/my-data/station-cast` (`api/user_data_station_routes.py`). Addresses hold keys,
  never the names of stations or casts. A page lists up to 2,000 casts, and a cast's charts show up to 2,000 readings.

*Tested with broken and awkward files, 2026-12-24, and fixed 2026-12-25:* two accounts could not see each other's data in
any way tried. What was wrong, and what happens now:

- Rare species in a dataset with over 2,000 names showed as not detected. Names are now matched as the files are read;
  the stored report only lists them.
- An unclosed quotation mark hid the rows after it, and Excel's error values became names. Both now block saving.
- Values the sea can't have, such as -999, are pointed out and left out, in the chat too. `NA` counts as empty.
- Temperature, replicate and similar columns in a species-as-columns table are no longer read as species.
- Text that is not UTF-8 is recognised as Shift-JIS, EUC-JP or Windows-1252, and the check says which.
- A small table with thousands of columns and very short rows took about 20 seconds; it now takes under one.
- A database error during a chat lookup no longer passes its text to the model or the browser.
- OCEAN's own CTD lookup in the chat counted 99999 as a reading, as the station pages already did not.

Also fixed 2026-12-25: two spellings of one species count once in the chat's lists of samples; "Use the new files" refuses files
changed in another tab after the check; the pages explain that days are counted in UTC; and the messages about decimal commas,
semicolons and a change in another tab say what to do.

**Reading files, second round.** A cast's rows keep the order of the file, so the way down and the way up are two
lines; rows in no order are sorted by depth. Of two depth columns, "water depth" (水深) is taken as that of the bottom, and
the page says which one is used. A column read as a species whose name doesn't look like one is pointed out, because no list
of other columns can be complete. Sea-Bird's `-9.990e-29` is no value. Reports carry the version of the rules they were made
with (`RULES`); a saved dataset with an older one is checked again when it is opened or used, and one that no longer passes is
left out of the species and site pages instead of counting as "not detected".

**Excel files, live since 2026-12-26 (generation 125).** `.xlsx` files are read for eDNA and CTD into the same rows of text as CSV
(`api/user_data_excel.py`, standard library only); every check after that is the same code. Tested with invented files, also ones written by two
other programs, **not yet with a file saved by Excel itself or a user's real one**.

- *Dates:* a date cell becomes ISO text, with its time if it has one, also in workbooks that count from 1904. The time zone is still asked for. A plain number is
  never taken for a date. A date shown without its year or day ("6/1", "Jun-24") is refused, as Excel filled in the missing part by itself.
- *Numbers* have at most 15 digits, as in Excel, and are not rounded to the decimals shown. A share shown as 95% stays "95%", so it is refused in a number column instead of
  counting as 0.95. A number shown as `007` or `St07` by its format is read that way.
- *Several sheets:* with something in more than one, hidden ones included, the person chooses the sheet (next section); until generation 127 the file was refused. Empty sheets and charts don't count.
- *Blocks saving:* merged cells inside the table, and a formula without a saved result. *Only warns:* hidden rows, columns and sheets, which are read, as when Excel saves CSV.
- *Refused, each with its own message:* old `.xls`, files with a password, other zip files (`.ods`, `.docx`, `.xlsb`), and damaged files.
- *Limits,* besides those for CSV: 100 MB and 11 million tags of unpacked XML, 10 million characters in the table (as much as a CSV file may hold), 5,000 parts, 255 sheets.
- *Speed on a laptop:* a 7 MB file with 170,000 rows of 8 columns takes 3.5 s to check, against 1.1 s as CSV, and less memory. Every page that reads the file again takes that long too.
- *Going back:* `RULES` was raised to 4 so that an older API, which can't read these files, checks such a dataset again, marks it as having a problem and leaves it out. Without that
  it would show "not detected" for species that are there. The files are kept, and a newer API reads them again by itself.

**Choosing the Excel sheet, live since 2026-12-26 (generation 128).** Where more than one sheet has something in it, the person picks the one that holds the
table; OCEAN never picks. One workbook can hold both eDNA tables: it is chosen for each file, with another sheet.

- *Kept beside the column choices* (`columns` → file → `sheet`), so everything that reads the files reads the same sheet. No database change.
- *Another sheet is another table:* the columns and units chosen for the one before are dropped.
- *A new file* is read from the sheet of the same name. Without it, it is asked for again; with only one filled sheet there is nothing to ask.
- *The sheet read* is named under "How your files were read". A formula without a saved result blocks only in the sheet that is read.
- *Going back:* `RULES` was raised to 6, so an older API checks such a dataset again, asks for one sheet per file and leaves it out. The files are kept.

**Choosing columns by hand, live since 2026-12-26 (generation 126).** Where OCEAN doesn't recognise a column name, or reads the wrong column, the person
chooses the right one under "Columns" in the check instead of renaming it in the file. The list opens by itself while a needed column is missing.

- *A choice comes before any name OCEAN knows.* A column holds one thing only; "Not in this file" leaves a column out; each file has a button that undoes its own choices.
- *Units stay the person's answer.* A chosen column whose name states no fitting unit is asked for one, and another column for a measurement loses the unit chosen before.
- *Kept with the dataset* (`columns` in its details, no database change) and handed to everything that reads the files: pages, charts, satellite temperature and Ask OCEAN.
  A saved dataset's choices change only together with its files, as the time zone and the units do. A chosen column that a new file no longer has is pointed out,
  and the choice is dropped once that file is used.
- *Not offered* for tables with more than 60 columns, whose columns are samples or species, nor for a column without a name.
- *Going back:* `RULES` was raised to 5, so an older API checks such a dataset again without the choices, finds the columns missing and leaves it out. The files are kept,
  but changing its details there drops the choices.

**Satellite temperatures in Ask OCEAN, live since 2026-12-27 (generation 132).** For a dataset that is switched on for chat and has satellite
temperatures, Ask OCEAN can give their mean and range, compare detections in the warmer and cooler samples (with a chart), and list them per sample.

- *Offered only when there are any:* otherwise the model has the same lookups as before and says where they can be looked up. It never starts a lookup.
- *The product is named* in every result and under the answer's sources, with the number of samples left without a value. Beside OCEAN's data, which is MUR's, another product is pointed out.
- *Kept apart* from the water temperature recorded in the file, and from other datasets.
- *What is sent to Google's model* now includes these temperatures; the page's text under "Ask OCEAN" says so. No database change, and nothing in the way of going back.

**An ANEMONE folder (live since 2026-12-27, generation 136).** ANEMONE's public database keeps one folder for each water sample. "Choose folder"
on an eDNA dataset takes any of its folders, from one sample to a whole project. The page sends only `sample.tsv`,
`community_qc3nn_target.tsv` (also packed as `.xz`) and `README.txt`; the sequence files, which make up most of a download, stay on the computer.
The service turns them into the two tables of the template by the rules used for OCEAN's own ANEMONE samples (`assistant/build_data.py`; a test
compares the two): site from the sample's name, times in UTC, controls by name or README, the most exact named rank, variants of one
species added up. Reads that match no named group are kept in the table and left out with a warning. The two tables are what is stored, checked and downloadable.
One folder gives at most about 7 MB of packed files, 5,000 samples and 64 MB unpacked. 1,500 invented samples with 60 species each took 0.6 s to read and 50 MB of memory.
Samples whose folder has no species file count as samples without fish, and the page says how many. Tested with invented folders in ANEMONE's recorded
layout, and with the one real species file in `tests/fixtures/anemone`: the same 41 groups and reads as in OCEAN's own data. By the retained file lists each of the 10 projects fits the
limits, the largest with 824 samples. No complete real folder has been tried: ANEMONE's downloads need a password.

**5. Later, by demand.** Sharing with named people, metagenome data, proposing a dataset for OCEAN's
collection with review.

**A CTD file without a station or cast column (live since 2026-12-28, generation 139).** OCEAN's own Onagawa source file was refused: its label, `2024-01-O-s1`, holds the station.

- *No station column:* if every cast ID has a date at its start or end, the rest of it is offered as the station, with an example from the file.
- *No cast column:* rows with the same station and day are offered as one cast. The offer says that two casts on one day would become one.
- Nothing is done until the person chooses it. The choice is kept with their other column choices and can be undone. An ambiguous ID (`2024-01-18`, only a date) gives no offer.
- With the choice, all 162 casts of the retained Onagawa file have the station, date and number of depths that OCEAN's own data has.
- *Files straight from an instrument* (Sea-Bird `.cnv`, JFE Advantech's CSV with `[Head]` and `[Item]`) are still refused. No reliable description of the
  JFE Advantech layout was found, so a real export is needed before one is read.

**The last planned pieces (live since 2026-12-28, generation 138).**

- *The same file twice:* a file that is also in another of the person's datasets, byte for byte, is pointed out beside it with a link. It never blocks saving.
- *Context Catalog:* the overview ends with the person's datasets in use, marked "Added by you, not reviewed", each a click from its page. They are not in the
  catalogue's counts, map or timeline, and someone without any sees the page as before.
- *Administrators* see how many datasets each person has and how much space they take, on the People page. No name, place or content is sent. The privacy note says so.
- *Coordinates far inland* are not checked by themselves: the map of the check step shows them, and swapped or distant ones are already pointed out.
  Looked at again on 2026-12-30 and left so: a distance from the coast can't tell a wrong place from a river or lake, which are valid sites, and a finer rule would need a map of all waters.

*Largest files on Cloud Run, measured on dev on 2026-12-28 (generation 45) with invented files, upload included:*

| | Time |
|---|---|
| eDNA: 199,000 detections of 3,000 samples (6.8 MB), checked | 5.8 s |
| CTD: 280,000 rows, 1,400 casts (10 MB), checked | 9.9 s |
| A species page's own data, first time / after that | 2.4 s / 0.2 s |
| An own site's page | 2.3 s |
| A cast of the large CTD dataset | 3.1 s |

Meanwhile other requests to OCEAN from the same browser took at most 0.7 s, against 0.2 s otherwise. A file with more than 300,000 rows is refused with a message.

## Temperature loggers

Live since 2026-12-30 (generation 143). Not tried with a real logger file. A dataset of kind `logger` holds one file, `temperatures`. No migration is needed: kind and role are free text.

**The file.** Excel, CSV or TSV. Required: `site`, `time`, `temperature_c`. Optional: `logger_id`, `depth_m`, `lat`, `lon`.

- *No site column:* the person types one name for the whole file. It stays when the file is replaced, unless the new file has a site column.
- *HOBO's CSV export:* the title line, the row-number column and the event columns are recognised, the logger's serial number is taken from the
  temperature column's name, and event rows without a temperature are counted and left out. **No real file has been tried.** The reader follows public descriptions
  ([im-hobo](https://im-hobo.readthedocs.io/en/master/includeREADME.html), [LoggerReadR](https://rdrr.io/github/nicholas512/LoggerReadR/src/R/HOBO.R),
  [Conserv](https://support.conserv.io/knowledge/import-data-from-hobo)); no specification by the maker was found. Files separated by semicolons are refused with a message.
- *Time zone:* one stated in a row or in the column's name (`GMT+09:00`, `datetime_utc`) is used. Otherwise the person chooses; it is never guessed.
  Hours beside `UTC` are read only when they are certain (`UTC + 9`, `+09:00 UTC`, `Etc/GMT-9`). With `UTC plus 9`, `UTC_9` or `not UTC` no zone is taken from the name: the person's choice counts, and the page says so.
- *Fahrenheit:* a column whose name says °F anywhere is always converted, also when the person picked the column. If the name says no unit, the person chooses °C or °F.
  If most values are unusual for the sea in that unit (above 35 °C, or below 0 °C after converting), this is pointed out; nothing is converted by itself.
- *Several temperature columns:* the person is asked which one is the water, also when one has a name OCEAN doesn't know but a unit of temperature. A column named as air is never taken unasked.
- *Dates like 06/01/24:* the order is used only if days above 12 settle it, for each logger by itself. Days that follow each other are no proof, and neither is a single odd date.
  If not settled, the person chooses the order on the page. The choice is for that file only, and what the dates themselves settle comes first. Two loggers that need different orders can't be chosen for in one file.
- *Date order, conversion and time zone* are shown openly in the check, not in the closed list.
- *Depths without a logger name* mean separate loggers only if they were read at the same times, or each at its own regular interval while the others were recording. Otherwise it is one logger whose depth was measured or changed, and the page says so openly.
  Depths more than 5 m apart (from one depth to the next) are never joined. If the joined depths would reach over more than 5 m in all, a `logger_id` column is asked for.
- *Known limits:* a typed site name still covers a new file whose site column has a name OCEAN doesn't know (`観測点`, `place`); the page says that the column isn't used.
- *Later:* Depths up to 5 m apart are still taken as one logger when the loggers have no names and one has gaps; the page says so. Choose the order of dates for each logger, not only for the file.

**Checks.** Pointed out, nothing is removed from the file:

| Check | Rule |
|---|---|
| Impossible value | Below -3 or above 45 °C. Not used in means or charts |
| Repeated time | Same logger, same time. All readings count |
| Gap | More than 3 times the logger's usual interval, and more than 6 hours |
| Maybe out of the water | Within 3 days of the start or end, a step of more than 3 °C that is also more than 5 times the logger's large steps (99th percentile) |

These thresholds are choices, not taken from a standard. At most 200 loggers in a file. 300,000 rows are checked in 1.4 to 2.9 s on a laptop; not measured on Cloud Run.

**Pages.**

- The dataset's page has a summary, the map, and a chart of one logger at a time: daily mean and daily range, with a table of the same numbers. Days are counted in the zone the page states.
  Only daily values are sent, at most the last 4,000 days.
- A day with fewer than half of the usual readings has an open dot in the chart, and the page says how many there are.
- A site of the person's own eDNA data shows the logger temperatures of its sampling days, if a logger dataset in use has the same site name (but not more than 10 km away)
  or lies within 1 km. The page says which. Days are counted in UTC there, like the samples. At most 3 datasets and 10 loggers are read; the page says if there are more.
  Their files are read again on each visit: three of 290,000 rows take about 3 s on a laptop.

**Ask OCEAN.** One tool, `my_logger_temperature`: daily or monthly summaries by site and period, only for datasets switched on. No notes or names of observers
are sent. The daily or monthly mean, lowest and highest are; with one reading a day these are the readings, and the page says so. There are no charts in the chat. Three questions about loggers were right on dev (2026-12-30); the evaluation set has no logger question yet.

**Fewer wrong readings (written 2026-12-30, not live yet).** Tried with invented files only.

- *Columns that are no species:* in a table with samples or species as columns, every column read as a species can be unticked under "Columns", also in tables with more
  than 60 columns. The choice is kept as `not:<column name>` beside the other column choices and stays when the file is replaced, for as long as the new file has that column.
  A saved dataset's choice changes only together with its files, like the others. Doubtful names are listed first; a long list is cut and the page says how many are missing.
- *Sea-Bird's names* (`depSM`, `t090C`, `sal00`, `sbeox0Mg/L`, ...) are read, with their unit, where the name leaves no doubt and no usual name gives the same measurement.
  Not read: second sensors, sigma, fluorescence in volts, and the raw `.cnv` file. Such a column is left out, with a warning, if it holds text or its values don't fit the unit:
  a dataset that was fine without it must stay usable. A unit the person chose for such a column stays.
- *A remark over several lines* may have as many commas as the table if each such line is plainly words (no figure, no empty part, a space after each comma). This is pointed out;
  anything that could be a row is refused as before.
- *A second line with only units* gives the units and is no reading. If the column's name and that line disagree, the person is asked.
- *Depths from -0.3 to 0 m* count as 0 in a cast that also goes down, and the page says so. Deeper negative depths still block saving. The 0.3 m is a choice, not taken from a standard.
- *A time with its own offset and no chosen zone:* a cast's day is counted in that offset. Samples keep their days in UTC, and the page says so.
- *Station and day from a cast ID:* a label that is only a time of day (`20240601-0930`) is not offered as a station if the date column has the same times.
  Otherwise it may be a station such as `0101`: it is offered, and pointed out once chosen.
  Casts made from station and date that lie on both sides of midnight, at most 30 minutes apart, are pointed out.
- *Loggers:* the page points out a name that may mean °F (`T_F`), a named zone that isn't used (`EST`, `KST`, `Tokyo time`), another zone beside the one that is read
  (`Time (UTC, IST)` stays UTC), and 2 to 5 dates that alone settle the order of many others; once they are corrected in the file, the person is asked for the order.
  `Local time, UTC available` was read as UTC, which was plainly wrong: the person's zone counts now. With two temperature columns of unknown names, the person is asked which is the water.
- *Two tabs:* a change of a unit or column no longer sends the time zone that tab had.
- *Going back:* `RULES` was raised to 11, so an older API checks such a dataset again. It doesn't know the unticked columns and counts them as species again, with the usual warning;
  a CTD file with Sea-Bird's names, a line of units or a depth above 0 no longer passes there and is left out. The files are kept.

**Going back to generation 142 or older.** Tried on 2026-12-29 with generation 141's code (`15159972`) and a database holding logger datasets:

- The list of datasets works and shows them. Everything about eDNA and CTD works as before.
- **Opening a logger dataset ends in an error page.** It cannot be deleted or downloaded from the website until the newer version is back.
- A logger dataset with a replacement file waiting also gives an error when the service is asked to open or change it. Deleting it through the service works.
- New logger datasets are refused. Chat and the site pages ignore those that exist. Nothing is lost, except that drafts are deleted after 7 days as always.

## Main risks

| Risk | Answer |
|---|---|
| One person sees another's data | Owner in every key, per-person caches, two-account tests on every route |
| Wrong rates from missing empty samples | Explained in the template; the check asks "Were there samples with no detections?" when none are listed |
| Different laboratory methods compared as equal | Method asked for on saving and shown next to every combined result |
| Real files do not fit the template | Try 2–3 real files before building the checks. Accept wide tables from the start |
| The single small server slows down | File and row limits; measured on dev: others wait at most 0.7 s |
| Chat quality drops | Baseline first, then the same questions again |

## Decisions (approved 2026-12-23)

1. **Who may upload?** Researchers and administrators, as only they can read the
   data pages today.
2. **Name of the tab.** "My data", with "Add data" as its main button. "Ingest" is
   a developer's word.
3. **First type.** eDNA, then CTD.
4. **Storage and limits.** The database, 10 MB per file, 50 MB per person.
5. **Private only at first?** Yes. Sharing needs its own plan.
6. **Chat access.** Off until the person turns it on for a dataset.

Still needed before the checks in phase 1: **two or three real files** that future users would upload, with permission to use
them for testing.

## Not verified yet

- Size, free space and backup period of the database. The command-line identity cannot read them.
- How fast NOAA's server answers for hundreds of lookups in a row. From Cloud Run, 6 samples took 12 seconds (2026-12-25).
- Whether Google's terms and the invited users' own rules allow their data in the chat.
