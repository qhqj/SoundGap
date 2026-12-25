<script setup lang="ts">
import {
  ref,
  shallowRef,
  reactive,
  computed,
  watch,
  onMounted,
  onBeforeUnmount,
  nextTick,
} from 'vue';
import {
  AudioLines,
  FilePlus2,
  FolderOpen,
  Import,
  Save,
  Settings,
  Play,
  Pause,
  StepForward,
  StepBack,
  Maximize,
  Volume2,
  VolumeX,
  RotateCcw,
  RotateCw,
  X,
  History,
  Undo2,
  Redo2,
  Mic,
  Subtitles,
  Upload,
  Search,
  ChevronDown,
  ChevronUp,
  ListFilter,
  Trash2,
  Repeat2,
  Download,
  Pencil,
  Music2,
  Folder,
  LocateFixed,
  Headphones,
  Bookmark,
  CheckSquare,
  Square,
  FileText,
  Languages,
} from 'lucide-vue-next';
import Timeline from './Timeline.vue';
import { blankGuide, applyGuide, matcher, parseTerms, termsFor, type Guide } from './guide.ts';
import { englishRows, isEnglish } from './english.ts';
const elapsed = ref(0),
  started = ref(0);
let ticker = 0;
const api = {
    ...window.sg,
    call: (op: string, d: any = {}) => window.sg.call(op, JSON.parse(JSON.stringify(d))),
  },
  media = shallowRef<any>(),
  video = ref<HTMLVideoElement>(),
  timeline = ref<any>(),
  viewer = ref<HTMLElement>();
const videoAspect = ref(0);
function loaded() {
  const v = video.value;
  videoAspect.value = v?.videoHeight ? v.videoWidth / v.videoHeight : 0;
  seek(time.value);
}
const meta = computed(() => media.value?.meta),
  length = computed(() => meta.value?.duration || 0);
const path = ref(''),
  file = ref(''),
  track = ref(0),
  time = ref(0),
  playing = ref(false),
  volume = ref(0.85),
  muted = ref(false),
  speed = ref(1),
  scale = ref(1);
const width = ref(38),
  height = ref(38),
  busy = ref(''),
  progress = ref(0),
  error = ref(''),
  status = ref('就绪'),
  panel = ref(''),
  prefs = ref<any>({ recent: [], installed: [] }),
  hidden = ref<boolean[]>([]),
  locks = ref<boolean[]>([]);
let retry: (() => any) | null = null,
  frames = new Float64Array(),
  raf = 0,
  saving = 0,
  dirty = ref(false);
const empty = () => ({
  words: [] as any[],
  raw: [] as any[],
  cuts: [] as any[],
  mutes: [] as any[],
  captions: [] as any[],
  targetLang: 'en',
  guides: {} as Record<string, Guide>,
  captionView: '原文' as CaptionView,
  marks: [] as number[],
});
const state = ref(empty()),
  selection = ref<any[]>([]);
function fmt(us: number) {
  const ms = Math.floor(us / 1000);
  return (
    [Math.floor(ms / 3600000), Math.floor(ms / 60000) % 60, Math.floor(ms / 1000) % 60]
      .map((n) => String(n).padStart(2, '0'))
      .join(':') +
    '.' +
    String(ms % 1000).padStart(3, '0')
  );
}
function fail(e: any) {
  retry = null;
  error.value = String(e.message || e).replace(/^Error invoking remote method 'sg': Error: /, '');
}
async function run(name: string, fn: () => Promise<any>) {
  if (busy.value) return;
  busy.value = name;
  error.value = '';
  progress.value = 0;
  started.value = Date.now();
  elapsed.value = 0;
  ticker = window.setInterval(() => (elapsed.value = (Date.now() - started.value) / 1000), 500);
  try {
    await fn();
    status.value = name + '完成';
  } catch (e) {
    fail(e);
    retry = () => run(name, fn);
  } finally {
    clearInterval(ticker);
    busy.value = '';
    progress.value = 0;
  }
}
const settings = async () => (prefs.value = await api.call('settings'));
onMounted(() => {
  settings().then(loadPreferences);
  api.listen((d) => {
    busy.value = d.stage;
    progress.value = d.progress;
  });
  window.addEventListener('keydown', key);
});
window.addEventListener('beforeunload', () => {
  if (media.value && dirty.value) window.sg.flush(JSON.parse(JSON.stringify(project())));
});
onBeforeUnmount(() => {
  clearInterval(reverseTimer);
  cancelAnimationFrame(raf);
  window.removeEventListener('keydown', key);
});
const base = () => ({ path: path.value, track: track.value, fingerprint: meta.value?.fingerprint });
function project() {
  return {
    ...base(),
    version: 1,
    style,
    cueOptions,
    history: undoList.value.slice(-3),
    dict: dict.value,
    plans: plans.value,
    disabled: disabled.value,
    meta: meta.value,
    state: state.value,
    time: time.value,
  };
}
function change() {
  remember();
  dirty.value = true;
  autosaved.value = false;
  clearTimeout(saving);
  saving = window.setTimeout(auto, 550);
}
const autosaved = ref(false);
async function auto() {
  if (media.value)
    try {
      await api.call('auto', { project: project() });
      autosaved.value = true;
    } catch (e) {
      fail(e);
    }
}
async function save(as = false) {
  if (!media.value) return;
  try {
    const f = await api.call('save', { file: as ? '' : file.value, project: project() });
    if (f) {
      file.value = f;
      dirty.value = false;
      status.value = '项目已保存';
      settings();
    }
  } catch (e) {
    fail(e);
  }
}
async function load(f: string, restore?: any, proxy = false) {
  if (!f) return;
  clearInterval(reverseTimer);
  const pr = restore?.project,
    t = pr?.track || 0;
  const data = await api.call('open', { path: f, track: t, proxy });
  if (pr && pr.meta.fingerprint !== data.meta.fingerprint)
    throw Error('素材指纹不匹配，项目未替换');
  video.value?.pause();
  frames = data.frames
    ? Float64Array.from(
        new BigInt64Array(Uint8Array.from(atob(data.frames), (c) => c.charCodeAt(0)).buffer) as any,
        Number,
      )
    : new Float64Array();
  media.value = { ...data, track: t, pts: frames };
  path.value = f;
  file.value = restore?.file || '';
  track.value = t;
  query.value = '';
  playlist = [];
  state.value = { ...empty(), ...pr?.state };
  Object.assign(style, pr?.style);
  Object.assign(cueOptions, defaultCues(), pr?.cueOptions);
  last = snapshot();
  undoList.value = pr?.history || [];
  redoList.value = [];
  if (pr?.dict) dict.value = pr.dict;
  plans.value = pr?.plans || {};
  disabled.value = pr?.disabled || [];
  ignored.value = [];
  pauses.value = [];
  selection.value = [];
  time.value = pr?.time || 0;
  dirty.value = false;
  panel.value = '';
  await nextTick();
  settings();
  await auto();
}
function fresh() {
  if (busy.value) return;
  clearInterval(reverseTimer);
  if (dirty.value && !confirm('放弃未保存的更改？')) return;
  clearTimeout(saving);
  video.value?.pause();
  media.value = null;
  path.value = file.value = '';
  state.value = empty();
  Object.assign(cueOptions, defaultCues());
  last = snapshot();
  undoList.value = [];
  redoList.value = [];
  pauses.value = [];
  selection.value = [];
  time.value = 0;
  dirty.value = false;
  settings();
}
function open(op = 'pick', arg?: any) {
  if (dirty.value && !confirm('当前项目有未保存的更改，继续打开？')) return;
  run('打开素材', async () => {
    let d = op === 'drop' ? await api.drop(arg) : await api.call(op, arg);
    if (d) await load(typeof d === 'string' ? d : d.project.path, d.project ? d : undefined);
  });
}
function proxy() {
  if (!media.value || media.value.proxy) {
    fail('预览解码失败');
    return;
  }
  setTimeout(
    () => run('兼容预览', () => load(path.value, { file: file.value, project: project() }, true)),
    100,
  );
}
async function visible(a: number, b: number, count: number) {
  if (busy.value || !meta.value?.video) return;
  const m = media.value;
  try {
    const data = await api.call('thumbs', { ...base(), a, b, count });
    if (m === media.value) timeline.value.sprite(data, a, b);
  } catch {}
}
function resize(horizontal: boolean, e: PointerEvent) {
  const move = (ev: PointerEvent) => {
    if (horizontal) width.value = Math.min(60, Math.max(29, (ev.clientX / innerWidth) * 100));
    else
      height.value = Math.min(58, Math.max(25, ((innerHeight - ev.clientY) / innerHeight) * 100));
  };
  window.addEventListener('pointermove', move);
  window.addEventListener('pointerup', () => window.removeEventListener('pointermove', move), {
    once: true,
  });
}
function seek(t: number) {
  if (!video.value) return;
  time.value = Math.max(0, Math.min(length.value, Math.round(t)));
  video.value.currentTime = time.value / 1e6;
}
function startTick() {
  playing.value = true;
  cancelAnimationFrame(raf);
  tick();
}
function tick() {
  const v = video.value;
  if (!v) return;
  time.value = Math.round(v.currentTime * 1e6);
  if (!checkPlaylist() && !v.paused) skip();
  if (!v.paused) raf = requestAnimationFrame(tick);
}
function toggle() {
  clearInterval(reverseTimer);
  const v = video.value;
  if (!v) return;
  playlist = [];
  if (v.paused) v.play().catch(fail);
  else v.pause();
}
function frame(t: number, dir: number) {
  if (!frames.length) return t + dir * 10000;
  let a = 0,
    b = frames.length;
  while (a < b) {
    let mid = (a + b) >> 1;
    if (frames[mid] < (dir === 1 ? t + 5 : t - 5)) a = mid + 1;
    else b = mid;
  }
  return frames[a + (dir < 0 ? -1 : 0)] ?? (dir > 0 ? length.value : 0);
}
function step(dir: number) {
  playlist = [];
  clearInterval(reverseTimer);
  video.value?.pause();
  seek(frame(time.value, dir));
}
function split(t: number) {
  if (!locks.value.some(Boolean) && !state.value.marks.includes(t)) {
    state.value.marks = [...state.value.marks, t].sort((a, b) => a - b);
    change();
  }
}
function key(e: KeyboardEvent) {
  const k = e.key.toLowerCase(),
    cmd = e.metaKey || e.ctrlKey;
  if (cmd && k === 'f' && !panel.value) {
    e.preventDefault();
    tab.value = '转写文本';
    nextTick(() => searchBox.value?.focus());
    return;
  }
  if (k === 'escape') {
    if (panel.value) {
      panel.value = '';
      return;
    }
    query.value = '';
    playlist = [];
    clearInterval(reverseTimer);
    panel.value = '';
    selection.value = [];
    return;
  }
  if (cmd && k === 'o') {
    e.preventDefault();
    return open('project');
  }
  if (cmd && k === 's') {
    e.preventDefault();
    return save(e.shiftKey);
  }
  if (panel.value || /INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement)?.tagName)) return;
  if (cmd && k === 'z') {
    e.preventDefault();
    historyMove(e.shiftKey);
    return;
  }
  if (k === 'delete' || k === 'backspace') apply('删除');
  if (k === 'enter' && query.value) jump(e.shiftKey ? -1 : 1);
  if (k === 'i')
    selection.value = [
      {
        a: time.value,
        b: selection.value[0]?.b > time.value ? selection.value[0].b : length.value,
      },
    ];
  if (k === 'o')
    selection.value = [
      { a: selection.value[0]?.a < time.value ? selection.value[0].a : 0, b: time.value },
    ];
  if (['j', 'k', 'l'].includes(k)) shuttle(k);
  if (k === ' ') {
    e.preventDefault();
    toggle();
  }
  if (k === 'arrowleft' || k === 'arrowright') step(k === 'arrowleft' ? -1 : 1);
  if (k === '+' || k === '=' || k === '-') timeline.value.scale(k === '-' ? 0.5 : 2);
}
import { rows, search, overlap, duration, union, mapping, subtract } from './engine.ts';
const query = ref(''),
  searchBox = ref<HTMLInputElement>(),
  follow = ref(true),
  filters = ref(false),
  loop = ref(false),
  excluded = ref<string[]>([]),
  tab = ref('转写文本');
const options = reactive({
  space: true,
  punct: false,
  case: false,
  regex: false,
  multi: false,
  speaker: '',
  from: '',
  to: '',
  live: true,
});
const model = ref('Qwen3-ASR-1.7B-8bit'),
  speakers = ref(false),
  language = ref('Chinese'),
  context = ref(0.5);
const wordList = computed(() => state.value.words),
  sentences = computed(() => rows(wordList.value));
const speakerCount = ref(0);
const speakerNames = computed(() => [
  ...new Set(wordList.value.map((w) => w.speaker).filter(Boolean)),
]);
const current = ref(-1);
const hits = computed(() => {
  try {
    return search(wordList.value, query.value, options, state.value.cuts);
  } catch {
    return null;
  }
});
const matches = computed<any[]>(() =>
  (hits.value || []).filter((m: any) => !excluded.value.includes(m.id)),
);
const hitWords = computed(() => {
  let s = new Set();
  for (const m of matches.value) for (let i = m.first; i <= m.last; i++) s.add(i);
  return s;
});
const activeIndex = computed(() => {
  const a = wordList.value;
  let l = 0,
    r = a.length;
  while (l < r) {
    const m = (l + r) >> 1;
    if (a[m].a <= time.value) l = m + 1;
    else r = m;
  }
  return l && a[l - 1].b > time.value ? l - 1 : -1;
});
const activeRow = computed(() =>
  sentences.value.find((r) => r.first <= activeIndex.value && r.last >= activeIndex.value),
);
watch(activeRow, (r) => {
  if (r && follow.value && playing.value)
    document.querySelector('#r' + r.first)?.scrollIntoView({ block: 'nearest' });
});
watch(
  [query, options],
  () => {
    excluded.value = [];
    selection.value = [];
    current.value = -1;
    nextTick(() => jump(1));
  },
  { deep: true },
);
const points = computed(() => [
  ...state.value.marks,
  ...[...wordList.value, ...pauses.value, ...state.value.cuts, ...state.value.mutes].flatMap(
    (w) => [w.a, w.b],
  ),
]);
function jump(step: number) {
  const n = matches.value.length;
  if (!n) {
    current.value = -1;
    return;
  }
  current.value = (current.value + step + n) % n;
  const m = matches.value[current.value];
  seek(m.a);
  selection.value = [];
  document.querySelector('[data-word="' + m.first + '"]')?.scrollIntoView({ block: 'center' });
}
function exclude() {
  const m = matches.value[current.value];
  if (!m) return;
  const list = selection.value.filter((s) => s.id !== m.id);
  excluded.value.push(m.id);
  current.value--;
  jump(1);
  selection.value = list;
}
function wordClass(i: number) {
  const w = wordList.value[i],
    m = matches.value[current.value];
  return {
    hit: hitWords.value.has(i),
    focus: m && i >= m.first && i <= m.last,
    spoken: i === activeIndex.value,
    deleted: state.value.cuts.some((c) => overlap(w, c)),
    quiet: state.value.mutes.some((c) => overlap(w, c)),
    review: w.review,
    chosen: selection.value.some((c) => overlap(w, c)),
  };
}
function wordSelect() {
  const s = getSelection();
  if (!s || s.isCollapsed) return;
  const range = s.getRangeAt(0),
    start = (range.startContainer.parentElement as HTMLElement)?.dataset.word,
    end = (range.endContainer.parentElement as HTMLElement)?.dataset.word;
  if (start === undefined || end === undefined) return;
  const first = +start,
    last = +end;
  selection.value = [
    {
      a: wordList.value[first].a,
      b: wordList.value[last].b,
      first,
      last,
      text: wordList.value
        .slice(first, last + 1)
        .map((w) => w.text)
        .join(''),
    },
  ];
  seek(selection.value[0].a);
}
function choose(row: any) {
  if (selection.value.some((s) => s.a === row.a && s.b === row.b))
    selection.value = selection.value.filter((s) => s.a !== row.a || s.b !== row.b);
  else selection.value = [...selection.value, row];
}
const targets = computed(() =>
  selection.value.length
    ? selection.value
    : matches.value[current.value]
      ? [matches.value[current.value]]
      : [],
);
let playlist: any[] = [],
  clip = 0;
function audition(items = targets.value) {
  if (!items.length) return;
  clearInterval(reverseTimer);
  playlist = union(
    items.map((x) => ({ a: x.a - context.value * 1e6, b: x.b + context.value * 1e6 })),
    length.value,
  );
  clip = 0;
  seek(playlist[0].a);
  video.value?.play().catch(fail);
}
function checkPlaylist() {
  if (!playlist.length) return false;
  if (time.value >= playlist[clip].b) {
    if (++clip >= playlist.length) {
      clip = 0;
      if (!loop.value) {
        playlist = [];
        video.value?.pause();
        return true;
      }
    }
    seek(playlist[clip].a);
  }
  return true;
}
function recognize(range?: any, corrected?: string) {
  if (
    state.value.words.length &&
    !range &&
    !confirm('重新识别会替换当前工作文本和字幕。保留原始记录和剪辑，继续？')
  )
    return;
  panel.value = '';
  run('识别', async () => {
    const result = await api.call('asr', {
      ...base(),
      asr: model.value,
      speakers: speakers.value,
      language: language.value || null,
      ...(range && { a: range.a, b: range.b }),
      corrected,
    });
    if (!result.words.length) throw Error('没有可对齐的文字，请检查音轨');
    state.value.raw.push({
      ...result,
      words: undefined,
      original: result.words.map((w: any) => ({ ...w })),
      offset: range?.a || 0,
      model: model.value,
    });
    if (speakers.value && speakerCount.value) {
      const counts: Record<string, number> = {};
      for (const w of result.words)
        for (const id of w.speaker.split('+').filter(Boolean))
          counts[id] = (counts[id] || 0) + w.b - w.a;
      const kept = Object.keys(counts)
        .sort((a, b) => counts[b] - counts[a])
        .slice(0, speakerCount.value);
      for (const w of result.words)
        w.speaker = w.speaker
          .split('+')
          .filter((id: string) => kept.includes(id))
          .join('+');
    }
    state.value.words = range
      ? [...wordList.value.filter((w) => !overlap(w, range)), ...result.words].sort(
          (x, y) => x.a - y.a,
        )
      : result.words;
    if (!range) state.value.captions = [];
    ignored.value = [];
    tab.value = '转写文本';
    change();
  });
}
const edit = ref<any>({});
function editRow(row: any) {
  edit.value = {
    ...row,
    oldSpeaker: row.speaker,
    all: false,
    begin: row.a / 1e6,
    end: row.b / 1e6,
  };
  panel.value = '编辑转写';
}
function boundary(merge = false) {
  const row = edit.value;
  if (merge) {
    const next = wordList.value[row.last + 1];
    if (!next) return;
    next.join = true;
    next.break = false;
  } else {
    const w = wordList.value
      .slice(row.first + 1, row.last + 1)
      .find((w) => w.a >= time.value - 1000);
    if (!w || time.value <= row.a || time.value >= row.b) return fail('请先将播放头置于句内');
    w.break = true;
    w.join = false;
  }
  change();
  panel.value = '';
}
function correct() {
  const e = edit.value,
    original = wordList.value.slice(e.first, e.last + 1);
  const a = Math.round(e.begin * 1e6),
    b = Math.round(e.end * 1e6);
  if (
    !e.text.trim() ||
    a < 0 ||
    b <= a ||
    b > length.value ||
    a < (wordList.value[e.first - 1]?.a ?? 0) ||
    b > (wordList.value[e.last + 1]?.b ?? length.value)
  )
    return fail('请检查文字和时间');
  if (e.all) for (const w of wordList.value) if (w.speaker === e.oldSpeaker) w.speaker = e.speaker;
  const same =
    original.map((w) => w.text).join('').length === e.text.length && a === e.a && b === e.b;
  if (same) {
    let n = 0;
    for (const w of original) {
      w.speaker = e.speaker;
      w.text = e.text.slice(n, n + w.text.length);
      n += w.text.length;
    }
  } else
    wordList.value.splice(e.first, e.last - e.first + 1, {
      text: e.text,
      a,
      b,
      speaker: e.speaker,
      review: true,
    });
  state.value.words.sort((x, y) => x.a - y.a);
  change();
  panel.value = '';
}

function hasSelection() {
  return !getSelection()?.isCollapsed;
}
const undoList = shallowRef<string[]>([]),
  redoList = shallowRef<string[]>([]);
function snapshot() {
  return JSON.stringify({ ...state.value, raw: [] });
}
let last = snapshot();
function remember() {
  const now = snapshot();
  if (now !== last) {
    undoList.value = [...undoList.value.slice(-19), last];
    last = now;
    redoList.value = [];
  }
}
function historyMove(reverse: boolean) {
  const from = reverse ? redoList : undoList,
    to = reverse ? undoList : redoList;
  if (!from.value.length) return;
  to.value = [...to.value, last];
  last = from.value.at(-1)!;
  from.value = from.value.slice(0, -1);
  state.value = { ...empty(), ...JSON.parse(last), raw: state.value.raw };
  selection.value = [];
  change();
}
const edited = ref(true),
  map = computed(() => mapping(length.value, state.value.cuts));
const silent = computed(
  () =>
    edited.value &&
    !playlist.length &&
    state.value.mutes.some((c) => c.a <= time.value && time.value < c.b),
);
function skip() {
  if (!edited.value) return;
  const c = state.value.cuts.find((c) => time.value >= c.a && time.value < c.b);
  if (c) seek(c.b);
}
const dict = ref('嗯嗯 啊啊 嗯 啊 呃 额 哦 那个 这个 就是 然后 怎么说呢 对吧 是吧 我我我 这个这个'),
  plans = ref<Record<string, string>>({}),
  plan = ref('默认'),
  disabled = ref<string[]>([]);
const terms = computed(() => [...new Set(dict.value.split(/\s+/).filter(Boolean))]);
const kind = ref('语气词'),
  pauses = ref<any[]>([]),
  ignored = ref<string[]>([]),
  threshold = ref(-40),
  minimum = ref(1.5),
  protect = ref(0.08),
  retain = ref(0.4),
  vad = ref(true),
  region = ref(false);
const candidates = computed(() => {
  if (kind.value === '停顿')
    return pauses.value.filter((w) => !state.value.cuts.some((c) => overlap(w, c)));
  const words = wordList.value;
  const list = search(
    words,
    terms.value.filter((w) => !disabled.value.includes(w)).join('\n'),
    { multi: true, live: true, space: true },
    state.value.cuts,
  );
  return list.map((m) => {
    const prev = words[m.first - 1],
      next = words[m.last + 1],
      pure = /^[嗯呃额啊哦]+$/.test(m.text);
    const gap = !prev || m.a - prev.b > 140000 || /[，。！？]$/.test(prev.text);
    const isolated = !next || next.a - m.b > 130000 || /[，。！？]$/.test(words[m.last].text);
    const suggest =
      pure &&
      gap &&
      isolated &&
      m.b - m.a < 1400000 &&
      !words.slice(m.first, m.last + 1).some((w) => w.review);
    return {
      ...m,
      suggest,
      reason: suggest ? '短促且独立' : pure ? '与上下文连读或对齐待核对' : '可能有实际含义',
    };
  });
});
const available = computed(() => candidates.value.filter((s) => !ignored.value.includes(s.id)));
function detect() {
  const target = region.value ? union(selection.value) : [];
  if (region.value && !target.length) return fail('请先在时间轴选择检测区域');
  run('检测停顿', async () => {
    const out = await api.call('silence', {
      ...base(),
      threshold: threshold.value,
      minimum: Math.round(minimum.value * 1e6),
      protect: Math.round(protect.value * 1e6),
      vad: vad.value,
    });
    pauses.value = out
      .filter((s: any) => !target.length || target.some((t) => s.a >= t.a && s.b <= t.b))
      .map((s: any) => ({ ...s, id: 'p' + s.a, reason: '低能量 · 需试听' }));
    ignored.value = [];
    selection.value = [];
  });
}
function ignore(s: any) {
  if (ignored.value.includes(s.id)) ignored.value = ignored.value.filter((id) => id !== s.id);
  else {
    ignored.value.push(s.id);
    selection.value = selection.value.filter((m) => s.id !== m.id);
  }
}
function apply(op: string) {
  let items = union(targets.value, length.value);
  if (!items.length) return;
  if (locks.value[2] || (op !== '静音' && locks.value.some(Boolean)))
    return fail('请先解锁关联轨道');
  const st = state.value;
  if (op === '缩短')
    items = union(
      items.map((s) => ({ a: s.a + retain.value * 5e5, b: s.b - retain.value * 5e5 })),
      length.value,
    );
  if (op === '仅保留') items = subtract([{ a: 0, b: length.value }], items);
  const affected =
    op === '恢复'
      ? duration(items) - duration(subtract(items, [...st.cuts, ...st.mutes]))
      : duration(subtract(items, op === '静音' ? [...st.cuts, ...st.mutes] : st.cuts));
  if (!affected) return fail('没有可更改的区间');
  if (!['静音', '恢复'].includes(op) && affected >= map.value.total)
    return fail('请至少保留一段素材');
  const uncertain = wordList.value.some((w) => w.review && items.some((item) => overlap(item, w)));
  if (
    !confirm(
      (uncertain ? '选区含未独立对齐的字，操作作用于整个标记组。请先试听确认。\n' : '') +
        op +
        ' · ' +
        items.length +
        ' 段，共影响 ' +
        (affected / 1e6).toFixed(3) +
        ' 秒\n' +
        items
          .slice(0, 5)
          .map((s) => fmt(s.a) + ' — ' + fmt(s.b))
          .join('\n') +
        (items.length > 5 ? '\n…' : ''),
    )
  )
    return;
  if (op === '恢复') {
    st.cuts = subtract(st.cuts, items);
    st.mutes = subtract(st.mutes, items);
  } else if (op === '静音') st.mutes = union([...st.mutes, ...items]);
  else st.cuts = union([...st.cuts, ...items]);
  selection.value = [];
  playlist = [];
  current.value = matches.value.length ? 0 : -1;
  edited.value = true;
  skip();
  change();
}
function adjust(side: 'a' | 'b', n: number, byFrame = false) {
  const x = targets.value[0];
  if (!x) return;
  const y = {
    ...x,
    [side]: Math.max(0, Math.min(length.value, byFrame ? frame(x[side], n) : x[side] + n * 1000)),
  };
  if (y.b > y.a) {
    selection.value = [y, ...targets.value.slice(1)];
    seek(y[side]);
  }
}
function splitAt(t: number) {
  const a = Math.max(0, ...state.value.marks.filter((m) => m < t)),
    b = Math.min(length.value, ...state.value.marks.filter((m) => m > t));
  selection.value = [{ a, b }];
}
let reverseTimer = 0;
function shuttle(k: string) {
  clearInterval(reverseTimer);
  video.value?.pause();
  if (k === 'j')
    reverseTimer = window.setInterval(() => {
      if (time.value <= 0) clearInterval(reverseTimer);
      seek(time.value - 80000);
    }, 80);
  if (k === 'l') video.value?.play();
}
async function importWords() {
  try {
    const d = await api.call('dictionary');
    if (d) dict.value = d.join(' ');
  } catch (e) {
    fail(e);
  }
}
watch(tab, () => {
  selection.value = [];
  query.value = '';
  filters.value = false;
});
watch(kind, () => {
  selection.value = [];
  ignored.value = [];
});
function copyTime() {
  navigator.clipboard.writeText(fmt(time.value)).catch(fail);
}
import {
  projectCues,
  jobsFor,
  captionText,
  translated,
  balancedRows,
  type CaptionView,
} from './engine.ts';
const style = reactive({
  font: 'PingFang SC',
  size: 42,
  color: '#ffffff',
  edge: '#000000',
  stroke: 2,
  bold: false,
  margin: 45,
  background: false,
});
const defaultCues = () => ({
  smartEnglish: true,
  englishLimit: 66,
  joinShort: false,
  limit: 22,
  max: 6,
  punct: true,
  names: false,
  fillers: true,
});
const cueOptions = reactive(defaultCues());
const out = reactive({
  ext: 'mp4',
  sub: 'none',
  view: '原文' as CaptionView,
  hw: true,
  codec: 'h264',
  width: 0,
  fps: 0,
  bitrate: 6,
  crf: 19,
  audioRate: 192,
  mode: '整个项目',
});
const captions = computed(() => projectCues(state.value.captions, length.value, state.value.cuts));
const languages: Record<string, string> = {
  en: '英语',
  zh: '简体中文',
  'zh-Hant': '繁体中文',
  ja: '日语',
  ko: '韩语',
  fr: '法语',
  es: '西班牙语',
  de: '德语',
};
const views: CaptionView[] = ['原文', '双语', '译文'];
const useEnglish = computed(() => cueOptions.smartEnglish && isEnglish(wordList.value));
const guide = computed(() => state.value.guides[state.value.targetLang] || blankGuide());
const findTerms = computed(() => matcher(guide.value.terms));
const legacy = computed(() =>
  state.value.captions.some((c) => {
    const record = c.translations?.[state.value.targetLang];
    return record && record.machine === undefined;
  }),
);
const draft = reactive({ background: '', terms: '', legacy: false });
const parsed = computed(() => {
  try {
    return { items: parseTerms(draft.terms), error: '' };
  } catch (e) {
    return { items: [], error: (e as Error).message };
  }
});
function showGuide() {
  draft.background = guide.value.background;
  draft.terms = guide.value.terms.map((t) => t.source + ' → ' + t.target).join('\n');
  draft.legacy = false;
  panel.value = '翻译背景与术语';
}
async function glossaryFile(save: boolean) {
  try {
    if (save) {
      const tsv = parsed.value.items.map((t) => t.source + '\t' + t.target).join('\n');
      await api.call('glossary', { tsv: tsv + '\n' });
    } else {
      const file = await api.call('glossary');
      if (file) {
        const terms = parseTerms([draft.terms, file].join('\n'));
        draft.terms = terms.map((t) => t.source + ' → ' + t.target).join('\n');
      }
    }
  } catch (e) {
    fail(e);
  }
}
function saveGuide() {
  if (parsed.value.error || busy.value || locks.value[0]) return;
  const g = { background: draft.background.trim(), terms: parsed.value.items };
  const lang = state.value.targetLang;
  applyGuide(state.value.captions, lang, guide.value, g, draft.legacy);
  state.value.guides[lang] = g;
  panel.value = '';
  change();
}
const termWarnings = computed(() =>
  captions.value.map((c) => {
    const line = translated(c, state.value.targetLang);
    if (!line) return '';
    return termsFor(findTerms.value, c.text)
      .filter((t) => !line.toLowerCase().includes(t.target.toLowerCase()))
      .map((t) => t.source + ' → ' + t.target)
      .join('、');
  }),
);
const pendingCues = computed(() =>
  captions.value.filter((c) => !translated(c, state.value.targetLang)),
);
function setLine(c: any, lang: string, text: string, machine = false) {
  c.origin.translations ??= {};
  c.origin.translations[lang] = { source: c.text, text: text.trim(), machine };
}
function revise(c: any, text: string) {
  if (locks.value[0]) return;
  setLine(c, state.value.targetLang, text);
  change();
}
function translateCues() {
  if (locks.value[0] || busy.value) return;
  const lang = state.value.targetLang;
  const pending = pendingCues.value;
  if (!pending.length) return;
  const before = snapshot();
  const source = media.value;
  run('字幕翻译', async () => {
    if (source !== media.value || snapshot() !== before || locks.value[0])
      throw Error('项目已变化，请重新发起翻译');
    const result = await api.call('translate', {
      ...base(),
      targetLang: lang,
      background: guide.value.background,
      lines: captions.value.flatMap((c, i, all) =>
        translated(c, lang)
          ? []
          : [
              {
                text: c.text,
                terms: termsFor(findTerms.value, c.text),
                previous: all[i - 1]?.text.slice(-150) || '',
                following: all[i + 1]?.text.slice(0, 150) || '',
              },
            ],
      ),
    });
    if (
      source !== media.value ||
      snapshot() !== before ||
      locks.value[0] ||
      result.length !== pending.length
    )
      throw Error('字幕或剪辑已变化，未覆盖现有内容。请重新发起翻译');
    pendingCues.value.forEach((c, i) => setLine(c, lang, result[i], true));
    if (state.value.captionView === '原文') state.value.captionView = '双语';
    change();
  });
}
const displayText = (c: any) => captionText(c, state.value.targetLang, state.value.captionView);
const timelineCues = computed(() =>
  captions.value.map((c) => ({ ...c.origin, outA: c.a, outB: c.b, text: displayText(c) })),
);
const nowCaption = computed(() => {
  const list = edited.value ? timelineCues.value : state.value.captions;
  let l = 0,
    r = list.length;
  while (l < r) {
    let m = (l + r) >> 1;
    if (list[m].a <= time.value) l = m + 1;
    else r = m;
  }
  const cue = list[l - 1];
  if (!cue || cue.b <= time.value) return '';
  return edited.value ? cue.text : displayText({ origin: cue, text: cue.text });
});
const videoOut = computed(() => ['mp4', 'mov', 'mkv'].includes(out.ext));
const replaceText = ref(''),
  replacement = ref('');
function generate() {
  if (!wordList.value.length) return fail('请先完成语音识别');
  if (locks.value[0]) return fail('字幕轨已锁定');
  if (state.value.captions.length && !confirm('重新生成将替换现有字幕，包括手动修改。继续？'))
    return;
  const words = wordList.value
    .filter((w) => cueOptions.fillers || !/^[嗯啊哦呃额]+[，。！？]*$/.test(w.text))
    .map((w) => ({ ...w, text: cueOptions.punct ? w.text : w.text.replace(/\p{P}/gu, '') }));
  const segment = cueOptions.joinShort ? balancedRows : rows;
  const grouped = useEnglish.value
    ? englishRows(
        words,
        cueOptions.englishLimit,
        cueOptions.max * 1e6,
        guide.value.terms,
        length.value,
      )
    : segment(words, cueOptions.limit, cueOptions.max * 1e6);
  const generated = grouped.map((r) => {
    const prefix = cueOptions.names && r.speaker ? r.speaker + '　' : '';
    return { ...r, prefix, text: prefix + r.text, tokens: words.slice(r.first, r.last + 1) };
  });
  state.value.captions = generated;
  state.value.captionView = '原文';
  change();
  tab.value = '字幕';
  panel.value = '';
}
function updateCue(c: any, text: string) {
  if (locks.value[0]) return;
  c.text = text;
  delete c.tokens;
  change();
}
function timing(c: any, k: 'a' | 'b', n: number) {
  if (locks.value[0]) return;
  const t = Math.round(n * 1e6);
  if (t >= 0 && t <= length.value && (k === 'a' ? t < c.b : t > c.a)) {
    c[k] = t;
    change();
  }
}
function shiftCue(i: number, range: any) {
  const c = captions.value[i]?.origin;
  if (!c || locks.value[0]) return;
  const delta = range.a - c.a;
  c.a = range.a;
  c.b = range.b;
  if (c.tokens) c.tokens = c.tokens.map((w: any) => ({ ...w, a: w.a + delta, b: w.b + delta }));
  state.value.captions.sort((x, y) => x.a - y.a);
  change();
}
function splitCue(c: any, merge = false) {
  const arr = state.value.captions,
    i = arr.indexOf(c),
    n = arr[i + 1];
  if (locks.value[0]) return;
  if (merge && n) arr.splice(i, 2, { a: c.a, b: n.b, text: c.text + n.text });
  else if (!merge) {
    const t = time.value;
    if (t <= c.a || t >= c.b) return fail('请将播放头置于字幕内');
    let k = c.tokens
      ?.filter((w: any) => w.a < t)
      .map((w: any) => w.text)
      .join('').length;
    if (!k || k >= c.text.length) k = Math.ceil(c.text.length / 2);
    if (k >= c.text.length) return;
    arr.splice(
      i,
      1,
      { a: c.a, b: t, text: c.text.slice(0, k) },
      { a: t, b: c.b, text: c.text.slice(k) },
    );
  }
  change();
}
function exportPanel(selected = false) {
  out.view = state.value.captionView;
  out.mode = selected ? '合并选区' : '整个项目';
  if (!meta.value?.video) out.ext = 'wav';
  if (!captions.value.length) out.sub = 'none';
  panel.value = '导出';
}
const exported = ref('');
const includeCaptions = computed(
  () => (videoOut.value && out.sub !== 'none') || ['srt', 'ass', 'vtt', 'txt'].includes(out.ext),
);
function render() {
  if (out.mode !== '整个项目' && !targets.value.length) return fail('尚未选择片段');
  let jobs;
  try {
    jobs = jobsFor(
      length.value,
      state.value.cuts,
      out.mode === '整个项目' ? [] : targets.value,
      state.value.captions,
      out.mode === '分别导出',
      state.value.targetLang,
      includeCaptions.value ? out.view : '原文',
    );
  } catch (e) {
    panel.value = '';
    return fail(e);
  }
  if (!jobs.length) return fail('没有可用片段');
  panel.value = '';
  run('导出', async () => {
    const files = await api.call('export', {
      ...base(),
      ...out,
      targetLang: state.value.targetLang,
      jobs,
      mutes: state.value.mutes,
      style,
    });
    if (files) exported.value = files.join('\n');
  });
}
const types = [
  'Qwen3-ASR-0.6B-8bit',
  'Qwen3-ASR-1.7B-8bit',
  'Qwen3-ForcedAligner-0.6B-8bit',
  'diar_streaming_sortformer_4spk-v2.1-fp16',
  'silero-vad-v6',
];
function download(name: string) {
  run('下载', async () => {
    await api.call('download', { name });
    await settings();
  });
}
async function configure(key: string) {
  try {
    prefs.value = await api.call('configure', { key });
  } catch (e) {
    fail(e);
  }
}
async function applySettings() {
  await api.call('configure', {
    prefs: {
      speakerCount: speakerCount.value,
      model: model.value,
      speakers: speakers.value,
      context: context.value,
      language: language.value,
      dict: dict.value,
      plans: plans.value,
      style,
      hw: out.hw,
    },
  });
  panel.value = '';
}
function loadPreferences() {
  const o = prefs.value.options || {};
  model.value = o.model || (prefs.value.installed.includes(types[1]) ? types[1] : types[0]);
  speakerCount.value = o.speakerCount || 0;
  context.value = o.context ?? 0.5;
  speakers.value = o.speakers ?? false;
  language.value = o.language ?? 'Chinese';
  if (o.dict) dict.value = o.dict;
  if (o.plans) plans.value = o.plans;
  Object.assign(style, o.style);
  out.hw = o.hw ?? true;
}
function switchTrack(t: number) {
  if (t === track.value) return;
  if (!confirm('切换音轨会清空当前转写、字幕和剪辑。继续？')) return;
  run('切换音轨', () => load(path.value, { project: { track: t, meta: meta.value } }));
}
function clearCache() {
  if (confirm('将声隙预览缓存移到废纸篓？建议先关闭项目。')) api.call('clear').catch(fail);
}
</script>
<template>
  <main @dragover.prevent @drop.prevent="open('drop', $event.dataTransfer?.files[0])">
    <header>
      <div class="logo"><AudioLines />声隙</div>
      <span class="sep" /><button title="新建项目" @click="fresh"><FilePlus2 /></button
      ><button title="打开项目 ⌘O" @click="open('project')"><FolderOpen /></button
      ><button title="最近打开" @click="panel = '最近打开'"><History /></button
      ><button @click="open()"><Import />导入媒体</button
      ><button @click="save()" :disabled="!media" title="保存 ⌘S · 另存为 ⇧⌘S"><Save /></button
      ><i /><button title="撤销" :disabled="!undoList.length" @click="historyMove(false)">
        <Undo2 /></button
      ><button title="重做" :disabled="!redoList.length" @click="historyMove(true)">
        <Redo2 /></button
      ><strong>{{ file.split('/').pop() || meta?.name || '未命名项目' }}</strong
      ><small>{{ dirty ? (autosaved ? '已暂存' : '未保存') : file ? '已保存' : '' }}</small
      ><i />
      <button :disabled="!meta?.audio.length || !!busy" @click="recognize()"><Mic />语音识别</button
      ><button :disabled="!wordList.length" @click="generate"><Subtitles />生成字幕</button
      ><button class="primary" :disabled="!media || !!busy" @click="exportPanel()">
        <Upload />导出
      </button>
      <button title="项目与设置" @click="panel = '设置'"><Settings /></button>
    </header>
    <article>
      <aside :style="{ width: width + '%' }">
        <div class="tools tabs">
          <button
            v-for="name in ['转写文本', '字幕', '智能清理']"
            :class="{ selected: tab === name }"
            @click="tab = name"
          >
            {{ name }}</button><i /><button
            title="查看原始识别"
            :disabled="!state.raw.length"
            @click="panel = '原始记录'"
          >
            <FileText /></button
          ><button :class="{ on: follow }" title="跟随播放" @click="follow = !follow">
            <LocateFixed />
          </button>
        </div>
        <template v-if="tab === '字幕'">
          <div class="tools compact">
            <button @click="generate" :disabled="!wordList.length">生成字幕</button
            ><button @click="panel = '字幕设置'">样式与断句</button
            ><small>{{ captions.length }} 条 · 剪辑后时间</small><i /><button
              @click="
                exportPanel();
                out.ext = 'srt';
              "
            >
              <Download />导出字幕
            </button>
          </div>
          <div class="tools compact translation" v-if="wordList.length || captions.length">
            <Languages />
            <select
              aria-label="目标语言"
              v-model="state.targetLang"
              @change="change"
              :disabled="!!busy"
            >
              <option v-for="(name, code) in languages" :value="code">{{ name }}</option>
            </select>
            <button
              class="guide-open"
              title="翻译背景与术语"
              :class="{ on: guide.background || guide.terms.length }"
              :disabled="!!busy || locks[0]"
              @click="showGuide"
            >
              背景与术语<span v-if="guide.terms.length">{{ guide.terms.length }}</span>
            </button>
            <button v-if="!prefs.mtEngine || !prefs.mtReady" @click="panel = '设置'">
              配置翻译模型
            </button>
            <button
              v-else
              class="translate"
              :disabled="!!busy || locks[0] || !pendingCues.length"
              @click="translateCues"
              title="用本地 Hy-MT3 翻译缺失或已变化的字幕，保留已有译文"
            >
              {{
                !captions.length
                  ? '翻译'
                  : pendingCues.length
                    ? '翻译 ' + pendingCues.length + ' 条'
                    : '已译完'
              }}
            </button>
            <i />
            <select
              aria-label="字幕预览"
              v-model="state.captionView"
              @change="change"
              :disabled="!!busy"
            >
              <option v-for="view in views">{{ view }}</option>
            </select>
          </div>
          <div class="filters" v-if="captions.length">
            <input style="flex: 1" v-model="replaceText" placeholder="查找" /><input
              style="flex: 1"
              v-model="replacement"
              placeholder="替换为"
            /><button
              :disabled="!replaceText"
              @click="
                captions
                  .filter((c) => c.text.includes(replaceText))
                  .forEach((c) => updateCue(c.origin, c.text.replaceAll(replaceText, replacement)))
              "
            >
              全部替换
            </button>
          </div>
          <div class="list">
            <div class="empty" v-if="!captions.length" style="padding: 40px">
              使用已有识别结果生成字幕
            </div>
            <div
              class="cue"
              v-for="(c, i) in captions"
              :class="{ reading: time >= c.origin.a && time < c.origin.b }"
            >
              <div class="row">
                <button @click="seek(c.origin.a)">
                  <code>{{ fmt(c.a) }} — {{ fmt(c.b) }}</code></button
                ><i /><button @click="splitCue(c.origin)">拆分</button
                ><button @click="splitCue(c.origin, true)" :disabled="i + 1 === captions.length">
                  合并
                </button>
              </div>
              <textarea
                rows="2"
                :disabled="locks[0]"
                :value="c.text"
                @change="updateCue(c.origin, ($event.target as HTMLTextAreaElement).value)"
              ></textarea>
              <textarea
                v-if="state.captionView !== '原文' || c.origin.translations?.[state.targetLang]"
                class="translated"
                rows="2"
                :aria-label="languages[state.targetLang] + '译文'"
                :disabled="locks[0]"
                :value="translated(c, state.targetLang)"
                :placeholder="
                  c.origin.translations?.[state.targetLang]?.text
                    ? '原文或翻译设置已变化，待重译'
                    : '待翻译 · 可直接输入' + languages[state.targetLang]
                "
                @change="revise(c, ($event.target as HTMLTextAreaElement).value)"
              ></textarea>
              <div class="term-check" v-if="termWarnings[i]">核对术语 · {{ termWarnings[i] }}</div>
              <div class="row">
                <small>源秒</small
                ><input
                  v-for="k in ['a', 'b'] as const"
                  type="number"
                  step=".01"
                  :value="c.origin[k] / 1e6"
                  @change="timing(c.origin, k, +($event.target as HTMLInputElement).value)"
                /><button
                  @click="
                    selection = [c.origin];
                    seek(c.origin.a);
                  "
                >
                  选取</button
                ><button @click="audition([c.origin])">试听</button>
              </div>
            </div>
          </div></template
        >
        <template v-if="tab === '智能清理'">
          <div class="tools">
            <button v-for="k in ['语气词', '停顿']" :class="{ on: kind === k }" @click="kind = k">
              {{ k }}</button><i /><button v-if="kind === '语气词'" @click="panel = '清理词库'">
              词库与方案</button
            ><button v-else class="primary" @click="detect" :disabled="!media || !!busy">
              检测停顿
            </button>
          </div>
          <div class="filters" v-if="kind === '停顿'">
            <label>阈值 dB <input type="number" v-model="threshold" /></label
            ><label>最短秒 <input type="number" min=".1" step=".1" v-model="minimum" /></label
            ><label>保护秒 <input type="number" min="0" step=".01" v-model="protect" /></label
            ><label><input type="checkbox" v-model="vad" />Silero VAD</label
            ><label><input type="checkbox" v-model="region" />仅选区</label>
          </div>
          <div class="tools compact">
            <small
              >{{ candidates.length }} 项 · 已排除 {{ candidates.length - available.length }} · 可减
              {{ (duration(available) / 1e6).toFixed(2) }} 秒</small
            ><i /><button @click="selection = [...available]">选全部</button
            ><button
              v-if="kind === '语气词'"
              @click="selection = available.filter((m) => m.suggest)"
            >
              选建议项
            </button>
          </div>
          <div class="list">
            <div v-if="!candidates.length" class="empty" style="padding: 32px">暂无候选</div>
            <div
              v-for="m in candidates"
              class="tools candidate"
              :class="{ quiet: ignored.includes(m.id) }"
            >
              <input
                type="checkbox"
                :disabled="ignored.includes(m.id)"
                :checked="selection.some((s) => s.id === m.id)"
                @change="choose(m)"
              />
              <button @click="seek(m.a)">
                <code>{{ fmt(m.a) }}</code><b>{{ m.text }}</b></button
              ><small :title="m.reason"
                >{{ m.suggest ? '建议删除' : '待确认' }} ·
                {{ ((m.b - m.a) / 1e6).toFixed(2) }} s</small
              ><i /><button title="试听上下文" @click="audition([m])"><Play /></button
              ><button @click="ignore(m)">{{ ignored.includes(m.id) ? '还原' : '排除' }}</button>
            </div>
          </div>
          <div class="tools compact">
            保留
            <input type="number" style="width: 65px" v-model="retain" min="0" step=".1" /> 秒<button
              @click="apply('缩短')"
            >
              缩短选区</button
            ><i /><small
              >已选 {{ selection.length }} 项 ·
              {{ (duration(selection) / 1e6).toFixed(2) }} 秒</small
            >
          </div>
        </template>
        <template v-if="tab === '转写文本'"
          ><div class="finder">
            <Search /><input
              ref="searchBox"
              v-model="query"
              placeholder="搜索转写文本　⌘ F"
              @keydown.enter.prevent="jump($event.shiftKey ? -1 : 1)"
            /><small>{{
              hits === null
                ? '正则错误'
                : (matches.length ? current + 1 : 0) + ' / ' + matches.length
            }}</small
            ><button title="上一项" @click="jump(-1)"><ChevronUp /></button
            ><button title="下一项" @click="jump(1)"><ChevronDown /></button
            ><button title="清除搜索" @click="query = ''"><X /></button
            ><button :class="{ on: filters }" title="搜索选项" @click="filters = !filters">
              <ListFilter />
            </button>
          </div>
          <div class="filters" v-if="filters">
            <label><input type="checkbox" v-model="options.punct" />忽略标点</label
            ><label><input type="checkbox" v-model="options.space" />忽略空格</label
            ><label><input type="checkbox" v-model="options.case" />区分大小写</label
            ><label><input type="checkbox" v-model="options.live" />仅未删</label>
            <label
              ><input
                type="checkbox"
                v-model="options.regex"
                @change="options.multi = false"
              />正则</label
            ><label
              ><input
                type="checkbox"
                v-model="options.multi"
                @change="options.regex = false"
              />多关键词</label
            >
            <textarea v-if="options.multi" v-model="query" placeholder="每行一个关键词"></textarea>
            <select v-model="options.speaker">
              <option value="">所有人</option>
              <option v-for="s in speakerNames">{{ s }}</option>
            </select>
            <input type="number" placeholder="起始秒" v-model="options.from" /><input
              type="number"
              placeholder="结束秒"
              v-model="options.to"
            />
          </div>
          <div class="tools compact" v-if="matches.length">
            <button @click="selection = [...matches]">全选命中</button
            ><button
              @click="selection = matches.filter((m) => !selection.some((s) => s.id === m.id))"
            >
              反选</button
            ><button @click="exclude">排除本项</button
            ><button @click="audition(matches)">连续试听</button>
          </div>
          <div v-if="!wordList.length" class="empty">
            <AudioLines /><b>{{ media ? '从声音生成文字' : '转写文本' }}</b
            ><span>{{ media ? '本地识别并按字词对齐' : '导入音视频即可开始' }}</span
            ><button
              v-if="media"
              class="primary"
              :disabled="!!busy || !meta.audio.length"
              @click="recognize()"
            >
              <Mic />开始识别
            </button>
          </div>
          <div v-else class="list" @mouseup="wordSelect">
            <section
              v-for="r in sentences"
              :key="r.first"
              :id="'r' + r.first"
              class="sentence"
              v-memo="[
                r,
                activeRow === r ? activeIndex : -1,
                selection,
                matches,
                current,
                state.cuts,
                state.mutes,
              ]"
              :class="{ reading: activeRow === r }"
            >
              <div class="row">
                <input
                  type="checkbox"
                  :checked="selection.some((s) => s.a === r.a && s.b === r.b)"
                  @change="choose(r)"
                /><button @click="seek(r.a)">
                  <span class="who">{{
                    r.speaker ? '说话人 ' + r.speaker : '未分配'
                  }}</span><code>{{ fmt(r.a) }}</code></button
                ><i /><button title="试听本句" @click="audition([r])"><Headphones /></button
                ><button title="纠正转写" @click="editRow(r)"><Pencil /></button>
              </div>
              <p>
                <span
                  v-for="n in r.last - r.first + 1"
                  :title="wordList[r.first + n - 1].review ? '独立时间未确认，按整组选择' : ''"
                  :data-word="r.first + n - 1"
                  :class="wordClass(r.first + n - 1)"
                  @click="!hasSelection() && seek(wordList[r.first + n - 1].a)"
                  >{{ wordList[r.first + n - 1].text }}</span
                >
              </p>
            </section>
          </div>
        </template>
        <div class="tools compact">
          <button
            title="全选"
            @click="selection = tab === '智能清理' ? [...available] : [...sentences]"
          >
            <CheckSquare /></button
          ><button title="清空选区" @click="selection = []"><Square /></button
          ><button :class="{ on: loop }" @click="loop = !loop" title="循环试听"><Repeat2 /></button
          ><button :disabled="!targets.length" @click="audition()"><Play />试听</button
          ><button :disabled="!targets.length" @click="apply('删除')"><Trash2 />删除</button
          ><button :disabled="!targets.length" @click="apply('静音')">静音</button
          ><button :disabled="!targets.length" @click="apply('仅保留')">仅保留</button
          ><button :disabled="!targets.length" @click="apply('恢复')">恢复</button
          ><button title="导出选中" :disabled="!targets.length" @click="exportPanel(true)">
            <Download />
          </button>
        </div>
      </aside>
      <div class="resize" @pointerdown="resize(true, $event)"></div>
      <section class="preview">
        <div class="tools">
          <button @click="edited = !edited" :class="{ on: edited }">
            {{ edited ? '剪辑预览' : '原始素材' }}</button><code
            >{{ fmt(edited ? map.output(time) : time) }} /
            {{ fmt(edited ? map.total : length) }}</code
          ><small v-if="meta"
            >{{
              meta.video
                ? meta.video.width +
                  ' × ' +
                  meta.video.height +
                  '　' +
                  meta.fps.toFixed(2) +
                  ' fps' +
                  (meta.vfr ? ' · VFR' : '')
                : '音频'
            }}
            {{ media.proxy ? ' · 代理' : '' }}</small
          ><i /><select v-model="scale" title="画面缩放">
            <option v-for="n in [1, 1.5, 2, 0.5]" :value="n">
              {{ n === 1 ? '适应' : n * 100 + '%' }}
            </option>
          </select>
        </div>
        <div class="screen" ref="viewer" @dblclick="viewer?.requestFullscreen()" @click="toggle">
          <template v-if="media"
            ><video
              ref="video"
              :src="media.src"
              :volume="volume"
              :muted="muted || silent"
              :playbackRate="speed"
              :style="{ transform: 'scale(' + scale + ')', opacity: hidden[1] ? 0 : 1 }"
              @loadedmetadata="loaded"
              @error="proxy"
              @play="startTick"
              @pause="playing = false"
              @ended="playing = false"
            />
            <div v-if="!meta.video" class="empty">
              <Music2 /><b>{{ meta.name }}</b
              >{{ fmt(time) }}
            </div>
            <div
              v-if="nowCaption && !hidden[0]"
              class="caption-frame"
              :style="
                meta.video && videoAspect
                  ? {
                      width: 'min(100cqw, ' + videoAspect * 100 + 'cqh)',
                      height: 'min(100cqh, ' + 100 / videoAspect + 'cqw)',
                      transform: 'scale(' + scale + ')',
                    }
                  : {}
              "
            >
              <div
                class="caption"
                :style="{
                  fontFamily: style.font,
                  fontSize: style.size / 7.2 + 'cqh',
                  color: style.color,
                  fontWeight: style.bold ? 700 : 400,
                  bottom: style.margin / 7.2 + '%',
                  background: style.background ? style.edge : 'transparent',
                  WebkitTextStroke: style.stroke / 7.2 + 'cqh ' + style.edge,
                }"
              >
                {{ nowCaption }}
              </div>
            </div></template
          >
          <div v-else class="empty">
            <Import /><b>拖入音频或视频</b
            ><button class="primary" @click.stop="open()">选择本地文件</button
            ><button v-if="prefs.recovery" @click.stop="open('recover')">恢复上次暂存</button>
          </div>
        </div>
        <div class="transport">
          <code>{{ fmt(time) }}</code><input
            type="range"
            :max="length"
            min="0"
            step="1000"
            :value="time"
            @input="seek(+($event.target as HTMLInputElement).value)"
          /><code>{{ fmt(length) }}</code>
        </div>
        <div class="tools controls">
          <select v-model="speed">
            <option v-for="n in [0.5, 0.75, 1, 1.25, 1.5, 2]" :value="n">{{ n }}×</option></select
          ><i /><button title="后退 5 秒" @click="seek(time - 5e6)"><RotateCcw /></button
          ><button title="上一帧" @click="step(-1)"><StepBack /></button
          ><button title="播放或暂停" @click="toggle" class="play">
            <component :is="playing ? Pause : Play" /></button
          ><button title="下一帧" @click="step(1)"><StepForward /></button
          ><button title="前进 5 秒" @click="seek(time + 5e6)"><RotateCw /></button><i /><button
            title="静音"
            @click="muted = !muted"
          >
            <component :is="muted ? VolumeX : Volume2" /></button
          ><input type="range" min="0" max="1" step=".01" v-model.number="volume" /><button
            title="全屏"
            @click="viewer?.requestFullscreen()"
          >
            <Maximize />
          </button>
        </div>
      </section>
    </article>
    <div class="resize horizontal" @pointerdown="resize(false, $event)"></div>
    <Timeline
      ref="timeline"
      :style="{ height: height + 'vh' }"
      :length="length"
      :time="time"
      :media="media"
      :selection="selection"
      :matches="tab === '智能清理' ? available : matches"
      :current="current"
      :cuts="state.cuts"
      :mutes="state.mutes"
      :captions="timelineCues"
      :marks="state.marks"
      :snapPoints="points"
      :muted="muted"
      @seek="seek"
      @select="selection = $event"
      @split="split"
      @mute="muted = !muted"
      @lock="locks = $event"
      @visibility="hidden = $event"
      @visible="visible"
      @shiftCue="shiftCue"
      ><button title="选中播放头所在分段" @click="splitAt(time)">选片段</button
      ><button title="复制源时间码" @click="copyTime"><Bookmark /></button
      ><small>{{ selection.length ? fmt(selection[0].a) + ' – ' + fmt(selection[0].b) : '' }}</small
      ><template v-if="targets.length"
        ><small>{{ (duration(targets) / 1e6).toFixed(3) }} s</small
        ><button @click="panel = '调整选区'">微调</button></template
      ></Timeline
    >
    <footer>
      <span class="dot" />{{ busy || status
      }}<small v-if="!busy && exported" class="output" :title="exported">{{
        exported.split('\n')[0]
      }}</small
      ><template v-if="busy"
        ><progress :value="progress || undefined" max="1" /><small
          >{{ elapsed.toFixed(1) }} s ·
          {{ progress ? Math.floor(progress * 100) + '%' : '处理中' }}</small
        ><button @click="api.call('cancel')">取消</button></template
      ><i /><small>本地处理</small><span class="sep" />SoundGap 0.1
    </footer>
    <div class="shade" v-if="panel" @click.self="panel = ''">
      <section class="dialog">
        <div class="tools">
          <b>{{ panel }}</b><i /><button @click="panel = ''"><X /></button>
        </div>
        <template v-if="panel === '最近打开'"
          ><button v-if="prefs.recovery" @click="open('recover')">恢复自动暂存</button
          ><button v-for="p in prefs.recent" @click="open('recent', { path: p })">
            {{ p.split('/').pop() }}
          </button></template
        >
        <template v-if="panel === '清理词库'"
          ><div class="row">
            <select
              @change="
                plan = ($event.target as HTMLSelectElement).value;
                dict = plans[plan];
              "
            >
              <option disabled selected>加载方案</option>
              <option v-for="(_, k) in plans">{{ k }}</option></select
            ><input v-model="plan" /><button
              @click="
                plans[plan] = dict;
                change();
              "
            >
              保存方案
            </button>
          </div>
          <textarea
            v-model="dict"
            rows="4"
            placeholder="用空格或换行分隔关键词"
            @change="change"
          ></textarea>
          <div class="filters">
            <button
              v-for="w in terms"
              :class="{ on: !disabled.includes(w) }"
              @click="
                disabled = disabled.includes(w) ? disabled.filter((t) => t !== w) : [...disabled, w]
              "
            >
              {{ w }} · {{ candidates.filter((m) => m.text === w).length }}
            </button>
          </div>
          <div class="row">
            <button @click="importWords">导入 JSON</button
            ><button @click="api.call('dictionary', { list: terms })">导出词库</button><i /><button
              class="primary"
              @click="
                panel = '';
                change();
              "
            >
              完成
            </button>
          </div></template
        >
        <template v-if="panel === '调整选区' && targets.length"
          ><div class="row" v-for="side in ['a', 'b'] as const">
            {{ side === 'a' ? '入点' : '出点' }} <code>{{ fmt(targets[0][side]) }}</code><button
              v-for="n in [-1, 1]"
              @click="adjust(side, n)"
            >
              {{ n }} ms</button
            ><button v-for="n in [-1, 1]" @click="adjust(side, n, true)">{{ n }} 帧</button>
          </div>
          <button @click="audition()">试听</button></template
        ><template v-if="panel === '原始记录'"
          ><p v-for="record in state.raw">
            {{ record.model }} · {{ record.unaligned.length }} 个零时长单位<br />{{
              record.raw.map((s: any) => s.text).join(' / ')
            }}
          </p></template
        >
        <template v-if="panel === '编辑转写'">
          <textarea v-model="edit.text" rows="4"></textarea>
          <label>说话人 <input v-model="edit.speaker" placeholder="输入名称或 A+B" /></label
          ><label><input type="checkbox" v-model="edit.all" />同时更新同一说话人</label>
          <div class="row">
            时间（秒）<input type="number" v-model="edit.begin" step=".01" />至<input
              type="number"
              v-model="edit.end"
              step=".01"
            />
          </div>
          <small>改动长度或时间后整句标记为待核对。原始识别保留。已有字幕需重新生成。</small>
          <div class="row">
            <button @click="boundary()">在播放头拆句</button
            ><button @click="boundary(true)" :disabled="edit.last === wordList.length - 1">
              合并下句
            </button>
          </div>
          <div class="row">
            <button @click="recognize(edit)">局部重识别</button
            ><button @click="recognize(edit, edit.text)">重新对齐</button><i /><button
              class="primary"
              @click="correct"
            >
              保存文字
            </button>
          </div></template
        >
        <template v-if="panel === '翻译背景与术语'">
          <div class="guide-form">
            <div class="row">
              <b>翻译背景</b><i /><small
                >本项目 · {{ languages[state.targetLang] }}　{{ draft.background.length }} /
                500</small
              >
            </div>
            <textarea
              aria-label="翻译背景"
              rows="3"
              maxlength="500"
              v-model="draft.background"
              placeholder="填写访谈主题、人物关系、领域或表达风格。将与前后文一起提供给本地模型。"
            ></textarea>
            <div class="row">
              <b>专业术语表</b><small>{{ parsed.items.length }} / 500</small><i />
              <button @click="glossaryFile(false)">导入 TSV</button>
              <button :disabled="!parsed.items.length" @click="glossaryFile(true)">导出 TSV</button>
            </div>
            <textarea
              aria-label="专业术语表"
              rows="7"
              class="terms"
              spellcheck="false"
              v-model="draft.terms"
              placeholder="每行一组，原词和译词之间用 → 或制表符分隔。&#10;可以从表格中直接粘贴两列。"
            ></textarea>
            <small class="term-check" v-if="parsed.error">{{ parsed.error }}</small>
            <small v-else
              >英文不区分大小写，优先匹配长词。仅向模型提供本条命中的术语，未采用指定译法时会标注提醒。</small
            >
            <label v-if="legacy"
              ><input
                v-model="draft.legacy"
                type="checkbox"
              />将旧版未标记的译文也列为待重译（可能含手改）</label
            >
            <small
              >背景改变后需重译机器译文。仅修改术语时，只需重译匹配变化的条目。手工校对的译文会保留。</small
            >
            <div class="row">
              <i /><button @click="panel = ''">取消</button
              ><button
                class="primary"
                :disabled="!!parsed.error || !!busy || locks[0]"
                @click="saveGuide"
              >
                应用设置
              </button>
            </div>
          </div>
        </template>
        <template v-if="panel === '字幕设置'">
          <div class="row">
            <button
              v-for="(preset, i) in ['白字黑边', '黑底白字', '会议字幕', '短视频字幕', '双语访谈']"
              @click="
                Object.assign(style, {
                  size: [42, 42, 34, 58, 34][i],
                  color: i === 3 ? '#ffdb69' : '#ffffff',
                  edge: '#000000',
                  bold: i === 3,
                  background: i === 1,
                  stroke: i === 1 ? 5 : 2,
                  margin: i === 4 ? 140 : i === 3 ? 100 : 45,
                });
                change();
              "
            >
              {{ preset }}
            </button>
          </div>
          <div class="row">
            字体<input v-model="style.font" />字号<input
              type="number"
              v-model="style.size"
              min="12"
              max="120"
            /><label><input type="checkbox" v-model="style.bold" />加粗</label>
          </div>
          <div class="row">
            字色<input type="color" v-model="style.color" />描边<input
              type="color"
              v-model="style.edge"
            />宽度<input type="number" min="0" max="10" v-model="style.stroke" />底边距<input
              type="number"
              v-model="style.margin"
            />
          </div>
          <div class="row">
            每条最多
            <input
              v-if="useEnglish"
              aria-label="英文字符上限"
              type="number"
              min="12"
              max="160"
              v-model="cueOptions.englishLimit"
            />
            <input v-else type="number" min="4" max="80" v-model="cueOptions.limit" />
            {{ useEnglish ? '英文字符' : '字' }}
            <input type="number" min="1" max="20" v-model="cueOptions.max" /> 秒
          </div>
          <div class="row">
            <label><input type="checkbox" v-model="cueOptions.punct" />保留标点</label
            ><label><input type="checkbox" v-model="cueOptions.names" />显示说话人</label
            ><label><input type="checkbox" v-model="cueOptions.fillers" />保留语气词</label>
            <label v-if="isEnglish(wordList)" title="按英文句意、停顿和术语断句，保留说话人边界"
              ><input type="checkbox" v-model="cueOptions.smartEnglish" />英文智能断句</label
            >
            <label
              v-if="!useEnglish"
              title="生成时优先在标点和词边界断句，尽量避免不足 0.8 秒的字幕"
              ><input type="checkbox" v-model="cueOptions.joinShort" />合并短句</label
            >
          </div>
          <small v-if="useEnglish"
            >优先保留完整英文短语、称谓和已设置的术语。朗读间隙内可短暂延长显示，不移动原词时间。</small
          >
          <small>断句选项在下次生成时生效。样式适用于 ASS 和硬字幕，预览为近似效果。</small>
          <div class="row">
            <button @click="generate">重新生成</button><i /><button
              class="primary"
              @click="
                change();
                applySettings();
              "
            >
              保存样式
            </button>
          </div></template
        >
        <template v-if="panel === '导出'">
          <div class="row">
            导出范围<select v-model="out.mode">
              <option>整个项目</option>
              <option>合并选区</option>
              <option>分别导出</option></select
            >格式<select v-model="out.ext">
              <option
                v-for="x in [
                  'mp4',
                  'mov',
                  'mkv',
                  'wav',
                  'mp3',
                  'aac',
                  'flac',
                  'srt',
                  'ass',
                  'vtt',
                  'txt',
                ]"
              >
                {{ x }}
              </option>
            </select>
          </div>
          <template v-if="videoOut"
            ><div class="row">
              视频<select v-model="out.codec">
                <option value="h264">H.264</option>
                <option value="hevc">H.265</option></select
              ><label><input type="checkbox" v-model="out.hw" />VideoToolbox · 失败转软件</label>
            </div>
            <div class="row">
              宽度<select v-model="out.width">
                <option :value="0">原始</option>
                <option v-for="n in [3840, 1920, 1280, 960]" :value="n">{{ n }}</option></select
              >帧率<select v-model="out.fps">
                <option :value="0">源 PTS</option>
                <option v-for="n in [23.976, 24, 25, 29.97, 30, 50, 59.94, 60]" :value="n">
                  {{ n }}
                </option>
              </select>
            </div>
            <div class="row">
              硬件 Mbps<input type="number" min="1" v-model="out.bitrate" />软件 CRF<input
                type="number"
                min="0"
                max="51"
                v-model="out.crf"
              />
            </div>
            <div class="row">
              字幕<select aria-label="字幕封装" v-model="out.sub">
                <option value="none">不含字幕</option>
                <option value="hard">压制硬字幕</option>
                <option value="soft">封装软字幕</option></select
              ><small>软字幕不保留 ASS 样式</small>
            </div></template
          >
          <div class="row" v-if="includeCaptions && captions.length">
            字幕内容<select aria-label="导出字幕内容" v-model="out.view">
              <option v-for="view in views">{{ view }}</option></select
            ><small v-if="out.view !== '原文'"
              >{{ languages[state.targetLang] }} ·
              {{ out.view === '双语' ? '原文在上，译文在下' : '只导出译文' }}</small
            >
          </div>
          <label v-if="videoOut || ['aac', 'mp3'].includes(out.ext)"
            >音频 kbps <input type="number" min="32" max="320" v-model="out.audioRate"
          /></label>
          <small>从原素材重新编码。已有文件不会被覆盖。分别导出按源顺序追加 _001 等编号。</small
          ><button class="primary" @click="render">选择位置并导出</button></template
        >
        <template v-if="panel === '设置'"
          ><label
            >语音识别
            <select v-model="model">
              <option v-for="m in ['Qwen3-ASR-1.7B-8bit', 'Qwen3-ASR-0.6B-8bit']">{{ m }}</option>
            </select></label
          >
          <label><input type="checkbox" v-model="speakers" />启用说话人区分 · Sortformer</label
          ><label v-if="speakers"
            >保留人数
            <select v-model="speakerCount">
              <option :value="0">自动</option>
              <option v-for="n in 4" :value="n">{{ n }}</option>
            </select>
            <small>按估计发言时长保留，超出者留空复核</small></label
          >
          <label
            >试听前后各
            <input type="number" min="0" max="5" step=".1" v-model="context" /> 秒</label
          ><label
            >语言
            <select v-model="language">
              <option value="Chinese">中文与中英混合</option>
              <option value="English">英语</option>
              <option value="">自动识别</option>
            </select></label
          >
          <label v-if="meta?.audio.length"
            >音轨
            <select
              :value="track"
              @change="switchTrack(+($event.target as HTMLSelectElement).value)"
            >
              <option v-for="(a, n) in meta.audio" :value="n">
                {{ Number(n) + 1 }} · {{ a.codec_name }} · {{ a.sample_rate }} Hz ·
                {{ a.channels }} 声道
              </option>
            </select></label
          >
          <div class="row">
            <Languages />本地翻译 · Hy-MT3
            <small>{{
              !prefs.mtEngine
                ? '缺少 llama-server，见 README'
                : prefs.mtReady
                  ? '已就绪'
                  : '缺少模型'
            }}</small>
            <i /><button @click="configure('mtModel')">选择 GGUF</button>
          </div>
          <small>MLX · Metal　任务完成后自动释放模型</small>
          <div class="row" v-for="m in types">
            {{ m }}<i /><small v-if="prefs.installed.includes(m)">已安装</small
            ><button v-else @click="download(m)" :disabled="!!busy">下载</button>
          </div>
          <div class="row" v-for="(label, k) in { models: '模型', cache: '缓存', temp: '临时' }">
            <button @click="configure(k)"><Folder />{{ label }}</button
            ><small style="word-break: break-all">{{ prefs[k] }}</small>
          </div>
          <div class="row">
            <button @click="clearCache">清理预览缓存</button
            ><button @click="save(true)">项目另存为</button><i /><button
              class="primary"
              @click="applySettings"
            >
              保存设置
            </button>
          </div></template
        >
      </section>
    </div>
    <div class="error" v-if="error">
      {{ error }}<button v-if="retry" @click="retry?.()">重试</button
      ><button @click="error = ''"><X /></button>
    </div>
  </main>
</template>
