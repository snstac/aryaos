// SPDX-License-Identifier: Apache-2.0
// Run with: node --test scripts/test_portal_power.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const root = process.env.PORTAL_FIXTURE_ROOT || path.join(__dirname, '../shared_files/aryaos/html');
const html = (name) => fs.readFileSync(path.join(root, name), 'utf8');
const tag = (page, id) => page.match(new RegExp(`<[^<>]+\\bid="${id}"[^<>]*>`))?.[0];

async function render(name, system) {
  const markup = html(name);
  const elements = new Map();
  const ids = name === 'index.html' ? [
    'aos-hero-power', 'aos-hero-power-v', 'aos-power-current', 'aos-power-history', 'aos-power-voltage',
  ] : ['aos-v2-tile-system'];
  for (const id of ids) {
    const node = tag(markup, id);
    if (!node) continue;
    const classes = new Set(node.match(/class="([^"]+)"/)?.[1].split(/\s+/));
    const value = {textContent: ''};
    elements.set(id, {classes, value, textContent: '', classList: {
      add: (...names) => names.forEach((c) => classes.add(c)),
      remove: (...names) => names.forEach((c) => classes.delete(c)),
    }, querySelector: (sel) => sel === '.aos-tile-value' ? value : null, setAttribute() {}});
  }
  const browser = vm.createContext({
    document: {addEventListener() {}, getElementById: (id) => elements.get(id) || null},
    fetch: async (url) => ({ok: true, json: async () => url.endsWith('neighbors') ? {items: []} : {system}}),
    setInterval() {},
  });
  browser.window = browser;
  for (const [, script] of markup.matchAll(/<script src="(js\/portal-[^"?]+\.js)(?:\?[^"\n]*)?" defer>/g)) {
    vm.runInContext(fs.readFileSync(path.join(root, script), 'utf8'), browser, {filename: script});
  }
  await new Promise(setImmediate);
  return elements;
}

const under = 'Under-voltage detected';
const throttled = 'Currently throttled';
const past = ['Under-voltage has occurred', 'Throttling has occurred'];
for (const [name, throttle, wantClass, summary, current, history] of [
  ['0x0', {raw: 0x0, state: 'ok', current: [], history: []}, 'ok', /OK/, 'None', 'None'],
  ['0x50000', {raw: 0x50000, state: 'warn', current: [], history: past}, 'warn', /Under-voltage.*Throttling.*since power-on.*OK now/i, 'None', past.join('; ')],
  ['0x50005', {raw: 0x50005, state: 'bad', current: [under, throttled], history: past}, 'bad', /Under-voltage.*throttled.*now/i, [under, throttled].join('; '), past.join('; ')],
  ['0x1', {raw: 0x1, state: 'bad', current: [under], history: []}, 'bad', /Under-voltage.*now/i, under, 'None'],
  ['missing throttle', {}, 'warn', /unavailable/i, 'Unavailable', 'Unavailable'],
  ['unreadable throttle', null, 'warn', /unavailable/i, 'Unavailable', 'Unavailable'],
  ['active temperature limit', {raw: 0x8, state: 'warn', current: ['Soft temperature limit active'], history: []}, 'bad', /temperature limit.*now/i, 'Soft temperature limit active', 'None'],
]) {
  test(`${name}: POWER explains the status and separates current from history`, async () => {
    const e = await render('index.html', {throttle, input_voltage_v: 5.17});
    assert.match(e.get('aos-hero-power-v').textContent, summary);
    assert.ok(e.get('aos-hero-power').classes.has('aos-stat--' + wantClass));
    assert.equal(e.get('aos-power-current')?.textContent, current);
    assert.equal(e.get('aos-power-history')?.textContent, history);
    assert.equal(e.get('aos-power-voltage')?.textContent, '5.17 V');
  });
}

test('POWER and SYSTEM links lead to named power details with operator guidance', () => {
  const landing = html('index.html');
  assert.match(tag(landing, 'aos-hero-power'), /^<a\b[^>]*href="#aos-power-detail"/);
  assert.match(tag(html('index-v2.html'), 'aos-v2-tile-system'), /^<a\b[^>]*href="index\.html#aos-power-detail"/);
  assert.match(tag(landing, 'aos-power-detail'), /aria-labelledby="aos-power-title"/);
  assert.match(landing, /Input voltage now/);
  assert.match(landing, /supplied 27 W USB-C/);
  assert.match(landing, /History clears only when you power-cycle/i);
});

test('SYSTEM reports history-only without asserting an active voltage fault', async () => {
  const e = await render('index-v2.html', {throttle: {raw: 0x50000, state: 'warn', current: [], history: past}, cpu_temp_c: 42});
  const tile = e.get('aos-v2-tile-system');
  assert.ok(tile.classes.has('aos-tile--warn'));
  assert.match(tile.value.textContent, /Under-voltage.*earlier.*42\.0°C/i);
});

test('unavailable input voltage is distinct from a clean throttle reading', async () => {
  const e = await render('index.html', {throttle: {raw: 0, state: 'ok', current: [], history: []}});
  assert.equal(e.get('aos-power-voltage')?.textContent, 'Unavailable');
});

test('GPS, GNSS and SENSORS lead to real sections', () => {
  const detail = html('index.html');
  const v2 = html('index-v2.html');
  for (const [page, id, href] of [
    [detail, 'aos-hero-gps', '#aos-gps-section'],
    [detail, 'aos-hero-sensors', '#aos-sensor-detail'],
    [v2, 'aos-v2-tile-gnss', 'index.html#aos-gps-section'],
    [v2, 'aos-v2-tile-sensors', 'index.html#aos-sensor-detail'],
  ]) {
    assert.match(tag(page, id), /^<a\b/);
    assert.ok(tag(page, id).includes(`href="${href}"`));
    assert.ok(tag(detail, href.split('#')[1]));
  }
});
