"""Restart the installed CPU sensor task when its heartbeat stops."""
import logging
import os
from pathlib import Path
import subprocess
import time


class SensorRecovery:
    def __init__(self, data):
        self.data = Path(data)
        self.retry_at = 0

    def poll(self):
        if os.name != 'nt' or time.monotonic() < self.retry_at:
            return
        # A standalone collector without the installed task must not launch it.
        if not (self.data / 'sensor-task-ready.json').is_file():
            return
        try:
            age = time.time() - (self.data / 'cpu-sensor.json').stat().st_mtime
            if age <= 8:
                return
        except OSError:
            pass
        self.retry_at = time.monotonic() + 60
        try:
            result = subprocess.run(
                ['schtasks.exe', '/Run', '/TN', 'ESP32-PC-Monitor-CPU-Sensor'],
                capture_output=True, timeout=3,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            logging.warning('CPU sensor heartbeat missing; task restart exit=%s',
                            result.returncode)
        except (OSError, subprocess.TimeoutExpired) as error:
            logging.warning('CPU sensor task restart failed: %s', error)
