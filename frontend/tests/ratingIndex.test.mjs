import assert from 'node:assert/strict';
import test from 'node:test';

import {
  answersPayload,
  filenameFromDisposition,
  managerAnswers,
  ratingPdfFallbackName,
  sourceChip,
} from '../src/app/lib/ratingIndex.ts';

const serverAnswers = {
  prop_litigation: { value: true, source: 'manager', note: null },
  res_funding: { value: '78.0', source: 'budget', note: 'From budget: 78% funded' },
  adm_bylaws: { value: true, source: 'default', note: null },
};

test('managerAnswers keeps only what the manager set', () => {
  assert.deepEqual(managerAnswers(serverAnswers), { prop_litigation: true });
});

test('answersPayload drops reset and cleared keys and keeps false', () => {
  assert.deepEqual(
    answersPayload({ vis_walk_score: '85', res_funding: '', adm_dre: null, prop_litigation: false }),
    { prop_litigation: false, vis_walk_score: '85' },
  );
});

test('answersPayload fingerprints the same whatever the key order', () => {
  assert.equal(
    JSON.stringify(answersPayload({ b: true, a: '1' })),
    JSON.stringify(answersPayload({ a: '1', b: true, c: null })),
  );
});

test('sourceChip prefers a local edit, then the budget note, then the default', () => {
  assert.equal(sourceChip('90', serverAnswers.res_funding).label, 'You set this');
  assert.equal(sourceChip(false, serverAnswers.adm_bylaws).label, 'You set this');
  assert.equal(sourceChip(undefined, serverAnswers.res_funding).label, 'From budget: 78% funded');
  assert.equal(sourceChip(null, serverAnswers.adm_bylaws).label, 'Default, please confirm');
  // Reset before the next score call returns: no longer the manager's answer.
  assert.equal(sourceChip(null, serverAnswers.prop_litigation).tone, 'default');
});

test('PDF filename comes from Content-Disposition, else from the HOA name and year', () => {
  assert.equal(
    filenameFromDisposition('attachment; filename="old-mill-2026-rating-index.pdf"'),
    'old-mill-2026-rating-index.pdf',
  );
  assert.equal(filenameFromDisposition(null), null);
  assert.equal(ratingPdfFallbackName('Old Mill Homeowners Association', 2026), 'old-mill-homeowners-association-2026-rating-index.pdf');
  assert.equal(ratingPdfFallbackName('Grand Estates '.repeat(18), 2026), `${'grand-estates-'.repeat(6).slice(0, 80)}-2026-rating-index.pdf`);
});

test('an optional question with no answer is not asked to be confirmed', () => {
  const empty = { value: null, source: 'default', note: null };
  assert.deepEqual(sourceChip(undefined, empty, true), { label: 'Optional', tone: 'budget' });
  assert.equal(sourceChip('70', empty, true).label, 'You set this');
});
