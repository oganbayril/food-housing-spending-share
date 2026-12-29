# food-housing-spending-share

Portfolio project (junior data analyst): share of household consumption spent on
food (COICOP CP01) and housing & utilities (CP04) in 49 OECD and European
countries (37 from Eurostat, 12 from the OECD; 48 on the map, because the map
outlines have no Kosovo). Shown as a Plotly choropleth with a year slider
(1995-2024) and three blue tiers: lower (under 35%), moderate (35-45%), higher
(45% or more). Benchmarked against fixed thresholds, not each country's own past.

Live: https://food-housing-spending-share.oganbayril.com

## Decisions made (2026-10-04)

- **Repo name:** `food-housing-spending-share` (renamed from `essential-cost-burden`).
  Why: "burden" implies a share of *income*, but we measure a share of
  *consumption spending*; "essential" overclaims since health/education/transport
  are excluded on purpose.
- **Label CP04 "housing & utilities", never "rent".** It includes imputed rent
  of owner-occupiers (verified: DATA_NOTES D4, L1).
- **Not about** inflation accuracy or government transparency. README only says
  figures are official statistics.
- **Out of scope on purpose:** healthcare, education, wage-based measures.
- **Processed data is committed to git** (so viewers see results without running
  anything); `data/raw/` is gitignored (re-downloadable).
- **Dashboard = static site.** Python builds one Plotly page, `site/index.html`
  (slider runs client-side). Next to it: the processed CSV as a download, the
  fonts and the map outlines, all self-hosted (no third-party requests). Served by
  Caddy `file_server` on the user's Hetzner VPS at the oganbayril.com subdomain
  above; the old DuckDNS address only redirects there. No FastAPI, no Dash, no
  Streamlit. Why: data is small, static and updated annually, so no server process
  is needed (nothing to sleep or crash).
  - Each site on the server has its own Caddy file, added with `add-site` from the
    vps-infra repo, so the projects can't overwrite each other's configuration.
- **Tooling:** Python 3.13, uv (pyproject.toml) plus a requirements.txt for
  readers. pandas, plotly, requests. Branch `main`.

## Data sources (structure must be verified before building on them)

- Eurostat `nama_10_cp18` (COICOP 2018, preferred) and `nama_10_co3_p3`
  (COICOP 1999, fallback): household consumption by purpose. Version rules,
  exceptions and all other data decisions: DATA_NOTES.md + `src/decisions.py`
- OECD national accounts, household spending by COICOP (non-EU OECD members;
  dataset codes likely changed with the OECD Data Explorer move)
- Eurostat `ilc_lvho07a`: housing cost overburden rate (validation of tiers)
- Eurostat `ilc_lvho02`: owner/tenant distribution (only for the imputed rent
  check, `src/investigate_imputed_rent.py`; not on the map)

Verified 2026-10-04: all three Eurostat datasets exist as expected
(`nama_10_co3_p3` also publishes `PC_TOT`, used as a cross-check only). OECD
codes changed: `DSD_NAMAIN10@DF_TABLE5_T501` (COICOP 1999) and
`DSD_NAMAIN10@DF_TABLE5A_T501` (COICOP 2018), coverage split between them
(DATA_NOTES.md issue 5). Run Python via `uv run python`, never bare `python`.

Known gotcha: Eurostat uses `EL` (Greece) and `UK`, not ISO `GR`/`GB`.

## Working agreement

- Steps in order, wait for the user's confirmation between them:
  1. Project structure (data/raw, data/processed, src, notebooks, README,
     DATA_NOTES.md, requirements.txt, .gitignore).
  2. Eurostat loader for ONE year (2022) and 5 countries (DE, FR, IT, PL, EL):
     CP01, CP04, CP00 total, current prices national currency; % of total.
     Save raw and processed separately.
  3. Show results, flag data-quality issues. **Never silently fix them.** Log
     them in DATA_NOTES.md (raw material for the README limitations section).
  4. Only after confirmation: all years/countries, then OECD for non-EU members.
- Don't build the map, tiers or README until asked. Ask before expanding scope.
- Commit after each working step, then push to origin (GitHub) right away.
- User is self-taught: simple, readable pandas, no clever one-liners. Briefly
  explain WHY for each non-obvious decision so they can defend it in interviews.

## Status

- [x] Step 1: project setup
- [x] Step 2: Eurostat loader (1 year, 5 countries)
- [x] Step 3: review + DATA_NOTES.md
- [x] Step 4a: Eurostat all years/countries, ISO-3, missing-values count
- [x] Step 4b: OECD for non-EU members; combined file `data/processed/shares.csv`
- [x] UK switched to OECD for its whole series (DATA_NOTES D12); hover footnotes
  for 4+ pt version gaps (D13). README has a "Data caveats" section (UK only so far).
- [x] essentials_share added; provisional tiers 35/45 checked (DATA_NOTES D14, D15).
- [x] Thresholds kept (D16); near_tier_boundary column (post-hoc 1 pt); outlier candidates (D17).
- [x] Draft map: `src/build_map.py` -> `site/index.html` + `images/map_2024.png` (not deployed).
- [x] Map reviewed; Kosovo isolated, dark mode, caption, Europe PNG. README drafted.
- [x] Deployed (phases A-E, 2026-10-08/09) at food-housing-spending-share.duckdns.org (deploy/PLAN.md).
- [x] Moved 2026-11-12 to https://food-housing-spending-share.oganbayril.com (vps-infra `add-site`, then `remove-site food-housing`). The DuckDNS host now only 301-redirects there (since 2026-11-13; the LinkedIn post embeds it).
- [x] Map: responsive height + legend layouts (uploaded 2026-10-10, fa0ccfa).
- [x] Map: zoom/pan limited before drawing (79a207a); pan margins past the edges (PAN_MARGINS), 171 browser checks.
- [x] Phase D log fix in the real-estate repo (b16bf97): caddy-owned log, validate as caddy, never restart.
- [x] Uploaded the pan-margin build (index.html only, checksum diff, no reload).
- [x] Phone: tap shows tooltip when zoomed (01ff6c1), one redraw per frame; 182 checks;
  uploaded 2026-10-11. Lag cause: each redraw re-projects all outlines (~0.45 s at 4x).
  Options A (precision 0) / B (transform during gesture) NOT built: user tests on phone first.
- [x] Link previews: Open Graph tags + site/og-image.png (1200x630) + Source code link (55a86c4);
  198 checks; uploaded 2026-10-12 (index.html + og-image.png, chmod 644, no reload).
- [x] og-image at 2x (2400x1260) with ?v=<sha256[:10]> URL; README for the LinkedIn post;
  wording "food, housing and utilities" everywhere ("housing & utilities" only as the
  category label). ddc49e3, 200 checks, uploaded 2026-10-14.
- [x] Restyled to match oganbayril.com (d98cc2f, 200 checks; merged to main and uploaded 2026-12-12:
  index.html, favicon.svg, og-image.png, new fonts/ dir 755 + files 644, checksums match, no reload): `src/plotly_theme.py` (copied from typical-vs-average), all colours from
  `src/data_palette.py` (shared, never edit here; tiers = 5-step ramp steps 0/2/4),
  self-hosted fonts in `site/fonts`, "Part of oganbayril.com" footer.
- [x] Review fixes (2026-12-23): tooltip says "just under 35%" when a share would round up to a
  threshold (Canada 2024); raw downloads saved as bytes; World Bank raw files carry their years;
  Playwright pinned in the dev group; unit tests in `tests/unit` (`uv run pytest`).
- [x] Uploaded the rebuilt index.html 2026-12-23 (only that file changed; checksums match, no reload).
- [x] Edge cases (2026-12-23): the pipeline stops on an unknown Eurostat code, a duplicate
  observation, or a country moved to the OECD that the OECD lacks; missing shares are not a tier
  change; right-button drag no longer pans. Processed data unchanged; 27 unit, 202 browser checks.
- [x] Uploaded the right-button fix 2026-12-23 (index.html only; checksums match, no reload).
- [x] Review suggestions (2026-12-23): page JS/CSS split out to `src/page/`; at World scale, scrolling
  down over the map scrolls the page; map outlines self-hosted (`site/topojson/`, CSP connect-src
  'self', no third-party requests); map-only Plotly bundle (`src/page/plotly-geo-<version>.min.js`,
  must match the Python plotly version), page 1.5 -> 0.5 MB gzipped. 27 unit, 214 browser checks.
- [x] Uploaded site/topojson/ (dir 755, file 644), then index.html, 2026-12-23; checksums match, no reload,
  live page checked in Edge and Firefox. Any later upload to a new server: topojson/ first.
- [x] GitHub Actions runs the unit tests on every push (`.github/workflows/tests.yml`, 2026-12-23;
  actions pinned by commit). Browser tests stay local: run them before every upload.
- [x] Last review ideas (2026-12-23): theme + legend changes in one redraw (load 5-7 -> 2-3, theme
  click 3 -> 1), wide legend title fixed at 14 px; build runs `data_palette.check()`; year ranges
  come from `decisions.py`. 27 unit, 230 browser checks.
- [x] Uploads use the limited `food-housing` account: `bash deploy/upload.sh` (`--check` to list
  differences), never root. Set up with `deploy/setup_upload_account.sh`.
- [x] Uploaded index.html 2026-12-23 with `deploy/upload.sh` (fewer redraws; checksums match).
- [x] Missed mouse release (2026-12-23, 0fac862): the zoomed map no longer follows the mouse with no
  button held. 27 unit, 232 browser checks. Uploaded index.html with `deploy/upload.sh`; checksums
  match, live page checked in Edge and Firefox. A full build can change a few hundred pixels in the
  PNGs (rendering noise): keep the committed ones if nothing in the map changed.
- [x] Values table (2026-12-23): the 2024 values as an HTML table under the map, for keyboard and
  screen-reader users (`values_table()`; its notes and the hover's come from `country_notes()`).
  28 unit, 240 browser checks.
- [x] Source-change checks (2026-12-29, 3550fdc, DATA_NOTES D22): the pipeline stops if a country's
  COICOP version switches, a new break in series appears, the footnote list no longer matches the
  measured gaps, or the UK gap cannot be measured. Processed data unchanged.
- [x] Legend title no longer cut off when the web fonts arrive after the map is drawn (first visit,
  Edge; 2026-12-29): Plotly remembers text sizes, see `measureTextAgain()` in map.js.
  35 unit, 246 browser checks. index.html NOT uploaded yet.
- [ ] Load Eurostat's December 2026 data (map and README still show October's; Romania 2024 is 50.2%
  there, 39.4% now). Decide first (D22): Romania before 2018, versions for Norway and Albania, 2025.
  October raw files: `data/raw/backup_2026-10/` (not in git). The OECD API answered 403 on 2026-12-29.

Pipeline order: `load_eurostat.py` -> `load_oecd.py` -> `combine_sources.py`
-> `check_missing_values.py` (all in `src/`, run with `uv run python`).
