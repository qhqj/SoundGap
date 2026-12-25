import { _electron as electron } from 'playwright-core'
import assert from 'node:assert/strict'
import path from 'node:path'
const app=await electron.launch({args:['.'],timeout:20000})
try {
const page=await app.firstWindow()
page.on('pageerror',e=>console.error(e))
page.on('console',msg=>console.log(msg.text().slice(0,300)))
const src=path.resolve('.local/demo.mp4')
await app.evaluate(({dialog},src)=>{dialog.showOpenDialog=async()=>({filePaths:[src]})},src)
await page.getByText('选择本地文件').click()
await page.waitForFunction(()=>document.querySelector('video')?.readyState>=2,null,{timeout:15000})
await page.click('.play')
await page.waitForFunction(()=>document.querySelector('video').currentTime>.2)
await page.click('.play')
console.log('preview',await page.locator('video').evaluate(v=>[v.duration,v.currentTime,v.videoWidth]))
assert.equal(await page.locator('canvas').count(),1)
assert.equal(await page.locator('.error').count(),0)
await page.getByText('开始识别').click()
await page.waitForFunction(()=>document.querySelector('.sentence,.error'),null,{timeout:90000})
console.log((await page.locator('aside').innerText()).slice(0,300))
if(await page.locator('.error').count())throw Error(await page.locator('.error').innerText())
await page.locator('.finder input').fill('这个')
await page.waitForSelector('.hit')
console.log('hits',await page.locator('.hit').count())
await page.getByText('全选命中').click()
await page.screenshot({path:'.local/ui.png',scale:'css'})
}finally{await app.close()}
