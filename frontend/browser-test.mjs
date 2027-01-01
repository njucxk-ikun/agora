// Run against the disposable server created by tests/browser.py.
import { chromium } from "playwright";
import assert from "node:assert/strict";
const browser = await chromium.launch({ channel: "msedge", headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 925 } });
const errors = [];
page.on("pageerror", (err) => errors.push(String(err)));
page.setDefaultTimeout(7500);
try {
  const button = (name) => page.getByRole("button", { name, exact: true });
  await page.goto("http://127.0.0.1:8767/");
  await page.getByRole("heading", { name: "研究后台" }).waitFor();
  // Seeded backend activity is not an authenticated MCP request.
  await page.getByText("MCP 等待首次调用", { exact: true }).waitFor();
  await page.getByText("主控按需读取", { exact: true }).waitFor();
  await page.getByRole("button", { name: "授权只读目录" }).waitFor();
  const root = process.env.AGORA_TEST_ROOT;
  await page.getByLabel("研究目录路径").fill(root);
  await button("授权只读目录").click();
  await page.getByText(root, { exact: true }).waitFor();
  await page.locator(".dash summary").filter({ hasText: "项目简介" }).click();
  await page.getByLabel("项目简介").fill("管理学研究背景");
  await button("保存简介").click();
  await page.locator(".dash summary").filter({ hasText: "已保存" }).waitFor();
  await page.locator(".dash summary").filter({ hasText: "联网服务" }).click();
  await page.getByLabel("搜索额度上限").fill("1");
  await button("设置额度").click();
  await page.getByText(/Kimi 剩余 1 次/).waitFor();
  page.once("dialog", (d) => d.accept());
  await button("撤销目录").click();
  await page.getByText(root, { exact: true }).waitFor({ state: "hidden" });
  await page.reload();
  await page.getByRole("button", { name: "授权只读目录" }).waitFor();
  await page
    .locator(".missionList")
    .getByText(/^Synthetic mission UI verification task/)
    .waitFor();
  await page
    .locator(".missionDetail")
    .getByText(/A second cause is plausible/)
    .waitFor();
  await page
    .locator(".missionDetail")
    .getByText(/identify alternative cause · 通过/)
    .waitFor();
  await page.getByText(/^report\.md · \d+ bytes$/).waitFor();
  const goal = page.getByRole("region", { name: "完整任务主题" });
  const fullGoal = await goal.textContent();
  assert(fullGoal.includes("LongUnbrokenTitle"));
  for (const width of [1920, 1440, 1280, 1024, 821, 820, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 925 });
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      `Long mission goal overflows page at ${width}px`,
    );
    const geometry = await goal.evaluate((element) => {
      const card = element.closest(".missionDetail").getBoundingClientRect();
      const box = element.getBoundingClientRect();
      return {
        fits: box.left >= card.left && box.right <= card.right,
        wraps: element.scrollWidth <= element.clientWidth + 1,
        scrolls: element.scrollHeight > element.clientHeight,
      };
    });
    assert.deepEqual(geometry, { fits: true, wraps: true, scrolls: true });
    const choice = page.locator(".missionChoice b").first();
    assert(
      await choice.evaluate(
        (element) =>
          element.getBoundingClientRect().height <=
          parseFloat(getComputedStyle(element).lineHeight) * 3 + 1,
      ),
    );
    assert.equal(
      await page.locator(".missionChoice").first().getAttribute("title"),
      fullGoal,
    );
    const packageGoal = page.locator(".missionPackageGoal");
    assert(
      await packageGoal.evaluate(
        (element) => element.scrollHeight > element.clientHeight,
      ),
    );
    assert(
      await packageGoal.evaluate(
        (element) =>
          element.getBoundingClientRect().height <=
          parseFloat(getComputedStyle(element).lineHeight) * 6 + 1,
      ),
    );
  }
  await goal.focus();
  await page.keyboard.press("End");
  await page.waitForFunction(
    () => document.querySelector(".missionGoal").scrollTop > 0,
  );
  await page.setViewportSize({ width: 1440, height: 925 });
  await page.screenshot({ path: ".work/dashboard.png" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: ".work/dashboard-mobile.png" });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await page.setViewportSize({ width: 1280, height: 800 });
  // Keep the user's clipboard untouched and exercise both handoff paths.
  await page.evaluate(() => {
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: {
        writeText: async (text) => {
          window.reviewText = text;
        },
      },
    });
  });
  const review = button("复制验收请求");
  await review.click();
  await page.getByText(/已复制，请粘贴到 Codex/).waitFor();
  const request = await page.evaluate(() => window.reviewText);
  assert.match(
    request,
    /项目 [a-f0-9]{16} 的任务 [a-f0-9]{16}（工作包 [a-f0-9]{16}）/,
  );
  await page.evaluate(() => {
    navigator.clipboard.writeText = async () => {
      throw Error("clipboard disabled");
    };
  });
  await review.click();
  assert.equal(
    await page.getByLabel("请手动复制到 Codex 对话中验收").inputValue(),
    request,
  );
  assert.equal(await button("Codex 验收").count(), 0);
  await button("要求返工").click();
  const revision = button("提交返工要求");
  assert(await revision.isDisabled());
  await page.getByLabel("返工要求", { exact: true }).fill("请补充年份");
  page.once("dialog", (d) => d.dismiss());
  await revision.click();
  assert.equal(
    await page.getByLabel("返工要求", { exact: true }).inputValue(),
    "请补充年份",
  );
  const control = async (submit, action, feedback) => {
    const response = page.waitForResponse((r) =>
      r.url().endsWith("/api/missions/control"),
    );
    page.once("dialog", (d) => d.accept());
    await submit.click();
    const res = await response;
    assert.equal(res.status(), 200);
    const data = res.request().postDataJSON();
    assert.equal(data.action, action);
    assert.equal(data.feedback, feedback);
    assert.equal(data.acknowledge_extra_cost, true);
    assert(data.request_id && data.run_id && request.includes(data.run_id));
    return data.request_id;
  };
  const revisionId = await control(revision, "revise", "请补充年份");
  await page
    .locator(".packageBody")
    .getByText("请指定年份", { exact: true })
    .waitFor();
  assert.equal(await button("检查后继续").count(), 0);
  await page.getByLabel("答复工作包").fill("2024");
  const answerId = await control(button("发送答复并继续"), "resume", "2024");
  assert.notEqual(answerId, revisionId);
  await page
    .locator(".packageBody")
    .getByText("请指定地区", { exact: true })
    .waitFor();
  await page.getByLabel("答复工作包").fill("西部");
  const regionId = await control(button("发送答复并继续"), "resume", "西部");
  assert.notEqual(regionId, answerId);
  await page
    .locator(".packageBody")
    .getByText(/补充 2024 年数据说明/)
    .first()
    .waitFor();
  await review.waitFor();
  await page.reload();
  await page.getByText("补充问答 · 2 轮").click();
  const history = page.locator(".packageAnswers");
  for (const label of ["请指定年份", "2024", "请指定地区", "西部"]) {
    await history.getByText(new RegExp(label)).waitFor();
  }
  await page
    .locator(".artifactLink")
    .getByText(/历史版本/)
    .waitFor();
  await page.locator(".missionList").getByText("部分取消示例").click();
  await page.getByText(/已有工作包取消/).waitFor();
  assert.equal(await button("要求返工").count(), 0);
  assert.equal(await review.count(), 0);
  await page.locator(".artifactLink").waitFor();
  await page
    .locator(".djob")
    .filter({ hasText: "复核访谈中的混淆变量" })
    .click();
  await page.getByText(/验收要求.*标记反例/).waitFor();
  await page.locator(".doc summary").first().click();
  await page.getByText("虚构经理下属人数由5人增加到7人").waitFor();
  await button("批准委派").click();
  await page.getByText("已完成", { exact: true }).first().waitFor();
  await page.locator(".work .record summary").click();
  await page.getByText("同期扩招是另一种解释").waitFor();
  await button("项目概览").click();
  await button("应急任务").click();
  await button("切换演示模式").click();
  await button("回看三方实测").click();
  assert.equal(await page.locator(".caseStudy .record").count(), 4);
  await button("关闭").click();
  await button("新建项目").click();
  await page.getByLabel("项目名称").fill("管理学研究");
  await button("创建项目").click();
  await page.locator(".crumbName").getByText("管理学研究").waitFor();
  await button("应急任务").click();
  if (await button("切换演示模式").getByText("真实调用").count()) {
    await button("切换演示模式").click();
  }
  await page.getByText("离线演示", { exact: true }).waitFor();
  await page.getByText("探索研究问题").click();
  await button("自动路由").click();
  await page.getByLabel("执行方式").selectOption("ask");
  await button("确定").click();
  await button("开始任务").click();
  await button("批准委派").waitFor();
  await page.locator(".record summary").first().click();
  await page.screenshot({ path: ".work/job.png" });
  await button("批准委派").click();
  await page.getByText("Codex · 研究结论").waitFor();
  assert.equal(await page.locator(".work .record").count(), 4);
  await button("采纳并允许 Codex 读取").click();
  await button("已采纳，Codex 可读").waitFor();
  await page.reload();
  await button("管理学研究").click();
  await page.locator(".hist .navbtn").first().click();
  await page.getByText("Codex · 研究结论").waitFor();
  await button("模型与设置").click();
  await page.screenshot({ path: ".work/settings.png" });
  await button("关闭").click();
  assert.deepEqual(errors, []);
  console.log(
    "PASS browser: 9 viewport sizes, keyboard scrolling, report, controller handoff, revision, two answers after reload, partial cancellation, artifact history, approval, demo, history and mobile.",
  );
} finally {
  await browser.close();
}
