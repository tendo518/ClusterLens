import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import test from "node:test";

const root = fileURLToPath(new URL("../../", import.meta.url));
const read = (path) => readFileSync(`${root}/${path}`, "utf8");

test("Svelte owns the rewritten application shell and preserves the server asset contract", () => {
  assert.match(read("src/main.ts"), /mount\(App,\s*\{ target \}\)/);
  assert.match(read("vite.config.ts"), /@sveltejs\/vite-plugin-svelte/);
  assert.match(read("public/index.html"), /id="app"/);
  assert.match(read("public/index.html"), /src="\/appearance\.js"/);
  assert.match(read("src/svelte/App.svelte"), /<Sidebar/);
  assert.match(read("src/svelte/App.svelte"), /<NodeInspector/);
  assert.match(read("src/svelte/components/HistoryPanel.svelte"), /onExport/);
});
