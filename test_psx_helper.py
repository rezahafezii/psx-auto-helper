import json
import os
import tempfile
import urllib.request

from disk_health import DiskHealthMonitor
from proxy_server import TransferTracker, start_proxy_server
from scanner import DataScanner
from web_ui import start_web_ui


def run_tests():
    with tempfile.TemporaryDirectory() as tmp:
        # Simulate Drive 1 (root file) and Drive 2 (nested subfolder)
        drive1 = os.path.join(tmp, "Drive_D")
        drive2 = os.path.join(tmp, "Drive_E")
        sub = os.path.join(drive2, "PS5", "UP", "SpiderMan")
        os.makedirs(drive1)
        os.makedirs(sub)

        ps4_file = os.path.join(drive1, "EP0001-CUSA18534_00-GAME-A0100-V0100_0.pkg")
        ps5_file = os.path.join(sub, "UP9000-PPSA01494_00-GAME-A0100-V0102_0.pkg")
        ps5_json = os.path.join(sub, "UP9000-PPSA01494_00-GAME-A0100-V0102.json")

        payload = b"0123456789ABCDEF" * 1024  # 16 KB
        with open(ps4_file, "wb") as f:
            f.write(payload)
        with open(ps5_file, "wb") as f:
            f.write(payload)
        with open(ps5_json, "wb") as f:
            f.write(b'{"pieces": []}')

        scanner = DataScanner()
        summary = scanner.scan_paths([drive1, drive2])
        assert summary["total_files"] == 3, f"Expected 3 files, got {summary}"
        assert scanner.find_exact("EP0001-CUSA18534_00-GAME-A0100-V0100_0.pkg") is not None
        assert scanner.find_exact("UP9000-PPSA01494_00-GAME-A0100-V0102.json") is not None

        # Start proxy & web UI on ephemeral test ports
        tracker = TransferTracker(verify_remote_size=False)
        proxy_srv = start_proxy_server("127.0.0.1", 18080, scanner, tracker, verify_remote_size=False)
        cfg = {
            "proxy_host": "127.0.0.1",
            "proxy_port": 18080,
            "ui_host": "127.0.0.1",
            "ui_port": 18081,
            "preferred_ip": "192.168.137.1",
            "dns_hint": "108.61.128.158",
            "scan_paths": [drive1, drive2],
        }
        disk_monitor = DiskHealthMonitor(cache_ttl=60.0)
        disk_monitor.refresh_sync()
        ui_srv = start_web_ui("127.0.0.1", 18081, scanner, tracker, cfg, disk_monitor=disk_monitor)

        try:
            proxy_handler = urllib.request.ProxyHandler({"http": "http://127.0.0.1:18080"})
            opener = urllib.request.build_opener(proxy_handler)

            # 1. Test full GET via proxy
            url_ok = "http://gs2.ww.prod.dl.playstation.net/pkg/EP0001-CUSA18534_00-GAME-A0100-V0100_0.pkg"
            with opener.open(url_ok, timeout=5) as resp:
                assert resp.status == 200
                data = resp.read()
                assert data == payload, "Payload mismatch on 200 OK!"

            # 2. Test Range (206 Partial Content) via proxy
            req_range = urllib.request.Request(url_ok, headers={"Range": "bytes=10-19"})
            with opener.open(req_range, timeout=5) as resp:
                assert resp.status == 206, f"Expected 206, got {resp.status}"
                assert resp.read() == payload[10:20], "Range bytes mismatch!"

            # 3. Test Version Mismatch (Update Needed) detection
            mismatch = scanner.find_version_mismatch("UP9000-PPSA01494_00-GAME-A0100-V0105_0.pkg")
            assert mismatch is not None, "Expected version mismatch!"
            assert mismatch["local_version"] == "V0102"
            assert mismatch["requested_version"] == "V0105"

            # 4. Test Web UI API, Anti-freeze grouped PSX Log & PC Drive Health
            with urllib.request.urlopen("http://127.0.0.1:18081/api/status", timeout=5) as resp:
                status_data = json.loads(resp.read().decode("utf-8"))
                assert status_data["scanner"]["total_files"] == 3
                assert len(status_data["tracker"]["recent_transfers"]) >= 2
                pc_drives = status_data["pc_drives"]
                assert len(pc_drives) >= 1, "Expected at least 1 PC drive in pc_drives"
                c_drv = pc_drives[0]
                assert c_drv["total_bytes"] > 0 and c_drv["free_bytes"] >= 0
                assert c_drv["health_level"] in ("healthy", "warning", "critical", "unknown")
                print(f"[TEST] Drive {c_drv['root']} | Model: {c_drv['model']} | Health: {c_drv['health_level']} ({c_drv['health_percent']}%) | Total: {round(c_drv['total_bytes']/(1024**3),1)} GB | Free: {round(c_drv['free_bytes']/(1024**3),1)} GB")
                logs = status_data["tracker"]["logs"]
                assert len(logs) == 1, f"Expected 1 grouped log row for duplicate URL, got {len(logs)}"
                assert logs[0]["hits"] == 2, f"Expected hits==2, got {logs[0]['hits']}"
                assert logs[0]["status"] == "local"
                assert status_data["tracker"]["bypass_local"] is False
                assert status_data["tracker"]["offline_mode"] is True

            # 5. Test /api/mode toggle (bypass_local, offline_mode, & language)
            mode_req = urllib.request.Request(
                "http://127.0.0.1:18081/api/mode",
                data=json.dumps({"bypass_local": True, "offline_mode": False, "language": "en"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(mode_req, timeout=5) as resp:
                mode_res = json.loads(resp.read().decode("utf-8"))
                assert mode_res["bypass_local"] is True
                assert mode_res["offline_mode"] is False
                assert mode_res["language"] == "en"
                assert tracker.bypass_local is True
                assert tracker.offline_mode is False

            # Reset bypass mode to False and test smart on-demand discovery of newly added file
            tracker.bypass_local = False
            tracker.offline_mode = True
            new_pkg = os.path.join(drive1, "UP0001-CUSA99999_00-NEWGAME-V0100_0.pkg")
            new_payload = b"NEWFILE_PAYLOAD_1234"
            with open(new_pkg, "wb") as f:
                f.write(new_payload)
            # Force staleness so refresh_if_stale triggers immediately in test
            scanner.last_scan_time = 0.0
            url_new = "http://gs2.ww.prod.dl.playstation.net/pkg/UP0001-CUSA99999_00-NEWGAME-V0100_0.pkg"
            with opener.open(url_new, timeout=5) as resp:
                assert resp.status == 200
                assert resp.read() == new_payload, "Auto-discovered new file payload mismatch!"

            # 6. Test incremental unplug cleanup
            scanner.mark_root_offline(drive1)
            assert scanner.find_exact("UP0001-CUSA99999_00-NEWGAME-V0100_0.pkg") is None
            assert scanner.find_exact("UP9000-PPSA01494_00-GAME-A0100-V0102_0.pkg") is not None

            print("ALL TESTS PASSED!")
        finally:
            proxy_srv.shutdown()
            ui_srv.shutdown()


if __name__ == "__main__":
    run_tests()
