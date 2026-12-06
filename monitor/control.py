"""Gracefully stop only this project's writer; never terminate arbitrary PIDs."""
import argparse
import json
import os
from pathlib import Path
import time


def stop(data, timeout=8):
    lock = data/'collector.lock'
    if not lock.exists():
        return
    (data/'stop.request').write_text('stop', encoding='ascii')
    deadline = time.monotonic()+timeout
    while time.monotonic() < deadline:
        try:
            with open(lock, 'r+b') as f:
                if os.name == 'nt':
                    import msvcrt
                    f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                return
        except OSError:
            time.sleep(0.1)
    raise TimeoutError('Collector did not stop; close it before flashing')


if __name__ == '__main__':
    root=Path(__file__).resolve().parents[1]
    parser=argparse.ArgumentParser()
    parser.add_argument('--config',type=Path,default=root/'config.json')
    args=parser.parse_args()
    config=json.loads(args.config.read_text(encoding='utf-8-sig')) if args.config.exists() else {}
    stop(Path(config.get('data_dir', str(root/'data'))))
    print('Collector stopped or was not running')
