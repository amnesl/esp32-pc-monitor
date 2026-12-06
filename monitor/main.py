import argparse
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import time

from .collector import Collector
from .storage import History
from .bridge import Bridge
from .sensor_recovery import SensorRecovery

DEFAULT_DATA = Path(__file__).resolve().parents[1]/'data'


def run():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', type=Path, default=Path(__file__).resolve().parents[1]/'config.json')
    ap.add_argument('--once', action='store_true', help='Read one real sample; do not open USB or record history')
    ap.add_argument('--no-usb', action='store_true', help='Collect history without opening USB')
    args = ap.parse_args()
    config = json.loads(args.config.read_text(encoding='utf-8-sig')) if args.config.exists() else {}
    data = Path(config.get('data_dir', str(DEFAULT_DATA)))
    data.mkdir(parents=True, exist_ok=True)
    collector = Collector(data, config.get('network_interface','Ethernet'))
    if args.once:
        time.sleep(1)
        print(json.dumps(collector.sample(), ensure_ascii=False))
        return
    # One writer per project; a second autorun/manual process exits immediately.
    lock_file = open(data/'collector.lock', 'a+b')
    if os.name == 'nt':
        import msvcrt
        lock_file.seek(0); lock_file.write(b'0'); lock_file.flush(); lock_file.seek(0)
        try:
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return
    logging.basicConfig(level=logging.INFO, handlers=[RotatingFileHandler(data/'monitor.log', maxBytes=1_000_000, backupCount=2, encoding='utf-8')],
                        format='%(asctime)s %(levelname)s %(message)s')
    logging.info('Collector starting; interface=%s', collector.interface)
    stop_file = data/'stop.request'
    stop_file.unlink(missing_ok=True)
    history = History(data/'history.sqlite3')
    bridge = Bridge(config.get('port','COM3'))
    sensor_recovery = SensorRecovery(data)
    next_sample = time.monotonic()
    try:
        while True:
            if stop_file.exists():
                stop_file.unlink(missing_ok=True)
                break
            if time.monotonic() >= next_sample:
                sensor_recovery.poll()
                sample = collector.sample()
                history.add(sample)
                if not args.no_usb:
                    bridge.live(sample)
                next_sample = max(next_sample+1, time.monotonic())
            if not args.no_usb:
                bridge.poll(history, time.time())
            time.sleep(0.02)
    except KeyboardInterrupt:
        logging.info('Stopped')
    finally:
        bridge.close(); history.close(); lock_file.close()


if __name__ == '__main__':
    run()
