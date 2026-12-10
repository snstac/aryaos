/*
 * Shared capability display rules for the two portal views.
 * SPDX-License-Identifier: Apache-2.0
 * Copyright Sensors & Signals LLC https://www.snstac.com/
 */
window.aryaosPortalGateways = (function () {
  var gatewayCaps = {
    adsbcot: ["adsb", "uat"],
    dronecot: ["rid", "dji", "wifi-rid", "ble-rid"],
  };
  return function (status, elements) {
    var caps = status.capabilities;
    // Only a legacy response with no capability list lacks role information.
    var scoped = Array.isArray(caps);
    function applies(id) {
      var required = Object.prototype.hasOwnProperty.call(gatewayCaps, id) && gatewayCaps[id];
      return !scoped || !required || required.some(function (cap) { return caps.indexOf(cap) !== -1; });
    }
    Object.keys(elements).forEach(function (id) {
      var el = document.getElementById(elements[id]);
      if (el) el.classList.toggle("uk-hidden", !applies(id));
    });

    // Keep legacy/non-stock gateway IDs out of the stock sensor count.
    var tg = status.tak_gateways;
    if (!tg || !Array.isArray(tg.items)) return tg;
    return Object.assign({}, tg, { items: tg.items.filter(function (item) {
      return item && (Object.prototype.hasOwnProperty.call(gatewayCaps, item.id) && applies(item.id) ||
        item.id === "cotbridge" || item.id === "lincot" || item.id === "gpscot");
    }) });
  };
})();
