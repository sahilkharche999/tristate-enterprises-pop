import assert from 'node:assert/strict';
import { after, beforeEach, test } from 'node:test';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { JSDOM } from 'jsdom';
import { createServer } from 'vite';

const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', {
  url: 'http://localhost/',
});
globalThis.window = dom.window;
globalThis.document = dom.window.document;
Object.defineProperty(globalThis, 'navigator', { configurable: true, value: dom.window.navigator });
globalThis.HTMLElement = dom.window.HTMLElement;
globalThis.Node = dom.window.Node;
globalThis.Event = dom.window.Event;
globalThis.MouseEvent = dom.window.MouseEvent;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const { default: React, act } = await import('react');
const { createRoot } = await import('react-dom/client');

const vite = await createServer({
  root: frontendRoot,
  appType: 'custom',
  logLevel: 'silent',
  server: { middlewareMode: true },
  ssr: { noExternal: ['react-router'] },
});
const { RatingIndexScreen } = await vite.ssrLoadModule('/src/app/components/RatingIndexScreen.tsx');
// The screen and the test must share one react-router, so vite loads it for both.
const { MemoryRouter, Route, Routes } = await vite.ssrLoadModule('react-router');

function metric(id, label, kind, extra = {}) {
  return {
    id, category: 'administrative', label, question: `${label}?`, max_points: '20', punitive: false, kind,
    answer_key: id, full_when: kind === 'yes_no' ? true : null, table: [], default: null, ...extra,
  };
}

const METRICS = [
  metric('adm_bylaws', 'ByLaws', 'yes_no', { default: true }),
  metric('adm_rules', 'Rules & Regulations', 'yes_no', { default: true }),
  metric('vis_overall_look', 'Overall Look', 'lookup', { default: '100' }),
  metric('vis_walk_score', 'Walking Score', 'lookup', { default: '100' }),
  metric('last_year_percent_funded', 'Reserve Progress', 'progress'),
];

function view() {
  return {
    hoa: { id: 7, name: 'Elm HOA', city: null, units: 8 },
    year: 2026,
    version_int: 1,
    categories: [{ id: 'administrative', label: 'Administrative', max: 200 }],
    metrics: METRICS,
    answers: {
      adm_bylaws: { value: true, source: 'default', note: null },
      adm_rules: { value: true, source: 'default', note: null },
      vis_overall_look: { value: '100', source: 'default', note: null },
      vis_walk_score: { value: '85', source: 'manager', note: null },
      last_year_percent_funded: { value: null, source: 'default', note: null },
    },
    unconfirmed: ['adm_bylaws', 'adm_rules', 'vis_overall_look'],
    budget_data: { available: true, reason: null },
    result: {
      year: 2026, total: 900, band: 'Excellent',
      categories: { administrative: { score: 200, max: 200, percent: 100 } },
      metric_points: {},
    },
    projection: [],
    report: { prepared_for: '', overview: '' },
  };
}

let root;
let scored;

// Like the server: a score call answers with the sent answers as the manager's, and every other key falls back to its default.
globalThis.fetch = async (url, init = {}) => {
  const body = init.body ? JSON.parse(init.body) : null;
  const next = view();
  if (String(url).includes('/score')) {
    scored.push(body.answers);
    for (const m of METRICS) {
      next.answers[m.id] = m.id in body.answers
        ? { value: body.answers[m.id], source: 'manager', note: null }
        : { value: m.default, source: 'default', note: null };
    }
  }
  return new Response(JSON.stringify(next), { status: 200, headers: { 'Content-Type': 'application/json' } });
};

beforeEach(async () => {
  if (root) act(() => root.unmount());
  document.body.innerHTML = '<div id="root"></div>';
  root = createRoot(document.getElementById('root'));
  scored = [];
  await act(async () => {
    root.render(
      React.createElement(
        MemoryRouter,
        { initialEntries: ['/hoa/7/rating-index?year=2026'] },
        React.createElement(
          Routes,
          null,
          React.createElement(Route, { path: '/hoa/:id/rating-index', element: React.createElement(RatingIndexScreen) }),
        ),
      ),
    );
    await new Promise((done) => setTimeout(done, 0));
  });
});

after(async () => {
  if (root) act(() => root.unmount());
  await vite.close();
  dom.window.close();
});

function button(label) {
  const found = [...document.querySelectorAll('button')].find(
    (b) => b.getAttribute('aria-label') === label || b.textContent.trim() === label,
  );
  assert.ok(found, `No button "${label}"`);
  return found;
}

function choice(group, option) {
  const found = [...document.querySelectorAll('[role="group"]')].find((g) => g.getAttribute('aria-label') === group);
  return [...found.querySelectorAll('button')].find((b) => b.textContent === option);
}

function input(label) {
  return document.querySelector(`input[aria-label="${label}"]`);
}

function setInput(element, value) {
  Object.getOwnPropertyDescriptor(dom.window.HTMLInputElement.prototype, 'value').set.call(element, value);
  element.dispatchEvent(new Event('input', { bubbles: true }));
}

function blur(element) {
  element.dispatchEvent(new dom.window.FocusEvent('focusout', { bubbles: true }));
}

function row(label) {
  return [...document.querySelectorAll('h3')].find((h) => h.textContent === label).closest('div.border-t');
}

async function waitForScore() {
  await act(async () => {
    await new Promise((done) => setTimeout(done, 300));
  });
  return scored.at(-1);
}

test('emptying a number box resets it and shows the value being scored once it loses focus', async () => {
  assert.equal(input('Walking Score').value, '85');

  await act(async () => setInput(input('Walking Score'), ''));

  assert.equal(input('Walking Score').value, '');
  assert.doesNotMatch(row('Walking Score').textContent, /Reset/);
  assert.deepEqual(await waitForScore(), {});
  await act(async () => blur(input('Walking Score')));
  assert.equal(input('Walking Score').value, '100');
  assert.match(row('Walking Score').textContent, /Default, please confirm/);
});

test('clearing a number box and typing a new value keeps what was typed', async () => {
  const type = (key) => setInput(input('Walking Score'), input('Walking Score').value + key);
  await act(async () => setInput(input('Walking Score'), ''));
  await act(async () => type('7'));
  await act(async () => type('5'));

  assert.equal(input('Walking Score').value, '75');
  assert.deepEqual(await waitForScore(), { vis_walk_score: '75' });
});

test('Reset waits for the score instead of offering to confirm the old default', async () => {
  await act(async () => button('Reset').click());

  assert.match(row('Walking Score').textContent, /Updating/);
  assert.equal(row('Walking Score').querySelector('button[aria-label^="Confirm"]'), null);
  assert.deepEqual(await waitForScore(), {});
  assert.match(row('Walking Score').textContent, /Default, please confirm/);
  assert.equal(input('Walking Score').value, '100');
});

test('only 0-100 lookups cap the number box at 100', () => {
  assert.equal(input('Walking Score').getAttribute('max'), '100');
  assert.equal(input('Reserve Progress').getAttribute('max'), null);
});

test('Confirm keeps the default as the manager answer', async () => {
  await act(async () => button('Confirm ByLaws').click());
  await act(async () => button('Confirm Overall Look').click());

  assert.match(row('ByLaws').textContent, /You set this/);
  assert.equal(button('Save').disabled, false);
  assert.deepEqual(await waitForScore(), { adm_bylaws: true, vis_overall_look: '100', vis_walk_score: '85' });
});

test('an optional answer is never asked to be confirmed', () => {
  assert.doesNotMatch(row('Reserve Progress').textContent, /please confirm/);
  assert.equal(row('Reserve Progress').querySelector('button[aria-label^="Confirm"]'), null);
});

test('two edits in one tick both apply', async () => {
  await act(async () => {
    choice('ByLaws', 'No').click();
    choice('Rules & Regulations', 'No').click();
  });

  assert.deepEqual(await waitForScore(), { adm_bylaws: false, adm_rules: false, vis_walk_score: '85' });
});
