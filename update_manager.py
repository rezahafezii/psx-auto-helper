import os
import re
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Tuple

from scanner import SKIP_DIRS, SUPPORTED_EXTS

COPY_CHUNK_SIZE = 4 * 1024 * 1024  # 4 MB chunks for high-speed USB 3.0 / SATA / NVMe transfer
SAFETY_MARGIN_BYTES = 64 * 1024 * 1024  # 64 MB free-space safety buffer

RE_TITLE_ID = re.compile(r"(CUSA\d{5}|PPSA\d{5})", re.IGNORECASE)
RE_REGION = re.compile(r"^([A-Z]{2})\d{4}", re.IGNORECASE)
RE_CONTENT_ID = re.compile(r"^([A-Z]{2}\d{4}-(?:PPSA|CUSA)\d{5}_\d{2}-[A-Z0-9]+)", re.IGNORECASE)
RE_APP_VER = re.compile(r"-A(\d+)", re.IGNORECASE)
RE_PKG_VER = re.compile(r"-V(\d+)", re.IGNORECASE)
RE_PART = re.compile(r"(_\d+|_sc|-?DP)\.(pkg|json)$", re.IGNORECASE)


@dataclass
class UpdateFileEntry:
    filename: str
    path: str
    dirpath: str
    root: str
    size: int
    mtime: float
    platform: str       # "PS5" | "PS4"
    region: str
    title_id: str
    content_key: str    # Stable identity (ContentID or Platform+Region+TitleID)
    app_ver_str: str    # e.g. "0105" or "0102000" or ""
    pkg_ver_str: str    # e.g. "0100" or ""
    app_ver_num: int
    pkg_ver_num: int
    version_label: str  # e.g. "A0105-V0100"
    part_key: str       # e.g. "_0.pkg", "_sc.pkg", "dp.pkg", ".json"
    is_ps4_update: bool

    def to_public(self) -> dict:
        return {
            "filename": self.filename,
            "path": self.path,
            "size": self.size,
            "version_label": self.version_label,
            "part_key": self.part_key,
            "is_ps4_update": self.is_ps4_update,
        }


def _norm_ver_num(ver_str: str, pad_width: int) -> int:
    if not ver_str:
        return 0
    digits = "".join(ch for ch in ver_str if ch.isdigit())
    if not digits:
        return 0
    # Left-justify with zeros to compare 4-digit (0102) and 7-digit (0102000) Sony versions accurately
    if len(digits) < pad_width:
        digits = digits.ljust(pad_width, "0")
    return int(digits)


def parse_update_file_meta(filename: str) -> Optional[dict]:
    """Parse detailed PlayStation metadata for update comparison."""
    lower = filename.lower()
    if not lower.endswith(SUPPORTED_EXTS):
        return None
    if lower.endswith(".psx_tmp"):
        return None

    t_match = RE_TITLE_ID.search(filename)
    if not t_match:
        return None
    title_id = t_match.group(1).upper()
    platform = "PS5" if title_id.startswith("PPSA") else "PS4"

    r_match = RE_REGION.match(filename)
    region = r_match.group(1).upper() if r_match else "UNK"

    c_match = RE_CONTENT_ID.match(filename)
    content_key = c_match.group(1).upper() if c_match else f"{platform}-{region}-{title_id}"

    a_match = RE_APP_VER.search(filename)
    app_ver_str = a_match.group(1) if a_match else ""
    v_match = RE_PKG_VER.search(filename)
    pkg_ver_str = v_match.group(1) if v_match else ""

    app_ver_num = _norm_ver_num(app_ver_str, 7)
    pkg_ver_num = _norm_ver_num(pkg_ver_str, 4)

    if app_ver_str and pkg_ver_str:
        version_label = f"A{app_ver_str}-V{pkg_ver_str}"
    elif app_ver_str:
        version_label = f"A{app_ver_str}"
    elif pkg_ver_str:
        version_label = f"V{pkg_ver_str}"
    else:
        version_label = "Base"

    ext = os.path.splitext(lower)[1]
    p_match = RE_PART.search(filename)
    if p_match:
        part_raw = p_match.group(1).lower().lstrip("-")
        part_key = f"{part_raw}.{p_match.group(2).lower()}"
    else:
        part_key = ext

    # On PS4, official Sony update packages ALWAYS contain '-Axxxx' (Application Patch Version).
    # Base game packages NEVER contain '-Axxxx', keeping base games 100% protected from deletion.
    is_ps4_update = bool(platform == "PS4" and app_ver_str)

    return {
        "platform": platform,
        "region": region,
        "title_id": title_id,
        "content_key": content_key,
        "app_ver_str": app_ver_str,
        "pkg_ver_str": pkg_ver_str,
        "app_ver_num": app_ver_num,
        "pkg_ver_num": pkg_ver_num,
        "version_label": version_label,
        "part_key": part_key,
        "is_ps4_update": is_ps4_update,
    }


def _scan_root_for_updates(root_path: str) -> List[UpdateFileEntry]:
    norm_root = os.path.normpath(root_path)
    if not os.path.exists(norm_root):
        return []
    entries: List[UpdateFileEntry] = []
    for dirpath, dirnames, filenames in os.walk(norm_root, topdown=True):
        dirnames[:] = [
            d for d in dirnames
            if d.lower() not in SKIP_DIRS and not d.startswith(".")
        ]
        for fname in filenames:
            meta = parse_update_file_meta(fname)
            if not meta:
                continue
            full_path = os.path.join(dirpath, fname)
            try:
                st = os.stat(full_path)
            except OSError:
                continue
            entries.append(UpdateFileEntry(
                filename=fname,
                path=full_path,
                dirpath=dirpath,
                root=root_path,
                size=st.st_size,
                mtime=st.st_mtime,
                **meta,
            ))
    return entries


def _paths_overlap(path_a: str, path_b: str) -> bool:
    a = os.path.normcase(os.path.abspath(path_a)).rstrip("\\/") + os.sep
    b = os.path.normcase(os.path.abspath(path_b)).rstrip("\\/") + os.sep
    return a == b or a.startswith(b) or b.startswith(a)


def _safe_free_bytes(folder: str) -> int:
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return 0


class UpdateManager:
    """
    Smart, user-confirmed PS5 (PPSA) & PS4 (CUSA) Update Manager.
    - Source drive is strictly Read-Only.
    - PS5 (PPSA): Detects newer versions or updated files on source HDD, previews exact files,
      and after explicit user approval performs safe atomic part-by-part copy (.psx_tmp + size verify)
      and replaces the old version cleanly.
    - PS4 (CUSA): Strictly protects Base Game files; shows exact old update files first ->
      Step 1: User confirms deletion of old update files ->
      Step 2: User confirms safe atomic transfer of new update files into the same game folder.
    """

    def __init__(self, on_target_changed=None):
        self._lock = threading.RLock()
        self._op_lock = threading.Lock()
        self._cancel_event = threading.Event()
        self._on_target_changed = on_target_changed

        self.is_scanning: bool = False
        self.last_scan_error: str = ""
        self.source_path: str = ""
        self.target_paths: List[str] = []
        self.up_to_date_count: int = 0
        self.unmatched_source_count: int = 0
        self.last_scan_duration: float = 0.0

        # Active discovered update items keyed by item_id
        self._items: Dict[str, dict] = {}
        self._item_order: List[str] = []

        # Live transfer progress state
        self.job: dict = {
            "active": False,
            "item_id": "",
            "title_id": "",
            "platform": "",
            "phase": "idle",        # "idle" | "deleting" | "copying" | "verifying" | "done" | "cancelled" | "error"
            "current_file": "",
            "files_done": 0,
            "files_total": 0,
            "copied_bytes": 0,
            "total_bytes": 0,
            "percent": 0.0,
            "speed_mbps": 0.0,
            "error": "",
        }

    def scan_compare(self, source_path: str, target_paths: List[str]) -> dict:
        source_path = (source_path or "").strip()
        if not source_path or not os.path.exists(source_path):
            return {"ok": False, "error": "Source path does not exist."}

        clean_targets = []
        for tp in target_paths:
            tp = (tp or "").strip()
            if not tp or not os.path.exists(tp):
                continue
            if _paths_overlap(source_path, tp):
                continue
            if tp not in clean_targets:
                clean_targets.append(tp)

        if not clean_targets:
            return {"ok": False, "error": "No valid destination archive drives selected (source and target cannot be the same)."}

        with self._lock:
            if self.is_scanning or self.job.get("active"):
                return {"ok": False, "error": "Another scan or transfer is currently running."}
            self.is_scanning = True
            self.last_scan_error = ""

        t0 = time.time()
        try:
            src_entries = _scan_root_for_updates(source_path)
            dst_entries: List[UpdateFileEntry] = []
            for tp in clean_targets:
                dst_entries.extend(_scan_root_for_updates(tp))

            # Group source by content_key
            src_by_key: Dict[str, List[UpdateFileEntry]] = {}
            for e in src_entries:
                src_by_key.setdefault(e.content_key, []).append(e)

            # Group destination by content_key, then by dirpath (preferring dir with most files if duplicated)
            dst_by_key: Dict[str, Dict[str, List[UpdateFileEntry]]] = {}
            dst_by_title: Dict[Tuple[str, str], Dict[str, List[UpdateFileEntry]]] = {}
            for e in dst_entries:
                dst_by_key.setdefault(e.content_key, {}).setdefault(e.dirpath, []).append(e)
                dst_by_title.setdefault((e.platform, e.title_id), {}).setdefault(e.dirpath, []).append(e)

            new_items: Dict[str, dict] = {}
            new_order: List[str] = []
            up_to_date = 0
            unmatched = 0

            for content_key, s_files in sorted(src_by_key.items()):
                sample = s_files[0]
                platform = sample.platform

                # Match target folders by exact content_key first, then fallback to (platform, title_id) with same region
                target_dirs = dst_by_key.get(content_key)
                if not target_dirs:
                    cand = dst_by_title.get((platform, sample.title_id), {})
                    filtered = {
                        d: flist for d, flist in cand.items()
                        if flist and flist[0].region == sample.region
                    }
                    target_dirs = filtered if filtered else None

                if not target_dirs:
                    unmatched += 1
                    continue

                # Pick primary destination folder (largest total bytes)
                dest_dir, d_files = max(
                    target_dirs.items(),
                    key=lambda kv: sum(x.size for x in kv[1]),
                )
                dest_root = d_files[0].root

                if platform == "PS5":
                    item = self._analyze_ps5(content_key, s_files, dest_dir, dest_root, d_files)
                    if item is None:
                        up_to_date += 1
                    else:
                        new_items[item["id"]] = item
                        new_order.append(item["id"])
                elif platform == "PS4":
                    item = self._analyze_ps4(content_key, s_files, dest_dir, dest_root, d_files)
                    if item == "up_to_date":
                        up_to_date += 1
                    elif item == "skip_not_update":
                        continue
                    elif isinstance(item, dict):
                        new_items[item["id"]] = item
                        new_order.append(item["id"])

            duration = round(time.time() - t0, 2)
            with self._lock:
                self.source_path = source_path
                self.target_paths = clean_targets
                self._items = new_items
                self._item_order = new_order
                self.up_to_date_count = up_to_date
                self.unmatched_source_count = unmatched
                self.last_scan_duration = duration
                self.is_scanning = False

            return {"ok": True, "status": self.get_status()}
        except Exception as e:
            with self._lock:
                self.last_scan_error = str(e)
                self.is_scanning = False
            return {"ok": False, "error": str(e)}

    def _analyze_ps5(
        self,
        content_key: str,
        s_files: List[UpdateFileEntry],
        dest_dir: str,
        dest_root: str,
        d_files: List[UpdateFileEntry],
    ) -> Optional[dict]:
        # Pick highest version present on Source
        best_src_ver = max((f.app_ver_num, f.pkg_ver_num) for f in s_files)
        best_src_files = [f for f in s_files if (f.app_ver_num, f.pkg_ver_num) == best_src_ver]
        best_src_files.sort(key=lambda f: f.filename.lower())

        best_dst_ver = max((f.app_ver_num, f.pkg_ver_num) for f in d_files)
        dst_by_name = {f.filename.lower(): f for f in d_files}

        if best_src_ver > best_dst_ver:
            reason = "newer_version"
            files_to_copy = best_src_files
            old_to_replace = sorted(d_files, key=lambda f: f.filename.lower())
        elif best_src_ver == best_dst_ver:
            # Check file-by-file if any source file is newer/different size or missing on target
            files_to_copy = []
            old_to_replace = []
            for sf in best_src_files:
                df = dst_by_name.get(sf.filename.lower())
                if df is None:
                    files_to_copy.append(sf)
                elif sf.size != df.size or sf.mtime > (df.mtime + 2.0):
                    files_to_copy.append(sf)
                    old_to_replace.append(df)
            if not files_to_copy:
                return None
            reason = "newer_files"
        else:
            # Destination already has a newer version than source
            return None

        total_copy_bytes = sum(f.size for f in files_to_copy)
        total_old_bytes = sum(f.size for f in old_to_replace)
        largest_part = max((f.size for f in files_to_copy), default=0)
        dest_free = _safe_free_bytes(dest_dir)
        # Safe part-by-part copy needs space for the largest single part OR net size growth
        safe_extra_needed = max(largest_part, max(0, total_copy_bytes - total_old_bytes)) + SAFETY_MARGIN_BYTES
        low_space = dest_free < safe_extra_needed
        enough_if_delete_first = (dest_free + total_old_bytes) >= (total_copy_bytes + SAFETY_MARGIN_BYTES)

        sample = best_src_files[0]
        old_ver_label = max(d_files, key=lambda f: (f.app_ver_num, f.pkg_ver_num)).version_label

        return {
            "id": f"ps5-{uuid.uuid4().hex[:10]}",
            "platform": "PS5",
            "title_id": sample.title_id,
            "region": sample.region,
            "content_key": content_key,
            "source_dir": sample.dirpath,
            "dest_dir": dest_dir,
            "dest_root": dest_root,
            "old_version": old_ver_label,
            "new_version": sample.version_label,
            "reason": reason,
            "status": "ps5_ready",  # "ps5_ready" | "running" | "done" | "cancelled" | "error"
            "base_files_protected": 0,
            "new_files": [f.to_public() for f in files_to_copy],
            "old_files": [f.to_public() for f in old_to_replace],
            "_src_entries": files_to_copy,
            "_old_entries": old_to_replace,
            "total_copy_bytes": total_copy_bytes,
            "total_old_bytes": total_old_bytes,
            "dest_free_bytes": dest_free,
            "low_space": low_space,
            "enough_if_delete_first": enough_if_delete_first,
            "error": "",
        }

    def _analyze_ps4(
        self,
        content_key: str,
        s_files: List[UpdateFileEntry],
        dest_dir: str,
        dest_root: str,
        d_files: List[UpdateFileEntry],
    ):
        src_updates = [f for f in s_files if f.is_ps4_update]
        if not src_updates:
            return "skip_not_update"

        best_src_ver = max((f.app_ver_num, f.pkg_ver_num) for f in src_updates)
        best_src_files = sorted(
            [f for f in src_updates if (f.app_ver_num, f.pkg_ver_num) == best_src_ver],
            key=lambda f: f.filename.lower(),
        )

        dst_base_files = [f for f in d_files if not f.is_ps4_update]
        dst_old_updates = sorted(
            [f for f in d_files if f.is_ps4_update],
            key=lambda f: f.filename.lower(),
        )

        if dst_old_updates:
            best_dst_ver = max((f.app_ver_num, f.pkg_ver_num) for f in dst_old_updates)
            dst_by_name = {f.filename.lower(): f for f in dst_old_updates}
            if best_src_ver < best_dst_ver:
                return "up_to_date"
            if best_src_ver == best_dst_ver:
                all_identical = all(
                    (sf.filename.lower() in dst_by_name
                     and dst_by_name[sf.filename.lower()].size == sf.size
                     and sf.mtime <= dst_by_name[sf.filename.lower()].mtime + 2.0)
                    for sf in best_src_files
                )
                if all_identical:
                    return "up_to_date"
            old_ver_label = max(dst_old_updates, key=lambda f: (f.app_ver_num, f.pkg_ver_num)).version_label
            initial_status = "ps4_needs_delete_confirm"
        else:
            old_ver_label = "None"
            initial_status = "ps4_ready_to_copy"

        total_copy_bytes = sum(f.size for f in best_src_files)
        total_old_bytes = sum(f.size for f in dst_old_updates)
        dest_free = _safe_free_bytes(dest_dir)
        sample = best_src_files[0]

        return {
            "id": f"ps4-{uuid.uuid4().hex[:10]}",
            "platform": "PS4",
            "title_id": sample.title_id,
            "region": sample.region,
            "content_key": content_key,
            "source_dir": sample.dirpath,
            "dest_dir": dest_dir,
            "dest_root": dest_root,
            "old_version": old_ver_label,
            "new_version": sample.version_label,
            "reason": "ps4_update",
            "status": initial_status,  # "ps4_needs_delete_confirm" -> "ps4_old_deleted" -> "running" -> "done"
            "base_files_protected": len(dst_base_files),
            "new_files": [f.to_public() for f in best_src_files],
            "old_files": [f.to_public() for f in dst_old_updates],
            "_src_entries": best_src_files,
            "_old_entries": dst_old_updates,
            "total_copy_bytes": total_copy_bytes,
            "total_old_bytes": total_old_bytes,
            "dest_free_bytes": dest_free,
            "low_space": (dest_free + total_old_bytes) < (total_copy_bytes + SAFETY_MARGIN_BYTES),
            "enough_if_delete_first": (dest_free + total_old_bytes) >= (total_copy_bytes + SAFETY_MARGIN_BYTES),
            "error": "",
        }

    def _safe_copy_one(self, src_path: str, dest_path: str, expected_size: int, copied_before: int, total_bytes: int):
        tmp_path = dest_path + ".psx_tmp"
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

        written = 0
        last_tick = time.time()
        last_bytes = 0

        try:
            with open(src_path, "rb") as fsrc, open(tmp_path, "wb") as fdst:
                while True:
                    if self._cancel_event.is_set():
                        raise InterruptedError("Cancelled by user")
                    buf = fsrc.read(COPY_CHUNK_SIZE)
                    if not buf:
                        break
                    fdst.write(buf)
                    written += len(buf)
                    now = time.time()
                    dt = now - last_tick
                    with self._lock:
                        cur_total = copied_before + written
                        self.job["copied_bytes"] = cur_total
                        if total_bytes > 0:
                            self.job["percent"] = min(99.9, round((cur_total / total_bytes) * 100.0, 1))
                        if dt >= 0.35:
                            self.job["speed_mbps"] = round(((written - last_bytes) / dt) / (1024 * 1024), 1)
                            last_tick = now
                            last_bytes = written
                fdst.flush()
                try:
                    os.fsync(fdst.fileno())
                except OSError:
                    pass

            with self._lock:
                self.job["phase"] = "verifying"

            actual_size = os.path.getsize(tmp_path)
            if actual_size != expected_size:
                raise IOError(f"Size mismatch after copy ({actual_size} != {expected_size})")

            os.replace(tmp_path, dest_path)
            return written
        except Exception:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            raise

    def start_ps5_overwrite(self, item_id: str, delete_old_first: bool = False) -> dict:
        with self._lock:
            item = self._items.get(item_id)
            if not item or item["platform"] != "PS5":
                return {"ok": False, "error": "PS5 update item not found."}
            if self.job.get("active"):
                return {"ok": False, "error": "Another transfer is already in progress."}
            if item["status"] not in ("ps5_ready", "error", "cancelled"):
                return {"ok": False, "error": "Item is not ready for transfer."}

            src_entries: List[UpdateFileEntry] = list(item["_src_entries"])
            old_entries: List[UpdateFileEntry] = list(item["_old_entries"])
            dest_dir = item["dest_dir"]
            dest_root = item["dest_root"]
            total_bytes = sum(f.size for f in src_entries)

            # Check space before starting
            dest_free = _safe_free_bytes(dest_dir)
            if delete_old_first:
                if (dest_free + sum(f.size for f in old_entries)) < total_bytes:
                    return {"ok": False, "error": "Not enough disk space on destination drive even after deleting old files."}
            else:
                largest = max((f.size for f in src_entries), default=0)
                if dest_free < largest:
                    return {"ok": False, "error": "Destination drive does not have enough free space for safe atomic copy. Enable 'Delete old files first' or free up space."}

            self._cancel_event.clear()
            item["status"] = "running"
            item["error"] = ""
            self.job = {
                "active": True,
                "item_id": item_id,
                "title_id": item["title_id"],
                "platform": "PS5",
                "phase": "copying",
                "current_file": "",
                "files_done": 0,
                "files_total": len(src_entries),
                "copied_bytes": 0,
                "total_bytes": total_bytes,
                "percent": 0.0,
                "speed_mbps": 0.0,
                "error": "",
            }

        def _worker():
            with self._op_lock:
                try:
                    # Build lookup of old files by exact lowercase filename AND by part_key
                    old_by_name = {f.filename.lower(): f for f in old_entries}
                    old_by_part: Dict[str, List[UpdateFileEntry]] = {}
                    for f in old_entries:
                        old_by_part.setdefault(f.part_key, []).append(f)

                    removed_paths = set()
                    placed_paths = set()

                    if delete_old_first:
                        with self._lock:
                            self.job["phase"] = "deleting"
                        for of in old_entries:
                            if self._cancel_event.is_set():
                                raise InterruptedError("Cancelled by user")
                            if os.path.exists(of.path):
                                os.remove(of.path)
                                removed_paths.add(os.path.normcase(os.path.abspath(of.path)))

                    copied_so_far = 0
                    for idx, sf in enumerate(src_entries):
                        if self._cancel_event.is_set():
                            raise InterruptedError("Cancelled by user")

                        final_dest = os.path.join(dest_dir, sf.filename)
                        with self._lock:
                            self.job["phase"] = "copying"
                            self.job["current_file"] = sf.filename
                            self.job["files_done"] = idx

                        written = self._safe_copy_one(sf.path, final_dest, sf.size, copied_so_far, total_bytes)
                        copied_so_far += written
                        norm_final = os.path.normcase(os.path.abspath(final_dest))
                        placed_paths.add(norm_final)

                        # Part-by-part immediate cleanup: if a different-named old file had the same part_key
                        # (e.g. A0100_0.pkg superseded by A0105_0.pkg), remove it immediately to free 4GB!
                        if not delete_old_first:
                            matched_old = old_by_part.get(sf.part_key, [])
                            for of in matched_old:
                                norm_old = os.path.normcase(os.path.abspath(of.path))
                                if norm_old != norm_final and norm_old not in removed_paths and os.path.exists(of.path):
                                    os.remove(of.path)
                                    removed_paths.add(norm_old)

                    # Remove any remaining superseded old-version files (e.g., extra old parts)
                    for of in old_entries:
                        norm_old = os.path.normcase(os.path.abspath(of.path))
                        if norm_old not in placed_paths and norm_old not in removed_paths and os.path.exists(of.path):
                            os.remove(of.path)
                            removed_paths.add(norm_old)

                    with self._lock:
                        item["status"] = "done"
                        item["dest_free_bytes"] = _safe_free_bytes(dest_dir)
                        self.job["active"] = False
                        self.job["phase"] = "done"
                        self.job["files_done"] = len(src_entries)
                        self.job["copied_bytes"] = total_bytes
                        self.job["percent"] = 100.0
                        self.job["speed_mbps"] = 0.0

                    if self._on_target_changed:
                        try:
                            self._on_target_changed(dest_root)
                        except Exception:
                            pass

                except InterruptedError:
                    with self._lock:
                        item["status"] = "cancelled"
                        item["error"] = "Cancelled by user"
                        self.job["active"] = False
                        self.job["phase"] = "cancelled"
                        self.job["speed_mbps"] = 0.0
                except Exception as e:
                    with self._lock:
                        item["status"] = "error"
                        item["error"] = str(e)
                        self.job["active"] = False
                        self.job["phase"] = "error"
                        self.job["error"] = str(e)
                        self.job["speed_mbps"] = 0.0

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True}

    def delete_ps4_old_updates(self, item_id: str) -> dict:
        """Step 1 for PS4: User explicitly confirmed deleting ONLY old PS4 update files (never base game)."""
        with self._lock:
            item = self._items.get(item_id)
            if not item or item["platform"] != "PS4":
                return {"ok": False, "error": "PS4 update item not found."}
            if self.job.get("active"):
                return {"ok": False, "error": "Another operation is currently running."}
            if item["status"] != "ps4_needs_delete_confirm":
                return {"ok": False, "error": "Old update files are already deleted or not present."}
            old_entries: List[UpdateFileEntry] = list(item["_old_entries"])
            dest_dir = item["dest_dir"]
            dest_root = item["dest_root"]

        deleted_count = 0
        try:
            for of in old_entries:
                # Hard safety barrier: re-verify this is a PS4 update file and NEVER a Base Game file
                meta = parse_update_file_meta(of.filename)
                if not meta or not meta["is_ps4_update"]:
                    continue
                if os.path.exists(of.path):
                    os.remove(of.path)
                    deleted_count += 1

            with self._lock:
                item["status"] = "ps4_old_deleted"
                item["old_files"] = []
                item["_old_entries"] = []
                item["total_old_bytes"] = 0
                item["dest_free_bytes"] = _safe_free_bytes(dest_dir)
                item["error"] = ""

            if self._on_target_changed:
                try:
                    self._on_target_changed(dest_root)
                except Exception:
                    pass

            return {"ok": True, "deleted_count": deleted_count, "status": self.get_status()}
        except Exception as e:
            with self._lock:
                item["error"] = str(e)
            return {"ok": False, "error": str(e)}

    def start_ps4_transfer(self, item_id: str) -> dict:
        """Step 2 for PS4: User explicitly confirmed transferring the new PS4 update files."""
        with self._lock:
            item = self._items.get(item_id)
            if not item or item["platform"] != "PS4":
                return {"ok": False, "error": "PS4 update item not found."}
            if self.job.get("active"):
                return {"ok": False, "error": "Another transfer is already in progress."}
            if item["status"] not in ("ps4_old_deleted", "ps4_ready_to_copy", "error", "cancelled"):
                return {"ok": False, "error": "Please confirm and delete old PS4 update files first."}

            src_entries: List[UpdateFileEntry] = list(item["_src_entries"])
            dest_dir = item["dest_dir"]
            dest_root = item["dest_root"]
            total_bytes = sum(f.size for f in src_entries)

            if _safe_free_bytes(dest_dir) < total_bytes:
                return {"ok": False, "error": "Not enough free disk space on destination drive."}

            self._cancel_event.clear()
            item["status"] = "running"
            item["error"] = ""
            self.job = {
                "active": True,
                "item_id": item_id,
                "title_id": item["title_id"],
                "platform": "PS4",
                "phase": "copying",
                "current_file": "",
                "files_done": 0,
                "files_total": len(src_entries),
                "copied_bytes": 0,
                "total_bytes": total_bytes,
                "percent": 0.0,
                "speed_mbps": 0.0,
                "error": "",
            }

        def _worker():
            with self._op_lock:
                try:
                    copied_so_far = 0
                    for idx, sf in enumerate(src_entries):
                        if self._cancel_event.is_set():
                            raise InterruptedError("Cancelled by user")
                        final_dest = os.path.join(dest_dir, sf.filename)
                        with self._lock:
                            self.job["phase"] = "copying"
                            self.job["current_file"] = sf.filename
                            self.job["files_done"] = idx
                        written = self._safe_copy_one(sf.path, final_dest, sf.size, copied_so_far, total_bytes)
                        copied_so_far += written

                    with self._lock:
                        item["status"] = "done"
                        item["dest_free_bytes"] = _safe_free_bytes(dest_dir)
                        self.job["active"] = False
                        self.job["phase"] = "done"
                        self.job["files_done"] = len(src_entries)
                        self.job["copied_bytes"] = total_bytes
                        self.job["percent"] = 100.0
                        self.job["speed_mbps"] = 0.0

                    if self._on_target_changed:
                        try:
                            self._on_target_changed(dest_root)
                        except Exception:
                            pass
                except InterruptedError:
                    with self._lock:
                        item["status"] = "cancelled"
                        item["error"] = "Cancelled by user"
                        self.job["active"] = False
                        self.job["phase"] = "cancelled"
                        self.job["speed_mbps"] = 0.0
                except Exception as e:
                    with self._lock:
                        item["status"] = "error"
                        item["error"] = str(e)
                        self.job["active"] = False
                        self.job["phase"] = "error"
                        self.job["error"] = str(e)
                        self.job["speed_mbps"] = 0.0

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True}

    def cancel_job(self) -> dict:
        self._cancel_event.set()
        return {"ok": True}

    def get_status(self) -> dict:
        with self._lock:
            public_items = []
            for iid in self._item_order:
                raw = self._items.get(iid)
                if not raw:
                    continue
                pub = {k: v for k, v in raw.items() if not k.startswith("_")}
                public_items.append(pub)
            return {
                "is_scanning": self.is_scanning,
                "last_scan_error": self.last_scan_error,
                "source_path": self.source_path,
                "target_paths": list(self.target_paths),
                "up_to_date_count": self.up_to_date_count,
                "unmatched_source_count": self.unmatched_source_count,
                "last_scan_duration": self.last_scan_duration,
                "items": public_items,
                "job": dict(self.job),
            }
