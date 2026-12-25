<script setup lang="ts">
import { shallowRef, ref, watch, onMounted, onBeforeUnmount, nextTick } from 'vue';
import {
  Lock,
  LockOpen,
  Eye,
  EyeOff,
  Volume2,
  VolumeX,
  Magnet,
  Scissors,
  ZoomIn,
  ZoomOut,
  MousePointer2,
  Maximize,
} from 'lucide-vue-next';
const p = defineProps<{
  length: number;
  time: number;
  media: any;
  selection: any[];
  matches: any[];
  current: number;
  cuts: any[];
  mutes: any[];
  captions: any[];
  marks: number[];
  snapPoints: number[];
  muted: boolean;
}>();
const emit = defineEmits([
  'seek',
  'select',
  'split',
  'mute',
  'lock',
  'visibility',
  'visible',
  'shiftCue',
]);
const canvas = ref<HTMLCanvasElement>(),
  view = ref<HTMLElement>(),
  zoom = ref(1),
  snap = ref(true),
  knife = ref(false);
const labels = ['C1', 'V1', 'A1'],
  hidden = ref([false, false, false]),
  locked = ref([false, false, false]);
const image = new Image(),
  pyramid: Int16Array[] = [];
let observer: ResizeObserver,
  raf = 0,
  drag: any = null,
  thumbStart = 0,
  thumbEnd = 0,
  timer = 0;
type PreviewCue = { a: number; b: number; text: string; outA: number; outB: number };
const tip = shallowRef<{ cue: PreviewCue; x: number; bottom: number } | null>(null);
let pending: PreviewCue | undefined,
  delay = 0;
function dismiss() {
  clearTimeout(delay);
  pending = undefined;
  if (tip.value) {
    tip.value = null;
    redraw();
  }
}
function hover(e: PointerEvent) {
  const v = view.value!;
  const rect = canvas.value!.getBoundingClientRect();
  const y = e.clientY - rect.top;
  if (
    hidden.value[0] ||
    e.buttons ||
    y < 34 ||
    y >= 34 + (v.clientHeight - 29) / 3 - 10 ||
    !p.captions.length
  )
    return dismiss();
  // Hit-test raw times, independent of the magnet and playback position.
  const unit = p.length / (v.clientWidth * zoom.value);
  const t = (v.scrollLeft + e.clientX - rect.left) * unit;
  let lo = 0,
    hi = p.captions.length;
  while (lo < hi) {
    let mid = (lo + hi) >> 1;
    if (p.captions[mid].a <= t) lo = mid + 1;
    else hi = mid;
  }
  const cue = p.captions[lo - 1] as PreviewCue | undefined;
  if (!cue || t >= cue.b || p.cuts.some((c) => c.a <= t && t < c.b)) return dismiss();
  if (pending === cue) return;
  clearTimeout(delay);
  pending = cue;
  const left = Math.max(0, cue.a / unit - v.scrollLeft),
    right = Math.min(v.clientWidth, cue.b / unit - v.scrollLeft);
  const x = Math.min(innerWidth - 198, Math.max(198, rect.left + (left + right) / 2));
  const show = () => {
    tip.value = { cue, x, bottom: innerHeight - rect.top - 22 };
    redraw();
  };
  if (tip.value) show();
  else delay = window.setTimeout(show, 210);
}
const stamp = (us: number) => new Date(Math.floor(us / 1000)).toISOString().slice(11, 23);
watch([() => p.captions, () => hidden.value[0], zoom], dismiss);

function redraw() {
  if (!raf) raf = requestAnimationFrame(draw);
}
watch(
  () => p.media,
  (m) => {
    zoom.value = 1;
    pyramid.length = 0;
    image.src = '';
    thumbStart = 0;
    thumbEnd = p.length;
    if (m?.thumbs) image.src = 'data:image/jpeg;base64,' + m.thumbs;
    if (m?.peaks) {
      const raw = Uint8Array.from(atob(m.peaks), (c) => c.charCodeAt(0));
      let a = new Int16Array(raw.buffer);
      pyramid.push(a);
      while (a.length > 16) {
        const b = new Int16Array(Math.ceil(a.length / 8) * 4);
        for (let i = 0; i < a.length / 4; i += 2)
          for (let k = 0; k < 4; k++) {
            const n = 4 * i + k;
            b[i * 2 + k] = (k % 2 ? Math.max : Math.min)(a[n], a[n + 4] ?? a[n]);
          }
        pyramid.push(b);
        a = b;
      }
    }
    redraw();
  },
);
function sprite(data: string, a: number, b: number) {
  thumbStart = a;
  thumbEnd = b;
  image.src = 'data:image/jpeg;base64,' + data;
}
function visible() {
  dismiss();
  redraw();
  clearTimeout(timer);
  timer = window.setTimeout(() => {
    if (!view.value || !p.media?.meta.video) return;
    const { clientWidth: w, scrollLeft: l } = view.value;
    const u = p.length / (w * zoom.value);
    emit(
      'visible',
      Math.max(0, Math.floor(l * u)),
      Math.min(p.length, Math.ceil((l + w) * u)),
      Math.ceil(w / 96),
    );
  }, 360);
}
function fmt(t: number) {
  let n = Math.floor(t / 1e6);
  return (
    [Math.floor(n / 3600), Math.floor(n / 60) % 60, n % 60]
      .map((i) => String(i).padStart(2, '0'))
      .join(':') +
    (zoom.value > 16 ? '.' + String(Math.floor(t / 1000) % 1000).padStart(3, '0') : '')
  );
}
function draw() {
  raf = 0;
  const c = canvas.value,
    v = view.value;
  if (!c || !v) return;
  const w = v.clientWidth,
    h = v.clientHeight,
    r = devicePixelRatio;
  if (c.width !== w * r || c.height !== h * r) {
    c.width = w * r;
    c.height = h * r;
  }
  const g = c.getContext('2d')!;
  g.setTransform(r, 0, 0, r, 0, 0);
  const unit = (p.length || 6e7) / (w * zoom.value),
    x = (t: number) => t / unit - v.scrollLeft;
  const row = (h - 29) / 3;
  function fill(color: string, left: number, y: number, width: number, height: number) {
    g.fillStyle = color;
    g.fillRect(left, y, width, height);
  }
  fill('#15171b', 0, 0, w, h);
  g.font = '11px ui-monospace, monospace';
  const step =
    [
      0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600,
      1200, 1800, 3600, 7200, 14400,
    ].find((t) => (t * 1e6) / unit > 98) ?? 28800;
  for (
    let t = Math.floor((v.scrollLeft * unit) / 1e6 / step) * step;
    t <= ((v.scrollLeft + w) * unit) / 1e6;
    t += step
  ) {
    const l = x(t * 1e6);
    g.fillStyle = '#a6adb8';
    g.fillText(fmt(Math.round(t * 1e6)), l + 5, 16);
    fill('#373b42', l, 20, 1, h);
    for (let k = 1; k < 5; k++) fill('#454953', l + (k * step * 2e5) / unit, 23, 1, 5);
  }
  for (let i = 0; i < 3; i++) {
    const y = 30 + row * i;
    fill('#24272d', 0, y, w, row - 2);
    if (hidden.value[i] || !p.length) continue;
    if (!i)
      for (const s of p.captions) {
        const a = x(s.a),
          width = x(s.b) - a;
        if (a > w || a + width < 0) continue;
        fill(
          tip.value?.cue === s ? '#7561a2' : '#544578',
          a,
          y + 4,
          Math.max(1, width - 2),
          row - 10,
        );
        g.save();
        g.beginPath();
        g.rect(a, y, width - 2, row);
        g.clip();
        g.fillStyle = '#e1d8ff';
        g.fillText(s.text, a + 6, y + row / 2 + 3);
        g.restore();
      }
    if (i === 1 && p.media?.meta.video) {
      fill('#294467', 0, y, w, row - 3);
      if (image.naturalWidth && image.complete)
        g.drawImage(image, x(thumbStart), y + 4, (thumbEnd - thumbStart) / unit, row - 11);
    }
    if (i === 2 && pyramid.length) {
      fill('#123e39', 0, y, w, row - 3);
      const level = Math.min(pyramid.length - 1, Math.max(0, Math.floor(Math.log2(unit / 10000)))),
        stride = 10000 * 2 ** level;
      const data = pyramid[level],
        channels = p.media.meta.audio[p.media.track || 0]?.channels === 1 ? 1 : 2;
      for (let ch = 0; ch < channels; ch++) {
        const cy = y + ((ch + 0.5) * (row - 3)) / channels,
          scale = (row - 5) / channels / 50000;
        for (let j = 0; j < w; j++) {
          const k = Math.floor(((v.scrollLeft + j) * unit) / stride) * 4 + ch * 2;
          if (k >= data.length) break;
          fill(
            p.muted ? '#738482' : '#4bd6ab',
            j,
            cy - data[k + 1] * scale,
            1,
            Math.max(1, (data[k + 1] - data[k]) * scale),
          );
        }
      }
    }
  }
  for (const t of p.marks) fill('#d6e3ff', x(t), 28, 1, h);
  for (const s of p.mutes) fill('#b0afba83', x(s.a), 29 + 2 * row, (s.b - s.a) / unit, row);
  for (const s of p.cuts) {
    const l = x(s.a),
      b = x(s.b);
    fill('#0b0d11d9', l, 29, b - l, h);
    for (let i = Math.max(l, -4); i < Math.min(b, w); i += 6) fill('#78474c88', i, 29, 1, h);
  }
  function band(s: any, col: string, border: string, strong = false) {
    const a = x(s.a),
      b = x(s.b);
    if (b < 0 || a > w) return;
    fill(col, a, 28, Math.max(2, b - a), h - 28);
    g.strokeStyle = border;
    g.lineWidth = strong ? 2 : 1;
    g.strokeRect(a, 29, Math.max(2, b - a), h - 31);
    if (strong) for (const xx of [a, b]) fill(border, xx - 2, h / 2, 5, 23);
  }
  p.matches.forEach((s, i) =>
    band(s, '#ffc92242', i === p.current ? '#ffdd62' : '#d3ae36', i === p.current),
  );
  p.selection.forEach((s) => band(s, '#4f98ff3f', '#72b6ff', true));
  const pos = x(p.time);
  fill('#5ba6ff', pos - 1, 0, 2, h);
  g.fillStyle = '#5ba6ff';
  g.beginPath();
  g.moveTo(pos - 6, 0);
  g.lineTo(pos + 6, 0);
  g.lineTo(pos + 6, 12);
  g.lineTo(pos, 18);
  g.lineTo(pos - 6, 12);
  g.fill();
}
function position(e: PointerEvent) {
  const v = view.value!,
    unit = p.length / (v.clientWidth * zoom.value);
  let t = Math.round((v.scrollLeft + e.clientX - v.getBoundingClientRect().left) * unit);
  if (snap.value && !e.altKey) {
    let d = 7 * unit;
    let near = t;
    for (const n of p.snapPoints) {
      const diff = Math.abs(n - t);
      if (diff < d) {
        d = diff;
        near = n;
      }
    }
    if (near === t && p.media?.pts?.length) {
      const pts = p.media.pts;
      let l = 0,
        r = pts.length;
      while (l < r) {
        const m = (l + r) >> 1;
        if (pts[m] < t) l = m + 1;
        else r = m;
      }
      for (const n of [pts[l], pts[l - 1]])
        if (Math.abs(n - t) < d) {
          near = n;
          d = Math.abs(n - t);
        }
    }
    t = near;
  }
  return Math.min(p.length, Math.max(0, t));
}
function down(e: PointerEvent) {
  dismiss();
  if (!p.length) return;
  canvas.value!.setPointerCapture(e.pointerId);
  const t = position(e),
    v = view.value!,
    dx = (8 * p.length) / (v.clientWidth * zoom.value);
  if (
    e.shiftKey &&
    e.offsetY > 28 &&
    e.offsetY < 29 + (v.clientHeight - 29) / 3 &&
    !locked.value[0]
  ) {
    const i = p.captions.findIndex((c) => c.a <= t && c.b > t);
    if (i !== -1) {
      drag = { caption: i, start: t, original: p.captions[i] };
      return;
    }
  }
  if (knife.value) {
    emit('split', t);
    return;
  }
  const selected = p.selection.length ? p.selection : p.matches.slice(p.current, p.current + 1);
  for (const [i, s] of selected.entries())
    for (const key of ['a', 'b'])
      if (Math.abs(t - s[key]) <= dx && e.offsetY > 28) {
        drag = { i, key, selected };
        return;
      }
  drag = { start: t, seek: e.offsetY < 29 };
  emit('seek', t);
}
function move(e: PointerEvent) {
  if (!drag) return hover(e);
  const t = position(e);
  if (drag.caption !== undefined) {
    const s = drag.original,
      delta = Math.max(-s.a, Math.min(p.length - s.b, t - drag.start));
    drag.range = { a: s.a + delta, b: s.b + delta };
    emit('select', [drag.range]);
    return;
  }
  if (drag.seek) emit('seek', t);
  else if (drag.key) {
    const arr = [...drag.selected];
    arr[drag.i] = { ...arr[drag.i], [drag.key]: t };
    if (arr[drag.i].a < arr[drag.i].b) emit('select', arr);
  } else if (t !== drag.start)
    emit('select', [{ a: Math.min(t, drag.start), b: Math.max(t, drag.start) }]);
}
function up() {
  if (drag?.caption !== undefined && drag.range) emit('shiftCue', drag.caption, drag.range);
  drag = null;
}
function scale(factor: number) {
  const v = view.value!;
  const old = zoom.value;
  zoom.value = Math.max(1, Math.min(2000, old * factor));
  nextTick(() => {
    v.scrollLeft += ((zoom.value - old) * v.clientWidth * p.time) / (p.length || 1);
    visible();
  });
}
function wheel(e: WheelEvent) {
  if (e.ctrlKey || e.metaKey) {
    e.preventDefault();
    scale(e.deltaY < 0 ? 1.2 : 1 / 1.2);
  } else if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) view.value!.scrollLeft += e.deltaY;
}
watch(
  [
    () => p.time,
    () => p.selection,
    () => p.matches,
    () => p.current,
    () => p.cuts,
    () => p.mutes,
    () => p.captions,
    () => p.marks,
    () => p.muted,
    hidden,
    zoom,
  ],
  redraw,
  { deep: false },
);
watch(
  () => p.time,
  (t) => {
    const v = view.value!;
    const x = (t / (p.length || 1)) * v.clientWidth * zoom.value;
    if (x < v.scrollLeft || x > v.scrollLeft + v.clientWidth)
      v.scrollLeft = x - v.clientWidth * 0.15;
  },
);
onMounted(() => {
  image.onload = redraw;
  observer = new ResizeObserver(() => {
    dismiss();
    redraw();
  });
  observer.observe(view.value!);
  redraw();
});
onBeforeUnmount(() => {
  dismiss();
  observer.disconnect();
  clearTimeout(timer);
});
defineExpose({ scale, sprite });
</script>
<template>
  <section class="timeline">
    <div
      v-if="tip"
      role="tooltip"
      class="cue-preview"
      :style="{ left: tip.x + 'px', bottom: tip.bottom + 'px' }"
    >
      <div class="row">
        <b>C1</b><span>成片</span><code>{{ stamp(tip.cue.outA) }} – {{ stamp(tip.cue.outB) }}</code
        ><i /><span>{{ ((tip.cue.outB - tip.cue.outA) / 1e6).toFixed(2) }} 秒</span>
      </div>
      <div class="cue-text">{{ tip.cue.text }}</div>
    </div>
    <div class="tools">
      <b>时间轴</b><span class="sep" /><button
        title="选择工具"
        :class="{ on: !knife }"
        @click="knife = false"
      >
        <MousePointer2 /></button
      ><button title="点击轨道分割" :class="{ on: knife }" @click="knife = !knife">
        <Scissors /></button
      ><button
        title="吸附帧、语音、停顿和剪辑点 · 按住 Option 临时关闭"
        :class="{ on: snap }"
        @click="snap = !snap"
      >
        <Magnet /></button
      ><slot /><i /><button title="适应窗口" @click="scale(0)"><Maximize /></button
      ><button @click="scale(0.5)" title="缩小"><ZoomOut /></button
      ><input
        aria-label="时间轴缩放"
        type="range"
        min="0"
        max="10.96"
        step=".01"
        :value="Math.log2(zoom)"
        @input="scale(2 ** Number(($event.target as HTMLInputElement).value) / zoom)"
      /><button @click="scale(2)" title="放大"><ZoomIn /></button>
    </div>
    <div class="tracks">
      <div class="labels">
        <div title="按住 Shift 拖动 C1 字幕可平移" v-for="(l, i) in labels" :key="l">
          <b>{{ l }}</b><button
            :title="locked[i] ? '解锁' : '锁定'"
            :class="{ on: locked[i] }"
            @click="
              locked[i] = !locked[i];
              emit('lock', [...locked]);
            "
          >
            <component :is="locked[i] ? Lock : LockOpen" /></button
          ><button
            :title="i === 2 ? '静音' : '显示或隐藏'"
            @click="
              i === 2
                ? emit('mute')
                : ((hidden[i] = !hidden[i]), redraw(), emit('visibility', [...hidden]))
            "
          >
            <component :is="i === 2 ? (muted ? VolumeX : Volume2) : hidden[i] ? EyeOff : Eye" />
          </button>
        </div>
      </div>
      <div class="scroll" ref="view" @scroll="visible" @wheel="wheel">
        <div :style="{ width: zoom * 100 + '%', height: '100%' }">
          <canvas
            ref="canvas"
            @pointerdown="down"
            @pointerleave="dismiss"
            @pointermove="move"
            @pointerup="up"
            @pointercancel="drag = null"
          />
        </div>
      </div>
    </div>
  </section>
</template>
