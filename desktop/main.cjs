const { app, BrowserWindow, protocol, dialog, ipcMain, shell, Menu } = require('electron');
const path = require('node:path'),
  fs = require('node:fs'),
  crypto = require('node:crypto');
const { spawn } = require('node:child_process'),
  { createInterface } = require('node:readline');
const root = path.resolve(__dirname, '..');
const home = app.isPackaged
  ? fs.readFileSync(path.join(process.resourcesPath, 'runtime.txt'), 'utf8').trim()
  : root;
const local = path.join(
  home,
  '.local',
  !app.isPackaged && process.env.SG_TEST ? 'test-profile' : '.',
);
const mkdir = (p) => (fs.mkdirSync(p, { recursive: true }), p);
app.setPath('userData', mkdir(path.join(local, 'profile')));
app.setName('声隙 SoundGap');
app.commandLine.appendSwitch('disable-background-networking');
protocol.registerSchemesAsPrivileged([
  {
    scheme: 'sgmedia',
    privileges: { standard: true, secure: true, stream: true, supportFetchAPI: true },
  },
]);
const prefs = path.join(local, 'settings.json'),
  recovery = path.join(local, 'recovery.soundgap');
const read = (f) => JSON.parse(fs.readFileSync(f, 'utf8'));
function write(f, data) {
  let t = f + '.' + crypto.randomUUID() + '.tmp';
  fs.writeFileSync(t, JSON.stringify(data), { mode: 0o600, flag: 'wx' });
  fs.renameSync(t, f);
}
let cfg = {
  models: process.env.SOUNDGAP_MODELS || path.join(home, 'models'),
  cache: path.join(local, 'cache'),
  temp: path.join(local, 'tmp'),
  recent: [],
  ...(fs.existsSync(prefs) ? read(prefs) : {}),
};
if (!app.isPackaged && process.env.SG_TEST && process.env.SOUNDGAP_MODELS)
  cfg.models = process.env.SOUNDGAP_MODELS;
const mediaTypes = ['mp4', 'mov', 'mkv', 'webm', 'avi', 'mp3', 'wav', 'm4a', 'aac', 'flac', 'ogg'];
const allowed = new Set(),
  projects = new Set(),
  sources = new Map();
function grant(file) {
  if (
    !file ||
    !mediaTypes.includes(path.extname(file).slice(1).toLowerCase()) ||
    !fs.statSync(file).isFile()
  )
    throw Error('请选择本地音视频');
  allowed.add(file);
  return file;
}
function recent(f) {
  cfg.recent = [f, ...cfg.recent.filter((i) => i !== f)].slice(0, 12);
  write(prefs, cfg);
}
const mtServer = path.join(home, '.venv/bin/llama-server');
const mtModel = () => cfg.mtModel || path.join(home, '.local/translation/Hy-MT3-1.8B-Q4_K_M.gguf');
function settings() {
  return {
    ...cfg,
    mtEngine: fs.existsSync(mtServer),
    mtReady: fs.existsSync(mtModel()),
    recovery: fs.existsSync(recovery),
    installed: fs.existsSync(cfg.models)
      ? fs
          .readdirSync(cfg.models)
          .filter((n) => fs.existsSync(path.join(cfg.models, n, 'model.safetensors')))
      : [],
  };
}
let win,
  active,
  queue = [];
function send(d) {
  if (win && !win.isDestroyed()) win.webContents.send('update', d);
}
function cancel() {
  for (const q of queue) q.reject(Error('已取消'));
  queue = [];
  if (active) {
    active.cancelled = true;
    try {
      process.kill(-active.child.pid, 'SIGKILL');
    } catch {}
  }
}
function pump() {
  if (active || !queue.length) return;
  let job = (active = queue.shift()),
    { data, resolve, reject } = job;
  const temp = mkdir(path.join(cfg.temp, 'soundgap-' + crypto.randomUUID()));
  const child = (job.child = spawn(
    path.join(home, '.venv/bin/python'),
    ['-u', path.join(root, 'backend/worker.py')],
    {
      cwd: temp,
      detached: true,
      env: {
        ...process.env,
        PATH: '/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin',
        PYTHONNOUSERSITE: '1',
        PYTHONDONTWRITEBYTECODE: '1',
        PYTHONUTF8: '1',
        HF_HOME: path.join(local, 'hf'),
        HF_HUB_DISABLE_TELEMETRY: '1',
        HF_HUB_OFFLINE: data.op === 'download' ? '0' : '1',
        MODELS: cfg.models,
        SG_MT_SERVER: mtServer,
        SG_MT_MODEL: mtModel(),
        TMPDIR: temp,
        CACHE: mkdir(path.join(cfg.cache, 'soundgap-v1')),
      },
    },
  ));
  let result,
    err = '',
    details = '';
  child.stderr.on('data', (d) => (details = (details + d).slice(-3000)));
  child.on('error', (e) => (err = e.message));
  child.stdin.on('error', () => {});
  createInterface({ input: child.stdout }).on('line', (line) => {
    try {
      let obj = JSON.parse(line);
      if (obj.error) err = obj.error;
      else if ('result' in obj) result = obj.result;
      else if (obj.stage) send({ ...obj, queued: queue.length });
    } catch {}
  });
  child.on('close', (code) => {
    try {
      if (job.cancelled) throw Error('任务已取消');
      if (code !== 0 || result === undefined)
        throw Error((err + ' ' + details).trim().slice(-900) || '处理失败');
      if (data.op === 'open') {
        const key = crypto.randomUUID();
        if (sources.size > 3) sources.delete(sources.keys().next().value);
        sources.set(key, result.proxy || data.path);
        result.src = 'sgmedia://source/' + key;
        recent(data.path);
      }
      if (data.op === 'export') shell.showItemInFolder(result[0]);
      resolve(result);
    } catch (e) {
      reject(e);
    } finally {
      fs.rmSync(temp, { recursive: true, force: true });
      active = null;
      pump();
    }
  });
  child.stdin.end(JSON.stringify(data));
}
function job(data) {
  return new Promise((resolve, reject) => {
    queue.push({ data, resolve, reject });
    pump();
  });
}
async function choose(title, extensions, dir = false) {
  const r = await dialog.showOpenDialog(win, {
    title,
    properties: [dir ? 'openDirectory' : 'openFile'],
    filters: dir ? [] : [{ name: title, extensions }],
  });
  return r.filePaths[0];
}
async function saveAs(name, ext) {
  const { filePath } = await dialog.showSaveDialog(win, {
    defaultPath: name + '.' + ext,
    filters: [{ name: ext, extensions: [ext] }],
  });
  if (filePath && path.extname(filePath).toLowerCase() !== '.' + ext) throw Error('扩展名不符');
  return filePath;
}
ipcMain.on('sg-recover', (event, project) => {
  try {
    if (event.sender !== win.webContents || !allowed.has(project.path)) throw Error('拒绝写入');
    write(recovery, project);
    event.returnValue = true;
  } catch {
    event.returnValue = false;
  }
});
ipcMain.handle('sg', async (event, op, d) => {
  if (event.sender !== win.webContents || event.senderFrame !== win.webContents.mainFrame)
    throw Error('窗口无效');
  switch (op) {
    case 'settings':
      return settings();
    case 'configure': {
      if (active) throw Error('请等待任务结束');
      if (['models', 'cache', 'temp'].includes(d.key)) {
        const p = await choose('选择目录', [], true);
        if (p) cfg[d.key] = p;
      }
      if (d.key === 'mtModel') {
        const model = await choose('选择 Hy-MT3 翻译模型', ['gguf']);
        if (model && path.extname(model).toLowerCase() === '.gguf') cfg.mtModel = model;
      }
      if (d.prefs) cfg.options = d.prefs;
      write(prefs, cfg);
      return settings();
    }
    case 'clear':
      if (active) throw Error('正在处理');
      {
        const folder = path.join(cfg.cache, 'soundgap-v1');
        if (fs.existsSync(folder)) await shell.trashItem(folder);
        return true;
      }
    case 'cancel':
      cancel();
      return;
    case 'drop':
      return grant(d);
    case 'pick': {
      let f = await choose('导入音视频', mediaTypes);
      return f ? grant(f) : null;
    }
    case 'recent':
      if (!cfg.recent.includes(d.path)) throw Error('请重新选择文件');
      if (!d.path.endsWith('.soundgap')) return grant(d.path);
    case 'project':
    case 'recover': {
      let f =
        op === 'recent'
          ? d.path
          : op === 'recover'
            ? recovery
            : await choose('打开项目', ['soundgap']);
      if (!f) return null;
      const project = read(f);
      if (
        project.version !== 1 ||
        !project.meta?.fingerprint ||
        !Array.isArray(project.state?.words)
      )
        throw Error('项目格式不兼容');
      if (f !== recovery) {
        projects.add(f);
        recent(f);
      }
      if (
        !fs.existsSync(project.path) ||
        (!allowed.has(project.path) &&
          f !== recovery &&
          (
            await dialog.showMessageBox(win, {
              message: '关联本地素材？',
              detail: String(project.path),
              buttons: ['使用此文件', '重新关联'],
              cancelId: 1,
            })
          ).response !== 0)
      ) {
        const p = await choose('重新关联同一份素材', mediaTypes);
        if (!p) return null;
        project.path = p;
      }
      grant(project.path);
      return { file: f === recovery ? '' : f, project };
    }
    case 'auto':
      write(recovery, d.project);
      return;
    case 'save': {
      const file = projects.has(d.file)
        ? d.file
        : await saveAs(path.parse(d.project.meta.name).name, 'soundgap');
      if (!file) return null;
      write(file, d.project);
      projects.add(file);
      recent(file);
      return file;
    }
    case 'glossary': {
      if (typeof d.tsv === 'string') {
        const file = await saveAs('声隙翻译术语', 'tsv');
        if (file) fs.writeFileSync(file, d.tsv, { encoding: 'utf8', flag: 'wx' });
        return;
      }
      const file = await choose('导入术语表', ['tsv', 'txt']);
      if (!file) return null;
      if (fs.statSync(file).size > 512 * 1024) throw Error('术语文件不能超过 512 KB');
      return fs.readFileSync(file, 'utf8');
    }
    case 'dictionary': {
      if (d.list) {
        const file = await saveAs('声隙词库', 'json');
        if (file) write(file, d.list);
        return;
      }
      const f = await choose('导入词库', ['json']);
      if (!f) return;
      const words = read(f);
      if (!Array.isArray(words) || words.some((s) => typeof s !== 'string'))
        throw Error('需要字符串数组');
      return words;
    }
    case 'download':
      return job({ op, name: d.name });
    case 'open':
    case 'translate':
    case 'asr':
    case 'silence':
    case 'thumbs':
    case 'export': {
      if (!allowed.has(d.path)) throw Error('请先选择素材');
      delete d.target;
      if (op === 'export') {
        if (
          !['mp4', 'mov', 'mkv', 'wav', 'mp3', 'flac', 'aac', 'srt', 'ass', 'vtt', 'txt'].includes(
            d.ext,
          )
        )
          throw Error('不支持的格式');
        const f = await saveAs(path.parse(d.path).name + '_剪辑', d.ext);
        if (!f) return null;
        if (fs.existsSync(f) || allowed.has(f)) throw Error('目标已存在，请使用新文件名');
        d.target = f;
      }
      return job({ ...d, op });
    }
    default:
      throw Error('不支持的操作');
  }
});
if (!app.requestSingleInstanceLock()) app.quit();
app.on('second-instance', () => {
  if (win) {
    win.show();
    win.focus();
  }
});
app.whenReady().then(() => {
  protocol.handle('sgmedia', (req) => {
    const file = sources.get(new URL(req.url).pathname.slice(1));
    if (!file) return new Response(null, { status: 404 });
    return require('./media.cjs').serve(file, req);
  });
  win = new BrowserWindow({
    width: 1500,
    height: 960,
    minWidth: 1100,
    minHeight: 730,
    titleBarStyle: 'hiddenInset',
    trafficLightPosition: { x: 16, y: 18 },
    backgroundColor: '#15171b',
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  win.webContents.on('will-navigate', (e) => e.preventDefault());
  win.webContents.session.setPermissionRequestHandler((_, __, cb) => cb(false));
  Menu.setApplicationMenu(
    Menu.buildFromTemplate([
      { role: 'appMenu' },
      {
        label: '编辑',
        submenu: [{ role: 'cut' }, { role: 'copy' }, { role: 'paste' }, { role: 'selectAll' }],
      },
      { role: 'windowMenu' },
    ]),
  );
  win.loadFile(path.join(root, 'dist/index.html'));
});
app.on('window-all-closed', () => app.quit());
app.on('before-quit', cancel);
