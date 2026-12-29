"""Browser regression tests for site/index.html, in Edge and Firefox.

Serves site/ locally with the same response headers as
deploy/food-housing.caddy, then checks, in each browser:

  csp        0 CSP violations, 0 console errors, 0 failed requests and 0
             requests to other sites across all interactions; an unhashed extra script IS blocked (control);
             the CSP <meta> is the first element in <head>
  legend     4 legend entries in every one of the 30 years
  views      World and Europe set the whole view; Europe shows Iceland,
             Cyprus, eastern Turkey, North Cape and western Portugal
  clamp      scroll out 50x stays at World; no dragging at World scale;
             zoomed into the Balkans, Play, the slider and a right-button
             drag keep the view; a missed button release ends the drag;
             dragging stays inside the bounds; Europe / World reset
  scroll     at World, scrolling down over the map scrolls the page; a scroll
             that zooms out to World does not run on into the page
  layout     view buttons, Play and theme toggle never overlap the Plotly
             toolbar at 375, 768 and 1280 px wide; map height is
             clamp(360px, 75vw, 620px); World and Europe framing at each width;
             the legend covers no in-scope country (above the map below 1000 px)
  theme      System (light and dark OS), Light, Dark: page, land, tiers
             and legend use that theme's colours after a year change, Play,
             Europe and World; the choice survives a reload
  redraws    a theme change redraws the map once, choosing the current theme not
             at all; loading redraws it at most 3 times; the legend keeps its
             size through theme changes and a window resize and back
  late fonts the legend title is never cut off when the web fonts arrive after
             the map is drawn (a first visit), also after a theme change and back
  hover      the live tooltip for Germany matches the page data
  table      the values table can be reached and opened with the keyboard, has
             every mapped country, and does not make the page scroll sideways
  preview    Open Graph / twitter / description tags with absolute https
             URLs, after the CSP meta; og-image.png is a 2400x1260 PNG
             (1200x630 at 2x) under 1 MB whose URL carries its content hash;
             the "Source code" link points to the git remote and works
  phone      (Edge, Android-like emulation) a tap on a country shows its
             tooltip at World, 2x and 4x; a tap on the sea or outside the map
             closes it; a swipe at World scrolls the page; zoomed, a drag pans

Run from the project root, after src/build_map.py:
    uv run python tests/browser/test_map_page.py
(Firefox needs Playwright's build once: uv run playwright install firefox)
"""

import hashlib
import http.server
import io
import json
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "site"
sys.path.insert(0, str(ROOT / "src"))
from build_map import (  # noqa: E402
    OG_IMAGE, PAN_MARGINS, SITE_URL, THEMES, TIER_ORDER, VIEWS, tier_colors,
)

PORT = 8770
BASE = f"http://127.0.0.1:{PORT}"
CADDY_HEADERS = {
    "Strict-Transport-Security": "max-age=31536000",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "frame-ancestors 'none'",
}
# Places that must be inside the Europe view (lon, lat).
EUROPE_MUST_SHOW = {
    "western Iceland": (-24.3, 65.5),
    "North Cape": (25.8, 71.1),
    "western Portugal": (-9.4, 38.8),
    "Cyprus": (33.0, 34.9),
    "eastern Turkey": (44.5, 39.5),
}
# Places that must be inside the World view: the corners of the project's scope.
WORLD_MUST_SHOW = {
    "western Alaska": (-165.0, 64.0),
    "southern Chile": (-71.0, -52.0),
    "Japan": (140.0, 36.0),
    "New Zealand": (174.0, -41.0),
    "North Cape": (25.8, 71.1),
}
# In-scope countries near the map edges that a legend could cover.
LEGEND_MUST_NOT_COVER = {
    "southern Chile": (-71.0, -48.0),
    "northern Chile": (-70.0, -22.0),
    "Colombia": (-74.0, 4.0),
    "Mexico": (-102.0, 23.0),
    "Australia": (134.0, -25.0),
    "New Zealand": (172.0, -42.0),
}
BALKANS = (20.5, 43.5)

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))


# --- local server with the deployed headers ------------------------------------

TAMPER_DIR = Path(tempfile.mkdtemp())


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(SITE), **kwargs)

    def end_headers(self):
        for name, value in CADDY_HEADERS.items():
            self.send_header(name, value)
        super().end_headers()

    def translate_path(self, path):
        if path.startswith("/tampered.html"):
            return str(TAMPER_DIR / "tampered.html")
        return super().translate_path(path)

    def log_message(self, *args):
        pass


def start_server():
    page = (SITE / "index.html").read_text(encoding="utf-8")
    tampered = page.replace("</body>", '<script>console.log("not in the policy")</script>\n</body>')
    (TAMPER_DIR / "tampered.html").write_text(tampered, encoding="utf-8", newline="\n")
    server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


# --- helpers that read the page -------------------------------------------------

COLLECT_VIOLATIONS = """
window.__csp = [];
document.addEventListener('securitypolicyviolation', function (e) {
  window.__csp.push(e.effectiveDirective + ' blocked ' + (e.blockedURI || 'inline'));
});
"""


def hex_to_rgb(color):
    color = color.lstrip("#")
    return f"rgb({int(color[0:2], 16)}, {int(color[2:4], 16)}, {int(color[4:6], 16)})"


def view(page):
    return page.evaluate("""() => { const g = document.getElementById('map').layout.geo || {};
        const p = g.projection || {}, c = g.center || {};
        return {scale: p.scale == null ? 1 : p.scale, lon: c.lon == null ? 0 : c.lon,
                lat: c.lat == null ? 13.5 : c.lat,
                rotation: (p.rotation || {}).lon == null ? 0 : p.rotation.lon,
                dragmode: document.getElementById('map').layout.dragmode}; }""")


def same_view(a, b, tolerance=1e-3):
    return all(abs(a[key] - b[key]) < tolerance for key in ("scale", "lon", "lat"))


def preset(name):
    v = VIEWS[name]
    return {"scale": v["scale"], "lon": v["lon"], "lat": v["lat"]}


def screen_point(page, lon, lat):
    """Screen coordinates of a lon/lat, and whether it is inside the map frame."""
    return page.evaluate("""([lon, lat]) => {
        // Projection coordinates share the clip rectangle's coordinate space.
        // Read the clip's attributes (Firefox returns an empty getBBox for
        // it); the framework's screen box starts at the clip's x / y.
        const sp = document.getElementById('map')._fullLayout.geo._subplot;
        const [x, y] = sp.projection([lon, lat]);
        const c = sp.clipRect.node();
        const cx = +c.getAttribute('x'), cy = +c.getAttribute('y');
        const cw = +c.getAttribute('width'), ch = +c.getAttribute('height');
        const frame = sp.framework.node().getBoundingClientRect();
        const inside = x >= cx && x <= cx + cw && y >= cy && y <= cy + ch;
        return {x: frame.left - cx + x, y: frame.top - cy + y, inside};
    }""", [lon, lat])


def settle(page, ms=700):
    page.wait_for_timeout(ms)


def wait_for_map(page):
    page.wait_for_selector("#map .choroplethlocation", timeout=30000)
    page.wait_for_function("window.mapDrawn === true", timeout=30000)
    settle(page, 800)


def click_view(page, name):
    page.locator(f'[data-view="{name}"]').click()
    settle(page)


def go_to_year_with_slider(page, year):
    """Click the slider rail at the position of `year` (a real user action)."""
    rail = page.locator(".slider-rail-rect").bounding_box()
    fraction = (year - 1995) / (2024 - 1995)
    page.mouse.click(rail["x"] + 8 + fraction * (rail["width"] - 16), rail["y"] + rail["height"] / 2)
    settle(page, 900)


def current_year(page):
    return page.evaluate("""() => { const s = document.getElementById('map')._fullLayout.sliders[0];
        return Number(s.steps[s.active].label); }""")


def press_play(page, seconds):
    """Play for `seconds`, then Pause (the same button)."""
    page.locator("[data-play]").click()
    page.wait_for_timeout(int(seconds * 1000))
    page.locator("[data-play]").click()
    settle(page, 900)


def theme_colors(page):
    """What the page is actually painting right now."""
    return page.evaluate("""() => {
        const fills = new Set();
        document.querySelectorAll('#map .choroplethlocation').forEach(e => fills.add(getComputedStyle(e).fill));
        const legend = [];
        document.querySelectorAll('#map .legend .traces .legendpoints path').forEach(e => legend.push(getComputedStyle(e).fill));
        const land = document.querySelector('#map .geo .layer.land path');
        return {fills: Array.from(fills), legend,
                land: land ? getComputedStyle(land).fill : null,
                body: getComputedStyle(document.body).backgroundColor,
                dataTheme: document.documentElement.getAttribute('data-theme')}; }""")


def colors_match(page, mode):
    theme = THEMES[mode]
    painted = theme_colors(page)
    allowed = {hex_to_rgb(c) for c in tier_colors(theme)}
    problems = []
    if painted["dataTheme"] != mode:
        problems.append(f"data-theme={painted['dataTheme']}")
    if painted["body"] != hex_to_rgb(theme["surface"]):
        problems.append(f"body {painted['body']}")
    if painted["land"] != hex_to_rgb(theme["land"]):
        problems.append(f"land {painted['land']}")
    stray = [f for f in painted["fills"] if f not in allowed]
    if stray:
        problems.append(f"country fills not in the {mode} ramp: {stray}")
    if painted["legend"] != [hex_to_rgb(c) for c in tier_colors(theme)]:
        problems.append(f"legend {painted['legend']}")
    return problems


def legend_entries(page):
    return page.evaluate("""() => Array.from(document.querySelectorAll('#map .legend .traces .legendtext'))
        .map(e => e.textContent)""")


# --- the tests ------------------------------------------------------------------

def test_csp_and_console(browser, scheme):
    problems = []
    context = browser.new_context(color_scheme=scheme, accept_downloads=True,
                                  viewport={"width": 1280, "height": 1000})
    context.add_init_script(COLLECT_VIOLATIONS)
    page = context.new_page()
    page.on("console", lambda m: problems.append(f"console.{m.type}: {m.text[:150]}")
            if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: problems.append(f"pageerror: {str(e)[:150]}"))
    page.on("response", lambda r: problems.append(f"HTTP {r.status} {r.url}") if r.status >= 400 else None)
    elsewhere = []
    page.on("request", lambda r: elsewhere.append(r.url[:100])
            if not r.url.startswith((BASE, "blob:", "data:")) else None)
    page.goto(BASE + "/index.html")
    wait_for_map(page)
    first = page.evaluate("document.head.firstElementChild.outerHTML.slice(0, 50)")
    check(f"[{scheme}] CSP <meta> is first in <head>", first.startswith('<meta http-equiv="Content-Security-Policy"'))
    # Everything a visitor can do.
    box = page.locator("#map").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.wheel(0, -300)
    settle(page)
    click_view(page, "europe")
    click_view(page, "world")
    go_to_year_with_slider(page, 2010)
    press_play(page, 2)
    page.locator("[data-play]").click()          # Play, then move the slider while playing
    page.wait_for_timeout(800)
    go_to_year_with_slider(page, 2015)
    page.locator("[data-play]").click() if page.locator("[data-play]").get_attribute("aria-pressed") == "true" else None
    settle(page)
    for button in ["dark", "light", "system"]:
        page.locator(f'[data-theme-button="{button}"]').click()
        settle(page, 300)
    page.locator("#map").hover()
    with page.expect_download(timeout=20000):
        page.locator('[data-title="Download plot as a PNG"]').click()
    with page.expect_download(timeout=20000):
        page.get_by_text("Download the data (CSV)").click()
    settle(page)
    violations = page.evaluate("window.__csp")
    check(f"[{scheme}] 0 CSP violations", not violations, "; ".join(violations))
    check(f"[{scheme}] 0 console errors / failed requests", not problems, "; ".join(problems))
    check(f"[{scheme}] 0 requests to other sites", not elsewhere, "; ".join(elsewhere))
    control = context.new_page()
    control.goto(BASE + "/tampered.html")
    control.wait_for_timeout(2500)
    blocked = control.evaluate("window.__csp")
    check(f"[{scheme}] negative control: unhashed script is blocked", blocked, "; ".join(blocked))
    toolbar = page.eval_on_selector_all(".modebar-btn", "els => els.map(e => e.getAttribute('data-title'))")
    check(f"[{scheme}] toolbar is PNG download + reset only", toolbar == ["Download plot as a PNG", "Reset"], str(toolbar))
    context.close()


def test_legend_every_year(page):
    missing = []
    for year in range(1995, 2025):
        page.evaluate("(y) => Plotly.animate('map', [String(y)], {mode: 'immediate', frame: {duration: 0, redraw: true}, transition: {duration: 0}})", year)
        page.wait_for_timeout(150)
        entries = legend_entries(page)
        if entries != TIER_ORDER:
            missing.append(f"{year}: {entries}")
    check("legend has the 4 entries in all 30 years", not missing, "; ".join(missing[:3]))
    go_to_year_with_slider(page, 2024)


def test_views(page):
    click_view(page, "europe")
    check("Europe sets the whole view (scale, centre)", same_view(view(page), preset("europe")), str(view(page)))
    outside = []
    for place, (lon, lat) in EUROPE_MUST_SHOW.items():
        if not screen_point(page, lon, lat)["inside"]:
            outside.append(place)
    check("Europe view shows Iceland, North Cape, Portugal, Cyprus, eastern Turkey", not outside, f"outside: {outside}")
    click_view(page, "world")
    check("World resets the whole view", same_view(view(page), preset("world")) and abs(view(page)["rotation"]) < 1e-3,
          str(view(page)))
    go_to_year_with_slider(page, 2024)
    page.locator("[data-play]").click()
    page.wait_for_timeout(2200)
    year = current_year(page)
    page.locator("[data-play]").click()
    settle(page)
    check("Play at the last year restarts from 1995", 1995 <= year <= 1999, f"year after 2.2 s: {year}")
    go_to_year_with_slider(page, 2024)


def test_clamp(page):
    click_view(page, "world")
    box = page.locator("#map .geo").first.bounding_box()
    middle = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.move(*middle)
    for _ in range(50):
        page.mouse.wheel(0, 300)
        page.wait_for_timeout(20)
    settle(page, 1000)
    check("scroll out 50x: stays at World", same_view(view(page), preset("world")), str(view(page)))
    page.evaluate("window.scrollTo(0, 0)")    # at World the wheel scrolls the page
    settle(page, 300)

    before = view(page)
    page.mouse.move(*middle)
    page.mouse.down()
    page.mouse.move(middle[0] + 250, middle[1] + 100, steps=8)
    page.mouse.up()
    settle(page)
    check("drag at World scale does nothing", same_view(view(page), before), str(view(page)))

    point = screen_point(page, *BALKANS)
    page.mouse.move(point["x"], point["y"])
    for _ in range(6):
        page.mouse.wheel(0, -300)
        page.wait_for_timeout(120)
    settle(page, 1000)
    zoomed = view(page)
    near = abs(zoomed["lon"] - BALKANS[0]) < 25 and abs(zoomed["lat"] - BALKANS[1]) < 20
    check("zoom into the Balkans", zoomed["scale"] > 3 and near, str(zoomed))

    press_play(page, 2.5)
    check("Play keeps the zoomed view", same_view(view(page), zoomed), str(view(page)))
    go_to_year_with_slider(page, 2001)
    check("slider scrub keeps the zoomed view", same_view(view(page), zoomed) and current_year(page) == 2001,
          f"{view(page)} year {current_year(page)}")

    page.mouse.move(*middle)
    page.mouse.down(button="right")
    page.mouse.move(middle[0] + 150, middle[1] + 60, steps=8)
    page.mouse.up(button="right")
    settle(page)
    check("zoomed: dragging with the right button does not pan", same_view(view(page), zoomed), str(view(page)))
    page.keyboard.press("Escape")             # close a context menu, if the browser opened one

    # The page can miss a release (e.g. to a menu). Simulate it: the next
    # pointerup is stopped before the map's own code sees it.
    page.evaluate("""window.addEventListener('pointerup',
        function (e) { e.stopImmediatePropagation(); }, { capture: true, once: true })""")
    page.mouse.move(*middle)
    page.mouse.down()
    page.mouse.move(middle[0] + 40, middle[1] + 20, steps=4)
    page.mouse.up()
    settle(page)
    dragged = view(page)
    page.mouse.move(middle[0] + 200, middle[1] + 80, steps=8)
    settle(page)
    check("zoomed: after a missed release, the map does not follow the mouse",
          not same_view(dragged, zoomed) and same_view(view(page), dragged), f"{dragged} -> {view(page)}")

    # Push against the bounds with many ordinary drags, all inside the
    # window (Firefox delivers no mouse events once the pointer leaves it).
    box = page.locator("#map .geo").first.bounding_box()
    start = (box["x"] + box["width"] * 0.3, box["y"] + box["height"] * 0.3)
    start_sampler(page)
    for _ in range(12):
        page.mouse.move(*start)
        page.mouse.down()
        page.mouse.move(start[0] + box["width"] * 0.4, start[1] + box["height"] * 0.4, steps=8)
        page.mouse.up()
        page.wait_for_timeout(150)
    settle(page, 1000)
    sampled = stop_sampler(page)
    after = view(page)
    check("zoomed: dragging pans but never leaves the world or rotates (every frame)",
          not sampled["violations"] and after["lon"] != zoomed["lon"] and abs(after["rotation"]) < 1e-9,
          f"{sampled['frames']} frames, violations {sampled['violations'][:3]}, view {after}")

    click_view(page, "europe")
    check("Europe after zoom + drag: exact preset", same_view(view(page), preset("europe")), str(view(page)))
    click_view(page, "world")
    check("World after that: exact preset", same_view(view(page), preset("world")), str(view(page)))
    before = view(page)
    page.mouse.move(*middle)
    page.mouse.down()
    page.mouse.move(middle[0] - 300, middle[1] - 120, steps=8)
    page.mouse.up()
    settle(page)
    check("drag at World scale still does nothing afterwards", same_view(view(page), before), str(view(page)))
    go_to_year_with_slider(page, 2024)


# --- per-frame view checks ------------------------------------------------------
#
# On every animation frame, inspect the projection that is actually drawn:
#   - scale never below World; rotation always [0, 0, 0] (so nothing wraps);
#   - no wrap: along horizontal scans the on-map longitudes only increase;
#   - when panned (not at World scale, axis not centred), anything drawn at
#     the frame's top / bottom lies within 87 N / 60 S (the outer bounds,
#     margin included); a centred or World view is fixed, not panned;
#   - at World scale the map is exactly centred;
#   - otherwise the frame goes past the world's edge by at most the margin
#     (PAN_MARGINS: 12% of the width / max 20 deg, 8% of the height / max
#     2 deg), measured where the map is widest in view (the visible
#     latitude closest to the equator);
#     or, if the map cannot fill the frame even with the margin, it is
#     centred along that axis.
SAMPLER = """
window.__margins = __MARGINS__;
window.__view = {frames: 0, minScale: Infinity, violations: [], running: false};
window.__viewCheck = function () {
  const gd = document.getElementById('map');
  const sp = gd && gd._fullLayout && gd._fullLayout.geo && gd._fullLayout.geo._subplot;
  if (!sp || !sp.projection) return;
  const p = sp.projection, c = sp.clipRect.node(), v = window.__view, M = window.__margins;
  const X = +c.getAttribute('x'), Y = +c.getAttribute('y'), W = +c.getAttribute('width'), H = +c.getAttribute('height');
  const scale = p.scale() / sp.fitScale, r = p.rotate();
  v.frames++; v.minScale = Math.min(v.minScale, scale);
  const add = (text) => { if (v.violations.length < 20) v.violations.push(text); };
  if (scale < 1 - 1e-6) add('scale ' + scale.toFixed(4) + ' below World');
  if (Math.abs(r[0]) > 1e-9 || Math.abs(r[1]) > 1e-9 || Math.abs(r[2]) > 1e-9) add('rotated ' + r.map(x => x.toFixed(3)));
  const onMap = (x, y) => {
    const ll = p.invert([x, y]);
    if (!ll || !isFinite(ll[0]) || !isFinite(ll[1])) return null;
    const back = p(ll);
    if (!back || Math.abs(back[0] - x) > 1.5 || Math.abs(back[1] - y) > 1.5) return null;
    if (ll[0] < -180 || ll[0] > 180) return null;
    return ll;
  };
  // margins (or centring) along each axis
  const tol = 1.5, world = scale <= 1.0001;
  const pxPerLon = Math.abs(p([1, 0])[0] - p([0, 0])[0]);
  const pxNorth = Math.abs(p([0, 85])[1] - p([0, 85 + M.y_cap_lat])[1]);
  const pxSouth = Math.abs(p([0, -58 - M.y_cap_lat])[1] - p([0, -58])[1]);
  const mX = world ? 0 : Math.min(M.x_fraction * W, M.x_cap_lon * pxPerLon);
  const mY = world ? 0 : Math.min(M.y_fraction * H, pxNorth, pxSouth);
  const yN = p([0, 85])[1], yS = p([0, -58])[1];
  const clampLat = (lat) => Math.min(85, Math.max(-58, lat));
  const latTop = clampLat(p.invert([X + W / 2, Y])[1]), latBottom = clampLat(p.invert([X + W / 2, Y + H])[1]);
  const widest = (latTop > 0 && latBottom < 0) ? 0 : (Math.abs(latTop) < Math.abs(latBottom) ? latTop : latBottom);
  const left = p([-179.999, widest])[0], right = p([179.999, widest])[0];
  const hCentred = Math.abs((p([-179.999, 0])[0] + p([179.999, 0])[0]) / 2 - (X + W / 2)) < tol;
  const vCentred = Math.abs((yN + yS) / 2 - (Y + H / 2)) < tol;
  const s = ' (scale ' + scale.toFixed(2) + ')';
  if (world) {
    if (!hCentred || !vCentred) add('World view not centred' + s);
  } else {
    if (right - left >= W - 2 * mX) {
      if (X < left - mX - tol) add('left edge ' + (left - X).toFixed(1) + ' px past -180 (margin ' + mX.toFixed(1) + ')' + s);
      if (X + W > right + mX + tol) add('right edge ' + (X + W - right).toFixed(1) + ' px past +180 (margin ' + mX.toFixed(1) + ')' + s);
    } else if (!hCentred) { add('map narrower than frame + margins but not centred' + s); }
    if (yS - yN >= H - 2 * mY) {
      if (Y < yN - mY - tol) add('top ' + (yN - Y).toFixed(1) + ' px past 85N (margin ' + mY.toFixed(1) + ')' + s);
      if (Y + H > yS + mY + tol) add('bottom ' + (Y + H - yS).toFixed(1) + ' px past 58S (margin ' + mY.toFixed(1) + ')' + s);
      for (let i = 0; i <= 24; i++) {          // panned vertically: outer latitude bounds
        for (const [x, y] of [[X + W * i / 24, Y + 0.5], [X + W * i / 24, Y + H - 0.5]]) {
          const ll = onMap(x, y);
          if (ll && (ll[1] > 85 + M.y_cap_lat + 0.01 || ll[1] < -58 - M.y_cap_lat - 0.01)) add('beyond the latitude bounds: ' + ll[1].toFixed(2) + s);
        }
      }
    } else if (!vCentred) { add('map shorter than frame + margins but not centred' + s); }
  }
  // no wrap
  for (let row = 1; row <= 5; row++) {
    const y = Y + H * row / 6; let previous = null;
    for (let i = 0; i <= 40; i++) {
      const ll = onMap(X + W * i / 40, y); if (!ll) continue;
      if (previous !== null && ll[0] < previous - 1e-6) { add('wrap: longitude jumps back at row ' + row); break; }
      previous = ll[0];
    }
  }
};
window.__viewLoop = function () { if (!window.__view.running) return; window.__viewCheck(); requestAnimationFrame(window.__viewLoop); };
""".replace("__MARGINS__", json.dumps(PAN_MARGINS))


def start_sampler(page):
    page.evaluate("() => { if (!window.__viewLoop) {" + SAMPLER + "} }")
    page.evaluate("() => { window.__view = {frames: 0, minScale: Infinity, violations: [], running: true}; requestAnimationFrame(window.__viewLoop); }")


def stop_sampler(page):
    return page.evaluate("() => { window.__view.running = false; window.__viewCheck(); return window.__view; }")


def set_zoom(page, scale, lon=0.0, lat=20.0):
    """Put the view at a zoom level through Plotly (the safety net limits it)."""
    page.evaluate("(a) => Plotly.relayout('map', {'geo.projection.scale': a[0], 'geo.center.lon': a[1], "
                  "'geo.center.lat': a[2], 'geo.projection.rotation.lon': 0})", [scale, lon, lat])
    settle(page, 900)


DIRECTIONS = {"right": (1, 0), "left": (-1, 0), "up": (0, -1), "down": (0, 1),
              "up-right": (1, -1), "up-left": (-1, -1), "down-right": (1, 1), "down-left": (-1, 1)}


def hard_drags(page, direction, repeats=3):
    """Drag hard in one direction, several times, always inside the window."""
    box = page.locator("#map .geo").first.bounding_box()
    dx, dy = DIRECTIONS[direction]
    for _ in range(repeats):
        start = (box["x"] + box["width"] * (0.5 - 0.35 * dx), box["y"] + box["height"] * (0.5 - 0.35 * dy))
        end = (box["x"] + box["width"] * (0.5 + 0.35 * dx), box["y"] + box["height"] * (0.5 + 0.35 * dy))
        page.mouse.move(*start)
        page.mouse.down()
        page.mouse.move(*end, steps=10)
        page.mouse.up()


def wheel_burst(page, count, delta):
    """`count` wheel events with no pauses (a fast burst), at the map's centre."""
    box = page.locator("#map .geo").first.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    for _ in range(count):
        page.mouse.wheel(0, delta)


def drag_and_wheel_checks(page, label, zooms=(2, 4, 8), directions=tuple(DIRECTIONS)):
    """(a) hard drags at several zoom levels, (b) wheel-out bursts; every frame checked."""
    for zoom in zooms:
        set_zoom(page, zoom)
        start_sampler(page)
        bad_directions = []
        for direction in directions:
            before = len(page.evaluate("window.__view.violations"))
            hard_drags(page, direction)
            settle(page, 300)
            if len(page.evaluate("window.__view.violations")) > before:
                bad_directions.append(direction)
        sampled = stop_sampler(page)
        check(f"{label}: zoom {zoom}x, hard drags {'/'.join(directions) if len(directions) < 8 else 'in 8 directions'}: "
              f"inside the world, no wrap, no rotation, every frame",
              not sampled["violations"] and sampled["frames"] > 20,
              f"{sampled['frames']} frames; bad: {bad_directions}; {sampled['violations'][:3]}")

    click_view(page, "world")
    start_sampler(page)
    wheel_burst(page, 60, 120)
    settle(page, 800)
    sampled = stop_sampler(page)
    check(f"{label}: burst of 60 wheel-outs at World: scale never below World on any frame",
          sampled["minScale"] >= 1 - 1e-6 and not sampled["violations"] and sampled["frames"] > 5,
          f"{sampled['frames']} frames, min scale {sampled['minScale']:.4f}, {sampled['violations'][:2]}")

    set_zoom(page, 1.3)
    start_sampler(page)
    wheel_burst(page, 60, 120)
    settle(page, 800)
    sampled = stop_sampler(page)
    check(f"{label}: burst of 60 wheel-outs from 1.3x: never below World, ends at World",
          sampled["minScale"] >= 1 - 1e-6 and not sampled["violations"] and same_view(view(page), preset("world")),
          f"min scale {sampled['minScale']:.4f}, end {view(page)}, {sampled['violations'][:2]}")


EDGE_COUNTRIES = {  # bounding boxes: lon west, lon east, lat south, lat north
    "New Zealand": (166.4, 178.6, -47.3, -34.4),
    "Japan": (122.9, 145.9, 24.0, 45.6),
}


def bring_into_view(page, lon, lat):
    """As a user would: scroll to 2x on the place, then drag it to the middle."""
    click_view(page, "world")
    point = screen_point(page, lon, lat)
    page.mouse.move(point["x"], point["y"])
    for _ in range(5):                        # 5 x 2^(100 x 0.002) = exactly 2x
        page.mouse.wheel(0, -100)
        page.wait_for_timeout(60)
    settle(page, 500)
    box = page.locator("#map .geo").first.bounding_box()
    middle = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    for _ in range(2):                        # drag the place towards the middle
        point = screen_point(page, lon, lat)
        page.mouse.move(point["x"], point["y"])
        page.mouse.down()
        page.mouse.move(*middle, steps=10)
        page.mouse.up()
        settle(page, 300)


def test_edge_countries(page, label):
    """New Zealand and Japan, near the antimeridian, fully and comfortably in view at 2x."""
    for name, (west, east, south, north) in EDGE_COUNTRIES.items():
        bring_into_view(page, (west + east) / 2, (south + north) / 2)
        scale = view(page)["scale"]
        frame = page.evaluate("""() => { const sp = document.getElementById('map')._fullLayout.geo._subplot;
            const c = sp.clipRect.node(), f = sp.framework.node().getBoundingClientRect();
            const x = +c.getAttribute('x'), y = +c.getAttribute('y');
            return [f.left, f.top, f.left + (+c.getAttribute('width')), f.top + (+c.getAttribute('height'))]; }""")
        inset = 0.05 * (frame[2] - frame[0])
        corners = [screen_point(page, lon, lat) for lon in (west, east) for lat in (south, north)]
        clear = all(frame[0] + inset <= c["x"] <= frame[2] - inset and frame[1] + inset <= c["y"] <= frame[3] - inset
                    for c in corners)
        gaps = {"west": min(c["x"] for c in corners) - frame[0], "east": frame[2] - max(c["x"] for c in corners),
                "north": min(c["y"] for c in corners) - frame[1], "south": frame[3] - max(c["y"] for c in corners)}
        check(f"{label}: {name} fully in view at 2x, at least 5% of the width from every edge",
              clear and abs(scale - 2) < 0.01,
              f"scale {scale:.3f}, gaps to frame edges (px) "
              + ", ".join(f"{k} {v:.0f}" for k, v in gaps.items()) + f", required {inset:.0f}")


def test_edge_background(page, label):
    """Past the world's edge: only clean background (no slivers, no duplicated land).

    Zoom to 2x near the edge, drag hard towards it until the margin stops the
    view, screenshot the map and check every pixel beyond the drawn outline
    (x of +-180 degrees at that row's latitude, plus 3 px for antialiasing)
    is exactly the background colour (the legend's own box is skipped: it
    may sit over the margin and is not map content).
    """
    from io import BytesIO

    from PIL import Image

    for side, (lon, lat), drag in [("right (+180, New Zealand side)", (170, -35), "left"),
                                   ("left (-180, Alaska side)", (-165, 60), "right")]:
        click_view(page, "world")
        point = screen_point(page, lon, lat)
        page.mouse.move(point["x"], point["y"])
        for _ in range(5):
            page.mouse.wheel(0, -100)
            page.wait_for_timeout(60)
        settle(page, 400)
        hard_drags(page, drag, repeats=4)
        settle(page, 500)
        page.mouse.move(2, 2)                 # no tooltip over the map
        settle(page, 300)
        edge_lon = 179.999 if drag == "left" else -179.999
        rows = page.evaluate("""(edgeLon) => {
            const sp = document.getElementById('map')._fullLayout.geo._subplot, p = sp.projection;
            const c = sp.clipRect.node(), f = sp.framework.node().getBoundingClientRect();
            const X = +c.getAttribute('x'), Y = +c.getAttribute('y'), W = +c.getAttribute('width'), H = +c.getAttribute('height');
            const out = [];
            for (let i = 2; i < 60; i++) {
                const y = Y + H * i / 60, ll = p.invert([X + W / 2, y]);
                if (!ll) continue;
                const lat = Math.max(-89.9, Math.min(89.9, ll[1]));
                out.push({y: f.top + (y - Y), edge: f.left + (p([edgeLon, lat])[0] - X)});
            }
            return {rows: out, frame: [f.left, f.top, f.left + W, f.top + H],
                    surface: getComputedStyle(document.body).backgroundColor}; }""", edge_lon)
        frame = rows["frame"]
        # The legend may sit over the empty margin (bottom-left at wide
        # widths): its own pixels are not map content, so its box is skipped.
        legend = page.evaluate("""() => { const b = document.querySelector('#map .legend').getBoundingClientRect();
            return [b.left - 2, b.top - 2, b.right + 2, b.bottom + 2]; }""")
        surface = tuple(int(v) for v in re.findall(r"\d+", rows["surface"])[:3])
        image = Image.open(BytesIO(page.screenshot())).convert("RGB")
        scale_x = image.width / page.viewport_size["width"]
        bad, beyond_px = 0, 0
        for row in rows["rows"]:
            if drag == "left":
                xs = range(int(row["edge"] + 3), int(frame[2]) - 1)
            else:
                xs = range(int(frame[0]) + 1, int(row["edge"] - 3))
            for x in xs:
                if legend[0] <= x <= legend[2] and legend[1] <= row["y"] <= legend[3]:
                    continue
                beyond_px += 1
                pixel = image.getpixel((int(x * scale_x), int(row["y"] * scale_x)))
                if max(abs(a - b) for a, b in zip(pixel, surface)) > 2:
                    bad += 1
        check(f"{label}: past the {side} edge only clean background",
              beyond_px > 200 and bad == 0,
              f"{beyond_px} pixels beyond the outline checked, {bad} not background (expected {surface})")


def test_view_limits(browser, scheme):
    """(a) + (b), then (c): the same while Play runs and after a theme switch."""
    context = browser.new_context(color_scheme=scheme, viewport={"width": 1280, "height": 1000})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)[:120]))
    page.goto(BASE + "/index.html")
    wait_for_map(page)
    drag_and_wheel_checks(page, f"[{scheme}]")
    test_edge_countries(page, f"[{scheme}]")
    test_edge_background(page, f"[{scheme}]")

    go_to_year_with_slider(page, 1995)
    page.locator("[data-play]").click()                   # Play runs during the next checks
    drag_and_wheel_checks(page, f"[{scheme}] during Play", zooms=(4,), directions=("right", "up-left", "down"))
    playing = page.locator("[data-play]").get_attribute("aria-pressed")
    if playing == "true":
        page.locator("[data-play]").click()
    settle(page)

    other = "dark" if scheme == "light" else "light"
    page.locator(f'[data-theme-button="{other}"]').click()
    settle(page)
    drag_and_wheel_checks(page, f"[{scheme}] after switching to {other}", zooms=(2, 8),
                          directions=("left", "down-right", "up"))
    check(f"[{scheme}] no page errors during the view checks", not errors, "; ".join(errors[:3]))
    context.close()


def test_page_scroll(browser):
    """The wheel over the map: the page scrolls when the map has nothing to zoom."""
    context = browser.new_context(viewport={"width": 1280, "height": 600})
    page = context.new_page()
    page.goto(BASE + "/index.html")
    wait_for_map(page)

    def scroll_y():
        return page.evaluate("window.scrollY")

    def mouse_to_map():
        """The map centred in the window, the mouse in its middle."""
        page.evaluate("document.getElementById('map').scrollIntoView({block: 'center'})")
        settle(page, 600)
        box = page.locator("#map .geo").first.bounding_box()
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)

    mouse_to_map()
    before = scroll_y()
    page.mouse.wheel(0, 150)
    settle(page, 800)
    check("World: scrolling down over the map scrolls the page, the map stays at World",
          scroll_y() > before + 50 and same_view(view(page), preset("world")), f"scrollY {before} -> {scroll_y()}")

    mouse_to_map()
    before = scroll_y()
    page.mouse.wheel(0, -300)
    settle(page, 800)
    check("World: scrolling up zooms the map in, the page stays",
          view(page)["scale"] > 1.2 and scroll_y() == before, f"{view(page)}, scrollY {before} -> {scroll_y()}")
    for _ in range(12):                       # one continuous scroll, well past World
        page.mouse.wheel(0, 150)
        page.wait_for_timeout(40)
    settle(page, 100)
    stopped = scroll_y()
    check("a scroll that zooms out to World does not run on into the page",
          stopped == before and same_view(view(page), preset("world")), f"scrollY {before} -> {stopped}, {view(page)}")
    settle(page, 600)
    page.mouse.wheel(0, 150)
    settle(page, 800)
    check("after a pause, scrolling down scrolls the page again", scroll_y() > before + 50,
          f"scrollY {before} -> {scroll_y()}")
    context.close()


def test_pinch(browser):
    """Edge only (touch through the DevTools protocol): two-finger pinch."""
    context = browser.new_context(viewport={"width": 1280, "height": 1000}, has_touch=True)
    page = context.new_page()
    page.goto(BASE + "/index.html")
    wait_for_map(page)
    cdp = context.new_cdp_session(page)
    box = page.locator("#map .geo").first.bounding_box()
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    def pinch(start_gap, end_gap, steps=12):
        def points(gap):
            return [{"x": cx - gap / 2, "y": cy, "id": 1}, {"x": cx + gap / 2, "y": cy, "id": 2}]
        cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": points(start_gap)})
        for i in range(1, steps + 1):
            gap = start_gap + (end_gap - start_gap) * i / steps
            cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": points(gap)})
        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        settle(page, 600)

    start_sampler(page)
    pinch(100, 400)
    zoomed = view(page)["scale"]
    pinch(400, 40)
    pinch(400, 40)
    sampled = stop_sampler(page)
    check("[touch] pinch out zooms in; pinch in stops at World; every frame inside the world",
          zoomed > 2 and sampled["minScale"] >= 1 - 1e-6 and not sampled["violations"]
          and same_view(view(page), preset("world")),
          f"after pinch-out {zoomed:.2f}x, min {sampled['minScale']:.4f}, end {view(page)}, {sampled['violations'][:2]}")
    context.close()


PHONE = {"viewport": {"width": 412, "height": 915}, "device_scale_factor": 2.625,
         "is_mobile": True, "has_touch": True}


def point_inside(page, iso):
    """A screen point inside the country's shape (not just its bounding box), or None."""
    return page.evaluate("""(iso) => {
        for (const el of document.querySelectorAll('#map .choroplethlocation')) {
            if (!el.__data__ || el.__data__.loc !== iso) continue;
            const b = el.getBoundingClientRect(), toLocal = el.getScreenCTM().inverse();
            for (let fx = 0.3; fx <= 0.7; fx += 0.05) for (let fy = 0.3; fy <= 0.7; fy += 0.05) {
                const x = b.x + b.width * fx, y = b.y + b.height * fy;
                if (x < 0 || y < 0 || x > innerWidth || y > innerHeight) continue;
                if (el.isPointInFill(new DOMPoint(x, y).matrixTransform(toLocal))) return [x, y];
            }
        }
        return null; }""", iso)


def tooltip_text(page):
    shown = page.locator(".hoverlayer .hovertext")
    return shown.first.text_content() if shown.count() else None


def touch_drag(cdp, start, end, steps=10):
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": start[0], "y": start[1]}]})
    for i in range(1, steps + 1):
        x = start[0] + (end[0] - start[0]) * i / steps
        y = start[1] + (end[1] - start[1]) * i / steps
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y}]})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})


def tap_view(page, name):
    """Phone tests use touch only. A mouse click would leave an emulated mouse
    cursor on the button, and Chromium moves hover back to that cursor after
    every touch tap, which closes the map's tooltip. A phone has no cursor."""
    page.locator(f'[data-view="{name}"]').tap()
    settle(page)


def test_touch_tap(browser):
    """Edge only (Playwright's phone emulation is Chromium-only): Android-like
    phone, real touch taps. A tap on a country shows its tooltip at World
    scale and zoomed in; a tap on the sea or outside the map closes it. A
    one-finger swipe at World scrolls the page; zoomed in it pans the map and
    opens no tooltip."""
    context = browser.new_context(**PHONE)
    page = context.new_page()
    page.goto(BASE + "/index.html")
    wait_for_map(page)
    cdp = context.new_cdp_session(page)
    for zoom in (1, 2, 4):
        label = "World" if zoom == 1 else f"{zoom}x"
        if zoom == 1:
            tap_view(page, "world")
        else:
            set_zoom(page, zoom, lon=10, lat=50)
        page.locator("#map").scroll_into_view_if_needed()
        settle(page, 400)
        point = point_inside(page, "DEU")
        if point is None:
            check(f"[phone] {label}: tap on Germany shows its tooltip", False, "no point on Germany")
            continue
        page.touchscreen.tap(*point)
        # Poll: on a busy machine the tooltip waits for the frame after the tap,
        # which can sit behind a map redraw. The time taken is reported.
        started = time.perf_counter()
        text = ""
        while time.perf_counter() - started < 3:
            text = tooltip_text(page) or ""
            if text:
                break
            page.wait_for_timeout(50)
        waited = time.perf_counter() - started
        settle(page, 300)
        check(f"[phone] {label}: tap on Germany shows its tooltip",
              text.startswith("Germany, 2024") and "Essentials" in text,
              f"{text[:40] or 'no tooltip'} after {waited:.2f} s")
        sea = screen_point(page, -30.0, 45.0) if zoom == 1 else screen_point(page, 4.0, 55.0)  # Atlantic / North Sea
        page.touchscreen.tap(sea["x"], sea["y"])
        settle(page, 500)
        check(f"[phone] {label}: tap on the sea closes it", tooltip_text(page) is None, tooltip_text(page) or "")
        page.touchscreen.tap(*point)
        settle(page, 500)
        caption = page.locator("h1").first.bounding_box()
        page.touchscreen.tap(caption["x"] + 5, caption["y"] + caption["height"] / 2)
        settle(page, 500)
        check(f"[phone] {label}: tap outside the map closes it", tooltip_text(page) is None, tooltip_text(page) or "")

    # World: a one-finger swipe up scrolls the page, the map stays at World.
    tap_view(page, "world")
    page.evaluate("window.scrollTo(0, 0)")
    settle(page, 400)
    box = page.locator("#map .geo").first.bounding_box()
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    touch_drag(cdp, (cx, cy + 60), (cx, cy - 140))
    settle(page, 600)
    scrolled = page.evaluate("window.scrollY")
    check("[phone] World: a one-finger swipe scrolls the page, the map stays at World",
          scrolled > 50 and same_view(view(page), preset("world")), f"scrollY {scrolled}, view {view(page)}")

    # Zoomed: a one-finger drag pans the map, the page does not scroll, no tooltip.
    set_zoom(page, 4, lon=10, lat=50)
    page.locator("#map").scroll_into_view_if_needed()
    settle(page, 400)
    sea = screen_point(page, 4.0, 55.0)
    page.touchscreen.tap(sea["x"], sea["y"])  # make sure no tooltip is open
    settle(page, 300)
    before, scroll_before = view(page), page.evaluate("window.scrollY")
    box = page.locator("#map .geo").first.bounding_box()
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    touch_drag(cdp, (cx + 60, cy), (cx - 60, cy))
    settle(page, 600)
    after, scroll_after = view(page), page.evaluate("window.scrollY")
    check("[phone] 4x: a one-finger drag pans the map, not the page, and opens no tooltip",
          after["lon"] > before["lon"] + 1 and abs(scroll_after - scroll_before) < 1 and tooltip_text(page) is None,
          f"lon {before['lon']:.2f} -> {after['lon']:.2f}, scrollY {scroll_before} -> {scroll_after}, "
          f"tooltip {tooltip_text(page)!r}")
    context.close()


def test_layout(browser):
    for width in (375, 768, 1280):
        context = browser.new_context(viewport={"width": width, "height": 900})
        page = context.new_page()
        page.goto(BASE + "/index.html")
        wait_for_map(page)
        page.locator("#map").hover()
        settle(page, 400)
        boxes = page.evaluate("""() => {
            const box = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; };
            const r = s => { const e = document.querySelector(s); return e ? box(e) : null; };
            return {modebar: r('#map .modebar'), map: r('#map'), theme: r('header .segmented'),
                    tools: Array.from(document.querySelectorAll('.map-tools .segmented')).map(box)}; }""")

        def overlap(a, b):
            return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])

        clear = boxes["modebar"] is not None and not overlap(boxes["theme"], boxes["modebar"])
        for tool in boxes["tools"]:
            clear = clear and not overlap(tool, boxes["modebar"])
        left = boxes["tools"][0][0] - boxes["map"][0] < 40
        check(f"{width}px: World/Europe, Play and theme toggle clear of the toolbar; view buttons top-left",
              clear and left and len(boxes["tools"]) == 2, json.dumps(boxes))

        expected = min(620, max(360, round(0.75 * width)))
        height = round(boxes["map"][3] - boxes["map"][1])
        plotly_height = page.evaluate("document.getElementById('map')._fullLayout.height")
        check(f"{width}px: map height is clamp(360px, 75vw, 620px) = {expected}px",
              abs(height - expected) <= 1 and abs(plotly_height - expected) <= 1,
              f"div {height}px, Plotly {plotly_height}px")

        click_view(page, "world")
        outside = []
        for place, (lon, lat) in WORLD_MUST_SHOW.items():
            if not screen_point(page, lon, lat)["inside"]:
                outside.append(place)
        check(f"{width}px: World view shows the whole scope (Alaska to New Zealand, Chile)",
              not outside, f"outside: {outside}")
        legend = page.evaluate("""() => { const b = document.querySelector('#map .legend').getBoundingClientRect();
            return [b.left, b.top, b.right, b.bottom]; }""")
        covered = []
        for place, (lon, lat) in LEGEND_MUST_NOT_COVER.items():
            point = screen_point(page, lon, lat)
            if legend[0] <= point["x"] <= legend[2] and legend[1] <= point["y"] <= legend[3]:
                covered.append(place)
        frame_top = page.evaluate("""() => document.getElementById('map')._fullLayout.geo._subplot
            .framework.node().getBoundingClientRect().top""")
        above = width >= 1000 or legend[3] <= frame_top + 1
        check(f"{width}px: legend covers no in-scope country" + ("" if width >= 1000 else ", sits above the map"),
              not covered and above and len(legend_entries(page)) == 4,
              f"covered {covered}, legend {legend}, map top {frame_top}, entries {legend_entries(page)}")
        # Each entry fully visible: inside the map area, not overlapping another entry.
        items = page.evaluate("""() => Array.from(document.querySelectorAll('#map .legend .traces')).map(e => {
            const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; })""")
        map_box = boxes["map"]
        clipped = [i for i, b in enumerate(items)
                   if b[0] < map_box[0] - 1 or b[2] > map_box[2] + 1 or b[1] < map_box[1] - 1 or b[3] > map_box[3] + 1]
        # Real overlap only: more than 2 px in both directions. Firefox gives
        # each entry a 1-px edge, so neighbouring entries share one pixel.
        def real_overlap(a, b):
            return min(a[2], b[2]) - max(a[0], b[0]) > 2 and min(a[3], b[3]) - max(a[1], b[1]) > 2

        overlapping = [(i, j) for i in range(len(items)) for j in range(i + 1, len(items))
                       if real_overlap(items[i], items[j])]
        check(f"{width}px: all 4 legend entries fully visible (inside the map area, no overlaps)",
              len(items) == 4 and not clipped and not overlapping,
              f"clipped {clipped}, overlapping {overlapping}, items {items}")

        click_view(page, "europe")
        outside = []
        for place, (lon, lat) in EUROPE_MUST_SHOW.items():
            if not screen_point(page, lon, lat)["inside"]:
                outside.append(place)
        check(f"{width}px: Europe view shows Iceland, North Cape, Portugal, Cyprus, eastern Turkey",
              not outside, f"outside: {outside}")
        context.close()


def test_themes(browser):
    cases = [("system", "light", "light"), ("system", "dark", "dark"),
             ("light", "dark", "light"), ("dark", "light", "dark")]
    for choice, os_scheme, expected in cases:
        context = browser.new_context(color_scheme=os_scheme, viewport={"width": 1280, "height": 1000})
        page = context.new_page()
        page.goto(BASE + "/index.html")
        wait_for_map(page)
        page.locator(f'[data-theme-button="{choice}"]').click()
        settle(page)
        label = f"theme {choice} (OS {os_scheme})"
        steps = []

        def record(step):
            problems = colors_match(page, expected)
            steps.append((step, problems))

        record("after choosing")
        go_to_year_with_slider(page, 2003)
        record("after year change")
        press_play(page, 2)
        record("after Play")
        click_view(page, "europe")
        record("after Europe")
        click_view(page, "world")
        record("after World")
        bad = [f"{step}: {problems}" for step, problems in steps if problems]
        check(f"{label}: page, land, tiers and legend in {expected} colours throughout", not bad, "; ".join(bad))

        page.reload()
        wait_for_map(page)
        pressed = page.locator('[data-theme-button][aria-pressed="true"]').get_attribute("data-theme-button")
        check(f"{label}: choice remembered after reload", pressed == choice and not colors_match(page, expected),
              f"pressed={pressed}")
        context.close()


COUNT_REDRAWS = """
window.__redraws = 0;
const redrawTimer = setInterval(function () {
  const map = document.getElementById('map');
  if (map && map.on) {
    clearInterval(redrawTimer);
    map.on('plotly_afterplot', function () { window.__redraws += 1; });
  }
}, 1);
"""


def legend_size(page):
    """Width and height of the legend title and of the whole legend, in px."""
    return page.evaluate("""() => ['.legendtitletext', '.legend'].flatMap(s => {
        const b = document.querySelector('#map ' + s).getBoundingClientRect();
        return [Math.round(b.width), Math.round(b.height)]; })""")


def test_redraws(browser):
    """Every redraw projects all country outlines again, so there should be few."""
    for scheme, width in [("light", 1280), ("dark", 1280), ("light", 390), ("dark", 390)]:
        context = browser.new_context(color_scheme=scheme, viewport={"width": width, "height": 900})
        context.add_init_script(COUNT_REDRAWS)
        page = context.new_page()
        page.goto(BASE + "/index.html")
        wait_for_map(page)
        settle(page, 1000)
        legend = [legend_size(page)]
        counts = [page.evaluate("window.__redraws")]
        other = "dark" if scheme == "light" else "light"
        for button in (other, other):
            before = page.evaluate("window.__redraws")
            page.locator(f'[data-theme-button="{button}"]').click()
            settle(page)
            counts.append(page.evaluate("window.__redraws") - before)
        legend.append(legend_size(page))
        page.set_viewport_size({"width": 700, "height": 900})
        settle(page, 1200)
        page.set_viewport_size({"width": width, "height": 900})
        settle(page, 1200)
        legend.append(legend_size(page))
        check(f"[{scheme}] {width}px: at most 3 redraws on load, 1 for a new theme, 0 for the same theme",
              1 <= counts[0] <= 3 and counts[1:] == [1, 0], f"load, new, same: {counts}")
        # Up to 6 px: Firefox measures the legend 4 px wider or narrower from one
        # redraw to the next. A changed font size is far more (40 px).
        same_size = all(abs(a - b) <= 6 for later in legend[1:] for a, b in zip(legend[0], later))
        check(f"[{scheme}] {width}px: legend keeps its size after a theme change and a resize",
              same_size, f"load, theme, resize: {legend}")
        context.close()


def title_overflow(page):
    """How many px of the legend title stick out of the legend's box (0 = none).
    Plotly cuts off whatever does."""
    return page.evaluate("""() => {
        const title = document.querySelector('#map .legendtitletext').getBoundingClientRect();
        const box = document.querySelector('#map .legend rect.bg').getBoundingClientRect();
        return Math.max(0, Math.round(title.right - box.right)); }""")


def test_late_fonts(browser):
    """A first visit: the web fonts arrive only after the map has been drawn."""
    for width in (1280, 800, 390):
        context = browser.new_context(color_scheme="light", viewport={"width": width, "height": 900})
        page = context.new_page()
        held = []   # font requests, not answered until the map is there
        page.route("**/*.woff2", held.append)
        page.goto(BASE + "/index.html", wait_until="commit")
        wait_for_map(page)
        for request in held:
            request.continue_()
        page.wait_for_function("() => document.fonts.status === 'loaded'")
        settle(page, 1000)
        overflow = [title_overflow(page)]
        for button in ("dark", "light"):
            page.locator(f'[data-theme-button="{button}"]').click()
            settle(page)
            overflow.append(title_overflow(page))
        check(f"{width}px: legend title not cut off when the fonts arrive late",
              len(held) > 0 and overflow == [0, 0, 0],
              f"px cut off after load, dark, light: {overflow}; {len(held)} fonts held back")
        context.close()


def test_table(browser):
    """The values table: keyboard only, on a wide screen and on a phone."""
    for width in (1280, 375):
        context = browser.new_context(viewport={"width": width, "height": 900})
        page = context.new_page()
        page.goto(BASE + "/index.html")
        wait_for_map(page)
        reached = False
        for _ in range(30):
            page.keyboard.press("Tab")
            if page.evaluate("document.activeElement.matches('.data-table summary')"):
                reached = True
                break
        check(f"{width}px: Tab reaches the table's button", reached)
        page.keyboard.press("Enter")
        settle(page, 300)
        result = page.evaluate("""() => ({
            open: document.querySelector('.data-table').open,
            rows: document.querySelectorAll('.data-table tbody tr').length,
            mapped: document.querySelectorAll('#map .choroplethlocation').length,
            fits: document.documentElement.scrollWidth <= innerWidth})""")
        check(f"{width}px: Enter opens it, one row per mapped country, page not wider than the screen",
              result["open"] and result["rows"] == result["mapped"] > 0 and result["fits"], str(result))
        context.close()


def test_hover(page):
    point = page.evaluate("""() => {
        for (const el of document.querySelectorAll('#map .choroplethlocation')) {
            if (!el.__data__ || el.__data__.loc !== 'DEU') continue;
            const b = el.getBoundingClientRect(), toLocal = el.getScreenCTM().inverse();
            for (let fx = 0.3; fx <= 0.7; fx += 0.05) for (let fy = 0.3; fy <= 0.7; fy += 0.05) {
                const x = b.x + b.width * fx, y = b.y + b.height * fy;
                if (el.isPointInFill(new DOMPoint(x, y).matrixTransform(toLocal))) return [x, y];
            }
        }
        return null; }""")
    if point is None:
        check("hover: Germany tooltip", False, "no point on Germany")
        return
    page.mouse.move(*point)
    page.wait_for_selector(".hoverlayer .hovertext", timeout=5000)
    text = page.locator(".hoverlayer .hovertext").first.text_content()
    check("hover: Germany tooltip shows country, tier, essentials, source",
          text.startswith("Germany, 2024") and "Essentials" in text and "Eurostat, COICOP 2018" in text, text[:120])


def git_remote_url():
    """The repo's GitHub URL from the git remote (origin), without ".git"."""
    url = subprocess.run(["git", "remote", "get-url", "origin"], cwd=ROOT, capture_output=True,
                         text=True, check=True).stdout.strip()
    return url[:-4] if url.endswith(".git") else url


def test_link_preview(page):
    """Open Graph / twitter tags, the preview image and the source-code link."""
    tags = page.evaluate("""() => {
        const out = {};
        for (const m of document.head.querySelectorAll('meta[property], meta[name]')) {
            out[m.getAttribute('property') || m.getAttribute('name')] = m.getAttribute('content');
        }
        return out; }""")
    required = ["description", "og:title", "og:description", "og:type", "og:url", "og:image",
                "og:image:width", "og:image:height", "og:image:alt", "twitter:card"]
    missing = [key for key in required if not tags.get(key)]
    check("preview: all Open Graph / twitter / description tags present", not missing, f"missing {missing}")
    og_image = tags.get("og:image", "")
    check("preview: og:url and og:image are absolute https URLs on the site",
          tags.get("og:url") == SITE_URL and og_image.startswith(SITE_URL + OG_IMAGE + "?v="),
          f"{tags.get('og:url')} | {og_image}")
    # 1200 x 630 (the card size) rendered at 2x so it stays sharp when shrunk.
    check("preview: og:type website, twitter:card summary_large_image, size 2400x1260",
          tags.get("og:type") == "website" and tags.get("twitter:card") == "summary_large_image"
          and (tags.get("og:image:width"), tags.get("og:image:height")) == ("2400", "1260"))
    description = tags.get("description", "")
    check("preview: description ~150 characters, same as og:description",
          100 <= len(description) <= 170 and description == tags.get("og:description"),
          f"{len(description)} chars")

    raw = (SITE / "index.html").read_bytes()
    head = raw.split(b"<head>\n", 1)[1]
    order_ok = (head.startswith(b'<meta http-equiv="Content-Security-Policy"')
                and head.index(b"Content-Security-Policy") < head.index(b'property="og:title"'))
    check("preview: CSP <meta> still first in <head>, share tags after it", order_ok)
    charset_at = raw.find(b'<meta charset="utf-8">')
    check("preview: <meta charset> within the first 1024 bytes", 0 <= charset_at < 1024, f"byte {charset_at}")

    # Fetched by the URL in the tag (with its ?v=), as a crawler would.
    response = page.request.get(BASE + "/" + og_image.removeprefix(SITE_URL))
    body = response.body()
    image = Image.open(io.BytesIO(body))
    opaque = image.mode == "RGB" or image.convert("RGBA").getchannel("A").getextrema() == (255, 255)
    check("preview: og-image.png served as image/png, 2400x1260, under 1 MB, opaque",
          response.status == 200 and response.headers.get("content-type", "").startswith("image/png")
          and image.size == (2400, 1260) and len(body) < 1_000_000 and opaque,
          f"{response.status} {response.headers.get('content-type')} {image.size} {len(body)} bytes")
    # Crawlers cache og:image by URL: the URL must change whenever the image does.
    version = hashlib.sha256(body).hexdigest()[:10]
    check("preview: og:image URL carries the image's content hash (?v=)",
          og_image.endswith("?v=" + version), f"{og_image} vs sha256 {version}")

    link = page.locator("a[data-source-link]")
    href = link.get_attribute("href") if link.count() == 1 else None
    expected = git_remote_url()
    status = None
    if href:
        try:
            with urllib.request.urlopen(urllib.request.Request(href, method="HEAD"), timeout=20) as reply:
                status = reply.status
        except urllib.error.HTTPError as error:
            status = error.code
    check("preview: one 'Source code' link, to the git remote, which answers 200",
          href == expected and link.is_visible() and status == 200, f"{href} (remote {expected}) -> {status}")


def main():
    if not (SITE / "index.html").exists():
        sys.exit("site/index.html missing: run src/build_map.py first")
    server = start_server()
    with sync_playwright() as pw:
        for name, launch in [("edge", lambda: pw.chromium.launch(channel="msedge", headless=True)),
                             ("firefox", lambda: pw.firefox.launch(headless=True))]:
            browser = launch()
            print(f"##### {name} {browser.version}")
            for scheme in ("light", "dark"):
                test_csp_and_console(browser, scheme)
            context = browser.new_context(viewport={"width": 1280, "height": 1000})
            page = context.new_page()
            page.goto(BASE + "/index.html")
            wait_for_map(page)
            test_legend_every_year(page)
            test_views(page)
            test_clamp(page)
            test_hover(page)
            test_link_preview(page)
            context.close()
            for scheme in ("light", "dark"):
                test_view_limits(browser, scheme)
            test_page_scroll(browser)
            if name == "edge":
                test_pinch(browser)
                test_touch_tap(browser)
            test_layout(browser)
            test_table(browser)
            test_themes(browser)
            test_redraws(browser)
            test_late_fonts(browser)
            browser.close()
    server.shutdown()
    failed = [name for name, ok in results if not ok]
    print(f"\n{len(results) - len(failed)} passed, {len(failed)} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
