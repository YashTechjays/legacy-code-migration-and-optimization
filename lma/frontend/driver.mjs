// lma UI driver (F1, rung 6). Runs in lma-ui:1, sharing the app container's loopback.
// Per case: a fresh browser context, load the page, capture what a person sees (visible
// text, forms, links, the DOM after scripts ran, a full-page screenshot), then run the
// scripted interaction. During the interaction every non-GET request and every main-frame
// navigation is captured and answered with 204, so nothing is submitted to a backend.
// With a baseline folder, each screenshot is diffed against the recorded one (pixelmatch).
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";

const require = createRequire((process.env.LMA_UI_MODULES || "/opt/ui/node_modules") + "/");
const { chromium } = require("playwright");
const { PNG } = require("pngjs");
const pixelmatch = require("pixelmatch");

const p = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const out = p.out_dir;
fs.mkdirSync(path.join(out, "shots"), { recursive: true });

function shotDiff(id) {
  const a = path.join(p.baseline_dir, "shots", `${id}.png`);
  const b = path.join(out, "shots", `${id}.png`);
  if (!fs.existsSync(a) || !fs.existsSync(b)) return { ratio: null, error: "missing screenshot" };
  const A = PNG.sync.read(fs.readFileSync(a));
  const B = PNG.sync.read(fs.readFileSync(b));
  const w = Math.max(A.width, B.width), h = Math.max(A.height, B.height);
  const pad = (img) => {
    if (img.width === w && img.height === h) return img.data;
    const o = new PNG({ width: w, height: h });
    o.data.fill(0); // transparent black: area one side lacks counts as different
    PNG.bitblt(img, o, 0, 0, img.width, img.height, 0, 0);
    return o.data;
  };
  const diff = new PNG({ width: w, height: h });
  const n = pixelmatch(pad(A), pad(B), diff.data, w, h, { threshold: 0.1 });
  fs.writeFileSync(path.join(out, "shots", `${id}.diff.png`), PNG.sync.write(diff));
  return {
    ratio: n / (w * h), diff_pixels: n, total: w * h,
    size_legacy: [A.width, A.height], size_new: [B.width, B.height],
  };
}

async function capture(page) {
  return await page.evaluate(() => {
    const vis = (el) => !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
    const forms = [...document.forms].map((f) => ({
      name: f.getAttribute("name") || f.getAttribute("id") || "",
      action: f.action, method: (f.getAttribute("method") || "get").toLowerCase(),
      fields: [...f.elements].filter((e) => e.name || e.tagName === "BUTTON" || e.type === "submit" || e.type === "image").map((e) => ({
        tag: e.tagName.toLowerCase(), type: String(e.type || "").toLowerCase(),
        name: e.name || "", required: !!e.required, value: e.type === "password" ? "" : (e.value ?? ""),
        onchange: !!e.getAttribute("onchange"), visible: vis(e),
        options: e.tagName === "SELECT" ? [...e.options].map((o) => ({ value: o.value, label: o.text })) : undefined,
      })),
    }));
    const links = [...document.querySelectorAll("a[href]")].filter(vis).map((a) => ({ href: a.href, text: a.innerText }));
    return {
      title: document.title, text: (document.body ? document.body.innerText : "").split("\n"),
      forms, links, html: document.documentElement.outerHTML,
    };
  });
}

async function runCase(browser, c) {
  const ctx = await browser.newContext({
    viewport: p.viewport, deviceScaleFactor: 1, locale: "en-US", timezoneId: "UTC",
  });
  const page = await ctx.newPage();
  let phase = "load";
  const requests = [], dialogs = [], errors = [];
  page.on("dialog", async (d) => { dialogs.push(d.message()); await d.dismiss().catch(() => {}); });
  page.on("pageerror", (e) => errors.push(String(e).slice(0, 300)));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text().slice(0, 300)); });
  await page.route("**/*", async (route) => {
    const req = route.request();
    const u = new URL(req.url());
    if (!["127.0.0.1", "localhost"].includes(u.hostname)) return route.abort();
    const nav = req.isNavigationRequest() && req.frame() === page.mainFrame();
    if (phase === "interact" && (nav || (req.method() !== "GET" && !u.pathname.startsWith("/api/f1/")))) {
      requests.push({
        method: req.method(), url: req.url(), body: req.postData() || "",
        content_type: req.headers()["content-type"] || "",
      });
      return route.fulfill({ status: 204, body: "" });
    }
    return route.continue();
  });
  const res = { id: c.id };
  try {
    const qs = new URLSearchParams(c.query || {}).toString();
    const resp = await page.goto(p.base_url + c.path + (qs ? "?" + qs : ""), { waitUntil: "networkidle", timeout: 30000 });
    res.status = resp ? resp.status() : null;
    await page.evaluate(() => document.fonts && document.fonts.ready);
    await page.waitForTimeout(150);
    Object.assign(res, await capture(page));
    await page.screenshot({ path: path.join(out, "shots", `${c.id}.png`), fullPage: true, animations: "disabled", caret: "hide" });
    if (c.steps && c.steps.length) {
      phase = "interact";
      const steps = [];
      for (const [n, s] of c.steps.entries()) {
        try {
          const scope = s.form ? page.locator(s.form).first() : page;
          if (s.kind === "fill") await scope.locator(s.selector).first().fill(s.value, { timeout: 3000 });
          else if (s.kind === "select") await scope.locator(s.selector).first().selectOption({ index: s.index }, { timeout: 3000 });
          else if (s.kind === "check") await scope.locator(s.selector).first().check({ timeout: 3000 });
          else if (s.kind === "click") await scope.locator(s.selector).first().click({ timeout: 3000 });
          else if (s.kind === "submit") await page.locator(s.form).first().evaluate((f) => (f.requestSubmit ? f.requestSubmit() : f.submit()), null, { timeout: 3000 });
          steps.push({ n, ok: true });
        } catch (e) {
          steps.push({ n, ok: false, error: String(e).split("\n")[0].slice(0, 200) });
        }
        await page.waitForTimeout(250);
      }
      await page.waitForLoadState("networkidle", { timeout: 5000 }).catch(() => {});
      const after = await page.evaluate(() => (document.body ? document.body.innerText : "").split("\n")).catch(() => []);
      res.interaction = { steps, requests, dialogs, text: after };
    }
  } catch (e) {
    res.error = String(e).split("\n")[0].slice(0, 300);
  }
  res.console_errors = errors.slice(0, 10);
  await ctx.close();
  if (p.baseline_dir && !res.error) res.shot_diff = shotDiff(c.id);
  return res;
}

const browser = await chromium.launch({ args: ["--disable-gpu", "--font-render-hinting=none"] });
const deadline = Date.now() + 60000;
for (;;) {
  try {
    const ctx = await browser.newContext();
    const pg = await ctx.newPage();
    await pg.goto(p.base_url + "/__lma_ping__", { timeout: 3000 });
    await ctx.close();
    break;
  } catch (e) {
    if (Date.now() > deadline) throw e;
    await new Promise((r) => setTimeout(r, 500));
  }
}
const results = [];
for (const c of p.cases) results.push(await runCase(browser, c));
await browser.close();
fs.writeFileSync(path.join(out, "captures.json"), JSON.stringify({ results }));
console.log(JSON.stringify({ ok: true, cases: results.length }));
