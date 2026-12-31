// Run the bundled file with the network disabled. No web server required.
const { test } = require("node:test");
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { pathToFileURL } = require("node:url");
const { readFile, mkdtemp, rm } = require("node:fs/promises");
const { tmpdir } = require("node:os");
const { join } = require("node:path");

test("offline replay, controls and standalone exports", async (t) => {
  const browser = await chromium.launch();
  const dir = await mkdtemp(join(tmpdir(), "offset-test-"));
  t.after(async () => {
    await browser.close();
    await rm(dir, { recursive: true, force: true });
  });
  const page = await browser.newPage({
    offline: true,
    viewport: { width: 1440, height: 920 },
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.setDefaultTimeout(6000);
  const open = async (file) => {
    await page.goto(pathToFileURL(file).href);
    await page.waitForSelector("#results:visible, #error:visible");
    assert.equal(
      await page.isVisible("#error"),
      false,
      await page.textContent("#error"),
    );
  };
  const text = (id) => page.textContent("#" + id);
  const set = async (id, value) => {
    await page.fill("#" + id, value);
    await page.locator("#" + id).blur();
  };
  const formula = async (value) => {
    await page.fill("#expr", value);
    await page.click("#run");
  };
  const download = async (id) => {
    const event = page.waitForEvent("download");
    await page.click("#" + id);
    const file = await event;
    const path = join(dir, file.suggestedFilename());
    await file.saveAs(path);
    return path;
  };
  await open("dist/offset.html");
  assert.equal(await text("when"), "21:20:16 UTC");
  assert.equal(await text("count"), "10");
  assert.match(await text("of"), /171 qualifying/);
  assert.equal(await text("actual"), "−2.45%");
  assert.equal(await text("simulated"), "+0.70%");
  assert.equal(await text("overall"), "1.18%");
  assert.equal(await text("conditional"), "31.53%");
  assert.match(await text("accuracy"), /142 signs were wrong/);
  assert.equal(await text("age-value"), "≈ 5.00 s");
  assert.match(await text("age-verification"), /317.38 log bp, outside/);
  assert.match(
    await text("age-proof"),
    /Certified through 4.999999 s.*5.000001 s/,
  );
  const limits = page.locator("#age-bars .age-bar b");
  assert.deepEqual(await limits.allTextContents(), [
    "≈ 5.00 s",
    "≈ 10.60 s",
    "≈ 59.63 s",
  ]);
  await page.locator("#age-bars button").nth(2).click();
  assert.equal(await text("age-value"), "≈ 59.63 s");
  assert.equal(await text("when"), "21:20:16 UTC");
  await page.locator("#age-bars button").nth(1).click();
  await page.selectOption("#scope", "1");
  assert.equal(await text("age-value"), "≈ 2.50 s");
  await page.selectOption("#scope", "0");
  await set("budget", "100");
  assert.equal(await text("age-value"), "≈ 10.00 s");
  await page.selectOption("#protect", "2");
  assert.equal(await text("age-value"), "≈ 6.96 s");
  assert.match(await text("age-reason"), /direction/);
  await set("budget", "500");
  await set("speed", "400");
  assert.match(await text("age-verification"), /within budget.*reversed/);
  assert.ok(await page.isVisible("#age-verification.warn"));
  await set("speed", "10");
  await page.selectOption("#protect", "0");
  await set("budget", "50");
  await set("initial", "51");
  assert.equal(await text("age-value"), "No age passes");
  await set("initial", "0");
  await set("speed", "0");
  assert.equal(await text("age-value"), "≥ 300 s");
  await set("speed", "-1");
  assert.ok(await page.isVisible("#age-error"));
  await set("speed", "10");
  await set("radius", "4");
  assert.match(await text("verdict"), /includes a flat move/);
  assert.equal(await text("conditional"), "—");
  assert.equal(
    await page
      .locator("#alternatives tr:nth-child(3) td:last-child")
      .textContent(),
    "Up",
  );
  await page.click("#more");
  await page.click("#rows button:first-child");
  assert.match(await text("page"), /9–10/);
  await page.click("#comparison button:nth-child(2)");
  assert.equal(await text("count"), "54");
  await page.selectOption("#date", "2025-10-03");
  await page.waitForFunction(
    () => document.querySelector("#count").textContent === "0",
  );
  assert.match(await text("of"), /^of 0 qualifying/);
  await page.selectOption("#date", "2025-10-10");
  await page.waitForFunction(
    () => document.querySelector("#count").textContent === "54",
  );
  await formula("SOL");
  await page.selectOption("#cut", "0.25");
  assert.match(await text("of"), /^of 645 qualifying/);
  assert.equal(
    await page.locator("#alternatives button").nth(1).isDisabled(),
    true,
  );
  await formula("BTC");
  await page.selectOption("#protect", "2");
  assert.equal(await text("age-value"), "No clear sign");
  assert.match(await text("age-verification"), /Quote error was/);
  await page.selectOption("#protect", "0");
  await formula("BTC - BTC + 1e-13");
  assert.equal(await text("age-value"), "≥ 300 s");
  await formula("BTC + 1 - BTC - 1 + 1e-13");
  assert.equal(await text("age-value"), "Quote unverified");
  await formula("ETH ÷ (BTC − BTC)");
  assert.match(await text("invalid"), /86,399 trials excluded/);
  assert.equal(await text("age-value"), "Invalid quote");
  await formula("ETH / (BTC -");
  assert.equal(await page.isVisible("#error"), true);
  await formula("ETH / BTC");
  assert.equal(await page.isVisible("#results"), true);
  await page.selectOption("#leg", "BTC");
  await page.selectOption("#cut", "0.5");
  await page.selectOption("#mode", "2");
  assert.ok(await page.isVisible("#age-unavailable"));
  assert.ok(await page.isHidden("#age-model"));
  await set("amount", "-100");
  assert.match(await text("interval"), /unresolved/);
  await page.selectOption("#mode", "1");
  await set("amount", "5");
  assert.match(await text("explain"), /5 trials/);
  await page.selectOption("#filter", "all");
  await page.click("#rows button:first-child");
  const before = await text("when");
  await set("initial", "4");
  await set("speed", "20");
  assert.equal(await text("age-value"), "≈ 2.30 s");
  const csv = await readFile(await download("export"), "utf8");
  const lines = csv.trim().split("\n");
  assert.equal(lines.length, 6);
  assert.equal(
    new Set(lines.slice(1).map((line) => line.split(",")[7])).size,
    1,
  );
  assert.match(lines[1], /21:20:16,21:20:15/);
  const file = await download("save");
  await open(file);
  assert.equal(await text("when"), before);
  assert.equal(await page.inputValue("#mode"), "1");
  assert.equal(await page.inputValue("#amount"), "5");
  assert.equal(await page.inputValue("#radius"), "4");
  assert.equal(await page.inputValue("#initial"), "4");
  assert.equal(await text("age-value"), "≈ 2.30 s");
  await page.click("#notes");
  assert.equal(await page.isVisible("dialog"), true);
  await page.keyboard.press("Escape");
  for (const width of [1280, 900, 740, 390, 320]) {
    await page.setViewportSize({ width, height: 860 });
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth),
      width,
    );
  }
  await page.selectOption("#mode", "0");
  await set("amount", "86399");
  assert.equal(await text("when"), "23:59:59 UTC");
  assert.equal(await page.locator("#next").isDisabled(), true);
  await page.click('[data-preset*="103000"]');
  await set("amount", "1");
  assert.match(await text("invalid"), /excluded/);
  assert.deepEqual(errors, []);
});
