import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

from config import get_available_windows_drives, get_local_ips, load_config, save_config
from disk_health import DiskHealthMonitor
from proxy_server import TransferTracker, start_proxy_server
from scanner import DataScanner
from shutdown_timer import AutoShutdownManager
from update_manager import UpdateManager
from web_ui import start_web_ui


def show_error_box(title: str, message: str):
    """Show a native Windows dialog when running in windowed (--noconsole) mode."""
    try:
        ctypes.windll.user32.MessageBoxW(0, message, title, 0x10)  # MB_ICONERROR
    except Exception:
        print(f"[ERROR] {title}: {message}")


def _find_edge_or_chrome():
    candidates = [
        os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Google", "Chrome", "Application", "chrome.exe"),
        os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Google", "Chrome", "Application", "chrome.exe"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def _get_ico_path() -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    p = base / "ps30.ico"
    if p.exists():
        return str(p)
    p2 = Path(__file__).resolve().parent / "ps30.ico"
    return str(p2) if p2.exists() else ""


def _launch_standalone_window(ui_url: str):
    """
    Launch a true standalone native Windows desktop window (no browser tabs, no URL bar).
    Uses pywebview (WebView2) first, with seamless Edge/Chrome --app standalone window fallback.
    Blocks until the window is closed by the user.
    """
    # 1. Try native Win32 WebView2 window via pywebview
    try:
        import webview

        window = webview.create_window(
            title="PSX Auto-Helper — Powered by RezaHafezi",
            url=ui_url,
            width=1120,
            height=680,
            min_size=(900, 560),
            background_color="#040814",
        )
        ico = _get_ico_path()
        try:
            webview.start(gui="edgechromium", icon=ico if ico else None)
        except TypeError:
            webview.start(gui="edgechromium")
        return
    except Exception:
        pass

    # 2. Seamless standalone desktop app-window fallback via Edge/Chrome --app mode
    browser_exe = _find_edge_or_chrome()
    if browser_exe:
        profile_dir = tempfile.mkdtemp(prefix="psx_auto_helper_win_")
        try:
            proc = subprocess.Popen(
                [
                    browser_exe,
                    f"--app={ui_url}",
                    "--window-size=1120,680",
                    f"--user-data-dir={profile_dir}",
                    "--no-first-run",
                    "--no-default-browser-check",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            proc.wait()
            return
        except Exception:
            pass
        finally:
            shutil.rmtree(profile_dir, ignore_errors=True)

    # 3. Last resort fallback if neither WebView2 nor Edge/Chrome exists
    webbrowser.open(ui_url)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass


def main():
    # Prevent Windows "Please insert a disk into drive X:" popups on empty card readers/optical drives
    if os.name == "nt":
        try:
            ctypes.windll.kernel32.SetErrorMode(0x0001 | 0x8000)
        except Exception:
            pass

    cfg = load_config()
    scanner = DataScanner()
    tracker = TransferTracker(verify_remote_size=cfg.get("verify_remote_size", True))
    disk_monitor = DiskHealthMonitor(cache_ttl=300.0)
    shutdown_mgr = AutoShutdownManager(tracker=tracker)

    def _on_update_target_changed(target_root: str):
        if target_root:
            scanner.scan_single_root(target_root)
        disk_monitor.refresh_async(force=True)

    update_mgr = UpdateManager(on_target_changed=_on_update_target_changed)

    # Start proxy first so port conflicts are reported immediately
    try:
        proxy_srv = start_proxy_server(
            cfg["proxy_host"],
            cfg["proxy_port"],
            scanner,
            tracker,
            verify_remote_size=cfg.get("verify_remote_size", True),
        )
    except OSError as e:
        show_error_box(
            "PSX Auto-Helper — Port Conflict (8080)",
            f"Port {cfg['proxy_port']} is already in use (another instance or classic PSX Download Helper is open).\n"
            f"Please close it and launch PSX Auto-Helper again.\n\n"
            f"پورت {cfg['proxy_port']} در حال حاضر اشغال است (احتمالاً نسخه دیگری از برنامه یا PSX باز است).\n"
            f"لطفاً آن را ببندید و دوباره اجرا کنید.\n\nDetails: {e}",
        )
        sys.exit(1)

    try:
        ui_srv = start_web_ui(
            cfg["ui_host"],
            cfg["ui_port"],
            scanner,
            tracker,
            cfg,
            disk_monitor=disk_monitor,
            shutdown_mgr=shutdown_mgr,
            update_mgr=update_mgr,
        )
    except OSError as e:
        proxy_srv.shutdown()
        show_error_box(
            "PSX Auto-Helper — UI Startup Error",
            f"Cannot start local UI on port {cfg['ui_port']} (another instance may already be running).\n"
            f"امکان راه‌اندازی رابط کاربری روی پورت {cfg['ui_port']} وجود ندارد.\n\nDetails: {e}",
        )
        sys.exit(1)

    # Scan drives & warm up SMART disk health cache asynchronously so window opens instantly
    def _initial_scan():
        disk_monitor.refresh_async(force=True)
        scanner.scan_paths(cfg["scan_paths"])
        scanner.start_drive_watcher(
            cfg,
            get_available_windows_drives,
            save_config,
            interval=3.0,
            on_change_cb=lambda: disk_monitor.refresh_async(force=True),
        )

    threading.Thread(target=_initial_scan, daemon=True).start()

    ui_url = f"http://{cfg['ui_host']}:{cfg['ui_port']}"

    try:
        _launch_standalone_window(ui_url)
    finally:
        shutdown_mgr.stop()
        scanner.stop_drive_watcher()
        proxy_srv.shutdown()
        ui_srv.shutdown()


if __name__ == "__main__":
    main()
