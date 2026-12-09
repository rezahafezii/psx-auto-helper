import http.server
import os
import select
import socket
import socketserver
import threading
import time
import urllib.parse
import urllib.request
from typing import Dict, List, Optional

from scanner import DataScanner, SUPPORTED_EXTS, parse_ps_filename

CHUNK_SIZE = 256 * 1024  # 256 KB streaming chunks (low RAM, high LAN speed)
MAX_UNIQUE_LOGS = 300
MAX_SIZE_CACHE = 2000

# Direct HTTP opener (bypasses Windows System Proxy / VPN to prevent infinite proxy loops)
_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class TransferTracker:
    """Tracks live transfers, alerts (update needed / incomplete / missing), and grouped PSX logs."""

    def __init__(self, verify_remote_size: bool = True):
        self._lock = threading.RLock()
        self.active_transfers: Dict[str, dict] = {}
        self.recent_transfers: List[dict] = []
        self.alerts: List[dict] = []
        self._alert_urls: set = set()
        self.remote_size_cache: Dict[str, Optional[int]] = {}
        # Grouped anti-freeze log keyed by URL (ordered newest-updated first)
        self._logs_by_url: Dict[str, dict] = {}
        self._log_order: List[str] = []
        # Runtime mode toggles (no restart needed)
        self.bypass_local: bool = False
        self.offline_mode: bool = not verify_remote_size
        # Activity timestamps for Auto-Shutdown Timer
        self.last_activity_at: float = 0.0
        self._active_remote_data: int = 0

    def note_remote_data_start(self):
        with self._lock:
            self._active_remote_data += 1
            self.last_activity_at = time.time()

    def note_remote_data_tick(self):
        with self._lock:
            self.last_activity_at = time.time()

    def note_remote_data_end(self):
        with self._lock:
            self._active_remote_data = max(0, self._active_remote_data - 1)
            self.last_activity_at = time.time()

    def get_activity_info(self):
        """Return (active_data_transfers_count, last_activity_timestamp)."""
        with self._lock:
            return len(self.active_transfers) + self._active_remote_data, self.last_activity_at

    def start_transfer(self, tid: str, filename: str, path: str, total_bytes: int, platform: str, region: str):
        now = time.time()
        with self._lock:
            self.last_activity_at = now
            self.active_transfers[tid] = {
                "id": tid,
                "filename": filename,
                "path": path,
                "platform": platform,
                "region": region,
                "total_bytes": total_bytes,
                "sent_bytes": 0,
                "speed_mbps": 0.0,
                "percent": 0.0,
                "started_at": now,
                "last_tick": now,
                "last_bytes": 0,
            }

    def update_transfer(self, tid: str, added_bytes: int):
        now = time.time()
        with self._lock:
            self.last_activity_at = now
            t = self.active_transfers.get(tid)
            if not t:
                return
            t["sent_bytes"] += added_bytes
            dt = now - t["last_tick"]
            if dt >= 0.4:
                delta_b = t["sent_bytes"] - t["last_bytes"]
                t["speed_mbps"] = round((delta_b / dt) / (1024 * 1024), 2)
                t["last_tick"] = now
                t["last_bytes"] = t["sent_bytes"]
            if t["total_bytes"] > 0:
                t["percent"] = min(100.0, round((t["sent_bytes"] / t["total_bytes"]) * 100.0, 1))

    def finish_transfer(self, tid: str):
        now = time.time()
        with self._lock:
            self.last_activity_at = now
            t = self.active_transfers.pop(tid, None)
            if t:
                t["percent"] = 100.0
                t["finished_at"] = now
                self.recent_transfers.insert(0, t)
                self.recent_transfers = self.recent_transfers[:15]

    def add_alert(self, kind: str, filename: str, url: str, message: str, meta: Optional[dict] = None):
        """kind: 'update_needed' | 'incomplete_file' | 'missing_file'"""
        with self._lock:
            key = f"{kind}:{url}"
            if key in self._alert_urls:
                return
            self._alert_urls.add(key)
            self.alerts.insert(0, {
                "kind": kind,
                "filename": filename,
                "url": url,
                "message": message,
                "meta": meta or {},
                "time": time.strftime("%H:%M:%S"),
            })
            self.alerts = self.alerts[:100]

    def clear_alerts(self):
        with self._lock:
            self.alerts.clear()
            self._alert_urls.clear()

    def record_log(
        self,
        url: str,
        filename: str,
        status: str,
        is_data: bool,
        platform: str = "",
        region: str = "",
        local_path: str = "",
    ):
        """Record/update a single stable row per URL (anti-freeze, no duplicate spam)."""
        now_str = time.strftime("%H:%M:%S")
        with self._lock:
            existing = self._logs_by_url.get(url)
            if existing is not None:
                existing["hits"] += 1
                existing["status"] = status
                existing["last_time"] = now_str
                if local_path:
                    existing["local_path"] = local_path
                return

            entry = {
                "url": url,
                "filename": filename or url,
                "status": status,  # 'local' | 'online' | 'update_needed' | 'incomplete'
                "is_data": is_data,
                "platform": platform,
                "region": region,
                "local_path": local_path,
                "hits": 1,
                "last_time": now_str,
            }
            self._logs_by_url[url] = entry
            self._log_order.insert(0, url)
            if len(self._log_order) > MAX_UNIQUE_LOGS:
                oldest = self._log_order.pop()
                self._logs_by_url.pop(oldest, None)

    def clear_logs(self):
        with self._lock:
            self._logs_by_url.clear()
            self._log_order.clear()

    def get_snapshot(self) -> dict:
        with self._lock:
            active = list(self.active_transfers.values())
            total_speed = round(sum(t["speed_mbps"] for t in active), 2)
            logs = [self._logs_by_url[u] for u in self._log_order if u in self._logs_by_url]
            return {
                "total_speed_mbps": total_speed,
                "active_transfers": active,
                "recent_transfers": self.recent_transfers[:10],
                "alerts": self.alerts,
                "logs": logs,
                "bypass_local": self.bypass_local,
                "offline_mode": self.offline_mode,
            }


def fetch_remote_content_length(url: str, tracker: TransferTracker) -> Optional[int]:
    """Quick direct HEAD request to verify remote file size (bounded cache, no system proxy loop)."""
    with tracker._lock:
        if url in tracker.remote_size_cache:
            return tracker.remote_size_cache[url]
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "PSX-Auto-Helper/1.0"})
        with _DIRECT_OPENER.open(req, timeout=3) as resp:
            cl = resp.headers.get("Content-Length")
            size = int(cl) if cl and cl.isdigit() else None
    except Exception:
        size = None
    with tracker._lock:
        if len(tracker.remote_size_cache) >= MAX_SIZE_CACHE:
            tracker.remote_size_cache.pop(next(iter(tracker.remote_size_cache)))
        tracker.remote_size_cache[url] = size
    return size


def extract_filename_from_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    return os.path.basename(urllib.parse.unquote(parsed.path))


def parse_range_header(range_header: str, file_size: int):
    """Parse HTTP Range header: 'bytes=start-end' -> (start, end)."""
    if not range_header or not range_header.lower().startswith("bytes="):
        return None
    spec = range_header[6:].split(",")[0].strip()
    if "-" not in spec:
        return None
    start_s, end_s = spec.split("-", 1)
    try:
        if start_s == "":
            suffix = int(end_s)
            start = max(0, file_size - suffix)
            end = file_size - 1
        else:
            start = int(start_s)
            end = int(end_s) if end_s else file_size - 1
    except ValueError:
        return None
    if start < 0 or start >= file_size or end < start:
        return None
    end = min(end, file_size - 1)
    return start, end


class PSXProxyHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    scanner: DataScanner = None
    tracker: TransferTracker = None
    verify_remote_size: bool = True

    def log_message(self, format, *args):
        # Suppress noisy default console logging
        pass

    def _build_full_url(self) -> str:
        if self.path.startswith("http://") or self.path.startswith("https://"):
            return self.path
        host = self.headers.get("Host", "")
        return f"http://{host}{self.path}"

    def do_HEAD(self):
        self._handle_http(method="HEAD")

    def do_GET(self):
        self._handle_http(method="GET")

    def do_POST(self):
        self._handle_http(method="POST")

    def _handle_http(self, method: str = "GET"):
        head_only = (method == "HEAD")
        url = self._build_full_url()
        filename = extract_filename_from_url(url)

        if method in ("GET", "HEAD") and filename.lower().endswith(SUPPORTED_EXTS):
            # Free / Bypass mode: let console download directly via PC's internet
            if self.tracker.bypass_local:
                platform, region, _, _, _ = parse_ps_filename(filename)
                self.tracker.record_log(
                    url=url, filename=filename, status="bypass",
                    is_data=True, platform=platform, region=region,
                )
                self._forward_http(url, method=method, is_data=True)
                return

            entry = self.scanner.find_exact(filename)
            # If missing or stale, do a smart rate-limited refresh to auto-find newly downloaded files
            if entry is None or not os.path.exists(entry.path):
                if self.scanner.refresh_if_stale(min_interval=20.0):
                    entry = self.scanner.find_exact(filename)

            if entry and os.path.exists(entry.path):
                # Optional remote size verification (skipped immediately in Offline Mode)
                if not self.tracker.offline_mode and not head_only:
                    remote_size = fetch_remote_content_length(url, self.tracker)
                    if remote_size is not None and remote_size != entry.size:
                        gb_local = round(entry.size / (1024 ** 3), 2)
                        gb_remote = round(remote_size / (1024 ** 3), 2)
                        self.tracker.add_alert(
                            kind="incomplete_file",
                            filename=filename,
                            url=url,
                            message=f"حجم روی هارد ({gb_local} GB) با سرور سونی ({gb_remote} GB) یکی نیست — احتمال فایل ناقص!",
                            meta={"local_size": entry.size, "remote_size": remote_size, "path": entry.path},
                        )
                        self.tracker.record_log(
                            url=url, filename=filename, status="incomplete",
                            is_data=True, platform=entry.platform, region=entry.region, local_path=entry.path,
                        )
                        # Forward to internet instead of serving a corrupted file
                        self._forward_http(url, method=method, is_data=True)
                        return

                self.tracker.record_log(
                    url=url, filename=filename, status="local",
                    is_data=True, platform=entry.platform, region=entry.region, local_path=entry.path,
                )
                self._serve_local_file(entry, head_only=head_only)
                return
            else:
                # File not found locally — check if it's an update mismatch!
                mismatch = self.scanner.find_version_mismatch(filename)
                if mismatch:
                    self.tracker.add_alert(
                        kind="update_needed",
                        filename=filename,
                        url=url,
                        message=(
                            f"بازی {mismatch['title_id']} ({mismatch['platform']} • {mismatch['region']}) "
                            f"نیاز به آپدیت دارد! روی هارد: {mismatch['local_version']} | درخواستی کنسول: {mismatch['requested_version']}"
                        ),
                        meta=mismatch,
                    )
                    self.tracker.record_log(
                        url=url, filename=filename, status="update_needed",
                        is_data=True, platform=mismatch["platform"], region=mismatch["region"],
                    )
                else:
                    platform, region, title_id, version, _ = parse_ps_filename(filename)
                    self.tracker.add_alert(
                        kind="missing_file",
                        filename=filename,
                        url=url,
                        message=f"فایل روی هیچ‌کدام از هاردها پیدا نشد ({platform} • {region})",
                        meta={"platform": platform, "region": region, "title_id": title_id, "version": version},
                    )
                    self.tracker.record_log(
                        url=url, filename=filename, status="online",
                        is_data=True, platform=platform, region=region,
                    )
        else:
            self.tracker.record_log(url=url, filename=filename, status="online", is_data=False)

        self._forward_http(url, method=method, is_data=filename.lower().endswith(SUPPORTED_EXTS))

    def _serve_local_file(self, entry, head_only: bool = False):
        file_size = os.path.getsize(entry.path)
        range_hdr = self.headers.get("Range")
        byte_range = parse_range_header(range_hdr, file_size) if range_hdr else None

        if range_hdr and byte_range is None:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{file_size}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        if byte_range:
            start, end = byte_range
            length = end - start + 1
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
        else:
            start, end = 0, file_size - 1
            length = file_size
            self.send_response(200)

        content_type = "application/json" if entry.ext == ".json" else "application/octet-stream"
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

        if head_only:
            return

        tid = f"{entry.filename}-{threading.get_ident()}-{int(time.time() * 1000)}"
        self.tracker.start_transfer(tid, entry.filename, entry.path, length, entry.platform, entry.region)
        try:
            with open(entry.path, "rb") as f:
                f.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = f.read(min(CHUNK_SIZE, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
                    self.tracker.update_transfer(tid, len(chunk))
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            self.tracker.finish_transfer(tid)

    def _forward_http(self, url: str, method: str = "GET", is_data: bool = False):
        head_only = (method == "HEAD")
        track_remote = bool(is_data and not head_only and self.tracker)
        if track_remote:
            self.tracker.note_remote_data_start()
        try:
            fwd_headers = {
                k: v for k, v in self.headers.items()
                if k.lower() not in ("proxy-connection", "connection", "keep-alive", "host")
            }
            body = None
            if method == "POST":
                cl = int(self.headers.get("Content-Length", "0") or "0")
                if cl > 0:
                    body = self.rfile.read(cl)
            req = urllib.request.Request(url, data=body, headers=fwd_headers, method=method)
            with _DIRECT_OPENER.open(req, timeout=15) as resp:
                self.send_response(resp.status)
                for k, v in resp.getheaders():
                    if k.lower() not in ("transfer-encoding", "connection"):
                        self.send_header(k, v)
                self.send_header("Connection", "close")
                self.end_headers()
                if not head_only:
                    while True:
                        chunk = resp.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        if track_remote:
                            self.tracker.note_remote_data_tick()
        except Exception as e:
            try:
                self.send_error(502, f"Upstream error: {e}")
            except OSError:
                pass
        finally:
            if track_remote:
                self.tracker.note_remote_data_end()

    def do_CONNECT(self):
        """Tunnel HTTPS traffic transparently so PSN/console connectivity works normally."""
        host_port = self.path.split(":")
        host = host_port[0]
        port = int(host_port[1]) if len(host_port) > 1 else 443
        try:
            upstream = socket.create_connection((host, port), timeout=10)
        except OSError as e:
            self.send_error(502, f"CONNECT failed: {e}")
            return

        self.send_response(200, "Connection Established")
        self.end_headers()

        conns = [self.connection, upstream]
        try:
            while True:
                rlist, _, xlist = select.select(conns, [], conns, 30)
                if xlist or not rlist:
                    break
                for sock in rlist:
                    other = upstream if sock is self.connection else self.connection
                    data = sock.recv(65536)
                    if not data:
                        return
                    other.sendall(data)
        except OSError:
            pass
        finally:
            upstream.close()


class ThreadedTCPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_proxy_server(host: str, port: int, scanner: DataScanner, tracker: TransferTracker, verify_remote_size: bool = True):
    handler_cls = type(
        "BoundPSXProxyHandler",
        (PSXProxyHandler,),
        {
            "scanner": scanner,
            "tracker": tracker,
            "verify_remote_size": verify_remote_size,
        },
    )
    server = ThreadedTCPServer((host, port), handler_cls)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server
