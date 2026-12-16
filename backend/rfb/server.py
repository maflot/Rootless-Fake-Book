"""Server entrypoint with LAN URL discovery and optional TLS support."""

from __future__ import annotations

import argparse
import socket

import uvicorn

from rfb.config import load_config


def _detect_lan_ip() -> str | None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Does not send packets; asks OS routing table which interface handles outbound LAN/WAN.
        sock.connect(("192.0.2.1", 80))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    finally:
        sock.close()

    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    return None


def _print_startup_banner(host: str, port: int, *, use_tls: bool) -> None:
    scheme = "https" if use_tls else "http"
    raw_host = socket.gethostname().split(".")[0]
    mdns_host = f"{raw_host}.local" if raw_host else None
    lan_ip = _detect_lan_ip()

    print("\nRootless Fake Book (rfb) listening:")
    print(f"  Local:   {scheme}://localhost:{port}")
    if host in ("0.0.0.0", "::"):
        if mdns_host:
            print(f"  mDNS:    {scheme}://{mdns_host}:{port}")
        if lan_ip:
            print(f"  LAN IP:  {scheme}://{lan_ip}:{port}")
    else:
        print(f"  Bound:   {scheme}://{host}:{port}")
    if use_tls:
        print("  TLS:     enabled (microphone/secure context available on LAN)")
    print()


def main(argv: list[str] | None = None) -> int:
    cfg = load_config()
    parser = argparse.ArgumentParser(description="Run the Rootless Fake Book server.")
    parser.add_argument("--host", default=cfg.server.host, help="Bind host (default: 0.0.0.0)")
    parser.add_argument(
        "--port", type=int, default=cfg.server.port, help="Bind port (default: 8420)"
    )
    parser.add_argument(
        "--reload", action="store_true", help="Enable Uvicorn auto-reload for backend dev"
    )
    parser.add_argument(
        "--ssl-certfile",
        default=cfg.server.ssl_certfile or None,
        help="Optional TLS certificate path for LAN HTTPS",
    )
    parser.add_argument(
        "--ssl-keyfile",
        default=cfg.server.ssl_keyfile or None,
        help="Optional TLS private key path for LAN HTTPS",
    )
    args = parser.parse_args(argv)

    use_tls = bool(args.ssl_certfile and args.ssl_keyfile)
    _print_startup_banner(args.host, args.port, use_tls=use_tls)

    uvicorn.run(
        "rfb.app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        ssl_certfile=args.ssl_certfile,
        ssl_keyfile=args.ssl_keyfile,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
