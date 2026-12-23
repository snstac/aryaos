// Offline behavior probe: node scripts/portal_output_probe.cjs < status.json
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../shared_files/aryaos/html/js/portal-v2.js'), 'utf8');
const status = JSON.parse(fs.readFileSync(0, 'utf8'));
const elements = new Map();
function element() {
  const classes = new Set();
  const attrs = {};
  const children = new Map();
  return {classes, attrs, children, textContent: '', classList: {
    add: c => classes.add(c), remove: c => classes.delete(c), toggle: (c, on) => on ? classes.add(c) : classes.delete(c)
  }, querySelector: s => children.get(s) || null,
  setAttribute: (k, v) => { attrs[k] = v; }, appendChild() {}};
}
for (const id of ['aos-v2-tile-tak', 'aos-v2-tak-label', 'aos-v2-tak-url']) elements.set(id, element());
const browser = vm.createContext({
  document: {getElementById: id => elements.get(id) || null, createTextNode: () => ({})},
  fetch: async () => status === null ? {ok: false, status: 503} : {ok: true, json: async () => status},
  setInterval() {},
});
browser.window = browser;
browser.aryaosPortalGateways = () => ({ok: true, items: []});
browser.aryaosPortalPower = () => ({short: 'OK', state: 'ok'});
vm.runInContext(source, browser, {filename: 'portal-v2.js'});
setImmediate(() => {
  const tile = elements.get('aos-v2-tile-tak');
  console.log(JSON.stringify({classes: [...tile.classes], label: elements.get('aos-v2-tak-label').textContent,
    url: elements.get('aos-v2-tak-url').textContent, aria: tile.attrs['aria-label']}));
});
