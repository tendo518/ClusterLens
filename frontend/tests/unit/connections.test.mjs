import assert from "node:assert/strict";
import test from "node:test";
import {
  DEFAULT_FRONTEND,
  createConnections,
  loadFrontend,
  memoryStorage,
  normalizeBackend,
  parseFrontend,
} from "../../src/connections.ts";
import {
  createAuth,
  AuthError,
  TOKEN_STORAGE_KEY,
  AUTH_REVISION_KEY,
} from "../../src/auth.ts";
import { createApi } from "../../src/api.ts";
import {
  PIN_STORAGE_KEY,
  readPinnedHosts,
  savePinnedHosts,
} from "../../src/preferences.ts";

const PAGE = "https://dashboard.example";
const A = "https://a.example";
const B = "https://b.example";
const config = () =>
  parseFrontend({
    apiBaseUrl: A,
    allowBackendSwitch: true,
    allowedBackendUrls: [A, B],
  });
const authFor = (connections, backend = connections.backend) =>
  createAuth({
    local: connections.storage(connections.local, backend),
    session: connections.storage(connections.session, backend),
    onSharedChange() {},
  });
function login(auth, token) {
  const snapshot = auth.beginLogin(token);
  auth.completeLogin(snapshot);
}

test("runtime configuration is strict, public and canonical", () => {
  assert.deepEqual(parseFrontend({}), DEFAULT_FRONTEND);
  assert.equal(normalizeBackend("HTTPS://A.EXAMPLE:443/"), A);
  assert.equal(normalizeBackend("http://[::1]:80/"), "http://[::1]");
  for (const value of [
    null,
    [],
    { token: "secret" },
    { constructor: 1 },
    JSON.parse('{"__proto__":{}}'),
    { version: true },
    { version: 2 },
    { apiBaseUrl: null },
    { allowBackendSwitch: 1 },
    { allowedBackendUrls: "*" },
    { allowedBackendUrls: [A] },
    { apiBaseUrl: A, allowedBackendUrls: Array(33).fill(A) },
  ])
    assert.throws(() => parseFrontend(value));
  for (const value of [
    "javascript:alert(1)",
    "file:///tmp",
    "https:a.example",
    "https:///a.example",
    "https://user:secret@a.example",
    "https://@a.example",
    "https://a.example/api",
    "https://a.example?token=secret",
    "https://a.example#secret",
    "https://a.example:0",
    "https://a.example:65536",
    "https://a.example\\evil",
    "https://a.example\n",
    "https://%61.example",
    "https://*.example.com",
    "http://127.1",
    "http://2130706433",
    "http://0177.0.0.1",
    "http://0x7f000001",
  ])
    assert.throws(() => normalizeBackend(value), value);
});

test("fixed deployment ignores saved selections and rejects destination changes", () => {
  const local = memoryStorage();
  local().setItem("clusterlens-selected-backend", B);
  const connections = createConnections(
    parseFrontend({ apiBaseUrl: A }),
    PAGE,
    local,
    memoryStorage(),
  );
  assert.equal(connections.backend, A);
  assert.throws(() => connections.select(B));
  assert.throws(
    () =>
      createConnections(
        parseFrontend({ apiBaseUrl: "http://a.example" }),
        PAGE,
        local,
        memoryStorage(),
      ),
    /HTTPS/,
  );
});

test("backend tokens, logout revisions and pins never cross origins", () => {
  const local = memoryStorage(),
    session = memoryStorage();
  local().setItem(TOKEN_STORAGE_KEY, "legacy-token-only-for-page-origin");
  const connections = createConnections(config(), PAGE, local, session);
  const a = authFor(connections, A),
    b = authFor(connections, B);
  assert.equal(a.token, "");
  assert.equal(b.token, "");
  login(a, "viewer-a");
  login(b, "viewer-b");
  savePinnedHosts(connections.storage(local, A), ["same-node-name"]);
  assert.deepEqual(readPinnedHosts(connections.storage(local, B)), []);
  assert.deepEqual(readPinnedHosts(connections.storage(local, A)), [
    "same-node-name",
  ]);
  a.clear();
  b.sync();
  assert.equal(b.token, "viewer-b");
  assert.notEqual(
    connections.key(AUTH_REVISION_KEY, A),
    connections.key(AUTH_REVISION_KEY, B),
  );
  assert.equal(
    local().getItem(TOKEN_STORAGE_KEY),
    "legacy-token-only-for-page-origin",
  );
  assert.equal(connections.key(PIN_STORAGE_KEY, PAGE), PIN_STORAGE_KEY);
});

test("same-origin default preserves existing authentication and pins", () => {
  const local = memoryStorage();
  local().setItem(TOKEN_STORAGE_KEY, "existing-viewer");
  savePinnedHosts(local, ["old-pin"]);
  const connections = createConnections(
    parseFrontend({}),
    PAGE,
    local,
    memoryStorage(),
  );
  assert.equal(authFor(connections).token, "existing-viewer");
  assert.deepEqual(readPinnedHosts(connections.storage(local)), ["old-pin"]);
});

test("selection survives reload, is per tab, and saved addresses contain no tokens", () => {
  const local = memoryStorage(),
    first = memoryStorage(),
    second = memoryStorage();
  const one = createConnections(config(), PAGE, local, first);
  one.select(A);
  const two = createConnections(config(), PAGE, local, second);
  two.select(B);
  assert.equal(createConnections(config(), PAGE, local, first).backend, A);
  assert.equal(createConnections(config(), PAGE, local, second).backend, B);
  assert.equal(
    createConnections(config(), PAGE, local, memoryStorage()).backend,
    B,
  );
  assert.deepEqual(new Set(two.saved()), new Set([A, B]));
  assert.throws(() => two.select("https://untrusted.example"), /白名单/);
  assert.deepEqual(JSON.parse(local().getItem("clusterlens-backends")), [B, A]);
});

test("obsolete or corrupt saved addresses cannot override deployment policy", () => {
  const local = memoryStorage();
  local().setItem("clusterlens-selected-backend", "https://untrusted.example");
  local().setItem(
    "clusterlens-backends",
    JSON.stringify(["https://untrusted.example", "javascript:alert(1)", B]),
  );
  const connections = createConnections(config(), PAGE, local, memoryStorage());
  assert.equal(connections.backend, A);
  assert.deepEqual(connections.saved(), [A, B]);
});

test("blocked storage fails switching safely; session-only selection still works", () => {
  const blocked = () => {
    throw new Error("storage disabled");
  };
  const connections = createConnections(config(), PAGE, blocked, blocked);
  assert.equal(connections.backend, A);
  assert.throws(() => connections.select(B), /存储/);
  const session = memoryStorage();
  createConnections(config(), PAGE, blocked, session).select(B);
  assert.equal(createConnections(config(), PAGE, blocked, session).backend, B);
});

test("only a missing config permits legacy same-origin fallback", async () => {
  let options;
  const missing = await loadFrontend(async (path, init) => {
    assert.equal(path, "/clusterlens-config.json");
    options = init;
    return new Response("", { status: 404 });
  });
  assert.deepEqual(missing, DEFAULT_FRONTEND);
  assert.equal(options.credentials, "omit");
  assert.equal(options.redirect, "error");
  assert.equal(options.headers, undefined);
  for (const response of [
    new Response("gateway error", { status: 502 }),
    new Response("<html>SPA fallback</html>"),
    new Response('{"token":"secret"}'),
    new Response("{}", { headers: { "content-length": "20000" } }),
  ])
    await assert.rejects(loadFrontend(async () => response));
  assert.deepEqual(
    await loadFrontend(async () => new Response(JSON.stringify(config()))),
    config(),
  );
});

test("API targets the selected origin, omits cookies and never follows redirects", async () => {
  const local = memoryStorage(),
    connections = createConnections(config(), PAGE, local, memoryStorage());
  const auth = authFor(connections);
  login(auth, "viewer-a");
  const api = createApi({
    auth,
    baseUrl: A,
    fetch: async (url, options) => {
      assert.equal(url, A + "/api/overview");
      assert.equal(options.headers.Authorization, "Bearer viewer-a");
      assert.equal(options.credentials, "omit");
      assert.equal(options.redirect, "error");
      return Response.json({ hosts: [] });
    },
    onUnauthorized() {
      assert.fail("not unauthorized");
    },
  });
  await api.overview();
  api.dispose();
});

test("disposed API cannot clear auth from a late 401 or publish a late body", async () => {
  for (const lateBody of [false, true]) {
    const connections = createConnections(
        config(),
        PAGE,
        memoryStorage(),
        memoryStorage(),
      ),
      auth = authFor(connections);
    login(auth, "viewer-a");
    let release, entered;
    const ready = new Promise((resolve) => {
      entered = resolve;
    });
    const deferred = new Promise((resolve) => {
      release = resolve;
    });
    const api = createApi({
      auth,
      baseUrl: A,
      fetch: async () => {
        if (lateBody)
          return {
            ok: true,
            status: 200,
            async json() {
              entered();
              return deferred;
            },
          };
        entered();
        return deferred;
      },
      onUnauthorized() {
        assert.fail("stale 401");
      },
    });
    const pending = api.overview();
    await ready;
    api.dispose();
    release(lateBody ? { hosts: [] } : new Response("", { status: 401 }));
    await assert.rejects(pending, AuthError);
    assert.equal(auth.token, "viewer-a");
  }
});

test("config reader bounds streamed bytes without trusting Content-Length", async () => {
  let cancelled = false;
  const stream = new ReadableStream({
    pull(controller) {
      controller.enqueue(new Uint8Array(20000));
    },
    cancel() {
      cancelled = true;
    },
  });
  await assert.rejects(
    loadFrontend(async () => new Response(stream)),
    /过大/,
  );
  assert.equal(cancelled, true);
});

test("a failed isolated login probe does not erase an existing connection", async () => {
  const connections = createConnections(
      config(),
      PAGE,
      memoryStorage(),
      memoryStorage(),
    ),
    persistent = authFor(connections);
  login(persistent, "valid-viewer-a");
  const temporary = memoryStorage(),
    probe = createAuth({
      local: temporary,
      session: memoryStorage(),
      onSharedChange() {},
    });
  probe.beginLogin("wrong-input");
  const api = createApi({
    auth: probe,
    baseUrl: A,
    fetch: async () => new Response("", { status: 401 }),
    onUnauthorized() {},
  });
  await assert.rejects(api.overview(), AuthError);
  persistent.sync();
  assert.equal(persistent.token, "valid-viewer-a");
});
