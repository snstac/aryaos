const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync('shared_files/aryaos/html/js/portal-landing.js', 'utf8');
const start = source.indexOf('function fillNeighbors(n) {');
assert(start >= 0);
let depth = 0, end = start;
for (; end < source.length; end++) {
  if (source[end] === '{') depth++;
  if (source[end] === '}' && --depth === 0) { end++; break; }
}
function node() {
  const classes = new Set(['uk-hidden']);
  return {innerHTML:'', textContent:'', classList:{
    add: name => classes.add(name), remove: name => classes.delete(name),
    contains: name => classes.has(name),
  }};
}
const nodes = Object.fromEntries(['aos-neighbors-error','aos-neighbors-empty',
  'aos-neighbor-table','aos-neighbors-tbody'].map(id => [id, node()]));
vm.runInNewContext(source.slice(start,end) + '\nfillNeighbors({ok:false, error:null, items:[]})',
  {document:{getElementById:id => nodes[id]}, console});
assert.equal(nodes['aos-neighbors-error'].classList.contains('uk-hidden'), true);
assert.equal(nodes['aos-neighbors-empty'].textContent, 'No AryaOS neighbor data available.');
console.log('Neighbor empty-state test passed');