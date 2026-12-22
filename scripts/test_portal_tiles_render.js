// SPDX-License-Identifier: Apache-2.0
// Run with: node --test scripts/test_portal_tiles_render.js
//
// Executes the real portal-v2.js in a Node VM against a fixture DOM and a
// synthetic status payload, then reads back the UAS tile it rendered. No
// browser, no network: fetch is a local double, and the gateway/power helpers
// from other portal scripts are fixture doubles, so role visibility and power
// UI are not exercised here.
'use strict';

const assert = require('node:assert/strict');
const childProcess = require('node:child_process');
const fs = require('node:fs');
const http = require('node:http');
const https = require('node:https');
const net = require('node:net');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

// Refuse any real network or process use from this test process.
function refuse(what) {
  return () => { throw new Error(`${what} called during an offline fixture test`); };
}
for (const name of ['connect', 'createConnection']) net[name] = refuse(`net.${name}`);
for (const name of ['request', 'get']) {
  http[name] = refuse(`http.${name}`);
  https[name] = refuse(`https.${name}`);
}
for (const name of ['spawn', 'spawnSync', 'exec', 'execSync', 'execFile', 'execFileSync', 'fork']) {
  childProcess[name] = refuse(`child_process.${name}`);
}
globalThis.fetch = refuse('fetch');

const PORTAL_V2 = path.join(__dirname, '../shared_files/aryaos/html/js/portal-v2.js');
const TILE_STATES = ['ok', 'warn', 'bad', 'pending', 'off'];

function tileElement(name) {
  const classes = new Set(['aos-tile']);
  const attributes = new Map();
  const value = {textContent: ''};
  const label = {textContent: name};
  return {
    classes,
    attributes,
    value,
    classList: {add: (c) => classes.add(c), remove: (c) => classes.delete(c)},
    querySelector: (sel) => (sel === '.aos-tile-value' ? value : sel === '.aos-tile-name' ? label : null),
    setAttribute: (key, val) => attributes.set(key, val),
  };
}

// Load portal-v2.js once with the given tak_gateways fixture and return the
// rendered UAS tile after the first poll has settled.
async function renderUas(items) {
  const uas = tileElement('UAS');
  const elements = new Map([['aos-v2-tile-uas', uas]]);
  const status = {hostname: 'example-node', tak_gateways: {ok: true, items}};
  const browser = vm.createContext({
    document: {getElementById: (id) => elements.get(id) || null},
    fetch: async (url) => {
      assert.equal(url, '/cgi-bin/aryaos-portal-status');
      return {ok: true, status: 200, json: async () => status};
    },
    setInterval: () => {},
    aryaosPortalGateways: (d) => d.tak_gateways,
    aryaosPortalPower: () => ({state: 'ok', short: 'OK'}),
  });
  browser.window = browser;
  vm.runInContext(fs.readFileSync(PORTAL_V2, 'utf8'), browser, {filename: 'portal-v2.js'});
  await new Promise(setImmediate);
  return uas;
}

function stateOf(tile) {
  const set = TILE_STATES.filter((s) => tile.classes.has('aos-tile--' + s));
  assert.equal(set.length, 1, `exactly one tile state class, got ${JSON.stringify(set)}`);
  return set[0];
}

test('a single disabled UAS feeder reads DISABLED and neutral, not 0/1 UP', async () => {
  const tile = await renderUas([{id: 'dronecot', state: 'disabled'}]);
  assert.equal(tile.value.textContent, 'DISABLED');
  assert.notEqual(tile.value.textContent, '0/1 UP');
  assert.equal(stateOf(tile), 'off');
  assert.equal(tile.attributes.get('aria-label'), 'UAS: DISABLED');
});

test('a single down UAS feeder reads DOWN and is a fault', async () => {
  const tile = await renderUas([{id: 'dronecot', state: 'down'}]);
  assert.equal(tile.value.textContent, 'DOWN');
  assert.equal(stateOf(tile), 'bad');
});

test('an up member with absent and unavailable members reads ACTIVE, not a fraction', async () => {
  const tile = await renderUas([
    {id: 'dronecot', state: 'up'},
    {id: 'dronecot', state: 'absent'},
    {id: 'dronecot', state: 'unavailable'},
  ]);
  assert.equal(tile.value.textContent, 'ACTIVE');
  assert.doesNotMatch(tile.value.textContent, /\d+\/\d+/);
  assert.equal(stateOf(tile), 'ok');
});

test('an unrelated up feeder does not count toward a down UAS feeder', async () => {
  const tile = await renderUas([
    {id: 'aiscot', state: 'up'},
    {id: 'dronecot', state: 'down'},
  ]);
  assert.equal(tile.value.textContent, 'DOWN');
  assert.doesNotMatch(tile.value.textContent, /\d+\/\d+/);
  assert.equal(stateOf(tile), 'bad');
});
