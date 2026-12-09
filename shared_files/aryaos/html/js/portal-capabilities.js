/*
 * Shared capability display rules for the two portal views.
 * SPDX-License-Identifier: Apache-2.0
 * Copyright Sensors & Signals LLC https://www.snstac.com/
 */
window.aryaosPortalGateways = (function () {
  var gatewayCaps = {
    adsbcot: ["adsb", "uat"],
    dronecot: ["rid", "dji", "wifi-rid", "ble-rid"],
    aiscot: ["ais"],
    acarscot: ["acars"],
    sikw00fcot: ["sik"],
  };
  // Match aryaos-role's capability vocabulary, including custom selections.
  var known = ["adsb", "uat", "ais", "acars", "dji", "wifi-rid", "ble-rid", "rid", "sik", "sapient"];

  return function (status, elements) {
    var caps = status.capabilities;
    var scoped = Array.isArray(caps) && caps.length > 0 && caps.every(function (cap) {
      return known.indexOf(cap) !== -1;
    });
    function applies(id) {
      var required = Object.prototype.hasOwnProperty.call(gatewayCaps, id) && gatewayCaps[id];
      return !scoped || !required || required.some(function (cap) { return caps.indexOf(cap) !== -1; });
    }
    Object.keys(elements).forEach(function (id) {
      var el = document.getElementById(elements[id]);
      if (el) el.classList.toggle("uk-hidden", !applies(id));
    });

    // Scope the sensor count too, without changing the CGI's inventory or
    // reinterpreting the state of any in-role gateway.
    var tg = status.tak_gateways;
    if (!scoped || !tg || !Array.isArray(tg.items)) return tg;
    return Object.assign({}, tg, { items: tg.items.filter(function (item) {
      return item && applies(item.id);
    }) });
  };
})();
