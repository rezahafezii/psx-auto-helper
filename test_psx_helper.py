import json
import os
import tempfile
import time
import urllib.request

from disk_health import DiskHealthMonitor
from proxy_server import TransferTracker, start_proxy_server
from scanner import DataScanner
from shutdown_timer import AutoShutdownManager
from update_manager import UpdateManager
from web_ui import start_web_ui


def _post_json(url: str, payload: dict) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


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
        shutdown_mgr = AutoShutdownManager(tracker=tracker, dry_run=True)
        update_mgr = UpdateManager(on_target_changed=lambda r: scanner.scan_single_root(r))
        ui_srv = start_web_ui(
            "127.0.0.1",
            18081,
            scanner,
            tracker,
            cfg,
            disk_monitor=disk_monitor,
            shutdown_mgr=shutdown_mgr,
            update_mgr=update_mgr,
        )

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

            # 7. Test Auto-Shutdown Timer (dry_run=True — safe, never shuts down test machine)
            t_res = _post_json("http://127.0.0.1:18081/api/timer/config", {
                "enabled": True, "mode": "after_transfer", "action": "shutdown", "idle_minutes": 1
            })
            assert t_res["ok"] is True
            assert t_res["shutdown"]["enabled"] is True
            # Since a transfer just happened seconds ago, it enters countdown (or waiting if stale)
            assert t_res["shutdown"]["state"] in ("countdown", "waiting", "transferring")
            # Simulate active transfer -> state must move to transferring
            tracker.start_transfer("test-tid", "test.pkg", "x", 1000, "PS5", "UP")
            shutdown_mgr._tick()
            assert shutdown_mgr.get_status()["state"] == "transferring"
            # Finish transfer -> state moves to countdown
            tracker.finish_transfer("test-tid")
            shutdown_mgr._tick()
            assert shutdown_mgr.get_status()["state"] == "countdown"
            # Force countdown deadline into past -> dry_run triggers cleanly
            shutdown_mgr.countdown_end_ts = time.time() - 1
            shutdown_mgr._tick()
            assert shutdown_mgr.get_status()["state"] == "triggered"
            assert shutdown_mgr.triggered_count == 1
            # Cancel timer via API
            c_res = _post_json("http://127.0.0.1:18081/api/timer/cancel", {})
            assert c_res["shutdown"]["enabled"] is False
            assert c_res["shutdown"]["state"] == "off"
            print("[TEST] Auto-Shutdown Timer lifecycle OK (dry_run)")

            # 8. Test Smart Update Manager (PS5 PPSA Safe Overwrite + PS4 CUSA 2-Step Protected Flow)
            src_hdd = os.path.join(tmp, "Source_USB")
            dst_arch = os.path.join(tmp, "Archive_F")
            ps5_dst_dir = os.path.join(dst_arch, "PS5", "SpiderMan2")
            ps4_dst_dir = os.path.join(dst_arch, "PS4", "GOW")
            ps5_src_dir = os.path.join(src_hdd, "PS5_New")
            ps4_src_dir = os.path.join(src_hdd, "PS4_New")
            for d in (ps5_dst_dir, ps4_dst_dir, ps5_src_dir, ps4_src_dir):
                os.makedirs(d, exist_ok=True)

            # Old PS5 on archive (A0100-V0100) vs New PS5 on source USB (A0105-V0100)
            ps5_old_pkg = os.path.join(ps5_dst_dir, "UP9000-PPSA03016_00-MARVELSPIDERMAN2-A0100-V0100_0.pkg")
            ps5_old_json = os.path.join(ps5_dst_dir, "UP9000-PPSA03016_00-MARVELSPIDERMAN2-A0100-V0100.json")
            ps5_new_pkg = os.path.join(ps5_src_dir, "UP9000-PPSA03016_00-MARVELSPIDERMAN2-A0105-V0100_0.pkg")
            ps5_new_json = os.path.join(ps5_src_dir, "UP9000-PPSA03016_00-MARVELSPIDERMAN2-A0105-V0100.json")
            ps5_new_data = b"PS5_NEW_UPDATE_A0105_DATA_" * 1024
            with open(ps5_old_pkg, "wb") as f:
                f.write(b"OLD_PS5_DATA")
            with open(ps5_old_json, "wb") as f:
                f.write(b'{"v":100}')
            with open(ps5_new_pkg, "wb") as f:
                f.write(ps5_new_data)
            with open(ps5_new_json, "wb") as f:
                f.write(b'{"v":105}')

            # PS4 Archive: Base Game (MUST STAY PROTECTED) + Old Update (A0102) vs Source USB New Update (A0108)
            ps4_base_pkg = os.path.join(ps4_dst_dir, "EP9000-CUSA07412_00-00000000GODOFWAR_0.pkg")
            ps4_old_upd = os.path.join(ps4_dst_dir, "EP9000-CUSA07412_00-00000000GODOFWAR-A0102-V0100_0.pkg")
            ps4_old_dp = os.path.join(ps4_dst_dir, "EP9000-CUSA07412_00-00000000GODOFWAR-A0102-V0100-DP.pkg")
            ps4_new_upd = os.path.join(ps4_src_dir, "EP9000-CUSA07412_00-00000000GODOFWAR-A0108-V0100_0.pkg")
            ps4_new_data = b"PS4_NEW_UPDATE_A0108_DATA_" * 1024
            with open(ps4_base_pkg, "wb") as f:
                f.write(b"PROTECTED_BASE_GAME_BYTES")
            with open(ps4_old_upd, "wb") as f:
                f.write(b"OLD_PS4_UPDATE")
            with open(ps4_old_dp, "wb") as f:
                f.write(b"OLD_PS4_DP")
            with open(ps4_new_upd, "wb") as f:
                f.write(ps4_new_data)

            # Scan & Compare via HTTP API
            scan_res = _post_json("http://127.0.0.1:18081/api/updates/scan", {
                "source_path": src_hdd,
                "target_paths": [dst_arch],
            })
            assert scan_res["ok"] is True, f"Update scan failed: {scan_res}"
            items = scan_res["status"]["items"]
            ps5_items = [i for i in items if i["platform"] == "PS5"]
            ps4_items = [i for i in items if i["platform"] == "PS4"]
            assert len(ps5_items) == 1 and ps5_items[0]["new_version"] == "A0105-V0100"
            assert len(ps4_items) == 1 and ps4_items[0]["status"] == "ps4_needs_delete_confirm"
            assert ps4_items[0]["base_files_protected"] == 1
            assert len(ps4_items[0]["old_files"]) == 2

            # Approve PS5 Safe Atomic Overwrite
            ps5_id = ps5_items[0]["id"]
            ap_res = _post_json("http://127.0.0.1:18081/api/updates/ps5/apply", {"item_id": ps5_id})
            assert ap_res["ok"] is True
            for _ in range(50):
                st = update_mgr.get_status()
                if not st["job"]["active"]:
                    break
                time.sleep(0.05)
            assert update_mgr.get_status()["job"]["phase"] == "done"
            dest_new_ps5_pkg = os.path.join(ps5_dst_dir, os.path.basename(ps5_new_pkg))
            assert os.path.exists(dest_new_ps5_pkg)
            with open(dest_new_ps5_pkg, "rb") as f:
                assert f.read() == ps5_new_data, "PS5 copied bytes mismatch!"
            assert not os.path.exists(ps5_old_pkg), "Old PS5 pkg should be removed after verified copy!"
            assert not os.path.exists(ps5_old_json), "Old PS5 json should be removed after verified copy!"
            assert os.path.exists(ps5_new_pkg), "Source USB PS5 file must stay untouched!"
            assert not any(fn.endswith(".psx_tmp") for fn in os.listdir(ps5_dst_dir))
            print("[TEST] PS5 PPSA safe atomic overwrite OK")

            # PS4 Step 2 BEFORE Step 1 must be rejected!
            ps4_id = ps4_items[0]["id"]
            bad_res = _post_json("http://127.0.0.1:18081/api/updates/ps4/transfer", {"item_id": ps4_id})
            assert bad_res["ok"] is False, "PS4 transfer must be blocked until old update deletion is confirmed!"

            # PS4 Step 1: Confirm Delete Old Updates ONLY
            del_res = _post_json("http://127.0.0.1:18081/api/updates/ps4/delete", {"item_id": ps4_id})
            assert del_res["ok"] is True and del_res["deleted_count"] == 2
            assert not os.path.exists(ps4_old_upd) and not os.path.exists(ps4_old_dp)
            assert os.path.exists(ps4_base_pkg), "CRITICAL: PS4 Base Game file MUST NEVER be deleted!"

            # PS4 Step 2: Confirm Transfer New Update
            tr_res = _post_json("http://127.0.0.1:18081/api/updates/ps4/transfer", {"item_id": ps4_id})
            assert tr_res["ok"] is True
            for _ in range(50):
                st = update_mgr.get_status()
                if not st["job"]["active"]:
                    break
                time.sleep(0.05)
            assert update_mgr.get_status()["job"]["phase"] == "done"
            dest_new_ps4 = os.path.join(ps4_dst_dir, os.path.basename(ps4_new_upd))
            assert os.path.exists(dest_new_ps4)
            with open(dest_new_ps4, "rb") as f:
                assert f.read() == ps4_new_data, "PS4 copied bytes mismatch!"
            assert os.path.exists(ps4_base_pkg), "PS4 Base Game still 100% intact!"
            assert os.path.exists(ps4_new_upd), "Source USB PS4 file still untouched!"
            print("[TEST] PS4 CUSA 2-step delete+transfer with Base Game protection OK")

            print("ALL TESTS PASSED!")
        finally:
            shutdown_mgr.stop()
            proxy_srv.shutdown()
            ui_srv.shutdown()


if __name__ == "__main__":
    run_tests()
