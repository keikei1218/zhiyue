/**
 * S3-7 阶段三真实浏览器验收（Playwright + 本机 Chrome，headless）。
 *
 * 覆盖：学院管理员全流程（列表/详情/新增/编辑/启停/开放时间/维护窗口/特殊条件/刷新持久化）、
 *      场地管理员权限、学生拒绝访问。
 * 产出：docs/acceptance/screenshots/*.png 与控制台 PASS/FAIL 记录。
 */
const fs = require('fs');
const path = require('path');
// Playwright 模块路径：默认从常规依赖解析，可用 PLAYWRIGHT_MODULE 指向 npx 缓存目录。
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const BASE = process.env.ADMIN_WEB_BASE || 'http://localhost:5173';
const OUT = path.join(__dirname, 'screenshots');
fs.mkdirSync(OUT, { recursive: true });

// dev 账号口令读取自 backend/.seed_credentials.txt（不入版本库），脚本内不硬编码口令。
function seedCreds() {
  const file = path.join(__dirname, '..', '..', 'backend', '.seed_credentials.txt');
  if (!fs.existsSync(file)) {
    console.error(`缺少 seed 凭据文件：${file}；请先运行 seed 脚本生成 dev 账号。`);
    process.exit(1);
  }
  const map = {};
  for (const line of fs.readFileSync(file, 'utf8').split(/\r?\n/)) {
    const i = line.indexOf('=');
    if (i > 0) map[line.slice(0, i).trim()] = line.slice(i + 1).trim();
  }
  return map;
}

const seed = seedCreds();
const CRED = {
  college: { u: 'DEVADMINA', p: seed.college_admin_a },
  venue: { u: 'DEVVENUEA', p: seed.venue_admin_a },
  student: { u: 'DEV2024001', p: seed.student_a },
};

const results = [];
function rec(name, ok, note = '') {
  results.push({ name, ok, note });
  console.log(`${ok ? 'PASS' : 'FAIL'} | ${name}${note ? ' | ' + note : ''}`);
}

let shotIdx = 0;
async function shot(page, name, fullPage = false) {
  shotIdx += 1;
  const file = path.join(OUT, `${String(shotIdx).padStart(2, '0')}_${name}.png`);
  await page.screenshot({ path: file, fullPage });
  return file;
}

const listRows = (page) => page.locator('.venue-page > .el-table .el-table__row');
const rowOf = (page, name) => listRows(page).filter({ hasText: name }).first();
const visibleDialog = (page, text) =>
  page.locator('.el-dialog:visible').filter({ hasText: text }).last();

async function login(page, who) {
  await page.goto(`${BASE}/login`, { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('input[placeholder="请输入账号"]');
  await page.fill('input[placeholder="请输入账号"]', CRED[who].u);
  await page.fill('input[placeholder="请输入密码"]', CRED[who].p);
  await page.click('button.login-btn');
  await page.waitForURL(/\/home$/, { timeout: 20000 });
  await page.waitForTimeout(600);
}

async function pickTimeInSlot(page, dialog, slotIdx, which, value) {
  // Element Plus 的 el-time-select 把 placeholder 渲染为 span，需点 .el-select 根节点。
  const slot = dialog.locator('.hours-slot').nth(slotIdx);
  await slot.locator('.el-select').nth(which).click();
  // DOM 中每个 time-select 各有一个下拉，必须限定在可见 popper 内，否则会命中隐藏项。
  const opt = page.locator('.el-popper:visible .el-select-dropdown__item')
    .filter({ hasText: new RegExp(`^${value}$`) }).first();
  await opt.waitFor({ state: 'visible', timeout: 8000 });
  await opt.click();
  await page.waitForTimeout(250);
}

async function main() {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1500, height: 950 }, locale: 'zh-CN' });
  const page = await ctx.newPage();
  const httpBad = [];
  const consoleErr = [];
  page.on('response', (r) => {
    if (r.status() >= 400) httpBad.push(`${r.status()} ${r.request().method()} ${r.url()}`);
  });
  page.on('console', (m) => {
    if (m.type() === 'error') consoleErr.push(m.text().slice(0, 200));
  });

  // ============ 一、学院管理员 ============
  await login(page, 'college');
  await page.goto(`${BASE}/venues`, { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('.venue-page .el-table__row', { timeout: 20000 });
  await page.waitForTimeout(800);
  rec('学院管理员登录并进入场地管理', page.url().includes('/venues'), page.url());

  const nRows = await listRows(page).count();
  rec('场地列表加载真实数据', nRows >= 2, `rows=${nRows}`);
  const hasHoursCol = await page.locator('.venue-page .el-table th').filter({ hasText: '开放时间' }).count();
  rec('列表存在「开放时间」列', hasHoursCol === 1, `count=${hasHoursCol}`);
  const emptyHours = await page.locator('.venue-page .hours-none').count();
  rec('未配置开放时间显示「未设置」', emptyHours >= 1, `count=${emptyHours}`);
  const createBtn = page.getByRole('button', { name: '新增场地' });
  rec('学院管理员可见「新增场地」', await createBtn.isVisible());
  await shot(page, 'college_venue_list', true);

  // ---- 详情 ----
  await rowOf(page, 'S37UI-维护演示场地').getByRole('button', { name: '详情' }).click();
  let dlg = await visibleDialog(page, '场地详情');
  await dlg.waitFor({ state: 'visible' });
  await page.waitForTimeout(1200);
  const detailText = await dlg.innerText();
  rec('详情展示基础信息与学院', detailText.includes('所属学院') && detailText.includes('DEV学院A'));
  rec('详情展示开放时间分区', detailText.includes('周期开放时间'));
  rec('详情展示维护窗口分区', detailText.includes('维护窗口'));
  rec('详情展示特殊预约条件分区', detailText.includes('特殊预约条件'));
  await shot(page, 'college_venue_detail');
  await dlg.getByRole('button', { name: '关闭' }).click();
  await page.waitForTimeout(500);

  // ---- 新增 ----
  await createBtn.click();
  dlg = await visibleDialog(page, '新增场地');
  await dlg.waitFor({ state: 'visible' });
  await dlg.locator('input[placeholder="请输入场地名称"]').fill('S37UI-验收场地');
  await dlg.locator('input[placeholder="请输入位置（可选）"]').fill('验收楼301');
  await dlg.locator('.el-input-number input').fill('25');
  await dlg.locator('textarea[placeholder="请输入描述（可选）"]').fill('浏览器验证券创建');
  await shot(page, 'college_venue_create_form');
  await dlg.getByRole('button', { name: '保存' }).click();
  await page.waitForTimeout(1800);
  const created = await rowOf(page, 'S37UI-验收场地').count();
  rec('新增场地成功并出现在列表', created === 1, `matched=${created}`);
  await shot(page, 'college_venue_created', true);

  // ---- 编辑 ----
  await rowOf(page, 'S37UI-验收场地').getByRole('button', { name: '编辑' }).click();
  dlg = await visibleDialog(page, '编辑场地');
  await dlg.waitFor({ state: 'visible' });
  await page.waitForTimeout(600);
  await dlg.locator('input[placeholder="请输入场地名称"]').fill('S37UI-验收场地(改)');
  await dlg.locator('.el-input-number input').fill('35');
  await dlg.getByRole('button', { name: '保存' }).click();
  await page.waitForTimeout(1800);
  rec('编辑场地成功（名称+容量）', (await rowOf(page, 'S37UI-验收场地(改)').count()) === 1,
    `capacity=${await rowOf(page, 'S37UI-验收场地(改)').locator('td').nth(4).innerText().catch(() => '?')}`);
  await shot(page, 'college_venue_edited', true);

  // ---- 启停用（含确认框） ----
  await rowOf(page, 'S37UI-验收场地(改)').getByRole('button', { name: '停用' }).click();
  const box = page.locator('.el-message-box:visible');
  await box.waitFor({ state: 'visible', timeout: 8000 });
  rec('停用前有确认提示', await box.isVisible(), (await box.innerText()).split('\n')[0]);
  await shot(page, 'college_venue_disable_confirm');
  await box.locator('button.el-button--primary').click();
  await page.waitForTimeout(1800);
  const rowText = await rowOf(page, 'S37UI-验收场地(改)').innerText();
  rec('停用后状态显示为「停用」', rowText.includes('停用'), rowText.replace(/\s+/g, ' ').slice(0, 80));
  await shot(page, 'college_venue_disabled', true);
  await rowOf(page, 'S37UI-验收场地(改)').getByRole('button', { name: '启用' }).click();
  await page.locator('.el-message-box:visible button.el-button--primary').click();
  await page.waitForTimeout(1500);
  rec('重新启用成功', (await rowOf(page, 'S37UI-验收场地(改)').innerText()).includes('启用'));

  // ---- 开放时间（每天通用，多时段） ----
  await rowOf(page, 'S37UI-验收场地(改)').getByRole('button', { name: '开放时间' }).click();
  dlg = await visibleDialog(page, '开放时间设置');
  await dlg.waitFor({ state: 'visible' });
  await page.waitForTimeout(800);
  const hTitle = await dlg.locator('.el-dialog__title').innerText();
  rec('开放时间对话框标题含场地名（venueId 未丢失）', hTitle.includes('S37UI-验收场地(改)'), hTitle);
  await dlg.locator('.el-radio-button', { hasText: '每天通用' }).click();
  await page.waitForTimeout(400);
  await dlg.getByRole('button', { name: '添加时段' }).first().click();
  await page.waitForTimeout(300);
  await pickTimeInSlot(page, dlg, 0, 0, '08:00');
  await pickTimeInSlot(page, dlg, 0, 1, '12:00');
  await dlg.getByRole('button', { name: '添加时段' }).first().click();
  await page.waitForTimeout(300);
  await pickTimeInSlot(page, dlg, 1, 0, '14:00');
  await pickTimeInSlot(page, dlg, 1, 1, '22:00');
  await shot(page, 'college_hours_edit');
  await dlg.getByRole('button', { name: '保存' }).click();
  await page.waitForTimeout(2000);
  const hoursCell = await rowOf(page, 'S37UI-验收场地(改)').locator('td').nth(5).innerText();
  rec('开放时间保存后列表摘要更新', /08:00/.test(hoursCell) && /22:00/.test(hoursCell), hoursCell.replace(/\s+/g, ' '));
  await shot(page, 'college_hours_saved', true);

  // ---- 维护窗口（在含冲突预约的演示场地上） ----
  await rowOf(page, 'S37UI-维护演示场地').getByRole('button', { name: '维护窗口' }).click();
  dlg = await visibleDialog(page, '维护窗口 -');
  await dlg.waitFor({ state: 'visible' });
  await page.waitForTimeout(800);
  const mTitle = await dlg.locator('.el-dialog__title').innerText();
  rec('维护窗口对话框标题含场地名', mTitle.includes('S37UI-维护演示场地'), mTitle);
  const st = dlg.locator('input[placeholder="选择维护开始时间"]');
  await st.click();
  await st.fill('2026-12-28 14:00:00');
  await st.press('Enter');
  const en = dlg.locator('input[placeholder="选择维护结束时间"]');
  await en.click();
  await en.fill('2026-12-28 16:00:00');
  await en.press('Enter');
  await dlg.locator('textarea[placeholder="请输入维护原因（可选）"]').fill('浏览器验收-设备检修');
  await page.waitForTimeout(400);
  await dlg.getByRole('button', { name: '创建维护窗口' }).click();
  await page.waitForTimeout(2200);
  const mText = await dlg.innerText();
  rec('维护窗口创建成功并提示影响数量', /有 1 条预约/.test(mText), mText.match(/有 \d+ 条预约[^\n]*/)?.[0] || '未匹配');
  rec('受影响预约列表展示预约编号', mText.includes('S37UI-BK1'));
  rec('页面提示不自动取消/修改预约', mText.includes('创建不会自动取消或修改已有预约'));
  await shot(page, 'college_maintenance_affected');
  await dlg.getByRole('button', { name: '关闭' }).click();
  await page.waitForTimeout(600);

  // ---- 特殊预约条件（四类） ----
  await rowOf(page, 'S37UI-维护演示场地').getByRole('button', { name: '特殊条件' }).click();
  dlg = await visibleDialog(page, '特殊预约条件 -');
  await dlg.waitFor({ state: 'visible' });
  await page.waitForTimeout(900);
  const sTitle = await dlg.locator('.el-dialog__title').innerText();
  rec('特殊条件对话框标题含场地名', sTitle.includes('S37UI-维护演示场地'), sTitle);
  const cards = dlg.locator('.special-rule-card');
  await cards.nth(0).locator('.el-switch').click();
  await page.waitForTimeout(300);
  await cards.nth(0).locator('.el-input-number input').fill('30');
  await cards.nth(0).locator('.el-input-number input').press('Tab');
  await cards.nth(1).locator('.el-switch').click();
  await page.waitForTimeout(300);
  await cards.nth(1).locator('.el-checkbox', { hasText: '学术讲座' }).click();
  await cards.nth(2).locator('.el-switch').click();
  await cards.nth(3).locator('.el-switch').click();
  await page.waitForTimeout(300);
  await cards.nth(3).locator('.el-checkbox', { hasText: '专业音响' }).click();
  await shot(page, 'college_special_rules_edit');
  await dlg.getByRole('button', { name: '保存' }).click();
  await page.waitForTimeout(2200);
  rec('四类特殊预约条件保存成功', !(await visibleDialog(page, '特殊预约条件 -').isVisible().catch(() => false)),
    'dialog closed');

  // ---- 刷新页面验证持久化 ----
  await page.reload({ waitUntil: 'domcontentloaded' });
  await page.waitForSelector('.venue-page .el-table__row', { timeout: 20000 });
  await page.waitForTimeout(1200);
  await rowOf(page, 'S37UI-维护演示场地').getByRole('button', { name: '详情' }).click();
  dlg = await visibleDialog(page, '场地详情');
  await dlg.waitFor({ state: 'visible' });
  await page.waitForTimeout(1500);
  const after = await dlg.innerText();
  rec('刷新后详情仍显示维护窗口', after.includes('浏览器验收-设备检修'));
  rec('刷新后详情仍显示四类规则摘要', after.includes('人数阈值') && after.includes('校外人员'));
  await shot(page, 'college_detail_after_reload');
  await dlg.getByRole('button', { name: '关闭' }).click();

  // ============ 二、场地管理员 ============
  await page.evaluate(() => localStorage.clear());
  await login(page, 'venue');
  await page.goto(`${BASE}/venues`, { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('.venue-page .el-table__row', { timeout: 20000 });
  await page.waitForTimeout(1000);
  const vaRows = await listRows(page).count();
  const vaNames = await listRows(page).allInnerTexts();
  rec('场地管理员仅可见授权场地', vaRows === 1 && vaNames[0].includes('DEV场地A'), `rows=${vaRows}`);
  rec('场地管理员不可见「新增场地」', (await page.getByRole('button', { name: '新增场地' }).count()) === 0);
  rec('场地管理员不可见启停用按钮',
    (await page.locator('.venue-page .el-table__row').getByRole('button', { name: '停用' }).count()) === 0);
  rec('场地管理员不可见「特殊条件」按钮',
    (await page.locator('.venue-page .el-table__row').getByRole('button', { name: '特殊条件' }).count()) === 0);
  rec('场地管理员可见编辑/开放时间/维护窗口',
    (await rowOf(page, 'DEV场地A').getByRole('button', { name: '编辑' }).count()) === 1 &&
    (await rowOf(page, 'DEV场地A').getByRole('button', { name: '维护窗口' }).count()) === 1);
  await shot(page, 'venue_admin_list', true);
  await rowOf(page, 'DEV场地A').getByRole('button', { name: '详情' }).click();
  dlg = await visibleDialog(page, '场地详情');
  await page.waitForTimeout(1500);
  const vd = await dlg.innerText();
  rec('场地管理员详情中特殊条件区显示无权限（非「未配置」）',
    vd.includes('无查看权限') || vd.includes('无权限'), vd.match(/[^\n]*权限[^\n]*/)?.[0] || '未匹配');
  await shot(page, 'venue_admin_detail_no_permission');
  await dlg.getByRole('button', { name: '关闭' }).click();

  // ============ 三、学生 ============
  await page.evaluate(() => localStorage.clear());
  await login(page, 'student');
  await page.goto(`${BASE}/venues`, { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(1500);
  const forbidden = await page.locator('.forbidden').count();
  rec('学生访问场地管理被路由拦截到 403', forbidden === 1 && page.url().includes('/403'), page.url());
  await shot(page, 'student_403');

  const apiStatus = await page.evaluate(async () => {
    const t = localStorage.getItem('zhiyue_token');
    const calls = [
      ['GET', '/api/admin/venues'],
      ['POST', '/api/admin/venues'],
      ['GET', '/api/admin/venues/1/hours'],
      ['GET', '/api/admin/venues/1/special-rules'],
    ];
    const out = [];
    for (const [m, u] of calls) {
      const r = await fetch('http://localhost:8000' + u, {
        method: m,
        headers: { Authorization: 'Bearer ' + t, 'Content-Type': 'application/json' },
        body: m === 'POST' ? JSON.stringify({ name: 'x' }) : undefined,
      });
      out.push(`${m} ${u} -> ${r.status}`);
    }
    return out;
  });
  rec('学生直接调用管理 API 被后端拒绝（403）', apiStatus.every((x) => x.endsWith('403')), apiStatus.join(' ; '));

  // ============ 汇总 ============
  const unexpected = httpBad.filter((x) => !x.includes('403') && !x.includes('/api/auth/me'));
  rec('浏览器运行期无非预期 4xx/5xx', unexpected.length === 0, unexpected.slice(0, 5).join(' ; '));
  results.push({ name: '__http', ok: unexpected.length === 0, note: httpBad.slice(0, 10).join(' ; ') });
  // 过滤预期内的 403（学生越权探测）与静态资源 404（favicon）。
  const consoleErrReal = consoleErr.filter(
    (t) => !/Failed to load resource: the server responded with a status of (403|404)/.test(t),
  );
  results.push({ name: '__console', ok: consoleErrReal.length === 0, note: consoleErrReal.slice(0, 5).join(' ; ') });

  await browser.close();
  const fails = results.filter((r) => !r.ok);
  console.log(`\n=== 浏览器验收: ${results.length - fails.length}/${results.length} PASS ===`);
  fails.forEach((f) => console.log('FAIL ->', f.name, '|', f.note));
  fs.writeFileSync('C:/Users/keikei/WorkBuddy/2026-12-06-16-35-36/browser_results.json',
    JSON.stringify(results, null, 1), 'utf8');
  process.exit(fails.length ? 1 : 0);
}

main().catch(async (e) => {
  console.log('ERROR:', e.message);
  process.exit(2);
});
