import os
import re
import threading
import time
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Tuple

SUPPORTED_EXTS = (".pkg", ".json")

SKIP_DIRS = {
    "$recycle.bin",
    "system volume information",
    "windows",
    "program files",
    "program files (x86)",
    "programdata",
    "appdata",
    ".git",
    "node_modules",
}

RE_TITLE_ID = re.compile(r"(CUSA\d{5}|PPSA\d{5})", re.IGNORECASE)
RE_REGION = re.compile(r"^(EP|UP|HP|JP|KP)\d{4}", re.IGNORECASE)
RE_VERSION = re.compile(r"-(V\d{4})", re.IGNORECASE)
RE_PART = re.compile(r"(_\d+|_sc|DP)\.(pkg|json)$", re.IGNORECASE)


@dataclass
class IndexedFile:
    filename: str
    path: str
    size: int
    root: str
    platform: str       # PS4 / PS5 / Unknown
    region: str         # EP / UP / HP / JP / KP / Unknown
    title_id: str       # CUSA12345 / PPSA12345 / ""
    version: str        # V0100 / ""
    part: str           # _0 / _1 / DP / ""
    ext: str            # .pkg / .json

    def to_dict(self):
        return asdict(self)


def parse_ps_filename(filename: str) -> Tuple[str, str, str, str, str]:
    """Extract (platform, region, title_id, version, part) from a PS4/PS5 filename."""
    title_match = RE_TITLE_ID.search(filename)
    title_id = title_match.group(1).upper() if title_match else ""
    if title_id.startswith("CUSA"):
        platform = "PS4"
    elif title_id.startswith("PPSA"):
        platform = "PS5"
    else:
        platform = "PS5" if filename.lower().endswith(".json") else "Unknown"

    region_match = RE_REGION.match(filename)
    region = region_match.group(1).upper() if region_match else "Unknown"

    ver_match = RE_VERSION.search(filename)
    version = ver_match.group(1).upper() if ver_match else ""

    part_match = RE_PART.search(filename)
    part = part_match.group(1).lower() if part_match else ""

    return platform, region, title_id, version, part


class DataScanner:
    """Strictly Read-Only recursive scanner with Plug & Play drive watcher and on-demand refresh."""

    def __init__(self):
        self._lock = threading.RLock()
        self.by_filename: Dict[str, IndexedFile] = {}
        self.by_title_id: Dict[str, List[IndexedFile]] = {}
        self.path_stats: Dict[str, dict] = {}
        self._files_by_root: Dict[str, List[IndexedFile]] = {}
        self._watched_paths: List[str] = []
        self.last_scan_time: float = 0.0
        self.last_scan_duration: float = 0.0
        self.is_scanning: bool = False
        self._watcher_stop = threading.Event()

    def _scan_one_root(self, root_path: str) -> Tuple[dict, List[IndexedFile]]:
        norm_root = os.path.normpath(root_path)
        if not os.path.exists(norm_root):
            return {
                "path": root_path,
                "online": False,
                "count": 0,
                "ps4": 0,
                "ps5": 0,
            }, []

        found: List[IndexedFile] = []
        ps4_count = 0
        ps5_count = 0

        for dirpath, dirnames, filenames in os.walk(norm_root, topdown=True):
            dirnames[:] = [
                d for d in dirnames
                if d.lower() not in SKIP_DIRS and not d.startswith(".")
            ]
            for fname in filenames:
                lower_name = fname.lower()
                if not lower_name.endswith(SUPPORTED_EXTS):
                    continue
                full_path = os.path.join(dirpath, fname)
                try:
                    size = os.path.getsize(full_path)
                except OSError:
                    continue

                platform, region, title_id, version, part = parse_ps_filename(fname)
                ext = os.path.splitext(lower_name)[1]
                found.append(IndexedFile(
                    filename=fname,
                    path=full_path,
                    size=size,
                    root=root_path,
                    platform=platform,
                    region=region,
                    title_id=title_id,
                    version=version,
                    part=part,
                    ext=ext,
                ))
                if platform == "PS4":
                    ps4_count += 1
                elif platform == "PS5":
                    ps5_count += 1

        stat = {
            "path": root_path,
            "online": True,
            "count": len(found),
            "ps4": ps4_count,
            "ps5": ps5_count,
        }
        return stat, found

    def _rebuild_lookup_tables(self):
        """Rebuild in-memory lookup dicts from per-root file lists (caller holds self._lock)."""
        new_by_filename: Dict[str, IndexedFile] = {}
        new_by_title: Dict[str, List[IndexedFile]] = {}
        for entries in self._files_by_root.values():
            for entry in entries:
                lower_name = entry.filename.lower()
                existing = new_by_filename.get(lower_name)
                if existing is None or entry.size > existing.size:
                    new_by_filename[lower_name] = entry
                if entry.title_id:
                    new_by_title.setdefault(entry.title_id, []).append(entry)
        self.by_filename = new_by_filename
        self.by_title_id = new_by_title

    def scan_paths(self, paths: List[str]) -> dict:
        with self._lock:
            if self.is_scanning:
                return self.get_summary()
            self.is_scanning = True
            self._watched_paths = list(paths)

        t0 = time.time()
        new_stats: Dict[str, dict] = {}
        new_files_by_root: Dict[str, List[IndexedFile]] = {}

        try:
            for root_path in list(paths):
                stat, entries = self._scan_one_root(root_path)
                new_stats[root_path] = stat
                new_files_by_root[root_path] = entries
        finally:
            duration = round(time.time() - t0, 2)
            with self._lock:
                self.path_stats = new_stats
                self._files_by_root = new_files_by_root
                self._rebuild_lookup_tables()
                self.last_scan_time = time.time()
                self.last_scan_duration = duration
                self.is_scanning = False

        return self.get_summary()

    def scan_single_root(self, root_path: str):
        """Incrementally scan only one newly plugged-in drive without touching other drives."""
        t0 = time.time()
        stat, entries = self._scan_one_root(root_path)
        duration = round(time.time() - t0, 2)
        with self._lock:
            if root_path not in self._watched_paths:
                self._watched_paths.append(root_path)
            self.path_stats[root_path] = stat
            self._files_by_root[root_path] = entries
            self._rebuild_lookup_tables()
            self.last_scan_time = time.time()
            self.last_scan_duration = duration

    def mark_root_offline(self, root_path: str):
        """Immediately remove stale entries when an external drive is unplugged."""
        with self._lock:
            self._files_by_root[root_path] = []
            if root_path in self.path_stats:
                self.path_stats[root_path] = {
                    "path": root_path,
                    "online": False,
                    "count": 0,
                    "ps4": 0,
                    "ps5": 0,
                }
            self._rebuild_lookup_tables()

    def refresh_if_stale(self, min_interval: float = 20.0) -> bool:
        """Smart on-demand rescan when a requested file isn't in cache (rate-limited)."""
        with self._lock:
            if self.is_scanning or not self._watched_paths:
                return False
            if (time.time() - self.last_scan_time) < min_interval:
                return False
            paths = list(self._watched_paths)
        self.scan_paths(paths)
        return True

    def start_drive_watcher(self, cfg: dict, get_drives_fn, save_cfg_fn, interval: float = 3.0, on_change_cb=None):
        """Lightweight Plug & Play watcher: checks Windows drive letters every 3s (zero disk wear)."""
        def _loop():
            while not self._watcher_stop.is_set():
                self._watcher_stop.wait(interval)
                if self._watcher_stop.is_set():
                    break
                try:
                    if not cfg.get("auto_detect_drives", True):
                        continue
                    changed = False
                    current_drives = [
                        d for d in get_drives_fn()
                        if not d.upper().startswith("C:")
                    ]
                    excluded = {os.path.normpath(p).lower() for p in cfg.get("excluded_paths", [])}
                    known_norm = {os.path.normpath(p).lower(): p for p in cfg.get("scan_paths", [])}

                    # 1. Detect newly plugged-in external drives
                    for drv in current_drives:
                        norm_d = os.path.normpath(drv).lower()
                        if norm_d in excluded:
                            continue
                        if norm_d not in known_norm:
                            cfg["scan_paths"].append(drv)
                            save_cfg_fn(cfg)
                            self.scan_single_root(drv)
                            changed = True
                        else:
                            orig_key = known_norm[norm_d]
                            stat = self.path_stats.get(orig_key)
                            if stat and not stat.get("online", True):
                                self.scan_single_root(orig_key)
                                changed = True

                    # 2. Detect unplugged drives and clear stale entries immediately
                    for p in list(cfg.get("scan_paths", [])):
                        stat = self.path_stats.get(p)
                        if stat and stat.get("online", False) and not os.path.exists(os.path.normpath(p)):
                            self.mark_root_offline(p)
                            changed = True

                    if changed and on_change_cb:
                        on_change_cb()
                except Exception:
                    pass

        t = threading.Thread(target=_loop, daemon=True)
        t.start()
        return t

    def stop_drive_watcher(self):
        self._watcher_stop.set()

    def find_exact(self, filename: str) -> Optional[IndexedFile]:
        with self._lock:
            return self.by_filename.get(filename.lower())

    def find_version_mismatch(self, requested_filename: str) -> Optional[dict]:
        """If exact file is missing, check if another version of the same Title ID exists locally."""
        platform, region, title_id, req_ver, req_part = parse_ps_filename(requested_filename)
        if not title_id:
            return None

        with self._lock:
            candidates = self.by_title_id.get(title_id, [])
            if not candidates:
                return None

            # Find local versions for this title_id
            local_versions = sorted({c.version for c in candidates if c.version})
            best_local = local_versions[-1] if local_versions else "نامشخص"
            if req_ver and best_local != req_ver:
                return {
                    "title_id": title_id,
                    "platform": platform,
                    "region": region,
                    "local_version": best_local,
                    "requested_version": req_ver,
                    "local_root": candidates[0].root,
                }
            return None

    def get_summary(self) -> dict:
        with self._lock:
            return {
                "total_files": len(self.by_filename),
                "total_titles": len(self.by_title_id),
                "is_scanning": self.is_scanning,
                "last_scan_duration": self.last_scan_duration,
                "drives": list(self.path_stats.values()),
            }
