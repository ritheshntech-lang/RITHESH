const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { test } = require('node:test');
const { runInNewContext } = require('node:vm');
const js = readFileSync(new URL('../theme.js', 'file://' + __filename), 'utf8');

function setup(saved, unavailable = false) {
  const docEvents = {};
  const appEvents = {};
  const selectEvents = {};
  const dataset = {};
  const select = { value: '', addEventListener: (event, fn) => { selectEvents[event] = fn; } };
  const picker = { hidden: true, querySelector: () => select };
  const localStorage = {
    getItem() { if (unavailable) throw Error('blocked'); return saved; },
    setItem(_, value) { if (unavailable) throw Error('blocked'); saved = value; },
  };
  runInNewContext(js, {
    localStorage,
    document: { documentElement: { dataset }, querySelector: () => picker,
      addEventListener: (event, fn) => { docEvents[event] = fn; } },
    window: { addEventListener: (event, fn) => { appEvents[event] = fn; } },
  });
  const firstTheme = dataset.theme;
  docEvents.DOMContentLoaded();
  return { firstTheme, dataset, picker, select, appEvents, selectEvents, saved: () => saved };
}

test('restores a valid theme before controls initialize', () => {
  const theme = setup('aubergine');
  assert.equal(theme.firstTheme, 'aubergine');
  assert.equal(theme.select.value, 'aubergine');
  assert.equal(theme.picker.hidden, false);
});

test('switches, saves, and returns to the original theme', () => {
  const theme = setup('unknown');
  assert.equal(theme.select.value, 'original');
  theme.select.value = 'neon';
  theme.selectEvents.change();
  assert.equal(theme.dataset.theme, 'neon');
  assert.equal(theme.saved(), 'neon');
  theme.select.value = 'original';
  theme.selectEvents.change();
  assert.equal(theme.dataset.theme, undefined);
  assert.equal(theme.saved(), 'original');
});

test('switches in the current page even when storage is blocked', () => {
  const theme = setup('neon', true);
  assert.equal(theme.select.value, 'original');
  theme.select.value = 'mocha';
  theme.selectEvents.change();
  assert.equal(theme.dataset.theme, 'mocha');
});

test('updates after a setting or reset in another tab', () => {
  const theme = setup(null);
  theme.appEvents.storage({ key: 'rithesh-portfolio-theme', newValue: 'aubergine' });
  assert.equal(theme.dataset.theme, 'aubergine');
  assert.equal(theme.select.value, 'aubergine');
  theme.appEvents.storage({ key: null, newValue: null });
  assert.equal(theme.dataset.theme, undefined);
  assert.equal(theme.select.value, 'original');
});
