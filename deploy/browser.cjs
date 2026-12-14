// Local release test only. The Python parent checks the temporary certificate.
const fs = require('node:fs')
const assert = require('node:assert/strict')
const { chromium } = require('playwright')

async function test() {
  const url = process.argv[2]
  assert.match(url, /^https:\/\/127\.0\.0\.1:[0-9]+$/)
  const code = fs.readFileSync(0, 'utf8')
  const browser = await chromium.launch({ channel: 'msedge', headless: true })
  try {
    const page = await browser.newPage({ ignoreHTTPSErrors: true, viewport: {width: 390, height: 844} })
    const errors = []
    page.on('pageerror', e => errors.push(e.message))
    page.on('response', r => { if (r.status() >= 400) errors.push([r.status(),new URL(r.url()).pathname]) })
    page.on('console', m => { if (m.type() === 'error') errors.push(m.text().slice(0, 80)) })
    page.setDefaultTimeout(9000)
    const button = (op, value) => page.locator('[data-op="'+op+'"]'+(value?'[data-v="'+value+'"]':'')).first()
    const click = (op, value) => button(op, value).click()
    await page.goto(url + '/')
    await page.locator('#code').waitFor()
    await page.screenshot({path: 'entry.png'})
    await page.locator('#code').fill(code)
    await page.getByRole('button', {name:'进入日记'}).click()
    await page.locator('#sharing').waitFor().catch(async err => {
      console.error('After login:', page.url(), (await page.locator('body').innerText()).slice(0,200), errors)
      throw err
    })
    await page.screenshot({path:'home.png'})
    await click('library')
    await click('story','1')
    await click('choose')
    await page.locator('.preferences summary').click()
    await click('before','0:2')
    await click('lock')
    await click('event','finish')
    await click('after','0:2')
    await page.locator('details:has(#planTime) summary').click()
    await click('savePlan')
    await button('repeat').waitFor()
    await page.reload()
    await button('repeat').waitFor()
    await click('week')
    assert.match(await page.locator('.stats').innerText(), /完成\s*1\s*件/)
    await page.setViewportSize({width:1280, height:960})
    await click('family')
    await click('clearAsk')
    await click('clear')
    await page.locator('#sharing').waitFor()
    await click('family')
    await click('logout')
    await page.locator('#code').waitFor()
    assert.deepEqual(errors, [])
    console.log('PASS: Edge login, library, check-in, ratings, plan persistence, week, clear, logout')
  } finally {
    await browser.close()
  }
}
test().catch(err => { console.error(err); process.exitCode = 1 })
