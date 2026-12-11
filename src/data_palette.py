"""Data colours for charts and maps, shared across portfolio projects.

Plain Python, no imports from any project: copy this file unchanged into
another repo. Every function takes theme = "light" or "dark".

Rules
-----
1. sequential(theme, n): one blue ramp for ordered quantities (n = 4 or 5).
   STRONGER colour = MORE of what the title measures. Stronger means more
   contrast against the background: darker on light, lighter on dark.
   The list runs from least to most; a chart whose order is the other way
   round reverses it.
2. diverging(theme, n): blue to a neutral midpoint to orange (n = 5 or 7).
   Never red/green.
3. categorical(theme): 5 muted colours that stay apart under colour
   blindness (blue, ochre, teal, plum, grey). Rust is NOT a category colour.
4. highlight(theme): the site accent, for "look here" outlines only (one
   country, one line). Never as a fill and never as a data category.
5. no_data(theme) and land(theme): neutrals, clearly distinct from each
   other, from every ramp step and from the page.
6. TOKENS: page colours (paper, ink, body, muted, rule, accent, wash), so
   charts and the page use one source.
7. Every sequential step has at least 3:1 contrast (WCAG) against both
   land and page, and no_data at least 3:1 against land and page.
8. No rainbow scales. No red/green pairs. At most 6 categories: past that,
   group into "Other" or use labels instead of colours.

How the values were made: blues at the original map's hues (OKLCH 253-257),
lightness solved for target contrasts against land (10.5 / 7.4 / 5.2 / 3.6
for 4 steps). check() recomputes the contrast rule. Colour-blind safety was
checked with Machado et al. (2009) simulation, full severity: protanopia,
deuteranopia, tritanopia.
"""

THEMES = ("light", "dark")

# Page tokens (same values as the portfolio site's CSS).
TOKENS = {
    "light": {
        "paper": "#f6f1e7",
        "wash": "#ede6d7",      # placeholders on the page (not map land: see land())
        "ink": "#1b1a17",
        "body": "#33302a",
        "muted": "#4a463e",
        "rule": "#d9d0bd",
        "accent": "#9c2f17",
        "legend_bg": "rgba(246,241,231,0.85)",   # paper, slightly see-through
    },
    "dark": {
        "paper": "#16140f",
        "wash": "#201d17",
        "ink": "#f1ebde",
        "body": "#d6cfbe",
        "muted": "#b9b19f",
        "rule": "#3a352b",
        "accent": "#e8805a",
        "legend_bg": "rgba(22,20,15,0.85)",
    },
}

# Least -> most (weakest -> strongest contrast).
_SEQUENTIAL = {
    "light": {
        4: ["#2976ca", "#015ab1", "#02448b", "#002c64"],
        5: ["#2976ca", "#0962bb", "#0150a1", "#023f82", "#002c64"],
    },
    "dark": {
        4: ["#3579cf", "#4795f3", "#78b4fe", "#b2d5fe"],
        5: ["#3579cf", "#3f8dea", "#5ea3f6", "#83bcff", "#b2d5fe"],
    },
}

# Strong blue ... neutral ... strong orange.
_DIVERGING = {
    "light": ["#135198", "#2c74c9", "#79a8e3", "#dbd9d5", "#d8965b", "#ab6100", "#7a4400"],
    "dark": ["#66a3ef", "#3279cf", "#244e83", "#2a2825", "#754101", "#b26600", "#d39256"],
}

_CATEGORICAL = {
    "light": {"blue": "#2860a9", "ochre": "#b08122", "teal": "#088d8d", "plum": "#592056", "grey": "#4f4e49"},
    "dark": {"blue": "#5b95e2", "ochre": "#a27308", "teal": "#057272", "plum": "#f1aeea", "grey": "#adaba5"},
}

_NO_DATA = {"light": "#84817b", "dark": "#6e6c65"}
_LAND = {"light": "#e9e2d2", "dark": "#24221b"}


def _check_theme(theme):
    if theme not in THEMES:
        raise ValueError(f"theme must be 'light' or 'dark', not {theme!r}")


def sequential(theme="light", n=4):
    """Blue ramp, least -> most of the measured quantity (n = 4 or 5)."""
    _check_theme(theme)
    if n not in (4, 5):
        raise ValueError("sequential() has 4 or 5 steps")
    return list(_SEQUENTIAL[theme][n])


def diverging(theme="light", n=7):
    """Blue -> neutral -> orange (n = 5 or 7). The middle colour is the neutral."""
    _check_theme(theme)
    full = _DIVERGING[theme]
    if n == 7:
        return list(full)
    if n == 5:
        return [full[i] for i in (0, 1, 3, 5, 6)]
    raise ValueError("diverging() has 5 or 7 steps")


def categorical(theme="light"):
    """Category colours in a fixed order: blue, ochre, teal, plum, grey."""
    _check_theme(theme)
    return list(_CATEGORICAL[theme].values())


def highlight(theme="light"):
    """The site accent, for 'look here' outlines only."""
    _check_theme(theme)
    return TOKENS[theme]["accent"]


def no_data(theme="light"):
    _check_theme(theme)
    return _NO_DATA[theme]


def land(theme="light"):
    """Plain land on maps: places outside the data."""
    _check_theme(theme)
    return _LAND[theme]


# --- checks ----------------------------------------------------------------------

def _luminance(hex_colour):
    channels = [int(hex_colour.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    """WCAG contrast ratio between two hex colours (1 to 21)."""
    high, low = sorted([_luminance(a), _luminance(b)], reverse=True)
    return (high + 0.05) / (low + 0.05)


def check(minimum=3.0):
    """Raise if any sequential step or no_data is under `minimum` against land or page."""
    problems = []
    for theme in THEMES:
        backgrounds = {"land": land(theme), "page": TOKENS[theme]["paper"]}
        fills = {f"sequential({n})[{i}]": c for n in (4, 5) for i, c in enumerate(sequential(theme, n))}
        fills["no_data"] = no_data(theme)
        for fill_name, fill in fills.items():
            for bg_name, bg in backgrounds.items():
                if contrast(fill, bg) < minimum:
                    problems.append(f"{theme} {fill_name} {fill} vs {bg_name}: {contrast(fill, bg):.2f}")
    if problems:
        raise ValueError("Contrast under %.1f:1:\n" % minimum + "\n".join(problems))


if __name__ == "__main__":
    check()
    for theme in THEMES:
        print(theme, "sequential(4):", sequential(theme, 4))
    print("check(): every step and no_data is at least 3:1 against land and page.")
