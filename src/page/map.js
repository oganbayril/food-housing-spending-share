(function () {
  var map = document.getElementById("map");
  var note = document.getElementById("year-note");
  var themes = __THEMES__;
  var views = __VIEWS__;
  var covidNotes = __COVID__;
  var GEO_LON = __GEO_LON__, GEO_LAT = __GEO_LAT__;
  var darkQuery = window.matchMedia("(prefers-color-scheme: dark)");
  var STORAGE_KEY = "fhs-theme";

  // ---- theme ------------------------------------------------------------
  function storedChoice() {
    try { return localStorage.getItem(STORAGE_KEY) || "system"; } catch (e) { return "system"; }
  }
  function storeChoice(choice) {
    try { localStorage.setItem(STORAGE_KEY, choice); } catch (e) {}
  }
  function modeFor(choice) {
    if (choice === "light" || choice === "dark") { return choice; }
    return darkQuery.matches ? "dark" : "light";
  }
  function applyTheme(choice, legend) {
    var mode = modeFor(choice);
    document.documentElement.setAttribute("data-theme", mode);
    document.documentElement.setAttribute("data-theme-choice", choice);
    document.querySelectorAll("[data-theme-button]").forEach(function (button) {
      button.setAttribute("aria-pressed", String(button.dataset.themeButton === choice));
    });
    updateLook(mode, legend || look.legend);
  }

  // ---- colours and legend layout: one redraw ---------------------------------
  // Every Plotly call redraws the whole map, so the theme and the legend layout
  // are sent together in ONE Plotly.update, and only if something changed.
  // `look` is what the map shows now; it starts as build_map.py draws it.
  var legendLayouts = __LEGENDS__;
  var look = { mode: "light", legend: "side" };
  function updateLook(mode, legend) {
    if (mode === look.mode && legend === look.legend) { return; }
    look = { mode: mode, legend: legend };
    var theme = themes[mode], chosen = legendLayouts[legend];
    // One value per trace: 0-3 are the countries, 4-7 the legend entries.
    // Plotly leaves a trace alone where the value is undefined. Frames carry
    // no colours, so this one change holds for every year.
    var skip = [undefined, undefined, undefined, undefined];
    var border = [theme.border, theme.border, theme.border, theme.border];
    Plotly.update(map, {
      colorscale: theme.scales.concat(skip),
      "marker.line.color": border.concat(skip),
      "marker.color": skip.concat(theme.legendColors),
      name: skip.concat(chosen.names)
    }, Object.assign({}, theme.layout, chosen.layout), [0, 1, 2, 3, 4, 5, 6, 7]);
  }

  // ---- views: presets, zoom and pan -----------------------------------------
  // Plotly redraws on every drag / wheel step BEFORE its layout or events
  // change, so a limit applied afterwards always shows the bad frame first
  // (the map shrinking below World, or wrapping past +-180 degrees). The page
  // therefore does zoom and pan itself: Plotly's own drag / wheel handling is
  // blocked, and every change passes through limitView() BEFORE it is drawn.
  // Drawing uses the subplot's own fast path (render), as Plotly does.
  var WHEEL_RATE = 0.002;       // Plotly / d3: scale x 2^(-deltaY x rate) per wheel event
  var LAT_MAX = GEO_LAT[1], LAT_MIN = GEO_LAT[0];
  var EDGE_LON = 179.999;       // the world's left / right edge (180 itself wraps to -180)

  function subplot() { return map._fullLayout.geo._subplot; }
  function frameBox(sp) {
    var c = sp.clipRect.node();
    return { x: +c.getAttribute("x"), y: +c.getAttribute("y"),
             w: +c.getAttribute("width"), h: +c.getAttribute("height") };
  }

  // Pan margins (PAN_MARGINS in build_map.py): how far the frame may go past
  // the world's edge, into empty background. Never rotated, so nothing from
  // the other side of the world can wrap in; the margin only adds space.
  var MARGINS = __MARGINS__;
  function marginsFor(sp) {
    var p = sp.projection, box = frameBox(sp);
    var pxPerLon = Math.abs(p([1, 0])[0] - p([0, 0])[0]);
    var pxNorth = Math.abs(p([0, LAT_MAX])[1] - p([0, LAT_MAX + MARGINS.y_cap_lat])[1]);
    var pxSouth = Math.abs(p([0, LAT_MIN - MARGINS.y_cap_lat])[1] - p([0, LAT_MIN])[1]);
    return {
      x: Math.min(MARGINS.x_fraction * box.w, MARGINS.x_cap_lon * pxPerLon),
      y: Math.min(MARGINS.y_fraction * box.h, pxNorth, pxSouth)
    };
  }
  function within(value, low, high) { return Math.min(Math.max(value, low), high); }

  // The only view that may be drawn:
  // - never zoomed out beyond World (the fitted scale), and exactly centred
  //   at World scale;
  // - never rotated: panning moves the drawn map, it does not turn the globe;
  // - the frame may go past the world's edge by at most the margin: past
  //   +-180 degrees, measured where the map is widest in view (the visible
  //   latitude closest to the equator; toward the poles the outline curves
  //   inward, so the empty corner there is a little wider), and past
  //   85 N / 58 S. If the map is too small to fill the frame even with the
  //   margins, it is centred.
  function limitView(sp) {
    var p = sp.projection, box = frameBox(sp);
    if (p.scale() < sp.fitScale) { p.scale(sp.fitScale); }
    var r = p.rotate();
    if (r[0] !== 0 || r[1] !== 0 || r[2] !== 0) { p.rotate([0, 0, 0]); }
    var world = p.scale() <= sp.fitScale * 1.0001;
    var margin = world ? { x: 0, y: 0 } : marginsFor(sp);

    var t = p.translate();
    var yNorth = p([0, LAT_MAX])[1], ySouth = p([0, LAT_MIN])[1];
    var top = box.y, bottom = box.y + box.h, dy;
    if (world || ySouth - yNorth < box.h - 2 * margin.y) {
      dy = (top + bottom) / 2 - (yNorth + ySouth) / 2;
    } else {
      // shift range that keeps at most margin.y of space above / below
      dy = within(0, (bottom - margin.y) - ySouth, (top + margin.y) - yNorth);
    }
    p.translate([t[0], t[1] + dy]);

    t = p.translate();
    var centreX = box.x + box.w / 2;
    var latTop = within(p.invert([centreX, top])[1], LAT_MIN, LAT_MAX);
    var latBottom = within(p.invert([centreX, bottom])[1], LAT_MIN, LAT_MAX);
    // the visible latitude where the map is widest: closest to the equator
    var widest = (latTop > 0 && latBottom < 0) ? 0
               : (Math.abs(latTop) < Math.abs(latBottom) ? latTop : latBottom);
    var left = p([-EDGE_LON, widest])[0], right = p([EDGE_LON, widest])[0];
    var dx;
    if (world || right - left < box.w - 2 * margin.x) {
      dx = centreX - (p([-EDGE_LON, 0])[0] + p([EDGE_LON, 0])[0]) / 2;
    } else {
      dx = within(0, (box.x + box.w - margin.x) - right, (box.x + margin.x) - left);
    }
    p.translate([t[0] + dx, t[1]]);
  }

  // Write the drawn view into the layout WITHOUT a redraw (as Plotly does at
  // the end of its own gestures), so Play, the slider and theme changes,
  // which redraw from the layout, keep it.
  function syncLayout(emit) {
    var sp = subplot(), p = sp.projection, centre = p.invert(sp.midPt);
    var values = { scale: p.scale() / sp.fitScale, lon: centre[0], lat: centre[1] };
    [map.layout, map._fullLayout].forEach(function (layout) {
      layout.geo = layout.geo || {};
      layout.geo.projection = layout.geo.projection || {};
      layout.geo.projection.scale = values.scale;
      layout.geo.projection.rotation = layout.geo.projection.rotation || {};
      layout.geo.projection.rotation.lon = 0;
      layout.geo.center = layout.geo.center || {};
      layout.geo.center.lon = values.lon;
      layout.geo.center.lat = values.lat;
    });
    if (emit) {
      map.emit("plotly_relayout", { "geo.projection.scale": values.scale, "geo.center.lon": values.lon,
                                    "geo.center.lat": values.lat, "geo.projection.rotation.lon": 0 });
    }
  }
  function atWorld(sp) { return sp.projection.scale() <= sp.fitScale * 1.0001; }
  // Touch: at World scale a one-finger swipe scrolls the page; zoomed in it
  // pans the map.
  var mapFrame = document.querySelector(".map-frame");
  function updateTouchMode(sp) { mapFrame.classList.toggle("zoomed", !atWorld(sp)); }
  // The view (projection) is updated and limited at once for every input
  // event: that is only arithmetic. Redrawing the map is the expensive part
  // (every country outline is projected again), so it happens at most once
  // per screen frame, for the latest view; in-between views are never drawn.
  // The layout is written at once too (also cheap), so a year change during
  // a gesture redraws at the newest view.
  var renderPending = false;
  function draw(sp) {
    limitView(sp);
    syncLayout(false);
    if (renderPending) { return; }
    renderPending = true;
    window.requestAnimationFrame(function () {
      renderPending = false;
      var current = subplot();
      current.render(true);
      updateTouchMode(current);
    });
  }

  // Zoom by `factor` around a point (frame coordinates), limited first.
  function zoomAt(point, factor) {
    var sp = subplot(), p = sp.projection;
    var k0 = p.scale(), k = Math.max(sp.fitScale, k0 * factor);
    if (Math.abs(k - k0) < 1e-9) { return; }   // e.g. zooming out at World: nothing to do
    var t = p.translate(), ratio = k / k0;
    p.scale(k);
    p.translate([point[0] - (point[0] - t[0]) * ratio, point[1] - (point[1] - t[1]) * ratio]);
    draw(sp);
  }
  function panBy(dx, dy) {
    var sp = subplot(), p = sp.projection, t = p.translate();
    p.translate([t[0] + dx, t[1] + dy]);
    draw(sp);
  }
  // Screen position -> the projection's frame coordinates.
  function framePoint(sp, clientX, clientY) {
    var rect = sp.framework.node().getBoundingClientRect(), box = frameBox(sp);
    return [clientX - rect.left + box.x, clientY - rect.top + box.y];
  }
  function onMapArea(event) {
    return event.target && event.target.closest && event.target.closest("#map .geo");
  }

  var gestureTimer = null;
  function scheduleGestureEnd() {
    window.clearTimeout(gestureTimer);
    gestureTimer = window.setTimeout(function () { syncLayout(true); }, 250);
  }

  // Wheel: handled here, never by Plotly. At World scale there is nothing to
  // zoom out to, so scrolling down moves the page instead of getting stuck on
  // the map. Two exceptions keep that from being jumpy:
  // - a scroll that has just zoomed the map out to World stops there; the
  //   page moves only after a short pause (WHEEL_PAUSE_MS);
  // - ctrl + wheel (also a trackpad pinch) never zooms the page from the map.
  // A wheel event that cannot be cancelled belongs to a page scroll already
  // under way that merely passes over the map: it is left alone.
  var WHEEL_PAUSE_MS = 300;
  var lastWheelZoom = -Infinity;
  map.addEventListener("wheel", function (event) {
    if (!onMapArea(event)) { return; }
    event.stopPropagation();
    if (!event.cancelable) { return; }
    var sp = subplot();
    var delta = event.deltaY * (event.deltaMode ? 120 : 1);   // same units as Plotly / d3
    if (delta > 0 && atWorld(sp)) {
      var stillZooming = event.timeStamp - lastWheelZoom < WHEEL_PAUSE_MS;
      if (stillZooming) { lastWheelZoom = event.timeStamp; }
      if (stillZooming || event.ctrlKey) { event.preventDefault(); }
      return;
    }
    event.preventDefault();
    lastWheelZoom = event.timeStamp;
    zoomAt(framePoint(sp, event.clientX, event.clientY), Math.pow(2, -delta * WHEEL_RATE));
    scheduleGestureEnd();
  }, { capture: true, passive: false });

  // Drag (mouse, pen, one finger) and pinch (two fingers): handled here.
  var pointers = {};
  var pinchDistance = null;
  function pointerList() { return Object.keys(pointers).map(function (id) { return pointers[id]; }); }
  ["mousedown", "touchstart", "dblclick"].forEach(function (type) {
    map.addEventListener(type, function (event) { if (onMapArea(event)) { event.stopPropagation(); } }, true);
  });
  map.addEventListener("pointerdown", function (event) {
    if (!onMapArea(event)) { return; }
    event.stopPropagation();
    // Only the left button (a finger or pen also reports 0) pans: a right-click
    // belongs to the browser's context menu.
    if (event.button !== 0) { return; }
    pointers[event.pointerId] = { x: event.clientX, y: event.clientY };
    var list = pointerList();
    if (list.length === 2) {
      pinchDistance = Math.hypot(list[0].x - list[1].x, list[0].y - list[1].y);
    }
    if (!atWorld(subplot()) || list.length === 2) {
      event.preventDefault();
      try { event.target.setPointerCapture(event.pointerId); } catch (e) {}
    }
  }, true);
  window.addEventListener("pointermove", function (event) {
    var previous = pointers[event.pointerId];
    if (!previous) { return; }
    // The page can miss a release (e.g. to a menu): stop dragging once no button is held.
    if (event.pointerType === "mouse" && event.buttons === 0) { endPointer(event); return; }
    var current = { x: event.clientX, y: event.clientY };
    pointers[event.pointerId] = current;
    var list = pointerList(), sp = subplot();
    if (list.length === 2 && pinchDistance) {
      var distance = Math.hypot(list[0].x - list[1].x, list[0].y - list[1].y);
      var middle = framePoint(sp, (list[0].x + list[1].x) / 2, (list[0].y + list[1].y) / 2);
      zoomAt(middle, distance / pinchDistance);
      pinchDistance = distance;
    } else if (list.length === 1 && !atWorld(sp)) {
      // Incremental: after pushing past an edge, reversing moves at once.
      panBy(current.x - previous.x, current.y - previous.y);
    }
  });
  function endPointer(event) {
    if (!pointers[event.pointerId]) { return; }
    delete pointers[event.pointerId];
    if (pointerList().length < 2) { pinchDistance = null; }
    if (pointerList().length === 0) { syncLayout(true); }
  }
  window.addEventListener("pointerup", endPointer);
  window.addEventListener("pointercancel", endPointer);

  // Tap -> tooltip on touch screens. Plotly shows its tooltip on mousemove.
  // A finger tap normally produces one, but not when zoomed in: there the
  // pointerdown above is preventDefault-ed (so a drag pans the map instead
  // of scrolling the page), and that also cancels the browser's mouse events
  // for the touch. So the page tells Plotly about the tap itself.
  // A tap = one finger, released within TAP_MS, moved at most TAP_PX.
  var TAP_MS = 500, TAP_PX = 10;
  var touchStart = null;
  map.addEventListener("pointerdown", function (event) {
    if (event.pointerType !== "touch" || !onMapArea(event)) { return; }
    // a second finger makes it a pinch, not a tap
    touchStart = event.isPrimary ? { x: event.clientX, y: event.clientY, time: event.timeStamp, moved: 0 } : null;
  }, true);
  window.addEventListener("pointermove", function (event) {
    if (!touchStart || !event.isPrimary || event.pointerType !== "touch") { return; }
    touchStart.moved = Math.max(touchStart.moved,
      Math.hypot(event.clientX - touchStart.x, event.clientY - touchStart.y));
  });
  window.addEventListener("pointerup", function (event) {
    var start = touchStart;
    touchStart = null;
    if (!start || !event.isPrimary || event.pointerType !== "touch") { return; }
    if (event.timeStamp - start.time > TAP_MS || start.moved > TAP_PX) { return; }
    // On the next frame, after the browser's own events for the touch (some
    // browsers send a mouseout at the end of a tap, which hides the tooltip).
    var x = event.clientX, y = event.clientY;
    window.requestAnimationFrame(function () {
      var target = document.elementFromPoint(x, y);
      if (!target) { return; }
      target.dispatchEvent(new MouseEvent("mousemove", {
        clientX: x, clientY: y, bubbles: true, cancelable: true, view: window
      }));
    });
  });
  // A tap outside the map closes the tooltip.
  document.addEventListener("pointerdown", function (event) {
    if (event.pointerType === "touch" && !onMapArea(event)) { Plotly.Fx.unhover(map); }
  }, true);

  // Presets and anything else that changes the view through Plotly (the
  // reset button): Plotly redraws from the layout; this safety net then
  // applies the same limits (normally a no-op).
  function relayoutFor(name) {
    var v = views[name];
    return { "geo.projection.scale": v.scale, "geo.center.lon": v.lon,
             "geo.center.lat": v.lat, "geo.projection.rotation.lon": 0 };
  }
  function currentView() {
    var geo = map.layout.geo || {}, projection = geo.projection || {}, center = geo.center || {};
    return {
      scale: projection.scale == null ? 1 : projection.scale,
      lon: center.lon == null ? views.world.lon : center.lon,
      lat: center.lat == null ? views.world.lat : center.lat
    };
  }
  var settling = false;
  function enforceLimits() {
    var sp = subplot(), p = sp && sp.projection;
    // While the map is still being drawn, the subplot has no projection yet.
    // Plotly's own "responsive" resize can emit plotly_relayout in that
    // moment (seen on first visits at phone widths in Edge, when a window
    // resize lands during the first draw). The map is being drawn from the
    // layout, whose view is already a limited one, so there is nothing to do.
    if (!p) { return; }
    var before = [p.scale(), p.translate()[0], p.translate()[1]].concat(p.rotate());
    limitView(sp);
    var after = [p.scale(), p.translate()[0], p.translate()[1]].concat(p.rotate());
    var changed = before.some(function (value, i) { return Math.abs(value - after[i]) > 1e-6; });
    if (changed) {
      settling = true;
      sp.render(true);
      syncLayout(true);
      settling = false;
    }
    updateTouchMode(sp);
    markPreset();
  }
  function markPreset() {
    var now = currentView();
    document.querySelectorAll("[data-view]").forEach(function (button) {
      var v = views[button.dataset.view];
      var same = Math.abs(now.scale - v.scale) < 1e-3 && Math.abs(now.lon - v.lon) < 1e-2 &&
                 Math.abs(now.lat - v.lat) < 1e-2;
      button.setAttribute("aria-pressed", String(same));
    });
  }
  // plotly_update: a theme or legend change (updateLook).
  ["plotly_relayout", "plotly_update"].forEach(function (name) {
    map.on(name, function () { if (!settling) { enforceLimits(); } });
  });

  // ---- legend layout by map width ------------------------------------------
  function legendModeFor(width) {
    if (width >= 1000) { return "side"; }
    if (width >= 600) { return "top"; }
    return "compact";
  }
  function fitLegend() { updateLook(look.mode, legendModeFor(map.clientWidth)); }
  // Plotly remembers the size of every text it has measured, by text and style.
  // A text first measured before the web fonts (Inter, Fraunces) arrived keeps
  // that wrong size through every redraw: on a first visit the legend title was
  // cut off. A text in another font size is measured afresh, so once the fonts
  // are there every size grows by 0.01 px. In all legend layouts: otherwise a
  // later theme or width change would bring back a remembered size.
  function measureTextAgain() {
    Object.keys(legendLayouts).forEach(function (name) {
      legendLayouts[name].layout["legend.font.size"] += 0.01;
      legendLayouts[name].layout["legend.title.font.size"] += 0.01;
    });
    var shown = legendLayouts[look.legend].layout;
    Plotly.relayout(map, {
      "legend.font.size": shown["legend.font.size"],
      "legend.title.font.size": shown["legend.title.font.size"],
      "sliders[0].font.size": map._fullLayout.sliders[0].font.size + 0.01
    });
  }
  var resizeTimer = null;
  window.addEventListener("resize", function () {
    window.clearTimeout(resizeTimer);
    resizeTimer = window.setTimeout(fitLegend, 150);
  });

  // ---- years: note, Play / Pause -------------------------------------------
  var years = __YEARS__;
  var currentYear = __DEFAULT_YEAR__;
  var playButton = document.querySelector("[data-play]");
  function showYear(year) {
    currentYear = Number(year);
    note.textContent = covidNotes[String(year)] || "";
  }
  map.on("plotly_sliderchange", function (event) { showYear(event.step.label); });
  map.on("plotly_animatingframe", function (event) { showYear(event.name); });
  function setPlaying(playing) {
    playButton.setAttribute("aria-pressed", String(playing));
    playButton.textContent = playing ? "Pause" : "Play";
  }
  function play() {
    // From the year after the current one; from the start if at the end.
    var start = years.indexOf(currentYear) + 1;
    if (start <= 0 || start >= years.length) { start = 0; }
    var names = years.slice(start).map(String);
    setPlaying(true);
    // Plotly rejects this promise when the animation is interrupted (Pause,
    // or the slider): expected, so it is caught rather than reported.
    Plotly.animate(map, names, {
      mode: "immediate", frame: { duration: 700, redraw: true }, transition: { duration: 0 }
    }).then(function () { setPlaying(false); }, function () { setPlaying(false); });
  }
  function pause() {
    Plotly.animate(map, [null], {
      mode: "immediate", frame: { duration: 0, redraw: false }, transition: { duration: 0 }
    }).catch(function () {});
    setPlaying(false);
  }
  playButton.addEventListener("click", function () {
    if (playButton.getAttribute("aria-pressed") === "true") { pause(); } else { play(); }
  });

  // ---- wiring -------------------------------------------------------------
  document.querySelectorAll("[data-theme-button]").forEach(function (button) {
    button.addEventListener("click", function () {
      storeChoice(button.dataset.themeButton);
      applyTheme(button.dataset.themeButton);
    });
  });
  darkQuery.addEventListener("change", function () {
    if (storedChoice() === "system") { applyTheme("system"); }
  });
  document.querySelectorAll("[data-view]").forEach(function (button) {
    button.addEventListener("click", function () {
      Plotly.relayout(map, relayoutFor(button.dataset.view)).catch(function () {});
    });
  });

  // Called by Plotly once the map is drawn (post_script); whichever finishes
  // last (Plotly drawing, or this script) starts it.
  window.initMap = function () {
    showYear(__DEFAULT_YEAR__);
    applyTheme(storedChoice(), legendModeFor(map.clientWidth));
    markPreset();
    if (document.fonts && document.fonts.ready) { document.fonts.ready.then(measureTextAgain); }
  };
  if (window.mapDrawn) { window.initMap(); }
})();
