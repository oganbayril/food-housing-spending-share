# food-housing-spending-share

Portfolio project (junior data analyst): the share of household consumption
spending that goes to food (COICOP CP01) and housing & utilities (CP04) in 49
OECD and European countries, 1995-2024. A static Plotly map with a year slider
and three tiers: lower (under 35%), moderate (35-45%), higher (45% or more).

Live: https://food-housing-spending-share.oganbayril.com

This file holds only what stays true. No status log, test counts or dates here:
finished work is in `git log`, data decisions and open questions are in
`DATA_NOTES.md`. If a line here no longer matches the code, fix or delete it.

## Where things are

- `DATA_NOTES.md`: every data decision (D1, D2, ...) and limitation (L1, ...), with reasons.
- `src/decisions.py`: the same decisions as code. Read both before touching the data.
- `src/shares.py`: the share calculation, used for both sources.
- `src/build_map.py` + `src/page/` (JS, CSS): build `site/index.html`. Never edit that file by hand.
- `src/data_palette.py`: shared with other projects. Never edit it here.
- `data/processed/` is in git, `data/raw/` is not. The loaders overwrite `data/raw/`:
  copy it first, because the sources revise and remove old figures.

## Commands

Always `uv run python`, never bare `python`.

```bash
uv run python src/load_eurostat.py       # then, in this order:
uv run python src/load_oecd.py
uv run python src/combine_sources.py     # -> data/processed/shares.csv
uv run python src/check_missing_values.py
uv run python src/build_map.py           # the analysis scripts are listed in README, "Reproduce"

uv run pytest                                  # unit tests, also run by GitHub on every push
uv run python tests/browser/test_map_page.py   # Edge and Firefox, local only, a few minutes
bash deploy/upload.sh --check                  # what differs from the live site
```

## Data rules

- One source and one COICOP version per country for its whole series. Never mix.
- Never fix a data problem silently: show it, log it in `DATA_NOTES.md`, let the user decide.
- The pipeline stops when a source changes something that was reviewed (D22). Don't
  just update the list to get past it: look at the change first.
- After a new download, log what changed (as in D23), then update `DATA_DOWNLOADED` in
  `decisions.py` and the numbers in the README.
- Eurostat writes `EL` and `UK`, not `GR` and `GB`. Kosovo is `XKX`: in the data, not on the map (L4).

## Wording

- "Housing & utilities (incl. imputed rent)", never "rent".
- A share of *spending*, not of income: never "burden" or "affordability".
- Tiers are lower / moderate / higher, never good / bad. Describe differences, don't explain
  causes nobody has checked.
- Healthcare, education, transport and wages are out of scope on purpose.

## Page and upload

- Static files only, no server process, no third-party requests. The page's security policy
  allows scripts by hash, so every change to the page needs a rebuild.
- After a Plotly update, add the matching `src/page/plotly-geo-<version>.min.js` (the build says how).
- A rebuild changes a few pixels in the PNGs. If nothing on the map changed, keep the committed
  `images/`. `site/og-image.png` and `site/index.html` belong together (the page holds its hash).
- Before an upload: browser tests pass, and the user has said yes. Upload with
  `bash deploy/upload.sh` (limited account), never as root.

## Working with the user

- Self-taught: simple, readable pandas, no clever one-liners. Explain briefly WHY for each
  choice that isn't obvious, so they can defend it in an interview.
- One step at a time, and wait for their OK between steps. Ask before widening the scope.
- Commit after each working step and push to `main` right away.
