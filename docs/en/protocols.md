# HTTP protocol

## Authenticated endpoints

| Method | Path | Authentication | Purpose |
| --- | --- | --- | --- |
| `GET` | `/healthz` | none | process liveness |
| `GET` | `/api/overview` | viewer | current node overview |
| `GET` | `/api/runtime` | viewer | version, PID, and release digest |
| `GET` | `/api/history` | viewer | historical aggregates |
| `GET` | `/api/export.csv` | viewer | CSV export |
| `POST` | `/api/node/report` | node | node report |
| `POST` | `/api/agent/report` | node | compatibility report path |
| `POST` | `/mcp` | MCP | Streamable HTTP MCP |

JSON endpoints use `application/json`. Report bodies are limited to 1 MiB. Compressed and chunked request bodies are rejected. GET responses use `Cache-Control: no-store`, `nosniff`, CSP, and frame restrictions.

## Node authentication

The server chooses a node key from the reported `host`. A report cannot declare its own identity. HMAC signatures are calculated as:

```python
message = b"ClusterLens/1\nPOST\n" + path.encode("ascii") + b"\n" + body
signature = hmac.new(token.encode("ascii"), message, "sha256").hexdigest()
header = "ClusterLens-HMAC-SHA256 " + signature
```

Bearer mode uses `Authorization: Bearer <token>`. Each token belongs to one node. HMAC protects identity and integrity, but does not encrypt the connection.

## Reports

Reporters send version 1 JSON. Required fields include `version`, `host`, `report_id`, `collected_at`, `interval`, `system`, and `gpus`. `report_id` is a UUID. `collected_at` must be close to server time, and `interval` must match server policy.

The server rejects duplicate fields, NaN, Infinity, oversized arrays, invalid GPU indexes, invalid PIDs, out-of-order samples, and duplicate reports. A repeated report is acknowledged without adding history. Collection failures make the node offline instead of fabricating zero values.

## History

`/api/history` uses the half-open interval `[start, end)`. The default range is one hour and the maximum is 31 days. Missing values remain `null`. `metrics=storage` exports disk throughput, IOPS, busy time, and temperature fields.

## Errors

- `400` invalid parameters or JSON
- `401` missing or invalid token
- `403` source rejected by the MCP loopback policy
- `404` unknown path
- `405` unsupported method
- `413` request exceeds the size limit
- `415` unsupported content type or encoding
- `500` internal server error
