import { mount } from "svelte";
import App from "./svelte/App.svelte";

const target = document.getElementById("app");
if (!target) throw new Error("Missing Svelte app mount point");
mount(App, { target });
