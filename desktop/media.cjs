const fs = require('node:fs');
const path = require('node:path');
const { Readable } = require('node:stream');
const types = {
  mp4: 'video/mp4',
  mov: 'video/quicktime',
  webm: 'video/webm',
  mkv: 'video/x-matroska',
  avi: 'video/x-msvideo',
  mp3: 'audio/mpeg',
  wav: 'audio/wav',
  aac: 'audio/aac',
  m4a: 'audio/mp4',
  flac: 'audio/flac',
  ogg: 'audio/ogg',
};
// Chromium requires an explicit response to its initial bytes=0- probe.
async function serve(file, req) {
  const { size } = await fs.promises.stat(file);
  const range = req.headers.get('range');
  let start = 0,
    end = size - 1;
  if (range) {
    const parts = /^bytes=(\d*)-(\d*)$/.exec(range);
    if (parts && parts[1]) {
      start = Number(parts[1]);
      if (parts[2]) end = Math.min(end, Number(parts[2]));
    } else if (parts?.[2]) start = Math.max(0, size - Number(parts[2]));
    else start = size;
    if (start > end || !Number.isSafeInteger(start))
      return new Response(null, { status: 416, headers: { 'Content-Range': 'bytes */' + size } });
  }
  const headers = {
    'Content-Type': types[path.extname(file).slice(1).toLowerCase()] || 'application/octet-stream',
    'Content-Length': String(end - start + 1),
    'Accept-Ranges': 'bytes',
    'Cache-Control': 'no-store',
  };
  if (range) headers['Content-Range'] = 'bytes ' + start + '-' + end + '/' + size;
  const stream =
    req.method === 'HEAD' ? null : Readable.toWeb(fs.createReadStream(file, { start, end }));
  return new Response(stream, { status: range ? 206 : 200, headers });
}
module.exports = { serve };
