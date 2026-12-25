export type Term = { source: string; target: string };
export type Guide = { background: string; terms: Term[] };
export const blankGuide = (): Guide => ({ background: '', terms: [] });

export function parseTerms(input: string): Term[] {
  const terms = new Map<string, Term>();
  input
    .replace(/^\uFEFF/, '')
    .split(/\r?\n/)
    .forEach((line, i) => {
      if (!line.trim()) return;
      const parts = line.split(/\t|=>|→/).map((s) => s.trim().replace(/ +/g, ' '));
      const [source, target] = parts;
      if (parts.length !== 2 || !source || !target || parts.some((s) => s.length > 80))
        throw Error('第 ' + (i + 1) + ' 行请填写“原词 → 译词”，每项最多 80 个字符');
      const key = source.toLowerCase();
      if (terms.has(key) && terms.get(key)?.target !== target)
        throw Error('第 ' + (i + 1) + ' 行译法冲突，请检查 ' + source);
      terms.set(key, { source, target });
    });
  if (terms.size > 500) throw Error('单个术语表最多 500 条');
  return [...terms.values()];
}

// Match whole Latin words, but allow terms embedded in unspaced CJK text.
// Longer matches take precedence when two entries start at the same point.
export function matcher(terms: Term[]) {
  const byKey = new Map(terms.map((t) => [t.source.toLowerCase(), t]));
  const entries = [...byKey.keys()].sort((a, b) => b.length - a.length);
  const pattern = entries
    .map((s) => {
      const escaped = s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/ +/g, '\\s+');
      return (
        (/^[\p{Script=Latin}\d_]/u.test(s) ? '(?<![\\p{Script=Latin}\\d_])' : '') +
        escaped +
        (/[\p{Script=Latin}\d_]$/u.test(s) ? '(?![\\p{Script=Latin}\\d_])' : '')
      );
    })
    .join('|');
  const re = pattern ? new RegExp(pattern, 'giu') : null;
  return (text: string) => {
    const matches: { start: number; end: number; term: Term }[] = [];
    if (re)
      for (const m of text.matchAll(re)) {
        const term = byKey.get(m[0].toLowerCase().replace(/\s+/g, ' '));
        if (term) matches.push({ start: m.index!, end: m.index! + m[0].length, term });
      }
    return matches;
  };
}
export function termsFor(find: ReturnType<typeof matcher>, text: string) {
  return [...new Set(find(text).map((m) => m.term))];
}
export function applyGuide(
  cues: any[],
  lang: string,
  old: Guide,
  guide: Guide,
  includeLegacy = false,
) {
  const before = matcher(old.terms),
    after = matcher(guide.terms);
  for (const cue of cues) {
    const record = cue.translations?.[lang];
    if (!record || !(record.machine === true || (includeLegacy && record.machine === undefined)))
      continue;
    if (
      old.background !== guide.background ||
      (includeLegacy && record.machine === undefined) ||
      JSON.stringify(termsFor(before, record.source)) !==
        JSON.stringify(termsFor(after, record.source))
    )
      record.stale = true;
  }
}
