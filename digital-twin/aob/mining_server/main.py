"""MCP server: mining equipment health tools for AssetOpsBench agents.

Run standalone (stdio):   python aob/mining_server/main.py
In AssetOpsBench:         see aob/README.md (copy to src/servers/mining/).

Requires the ``mcp`` package (1.x as pinned by AssetOpsBench, or 2.x); the tool
logic itself (tools.py) uses only the standard library.
"""

from __future__ import annotations

import logging
import os
import sys

try:                                   # mcp 1.x — the version AssetOpsBench pins
    from mcp.server.fastmcp import FastMCP
except ImportError:                    # mcp 2.x renamed FastMCP to MCPServer
    from mcp.server.mcpserver import MCPServer as FastMCP

try:                       # inside AssetOpsBench: src/servers/mining/
    from . import tools
except ImportError:        # run as a script: uv run /path/to/aob/mining_server/main.py
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import tools  # noqa: E402

logging.basicConfig(level=getattr(logging, os.environ.get("LOG_LEVEL", "WARNING").upper(),
                                  logging.WARNING))

mcp = FastMCP(
    "mining",
    instructions=(
        "Health monitoring for underground mining equipment (LHD loaders and haul trucks): "
        "sensor history, anomaly status and events, remaining-useful-life (RUL) estimates, "
        "a maintenance knowledge base and work orders. Data is a frozen snapshot from a "
        "physics-based simulation; call get_current_time for the scenario's 'now'. "
        "Methane/gas is not monitored by this system."
    ),
)

for fn in tools.TOOLS:
    mcp.tool()(fn)


def main():
    mcp.run()


if __name__ == "__main__":
    main()
