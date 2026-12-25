import { _electron as electron } from 'playwright-core';
import path from 'node:path';
import assert from 'node:assert/strict';
const app = await electron.launch({
  args: ['.'],
  env: {
    ...process.env,
    SG_TEST: '1',
    SOUNDGAP_MODELS: process.env.MODELS || process.env.SOUNDGAP_MODELS || '',
  },
});
try {
  const page = await app.firstWindow();
  const src = path.resolve('.local/min.wav');
  await app.evaluate(({ dialog }, src) => {
    dialog.showOpenDialog = async () => ({ filePaths: [src] });
  }, src);
  await page.getByText('选择本地文件').click();
  await page.getByText('开始识别').click();
  await page.waitForFunction(
    () => document.querySelector('footer').innerText.includes('语音识别'),
    null,
    { timeout: 20000 },
  );
  await page.getByText('取消', { exact: true }).click();
  await page.getByText('重试').click();
  await page.waitForSelector('.sentence', { timeout: 30000 });
  assert.equal(await page.locator('.error').count(), 0);
  await page.locator('.finder input').fill('这个');
  await page.waitForSelector('.hit');
  await page.getByText('全选命中').click();
  page.on('dialog', (d) => d.accept());
  await page.getByText('静音', { exact: true }).click();
  await page.waitForSelector('.sentence .quiet');
  console.log('audio-only, cancellation, retry and mute passed');
} finally {
  await app.close();
}
