// Run with Chrome and playwright-core. The page is opened directly from disk.
const assert = require('node:assert/strict')
const path = require('node:path')
const { pathToFileURL } = require('node:url')
const { chromium } = require('playwright-core')

async function check(page) {
  const url = pathToFileURL(path.resolve(__dirname, '../releases/FR3-Keyboard.html'))
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  await page.goto(url.href + '#visual')
  const tap = id => page.locator('#' + id).click()
  const text = id => page.locator('#' + id).innerText()
  const image = id => page.locator('#' + id).evaluate(canvas => canvas.toDataURL())
  const press = async keys => {
    for (const key of keys) await page.keyboard.press(key)
  }
  assert.equal(await page.locator('#visualScene').isVisible(), true)
  await tap('enable')
  await tap('k16') // Wrap before alignment.
  assert.match(await text('last1'), /被拒/)
  assert.equal(await text('h1'), '张开 0%')
  const top = await image('topScene')
  const wrist = await image('wristScene')
  await press('l')
  assert.notEqual(await image('topScene'), top)
  assert.notEqual(await image('wristScene'), wrist)
  await press('j')
  assert.equal(await image('topScene'), top)
  assert.equal(await image('wristScene'), wrist)
  // Reach each target at 10 mm / 5 degrees per press. Keep the axes independent.
  for (const [index, [move, turn]] of [
    ['jjjjjjjjiiiiiuu', 'llll'],
    ['llllllkkkko', 'jjjjjj'],
    ['jjjiiiiiiiiuuu', 'lllllllll'],
  ].entries()) {
    if (index) {
      await tap('nextScene')
      assert.equal(await text('n'), '0')
      assert.equal(await page.locator('#k10').isDisabled(), true)
      await tap('enable')
    }
    await press(move)
    await press('mn')
    assert.match(await text('last1'), /朝向/)
    await tap('r1')
    await press(turn)
    // At alignment the rendered bottle marker must actually be inside the wrist reticle.
    const center = await page.locator('#wristScene').evaluate(canvas => {
      const ctx = canvas.getContext('2d')
      return Array.from(ctx.getImageData(canvas.width/2, canvas.height/2, 1, 1).data)
    })
    assert.deepEqual(center, [255,255,255,255])
    await tap('m1')
    await press('m') // A subsequent positioning error invalidates this preshape.
    await press('io')
    await press('ukn')
    assert.match(await text('last1'), /预抓/)
    await press('mn')
    assert.equal(await text('goal'), '✓ 视觉对准完成')
  }
  await tap('classicMode')
  await press(['Enter', ...'5jjimn'])
  assert.equal(await text('goal'), '✓ 练习完成')
  assert.deepEqual(errors, [])
}

async function main() {
  const browser = await chromium.launch({ channel:'chrome' })
  try {
    await check(await browser.newPage())
    console.log('Visual alignment, all bottle positions, rejection and classic mode passed')
  } finally {
    await browser.close()
  }
}
main().catch(error => { console.error(error); process.exitCode=1 })
