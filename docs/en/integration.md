# Integration and releases

## Stable interfaces

External integrations should use only:

- JSON deployment configuration
- the `project_tools` CLI
- `agent.py`
- `release.json`
- the HTTP reporting and query protocol
- `contracts/*.schema.json`

Do not depend on backend Python classes, frontend DOM structure, or SQLite table names.

## Capability description

```bash
python -m project_tools describe
```

The output includes the application name, contract versions, report version, release format, Reporter implementations, GPU providers, node authentication, storage probes, snapshot capability, and MCP transport. The deployer compares the manifest with this capability description during configuration generation.

## Schemas

```bash
just schemas
```

Schemas are exported from runtime Pydantic models. Run schema export and contract tests whenever configuration or report models change.

## Release process

```bash
just prepare-wheels
just build /absolute/releases/clusterlens
```

`release.json` records a SHA-256 digest for every release file. The deployer accepts only matching `server.tar.gz`, `agent.py`, and manifest files. The installer creates an isolated version directory, installs dependencies offline, and runs configuration checks.

## Node compatibility

The Reporter requires only Python 3.6+ and the standard library. The server requires CPython 3.13. Node and server configuration must agree on interval, report path, and authentication policy. When changing HMAC, GPU providers, or storage sources, update the server policy and affected node configuration together.

## Custom probes

A new GPU or storage source should include:

1. Reporter probe and configuration validation
2. Server schema and report validation
3. a `describe` capability field
4. frontend rendering or an explicit unknown-state rule
5. contracts, unit tests, and standalone Reporter tests
6. release manifest and deployer capability checks

Unsupported sources must fail explicitly instead of silently switching to another source.
