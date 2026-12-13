/* Exercise the actual portal GNSS rendering function without a device. */
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync('shared_files/aryaos/html/js/portal-landing.js', 'utf8');
const start = source.indexOf('function fillGps(g) {');
assert(start >= 0);
let depth = 0;
let end = start;
for (; end < source.length; end++) {
  if (source[end] === '{') depth++;
  if (source[end] === '}' && --depth === 0) { end++; break; }
}
function render(g) {
  const values = {};
  const nodes = {};
  const context = {
    set: (id, value) => { values[id] = value; },
    setGpsStatusPill: () => {}, showGpsErr: () => {},
    fmtNum: (value, digits) => typeof value === 'number' ? value.toFixed(digits) : null,
    document: { getElementById: id => nodes[id] ||= {textContent: ''} },
  };
  vm.runInNewContext(source.slice(start, end) + '\nfillGps(g)', {...context, g});
  return values;
}
const noFix = render({ok:true, fix_type:'NO_FIX', mode:1, time:'2026-12-12T22:00:00Z'});
assert.equal(noFix['aos-gps-fix'], 'No position fix');
assert.equal(noFix['aos-gps-time'], '—');
const fixed = render({ok:true, fix_type:'3D', mode:3, time:'2026-12-12T22:00:00Z'});
assert.equal(fixed['aos-gps-fix'], '3D fix');
assert.equal(fixed['aos-gps-time'], '2026-12-12T22:00:00Z');
console.log('GNSS panel fix-state tests passed');
