import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from monitor.sensor_recovery import SensorRecovery


class SensorRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name)
        self.recovery = SensorRecovery(self.data)
        self.wall = patch('monitor.sensor_recovery.time.time', return_value=1000)
        self.mono = patch('monitor.sensor_recovery.time.monotonic', return_value=100)
        self.platform = patch('monitor.sensor_recovery.os.name', 'nt')
        self.runner = patch('monitor.sensor_recovery.subprocess.run')
        self.wall.start()
        self.clock = self.mono.start()
        self.platform.start()
        self.run = self.runner.start()
        self.run.return_value.returncode = 0
        for item in (self.wall, self.mono, self.platform, self.runner):
            self.addCleanup(item.stop)

    def install(self):
        (self.data / 'sensor-task-ready.json').write_text('{}')

    def heartbeat(self, age):
        file = self.data / 'cpu-sensor.json'
        file.write_text('{}')
        os.utime(file, (1000 - age, 1000 - age))

    def test_uninstalled_or_fresh_sensor_is_not_started(self):
        self.recovery.poll()
        self.run.assert_not_called()
        self.install()
        self.heartbeat(2)
        self.recovery.poll()
        self.run.assert_not_called()

    def test_missing_or_stale_heartbeat_recovers_with_backoff(self):
        self.install()
        self.recovery.poll()
        self.assertEqual(self.run.call_args.args[0],
                         ['schtasks.exe', '/Run', '/TN', 'ESP32-PC-Monitor-CPU-Sensor'])
        self.heartbeat(20)
        self.clock.return_value = 120
        self.recovery.poll()
        self.assertEqual(self.run.call_count, 1)
        self.clock.return_value = 161
        self.recovery.poll()
        self.assertEqual(self.run.call_count, 2)

    def test_restart_failure_does_not_stop_monitor_or_retry_each_second(self):
        self.install()
        for error in (OSError('unavailable'), subprocess.TimeoutExpired('schtasks', 3)):
            self.recovery.retry_at = 0
            self.run.side_effect = error
            self.recovery.poll()
            attempts = self.run.call_count
            self.recovery.poll()
            self.assertEqual(self.run.call_count, attempts)
