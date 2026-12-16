"""CLI entrypoint for running ``python -m rfb.mcp_server``."""

from __future__ import annotations

import argparse

from rfb.mcp_server.server import create_mcp_server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Rootless Fake Book MCP server (rfb-mcp).")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="MCP transport mode (default: stdio)",
    )
    args = parser.parse_args(argv)

    mcp = create_mcp_server()
    mcp.run(transport=args.transport)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
