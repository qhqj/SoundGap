import test from 'node:test';
import assert from 'node:assert/strict';
import { union, subtract, mapping, search, duration } from '../src/engine.ts';
test('merge adjacent, overlapping, unsorted and empty intervals', () => {
  assert.deepEqual(
    union([
      { a: 3, b: 5 },
      { a: 1, b: 4 },
      { a: 5, b: 8 },
      { a: 9, b: 9 },
    ]),
    [{ a: 1, b: 8 }],
  );
});
test('dual clocks, starts, ends and restoring the middle', () => {
  const m = mapping(60, [
    { a: 5, b: 8 },
    { a: 20, b: 25 },
  ]);
  assert.equal(m.total, 52);
  assert.equal(m.output(30), 22);
  assert.equal(m.source(22), 30);
  assert.equal(m.source(5), 8);
  assert.equal(m.output(7), 5);
  assert.deepEqual(subtract([{ a: 5, b: 15 }], [{ a: 7, b: 9 }]), [
    { a: 5, b: 7 },
    { a: 9, b: 15 },
  ]);
  assert.equal(
    mapping(60, [
      { a: 0, b: 4 },
      { a: 55, b: 60 },
    ]).total,
    51,
  );
});
test('1000 short cuts retain exact round trips', () => {
  const cuts = Array.from({ length: 1000 }, (_, i) => ({ a: i * 1010, b: i * 1010 + 300 }));
  const m = mapping(1010000, cuts);
  assert.equal(m.total, 710000);
  for (let i = 0; i < 1000; i++) assert.equal(m.output(m.source(i * 710)), i * 710);
  assert.equal(duration(cuts), 300000);
});
test('normalized search, multiple terms, exact punctuation, case and filtering', () => {
  const w = ['啊，', '这 ', '个', 'API'].map((text, i) => ({
    text,
    a: i * 500,
    b: (i + 1) * 500,
    speaker: 'A',
  }));
  assert.equal(search(w, '啊这个', { punct: true, space: true })[0].b, 1500);
  assert.equal(search(w, '啊这个').length, 0);
  assert.equal(search(w, '啊，').length, 1);
  assert.equal(search(w, 'api', { case: true }).length, 0);
  assert.equal(search(w, '啊\napi', { multi: true }).length, 2);
  assert.equal(search(w, '[啊这]', { regex: true }).length, 2);
  assert.equal(search(w, '这个', { space: true, live: true }, [{ a: 510, b: 800 }]).length, 0);
  assert.equal(search(w, '这', { speaker: 'B' }).length, 0);
  assert.equal(search(w, 'api', { to: 0.001 }).length, 0);
});
import { projectCues, jobsFor } from '../src/engine.ts';
test('deleted words disappear, edited captions survive and selected pieces start at zero', () => {
  const tokens = [
    { a: 0, b: 500000, text: '嗯' },
    { a: 500000, b: 1000000, text: '好' },
  ];
  const cues = [
    { a: 0, b: 1000000, tokens, text: '嗯好' },
    { a: 1100000, b: 1500000, text: '结束' },
  ];
  const cuts = [tokens[0]];
  const c = projectCues(cues, 2000000, cuts);
  assert.deepEqual(
    c.map(({ a, b, text }) => [a, b, text]),
    [
      [0, 500000, '好'],
      [600000, 1000000, '结束'],
    ],
  );
  const j = jobsFor(2000000, cuts, [tokens[1], cues[1]], cues, true);
  assert.equal(j.length, 2);
  assert.equal(j[1].cues[0].a, 0);
});
