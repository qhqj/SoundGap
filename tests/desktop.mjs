import { _electron as electron } from 'playwright-core';
import assert from 'node:assert/strict';
import path from 'node:path';
import fs from 'node:fs';
const app = await electron.launch({
  args: ['.'],
  env: {
    ...process.env,
    SG_TEST: '1',
    SOUNDGAP_MODELS: process.env.MODELS || process.env.SOUNDGAP_MODELS || '',
  },
  timeout: 20000,
});
try {
  const page = await app.firstWindow();
  page.on('pageerror', (e) => console.error(e));
  page.on('console', (msg) => console.log(msg.text().slice(0, 300)));
  const src = path.resolve('.local/demo.mp4');
  await app.evaluate(({ dialog }, src) => {
    dialog.showOpenDialog = async () => ({ filePaths: [src] });
  }, src);
  await page.getByText('选择本地文件').click();
  await page.waitForFunction(() => document.querySelector('video')?.readyState >= 2, null, {
    timeout: 15000,
  });
  await page.click('.play');
  await page.waitForFunction(() => document.querySelector('video').currentTime > 0.2);
  await page.click('.play');
  console.log(
    'preview',
    await page.locator('video').evaluate((v) => [v.duration, v.currentTime, v.videoWidth]),
  );
  assert.equal(await page.locator('canvas').count(), 1);
  assert.equal(await page.locator('.error').count(), 0);
  await page.getByText('开始识别').click();
  await page.waitForFunction(() => document.querySelector('.sentence,.error'), null, {
    timeout: 90000,
  });
  console.log((await page.locator('aside').innerText()).slice(0, 300));
  if (await page.locator('.error').count()) throw Error(await page.locator('.error').innerText());
  await page.locator('.finder input').fill('这个');
  await page.waitForSelector('.hit');
  await page.waitForFunction(
    () => {
      const v = document.querySelector('video');
      return !v.seeking && v.currentTime > 2;
    },
    {},
    { timeout: 3000 },
  );
  const t = await page.locator('video').evaluate((v) => v.currentTime);
  await page.click('.play');
  await page.waitForFunction((t) => document.querySelector('video').currentTime > t + 0.1, t, {
    timeout: 4000,
  });
  await page.click('.play');
  console.log('seek and resume', t, await page.locator('video').evaluate((v) => v.currentTime));
  console.log('hits', await page.locator('.hit').count());
  await page.getByText('全选命中').click();
  page.on('dialog', (d) => d.accept());
  await page.getByText('删除', { exact: true }).click();
  await page.waitForSelector('.deleted');
  await page.click('[title=撤销]');
  assert.equal(await page.locator('.deleted').count(), 0);
  await page.click('[title=重做]');
  await page.waitForSelector('.deleted');
  await page.getByText('智能清理').click();
  await page.getByText('停顿', { exact: true }).click();
  await page.getByText('检测停顿').click();
  await page.waitForSelector('.candidate,.error', { timeout: 30000 });
  if (await page.locator('.error').count()) throw Error(await page.locator('.error').innerText());
  console.log('pauses', await page.locator('.candidate').count());
  await page.getByText('转写文本', { exact: true }).first().click();
  await page.locator('.finder input').fill('嗯');
  await page.getByText('生成字幕', { exact: true }).click();
  await page.waitForSelector('.cue');
  const saved = path.resolve('.local/run-' + Date.now());
  await app.evaluate(({ dialog, shell }, saved) => {
    dialog.showSaveDialog = async (_win, opts) => ({
      filePath: saved + '.' + opts.filters[0].extensions[0],
    });
    shell.showItemInFolder = () => {};
  }, saved);
  await page.click('[title^="保存 ⌘"]');
  await page.waitForFunction(() =>
    document.querySelector('header strong')?.innerText.endsWith('.soundgap'),
  );
  const savedData = JSON.parse(fs.readFileSync(saved + '.soundgap'));
  assert.ok(
    savedData.state.words.length > 100 &&
      savedData.state.captions.length &&
      savedData.state.cuts.length,
  );
  await app.evaluate(({ dialog }, saved) => {
    dialog.showOpenDialog = async () => ({ filePaths: [saved + '.soundgap'] });
  }, saved);
  await page.click('[title^="新建"]');
  await page.click('[title^="打开项目"]');
  await page.waitForFunction(() =>
    document.querySelector('header strong')?.innerText.endsWith('.soundgap'),
  );
  await page.getByText('转写文本', { exact: true }).first().click();
  await page.locator('.finder input').fill('嗯');
  await page.waitForSelector('.hit');
  await page.screenshot({ path: '.local/ui.png', scale: 'css' });
  const box = await page.locator('canvas').boundingBox();
  const moveTo = async (t) =>
    page.mouse.move(box.x + (box.width * t) / (savedData.meta.duration / 1e6), box.y + 55);
  const at = await page.locator('video').evaluate((v) => v.currentTime);
  const later = savedData.state.captions.find((c) => c.text.includes('今天') && c.a > 35000000);
  await moveTo((later.a + later.b) / 2e6);
  const tip = page.getByRole('tooltip');
  await tip.waitFor({ timeout: 3000 });
  assert.ok((await tip.innerText()).includes(later.text));
  assert.equal(await page.locator('video').evaluate((v) => v.currentTime), at);
  // A CDP screenshot can synthesize a mouse leave. Capture the native surface.
  const png = await app.evaluate(async ({ BrowserWindow }) =>
    (await BrowserWindow.getAllWindows()[0].webContents.capturePage()).toPNG().toString('base64'),
  );
  fs.writeFileSync('.local/hover.png', Buffer.from(png, 'base64'));
  assert.equal(await tip.count(), 1);
  await page.mouse.down();
  assert.equal(await tip.count(), 0);
  await page.mouse.up();
  await moveTo(1);
  await tip.waitFor();
  assert.ok((await tip.boundingBox()).x >= 0);
  await page.mouse.move(box.x + 100, box.y + 180);
  assert.equal(await tip.count(), 0);
  console.log('C1 full text, time invariant, edge, drag, leave passed');
  await page.locator('video').evaluate((v) => {
    v.currentTime = 2.7;
    v.muted = true;
  });
  await page.click('.play');
  await page.waitForFunction(() => document.querySelector('video').currentTime > 3.2, null, {
    timeout: 4000,
  });
  await page.click('.play');
  for (const ext of ['mp4', 'srt', 'mkv']) {
    await page.getByText('导出', { exact: true }).click();
    await page.locator('.dialog select').nth(1).selectOption({ label: ext });
    if (ext !== 'srt')
      await page
        .locator('.dialog select')
        .last()
        .selectOption(ext === 'mp4' ? 'hard' : 'soft');
    await page.getByText('选择位置并导出').click();
    await page.waitForFunction(
      () =>
        document.querySelector('.error') ||
        document.querySelector('footer').innerText.includes('导出完成'),
      null,
      { timeout: 30000 },
    );
    if (await page.locator('.error').count()) throw Error(await page.locator('.error').innerText());
    assert.ok(fs.statSync(saved + '.' + ext).size > 0);
    console.log('exported', saved + '.' + ext);
  }
  fs.writeFileSync('.local/last-run', saved);
  await app.evaluate(({ dialog }, saved) => {
    dialog.showOpenDialog = async () => ({ filePaths: [saved + '.mp4'] });
  }, saved);
  await page.getByText('导入媒体').click();
  await page.waitForFunction(() => document.querySelector('video')?.duration < 59);
  await page.click('.play');
  await page.waitForFunction(() => document.querySelector('video')?.currentTime > 1.4);
  await page.screenshot({ path: '.local/play.png', scale: 'css' });
  console.log(
    'played',
    await page.locator('video').evaluate((v) => [v.duration, v.currentTime, v.videoWidth]),
  );
} finally {
  await app.close();
}
