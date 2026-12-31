// Exercise the local right console only when the server advertises the simulated driver.
const assert = require('node:assert/strict')
const { chromium } = require('playwright-core')

async function main() {
  const browser = await chromium.launch({ channel:'chrome' })
  try {
    const home = await browser.newPage({baseURL:'http://127.0.0.1:28960'})
    assert.equal((await (await home.request.get('/right/mode')).json()).mode,'sim')
    const errors = []
    await home.goto('/')
    const popup = home.waitForEvent('popup')
    await home.getByRole('link',{name:'右臂后端'}).click()
    const page = await popup
    page.on('pageerror',error=>errors.push(error.message))
    await page.locator('#connect').click()
    await page.waitForFunction(()=>document.querySelector('#wrist').naturalWidth>0)
    for (const op of ['z+','yaw+','close','open']) {
      await page.selectOption('#op',op)
      await page.locator('#preview').click()
      await page.locator('#go:enabled').waitFor()
      await page.locator('#go').click()
      await page.waitForFunction(action=>document.querySelector('#receipt').textContent
        .includes('动作已完成 · '+action),op)
      assert.equal(await page.locator('#go').isDisabled(),true)
    }
    await page.locator('#stop').click()
    await page.waitForFunction(()=>document.querySelector('#receipt').textContent.includes('请求停止'))
    assert.equal(await page.locator('#preview').isDisabled(),true)
    assert.deepEqual(errors,[])
    console.log('Simulated FR3 translation, wrist turn, Wuji close/open, image receipts and stop passed')
  } finally {
    await browser.close()
  }
}
main().catch(error=>{console.error(error);process.exitCode=1})
