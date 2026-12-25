import test from 'node:test';
import assert from 'node:assert/strict';
import { blankGuide, parseTerms, matcher, termsFor, applyGuide } from '../src/guide.ts';
import { englishRows, isEnglish } from '../src/english.ts';
import { translated, projectCues } from '../src/engine.ts';
test('TSV and pasted terms handle BOM, conflicting duplicates and table limits', () => {
  const list = parseTerms('\ufeffjet\t喷气机\r\njet => 喷气机\n波形 → waveform');
  assert.equal(list.length, 2);
  assert.throws(() => parseTerms('JET → 喷气机\njet → 射流'), /冲突/);
  for (const s of ['jet', '→ 喷气机', 'a → ', 'a→b→c', 'x'.repeat(81) + '→a'])
    assert.throws(() => parseTerms(s), /第 1 行/);
  assert.throws(
    () => parseTerms(Array.from({ length: 501 }, (_, i) => i + '→值').join('\n')),
    /500/,
  );
});
test('whole-word terms, overlapping phrases, escaped punctuation and CJK', () => {
  const dict = parseTerms('sun→太阳\nsun spot→黑子\nC++→西加加\n光年→light year');
  const lookup = matcher(dict);
  assert.deepEqual(termsFor(lookup, 'Sunday: SUN  SPOT, Sun, SUN, C++, 一光年'), [
    dict[1],
    dict[0],
    dict[2],
    dict[3],
  ]);
  assert.deepEqual(lookup('Sunday and sunk'), []);
});
test('guide edits mark only the affected machine output stale, protecting manual and legacy translations', () => {
  const cues = ['Cat', 'Dog', 'Cat', 'Cat'].map((source, i) => ({
    translations: {
      zh: { source, text: '旧', ...(i === 3 ? {} : { machine: i !== 2 }) },
      ja: { source, text: '猫', machine: true },
    },
  }));
  const g = { background: '', terms: parseTerms('cat→猫') };
  applyGuide(cues, 'zh', blankGuide(), g);
  assert.deepEqual(
    cues.map((c) => !!c.translations.zh.stale),
    [true, false, false, false],
  );
  assert.equal(translated({ origin: cues[0], text: 'Cat' }, 'zh'), '');
  assert.equal(translated({ origin: cues[0], text: 'Cat' }, 'ja'), '猫');
  applyGuide(cues, 'zh', g, { ...g, background: '动物' });
  assert.deepEqual(
    cues.map((c) => !!c.translations.zh.stale),
    [true, true, false, false],
  );
  applyGuide(cues, 'zh', g, g, true);
  assert.deepEqual(
    cues.map((c) => !!c.translations.zh.stale),
    [true, true, false, true],
  );
});
const words = (s) =>
  s
    .split(' ')
    .map((text, i) => ({ a: i * 350000, b: (i + 1) * 350000, text: text + ' ', speaker: 'A' }));
test('English caption grouping keeps titles and terms, preserves token timing and permits retiming by cuts', () => {
  const w = words('Ask Dr. Taylor about deep space travel. We leave tomorrow.');
  const orig = structuredClone(w);
  assert.ok(isEnglish(w));
  assert.ok(!isEnglish(words('中文 访谈 内容')));
  const result = englishRows(w, 24, 6000000, parseTerms('deep space → 深空'), w.at(-1).b);
  assert.ok(result.some((r) => r.text.includes('Dr. Taylor')));
  assert.ok(result.some((r) => r.text.includes('deep space')));
  assert.equal(result.map((r) => r.text).join(''), w.map((t) => t.text).join(''));
  const cues = result.map((r) => ({ ...r, tokens: w.slice(r.first, r.last + 1) }));
  assert.ok(
    !projectCues(cues, w.at(-1).b, [w[1]])
      .map((c) => c.text)
      .join('')
      .includes('Dr.'),
  );
  assert.deepEqual(w, orig);
});
test('phrase preferences yield to explicit breaks, speaker changes and limits', () => {
  const w = words('one two three four five six');
  w[2].break = true;
  w[4].speaker = 'B';
  w[5].speaker = 'B';
  const groups = englishRows(w, 66, 6e6, parseTerms('two three → 数字'), w.at(-1).b);
  assert.deepEqual(
    groups.map((g) => g.first),
    [0, 2, 4],
  );
  assert.ok(groups.every((g, i) => g.b <= (groups[i + 1]?.a ?? w.at(-1).b)));
  const held = englishRows([{ a: 0, b: 300000, text: 'OK.' }], 66, 6e6, [], 700000);
  assert.equal(held[0].b, 700000);
  const long = englishRows(
    words('a large set of measured times for the next few hours'),
    16,
    1200000,
  );
  assert.ok(long.every((g) => g.b - g.a <= 1200000 && g.text.trim().length <= 16));
});
