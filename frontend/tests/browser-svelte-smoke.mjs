import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtempSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../", import.meta.url));
const artifacts = mkdtempSync(join(tmpdir(), "cluster-lens-svelte-"));
const token = "svelte-smoke-token-12345678";
const python =
  process.env.MONITOR_TEST_PYTHON || join(root, ".venv", "bin", "python");
const chromeCommand = process.env.CHROME || "chromium";
let server;
let chrome;
let socket;

function waitOutput(child, pattern, label) {
  return new Promise((resolve, reject) => {
    let output = "";
    const timeout = setTimeout(
      () => reject(new Error(`${label} timed out: ${output}`)),
      30000,
    );
    const onData = (chunk) => {
      output += chunk.toString();
      const match = output.match(pattern);
      if (match) {
        clearTimeout(timeout);
        resolve(match[1]);
      }
    };
    child.stdout.on("data", onData);
    child.stderr.on("data", onData);
    child.on("error", (error) => {
      clearTimeout(timeout);
      reject(error);
    });
    child.on("exit", (code) => {
      clearTimeout(timeout);
      reject(new Error(`${label} exited (${code}): ${output}`));
    });
  });
}

try {
  server = spawn(
    python,
    [
      "-B",
      "-I",
      "-m",
      "monitor",
      "--demo",
      "--assets",
      join(root, "frontend", "dist"),
      "--port",
      "0",
      "--db",
      join(artifacts, "demo.sqlite3"),
      "--config",
      "/DOES-NOT-EXIST",
    ],
    {
      cwd: artifacts,
      env: { ...process.env, CLUSTERLENS_VIEWER_TOKEN: token },
      stdio: ["ignore", "pipe", "pipe"],
    },
  );
  const base = await waitOutput(
    server,
    /(http:\/\/127\.0\.0\.1:\d+)/,
    "demo server",
  );
  chrome = spawn(
    chromeCommand,
    [
      "--headless=new",
      "--no-sandbox",
      "--disable-gpu",
      "--disable-dev-shm-usage",
      "--no-proxy-server",
      "--no-first-run",
      "--remote-debugging-port=0",
      `--user-data-dir=${join(artifacts, "chrome-profile")}`,
      "about:blank",
    ],
    { stdio: ["ignore", "pipe", "pipe"] },
  );
  const debuggerUrl = await waitOutput(
    chrome,
    /DevTools listening on (ws:\/\/[^\s]+)/,
    "Chrome",
  );
  socket = new WebSocket(debuggerUrl);
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, { once: true });
    socket.addEventListener("error", reject, { once: true });
  });

  let nextId = 0;
  let session;
  const pending = new Map();
  socket.addEventListener("message", (event) => {
    const message = JSON.parse(event.data);
    if (!message.id || !pending.has(message.id)) return;
    const item = pending.get(message.id);
    pending.delete(message.id);
    clearTimeout(item.timeout);
    if (message.error) item.reject(new Error(JSON.stringify(message.error)));
    else item.resolve(message.result);
  });
  function cdp(method, params = {}, target = session) {
    return new Promise((resolve, reject) => {
      const id = ++nextId;
      const timeout = setTimeout(() => {
        pending.delete(id);
        reject(new Error(`CDP timeout: ${method}`));
      }, 20000);
      pending.set(id, { resolve, reject, timeout });
      socket.send(
        JSON.stringify({
          id,
          method,
          params,
          ...(target ? { sessionId: target } : {}),
        }),
      );
    });
  }
  const { targetId } = await cdp("Target.createTarget", { url: "about:blank" });
  ({ sessionId: session } = await cdp("Target.attachToTarget", {
    targetId,
    flatten: true,
  }));
  await cdp("Runtime.enable");
  await cdp("Page.enable");
  await cdp("Emulation.setDeviceMetricsOverride", {
    width: 1440,
    height: 1000,
    deviceScaleFactor: 1,
    mobile: false,
  });
  const evaluate = async (expression) => {
    const result = await cdp("Runtime.evaluate", {
      expression,
      awaitPromise: true,
      returnByValue: true,
    });
    if (result.exceptionDetails)
      throw new Error(JSON.stringify(result.exceptionDetails));
    return result.result.value;
  };
  async function waitFor(expression, label) {
    const deadline = Date.now() + 15000;
    while (Date.now() < deadline) {
      if (await evaluate(expression)) return;
      await sleep(100);
    }
    throw new Error(`Timed out: ${label}`);
  }
  const setInput = (selector, value) =>
    evaluate(
      `(() => { const el = document.querySelector(${JSON.stringify(selector)}); el.value = ${JSON.stringify(value)}; el.dispatchEvent(new Event("input", { bubbles: true })); })()`,
    );
  const screenshot = async (name) => {
    const result = await cdp("Page.captureScreenshot", {
      format: "png",
      captureBeyondViewport: false,
    });
    writeFileSync(join(artifacts, name), Buffer.from(result.data, "base64"));
  };

  await cdp("Page.navigate", { url: base });
  await waitFor(
    "!!document.querySelector('.new-auth-card')",
    "authentication card",
  );
  await setInput("#access-token", token);
  await evaluate("document.querySelector('.new-auth-card').requestSubmit()");
  await waitFor(
    "!!document.querySelector('.new-app-shell') && document.querySelectorAll('#servers .new-node-grid article').length === 8",
    "authenticated dashboard",
  );
  assert.equal(
    await evaluate(
      "document.querySelectorAll('.new-summary-grid article').length",
    ),
    4,
  );
  assert.equal(
    await evaluate("document.documentElement.dataset.palette"),
    "green",
  );
  assert.equal(
    await evaluate(
      "!/\\d{4}/.test(document.querySelector('.new-usage-details summary')?.textContent || '')",
    ),
    true,
    "history summary should not repeat the selected date range",
  );
  const chartBox = await evaluate(
    "(() => { const chart = document.querySelector('.new-trend-chart')?.getBoundingClientRect(); return chart ? { width: chart.width, height: chart.height } : null; })()",
  );
  assert.ok(
    chartBox?.width > 500,
    "history chart should use the available width",
  );
  assert.ok(
    chartBox?.height >= 280,
    "history chart should keep a usable height",
  );
  assert.equal(
    await evaluate(
      "!!document.querySelector('.new-process-table .new-memory-cell') && !document.querySelector('.new-process-table .new-memory-cell i')",
    ),
    true,
    "process memory should be shown as an explicit used/total value",
  );
  await evaluate("document.querySelector('a[href=\"#servers\"]').click()");
  await sleep(300);
  await evaluate(
    "document.querySelector('#history').scrollIntoView({ block: 'start' })",
  );
  const scrollBeforeRefresh = await evaluate("window.scrollY");
  await evaluate(
    "document.querySelector('.new-heading-actions .new-secondary').click()",
  );
  await sleep(1500);
  const scrollAfterRefresh = await evaluate("window.scrollY");
  assert.ok(
    Math.abs(scrollAfterRefresh - scrollBeforeRefresh) < 24,
    `refresh changed scroll position from ${scrollBeforeRefresh} to ${scrollAfterRefresh}`,
  );
  await screenshot("dashboard.png");

  await evaluate("document.querySelector('.new-node-name').click()");
  await waitFor("!!document.querySelector('.new-inspector')", "node inspector");
  assert.match(
    await evaluate("document.querySelector('.new-inspector').textContent"),
    /GPU/,
  );
  await evaluate(
    "document.querySelector('.new-inspector .new-icon-button').click()",
  );
  await waitFor("!document.querySelector('.new-inspector')", "inspector close");

  await evaluate(
    "document.querySelector('#servers .new-node-card .new-pin').click()",
  );
  await waitFor(
    "document.querySelectorAll('#pinned-servers .new-node-card').length === 1",
    "pinned server section",
  );
  await evaluate("document.querySelector('#servers .new-gpu-tile').click()");
  await waitFor("!!document.querySelector('.new-inspector')", "GPU inspector");
  assert.equal(
    await evaluate("!!document.querySelector('#detail-processes select')"),
    true,
  );
  await evaluate(
    "document.querySelector('.new-inspector .new-icon-button').click()",
  );
  await waitFor(
    "!document.querySelector('.new-inspector')",
    "GPU inspector close",
  );

  await evaluate(
    "Array.from(document.querySelectorAll('.new-history-toolbar .new-segmented button')).at(-1).click()",
  );
  await waitFor(
    "!!document.querySelector('.new-custom-range')",
    "custom history range",
  );
  assert.equal(
    await evaluate("!!document.querySelector('.new-history-host select')"),
    true,
  );
  assert.equal(
    await evaluate("!!document.querySelector('#processes select')"),
    true,
  );
  await evaluate(
    "document.querySelector('#processes select').value = '50'; document.querySelector('#processes select').dispatchEvent(new Event('change', { bubbles: true }))",
  );

  await evaluate(
    "document.querySelector('button[aria-label=\"退出登录\"]').click()",
  );
  await waitFor(
    "!!document.querySelector('.new-auth-card')",
    "logout before URL token login",
  );
  await cdp("Page.navigate", {
    url: `${base}?token=${encodeURIComponent(token)}&workspace=servers`,
  });
  await waitFor(
    "!!document.querySelector('.new-app-shell')",
    "URL token authentication",
  );
  assert.equal(await evaluate("location.search"), "?workspace=servers");

  await evaluate(
    "document.querySelector('.new-appearance .new-icon-button').click()",
  );
  await evaluate(
    "(() => { const select = document.querySelectorAll('.new-appearance-panel select')[1]; select.value = 'stone'; select.dispatchEvent(new Event('change', { bubbles: true })); })()",
  );
  assert.equal(
    await evaluate("document.documentElement.dataset.palette"),
    "stone",
  );
  await evaluate(
    "(() => { const select = document.querySelectorAll('.new-appearance-panel select')[2]; select.value = 'en'; select.dispatchEvent(new Event('change', { bubbles: true })); })()",
  );
  await waitFor(
    "document.documentElement?.lang === 'en' && !!document.querySelector('.new-app-shell')",
    "English reload",
  );
  assert.equal(
    await evaluate("localStorage.getItem('hqlab-monitor-language')"),
    "en",
  );
  await screenshot("dashboard-en.png");
  console.log(`Svelte browser smoke passed. Artifacts: ${artifacts}`);
} finally {
  socket?.close();
  chrome?.kill("SIGTERM");
  server?.kill("SIGTERM");
  if (!process.env.KEEP_BROWSER_ARTIFACTS) {
    rmSync(artifacts, { recursive: true, force: true });
  } else {
    console.log(`Kept browser artifacts: ${artifacts}`);
  }
}
