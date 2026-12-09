/* SPDX-License-Identifier: Apache-2.0 */
(function () {
  // The CGI decodes the firmware bits. A live flag takes priority over history.
  window.aryaosPortalPower = function (system) {
    var t = system && system.throttle;
    var current = t && t.current;
    var history = t && t.history;
    var voltage = system && system.input_voltage_v;
    var view = {
      state: "warn", summary: "Status unavailable", short: "Power status unavailable",
      current: "Unavailable", history: "Unavailable",
      voltage: Number.isFinite(voltage) && voltage > 0 ? voltage.toFixed(2) + " V" : "Unavailable",
    };
    if (!t || !Number.isInteger(t.raw) || !Array.isArray(current) || !Array.isArray(history)) return view;

    view.current = current.join("; ") || "None";
    view.history = history.join("; ") || "None";
    if (current.length) {
      view.state = "bad";
      view.summary = view.current + " — active now";
      view.short = current[0] + " now";
    } else if (history.length) {
      view.summary = view.history + " since power-on; OK now";
      view.short = history[0] + " earlier; OK now";
    } else if (t.raw === 0) {
      view.state = "ok";
      view.summary = view.short = "OK";
    } else {
      view.current = view.history = "Unavailable";
    }
    return view;
  };
})();
