/*
 * AryaOS portal v2 — big-tile dashboard JS.
 * Polls the same /cgi-bin/aryaos-portal-status endpoint as portal-landing.js
 * every 8 s and drives the v2 tile IDs.
 *
 * SPDX-License-Identifier: Apache-2.0
 * Copyright Sensors & Signals LLC https://www.snstac.com/
 */
(function () {
  /* ── Theme restore (before first paint) ─────────────────────────────── */
  /* Inline in <head> handles this; JS here handles the toggle button. */

  /* ── Browser-derived hostname (offline fallback before first poll) ───── */
  var hostEl = document.getElementById("aos-v2-appbar-host");
  if (hostEl && !hostEl.textContent.trim()) {
    hostEl.textContent = window.location.hostname || "—";
  }

  /* ── Tile state constants ────────────────────────────────────────────── */
  var TILE_STATE_CLASSES = [
    "aos-tile--ok",
    "aos-tile--warn",
    "aos-tile--bad",
    "aos-tile--pending",
    "aos-tile--off",
  ];

  /* ── Helper: set tile state and value text ────────────────────────────── */
  function setTile(id, state, value) {
    var el = document.getElementById(id);
    if (!el) return;
    TILE_STATE_CLASSES.forEach(function (c) { el.classList.remove(c); });
    el.classList.add("aos-tile--" + (state || "pending"));
    var valEl = el.querySelector(".aos-tile-value");
    if (valEl) valEl.textContent = value || "—";
    /* ARIA: update label so screen readers get the new state. */
    var nameEl = el.querySelector(".aos-tile-name");
    var name = nameEl ? nameEl.textContent : (id || "");
    el.setAttribute("aria-label", name + ": " + (value || state || "pending"));
  }

  /* ── Online / offline indicator ─────────────────────────────────────── */
  function setOnline(ok) {
    var el = document.getElementById("aos-v2-online");
    if (!el) return;
    el.classList.toggle("aos-online--off", !ok);
    var dot = el.querySelector(".aos-online-dot");
    el.textContent = "";
    if (dot) { el.appendChild(dot); dot.setAttribute("aria-hidden", "true"); }
    el.appendChild(document.createTextNode(ok ? " ONLINE" : " OFFLINE"));
  }

  /* ── Error banner ────────────────────────────────────────────────────── */
  function showErr(msg) {
    var el = document.getElementById("aos-v2-error");
    if (!el) return;
    if (!msg) { el.hidden = true; el.textContent = ""; return; }
    el.hidden = false;
    el.textContent = msg;
  }

  /* ── TAK state → tile state ─────────────────────────────────────────── */
  function takToTileState(takState) {
    if (takState === "up") return "ok";
    if (takState === "degraded") return "warn";
    if (takState === "down") return "bad";
    /* A feeder disabled by role choice is intentional, not a fault — show it
       as neutral/off, never the same orange/red as an actual DOWN feeder. */
    if (takState === "disabled") return "off";
    /* absent / unavailable / pending → pending */
    return "pending";
  }

  function takStateLabel(takState) {
    var MAP = {
      up: "ACTIVE",
      down: "DOWN",
      degraded: "DEGRADED",
      absent: "NOT DETECTED",
      disabled: "DISABLED",
      unavailable: "UNAVAILABLE",
      pending: "…",
    };
    return MAP[takState] || (takState ? String(takState).toUpperCase() : "…");
  }

  /* ── Fill AIRCRAFT tile (adsbcot) ────────────────────────────────────── */
  function fillAircraft(tg) {
    if (!tg || tg.ok === false) { setTile("aos-v2-tile-aircraft", "pending", "…"); return; }
    var items = tg.items || [];
    var it = null;
    items.forEach(function (i) { if (i && i.id === "adsbcot") it = i; });
    if (!it) { setTile("aos-v2-tile-aircraft", "pending", "NO DATA"); return; }
    setTile("aos-v2-tile-aircraft", takToTileState(it.state), takStateLabel(it.state));
  }

  /* ── Fill UAS tile (dronecot aggregate) ─────────────────────────────── */
  function fillUas(tg) {
    if (!tg || tg.ok === false) { setTile("aos-v2-tile-uas", "pending", "…"); return; }
    var items = tg.items || [];
    var droneIds = ["dronecot"];
    var relevant = items.filter(function (i) {
      return i && droneIds.indexOf(i.id) !== -1;
    });
    if (!relevant.length) { setTile("aos-v2-tile-uas", "pending", "NO DATA"); return; }
    /* A single dronecot feeder with a non-aggregate state (disabled, absent,
       unavailable, pending) is rendered with the same state/label mapping
       fillAircraft uses, instead of being folded into the
       up/degraded/down head-count below (which used to render a disabled
       feeder as grey "0/1 UP"). */
    if (relevant.length === 1) {
      var only = relevant[0];
      if (only.state !== "up" && only.state !== "degraded" && only.state !== "down") {
        setTile("aos-v2-tile-uas", takToTileState(only.state), takStateLabel(only.state));
        return;
      }
    }
    /* Absent/unavailable members (hardware not attached, e.g. dronecot-dji
       with no AntSDR) are excluded from the head-count: a receiver that is
       genuinely up alongside hardware that was never supposed to be there
       must read ACTIVE, not a misleading fractional "N/M UP" or DEGRADED. */
    var counted = relevant.filter(function (i) {
      return i.state !== "absent" && i.state !== "unavailable";
    });
    if (!counted.length) { setTile("aos-v2-tile-uas", "pending", "NO DATA"); return; }
    var up = counted.filter(function (i) { return i.state === "up"; }).length;
    var degraded = counted.filter(function (i) { return i.state === "degraded"; }).length;
    var down = counted.filter(function (i) { return i.state === "down"; }).length;
    var state = up > 0 ? "ok" : degraded > 0 ? "warn" : down > 0 ? "bad" : "pending";
    var label = up === counted.length ? "ACTIVE"
      : up === 0 && down > 0 ? "DOWN"
      : up === 0 && degraded > 0 ? "DEGRADED"
      : up + "/" + counted.length + " UP";
    setTile("aos-v2-tile-uas", state, label);
  }


  /* ── Fill SENSORS tile (active sensor count) ─────────────────────────── */
  function fillSensors(tg) {
    if (!tg || tg.ok === false) { setTile("aos-v2-tile-sensors", "pending", "…"); return; }
    var items = tg.items || [];
    var skip = { cotbridge: true, lincot: true };
    var sensors = items.filter(function (i) {
      return i && !skip[i.id] &&
        i.state !== "disabled" && i.state !== "absent" && i.state !== "unavailable";
    });
    var total = sensors.length;
    var up = sensors.filter(function (i) { return i.state === "up"; }).length;
    if (total === 0) { setTile("aos-v2-tile-sensors", "pending", "NONE"); return; }
    var state = up === total ? "ok" : up === 0 ? "bad" : "warn";
    setTile("aos-v2-tile-sensors", state, up + "/" + total + " ACTIVE");
  }

  /* ── Fill GNSS tile ──────────────────────────────────────────────────── */
  function fillGnss(g) {
    if (!g) { setTile("aos-v2-tile-gnss", "pending", "…"); return; }
    if (!g.ok) { setTile("aos-v2-tile-gnss", "bad", "OFFLINE"); return; }
    if (g.mode >= 2 && g.lat != null) {
      var label = (g.fix_type || g.mode + "D") + " FIX";
      setTile("aos-v2-tile-gnss", "ok", label);
    } else {
      setTile("aos-v2-tile-gnss", "warn", "NO FIX");
    }
  }

  /* ── Fill SYSTEM tile ────────────────────────────────────────────────── */
  function fillSystem(s) {
    var power = window.aryaosPortalPower(s);
    var label = power.short;
    if (s && Number.isFinite(s.cpu_temp_c)) label += " · " + s.cpu_temp_c.toFixed(1) + "°C";
    setTile("aos-v2-tile-system", power.state, label);
  }

  /* ── Fill TAK OUTPUT tile (public CoT destination only) ────────────────
     The CGI exposes the well-known Mesh URI, but never private destinations.
     Its separate state distinguishes an unset lane from a target not shown.
     Older status producers without that state remain unknown, not unset. */
  function fillTakOutput(target, unknown, targetState) {
    var el = document.getElementById("aos-v2-tile-tak");
    if (!el) return;
    var labelEl = document.getElementById("aos-v2-tak-label");
    var urlEl = document.getElementById("aos-v2-tak-url");
    TILE_STATE_CLASSES.forEach(function (c) { el.classList.remove(c); });
    var state, label, url, ariaLabel;
    if (unknown) {
      state = "pending";
      label = "…";
      url = "";
      ariaLabel = "TAK OUTPUT: …";
    } else if (target && target.label) {
      state = "ok";
      label = target.label;
      url = target.url || "";
      ariaLabel = "TAK OUTPUT: " + label + (url ? " " + url : "");
    } else if (targetState === "unset") {
      state = "warn";
      label = "NOT CONFIGURED";
      url = "";
      ariaLabel = "TAK OUTPUT: not configured";
    } else if (targetState === "not_shown") {
      state = "off";
      label = "TARGET NOT SHOWN";
      url = "";
      ariaLabel = "TAK OUTPUT: target not shown";
    } else {
      state = "pending";
      label = "NO PUBLIC TARGET";
      url = "";
      ariaLabel = "TAK OUTPUT: no public target information";
    }
    el.classList.add("aos-tile--" + state);
    if (labelEl) labelEl.textContent = label;
    if (urlEl) urlEl.textContent = url;
    el.setAttribute("aria-label", ariaLabel);
  }

  function fillHost(d) {
    var el = document.getElementById("aos-v2-appbar-host");
    if (el) el.textContent = (d && d.hostname) ? d.hostname : "";
  }

  /* ── Day/night theme toggle ──────────────────────────────────────────── */
  (function () {
    var root = document.documentElement;
    var btn = document.getElementById("aos-v2-theme-toggle");
    if (!btn) return;
    var txt = document.getElementById("aos-v2-theme-txt");
    var ico = btn.querySelector(".aos-theme-ico");
    var ORDER = ["auto", "day", "night"];
    var ICON  = { auto: "◐", day: "☀", night: "☾" };
    var LABEL = { auto: "Auto", day: "Day", night: "Night" };
    function current() {
      try {
        var t = localStorage.getItem("aos-theme");
        return t === "day" || t === "night" ? t : "auto";
      } catch (e) { return "auto"; }
    }
    function apply(mode) {
      if (mode === "day" || mode === "night") root.setAttribute("data-theme", mode);
      else root.removeAttribute("data-theme");
      try {
        mode === "auto" ? localStorage.removeItem("aos-theme")
                        : localStorage.setItem("aos-theme", mode);
      } catch (e) {}
      if (txt) txt.textContent = LABEL[mode];
      if (ico) ico.textContent = ICON[mode];
    }
    apply(current());
    btn.addEventListener("click", function () {
      apply(ORDER[(ORDER.indexOf(current()) + 1) % ORDER.length]);
    });
  })();

  /* ── Main poll loop ──────────────────────────────────────────────────── */
  var api = "/cgi-bin/aryaos-portal-status";
  var capabilityTiles = {
    adsbcot: "aos-v2-tile-aircraft",
    dronecot: "aos-v2-tile-uas",
  };

  function loadStatus() {
    fetch(api, { credentials: "same-origin", cache: "no-store" })
      .then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      })
      .then(function (d) {
        showErr("");
        setOnline(true);
        fillHost(d);
        fillTakOutput(d.cot_target, false, d.cot_target_state);
        var gateways = window.aryaosPortalGateways(d, capabilityTiles);
        fillAircraft(gateways);
        fillUas(gateways);
        fillSensors(gateways);
        fillGnss(d.gps || null);
        fillSystem(d.system || null);
      })
      .catch(function (e) {
        fillTakOutput(null, true);
        var detail = e && e.message ? " Detail: " + e.message : "";
        showErr(
          "Status request failed for " + api +
          ". Examine the network connection and try again." + detail
        );
        setOnline(false);
        ["aircraft", "uas", "sensors", "gnss", "system"].forEach(function (name) {
          setTile("aos-v2-tile-" + name, "pending", "—");
        });
      });
  }

  loadStatus();
  setInterval(loadStatus, 8000);
})();
