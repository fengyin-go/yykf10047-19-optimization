/* 校准复核台（/calibration-review）专属接线验证：选观测 -> 左侧浏览器按范围恢复 ->
 * 选候选 -> 同步 -> 签审 -> 回执。使用当前运行库中的 OBS-2（待确认，未关联）。 */
process.env.LD_LIBRARY_PATH =
  '/tmp/pwlibs/root/usr/lib/aarch64-linux-gnu:/tmp/pwlibs/root/lib/aarch64-linux-gnu'
const { chromium } = require('playwright')

const WEB = 'http://127.0.0.1:5173'
const API = 'http://127.0.0.1:8000'
let pass = 0, fail = 0
const check = (n, c, d = '') => { c ? (pass++, console.log('  ✅', n)) : (fail++, console.log('  ❌', n, d)) }

;(async () => {
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] })
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
  const errors = []
  page.on('pageerror', (e) => errors.push(String(e)))
  try {
    await page.goto(`${WEB}/calibration-review`, { waitUntil: 'networkidle' })
    await page.getByTestId('review-queue').waitFor()

    // 选择 OBS-2（通用种子里的待确认观测）
    await page.getByTestId('queue-obs-2').click()
    await page.waitForFunction(() => document.querySelectorAll('[data-testid^="candidate-row-"]').length > 0)
    await page.waitForTimeout(800)
    check('选中观测后同步按钮初始禁用（未选候选）', await page.getByTestId('review-sync').isDisabled())

    // id=11（TP-B02 / 2026-04-16，已确认）在当前范围第 1 页
    await page.getByTestId('candidate-row-11').waitFor({ state: 'visible', timeout: 10000 })
    await page.getByTestId('candidate-select-11').click()
    await page.waitForTimeout(200)
    check('选中候选后同步按钮可用', await page.getByTestId('review-sync').isEnabled())
    await page.getByTestId('review-sync').click()
    await page.getByTestId('review-message').waitFor({ timeout: 10000 })
    const msg = await page.textContent('[data-testid="review-message"]')
    check('复核台同步成功并提示两份清单一致', msg.includes('已同步') && msg.includes('#11'), msg)

    // 队列卡片与签审面板都显示关联
    await page.waitForTimeout(1500) // 等队列轮询刷新
    const card2 = await page.getByTestId('queue-obs-2').textContent()
    check('队列 OBS-2 卡片显示 #11 / TP-B02 / 2026-04-16',
      card2.includes('#11') && card2.includes('TP-B02') && card2.includes('2026-04-16'), card2.replace(/\s+/g, ' ').slice(0, 200))
    check('签审按钮可用', await page.getByTestId('queue-confirm-2').isEnabled())

    await page.getByTestId('queue-confirm-2').click()
    await page.getByTestId('review-sign-message').waitFor({ timeout: 10000 })
    const signMsg = await page.textContent('[data-testid="review-sign-message"]')
    check('复核台签审完成且回执含仪器/日期',
      signMsg.includes('签审完成') && signMsg.includes('TP-B02') && signMsg.includes('2026-04-16'), signMsg)

    const obs = await (await fetch(`${API}/api/observation/2`)).json()
    const r = obs['复核回执']?.slice(-1)[0]
    check('API 中 OBS-2 已确认且回执指向校准 #11',
      obs.status === '已确认' && r?.['校准记录ID'] === 11 && r?.['仪器编号'] === 'TP-B02' &&
      r?.['校准日期'] === '2026-04-16', JSON.stringify({ status: obs.status, r }))

    check('无页面错误', errors.length === 0, errors.join(' | '))
  } catch (e) {
    fail++
    console.error('💥', e)
    await page.screenshot({ path: '/workspace/verify/shots/98-review-error.png', fullPage: true }).catch(() => {})
  } finally {
    await browser.close()
  }
  console.log(`\n复核台专项: ${pass} passed, ${fail} failed`)
  process.exit(fail ? 1 : 0)
})()
