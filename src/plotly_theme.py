"""Shared look for Plotly figures: the oganbayril.com design tokens.

One place for page colours, fonts and the Plotly layout template, so every
chart in this project looks like the portfolio site (oganbayril.com).

What is here is STYLE only: fonts, hover labels, legend, margins. All
colours (page tokens and data colours) come from data_palette.py.

Fonts: the page self-hosts Inter (text) and Fraunces (titles) from
site/fonts/ (see css_rules below). Static PNG exports (kaleido) only see
fonts installed on the machine, so they fall back to Arial / Georgia.
"""

import plotly.graph_objects as go

import data_palette

# Page tokens and data colours live in data_palette.py (one source for
# charts and page).
TOKENS = data_palette.TOKENS

# Font stacks. "... Fallback" are metric-matched system fonts (declared in
# the page CSS), so Plotly's text measurements barely change when the web
# fonts arrive.
SANS = '"Inter", "Inter Fallback", Arial, sans-serif'
SERIF = '"Fraunces", "Fraunces Fallback", Georgia, serif'

MARGIN = dict(l=10, r=10, t=10, b=10)


def template(mode="light"):
    """Plotly layout template for one theme ("light" or "dark")."""
    t = TOKENS[mode]
    return go.layout.Template(layout=dict(
        font=dict(family=SANS, color=t["ink"]),   # size: Plotly default (12)
        title=dict(font=dict(family=SERIF, color=t["ink"])),
        paper_bgcolor=t["paper"],
        plot_bgcolor=t["paper"],
        margin=MARGIN,
        hoverlabel=dict(bgcolor=t["paper"], bordercolor=t["rule"],
                        font=dict(family=SANS, color=t["ink"], size=13), align="left"),
        legend=dict(bgcolor=t["legend_bg"], borderwidth=0,
                    font=dict(family=SANS, color=t["ink"]),
                    title=dict(font=dict(family=SERIF, color=t["ink"]))),
        geo=dict(bgcolor=t["paper"], landcolor=data_palette.land(mode), countrycolor=t["paper"]),
    ))


def theme_relayout(mode):
    """The same settings as flat Plotly.relayout keys, for a page script that
    switches theme without rebuilding the figure."""
    t = TOKENS[mode]
    return {
        "paper_bgcolor": t["paper"],
        "plot_bgcolor": t["paper"],
        "font.color": t["ink"],
        "geo.bgcolor": t["paper"],
        "geo.landcolor": data_palette.land(mode),
        "geo.countrycolor": t["paper"],
        "legend.bgcolor": t["legend_bg"],
        "legend.font.color": t["ink"],
        "legend.title.font.color": t["ink"],
        "hoverlabel.bgcolor": t["paper"],
        "hoverlabel.font.color": t["ink"],
        "hoverlabel.bordercolor": t["rule"],
    }


# --- self-hosted web fonts ------------------------------------------------------

# Files in site/fonts/, copied from the portfolio site (Fontsource variable
# fonts 5.3.0, SIL Open Font License 1.1). unicode-range values from Fontsource.
LATIN = ("U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, "
         "U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD")
LATIN_EXT = ("U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, "
             "U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C0, "
             "U+2113, U+2C60-2C7F, U+A720-A7FF")
FONT_FILES = [
    ("Fraunces", "fraunces-latin-standard-normal.woff2", LATIN),
    ("Fraunces", "fraunces-latin-ext-standard-normal.woff2", LATIN_EXT),
    ("Inter", "inter-latin-wght-normal.woff2", LATIN),
    ("Inter", "inter-latin-ext-wght-normal.woff2", LATIN_EXT),
]
PRELOAD = ["inter-latin-wght-normal.woff2", "fraunces-latin-standard-normal.woff2"]


def css_rules(folder="fonts"):
    """@font-face rules for the page, plus the metric-matched fallbacks
    (values from the portfolio site, computed there with fontTools)."""
    rules = []
    for family, file, unicode_range in FONT_FILES:
        rules.append(f'@font-face {{ font-family: "{family}"; font-style: normal; font-weight: 100 900; '
                     f'font-display: swap; src: url("{folder}/{file}") format("woff2"); '
                     f'unicode-range: {unicode_range}; }}')
    rules.append('@font-face { font-family: "Fraunces Fallback"; src: local("Georgia"); size-adjust: 101.67%; '
                 'ascent-override: 96.19%; descent-override: 25.08%; line-gap-override: 0%; }')
    rules.append('@font-face { font-family: "Inter Fallback"; src: local("Arial"); size-adjust: 107.23%; '
                 'ascent-override: 90.35%; descent-override: 22.5%; line-gap-override: 0%; }')
    return "\n".join(rules)


def preload_links(folder="fonts"):
    return "\n".join(f'<link rel="preload" href="{folder}/{file}" as="font" type="font/woff2" crossorigin>'
                     for file in PRELOAD)
