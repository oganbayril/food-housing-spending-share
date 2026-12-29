"""Build the map page: essentials share tiers by country, 1995-2024.

Output:
- site/index.html               the page, Plotly included (its map-only "geo" bundle)
- site/topojson/world_50m.json  the map outlines, loaded by the page (a copy of
                                https://cdn.plot.ly/un/world_50m.json; not written
                                by this script)
- site/shares.csv               the processed data, as a download
- site/favicon.svg              small icon (avoids a favicon.ico 404)
- site/fonts/                   self-hosted Inter and Fraunces (copied from the
                                portfolio site; not written by this script)
- site/og-image.png             link-preview image (Open Graph), Europe, 1200 x 630 at 2x
- images/map_2024.png           static image, world view, light theme (README)
- images/map_2024_europe.png    static image, Europe view, light theme (README)

Design choices (see DATA_NOTES.md for the data decisions):
- Tiers are ORDERED (lower -> moderate -> higher), so they use one hue in
  light-to-dark steps, not green/yellow/red: the order is visible in the
  colour itself, it survives colour-blindness, and it avoids implying
  "good / bad". "No data" is a neutral grey; countries outside the project's
  scope are a plainer land colour, so the two are not confused.
- The figure is built with plotly.graph_objects, not plotly.express, so the
  frames, legend and controls are fully under this script's control:
  * traces 0-3: the countries, one choropleth per tier (colour set once);
  * traces 4-7: permanent legend entries (empty Scattergeo traces), so the
    legend shows all four tiers in every year, even years without a tier;
  * frames change only traces 0-3 (locations + hover text), never colours
    and never the layout, so the year slider and Play keep the current view
    and the current theme.
- Look: the oganbayril.com design (paper/ink colours, Inter and Fraunces,
  square buttons), from plotly_theme.py. Every colour comes from
  data_palette.py, which is shared across projects and copied here unchanged.
- Themes: System / Light / Dark toggle in the page header, remembered in
  localStorage. Stronger colour = a higher share: darker blue on light,
  lighter blue on dark. Each tier is at least 3:1 against the land and the
  page in both themes (data_palette.check()).
- Views: World and Europe presets set the whole view (scale, centre and
  rotation). Scroll zoom is on but clamped by a small relayout listener:
  never zoomed out beyond World, no dragging at World scale, and when zoomed
  in, panning is limited so the map cannot leave the frame.
- Kosovo: the base map has no Kosovo shape and draws its territory as part of
  Serbia (DATA_NOTES L4). Kosovo rows are kept OUT of the map, and the
  script checks that Serbia's colour and hover come from Serbia's data only.

The page's JavaScript and CSS are ordinary files in src/page/ (map.js,
early_theme.js, page.css). This script fills in their __PLACEHOLDERS__ and
puts them inside index.html.

Run from the project root, after src/combine_sources.py:
    uv run python src/build_map.py
"""

import base64
import hashlib
import html
import json
import re
import shutil

import pandas as pd
import plotly.graph_objects as go
from plotly.offline import get_plotlyjs_version

import data_palette
import plotly_theme
from country_codes import ISO3_NAMES
from decisions import (
    DATA_DOWNLOADED,
    FIRST_YEAR,
    FROZEN_BACK_DATA,
    MAP_DEFAULT_YEAR,
    MAP_LAST_YEAR,
    NEAR_BOUNDARY_MARGIN,
    NOT_COMPARABLE,
    TIER_THRESHOLDS,
)
from sources import PROCESSED_DIR, PROJECT_ROOT
from tier_checks import assign_tier

SITE_DIR = PROJECT_ROOT / "site"
IMAGES_DIR = PROJECT_ROOT / "images"
PAGE_DIR = PROJECT_ROOT / "src" / "page"   # the page's scripts and stylesheet

# Where the page lives and where its code lives. Link previews (Open Graph)
# need ABSOLUTE https URLs: LinkedIn, WhatsApp, Telegram and X fetch the tags
# without knowing which page they came from. REPO_URL is the git remote
# (origin) without ".git"; the browser test checks they still match.
SITE_URL = "https://food-housing-spending-share.oganbayril.com/"
REPO_URL = "https://github.com/oganbayril/food-housing-spending-share"
PORTFOLIO_URL = "https://oganbayril.com/projects"
HEADLINE = "How much of household spending goes to food, housing and utilities"
SHARE_DESCRIPTION = (
    "Food, housing and utilities as a share of household consumption spending in OECD and "
    f"European countries, {FIRST_YEAR}-{MAP_LAST_YEAR}, on an interactive map."
)
OG_IMAGE = "og-image.png"
OG_SIZE = (1200, 630)   # the size LinkedIn, WhatsApp, Telegram and X expect for a large card
OG_SCALE = 2            # rendered at 2x (2400 x 1260): at 1x LinkedIn's card looked blurry
OG_HEADER_PX = 160      # headline band above the map
OG_LON_RANGE = [-46, 66]   # the map's box: Iceland to eastern Turkey ...
OG_LAT_RANGE = [33, 72]    # ... Cyprus / Crete to North Cape
OG_IMAGE_ALT = (
    "Map of Europe shaded in three blue tiers by the share of household spending "
    f"on food, housing and utilities in {MAP_DEFAULT_YEAR}."
)

# Countries in the data that the base map cannot draw (DATA_NOTES L4).
NOT_MAPPABLE = {"XKX"}

# Tier names. Long ones in the legend, short ones in the hover.
LOW, HIGH = TIER_THRESHOLDS
NO_DATA = "No data"
TIER_NAMES = [
    f"Lower essentials share (below {LOW}%)",
    f"Moderate essentials share ({LOW}% to {HIGH}%)",
    f"Higher essentials share ({HIGH}% or more)",
]
TIER_SHORT = [f"Lower (below {LOW}%)", f"Moderate ({LOW}-{HIGH}%)", f"Higher ({HIGH}%+)"]
TIER_ORDER = TIER_NAMES + [NO_DATA]
LEGEND_TITLE = (
    "<b>Essentials share</b>: food, housing and utilities<br>"
    "as a % of household consumption spending"
)

# Legend layouts by map width (the page script picks one and re-picks on
# resize). The world map is limited by WIDTH, so on narrower screens a legend
# inside the map frame covers in-scope countries (Chile at 768 px, most of
# the map at 375 px): there it goes above the map, where Plotly extends the
# top margin for it. Wide: bottom-left, over the empty South Pacific.
LEGEND_LAYOUTS = {
    "side": {   # map 1000 px or wider
        "names": TIER_ORDER,
        "layout": {"legend.orientation": "v", "legend.x": 0.01, "legend.y": 0.06,
                   "legend.xanchor": "left", "legend.yanchor": "bottom",
                   "legend.title.text": LEGEND_TITLE, "legend.title.side": "top",
                   "legend.entrywidthmode": "pixels", "legend.entrywidth": 0,
                   # 14 px is what build_figure() gets from Plotly by default: the
                   # legend must not change size when the page script sets this.
                   "legend.font.size": 12, "legend.title.font.size": 14},
    },
    "top": {    # 600-999 px
        "names": TIER_ORDER,
        "layout": {"legend.orientation": "h", "legend.x": 0, "legend.y": 1,
                   "legend.xanchor": "left", "legend.yanchor": "bottom",
                   "legend.title.text": LEGEND_TITLE.replace("<br>", " "), "legend.title.side": "top",
                   # two entries per row, wrapped inside the map's width
                   "legend.entrywidthmode": "fraction", "legend.entrywidth": 0.5,
                   "legend.font.size": 12, "legend.title.font.size": 12},
    },
    "compact": {  # under 600 px
        "names": TIER_SHORT + [NO_DATA],
        "layout": {"legend.orientation": "h", "legend.x": 0, "legend.y": 1,
                   "legend.xanchor": "left", "legend.yanchor": "bottom",
                   "legend.title.text": "<b>Essentials share</b> (% of household spending)",
                   "legend.title.side": "top",
                   # 11 px: the title is in Fraunces, wider than the old system
                   # font; at 12 px it ran under the Plotly toolbar at 390 px
                   # (at 375 and 320 px it already did with the old font).
                   "legend.entrywidthmode": "fraction", "legend.entrywidth": 0.5,
                   "legend.font.size": 11, "legend.title.font.size": 11},
    },
}

# Colours per theme, all from data_palette.py (shared across projects).
#
# Tiers in tier order: lower, moderate, higher. The palette's ramps have 4 or
# 5 steps and run least -> most, the same order as the tiers; three tiers use
# the 5-step ramp's first, middle and last steps, which keeps the gaps between
# neighbouring tiers even (about 1.7:1 each) and every tier at least 3:1
# against the land and the page.
TIER_STEPS = [0, 2, 4]
THEMES = {}
for _mode in data_palette.THEMES:
    _tokens = data_palette.TOKENS[_mode]
    _ramp = data_palette.sequential(_mode, 5)
    THEMES[_mode] = {
        "tiers": [_ramp[i] for i in TIER_STEPS],
        "no_data": data_palette.no_data(_mode),
        "surface": _tokens["paper"],
        "land": data_palette.land(_mode),
        "text": _tokens["ink"],
        "body": _tokens["body"],
        "text_2": _tokens["muted"],
        "control_bg": _tokens["paper"],
        "border": _tokens["rule"],
        "legend_bg": _tokens["legend_bg"],
        "accent": _tokens["accent"],
    }
LIGHT = THEMES["light"]


def tier_colors(theme):
    """Colours in TIER_ORDER for one theme."""
    return theme["tiers"] + [theme["no_data"]]


FLAG_NAMES = {"p": "Provisional", "e": "Estimated", "b": "Break in series"}

COVID_YEARS = [2020, 2021]
COVID_NOTE = (
    "Note for {year}: higher shares across many countries likely reflect lower "
    "spending on restaurants, travel and leisure during COVID-19 (cause not verified)."
)

# Map height: 75% of the viewport width, between 360 and 620 px, so the world
# view is not a thin strip on phones and not oversized on wide screens.
MAP_HEIGHT_CSS = "clamp(360px, 75vw, 620px)"

# Views. Lon/lat ranges stay at the world; a view is scale + centre (+ the
# matching rotation, which is how Plotly pans this projection). Scale 1 is
# the World view. Europe covers western Iceland, North Cape, western
# Portugal, Cyprus and eastern Turkey at 375, 768 and 1280 px wide, in Edge
# and Firefox (searched and checked by tests/browser/test_map_page.py; 3.9
# would cut Cyprus off on a phone).
GEO_LON_RANGE = [-180, 180]
GEO_LAT_RANGE = [-58, 85]
VIEWS = {
    # World: the map centred in the frame. On this projection that puts
    # latitude 10.793 at the centre (not 13.5, the plain average of 85 N and
    # 58 S: latitudes are not evenly spaced vertically). Measured in the
    # browser: the centre latitude after centring between 85 N and 58 S.
    "world": {"scale": 1, "lon": 0, "lat": 10.793053},
    "europe": {"scale": 3.5, "lon": 8, "lat": 52},
}


# How far the frame may be panned past the world's edge, into empty
# background (the map is never rotated, so nothing wraps in from the other
# side; the margin only adds space). Lets countries near the edges (New
# Zealand, Japan, southern Chile) be viewed away from the frame's border.
# - horizontal: 12% of the visible width (middle of 10-15%), at most 20
#   degrees of longitude: just above World scale 12% would be 30-40 degrees
#   of empty space, which reads as the map slipping away, not a margin;
# - vertical: 8% of the visible height, at most 2 degrees of latitude (to
#   60 S / 87 N): land in Antarctica's direction (South Orkneys, ~60.5 S)
#   starts just past 60 S, and the margin must stay empty.
PAN_MARGINS = {"x_fraction": 0.12, "x_cap_lon": 20, "y_fraction": 0.08, "y_cap_lat": 2}


def view_relayout(name):
    """The relayout arguments that set the whole view for a preset."""
    view = VIEWS[name]
    return {
        "geo.projection.scale": view["scale"],
        "geo.center.lon": view["lon"],
        "geo.center.lat": view["lat"],
        "geo.projection.rotation.lon": 0,  # never rotated: panning moves the map
    }


# Plotly toolbar: keep download-as-PNG and reset. Remove "Share chart..."
# (sendChartToCloud), which uploads the chart to Plotly Cloud; the
# select/lasso tools (meaningless on a map); pan and zoom buttons (scroll
# zoom and drag do the same); and the Plotly logo.
PLOTLY_CONFIG = {
    "displaylogo": False,
    "scrollZoom": True,
    "responsive": True,
    "topojsonURL": "topojson/",   # map outlines from our own site, not Plotly's CDN
    "modeBarButtonsToRemove": [
        "sendChartToCloud", "select2d", "lasso2d", "pan2d",
        "zoomInGeo", "zoomOutGeo", "hoverClosestGeo",
    ],
}

# Content-Security-Policy, the narrowest that works (tested in Edge and
# Firefox, light and dark, with every interaction; see deploy/PLAN.md):
# - scripts: only the page's own inline scripts, by hash (filled in at build)
# - styles: 'unsafe-inline', because Plotly sets style="..." attributes and
#   injects <style> elements at runtime (static page, no user input)
# - images: same origin (favicon) and blob: (Plotly's PNG export)
# - fonts: same origin (self-hosted Inter and Fraunces in site/fonts)
# - connections: same origin (the map outlines in site/topojson)
CSP_TEMPLATE = (
    "default-src 'none'; "
    "script-src {script_hashes}; "
    "style-src 'unsafe-inline'; "
    "img-src 'self' blob:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "base-uri 'none'; "
    "form-action 'none'"
)

# Same bar icon as before, in palette colours (as in typical-vs-average).
_ICON_FILL = data_palette.sequential("light", 4)[2]
_ICON_BARS = data_palette.TOKENS["light"]["paper"]
FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
    f'<rect width="16" height="16" rx="3" fill="{_ICON_FILL}"/>'
    f'<rect x="3" y="9" width="3" height="4" fill="{_ICON_BARS}"/>'
    f'<rect x="7" y="6" width="3" height="7" fill="{_ICON_BARS}"/>'
    f'<rect x="11" y="3" width="2" height="10" fill="{_ICON_BARS}"/>'
    "</svg>\n"
)


# --- data -> table ---------------------------------------------------------------

def tier_index(essentials):
    """0, 1, 2 for the tiers, 3 for no data (position in TIER_ORDER)."""
    if pd.isna(essentials):
        return 3
    return assign_tier(essentials, TIER_THRESHOLDS)


def flag_words(food, housing):
    """Flags on either category, in words; empty list if none."""
    words = []
    for flag in [food["flag"], housing["flag"]]:
        if pd.notna(flag):
            for letter in str(flag):
                word = FLAG_NAMES.get(letter, letter)
                if word not in words:
                    words.append(word)
    return words


def nearest_threshold(share):
    closest = None
    for threshold in TIER_THRESHOLDS:
        if closest is None or abs(share - threshold) < abs(share - closest):
            closest = threshold
    return closest


def share_text(share):
    """The essentials share for the hover, with one decimal.

    A share just below a threshold can round up to it: Canada 2024 is 34.998%,
    which would read "35.0%" next to "Lower (below 35%)". Say "just under"
    instead, so the number and the tier never contradict each other.
    """
    for threshold in TIER_THRESHOLDS:
        if share < threshold and round(share, 1) >= threshold:
            return f"just under {threshold}%"
    return f"{share:.1f}%"


def country_notes(food, housing):
    """What a reader should know about one country-year, only what applies:
    flags, near a tier line, tourism, COICOP version gaps, Kosovo's shape.
    Used by both the hover and the table."""
    notes = []
    if pd.notna(food["essentials_share"]):
        flags = flag_words(food, housing)
        if flags:
            notes.append(", ".join(flags))
        if food["near_tier_boundary"]:
            line = nearest_threshold(food["essentials_share"])
            notes.append(f"Within {NEAR_BOUNDARY_MARGIN:g} pt of the {line}% tier line")
        if food["high_tourism"]:
            notes.append("Tourist spending lowers these shares")
        for row, label in [(food, "Food"), (housing, "Housing")]:
            if pd.notna(row["large_version_gap_pts"]):
                notes.append(
                    f"{label}: COICOP versions differ by up to "
                    f"{row['large_version_gap_pts']:.1f} pts (where both exist)"
                )
    if food["iso3"] == "SRB":
        notes.append("Map: this shape includes Kosovo (not shown separately)")
    return notes


def build_hover(food, housing, name):
    """Hover text for one country-year, as HTML lines.

    Always: country and year, short tier, essentials with food and housing,
    the imputed-rent sub-line, one short source line. Then country_notes().
    """
    year = int(food["year"])
    lines = [f"<b>{name}</b>, {year}"]
    index = tier_index(food["essentials_share"])

    if index == 3:
        if food["frozen_back_data"]:
            first, last = FROZEN_BACK_DATA[food["country_code"]]
            lines.append(f"No data ({first}-{last} values were estimated with")
            lines.append("a fixed spending structure, so they are not shown)")
        elif food["not_comparable"]:
            first, last = NOT_COMPARABLE[food["country_code"]]
            lines.append(f"No data ({first}-{last} values cannot be compared with")
            lines.append(f"the revised ones from {last + 1}, so they are not shown)")
        else:
            lines.append("No data")
    else:
        indent = "&nbsp;&nbsp;&nbsp;"
        lines.append(TIER_SHORT[index])
        lines.append(
            f"Essentials {share_text(food['essentials_share'])} "
            f"(food {food['share_pct']:.1f}%, housing {housing['share_pct']:.1f}%)"
        )
        if pd.notna(housing["imputed_rent_share_pct"]):
            lines.append(f"{indent}of which imputed rent {housing['imputed_rent_share_pct']:.1f}%")
        else:
            lines.append(f"{indent}imputed rent not published")
        lines.append(f"{food['source']}, COICOP {int(food['coicop_version'])}")
    return "<br>".join(lines + country_notes(food, housing))


def table_cells(food, housing):
    """One country's cells in the HTML table: the same numbers as its hover."""
    index = tier_index(food["essentials_share"])
    if index == 3:
        return [NO_DATA, "", "", "", "", ""]
    imputed = housing["imputed_rent_share_pct"]
    return [
        share_text(food["essentials_share"]),
        TIER_SHORT[index],
        f"{food['share_pct']:.1f}%",
        f"{housing['share_pct']:.1f}%",
        f"{imputed:.1f}%" if pd.notna(imputed) else "not published",
        f"{food['source']}, COICOP {int(food['coicop_version'])}",
    ]


def country_year_table():
    """One row per mappable country and map year, including years with no data."""
    shares = pd.read_csv(PROCESSED_DIR / "shares.csv")
    shares = shares[(shares["year"] >= FIRST_YEAR) & (shares["year"] <= MAP_LAST_YEAR)]

    rows = []
    for (iso3, year), group in shares.groupby(["iso3", "year"]):
        if iso3 in NOT_MAPPABLE:
            continue  # kept in shares.csv, never sent to the map
        food = group[group["coicop"] == "CP01"].iloc[0]
        housing = group[group["coicop"] == "CP04"].iloc[0]
        index = tier_index(food["essentials_share"])
        rows.append(
            {
                "iso3": iso3,
                "year": int(year),
                "tier": TIER_ORDER[index],
                "hover": build_hover(food, housing, ISO3_NAMES[iso3]),
                "cells": table_cells(food, housing),
                "notes": country_notes(food, housing),
            }
        )
    return pd.DataFrame(rows)


def values_table(table):
    """The opening year as an HTML table, for keyboard and screen-reader users:
    the map's numbers are otherwise only in its hover. Alphabetical, because
    neighbours in a ranking are often too close to call different."""
    in_year = table[table["year"] == MAP_DEFAULT_YEAR]
    in_year = in_year.assign(name=in_year["iso3"].map(ISO3_NAMES)).sort_values("name")
    rows = []
    for _, country in in_year.iterrows():
        notes = list(country["notes"])
        if country["tier"] == NO_DATA:
            known = table[(table["iso3"] == country["iso3"]) & (table["tier"] != NO_DATA)]
            if len(known) > 0:
                notes.insert(0, f"Latest year with data: {known['year'].max()}")
        cells = country["cells"] + ["; ".join(notes)]
        rows.append(f'<tr><th scope="row">{html.escape(country["name"])}</th>'
                    + "".join(f"<td>{html.escape(cell)}</td>" for cell in cells) + "</tr>")
    headers = ["Country", "Essentials share", "Tier", "Food", "Housing &amp; utilities",
               "of which imputed rent", "Source", "Notes"]
    header_row = "".join(f'<th scope="col">{header}</th>' for header in headers)
    return (f"<table>\n<caption>Food, housing and utilities as a % of household consumption "
            f"spending, {MAP_DEFAULT_YEAR}</caption>\n<thead><tr>{header_row}</tr></thead>\n<tbody>\n"
            + "\n".join(rows) + "\n</tbody>\n</table>")


# --- figure --------------------------------------------------------------------

def country_traces(table, year):
    """The four country traces (one per tier) for one year. Every tier gets a
    trace, empty if no country is in it, so traces always line up by position."""
    in_year = table[table["year"] == year]
    traces = []
    for name in TIER_ORDER:
        rows = in_year[in_year["tier"] == name]
        hover = []
        for text in rows["hover"]:
            hover.append([text])
        traces.append(
            go.Choropleth(
                name=name,
                locations=list(rows["iso3"]),
                z=[0] * len(rows),
                customdata=hover,
            )
        )
    return traces


def legend_entry(name, color):
    """A permanent legend entry: an empty Scattergeo (no points, always listed)."""
    return go.Scattergeo(
        name=name,
        lon=[None],
        lat=[None],
        mode="markers",
        marker=dict(symbol="square", size=13, color=color, line=dict(width=0)),
        hoverinfo="skip",
        showlegend=True,
    )


def animation_args(duration):
    return dict(
        mode="immediate",
        fromcurrent=True,
        frame=dict(duration=duration, redraw=True),  # choropleths must redraw
        transition=dict(duration=0),
    )


def build_figure(table):
    years = sorted(table["year"].unique())

    # Traces 0-3: countries for the opening year, colours set once here.
    data = []
    for trace, color in zip(country_traces(table, MAP_DEFAULT_YEAR), tier_colors(LIGHT)):
        trace.update(
            colorscale=[[0, color], [1, color]],
            zmin=0,
            zmax=1,
            showscale=False,
            showlegend=False,
            hovertemplate="%{customdata[0]}<extra></extra>",
            marker_line_color=LIGHT["surface"],
            marker_line_width=0.6,
        )
        data.append(trace)
    # Traces 4-7: the legend, independent of the frames.
    for name, color in zip(TIER_ORDER, tier_colors(LIGHT)):
        data.append(legend_entry(name, color))

    # Frames: countries only (traces 0-3), no colours, no layout.
    frames = []
    for year in years:
        frames.append(go.Frame(name=str(year), data=country_traces(table, year), traces=[0, 1, 2, 3]))

    fig = go.Figure(data=data, frames=frames)
    world = VIEWS["world"]
    fig.update_geos(
        resolution=50,  # the default 110m map has no Malta
        projection_type="natural earth",
        projection_scale=world["scale"],
        projection_rotation_lon=0,
        projection_minscale=1,  # Plotly's own minimum zoom (World), an extra guard
        center=dict(lon=world["lon"], lat=world["lat"]),
        lonaxis_range=GEO_LON_RANGE,
        lataxis_range=GEO_LAT_RANGE,
        showcountries=True,
        countrycolor=LIGHT["surface"],
        showland=True,
        landcolor=LIGHT["land"],
        showcoastlines=False,
        showocean=False,
        showlakes=False,
        showframe=False,
        bgcolor=LIGHT["surface"],
    )

    steps = []
    for year in years:
        steps.append(dict(label=str(year), method="animate", args=[[str(year)], animation_args(0)]))
    fig.update_layout(
        # Paper, fonts, hover label, legend look and margins: the shared
        # oganbayril.com template (plotly_theme.py). The page script swaps in
        # the dark values from the same module.
        template=plotly_theme.template("light"),
        # No fixed height: the map div's CSS height (MAP_HEIGHT_CSS) decides,
        # and Plotly fills it (config "responsive"). PNGs set their own size.
        # Must stay "pan": with dragmode off, Plotly also turns scroll zoom off.
        # Dragging at World scale is blocked by the page script instead.
        dragmode="pan",
        legend=dict(
            title=dict(text=LEGEND_TITLE),
            orientation="v", x=0.01, y=0.06, xanchor="left", yanchor="bottom",
            itemclick=False,        # clicking would only hide the legend entry
            itemdoubleclick=False,
        ),
        sliders=[dict(
            active=years.index(MAP_DEFAULT_YEAR),
            currentvalue=dict(prefix="Year: "),
            pad=dict(t=40, b=10),
            # 11 px: Inter's digits are wider than the old system font; at
            # 12 px Plotly labelled only every second year at 1280 px wide.
            font=dict(size=11),
            bgcolor=LIGHT["control_bg"], bordercolor=LIGHT["text_2"], borderwidth=1,
            activebgcolor=LIGHT["border"], tickcolor=LIGHT["text_2"],
            x=0, len=1, xanchor="left", y=0, yanchor="top",
            steps=steps,
        )],
        # No Plotly play buttons: their animation promise rejects (uncaught)
        # when Pause interrupts Play. The page has its own Play / Pause.
    )
    return fig


def check_frames(fig, years):
    """Stop the build if any frame could put a colour on the wrong tier,
    drop a legend entry, or change the view.

    Plotly matches traces between frames by POSITION, so every frame must
    carry the four tiers in the same order; frames must carry no colours
    (the theme sets them once) and no layout (the view must survive Play).
    """
    if [frame.name for frame in fig.frames] != [str(year) for year in years]:
        raise ValueError("Frames do not match the years")
    for frame in fig.frames:
        if list(frame.traces) != [0, 1, 2, 3]:
            raise ValueError(f"Frame {frame.name} targets traces {frame.traces}")
        if [trace.name for trace in frame.data] != TIER_ORDER:
            raise ValueError(f"Frame {frame.name}: tier traces out of order")
        for trace in frame.data:
            if trace.colorscale is not None:
                raise ValueError(f"Frame {frame.name}: trace carries its own colours")
        if frame.layout and frame.layout.to_plotly_json():
            raise ValueError(f"Frame {frame.name} carries layout, which would override the view")
    names = [trace.name for trace in fig.data]
    if names != TIER_ORDER + TIER_ORDER:
        raise ValueError(f"Unexpected base traces: {names}")
    for trace, color in zip(fig.data[:4], tier_colors(LIGHT)):
        if trace.colorscale[0][1] != color:
            raise ValueError(f"Trace {trace.name} has colour {trace.colorscale[0][1]}")
    for trace in fig.data[4:]:
        if trace.type != "scattergeo" or not trace.showlegend:
            raise ValueError(f"Legend entry {trace.name} is not a permanent legend trace")
    print(f"Frame check: {len(fig.frames)} frames, 4 tiers in order, no colours or layout in "
          f"frames; 4 permanent legend entries.")


def check_kosovo_isolated(fig, table):
    """Kosovo must never reach the map, and Serbia must show only Serbia.

    For every frame: no XKX anywhere; SRB appears exactly once; its tier is
    Serbia's own tier and its hover is Serbia's own hover for that year.
    """
    serbia = table[table["iso3"] == "SRB"].set_index("year")
    for frame in fig.frames:
        year = int(frame.name)
        serbia_hits = []
        for trace in frame.data:
            for position, location in enumerate(trace.locations):
                if location in NOT_MAPPABLE:
                    raise ValueError(f"{year}: {location} is on the map")
                if location == "SRB":
                    serbia_hits.append((trace.name, trace.customdata[position][0]))
        if len(serbia_hits) != 1:
            raise ValueError(f"{year}: Serbia appears {len(serbia_hits)} times")
        tier, hover = serbia_hits[0]
        if tier != serbia.loc[year, "tier"] or hover != serbia.loc[year, "hover"]:
            raise ValueError(f"{year}: Serbia's colour or hover is not Serbia's own")
        if "<b>Serbia</b>" not in hover:
            raise ValueError(f"{year}: unexpected country name in Serbia's hover")
    print(f"Kosovo check: XKX in none of {len(fig.frames)} frames; Serbia appears once per "
          f"frame with its own tier and hover.")


# --- page ----------------------------------------------------------------------

def theme_payload():
    """What the page script needs to recolour the map for a theme."""
    payload = {}
    for mode, theme in THEMES.items():
        scales = []
        for color in tier_colors(theme):
            scales.append([[0, color], [1, color]])
        payload[mode] = {
            "scales": scales,
            "legendColors": tier_colors(theme),
            "border": theme["surface"],
            "layout": {
                **plotly_theme.theme_relayout(mode),
                "sliders[0].bgcolor": theme["control_bg"],
                "sliders[0].bordercolor": theme["text_2"],
                "sliders[0].activebgcolor": theme["border"],
                "sliders[0].tickcolor": theme["text_2"],
                "sliders[0].font.color": theme["text"],
                "sliders[0].currentvalue.font.color": theme["text"],
            },
        }
    return payload


def read_page_file(name, replacements):
    """A script or stylesheet from src/page/, with its __PLACEHOLDERS__ filled in."""
    text = (PAGE_DIR / name).read_text(encoding="utf-8").rstrip("\n")
    for placeholder, value in replacements.items():
        text = text.replace(placeholder, value)
    left_over = re.findall(r"__[A-Z_]+__", text)
    if left_over:
        raise ValueError(f"{name}: no value for {sorted(set(left_over))}")
    return text


def page_script():
    replacements = {
        "__THEMES__": json.dumps(theme_payload()),
        "__VIEWS__": json.dumps(VIEWS),
        "__COVID__": json.dumps({str(year): COVID_NOTE.format(year=year) for year in COVID_YEARS}),
        "__GEO_LON__": json.dumps(GEO_LON_RANGE),
        "__GEO_LAT__": json.dumps(GEO_LAT_RANGE),
        "__DEFAULT_YEAR__": str(MAP_DEFAULT_YEAR),
        "__YEARS__": json.dumps(list(range(FIRST_YEAR, MAP_LAST_YEAR + 1))),
        "__LEGENDS__": json.dumps(LEGEND_LAYOUTS),
        "__MARGINS__": json.dumps(PAN_MARGINS),
    }
    return read_page_file("map.js", replacements)


def theme_variables(theme):
    """The CSS variables of one theme (page.css uses these names)."""
    return (
        f"--surface: {theme['surface']}; --text: {theme['text']}; --body: {theme['body']}; "
        f"--text-2: {theme['text_2']}; --border: {theme['border']}; "
        f"--control: {theme['control_bg']}; --accent: {theme['accent']};"
    )


def page_css():
    replacements = {
        "__FONT_FACES__": plotly_theme.css_rules(),
        "__LIGHT_VARIABLES__": theme_variables(THEMES["light"]),
        "__DARK_VARIABLES__": theme_variables(THEMES["dark"]),
        "__SANS__": plotly_theme.SANS,
        "__SERIF__": plotly_theme.SERIF,
        "__MAP_HEIGHT__": MAP_HEIGHT_CSS,
    }
    return read_page_file("page.css", replacements)


def og_image_version(path):
    """First 10 hex digits of the image's SHA-256. LinkedIn (and other
    crawlers) cache og:image by URL and do not fetch it again when the page is
    re-scraped, so the URL carries this: a changed image gets a new URL.
    Caddy's file_server ignores the query string."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:10]


def share_tags(og_version):
    """<meta> tags for link previews (Open Graph, read by LinkedIn, WhatsApp,
    Telegram; X reads twitter:card and falls back to og:*) and for search
    engines (description). They go after the CSP <meta>, which must stay first."""
    image_url = f"{SITE_URL}{OG_IMAGE}?v={og_version}"
    tags = [
        ("name", "description", SHARE_DESCRIPTION),
        ("property", "og:type", "website"),
        ("property", "og:url", SITE_URL),
        ("property", "og:title", HEADLINE),
        ("property", "og:description", SHARE_DESCRIPTION),
        ("property", "og:image", image_url),
        # the PNG's real pixel size: the 1200 x 630 card rendered at 2x
        ("property", "og:image:width", str(OG_SIZE[0] * OG_SCALE)),
        ("property", "og:image:height", str(OG_SIZE[1] * OG_SCALE)),
        ("property", "og:image:alt", OG_IMAGE_ALT),
        ("name", "twitter:card", "summary_large_image"),
    ]
    lines = []
    for attribute, key, value in tags:
        lines.append(f'<meta {attribute}="{key}" content="{html.escape(value, quote=True)}">')
    return "\n".join(lines)


def plotly_bundle():
    """Plotly's map-only ("geo") JavaScript bundle: about a third of the full one.

    A copy of plotly-geo.min.js from the npm package plotly.js-geo-dist-min.
    Its version must be the one the Python package builds figures for, so the
    version is in the filename: after a Plotly update, the build stops here
    until the matching file is added.
    """
    version = get_plotlyjs_version()
    path = PAGE_DIR / f"plotly-geo-{version}.min.js"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} is missing: take package/plotly-geo.min.js from "
            f"https://registry.npmjs.org/plotly.js-geo-dist-min/-/plotly.js-geo-dist-min-{version}.tgz"
        )
    return path.read_text(encoding="utf-8")


def page_html(fig, table, og_version):
    """The page: header with theme toggle, caption, view buttons, map, notes."""
    # post_script runs once Plotly has finished drawing the map (including
    # loading the map outlines). Theming before that point gets overwritten.
    figure_html = fig.to_html(
        include_plotlyjs=False,   # plotly_bundle() instead of the full library
        full_html=False,
        auto_play=False,
        div_id="map",
        post_script="window.mapDrawn = true; if (window.initMap) { window.initMap(); }",
        config=PLOTLY_CONFIG,
    )
    latest = table[table["year"] == MAP_DEFAULT_YEAR]
    n_data = (latest["tier"] != NO_DATA).sum()
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Food, Housing and Utilities Spending Share</title>
{share_tags(og_version)}
<link rel="icon" href="favicon.svg" type="image/svg+xml">
{plotly_theme.preload_links()}
<script>{read_page_file("early_theme.js", {})}</script>
<style>
{page_css()}
</style>
</head>
<body>
<main>
<header>
<h1>{HEADLINE}</h1>
<div class="segmented" role="group" aria-label="Colour theme">
  <button type="button" data-theme-button="system" aria-pressed="true">System</button>
  <button type="button" data-theme-button="light" aria-pressed="false">Light</button>
  <button type="button" data-theme-button="dark" aria-pressed="false">Dark</button>
</div>
</header>
<p class="lede">Food, housing and utilities as a share of household consumption spending,
{FIRST_YEAR}-{MAP_LAST_YEAR}, OECD and European countries.
{MAP_DEFAULT_YEAR}: {n_data} of {len(latest)} mapped countries have data.</p>
<p class="caption"><strong>What the tiers measure:</strong> the essentials share, i.e. spending on
food &amp; non-alcoholic beverages plus housing &amp; utilities (incl. imputed rent), as a % of
total household consumption spending. Fixed thresholds, the same for every country and year:
<strong>lower</strong> below {LOW}%, <strong>moderate</strong> {LOW}% to {HIGH}%,
<strong>higher</strong> {HIGH}% or more. A share of spending, not of income.
The {MAP_DEFAULT_YEAR} values are also in <a href="#table">a table below the map</a>.</p>
<div class="map-tools">
  <div class="segmented" role="group" aria-label="Map view">
    <button type="button" data-view="world" aria-pressed="true">World</button>
    <button type="button" data-view="europe" aria-pressed="false">Europe</button>
  </div>
  <div class="segmented" role="group" aria-label="Years">
    <button type="button" data-play aria-pressed="false">Play</button>
  </div>
  <p class="year-note" id="year-note" aria-live="polite"></p>
</div>
<div class="map-frame">
<script>{plotly_bundle()}</script>
{figure_html}
</div>
<h2 id="table">{MAP_DEFAULT_YEAR} values as a table</h2>
<details class="data-table">
<summary>All {len(latest)} countries</summary>
<div class="table-scroll" role="region" aria-label="Table of the {MAP_DEFAULT_YEAR} values" tabindex="0">
{values_table(table)}
</div>
</details>
<h2>How to read it</h2>
<ul>
  <li>Official statistics from Eurostat (downloaded {DATA_DOWNLOADED["Eurostat"]}) and the OECD
      ({DATA_DOWNLOADED["OECD"]}). Both revise their figures, so later releases can differ.
      <a href="shares.csv" download>Download the data (CSV)</a>.
      <a href="{REPO_URL}" data-source-link>Source code</a> (method and data decisions included).</li>
  <li>Scroll to zoom; drag to move once zoomed in. World and Europe reset the view.</li>
  <li>Not an affordability or overburden measure: it compares spending shares, not costs
      against income.</li>
  <li>Housing &amp; utilities includes imputed rent (what owner-occupiers would pay to rent
      their own home), which countries estimate in different ways.</li>
  <li>Grey: in scope but no data for that year. Plain land: outside this project's scope.</li>
  <li>Kosovo: the base map draws Kosovo's territory as part of Serbia, so that area shows
      Serbia's colour and data. Kosovo's own figures (2008-2017) are in the data download
      but cannot be shown on the map.</li>
  <li>Very small countries (Malta, Luxembourg, Cyprus) are only a few pixels wide; zoom in
      and hover to read them.</li>
  <li>{MAP_LAST_YEAR + 1} is not shown: few countries outside Europe had published it.</li>
</ul>
</main>
<footer class="site-link">
<p><a href="{PORTFOLIO_URL}">Part of oganbayril.com</a></p>
</footer>
<script>{page_script()}</script>
</body>
</html>
"""


# --- CSP -----------------------------------------------------------------------

def inline_scripts(page):
    """The text of every inline <script> in the page, as the browser sees it."""
    return re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>", page, flags=re.DOTALL)


def script_hash(text):
    """CSP hash source for one inline script: 'sha256-<base64 of SHA-256>'."""
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return "'sha256-" + base64.b64encode(digest).decode("ascii") + "'"


def add_csp_meta(page):
    """Insert the Content-Security-Policy as the FIRST element in <head>.

    Scripts are allowed by hash, not 'unsafe-inline'. The hashes are computed
    here from this very page, so they can never go out of date when the data
    (and therefore the figure script) changes. frame-ancestors cannot be set
    in a <meta> policy; Caddy sends it as a header instead.
    """
    hashes = []
    for text in inline_scripts(page):
        hashes.append(script_hash(text))
    policy = CSP_TEMPLATE.format(script_hashes=" ".join(hashes))
    meta = f'<meta http-equiv="Content-Security-Policy" content="{policy}">'
    if page.count("<head>\n") != 1:
        raise ValueError("Expected exactly one <head>")
    return page.replace("<head>\n", f"<head>\n{meta}\n", 1)


def check_csp_meta(page):
    """Stop the build unless the CSP meta is first in <head> and covers every script."""
    head = page.split("<head>\n", 1)[1]
    first_element = head.split("\n", 1)[0]
    if not first_element.startswith('<meta http-equiv="Content-Security-Policy"'):
        raise ValueError(f"CSP meta is not the first element in <head>: {first_element[:80]}")
    for text in inline_scripts(page):
        if script_hash(text) not in first_element:
            raise ValueError("An inline script is not covered by the CSP hashes")
    print(f"CSP check: <meta> is first in <head>; all {len(inline_scripts(page))} inline "
          f"scripts are allowed by hash.")


# --- static images (README) ----------------------------------------------------

def save_png(fig, path, view_name):
    """Static image of the opening year, light theme, no controls."""
    static = go.Figure(data=fig.data, layout=fig.layout)
    # Assign (not update_layout): update_layout merges and would keep them.
    static.layout.sliders = ()
    view = VIEWS[view_name]
    static.update_layout(width=1200, height=620)
    static.update_geos(
        projection_scale=view["scale"],
        projection_rotation_lon=0,
        center=dict(lon=view["lon"], lat=view["lat"]),
    )
    static.write_image(path, scale=2)


def save_og_image(fig, path):
    """Link-preview image: Europe view, light theme, headline, 1200 x 630.

    LinkedIn shows the card about 300 px wide (1/4 scale), so the text is
    large: a 52 px headline is ~13 px there. Short tier names in the legend.
    """
    width, height = OG_SIZE
    top = OG_HEADER_PX
    plot_height = height - top
    static = go.Figure(data=fig.data, layout=fig.layout)
    static.layout.sliders = ()
    for index, name in zip(range(4, 8), TIER_SHORT + [NO_DATA]):
        static.data[index].name = name
    # The map is fitted to Europe's own box (not zoomed into the world map):
    # Plotly fits the world into a frame of the world's shape, which in a wide,
    # short image leaves empty strips left and right.
    static.update_geos(
        projection_scale=1,
        projection_rotation_lon=0,
        lonaxis_range=OG_LON_RANGE,
        lataxis_range=OG_LAT_RANGE,
        center=dict(lon=sum(OG_LON_RANGE) / 2, lat=sum(OG_LAT_RANGE) / 2),
        domain=dict(x=[0, 1], y=[0, 1]),
    )
    static.update_layout(
        width=width,
        height=height,
        margin=dict(l=0, r=0, t=top, b=0),
        annotations=[
            # y in "paper" units (1 = top of the map): 18 px below the image's top edge
            dict(text=f"<b>{HEADLINE.replace(' goes to', '<br>goes to')}</b>",
                 x=0.03, y=1 + (top - 18) / plot_height, xref="paper", yref="paper",
                 yanchor="top", xanchor="left", align="left", showarrow=False,
                 font=dict(family=plotly_theme.SERIF, size=52, color=LIGHT["text"])),
        ],
        # Lower left, over the Atlantic: no in-scope country there.
        legend=dict(
            title=dict(text=f"<b>{MAP_DEFAULT_YEAR}</b>: food, housing and utilities,<br>% of household spending",
                       side="top", font=dict(family=plotly_theme.SERIF, size=22, color=LIGHT["text"])),
            orientation="v", x=0.01, y=0.03, xanchor="left", yanchor="bottom",
            font=dict(size=22, color=LIGHT["text"]), bgcolor=LIGHT["legend_bg"],
            entrywidthmode="pixels", entrywidth=0, itemsizing="constant",
        ),
    )
    for index in range(4, 8):
        static.data[index].marker.size = 18
    static.write_image(path, width=width, height=height, scale=OG_SCALE)


def main():
    data_palette.check()   # stops if a colour has too little contrast
    print("Contrast check: every tier and the no-data grey are at least 3:1 against land and page.")

    table = country_year_table()
    years = sorted(table["year"].unique())
    fig = build_figure(table)
    check_frames(fig, years)
    check_kosovo_isolated(fig, table)

    SITE_DIR.mkdir(parents=True, exist_ok=True)
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    # The preview image first: the page links it by its content hash.
    og_path = SITE_DIR / OG_IMAGE
    save_og_image(fig, og_path)
    og_version = og_image_version(og_path)
    print(f"Saved {og_path} ({og_path.stat().st_size / 1e3:.0f} kB, version {og_version})")

    html_path = SITE_DIR / "index.html"
    page = add_csp_meta(page_html(fig, table, og_version))
    check_csp_meta(page)
    # newline="\n": the same bytes on every OS (Windows would write \r\n).
    html_path.write_text(page, encoding="utf-8", newline="\n")
    print(f"Saved {html_path} ({html_path.stat().st_size / 1e6:.1f} MB)")

    (SITE_DIR / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8", newline="\n")
    shutil.copyfile(PROCESSED_DIR / "shares.csv", SITE_DIR / "shares.csv")
    print(f"Copied shares.csv to {SITE_DIR}")

    for suffix, view_name in [("", "world"), ("_europe", "europe")]:
        png_path = IMAGES_DIR / f"map_{MAP_DEFAULT_YEAR}{suffix}.png"
        save_png(fig, png_path, view_name)
        print(f"Saved {png_path}")

    latest = table[table["year"] == MAP_DEFAULT_YEAR]
    print(f"\n{MAP_DEFAULT_YEAR} on the map:")
    print(latest["tier"].value_counts().reindex(TIER_ORDER, fill_value=0).to_string())


if __name__ == "__main__":
    main()
