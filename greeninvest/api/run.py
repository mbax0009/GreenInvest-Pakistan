from __future__ import annotations

import os
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

import uvicorn

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _frontend_source_files(project_root: Path):
    frontend = project_root / "frontend"
    for relative in (
        Path("package.json"),
        Path("pnpm-lock.yaml"),
        Path("pnpm-workspace.yaml"),
        Path("frontend/package.json"),
        Path("frontend/next.config.ts"),
        Path("frontend/tsconfig.json"),
    ):
        candidate = project_root / relative
        if candidate.is_file():
            yield candidate
    for directory in ("app", "components", "lib"):
        source_directory = frontend / directory
        if source_directory.is_dir():
            yield from (path for path in source_directory.rglob("*") if path.is_file())


def frontend_needs_build(project_root: Path = PROJECT_ROOT) -> bool:
    """Return whether the exported public interface is absent or stale."""

    index = project_root / "frontend" / "out" / "index.html"
    if not index.is_file():
        return True
    built_at = index.stat().st_mtime_ns
    return any(
        path.stat().st_mtime_ns > built_at
        for path in _frontend_source_files(project_root)
    )


def _pnpm_command() -> list[str]:
    for name in ("pnpm.cmd", "pnpm"):
        executable = shutil.which(name)
        if executable:
            return [executable]
    for name in ("corepack.cmd", "corepack"):
        executable = shutil.which(name)
        if executable:
            return [executable, "pnpm"]
    raise RuntimeError(
        "Node.js with Corepack is required to build the GreenInvest web interface. "
        "Install Node.js 20 or newer, then run this command again."
    )


def ensure_frontend(project_root: Path = PROJECT_ROOT) -> Path:
    """Build the public interface when a source checkout has no current export."""

    index = project_root / "frontend" / "out" / "index.html"
    if not frontend_needs_build(project_root):
        return index
    if not (project_root / "frontend" / "package.json").is_file():
        raise RuntimeError(
            "This installation does not contain the GreenInvest web source or a "
            "built interface. Use the complete repository or the public website."
        )
    command = _pnpm_command()
    print("Preparing the locked GreenInvest web packages...", flush=True)
    subprocess.run(
        [*command, "install", "--frozen-lockfile"],
        cwd=project_root,
        check=True,
    )
    print("Building the current GreenInvest web interface...", flush=True)
    # Invoke the workspace directly. The root build script starts a plain
    # `pnpm` child, which fails when Corepack is available but its pnpm shim is
    # not on PATH (a common Windows source-download setup).
    subprocess.run(
        [*command, "--filter", "@greeninvest/web", "build"],
        cwd=project_root,
        check=True,
    )
    if not index.is_file():
        raise RuntimeError(
            "The web build completed without creating frontend/out/index.html."
        )
    return index


def runtime_port() -> int:
    """Use the hosting platform port while preserving the local default."""

    return int(os.getenv("PORT", os.getenv("GREENINVEST_PORT", "8000")))


def _port_is_available(host: str, port: int) -> bool:
    bind_host = "127.0.0.1" if host in {"localhost", "::"} else host
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind((bind_host, port))
    except OSError:
        return False
    return True


def available_runtime_port(host: str, preferred_port: int) -> int:
    """Keep explicit hosting ports; locally avoid an unrelated occupied port."""

    if _port_is_available(host, preferred_port):
        return preferred_port
    explicit_port = "PORT" in os.environ or "GREENINVEST_PORT" in os.environ
    if explicit_port:
        raise RuntimeError(
            f"Port {preferred_port} is already in use. Stop that service or choose "
            "another GREENINVEST_PORT."
        )
    for candidate in range(preferred_port + 1, preferred_port + 11):
        if _port_is_available(host, candidate):
            print(
                f"Port {preferred_port} is already in use; using {candidate} instead.",
                flush=True,
            )
            return candidate
    raise RuntimeError(
        f"Ports {preferred_port} through {preferred_port + 10} are already in use."
    )


def _browser_url(host: str, port: int) -> str:
    browser_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    return f"http://{browser_host}:{port}/"


def _open_when_ready(url: str) -> None:
    health_url = f"{url.rstrip('/')}/api/health"
    for _ in range(80):
        try:
            with urllib.request.urlopen(health_url, timeout=0.5) as response:
                if response.status == 200:
                    webbrowser.open(url)
                    return
        except OSError:
            time.sleep(0.25)


def _should_open_browser(host: str) -> bool:
    if os.getenv("GREENINVEST_OPEN_BROWSER", "1") != "1":
        return False
    if os.getenv("GREENINVEST_PUBLIC_MODE") == "1" or os.getenv("CI"):
        return False
    return host in {"127.0.0.1", "localhost", "0.0.0.0", "::"}


def main() -> None:
    try:
        ensure_frontend()
        host = os.getenv("GREENINVEST_HOST", "127.0.0.1")
        port = available_runtime_port(host, runtime_port())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"GreenInvest could not start: {error}") from error

    url = _browser_url(host, port)
    print(f"GreenInvest is starting at {url}", flush=True)
    if _should_open_browser(host):
        threading.Thread(target=_open_when_ready, args=(url,), daemon=True).start()
    uvicorn.run(
        "greeninvest.api.main:app",
        host=host,
        port=port,
        workers=1,
        access_log=os.getenv("GREENINVEST_ACCESS_LOG", "0") == "1",
    )


if __name__ == "__main__":
    main()
