"""Read only counters. NVIDIA via its installed nvidia-smi, CPU temperature via
the optional local LibreHardwareMonitor sensor helper. Missing is never zero.
"""
import json
import math
from pathlib import Path
import shutil
import subprocess
import time

import psutil


def number(text):
    try:
        n = float(text)
        return n if math.isfinite(n) and n >= 0 else None
    except (TypeError, ValueError):
        return None


class Collector:
    def __init__(self, data_dir, interface='Ethernet'):
        self.data_dir = Path(data_dir)
        self.interface = interface
        self.previous = None
        self.smi = shutil.which('nvidia-smi')
        self.last_sensor_check = None
        psutil.cpu_percent(None)

    def cpu_temperature(self, now):
        try:
            p = self.data_dir/'cpu-sensor.json'
            if now-p.stat().st_mtime > 8:
                return None
            data = json.loads(p.read_text(encoding='utf-8-sig'))
            return number(data.get('cpu_temp'))
        except (OSError, ValueError, TypeError):
            return None

    def sample(self):
        now = time.time()
        mono = time.monotonic()
        mem = psutil.virtual_memory()
        gpu = gpu_temp = None
        if self.smi:
            try:
                p = subprocess.run([self.smi, '--id=0', '--query-gpu=utilization.gpu,temperature.gpu', '--format=csv,noheader,nounits'],
                                   capture_output=True, text=True, timeout=1.5,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                if p.returncode == 0:
                    parts = p.stdout.splitlines()[0].split(',')
                    gpu, gpu_temp = number(parts[0]), number(parts[1])
            except (OSError, subprocess.TimeoutExpired, IndexError):
                pass
        counters = psutil.net_io_counters(pernic=True)
        net = counters.get(self.interface)
        rx = tx = None
        if net:
            current = (mono, net.bytes_recv, net.bytes_sent)
            if self.previous:
                dt = mono-self.previous[0]
                if dt > 0 and dt <= 10 and net.bytes_recv >= self.previous[1] and net.bytes_sent >= self.previous[2]:
                    rx = (net.bytes_recv-self.previous[1])/dt
                    tx = (net.bytes_sent-self.previous[2])/dt
            self.previous = current
        else:
            self.previous = None
        return dict(ts=now, cpu=psutil.cpu_percent(None), gpu=gpu, ram=mem.percent,
                    cpu_temp=self.cpu_temperature(now), gpu_temp=gpu_temp,
                    ram_used=mem.used//1048576, ram_total=mem.total//1048576, rx=rx, tx=tx)
