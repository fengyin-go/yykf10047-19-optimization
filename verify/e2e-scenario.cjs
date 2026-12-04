/* 端到端验收脚本：按任务叙述演练仪器校准历史筛选/分页/身份保持/撤回失效/重选/回执。
 * 运行：NODE_PATH=/tmp/pwrunner/node_modules node /workspace/verify/e2e-scenario.cjs
 * 依赖：后端 127.0.0.1:8000、前端 127.0.0.1:5173 已启动且数据库为全新种子。
 */
process.env.LD_LIBRARY_PATH =
  '/tmp/pwlibs/root/usr/lib/aarch64-linux-gnu:/tmp/pwlibs/root/lib/aarch64-linux-gnu'

const { chromium } = require('playwright')
const fs = require('fs')
const path = require('path')

const WEB = 'http://127.0.0.1:5173'
const API = 'http://127.0.0.1:8000'
const SHOT_DIR = '/workspace/verify/shots'
fs.mkdirSync(SHOT_DIR, { recursive: true })

let passed = 0
let failed = 0
const failures = []

function check(name, cond, detail = '') {
  if (cond) {
    passed += 1
    console.log(`  ✅ ${name}`)
  } else {
    failed += 1
    failures.push(`${name} ${detail}`)
    console.log(`  ❌ ${name} ${detail}`)
  }
}

async function api(method, urlPath, body) {
  const res = await fetch(`${API}${urlPath}`, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  })
  let json = null
  try {
    json = await res.json()
  } catch {
    /* no body */
  }
  return { status: res.status, json }
}

async function textOf(locator) {
  try {
    return (await locator.textContent()) ?? ''
  } catch {
    return ''
  }
}

async function waitTestId(page, testid, timeout = 10000) {
  const loc = page.getByTestId(testid).first()
  await loc.waitFor({ state: 'visible', timeout })
  return loc
}

async function shot(page, name) {
  await page.screenshot({ path: path.join(SHOT_DIR, `${name}.png`), fullPage: true }).catch(() => {})
}

;(async () => {
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] })
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } })
  const page = await context.newPage()
  const pageErrors = []
  page.on('pageerror', (err) => pageErrors.push(String(err)))
  page.on('console', (msg) => {
    if (msg.type() === 'error') pageErrors.push(`console.error: ${msg.text()}`)
  })

  try {
    // ------------------------------------------------------------ Phase 1
    console.log('\n[Phase 1] 同名两台仪器 + 名称检索 + 6 月 + 第二页正确校准期')
    await page.goto(`${WEB}/instrument`, { waitUntil: 'networkidle' })
    await waitTestId(page, 'page-info')

    await page.getByTestId('filter-仪器名称').fill('精密电子天平')
    await page.getByTestId('query').click()
    await page.waitForFunction(() => {
      const el = document.querySelector('[data-testid="page-info"]')
      return el && el.textContent.includes('共 14 条')
    })
    let info = await textOf(page.getByTestId('page-info'))
    check('名称检索命中 14 条同名校准', info.includes('共 14 条'), info)
    check('默认每页 10 条且共 2 页', info.includes('第 1 / 2 页'), info)
    check('第 1 页不含目标 id=16', (await page.getByTestId('row-16').count()) === 0)

    await page.getByTestId('page-next').click()
    await waitTestId(page, 'row-16')
    const row16 = page.getByTestId('row-16')
    const row16Text = await textOf(row16)
    check('第 2 页找到 TP-B02 的 6 月校准 id=16',
      row16Text.includes('TP-B02') && row16Text.includes('2026-06-12'), row16Text.replace(/\s+/g, ' ').slice(0, 200))
    const row15Text = await textOf(page.getByTestId('row-15'))
    check('第 2 页同时有同名 A 台 id=15 且身份编号不同',
      row15Text.includes('TP-A01') && row15Text.includes('2026-06-05'), row15Text.replace(/\s+/g, ' ').slice(0, 160))
    await shot(page, '01-instrument-page2-june-target')

    await page.getByTestId('month-chip-6').click()
    await page.waitForFunction(() => {
      const el = document.querySelector('[data-testid="page-info"]')
      return el && el.textContent.includes('共 2 条')
    })
    info = await textOf(page.getByTestId('page-info'))
    const june16 = await textOf(page.getByTestId('row-16'))
    check('切换到 6 月后只剩两台设备的 6 月记录（2 条）', info.includes('共 2 条'), info)
    check('6 月筛选中正确校准期仍是 TP-B02 / 2026-06-12',
      june16.includes('TP-B02') && june16.includes('2026-06-12'), june16.replace(/\s+/g, ' ').slice(0, 160))

    // 清除月份，回到名称检索结果（第 1 页）
    await page.getByTestId('filter-校准月份').fill('')
    await page.getByTestId('query').click()
    await page.waitForFunction(() => {
      const el = document.querySelector('[data-testid="page-info"]')
      return el && el.textContent.includes('共 14 条')
    })

    // ------------------------------------------------------------ Phase 2
    console.log('\n[Phase 2] 翻页前补 5 月记录 + 更正 5 月日期：选择不随 row 位漂移')
    await page.getByTestId('select-calibration-13').click()
    await waitTestId(page, 'instrument-selection-bar')
    let chosen = await textOf(page.getByTestId('chosen-cal-info'))
    check('已选 id=13（TP-B02 / 2026-05-21）',
      chosen.includes('#13') && chosen.includes('TP-B02') && chosen.includes('2026-05-21'), chosen)
    check('row-13 带 data-selected',
      (await page.getByTestId('row-13').getAttribute('data-selected')) === 'true')

    const created = await api('POST', '/api/instrument', {
      values: {
        仪器编号: 'TP-A01', 仪器名称: '精密电子天平', 校准日期: '2026-05-20',
        校准结果: '合格', 下次校准: '2027-05-20', 负责人: '验收脚本', 附注: '翻页前补录的 5 月记录',
      },
    })
    const newId = created.json?.entry?.id
    check('API 补录 5 月记录成功并拿到新 id', created.json?.ok === true && typeof newId === 'number', JSON.stringify(created.json))
    const corrected = await api('PATCH', '/api/instrument/12', { values: { 校准日期: '2026-05-06' } })
    check('API 更正 id=12 的 5 月日期并留痕',
      corrected.json?.ok === true && (corrected.json?.entry?.['更正记录']?.length ?? 0) >= 1, JSON.stringify(corrected.json?.message))

    // 重新查询让页序变化生效
    await page.getByTestId('query').click()
    await page.waitForTimeout(1200)
    chosen = await textOf(page.getByTestId('chosen-cal-info'))
    check('补行/更正后选择仍指向原记录 #13（未换成新补行 #' + newId + '）',
      chosen.includes('#13') && !chosen.includes(`#${newId}`), chosen)
    check('新补行 #' + newId + ' 出现在第 1 页且未被选中',
      (await page.getByTestId(`row-${newId}`).count()) === 1 &&
      (await page.getByTestId(`row-${newId}`).getAttribute('data-selected')) !== 'true')

    await page.getByTestId('page-next').click()
    await waitTestId(page, 'row-13')
    check('翻到第 2 页后原选记录 row-13 仍标记选中',
      (await page.getByTestId('row-13').getAttribute('data-selected')) === 'true')
    chosen = await textOf(page.getByTestId('chosen-cal-info'))
    check('第 2 页期间选择条仍为 #13 / TP-B02', chosen.includes('#13') && chosen.includes('TP-B02'), chosen)
    await shot(page, '02-selection-identity-stable')
    await page.getByTestId('page-prev').click()
    await page.waitForTimeout(500)

    // ------------------------------------------------------------ Phase 3
    console.log('\n[Phase 3] 观测页选择正确校准并同步')
    await page.goto(`${WEB}/observation`, { waitUntil: 'networkidle' })
    await waitTestId(page, 'obs-link-4')
    const link4Before = await textOf(page.getByTestId('obs-link-4'))
    check('OBS-4 初始未关联校准', link4Before.includes('尚未关联校准依据'), link4Before.replace(/\s+/g, ' ').slice(0, 120))

    await page.getByTestId('pick-calibration-4').click()
    await waitTestId(page, 'calibration-picker')
    await page.waitForFunction(() => document.querySelectorAll('[data-testid^="candidate-row-"]').length > 0)
    await page.waitForTimeout(800)
    check('按 OBS-4 仪器编号 TP-B02 收敛时能看到 id=16',
      (await page.getByTestId('candidate-row-16').count()) === 1)
    check('编号收敛后不出现同名 A 台 id=15',
      (await page.getByTestId('candidate-row-15').count()) === 0)

    // 在选择器内改用名称检索两台同名设备（清掉编号与日期上限，恢复完整名称范围）
    await page.getByTestId('picker-filter-仪器编号').fill('')
    await page.getByTestId('picker-filter-校准日期-to').fill('')
    await page.getByTestId('picker-filter-仪器名称').fill('精密电子天平')
    await page.getByTestId('picker-query').click()
    await page.waitForFunction(() => {
      const el = document.querySelector('[data-testid="picker-page-info"]')
      return el && el.textContent.includes('共 15 条')
    }, null, { timeout: 15000 })
    check('选择器名称检索共 15 条（含补录）',
      (await textOf(page.getByTestId('picker-page-info'))).includes('共 15 条'))
    check('选择器第 1 页不含目标 id=16（在第 2 页）',
      (await page.getByTestId('candidate-row-16').count()) === 0)
    await page.getByTestId('picker-page-next').click()
    await waitTestId(page, 'candidate-row-16')
    await page.getByTestId('candidate-select-16').click()
    await waitTestId(page, 'picked-summary')
    let picked = await textOf(page.getByTestId('picked-summary'))
    check('选择器选中 #16 / TP-B02 / 2026-06-12',
      picked.includes('#16') && picked.includes('TP-B02') && picked.includes('2026-06-12'),
      picked.replace(/\s+/g, ' ').slice(0, 200))
    await shot(page, '03-picker-select-june')

    await page.getByTestId('confirm-link').click()
    await page.locator('[data-testid="calibration-picker"]').waitFor({ state: 'hidden', timeout: 10000 })
    await waitTestId(page, 'obs-link-ref-4')
    const ref4 = await textOf(page.getByTestId('obs-link-ref-4'))
    check('同步后观测清单显示校准 #16 / TP-B02 / 2026-06-12',
      ref4.includes('#16') && ref4.includes('TP-B02') && ref4.includes('2026-06-12'), ref4)
    const confirmBtn = page.getByTestId('action-4-记录确认')
    check('有效关联后「记录确认」按钮可用', await confirmBtn.isEnabled())

    // ------------------------------------------------------------ Phase 4
    console.log('\n[Phase 4] 另一窗口撤回所选校准：观测页提示已变化且不替代')
    const page2 = await context.newPage()
    await page2.goto(`${WEB}/instrument`, { waitUntil: 'networkidle' })
    await page2.getByTestId('filter-仪器名称').fill('精密电子天平')
    await page2.getByTestId('query').click()
    await page2.waitForFunction(() => {
      const el = document.querySelector('[data-testid="page-info"]')
      return el && el.textContent.includes('共 15 条')
    })
    await page2.getByTestId('page-next').click()
    await page2.getByTestId('row-16').waitFor({ state: 'visible', timeout: 10000 })
    await page2.getByTestId('action-16-撤回记录').click()
    await page2.getByTestId('row-16').waitFor({
      state: 'attached', timeout: 10000,
    })
    await page2.waitForFunction(() => {
      const row = document.querySelector('[data-testid="row-16"]')
      return row && row.getAttribute('data-status') === '已撤回'
    })
    await page2.close()
    console.log('  … 另一窗口已通过 UI 撤回校准 #16')

    await waitTestId(page, 'link-stale-4', 12000)
    const stale = await textOf(page.getByTestId('link-stale-4'))
    check('观测页提示该条已变化/撤回', stale.includes('撤回') || stale.includes('变化'), stale.replace(/\s+/g, ' ').slice(0, 220))
    check('失效提示声明不会改用同名另一台仪器', stale.includes('同名'), stale)
    const ref4After = await textOf(page.getByTestId('obs-link-ref-4'))
    check('关联仍指向原记录 #16 / TP-B02，未被换成 A 台 #15',
      ref4After.includes('#16') && ref4After.includes('TP-B02') && !ref4After.includes('TP-A01'), ref4After)
    check('撤回后签审按钮被禁用', !(await page.getByTestId('action-4-记录确认').isEnabled()))
    await shot(page, '04-stale-withdrawn')

    // ------------------------------------------------------------ Phase 5
    console.log('\n[Phase 5] 按原范围重选有效记录并签审，回执核对仪器与日期')
    await page.getByTestId('reselect-4').click()
    await waitTestId(page, 'calibration-picker')
    await waitTestId(page, 'picked-summary')
    await page.waitForTimeout(1000)
    picked = await textOf(page.getByTestId('picked-summary'))
    check('重开选择器恢复原选择 #16 并标出已撤回失效',
      picked.includes('#16') && picked.includes('已撤回'), picked.replace(/\s+/g, ' ').slice(0, 160))
    // 原范围（同名 + 日期止 2026-06-15）下，有效 B 台 5 月记录 id=13 在第 2 页
    await page.getByTestId('picker-page-next').click()
    await waitTestId(page, 'candidate-row-13')
    await page.getByTestId('candidate-select-13').click()
    await page.waitForTimeout(300)
    picked = await textOf(page.getByTestId('picked-summary'))
    check('重选有效记录 #13 / TP-B02 / 2026-05-21',
      picked.includes('#13') && picked.includes('TP-B02') && picked.includes('2026-05-21') && !picked.includes('已撤回，不能'),
      picked.replace(/\s+/g, ' ').slice(0, 200))
    await page.getByTestId('confirm-link').click()
    await page.locator('[data-testid="calibration-picker"]').waitFor({ state: 'hidden', timeout: 10000 })
    await waitTestId(page, 'obs-link-ref-4')
    const ref4New = await textOf(page.getByTestId('obs-link-ref-4'))
    check('观测清单更新为 #13 / TP-B02 / 2026-05-21',
      ref4New.includes('#13') && ref4New.includes('TP-B02') && ref4New.includes('2026-05-21'), ref4New)
    check('失效告警消失', (await page.getByTestId('link-stale-4').count()) === 0)
    check('重新关联后签审按钮可用', await page.getByTestId('action-4-记录确认').isEnabled())

    await page.getByTestId('action-4-记录确认').click()
    await waitTestId(page, 'receipt-4', 10000)
    const receipt4 = await textOf(page.getByTestId('receipt-4'))
    check('页面回执可核对采用的仪器编号/名称/日期',
      receipt4.includes('TP-B02') && receipt4.includes('精密电子天平') && receipt4.includes('2026-05-21') && receipt4.includes('RCPT-OBS-4'),
      receipt4.replace(/\s+/g, ' ').slice(0, 240))
    await page.waitForFunction(() => document.querySelector('[data-testid="row-4"]')?.getAttribute('data-status') === '已确认', null, { timeout: 10000 })
    const obs4Api = await api('GET', '/api/observation/4')
    const lastReceipt = obs4Api.json?.['复核回执']?.slice(-1)[0]
    check('API 历史回执记录校准记录 id=13 与仪器/日期',
      lastReceipt?.['校准记录ID'] === 13 && lastReceipt?.['仪器编号'] === 'TP-B02' &&
      lastReceipt?.['仪器名称'] === '精密电子天平' && lastReceipt?.['校准日期'] === '2026-05-21',
      JSON.stringify(lastReceipt))
    await shot(page, '05-receipt-confirmed')

    // ------------------------------------------------------------ Phase 6
    console.log('\n[Phase 6] 历史回执兼容 + 仪器页同步路径 + 复核台')
    const receipt6 = await textOf(page.getByTestId('receipt-6'))
    check('历史已复核 OBS-6 回执仍可核对 TP-B02 / 2026-04-16',
      receipt6.includes('TP-B02') && receipt6.includes('2026-04-16') && receipt6.includes('RCPT-OBS-6'),
      receipt6.replace(/\s+/g, ' ').slice(0, 200))

    await page.getByTestId('pick-calibration-5').click()
    await waitTestId(page, 'calibration-picker')
    await page.waitForFunction(() => document.querySelectorAll('[data-testid^="candidate-row-"]').length > 0)
    await page.waitForTimeout(800)
    check('OBS-5（TP-A01/5月）选择器只收敛 A 台候选（含 id=10，不含 B 台 id=13）',
      (await page.getByTestId('candidate-row-10').count()) === 1 &&
      (await page.getByTestId('candidate-row-13').count()) === 0)
    await page.getByTestId('cancel-picker').click()
    await page.locator('[data-testid="calibration-picker"]').waitFor({ state: 'hidden', timeout: 5000 })

    // 仪器页选择条 -> 同步到 OBS-5
    await page.goto(`${WEB}/instrument`, { waitUntil: 'networkidle' })
    await page.getByTestId('filter-仪器名称').fill('精密电子天平')
    await page.getByTestId('query').click()
    await page.waitForFunction(() => {
      const el = document.querySelector('[data-testid="page-info"]')
      return el && el.textContent.includes('共 15 条')
    })
    await page.getByTestId('select-calibration-12').click()
    await waitTestId(page, 'instrument-selection-bar')
    await page.getByTestId('target-observation').selectOption('5')
    await page.getByTestId('sync-link').click()
    await waitTestId(page, 'sync-message')
    const syncMsg = await textOf(page.getByTestId('sync-message'))
    check('仪器页选择 #12 并同步到观测 #5 成功', syncMsg.includes('已同步') && syncMsg.includes('#12'), syncMsg)
    await page.goto(`${WEB}/observation`, { waitUntil: 'networkidle' })
    await waitTestId(page, 'obs-link-5')
    const ref5 = await textOf(page.getByTestId('obs-link-ref-5'))
    check('观测清单 OBS-5 与仪器筛选选择对得上（#12 / TP-A01 / 2026-05-06）',
      ref5.includes('#12') && ref5.includes('TP-A01') && ref5.includes('2026-05-06'), ref5)

    // 复核台路由冒烟
    await page.goto(`${WEB}/calibration-review`, { waitUntil: 'networkidle' })
    await waitTestId(page, 'review-queue')
    const queueCount = await page.getByTestId(/^queue-obs-\d+$/).count()
    check('校准复核台列出全部 6 条观测待复核/历史清单', queueCount === 6, `count=${queueCount}`)
    check('复核台左侧校准浏览器可用', (await page.getByTestId('review-browser-root').count()) === 1)
    check('未选候选时同步按钮禁用', await page.getByTestId('review-sync').isDisabled())
    await shot(page, '06-review-workbench')

    // ------------------------------------------------------------ 控制台错误
    const realErrors = pageErrors.filter((e) => !e.includes('favicon'))
    check('浏览器无未捕获页面错误/控制台错误', realErrors.length === 0, realErrors.slice(0, 3).join(' | '))
  } catch (error) {
    failed += 1
    failures.push(`脚本异常: ${error.stack || error.message}`)
    console.error('\n💥 脚本异常:', error)
    await shot(page, '99-error').catch(() => {})
  } finally {
    await browser.close()
  }

  console.log(`\n================ 结果: ${passed} passed, ${failed} failed ================`)
  if (failures.length) {
    console.log('失败项:')
    for (const f of failures) console.log(` - ${f}`)
    process.exit(1)
  }
})()
