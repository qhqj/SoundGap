import type { Word } from './engine.ts';
import { matcher, type Term } from './guide.ts';

export function isEnglish(words: Word[]) {
  const sample = words
    .slice(0, 400)
    .map((w) => w.text)
    .join('');
  const latin = sample.match(/[a-z]/gi)?.length || 0;
  return latin > 0 && latin * 3 >= 2 * (sample.match(/\p{L}/gu)?.length || 0);
}
const title = /\b(?:mr|mrs|ms|dr|prof|sr|jr|st|gen|capt|rev|vs|fig)\.$|(?:\b[a-z]\.){1,}$/i;
const weakEnd =
  /\b(?:the|a|an|to|of|in|on|at|with|as|for|from|or|and|but|by|my|our|his|her|your|their|this|that|these|those|is|are|was|were|will|would|could|can|should|have|has|had|do|does|did|not|i|we|it|they|you|he|she|i'm|we're|it's|you're|there's|very|quite|just|getting|got|going)$/i;
const clause =
  /^(?:and|but|so|or|when|because|which|that|if|while|though|then|whether|where|who|how|why)\b/i;

// Score every permissible next break, including the cost of the remaining cues.
// Hard speaker and manual boundaries always outrank phrase preferences.
export function englishRows(
  words: Word[],
  limit: number,
  max: number,
  terms: Term[] = [],
  duration = Infinity,
) {
  const costs = new Float64Array(words.length + 1);
  const ends = new Uint32Array(words.length);
  const boundaries = new Set<number>();
  const source = words.map((w) => w.text).join('');
  for (const m of matcher(terms)(source))
    for (let k = m.start + 1; k < m.end; k++) boundaries.add(k);
  const offsets = [0];
  for (const w of words) offsets.push(offsets.at(-1)! + w.text.length);
  const labels = words.map((w) => w.text.trim());
  const sentence = labels.map((s) => /[.?!]["'”)]*$/.test(s) && !title.test(s));
  limit = Math.max(1, limit || 66);
  max = Math.max(1, max || 6000000);
  for (let i = words.length - 1; i >= 0; i--) {
    let speaker = words[i].speaker,
      crossed = 0;
    costs[i] = Infinity;
    for (let j = i; j < words.length; j++) {
      const w = words[j],
        next = words[j + 1],
        prev = words[j - 1];
      const n = offsets[j + 1] - offsets[i] - (w.text.length - w.text.trimEnd().length);
      const span = w.b - words[i].a;
      if (
        j > i &&
        !w.join &&
        (w.break ||
          (speaker && w.speaker && w.speaker !== speaker) ||
          w.a - prev.b > 1850000 ||
          n > limit ||
          span > max)
      )
        break;
      speaker ||= w.speaker;
      if (j > i) {
        if (sentence[j - 1]) crossed += 13;
        if (w.a - prev.b > 850000) crossed += 3;
      }
      if (next?.join) continue;
      const pause = next ? next.a - w.b : 0;
      const label = labels[j];
      const hard = !next || next.break || (speaker && next.speaker && speaker !== next.speaker);
      let penalty = 0;
      if (!hard && !sentence[j]) {
        penalty = /[,;:—]$/.test(label) ? 1 : clause.test(labels[j + 1]) ? 3 : 7;
        if (pause >= 400000) penalty = Math.max(0, penalty - (pause >= 600000 ? 6 : 3));
        if (weakEnd.test(label) || (/ing$/i.test(label) && !pause)) penalty += 14;
        if (title.test(label) || boundaries.has(offsets[j + 1])) penalty += 40;
        if (/^[A-Z][a-z]+$/.test(label) && /^[A-Z][a-z]+/.test(labels[j + 1])) penalty += 10;
      }
      const short = Math.max(0, 1.25 - span / 1e6);
      const score =
        costs[j + 1] +
        6 +
        crossed +
        penalty +
        short * short * 24 +
        (span < 1000000 ? 14 : 0) +
        (n < 9 ? 5 : 0) +
        Math.pow(n / limit, 3) * 3;
      if (score < costs[i]) {
        costs[i] = score;
        ends[i] = j + 1;
      }
    }
  }
  const result = [];
  for (let i = 0; i < words.length;) {
    const end = ends[i] || i + 1,
      part = words.slice(i, end),
      a = part[0].a;
    const stop = part.at(-1)!.b;
    // A short reading hold extends only the caption into silence, never its words.
    const hold = Math.min(
      words[end]?.a ?? duration,
      a + max,
      stop + 600000,
      Math.max(stop + 140000, a + 1200000),
    );
    result.push({
      first: i,
      last: end - 1,
      a,
      b: Math.max(stop, hold),
      text: part.map((w) => w.text).join(''),
      speaker: part.find((w) => w.speaker)?.speaker,
    });
    i = end;
  }
  return result;
}
