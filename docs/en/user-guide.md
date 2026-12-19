# Web user guide

## Login

Open the server address and enter the viewer token. A viewer token can read the center API but cannot send node reports or authenticate to MCP. The browser stores it in same-origin `localStorage`, not in a cookie.

A controlled launch can use a URL parameter:

```text
https://monitor.example.test/?token=<viewer-token>
```

The page validates the token with one viewer API request, removes `token` from the visible address after success, and then uses the normal login flow. An invalid token keeps the login dialog open. Empty or repeated `token` parameters are rejected. The initial URL can still appear in proxy logs, Referer headers, or screenshots, so prefer the login dialog or a short-lived credential for production.

## Dashboard

The overview shows total nodes, online nodes, warnings, offline nodes, and nodes that have not reported yet. Node cards include CPU, memory, GPU count, utilization, disk utilization, and last-report time. Unknown data renders as `—`.

![Cluster overview](../images/dashboard.png)

## Node inspector

The node inspector groups system, filesystem, block-device, SMART, GPU, and process data. NVML nodes expose temperature, memory, clocks, PCIe, ECC, and performance state. The process table includes GPU-associated PID, user, and memory when permissions allow it.

![Node inspector](../images/node-inspector.png)

The storage section separates filesystem capacity, block-device I/O, and SMART sources. smartd and hwmon observations include their source and observation time.

![Storage inspector](../images/storage-inspector.png)

## History

Choose CPU, memory, GPU, memory usage, or disk I/O in the resource trend panel. Ranges can cover up to 31 days. Missing samples remain gaps rather than being interpolated to zero. Storage history adds IOPS, peak busy time, and maximum disk temperature.

![Storage history](../images/storage-history.png)

## Export

The normal export endpoint is:

```text
GET /api/export.csv
```

Storage export is:

```text
GET /api/export.csv?metrics=storage
```

Exports use a UTF-8 BOM and stable column order for spreadsheet applications. Formula-like node names are escaped.

## Appearance

The page supports system, light, and dark modes plus eight palettes. Slate and stone use lower saturation for longer monitoring sessions. Site configuration controls title, brand, icon, workspace, footer, and defaults. Personal preferences stay in the local browser and do not affect other users.

![Restrained slate palette](../images/palette-slate.png)

## Responsive layout

The node inventory and inspector are designed for narrow screens as well as desktop browsers.

![Mobile node inventory](../images/mobile-servers.png)
