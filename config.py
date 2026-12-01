import ctypes
import json
import os
import socket
import string
import sys
from pathlib import Path

DRIVE_CDROM = 5


def is_usable_drive(root: str) -> bool:
    """Return True if drive exists and is not an optical CD/DVD drive."""
    if os.name == "nt":
        try:
            dtype = ctypes.windll.kernel32.GetDriveTypeW(root)
            if dtype in (0, 1, DRIVE_CDROM):  # UNKNOWN, NO_ROOT_DIR, CDROM
                return False
        except Exception:
            pass
    return os.path.exists(root)

APP_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
CONFIG_FILE = APP_DIR / "config.json"

DEFAULT_CONFIG = {
    "proxy_host": "0.0.0.0",
    "proxy_port": 8080,
    "ui_host": "127.0.0.1",
    "ui_port": 8081,
    "preferred_ip": "192.168.137.1",
    "dns_hint": "108.61.128.158",
    "verify_remote_size": True,
    "auto_detect_drives": True,
    "language": "fa",
    "scan_paths": [],
    "excluded_paths": [],
}


def get_available_windows_drives():
    """Return available non-optical drive roots."""
    drives = []
    for letter in string.ascii_uppercase:
        root = f"{letter}:\\"
        if is_usable_drive(root):
            drives.append(root)
    return drives


def get_local_ips():
    """Detect local IPv4 addresses, prioritizing 192.168.137.1 if present."""
    ips = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if ip not in ips and not ip.startswith("127."):
                ips.append(ip)
    except OSError:
        pass

    if "192.168.137.1" in ips:
        ips.remove("192.168.137.1")
        ips.insert(0, "192.168.137.1")
    return ips


def load_config():
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            merged = {**DEFAULT_CONFIG, **data}
            return merged
        except (OSError, json.JSONDecodeError):
            pass

    cfg = dict(DEFAULT_CONFIG)
    # Auto-select non-C drives on first launch
    all_drives = get_available_windows_drives()
    non_c = [d for d in all_drives if not d.upper().startswith("C:")]
    cfg["scan_paths"] = non_c if non_c else []
    save_config(cfg)
    return cfg


def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
