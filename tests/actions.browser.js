// Requires the local panel with the reviewed recordings, Chrome and playwright-core.
const assert = require('node:assert/strict')
const {chromium} = require('playwright-core')

async function check(page) {
  const sent = [], errors = []
  page.on('pageerror', e => errors.push(e.message))
  page.on('websocket', ws => ws.on('framesent', e => sent.push(JSON.parse(e.payload).key)))
  await page.goto('/#review')
  await page.waitForSelector('[data-action="wrap"]')
  const action = name => page.click('[data-action="'+name+'"]')
  const frame = () => page.locator('#scrub').inputValue().then(Number)
  const settled = async (source, expected) => {
    await page.waitForFunction(() => {
      const video = document.querySelector('#movie')
      return video.paused && !video.seeking && video.readyState >= 2
    })
    assert.equal(await page.locator('#recording').inputValue(), source)
    assert.equal(await frame(), expected)
    const shown = await page.evaluate(() =>
      Number(document.querySelector('#scrub').min)+Math.floor(document.querySelector('#movie').currentTime*30))
    assert.equal(shown, expected)
  }
  const frozen = async () => {
    const f = await frame()
    await page.waitForTimeout(200)
    assert.equal(await frame(), f)
  }
  assert.equal(await page.locator('#recording').inputValue(), 'right_01')
  for (const [side, openId, openFrame, source, pre, closed, release] of [
    ['right','r03_ep06',1970,'r03_ep06',1991,2046,2227],
    ['left','l05_ep06',839,'l02_ep22',1168,1222,1595],
  ]) {
    await page.click('[data-history="'+side+'"]')
    await action('open')
    await settled(openId, openFrame)
    await action('pregrasp')
    await settled(source, pre)
    for (const [name,end] of [['wrap',closed],['release',release]]) {
      await action(name)
      await page.waitForFunction(() => document.querySelector('#request').textContent.startsWith('预演结束'))
      await settled(source, end)
      await frozen()
      await page.selectOption('#percent','37')
      await page.click('#seek')
      const result = await page.request.get('/actions/'+side+'/'+name+'?progress=0.37')
      await settled(source, (await result.json()).frame)
    }
  }
  await action('release')
  await page.click('#play')
  await frozen()
  await action('wrap')
  await page.click('[data-history="right"]')
  await settled('right_01',1625)
  await frozen()
  await action('wrap')
  await page.click('#release10')
  await frozen()
  assert.match(await page.locator('#request').textContent(), /请求 释放 10%/)
  assert.deepEqual(sent, [])
  await action('release')
  await page.keyboard.press('Escape')
  await page.waitForSelector('[data-action="wrap"]:disabled')
  await frozen()
  await page.click('#reset')
  await page.waitForSelector('[data-action="wrap"]:enabled')
  await settled('r03_ep06',1941)
  await action('wrap')
  await page.evaluate(() => socket.close())
  await page.waitForSelector('[data-action="wrap"]:disabled')
  await frozen()
  assert.deepEqual(sent, ['stop','reset'])
  assert.deepEqual(errors, [])
}

async function main() {
  const browser = await chromium.launch({channel:'chrome'})
  try {
    const page = await browser.newPage({baseURL:'http://127.0.0.1:28960'})
    page.setDefaultTimeout(12000)
    await check(page)
    console.log('Action queries, segment previews, cancellation and WebSocket isolation passed')
  } finally {
    await browser.close()
  }
}
main().catch(e => { console.error(e); process.exitCode = 1 })
