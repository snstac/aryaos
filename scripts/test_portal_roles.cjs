// SPDX-License-Identifier: Apache-2.0
// Run with: node --test scripts/test_portal_roles.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const htmlRoot = path.join(__dirname, '../shared_files/aryaos/html');
const tiles = ['aircraft', 'uas', 'sensors', 'gnss', 'system'];
const chips = ['adsbcot', 'dronecot', 'sdr'];
const status = {
  hostname: 'example-node', fqdn: 'example-node.local', primary_ip: '192.0.2.10',
  ipv4_text: '192.0.2.10', uptime: '1 hour', gps: {ok: true, mode: 1},
  radios: {ok: true, devices: []}, system: {throttle: {state: 'ok'}},
  tak_gateways: {ok: true, items: [
    {id: 'adsbcot', state: 'down'}, {id: 'aiscot', state: 'disabled'},
    {id: 'dronecot', state: 'unavailable'},
    {id: 'sikw00fcot', state: 'up'}, {id: 'cotbridge', state: 'up'},
  ]},
};

// Execute the actual deferred portal scripts in markup order. The only
// browser doubles are the DOM surface touched by these scripts and I/O/timers.
function page(name, prefix, ids, data) {
  const html = fs.readFileSync(path.join(htmlRoot, name), 'utf8');
  const elements = new Map();
  for (const id of ids) {
    const key = prefix + id;
    const tag = html.match(new RegExp(`<[^<>]+\\bid="${key}"[^<>]*>`))?.[0];
    assert.ok(tag, `${key} missing from ${name}`);
    const attributes = new Map();
    const classes = new Set(tag.match(/class="([^"]+)"/)?.[1].split(/\s+/));
    const value = {textContent: ''};
    const caption = {textContent: html.slice(html.indexOf(tag) + tag.length)
      .match(/^\s*<span[^>]*><\/span>\s*<span class="aos-tak-chip-label">([^<]*)<\/span>/)?.[1] || ''};
    elements.set(key, {classes, value, caption, attributes, classList: {
      add: (c) => classes.add(c), remove: (c) => classes.delete(c),
      toggle: (c, force) => force ? classes.add(c) : classes.delete(c),
    }, querySelector: (sel) => sel === '.aos-tile-value' ? value : sel === '.aos-tak-chip-label' ? caption : null,
    setAttribute: (key, value) => attributes.set(key, value)});
  }
  const timers = [];
  const browser = vm.createContext({
    document: {addEventListener() {}, getElementById: (id) => elements.get(id) || null},
    fetch: async (url) => {
      if (url === '/cgi-bin/aryaos-neighbors') return {ok: true, json: async () => ({ok: true, items: []})};
      assert.equal(url, '/cgi-bin/aryaos-portal-status');
      return {ok: data !== null, status: data === null ? 503 : 200, json: async () => data};
    },
    setInterval: (callback) => timers.push(callback),
  });
  browser.window = browser;
  for (const [, script] of html.matchAll(/<script src="(js\/portal-[^"?]+\.js)(?:\?[^"\n]*)?" defer>/g)) {
    vm.runInContext(fs.readFileSync(path.join(htmlRoot, script), 'utf8'), browser, {filename: script});
  }
  return {
    visible: () => ids.filter((id) => !elements.get(prefix + id).classes.has('uk-hidden')),
    element: (id) => elements.get(prefix + id),
    poll: async (next) => { data = next; timers[0](); await settled(); },
  };
}
const settled = () => new Promise(setImmediate);
const dashboard = (data) => page('index-v2.html', 'aos-v2-tile-', tiles, data);
const detailed = (data) => page('index.html', 'aos-tak-chip-', chips, data);

for (const [label, capabilities, wantTiles, wantChips] of [
  ['Air', ['adsb', 'rid'], ['aircraft', 'uas'], ['adsbcot', 'dronecot', 'sdr']],
  ['Manned', ['adsb'], ['aircraft'], ['adsbcot', 'sdr']],
  ['UAT only', ['uat'], ['aircraft'], ['adsbcot', 'sdr']],
  ['Unmanned', ['dji', 'rid'], ['uas'], ['dronecot', 'sdr']],
  ['Wi-Fi only', ['wifi-rid'], ['uas'], ['dronecot', 'sdr']],
  ['Bluetooth only', ['ble-rid'], ['uas'], ['dronecot', 'sdr']],
  ['DJI only', ['dji'], ['uas'], ['dronecot', 'sdr']],
  ['legacy maritime', ['ais'], [], ['sdr']],
  ['Air with legacy capability', ['adsb', 'dji', 'rid', 'ais'], ['aircraft', 'uas'], chips],
  ['legacy SiK', ['sik'], [], ['sdr']],
  ['empty', [], [], ['sdr']],
  ['unknown', ['future-sensor'], [], ['sdr']],
  ['mixed known and unknown', ['adsb', 'future-sensor'], ['aircraft'], ['adsbcot', 'sdr']],
  ['legacy CGI', undefined, ['aircraft', 'uas'], chips],
]) {
  test(`${label}: dashboard and detailed view show only applicable status`, async () => {
    const data = {...status, capabilities};
    const v2 = dashboard(data);
    const detail = detailed(data);
    await settled();
    assert.deepEqual(v2.visible(), [...wantTiles, 'sensors', 'gnss', 'system'], 'dashboard tiles');
    assert.deepEqual(detail.visible(), wantChips, 'detailed-view chips');
    assert.ok(detail.element('sdr').classes.has('aos-tak--absent'), 'detailed view applied status');
  });
}

test('detailed aircraft caption follows the service across polls', async () => {
  const fixture = (capabilities, state, label, label_short) => ({...status, capabilities,
    tak_gateways: {ok: true, items: [{id: 'adsbcot', state, label, label_short}]}});
  const detail = detailed(fixture(['uat'], 'up', 'UAT 978 MHz receiver', 'UAT'));
  await settled();
  const chip = detail.element('adsbcot');
  assert.equal(chip.caption.textContent, 'UAT');
  assert.ok(chip.classes.has('aos-tak--up'));
  assert.match(chip.attributes.get('title'), /UAT 978 MHz receiver/);
  await detail.poll(fixture(['adsb', 'uat'], 'degraded', 'ADS-B→TAK / UAT receiver', 'ADS-B / UAT'));
  assert.equal(chip.caption.textContent, 'ADS-B / UAT');
  assert.ok(chip.classes.has('aos-tak--degraded'));
  await detail.poll({...status, capabilities: ['adsb']});
  assert.equal(chip.caption.textContent, 'ADS-B');
});

test('role-controlled labels are not shown before the first status response', () => {
  assert.deepEqual(dashboard(status).visible(), ['sensors', 'gnss', 'system']);
  assert.deepEqual(detailed(status).visible(), ['sdr']);
});

test('in-role DOWN, UNAVAILABLE, and DISABLED states stay visible', async () => {
  const v2 = dashboard({...status, capabilities: ['adsb', 'rid']});
  const detail = detailed({...status, capabilities: ['adsb', 'rid']});
  await settled();
  for (const [tile, chip, state] of [
    ['aircraft', 'adsbcot', 'down'], ['uas', 'dronecot', 'unavailable'],
  ]) {
    assert.ok(v2.visible().includes(tile));
    assert.equal(v2.element(tile).value.textContent, state.toUpperCase());
    assert.ok(detail.visible().includes(chip));
    assert.ok(detail.element(chip).classes.has('aos-tak--' + state));
  }
  const disabled = {...status, capabilities: ['adsb'], tak_gateways: {ok: true,
    items: [{id: 'adsbcot', state: 'disabled'}]}};
  await v2.poll(disabled);
  await detail.poll(disabled);
  assert.equal(v2.element('aircraft').value.textContent, 'DISABLED');
  assert.ok(detail.element('adsbcot').classes.has('aos-tak--disabled'));
});

test('a failed poll retains visibility; the next role restores newly applicable tiles and chips', async () => {
  const first = {...status, capabilities: ['adsb']};
  const v2 = dashboard(first);
  const detail = detailed(first);
  await settled();
  await v2.poll(null);
  await detail.poll(null);
  assert.deepEqual(v2.visible(), ['aircraft', 'sensors', 'gnss', 'system']);
  assert.deepEqual(detail.visible(), ['adsbcot', 'sdr']);
  await v2.poll({...status, capabilities: ['rid']});
  await detail.poll({...status, capabilities: ['rid']});
  assert.deepEqual(v2.visible(), ['uas', 'sensors', 'gnss', 'system']);
  assert.deepEqual(detail.visible(), ['dronecot', 'sdr']);
});

test('an active out-of-role gateway is not counted as an in-role sensor', async () => {
  const v2 = dashboard({...status, capabilities: ['adsb']});
  await settled();
  assert.equal(v2.element('sensors').value.textContent, '0/1 ACTIVE');
});
