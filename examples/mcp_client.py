"""Smoke test using the optional official Python MCP client (mcp 1.30)."""

import argparse
import asyncio
import json
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def inspect_cluster(url, token_file):
    target = urlsplit(url)
    if target.scheme != "https" and not (
        target.scheme == "http" and target.hostname in ("127.0.0.1", "::1", "localhost")
    ):
        raise ValueError("非回环地址需要 HTTPS")
    token = token_file.read_text(encoding="ascii").strip()
    async with (
        httpx.AsyncClient(
            headers={"Authorization": "Bearer " + token}, trust_env=False
        ) as http,
        streamable_http_client(url, http_client=http) as (reader, writer, _),
        ClientSession(reader, writer) as session,
    ):
        identity = await session.initialize()
        print("MCP", identity.protocolVersion, identity.serverInfo.name)
        tools = await session.list_tools()
        print(", ".join(tool.name for tool in tools.tools))
        overview = await session.call_tool("cluster_overview", {"limit": 1})
        if overview.isError:
            raise RuntimeError("读取集群状态失败")
        first = overview.structuredContent["hosts"][0]
        for name in ("node_metrics", "metrics_history"):
            result = await session.call_tool(name, {"host": first["name"]})
            if result.isError:
                raise RuntimeError("查询失败 " + name)
            print(json.dumps(result.structuredContent, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8080/mcp")
    parser.add_argument("--token-file", type=Path, required=True)
    args = parser.parse_args()
    asyncio.run(inspect_cluster(args.url, args.token_file))
