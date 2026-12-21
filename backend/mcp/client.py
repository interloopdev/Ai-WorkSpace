"""MCP client: starts the Nexus tool server as a subprocess (stdio) and calls one tool.
C# comparison: a typed HttpClient to an internal service - but the protocol is standard and discoverable."""
import asyncio
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

from backend.config import ROOT, settings
from backend.security.permissions import ToolError


async def _call(name: str, args: dict):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(command=sys.executable, args=["-m", "backend.mcp_servers.nexus_tools_server"],
                                   env={**os.environ, "DATA_DIR": str(settings.data_dir)}, cwd=str(ROOT))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(name, args)
            if result.isError:
                msg = " ".join(getattr(c, "text", "") for c in result.content)
                raise ToolError(f"MCP tool '{name}' failed: {msg}")
            text = " ".join(getattr(c, "text", "") for c in result.content)
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return {"result": text}


def call_tool(name: str, args: dict) -> dict:
    with ThreadPoolExecutor(1) as ex:  # fresh thread => fresh event loop, safe inside FastAPI/LangGraph
        return ex.submit(asyncio.run, _call(name, args)).result(timeout=60)
