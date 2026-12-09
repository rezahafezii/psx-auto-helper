import ctypes
import os
import subprocess
import threading
import time
from typing import Optional

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class AutoShutdownManager:
    """
    Watches PS4/PS5 transfer activity and safely shuts down (or sleeps) the PC
    after all active transfers finish and an idle grace period passes with no new requests.
    Also supports a direct manual countdown timer.
    """

    def __init__(self, tracker, dry_run: bool = False):
        self.tracker = tracker
        self.dry_run = dry_run
        self._lock = threading.RLock()
        self._stop_event = threading.Event()

        self.enabled: bool = False
        self.mode: str = "after_transfer"  # "after_transfer" | "countdown"
        self.action: str = "shutdown"      # "shutdown" | "sleep"
        self.idle_minutes: int = 3         # Grace minutes after transfer finishes
        self.countdown_minutes: int = 60   # Manual countdown minutes

        self.state: str = "off"            # "off" | "waiting" | "transferring" | "countdown" | "triggered"
        self.seen_transfer: bool = False
        self._last_seen_activity_ts: float = 0.0
        self.countdown_end_ts: float = 0.0
        self.remaining_seconds: int = 0
        self.last_message: str = ""
        self.triggered_count: int = 0
        self._os_shutdown_issued: bool = False

        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def configure(
        self,
        enabled: Optional[bool] = None,
        mode: Optional[str] = None,
        action: Optional[str] = None,
        idle_minutes: Optional[int] = None,
        countdown_minutes: Optional[int] = None,
    ) -> dict:
        now = time.time()
        with self._lock:
            if mode in ("after_transfer", "countdown"):
                self.mode = mode
            if action in ("shutdown", "sleep"):
                self.action = action
            if idle_minutes is not None:
                self.idle_minutes = max(1, min(120, int(idle_minutes)))
            if countdown_minutes is not None:
                self.countdown_minutes = max(1, min(720, int(countdown_minutes)))

            if enabled is not None:
                new_enabled = bool(enabled)
                if not new_enabled:
                    self._cancel_locked()
                else:
                    self.enabled = True
                    self._os_shutdown_issued = False
                    self.last_message = ""
                    if self.mode == "countdown":
                        self.state = "countdown"
                        self.countdown_end_ts = now + (self.countdown_minutes * 60)
                        self.remaining_seconds = self.countdown_minutes * 60
                    else:
                        active_cnt, last_act = self.tracker.get_activity_info()
                        if active_cnt > 0:
                            self.seen_transfer = True
                            self.state = "transferring"
                            self.countdown_end_ts = 0.0
                            self.remaining_seconds = self.idle_minutes * 60
                        elif last_act > 0 and (now - last_act) <= 30.0:
                            # Transfer was just active seconds ago (e.g. between .pkg parts)
                            self.seen_transfer = True
                            self.state = "countdown"
                            self.countdown_end_ts = last_act + (self.idle_minutes * 60)
                            self.remaining_seconds = max(1, int(round(self.countdown_end_ts - now)))
                        else:
                            self.seen_transfer = False
                            self.state = "waiting"
                            self.countdown_end_ts = 0.0
                            self.remaining_seconds = self.idle_minutes * 60
            elif self.enabled:
                # Re-sync timer parameters if changed while enabled
                if self.mode == "countdown":
                    self.state = "countdown"
                    self.countdown_end_ts = now + (self.countdown_minutes * 60)
                    self.remaining_seconds = self.countdown_minutes * 60
                elif self.state == "countdown":
                    self.countdown_end_ts = now + (self.idle_minutes * 60)
                    self.remaining_seconds = self.idle_minutes * 60
                elif self.state in ("waiting", "transferring"):
                    self.remaining_seconds = self.idle_minutes * 60

            return self.get_status()

    def _cancel_locked(self):
        was_issued = self._os_shutdown_issued
        self.enabled = False
        self.state = "off"
        self.seen_transfer = False
        self.countdown_end_ts = 0.0
        self.remaining_seconds = 0
        self._os_shutdown_issued = False
        if was_issued and not self.dry_run and os.name == "nt":
            try:
                subprocess.Popen(
                    ["shutdown", "/a"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=CREATE_NO_WINDOW,
                )
            except Exception:
                pass

    def cancel(self) -> dict:
        with self._lock:
            self._cancel_locked()
            return self.get_status()

    def _execute_power_action(self, action: str):
        self.triggered_count += 1
        if self.dry_run:
            return
        if os.name != "nt":
            return
        try:
            if action == "sleep":
                ctypes.windll.powrprof.SetSuspendState(0, 1, 0)
            else:
                subprocess.Popen(
                    [
                        "shutdown", "/s", "/t", "15", "/c",
                        "PSX Auto-Helper: PS4/PS5 transfer completed. Shutting down in 15 seconds.",
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=CREATE_NO_WINDOW,
                )
        except Exception as e:
            with self._lock:
                self.last_message = str(e)

    def _tick(self):
        now = time.time()
        trigger_action = None

        with self._lock:
            if not self.enabled or self.state == "triggered":
                return

            if self.mode == "countdown":
                rem = int(round(self.countdown_end_ts - now))
                if rem <= 0:
                    self.remaining_seconds = 0
                    self.state = "triggered"
                    self._os_shutdown_issued = (self.action == "shutdown")
                    trigger_action = self.action
                else:
                    self.remaining_seconds = rem
            else:
                # after_transfer mode
                active_cnt, last_act = self.tracker.get_activity_info()
                if active_cnt > 0:
                    self.seen_transfer = True
                    self.state = "transferring"
                    self.countdown_end_ts = 0.0
                    self.remaining_seconds = self.idle_minutes * 60
                else:
                    # Check if a new transfer started & completed since last tick
                    if not self.seen_transfer and last_act > 0 and (now - last_act) <= 3.0:
                        self.seen_transfer = True

                    if self.seen_transfer:
                        if self.state != "countdown":
                            # Transfer just finished -> start idle grace countdown
                            base_ts = last_act if (last_act > 0 and last_act <= now) else now
                            self._last_seen_activity_ts = last_act
                            self.countdown_end_ts = base_ts + (self.idle_minutes * 60)
                            self.state = "countdown"
                        elif last_act > self._last_seen_activity_ts:
                            # Genuinely new burst of activity happened during grace period -> extend deadline
                            self._last_seen_activity_ts = last_act
                            self.countdown_end_ts = last_act + (self.idle_minutes * 60)

                        rem = int(round(self.countdown_end_ts - now))
                        if rem <= 0:
                            self.remaining_seconds = 0
                            self.state = "triggered"
                            self._os_shutdown_issued = (self.action == "shutdown")
                            trigger_action = self.action
                        else:
                            self.remaining_seconds = rem
                    else:
                        self.state = "waiting"
                        self.remaining_seconds = self.idle_minutes * 60

        if trigger_action:
            self._execute_power_action(trigger_action)

    def _loop(self):
        while not self._stop_event.is_set():
            self._stop_event.wait(1.0)
            if self._stop_event.is_set():
                break
            try:
                self._tick()
            except Exception:
                pass

    def stop(self):
        self._stop_event.set()

    def get_status(self) -> dict:
        with self._lock:
            return {
                "enabled": self.enabled,
                "mode": self.mode,
                "action": self.action,
                "idle_minutes": self.idle_minutes,
                "countdown_minutes": self.countdown_minutes,
                "state": self.state,
                "seen_transfer": self.seen_transfer,
                "remaining_seconds": self.remaining_seconds,
                "last_message": self.last_message,
            }
