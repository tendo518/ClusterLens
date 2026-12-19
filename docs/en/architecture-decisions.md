# Architecture decisions

ClusterLens uses four independent boundaries:

1. The Reporter collects local data and sends reports.
2. The server authenticates reports, classifies status, stores history, and serves queries.
3. The frontend reads data only through the HTTP API.
4. Project tools deploy through public CLI commands and release manifests.

The main constraints are:

- Node, web, and MCP credentials are independent.
- Node authentication covers the complete request path and body.
- Unknown measurements remain empty rather than being guessed as zero.
- SQLite report writes and storage extensions use one transaction.
- MCP tools are read-only and explicitly registered.
- Release installation works offline on target nodes.
- GPU and disk permissions are not solved through automatic privilege escalation.

A new feature must update runtime validation, public schemas, capability reporting, release manifests, frontend semantics, and tests together.
