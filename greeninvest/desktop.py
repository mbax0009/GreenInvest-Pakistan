"""Native Windows window for the complete local GreenInvest application."""

from __future__ import annotations

import ctypes
import json
import multiprocessing
import os
import re
import socket
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path

import uvicorn

from greeninvest.api.run import ensure_frontend

OFFICIAL_IMPACT_RECEIVER_URL = "https://greeninvest-pakistan.vercel.app"
_WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{number}" for number in range(1, 10)),
    *(f"LPT{number}" for number in range(1, 10)),
}


class _DesktopServer(uvicorn.Server):
    def install_signal_handlers(self) -> None:
        # The window owns the lifecycle; Uvicorn runs on a background thread.
        return


def _free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def _wait_until_ready(url: str, timeout_seconds: float = 30.0) -> bool:
    deadline = time.monotonic() + timeout_seconds
    health_url = url.rstrip("/") + "/api/health"
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(health_url, timeout=0.5) as response:
                return response.status == 200
        except (OSError, urllib.error.URLError):
            time.sleep(0.1)
    return False


def _run_calculation_smoke(url: str, timeout_seconds: float = 90.0) -> None:
    """Prove the frozen assets, price snapshot and recommendation work together."""

    with urllib.request.urlopen(
        url.rstrip("/") + "/brand/greeninvest-logo-compact.png", timeout=10
    ) as response:
        if response.read(8) != b"\x89PNG\r\n\x1a\n":
            raise RuntimeError("The packaged GreenInvest logo is missing.")
    with urllib.request.urlopen(
        url.rstrip("/") + "/api/pricing", timeout=10
    ) as response:
        catalogue = json.loads(response.read().decode("utf-8"))
    if not catalogue.get("products") or len(catalogue.get("tiers", [])) != 5:
        raise RuntimeError("The packaged equipment pricing snapshot is incomplete.")

    request = urllib.request.Request(
        url.rstrip("/") + "/api/calculations/sync",
        data=json.dumps(
            {
                "config": {
                    "equipment_pricing_mode": "average",
                    "market_snapshot_id": catalogue["snapshot_id"],
                }
            }
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        payload = json.loads(response.read().decode("utf-8"))
    result = payload.get("result") if isinstance(payload, dict) else None
    report = result.get("report") if isinstance(result, dict) else None
    if payload.get("status") != "complete" or not isinstance(report, dict):
        raise RuntimeError(
            "The packaged calculation engine returned no decision report."
        )
    if not report.get("candidate_counts") or not report.get("decision"):
        raise RuntimeError("The packaged decision report is incomplete.")


def _desktop_environment() -> None:
    """Use private, bounded defaults appropriate for one local consumer."""

    values = {
        "GREENINVEST_PUBLIC_MODE": "1",
        "GREENINVEST_MEMORY_PROFILE": "lean",
        "GREENINVEST_OPEN_BROWSER": "0",
        "GREENINVEST_ACCESS_LOG": "0",
        "GREENINVEST_CALCULATION_WORKERS": "1",
        "GREENINVEST_MAX_ACTIVE_JOBS": "2",
        "GREENINVEST_MAX_COMPLETED_JOBS": "1",
        "GREENINVEST_MAX_RESULT_CACHE": "1",
        "GREENINVEST_JOB_TTL_SECONDS": "600",
        "GREENINVEST_RESULT_TTL_SECONDS": "900",
        # Official releases forward only the documented anonymous impact event and
        # explicitly consenting feedback. Calculations remain entirely local and
        # continue to work offline. Operator builds can override or blank this.
        "GREENINVEST_IMPACT_RECEIVER_URL": OFFICIAL_IMPACT_RECEIVER_URL,
    }
    for key, value in values.items():
        os.environ.setdefault(key, value)


def _safe_download_filename(suggested: str) -> str:
    """Return a Windows-safe filename for a browser-generated download."""

    # Browser download suggestions use Windows separators even when this helper
    # is exercised by Linux CI. Normalize both separator styles before taking
    # the leaf name so traversal-like suggestions cannot become odd filenames.
    leaf = (suggested or "greeninvest-download").replace("\\", "/").rsplit("/", 1)[-1]
    filename = Path(leaf).name
    filename = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", filename).strip(" .")
    if not filename:
        filename = "greeninvest-download"
    stem = Path(filename).stem
    if stem.upper() in _WINDOWS_RESERVED_NAMES:
        filename = f"greeninvest-{filename}"
    if len(filename) > 180:
        suffix = Path(filename).suffix[:20]
        filename = f"{Path(filename).stem[: 180 - len(suffix)]}{suffix}"
    return filename


def _available_download_path(directory: Path, suggested: str) -> Path:
    """Choose a non-overwriting path in the consumer's Downloads folder."""

    filename = _safe_download_filename(suggested)
    candidate = directory / filename
    if not candidate.exists():
        return candidate
    path = Path(filename)
    for number in range(1, 10_000):
        candidate = directory / f"{path.stem} ({number}){path.suffix}"
        if not candidate.exists():
            return candidate
    raise RuntimeError("GreenInvest could not choose a free download filename.")


def _desktop_profile_root(
    app_data_location: str,
    *,
    fallback_home: Path | None = None,
) -> Path:
    """Return the per-user directory used for durable browser state."""

    base = (
        Path(app_data_location)
        if app_data_location
        else (fallback_home or Path.home())
        / "AppData"
        / "Local"
        / "GreenInvest Pakistan"
    )
    return base / "WebProfile"


def _brand_icon_path() -> Path:
    """Return the bundled compact mark used by the native Windows shell."""

    if getattr(sys, "frozen", False):
        bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        return bundle_root / "assets" / "brand" / "greeninvest-logo-compact.png"
    return (
        Path(__file__).resolve().parents[1]
        / "assets"
        / "brand"
        / "greeninvest-logo-compact.png"
    )


def main() -> None:
    """Open GreenInvest and stop its private service when the window closes."""

    multiprocessing.freeze_support()
    _desktop_environment()
    ensure_frontend()

    port = _free_loopback_port()
    url = f"http://127.0.0.1:{port}/"
    server = _DesktopServer(
        uvicorn.Config(
            "greeninvest.api.main:app",
            host="127.0.0.1",
            port=port,
            workers=1,
            access_log=False,
            log_config=None,
            log_level="warning",
        )
    )
    server_thread = threading.Thread(
        target=server.run,
        name="greeninvest-local-server",
        daemon=True,
    )
    server_thread.start()
    if not _wait_until_ready(url):
        server.should_exit = True
        server_thread.join(timeout=5)
        raise RuntimeError("GreenInvest could not start its private local service.")

    try:
        if os.getenv("GREENINVEST_DESKTOP_API_SMOKE_TEST") == "1":
            _run_calculation_smoke(url)
            return

        from PySide6.QtCore import (  # type: ignore[import-not-found]
            QStandardPaths,
            QTimer,
            QUrl,
        )
        from PySide6.QtGui import QColor, QIcon  # type: ignore[import-not-found]
        from PySide6.QtWebEngineCore import (  # type: ignore[import-not-found]
            QWebEnginePage,
            QWebEngineProfile,
        )
        from PySide6.QtWebEngineWidgets import (  # type: ignore[import-not-found]
            QWebEngineView,
        )
        from PySide6.QtWidgets import QApplication  # type: ignore[import-not-found]

        smoke_test = os.getenv("GREENINVEST_DESKTOP_SMOKE_TEST") == "1"
        application = QApplication(sys.argv)
        application.setApplicationDisplayName("GreenInvest Pakistan")
        application.setOrganizationName("GreenInvest Pakistan")
        brand_icon = QIcon(str(_brand_icon_path()))
        application.setWindowIcon(brand_icon)

        window = QWebEngineView()
        window.setWindowTitle("GreenInvest Pakistan")
        window.setWindowIcon(brand_icon)
        window.resize(1440, 920)
        window.setMinimumSize(960, 680)
        window.setStyleSheet("background: #062920;")

        profile_location = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppDataLocation
        )
        profile_root = _desktop_profile_root(profile_location)
        storage_directory = profile_root / "Storage"
        cache_directory = profile_root / "Cache"
        storage_directory.mkdir(parents=True, exist_ok=True)
        cache_directory.mkdir(parents=True, exist_ok=True)

        # A named, disk-backed profile keeps the consumer's latest draft and
        # completed analysis available after closing the app. It remains local
        # to this Windows user and does not persist authentication cookies.
        profile = QWebEngineProfile("GreenInvest", window)
        profile.setPersistentStoragePath(str(storage_directory))
        profile.setCachePath(str(cache_directory))
        profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)
        profile.setHttpCacheMaximumSize(32 * 1024 * 1024)
        profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies
        )

        download_location = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation
        )
        download_directory = (
            Path(download_location) if download_location else Path.home() / "Downloads"
        )
        download_directory.mkdir(parents=True, exist_ok=True)

        def accept_download(download) -> None:
            target = _available_download_path(
                download_directory,
                download.suggestedFileName() or download.downloadFileName(),
            )
            download.setDownloadDirectory(str(target.parent))
            download.setDownloadFileName(target.name)
            download.accept()

        # Qt WebEngine cancels Blob/anchor downloads unless the application
        # explicitly accepts them. GreenInvest exports only local reports,
        # configurations, evidence and CSV files, so save them to Downloads.
        profile.downloadRequested.connect(accept_download)
        page = QWebEnginePage(profile, window)
        page.setBackgroundColor(QColor("#062920"))
        window.setPage(page)

        load_state: dict[str, bool | None] = {"succeeded": None}

        def page_loaded(succeeded: bool) -> None:
            load_state["succeeded"] = succeeded
            if smoke_test:
                hold_seconds = min(
                    15.0,
                    max(
                        0.25,
                        float(
                            os.getenv("GREENINVEST_DESKTOP_SMOKE_HOLD_SECONDS", "0.25")
                        ),
                    ),
                )
                QTimer.singleShot(round(hold_seconds * 1_000), application.quit)

        window.loadFinished.connect(page_loaded)
        window.load(QUrl(url))
        if smoke_test:
            QTimer.singleShot(30_000, application.quit)
        else:
            window.show()

        exit_code = application.exec()
        if exit_code != 0:
            raise RuntimeError(
                f"GreenInvest's desktop window exited with code {exit_code}."
            )
        if smoke_test and load_state["succeeded"] is not True:
            raise RuntimeError(
                "GreenInvest's desktop window could not load the local interface."
            )
    finally:
        server.should_exit = True
        server_thread.join(timeout=10)


def _report_startup_failure(error: Exception) -> None:
    diagnostic = os.getenv("GREENINVEST_DESKTOP_DIAGNOSTIC_LOG")
    if diagnostic:
        Path(diagnostic).write_text(traceback.format_exc(), encoding="utf-8")
        return
    windows = getattr(ctypes, "windll", None)
    user32 = getattr(windows, "user32", None)
    if user32 is not None:
        user32.MessageBoxW(
            0,
            str(error),
            "GreenInvest could not start",
            0x10,
        )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        _report_startup_failure(error)
        raise SystemExit(1) from error
