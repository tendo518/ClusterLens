// Real Chrome acceptance: two isolated centers, independent static hosts, no SSH.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../", import.meta.url));
const artifacts = mkdtempSync(join(tmpdir(), "clusterlens-connections-browser-"));
let fixture, chrome, socket;
function waitOutput(child, pattern) {
  return new Promise((resolve, reject) => {
    let output = "";
    const timer = setTimeout(() => reject(new Error("Child startup timeout: " + output)), 30000);
    const receive = chunk => { output += chunk; const match = output.match(pattern); if (match) { clearTimeout(timer); resolve(match[1]); } };
    child.stdout.on("data", receive); child.stderr.on("data", receive);
    child.on("error", reject); child.on("exit", code => { clearTimeout(timer); reject(new Error(`Child exited ${code}: ${output}`)); });
  });
}
try {
  fixture = spawn(process.env.MONITOR_TEST_PYTHON || join(root, ".venv/bin/python"), ["-B", "-m", "frontend.tests.connections_fixture", artifacts], { cwd: root, stdio: ["ignore", "pipe", "pipe"] });
  const info = JSON.parse(await waitOutput(fixture, /(\{"dynamic"[^\n]+\})/));
  chrome = spawn(process.env.CHROME || "google-chrome", ["--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage", "--no-proxy-server", "--no-first-run", "--remote-debugging-port=0", `--user-data-dir=${join(artifacts, "profile")}`, "about:blank"], { stdio: ["ignore", "pipe", "pipe"] });
  socket = new WebSocket(await waitOutput(chrome, /DevTools listening on (ws:\/\/[^\s]+)/));
  await new Promise((resolve, reject) => { socket.addEventListener("open", resolve, { once: true }); socket.addEventListener("error", reject, { once: true }); });
  const pending = new Map(), exceptions = []; let id = 0, session;
  socket.addEventListener("message", event => {
    const value = JSON.parse(event.data);
    if (value.id && pending.has(value.id)) { const entry = pending.get(value.id); pending.delete(value.id); clearTimeout(entry.timer); value.error ? entry.reject(new Error(JSON.stringify(value.error))) : entry.resolve(value.result); }
    if (value.method === "Runtime.exceptionThrown") exceptions.push(value.params.exceptionDetails);
  });
  const cdp = (method, params = {}, target = session) => new Promise((resolve, reject) => {
    const next = ++id; const timer = setTimeout(() => { pending.delete(next); reject(new Error("CDP timeout: " + method)); }, 20000);
    pending.set(next, { resolve, reject, timer }); socket.send(JSON.stringify({ id: next, method, params, ...(target ? { sessionId: target } : {}) }));
  });
  const { targetId } = await cdp("Target.createTarget", { url: "about:blank" });
  ({ sessionId: session } = await cdp("Target.attachToTarget", { targetId, flatten: true }));
  await cdp("Runtime.enable"); await cdp("Page.enable");
  await cdp("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: artifacts }, null);
  const evaluate = async expression => { const value = await cdp("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true }); if (value.exceptionDetails) throw new Error(JSON.stringify(value.exceptionDetails)); return value.result.value; };
  const wait = async (expression, label) => {
    const deadline = Date.now() + 15000;
    while (Date.now() < deadline) {
      try { if (await evaluate(expression)) return; } catch (error) { if (!/context|Cannot read properties|querySelector/.test(String(error))) throw error; }
      await sleep(80);
    }
    throw new Error("Timeout: " + label);
  };
  const click = selector => evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
  const input = (selector, value, event = "input") => evaluate(`{const element=document.querySelector(${JSON.stringify(selector)});element.value=${JSON.stringify(value)};element.dispatchEvent(new Event(${JSON.stringify(event)},{bubbles:true}));}`);
  const dashboard = name => `!document.querySelector('#auth-dialog')?.open && document.querySelector('#node-grid')?.textContent.includes('${name}-only') && !document.querySelector('#refresh-button')?.disabled`;
  const key = backend => "hqlab-monitor-token@" + encodeURIComponent(backend);
  const login = async (token, name) => { await input("#access-token", token); await evaluate("document.querySelector('#auth-form').requestSubmit()"); await wait(dashboard(name), "login " + name); };
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
  await cdp("Page.navigate", { url: info.dynamic });
  await wait("document.querySelector('#auth-dialog')?.open", "initial remote authentication");
  assert.equal(await evaluate("document.querySelector('#connection-fields').hidden"), false);
  await evaluate("document.cookie='fixture_cookie=must-not-be-forwarded; path=/'");
  await login(info.tokens.a, "a");
  assert.equal(await evaluate(`localStorage.getItem(${JSON.stringify(key(info.backends.a))})`), info.tokens.a);
  assert.equal(await evaluate("localStorage.getItem('hqlab-monitor-token')"), null);
  const screenshot = async name => { const image = await cdp("Page.captureScreenshot", { format: "png" }); writeFileSync(join(artifacts, name), Buffer.from(image.data, "base64")); };
  await screenshot("dynamic-a.png");
  await click('#node-grid [data-pin-node="a-only"]');
  await click("#connections-button");
  await input("#access-token", "invalid-fixture-token"); await evaluate("document.querySelector('#auth-form').requestSubmit()");
  await wait("!document.querySelector('#auth-error').hidden && !document.querySelector('#auth-form button[type=submit]').disabled", "invalid candidate rejected");
  assert.equal(await evaluate(`localStorage.getItem(${JSON.stringify(key(info.backends.a))})`), info.tokens.a, "invalid login preserves existing A token");
  await input("#backend-address", info.backends.b);
  assert.equal(await evaluate("document.querySelector('#access-token').value"), "", "changing recipient clears unsent token");
  await evaluate(`window.fixtureSetItem=Storage.prototype.setItem;Storage.prototype.setItem=function(name,value){if(name===${JSON.stringify(key(info.backends.b))}) throw new DOMException('fixture quota','QuotaExceededError');return window.fixtureSetItem.call(this,name,value);}`);
  try {
    await input("#access-token", info.tokens.b); await evaluate("document.querySelector('#auth-form').requestSubmit()");
    await wait("document.querySelector('#auth-error').textContent.includes('未切换') && !document.querySelector('#auth-form button[type=submit]').disabled", "failed new-token persistence preserves A");
    assert.equal(await evaluate("document.querySelector('#node-grid').textContent.includes('a-only')"), true);
    assert.equal(await evaluate(`localStorage.getItem(${JSON.stringify(key(info.backends.a))})`), info.tokens.a);
    assert.equal(await evaluate(`localStorage.getItem(${JSON.stringify(key(info.backends.b))})`), null);
  } finally { await evaluate("Storage.prototype.setItem=window.fixtureSetItem;delete window.fixtureSetItem"); }
  await login(info.tokens.b, "b");
  assert.equal(await evaluate("document.querySelector('#node-grid').textContent.includes('a-only')"), false);
  assert.equal(await evaluate("document.querySelector('#pinned-count').textContent"), "0");
  assert.equal(await evaluate(`localStorage.getItem(${JSON.stringify(key(info.backends.a))})`), info.tokens.a);
  assert.equal(await evaluate(`localStorage.getItem(${JSON.stringify(key(info.backends.b))})`), info.tokens.b);
  await cdp("Page.reload"); await wait(dashboard("b"), "selected B survives reload");
  await click("#export-button");
  let csv;
  for (let attempt = 0; attempt < 100; attempt++) { csv = readdirSync(artifacts).find(name => name.endsWith(".csv")); if (csv) break; await sleep(80); }
  assert.ok(csv, "CSV downloaded");
  assert.match(readFileSync(join(artifacts, csv), "utf8"), /b-only/);
  assert.doesNotMatch(readFileSync(join(artifacts, csv), "utf8"), /a-only/);
  await click("#connections-button"); await input("#saved-backend", info.backends.a, "change"); await click("#use-saved-connection");
  await wait(dashboard("a"), "saved A connection");
  assert.equal(await evaluate("document.querySelector('#pinned-count').textContent"), "1", "A's pin survives independently");
  await evaluate("fetch('/_test/delay-a')"); await click("#refresh-button");
  await wait("fetch('/_test/summary').then(r=>r.json()).then(s=>!s.delay_a)", "A request reached the delay gate");
  await click("#connections-button"); await input("#saved-backend", info.backends.b, "change"); await click("#use-saved-connection");
  await wait(dashboard("b"), "B while old A request is delayed"); await sleep(3300);
  assert.equal(await evaluate("document.querySelector('#node-grid').textContent.includes('a-only')"), false);
  assert.equal(await evaluate(`localStorage.getItem(${JSON.stringify(key(info.backends.b))})`), info.tokens.b);
  await cdp("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  await click("#connections-button");
  assert.equal(await evaluate("document.documentElement.scrollWidth > innerWidth"), false);
  assert.equal(await evaluate("document.querySelector('#auth-dialog').scrollWidth > document.querySelector('#auth-dialog').clientWidth"), false);
  await screenshot("connections-mobile.png"); await click("#cancel-auth");
  await click("#logout-button"); await wait("document.querySelector('#auth-dialog')?.open", "B logout");
  assert.equal(await evaluate(`localStorage.getItem(${JSON.stringify(key(info.backends.b))})`), null);
  assert.equal(await evaluate(`localStorage.getItem(${JSON.stringify(key(info.backends.a))})`), info.tokens.a);
  await cdp("Page.navigate", { url: info.fixed });
  await wait("document.querySelector('#auth-dialog')?.open", "fixed remote authentication");
  assert.equal(await evaluate("document.querySelector('#connection-fields').hidden && document.querySelector('#connections-button').hidden"), true);
  await evaluate(`localStorage.setItem('clusterlens-selected-backend', ${JSON.stringify(info.backends.b)})`);
  await cdp("Page.reload"); await wait("document.querySelector('#auth-dialog')?.open", "fixed origin ignores saved override");
  await login(info.tokens.a, "a");
  assert.equal(await evaluate("document.querySelector('#backend-indicator').textContent"), info.backends.a);
  assert.equal(await evaluate(`fetch(${JSON.stringify(info.backends.b + "/api/overview")}).then(()=>false,()=>true)`), true, "fixed site's CSP blocks other backends");
  const beforeFailure = await evaluate("fetch('/_test/summary').then(r=>r.json())");
  const fault = await cdp("Page.addScriptToEvaluateOnNewDocument", { source: "const original=window.fetch;window.fetch=(...args)=>String(args[0])==='/clusterlens-config.json'?Promise.resolve(new Response('{\"token\":\"fixture-secret-rejected\"}')):original(...args);" });
  await cdp("Page.reload");
  await wait("document.querySelector('#connection-error')?.hidden===false", "invalid public config fails closed");
  const afterFailure = await evaluate("fetch('/_test/summary').then(r=>r.json())");
  assert.deepEqual(afterFailure.requests, beforeFailure.requests, "configuration failure sends no backend requests");
  assert.equal(await evaluate(`localStorage.getItem(${JSON.stringify(key(info.backends.a))})`), info.tokens.a);
  await cdp("Page.removeScriptToEvaluateOnNewDocument", { identifier: fault.identifier });
  await cdp("Page.reload"); await wait(dashboard("a"), "recovery after fixing public config");
  const summary = await evaluate("fetch('/_test/summary').then(response=>response.json())");
  assert.equal(summary.leaked_other_backend_tokens, 0); assert.equal(summary.backend_cookie_leaks, 0);
  assert.ok(summary.requests.a > 0 && summary.requests.b > 0);
  assert.deepEqual(exceptions, []);
  writeFileSync(join(artifacts, "verification.json"), JSON.stringify({ ...summary, fixed: true, switching: true, isolatedPins: true, lateResponses: true, csv: true, mobile: true }, null, 2));
  console.log("Independent frontend browser acceptance passed: " + artifacts);
} finally {
  socket?.close(); chrome?.kill("SIGTERM"); fixture?.kill("SIGTERM");
}
