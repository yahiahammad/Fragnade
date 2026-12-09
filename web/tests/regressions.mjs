import assert from "node:assert/strict";
import { before, after, test } from "node:test";
import { createRequire } from "node:module";
import { build } from "vite";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.FRAGNADE_PLAYWRIGHT_MODULE || "playwright");
let browser, assets;
const base = "http://fragnade.test";

before(async () => {
  // Serve an in-memory production build through Playwright routes. No network
  // or running backend is needed; API responses are controlled by each test.
  const result = await build({
    logLevel: "silent", build: { write: false },
    plugins: [{ name: "regression-api-access", transform(code, id) {
      if (id.endsWith("/src/main.tsx")) return `${code}\nimport { follow } from "./api"; window.__followForTest = follow;`;
    } }],
  });
  assets = new Map(result.output.map((entry) => ["/" + entry.fileName, entry.type === "chunk" ? entry.code : entry.source]));
  browser = await chromium.launch({
    headless: true,
    ...(process.env.FRAGNADE_BROWSER_PATH ? { executablePath: process.env.FRAGNADE_BROWSER_PATH } : {}),
  });
});
after(async () => { await browser?.close(); });

const perfume = {
  key: "fra:1", name: "Sample", brand: "House", url: "https://www.fragrantica.com/perfume/House/Sample-1.html",
  source: "fragrantica", status: "owned", accords: [], longevity: null, sillage: null,
  data: { notes: {}, votes: {} }, shelf: { status: "owned", tags: [], note: "Original note" },
  wears: [], closest: [], accord_list: [], wear: {},
};

async function pageWithApi(handler) {
  const page = await browser.newPage();
  await page.route("**/*", (route) => {
    const path = new URL(route.request().url()).pathname;
    const body = assets.get(path === "/" ? "/index.html" : path);
    const contentType = path.endsWith(".js") ? "text/javascript" : path.endsWith(".css") ? "text/css" : path.endsWith(".woff2") ? "font/woff2" : "text/html";
    return body === undefined ? route.abort() : route.fulfill({ body, contentType });
  });
  await page.route("**/api/**", async (route) => {
    const url = new URL(route.request().url());
    const data = await handler(url, route.request());
    if (data === undefined) return route.fulfill({ json: [] });
    return route.fulfill({ json: data });
  });
  return page;
}

test("background data refresh preserves an unsaved bottle note", async () => {
  const page = await pageWithApi((url) => url.pathname.startsWith("/api/perfumes/") ? perfume : { id: 1 });
  try {
    await page.goto(`${base}/#/p/fra%3A1`);
    await page.getByLabel("Note", { exact: true }).fill("My unsaved draft");
    const refreshed = page.waitForResponse((r) => r.url().includes("/api/perfumes/") && r.request().method() === "GET");
    await page.getByRole("button", { name: "I'm wearing it today" }).click();
    await refreshed;
    await page.waitForTimeout(150);
    assert.equal(await page.getByLabel("Note", { exact: true }).inputValue(), "My unsaved draft");
  } finally { await page.close(); }
});

test("weather explains unavailable geolocation without crashing on LAN phones", async () => {
  const page = await pageWithApi((url) => url.pathname === "/api/today" ? { season: "winter", time: "day", picks: [] } : []);
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  try {
    await page.addInitScript(() => Object.defineProperty(navigator, "geolocation", { value: undefined }));
    await page.goto(`${base}/#/today`);
    await page.getByRole("button", { name: "Use my local weather" }).click();
    assert.ok(await page.getByText(/Location is unavailable/).isVisible());
    assert.deepEqual(errors, []);
  } finally { await page.close(); }
});

test("a failed wear deletion is shown to the user", async () => {
  const page = await pageWithApi((url) => url.pathname === "/api/today"
    ? { season: "winter", time: "day", picks: [] }
    : [{ id: 7, key: "fra:1", name: "Sample", brand: "House", worn_on: "2026-12-01", occasion: null }]);
  try {
    await page.route("**/api/wears/7", (route) => route.fulfill({ status: 503, json: { detail: "Could not remove wear" } }));
    await page.goto(`${base}/#/today`);
    await page.getByRole("button", { name: "Remove Sample on 2026-12-01" }).click();
    await page.waitForTimeout(100);
    assert.ok(await page.getByText("Could not remove wear", { exact: true }).isVisible());
    assert.ok(await page.getByRole("button", { name: "Remove Sample on 2026-12-01" }).isVisible());
  } finally { await page.close(); }
});

test("changing recommendation mode clears results from the previous request", async () => {
  let release;
  const blocked = new Promise((resolve) => { release = resolve; });
  const page = await pageWithApi(async (url) => {
    if (url.pathname !== "/api/recommendations") return [];
    if (url.searchParams.get("mode") === "different") { await blocked; return []; }
    return [{ key: "fra:2", name: "Old recommendation", brand: "House", reasons: [], fetched: false, status: null }];
  });
  try {
    await page.goto(`${base}/#/for-you`);
    await page.getByRole("link", { name: "Old recommendation" }).waitFor();
    await page.getByRole("radio", { name: "Something different" }).click();
    await page.waitForTimeout(100);
    assert.equal(await page.getByRole("link", { name: "Old recommendation" }).count(), 0);
  } finally { release(); await page.close(); }
});

test("a job polling failure leaves a dismissible error instead of a stuck spinner", async () => {
  const page = await pageWithApi(() => []);
  try {
    await page.route("**/api/jobs/123", (route) => route.fulfill({ status: 503, json: { detail: "Connection lost" } }));
    await page.goto(base);
    await page.evaluate(async () => {
      await window.__followForTest({ id: 123, label: "Adding sample", state: "queued", step: null, result: null, error: null }).catch(() => {});
    });
    assert.ok(await page.getByText("Adding sample failed", { exact: true }).isVisible());
    assert.ok(await page.getByRole("button", { name: "Dismiss", exact: true }).isVisible());
  } finally { await page.close(); }
});

test("a malformed encoded perfume link shows a recovery link without crashing", async () => {
  const page = await pageWithApi(() => []);
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  try {
    await page.goto(`${base}/#/p/%`);
    assert.ok(await page.getByRole("link", { name: "Go to your collection", exact: true }).isVisible());
    assert.deepEqual(errors, []);
  } finally { await page.close(); }
});

const qasida = { key: "fra:137638", name: "Qasida", brand: "Ajmal", source: "fragrantica",
  url: "https://www.fragrantica.com/perfume/Ajmal/Qasida-137638.html", fetched: 0, status: null, match: 1 };
const found = (matches = []) => ({ matches, brand: "", brand_known: false, lookup_ready: false });
const finished = (result) => ({ id: 321, state: "done", label: "Searching", step: null, error: null, result });

test("name-only search runs without a brand and Search never silently adds a result", async () => {
  const searches = [], adds = [];
  const page = await pageWithApi((url, request) => {
    if (url.pathname === "/api/sources") return { fragrantica_enabled: true, discovery_enabled: true };
    if (url.pathname === "/api/find") return found();
    if (url.pathname === "/api/find/online") { searches.push(request.postDataJSON()); return finished(found([qasida])); }
    if (url.pathname === "/api/add") { adds.push(request.postDataJSON()); return finished({ key: qasida.key }); }
    if (url.pathname.startsWith("/api/perfumes/")) return { ...perfume, ...qasida };
    return [];
  });
  try {
    await page.goto(base);
    await page.getByLabel("Perfume name or link").fill("Qasida");
    await page.waitForTimeout(1300);
    assert.equal(searches.length, 0); // Typing never consumes an online-search credit.
    await page.getByRole("button", { name: "Search", exact: true }).click();
    const result = page.getByRole("button", { name: /Qasida.*Ajmal/ });
    await result.waitFor();
    assert.equal(searches[0].brand, "");
    assert.equal(await page.getByLabel("Brand to look up").inputValue(), "");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await page.waitForTimeout(150);
    assert.equal(adds.length, 0);
    await result.click();
    await page.waitForURL(/#\/p\//);
    assert.equal(adds.length, 1);
    assert.equal(adds[0].url, qasida.url);
  } finally { await page.close(); }
});

test("a late search response cannot replace results for a newer query", async () => {
  let release, started;
  const blocked = new Promise((resolve) => { release = resolve; });
  const oldStarted = new Promise((resolve) => { started = resolve; });
  const page = await pageWithApi(async (url, request) => {
    if (url.pathname === "/api/sources") return { fragrantica_enabled: true, discovery_enabled: true };
    if (url.pathname === "/api/find") return found();
    if (url.pathname === "/api/find/online") {
      if (request.postDataJSON().query === "Qasida") { started(); await blocked; return finished(found([qasida])); }
      return finished(found([{ ...qasida, key: "fra:2", name: "Oud Wood", brand: "Tom Ford" }]));
    }
    return [];
  });
  try {
    await page.goto(base);
    await page.getByLabel("Perfume name or link").fill("Qasida");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await oldStarted;
    await page.getByLabel("Perfume name or link").fill("Oud Wood");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await page.getByRole("button", { name: /Oud Wood.*Tom Ford/ }).waitFor();
    release();
    await page.waitForTimeout(200);
    assert.equal(await page.getByRole("button", { name: /Qasida.*Ajmal/ }).count(), 0);
    assert.ok(await page.getByRole("button", { name: /Oud Wood.*Tom Ford/ }).isVisible());
  } finally { release(); await page.close(); }
});

test("search settings save the key on the backend and clear the password field", async () => {
  let enabled = false, saved;
  const page = await pageWithApi((url, request) => {
    if (url.pathname === "/api/sources") {
      if (request.method() === "PATCH") { saved = request.postDataJSON(); enabled = true; }
      return { fragrantica_enabled: true, discovery_enabled: enabled };
    }
    return [];
  });
  try {
    await page.goto(base);
    await page.getByText(/Search settings.*Enable name-only search/).click();
    await page.getByLabel("Tavily API key").fill("sample-key-for-test");
    await page.getByRole("button", { name: "Save key", exact: true }).click();
    await page.getByText(/Search settings.*Name-only search on/).waitFor();
    assert.deepEqual(saved, { tavily_api_key: "sample-key-for-test" });
    assert.equal(await page.getByLabel("Tavily API key").inputValue(), "");
    assert.equal(await page.evaluate(() => JSON.stringify(localStorage)), "{}");
  } finally { await page.close(); }
});

test("enabling free keyless search needs no account key and never searches automatically", async () => {
  let enabled = false;
  const updates = [], searches = [];
  const page = await pageWithApi((url, request) => {
    if (url.pathname === "/api/sources") {
      if (request.method() === "PATCH") { updates.push(request.postDataJSON()); enabled = true; }
      return { fragrantica_enabled: true, discovery_enabled: enabled, discovery_mode: enabled ? "keyless" : "off",
        discovery_usage: { used: 0, limit: 900 } };
    }
    if (url.pathname === "/api/find") return found();
    if (url.pathname === "/api/find/online") { searches.push(request.postDataJSON()); return finished(found([qasida])); }
    return [];
  });
  try {
    await page.goto(base);
    await page.getByLabel("Perfume name or link").fill("Qasida");
    await page.getByText(/Search settings.*Enable name-only search/).click();
    await page.getByRole("button", { name: "Use free keyless search", exact: true }).click();
    await page.getByText(/Free keyless Tavily search is active/).waitFor();
    await page.waitForTimeout(1300);
    assert.deepEqual(updates, [{ tavily_keyless: true }]);
    assert.equal(searches.length, 0);
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await page.getByRole("button", { name: /Qasida.*Ajmal/ }).waitFor();
    assert.equal(searches.length, 1);
  } finally { await page.close(); }
});
