import ctypes
import json
import os
import shutil
import string
import subprocess
import threading
import time
from typing import Dict, List, Optional

CREATE_NO_WINDOW = 0x08000000
DRIVE_CDROM = 5

PS_HEALTH_SCRIPT = r"""
$disks = @{}
try {
    Get-PhysicalDisk -ErrorAction Stop | ForEach-Object {
        $id = [string]$_.DeviceId
        $rel = $null
        try { $rel = $_ | Get-StorageReliabilityCounter -ErrorAction SilentlyContinue } catch {}
        $disks[$id] = @{
            DeviceId = $id
            Model = [string]$_.FriendlyName
            MediaType = [string]$_.MediaType
            BusType = [string]$_.BusType
            HealthStatus = [string]$_.HealthStatus
            OperationalStatus = [string]($_.OperationalStatus -join ', ')
            Wear = if ($rel -and $null -ne $rel.Wear) { [int]$rel.Wear } else { $null }
            Temperature = if ($rel -and $null -ne $rel.Temperature -and $rel.Temperature -gt 0) { [int]$rel.Temperature } else { $null }
            ReadErrors = if ($rel -and $null -ne $rel.ReadErrorsUncorrected) { [long]$rel.ReadErrorsUncorrected } else { 0 }
            WriteErrors = if ($rel -and $null -ne $rel.WriteErrorsTotal) { [long]$rel.WriteErrorsTotal } else { 0 }
        }
    }
} catch {}

$vols = @{}
try {
    Get-Volume -ErrorAction SilentlyContinue | Where-Object { $_.DriveLetter } | ForEach-Object {
        $vols[[string]$_.DriveLetter] = [string]$_.FileSystemLabel
    }
} catch {}

$parts = @{}
try {
    Get-Partition -ErrorAction SilentlyContinue | Where-Object { $_.DriveLetter } | ForEach-Object {
        $dl = [string]$_.DriveLetter
        $dn = [string]$_.DiskNumber
        $parts[$dl] = $dn
    }
} catch {}

[PSCustomObject]@{
    disks = $disks
    volumes = $vols
    partitions = $parts
} | ConvertTo-Json -Depth 5 -Compress
"""


def _compute_health(disk_info: Optional[dict]) -> dict:
    if not disk_info:
        return {
            "health_level": "unknown",
            "health_percent": None,
            "health_raw": "Unknown",
            "model": "",
            "media_type": "",
            "bus_type": "",
            "temperature": None,
            "read_errors": 0,
            "write_errors": 0,
        }

    raw = str(disk_info.get("HealthStatus") or "Unknown").strip()
    raw_low = raw.lower()
    wear = disk_info.get("Wear")
    temp = disk_info.get("Temperature")
    read_err = int(disk_info.get("ReadErrors") or 0)
    write_err = int(disk_info.get("WriteErrors") or 0)
    err_total = read_err + write_err

    # Calculate health percentage (real Wear for SSDs, SMART status + errors for HDDs)
    if wear is not None and 0 <= int(wear) <= 100:
        pct = max(0, min(100, 100 - int(wear)))
    elif raw_low == "healthy":
        pct = 100
    elif raw_low == "warning":
        pct = 60
    elif raw_low == "unhealthy":
        pct = 20
    else:
        pct = None

    if pct is not None and err_total > 0:
        penalty = min(65, err_total * 5)
        pct = max(5, pct - penalty)

    # Determine severity level
    if raw_low == "unhealthy" or (pct is not None and pct < 50):
        level = "critical"
    elif raw_low == "warning" or err_total > 0 or (pct is not None and pct < 80):
        level = "warning"
    elif raw_low == "healthy":
        level = "healthy"
    else:
        level = "unknown"

    return {
        "health_level": level,
        "health_percent": pct,
        "health_raw": raw,
        "model": str(disk_info.get("Model") or "").strip(),
        "media_type": str(disk_info.get("MediaType") or "").strip(),
        "bus_type": str(disk_info.get("BusType") or "").strip(),
        "temperature": int(temp) if temp is not None and int(temp) > 0 else None,
        "read_errors": read_err,
        "write_errors": write_err,
    }


def _query_windows_hardware() -> dict:
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", PS_HEALTH_SCRIPT],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        out = (proc.stdout or "").strip()
        if proc.returncode == 0 and out:
            return json.loads(out)
    except Exception:
        pass
    return {"disks": {}, "volumes": {}, "partitions": {}}


class DiskHealthMonitor:
    """On-demand cached Windows drive capacity & SMART health monitor (zero background HDD wakeups)."""

    def __init__(self, cache_ttl: float = 300.0):
        self._lock = threading.RLock()
        self._cache_ttl = cache_ttl
        self._hw_cache: dict = {"disks": {}, "volumes": {}, "partitions": {}}
        self._last_hw_refresh: float = 0.0
        self._is_refreshing: bool = False

    def refresh_async(self, force: bool = False, min_interval: Optional[float] = None):
        ttl = self._cache_ttl if min_interval is None else min_interval
        with self._lock:
            if self._is_refreshing:
                return
            if not force and (time.time() - self._last_hw_refresh) < ttl:
                return
            self._is_refreshing = True

        def _worker():
            hw = _query_windows_hardware()
            with self._lock:
                self._hw_cache = hw
                self._last_hw_refresh = time.time()
                self._is_refreshing = False

        threading.Thread(target=_worker, daemon=True).start()

    def refresh_sync(self):
        hw = _query_windows_hardware()
        with self._lock:
            self._hw_cache = hw
            self._last_hw_refresh = time.time()
            self._is_refreshing = False

    def get_all_pc_drives(self) -> List[dict]:
        """Return capacity (total/used/free) and cached SMART health without spawning PowerShell."""
        with self._lock:
            hw = self._hw_cache
            disks_map: Dict[str, dict] = hw.get("disks") or {}
            vols_map: Dict[str, str] = hw.get("volumes") or {}
            parts_map: Dict[str, str] = hw.get("partitions") or {}

        result: List[dict] = []
        for letter in string.ascii_uppercase:
            root = f"{letter}:\\"
            if os.name == "nt":
                try:
                    dtype = ctypes.windll.kernel32.GetDriveTypeW(root)
                    if dtype in (0, 1, DRIVE_CDROM):
                        continue
                except Exception:
                    pass
            if not os.path.exists(root):
                continue
            try:
                usage = shutil.disk_usage(root)
                total = int(usage.total)
                used = int(usage.used)
                free = int(usage.free)
                used_pct = round((used / total) * 100.0, 1) if total > 0 else 0.0
            except OSError:
                continue

            disk_num = parts_map.get(letter)
            disk_info = disks_map.get(str(disk_num)) if disk_num is not None else None
            health = _compute_health(disk_info)

            result.append({
                "letter": letter,
                "root": root,
                "label": vols_map.get(letter, ""),
                "total_bytes": total,
                "used_bytes": used,
                "free_bytes": free,
                "used_percent": used_pct,
                **health,
            })

        return result
