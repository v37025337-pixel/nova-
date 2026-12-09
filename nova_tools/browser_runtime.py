"""Client for NOVA's authenticated remote Chromium runtime.

The browser is provisioned by browser-runtime (Vercel Sandbox); this module
keeps the Python kernel independent of the browser provider and emits the
existing nova observation document format.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from nova_core.cognition.rawcodec import MAX_BYTES


def _base_url() -> str:
    raw = os.environ.get("NOVA_BROWSER_RUNTIME_URL", "").strip()
    if not raw:
        raise ValueError("NOVA_BROWSER_RUNTIME_URL is required")
    parsed = urlsplit(raw)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError("NOVA_BROWSER_RUNTIME_URL must be an HTTPS origin")
    if parsed.query or parsed.fragment:
        raise ValueError("runtime URL must not contain query or fragment")
    return raw.rstrip("/")


def _request(path: str, payload: dict | None = None, *, authenticated: bool = True) -> dict:
    url = _base_url() + path
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if authenticated:
        secret = os.environ.get("NOVA_BROWSER_BRIDGE_SECRET", "")
        if not secret:
            raise ValueError("NOVA_BROWSER_BRIDGE_SECRET is required")
        headers["Authorization"] = "Bearer " + secret
    request = Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urlopen(request, timeout=125) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", errors="replace")
        raise RuntimeError(f"browser runtime HTTP {exc.code}: {detail}") from exc
    except URLError as exc:
        raise RuntimeError(f"browser runtime connection failed: {exc.reason}") from exc
    if not isinstance(result, dict):
        raise RuntimeError("browser runtime returned a non-object response")
    if not result.get("ok"):
        raise RuntimeError(str(result.get("error", "browser runtime request failed")))
    return result


def health() -> dict:
    return _request("/api/health", authenticated=False)


def bootstrap() -> dict:
    return _request("/api/bootstrap", {})


def inspect(url: str, snapshot_id: str | None = None) -> tuple[dict, dict]:
    snapshot = snapshot_id or os.environ.get("NOVA_BROWSER_SNAPSHOT_ID", "")
    if not snapshot.startswith("snap_"):
        raise ValueError("NOVA_BROWSER_SNAPSHOT_ID or --snapshot-id must contain a valid snapshot id")
    result = _request("/api/browser", {"snapshotId": snapshot, "url": url, "mode": "inspect"})
    if not result.get("dom") or not isinstance(result.get("dom"), str):
        raise RuntimeError("browser runtime returned no DOM")
    dom = result["dom"]
    observation = {
        "source": result.get("url", url),
        "media_type": "text/html",
        "text": dom,
        "sha256": hashlib.sha256(dom.encode("utf-8")).hexdigest(),
        "obtained_at": datetime.now(timezone.utc).isoformat(),
    }
    summary = {
        "ok": True,
        "url": observation["source"],
        "title": result.get("title"),
        "browserVersion": result.get("browserVersion"),
        "domBytes": len(dom.encode("utf-8")),
        "profile": result.get("profile", "ephemeral"),
        "credentialsImported": result.get("credentialsImported", False),
    }
    return observation, summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Connect NOVA to its remote Chromium runtime")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("health", help="check the browser service")
    commands.add_parser("bootstrap", help="install and snapshot the pinned Chromium build")
    page = commands.add_parser("inspect", help="open an HTTPS page and create a NOVA observation")
    page.add_argument("url")
    page.add_argument("--snapshot-id")
    page.add_argument("--output", type=Path, default=Path("browser-observation.json"))
    page.add_argument("--state", type=Path, help="NOVA unified SQLite journal; commit directly into raw cognition")
    args = parser.parse_args(argv)
    try:
        if args.command == "health":
            result = health()
        elif args.command == "bootstrap":
            result = bootstrap()
        else:
            observation, summary = inspect(args.url, args.snapshot_id)
            raw = observation["text"].encode("utf-8")
            if not raw or len(raw) > MAX_BYTES:
                raise ValueError(f"DOM snapshot must be 1..{MAX_BYTES} bytes")
            if args.state:
                from nova_core.cognition.kernel import Kernel
                receipt = {
                    "url": observation["source"],
                    "final_url": observation["source"],
                    "status": 200,
                    "hex": raw.hex(),
                    "sha256": observation["sha256"],
                    "bytes": len(raw),
                    "received_at": observation["obtained_at"],
                    "transport": "browser_chromium",
                    "dns_policy": "browser_sandbox_public_resolution",
                }
                with Kernel(args.state) as kernel:
                    result = {**kernel.observe_browser(receipt), "kernel": kernel.status(), **summary}
            else:
                args.output.write_text(json.dumps(observation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                result = {"status": "OBSERVATION_WRITTEN", "path": str(args.output), **summary}
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(json.dumps({"status": "ERROR", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
