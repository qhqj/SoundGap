export type Span = { a: number; b: number };
export type Word = Span & {
  text: string;
  speaker?: string;
  review?: boolean;
  break?: boolean;
  join?: boolean;
};
export function overlap(x: Span, y: Span) {
  return x.a < y.b && y.a < x.b;
}
export function union(items: Span[], end = Number.MAX_SAFE_INTEGER) {
  const result: Span[] = [];
  for (let { a, b } of [...items].sort((x, y) => x.a - y.a)) {
    a = Math.max(0, Math.round(a));
    b = Math.min(end, Math.round(b));
    if (!(b > a)) continue;
    const last = result.at(-1);
    if (last && last.b >= a) last.b = Math.max(last.b, b);
    else result.push({ a, b });
  }
  return result;
}
export function subtract(base: Span[], remove: Span[]) {
  const result: Span[] = [],
    cuts = union(remove);
  for (const s of union(base)) {
    let a = s.a;
    for (const c of cuts) {
      if (c.b <= a) continue;
      if (c.a >= s.b) break;
      if (c.a > a) result.push({ a, b: c.a });
      a = c.b;
    }
    if (a < s.b) result.push({ a, b: s.b });
  }
  return result;
}
export const duration = (xs: Span[]) => union(xs).reduce((n, x) => n + x.b - x.a, 0);
export function mapping(length: number, cuts: Span[]) {
  const keep = subtract([{ a: 0, b: length }], cuts);
  let total = 0;
  const clips = keep.map(({ a, b }) => {
    const start = total;
    total += b - a;
    return { a, b, start, end: total };
  });
  return {
    keep,
    clips,
    total,
    output(t: number) {
      let c = clips.find((c) => t < c.b);
      return c ? c.start + Math.max(0, t - c.a) : total;
    },
    source(t: number) {
      let c = clips.find((c) => t < c.end);
      return c ? c.a + Math.max(0, t - c.start) : (clips.at(-1)?.b ?? 0);
    },
  };
}
export function rows(words: Word[], limit = 32, max = 8e6) {
  let out: any[] = [],
    row: any;
  words.forEach((w, i) => {
    if (
      !row ||
      (!w.join &&
        (w.break ||
          row.speaker !== w.speaker ||
          w.a - row.b > 550000 ||
          w.b - row.a > max ||
          row.text.length + w.text.length > limit ||
          /[。？！!?；]\s*$/.test(row.text)))
    ) {
      row = { a: w.a, b: w.b, text: '', first: i, last: i, speaker: w.speaker };
      out.push(row);
    }
    row.text += w.text;
    row.b = w.b;
    row.last = i;
  });
  return out;
}
export function search(words: Word[], query: string, opt: any = {}, cuts: Span[] = []) {
  const clean = (s: string) =>
    Array.from(s)
      .filter((c) => !(opt.space && /\s/u.test(c)) && !(opt.punct && /\p{P}/u.test(c)))
      .join('');
  let text = '',
    map: number[] = [];
  words.forEach((w, i) => {
    const s = clean(w.text);
    text += s;
    for (let j = 0; j < s.length; j++) map.push(i);
  });
  const terms = (opt.multi ? query.split('\n') : [query])
    .map(clean)
    .filter(Boolean)
    .sort((x, y) => y.length - x.length);
  if (!query || (!opt.regex && !terms.length)) return [];
  const expr = opt.regex
    ? query
    : terms.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|');
  const re = new RegExp(expr, opt.case ? 'gu' : 'giu'),
    result: any[] = [];
  for (const m of text.matchAll(re)) {
    if (!m[0]) continue;
    const first = map[m.index!],
      last = map[m.index! + m[0].length - 1],
      a = words[first].a,
      b = words[last].b;
    if (opt.speaker && words.slice(first, last + 1).some((w) => w.speaker !== opt.speaker))
      continue;
    if (a < Number(opt.from || 0) * 1e6 || (opt.to && b > Number(opt.to) * 1e6)) continue;
    if (opt.live && cuts.some((c) => overlap(c, { a, b }))) continue;
    result.push({ a, b, first, last, text: m[0], id: first + '-' + last });
  }
  return result;
}
export function projectCues(cues: any[], length: number, cuts: Span[]) {
  const m = mapping(length, cuts);
  const result: any[] = [];
  for (const c of [...cues].sort((a, b) => a.a - b.a)) {
    const words = c.tokens?.filter(
      (w: Word) => !cuts.some((s) => s.a <= (w.a + w.b) / 2 && (w.a + w.b) / 2 < s.b),
    );
    const text = words ? (c.prefix || '') + words.map((w: Word) => w.text).join('') : c.text;
    if (!text.trim() || (words && !words.length)) continue;
    const a = m.output(c.a),
      b = m.output(c.b);
    if (b - a < 10000) continue;
    if (result.length && result.at(-1).b > a) result.at(-1).b = a;
    result.push({ a, b, text, origin: c });
  }
  return result.filter((s) => s.b > s.a);
}
export function jobsFor(
  length: number,
  cuts: Span[],
  targets: Span[],
  cues: any[],
  batch: boolean,
  lang = 'en',
  view: CaptionView = '原文',
) {
  const all = [{ a: 0, b: length }];
  const ranges = targets.length ? union(targets, length) : all;
  return (batch ? ranges.map((t) => [t]) : [ranges])
    .map((group) => {
      const keep = subtract(group, cuts);
      return {
        keep,
        cues: projectCues(cues, length, subtract(all, keep)).map((cue) => ({
          a: cue.a,
          b: cue.b,
          text: captionText(cue, lang, view, true),
        })),
      };
    })
    .filter((j) => j.keep.length);
}

export type CaptionView = '原文' | '双语' | '译文';
export function translated(c: any, lang: string): string {
  const record = c.origin.translations?.[lang];
  return record?.source === c.text && !record.stale ? record.text.trim() : '';
}
export function captionText(c: any, lang: string, view: CaptionView, strict = false) {
  if (view === '原文') return c.text;
  const line = translated(c, lang);
  if (!line) {
    if (strict) throw Error('导出范围中有缺失或失效的译文。请补译、调整选区或改用原文。');
    return view === '双语' ? c.text : '';
  }
  return view === '译文' ? line : c.text + '\n' + line;
}

// Prefer punctuation and whole words over a hard character wrap. Score possible
// breaks backwards so the last few characters don't end up in a flash cue.
export function balancedRows(words: Word[], limit: number, max: number) {
  const segments = new Intl.Segmenter('zh', { granularity: 'word' });
  const boundaries = new Set(
    Array.from(segments.segment(words.map((w) => w.text).join('')), (s) => s.index),
  );
  const costs = new Float64Array(words.length + 1);
  const next = new Uint32Array(words.length);
  let offset = words.reduce((n, w) => n + w.text.length, 0);
  for (let i = words.length - 1; i >= 0; i--) {
    const start = words[i];
    offset -= start.text.length;
    let crossed = 0;
    let count = 0,
      speaker = start.speaker;
    costs[i] = Infinity;
    for (let j = i; j < words.length; j++) {
      const w = words[j],
        prev = words[j - 1];
      count += w.text.length;
      const span = w.b - start.a;
      if (
        j > i &&
        !w.join &&
        (w.break ||
          (speaker && w.speaker && speaker !== w.speaker) ||
          w.a - prev.b > 550000 ||
          span > max ||
          count > limit)
      )
        break;
      if (j > i && /[。？！!?；]\s*$/.test(prev.text)) crossed += 9;
      speaker ||= w.speaker;
      if (words[j + 1]?.join) continue;
      const pause = /[，、。？！!?；,.;]\s*$/.test(w.text);
      const penalty =
        (j === words.length - 1 || pause ? 0 : boundaries.has(offset + count) ? 4 : 10) +
        (span < 800000 ? 15 : 0) +
        (count < 4 ? 6 : 0);
      const cost = costs[j + 1] + 5 + crossed + penalty + (1 - count / limit) ** 2;
      if (cost < costs[i]) {
        costs[i] = cost;
        next[i] = j + 1;
      }
    }
  }
  const result = [];
  for (let i = 0; i < words.length;) {
    const end = next[i] || i + 1,
      part = words.slice(i, end);
    result.push({
      a: words[i].a,
      b: words[end - 1].b,
      first: i,
      last: end - 1,
      speaker: part.find((w) => w.speaker)?.speaker,
      text: part.map((w) => w.text).join(''),
    });
    i = end;
  }
  return result;
}
