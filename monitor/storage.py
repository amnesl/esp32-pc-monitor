"""Minute aggregates: real sample sums/counts/maxima, 30 Moscow calendar dates.

Missing samples stay missing. Statistics are sample-weighted, not averages of
averages. Network byte rates and temperatures are retained as well as load.
"""
from datetime import datetime, timedelta, timezone
import math
from pathlib import Path
import sqlite3

TZ = timezone(timedelta(hours=3), 'Europe/Moscow')
METRICS = ('cpu', 'gpu', 'ram', 'cpu_temp', 'gpu_temp', 'rx', 'tx')


def local_date(ts):
    return datetime.fromtimestamp(ts, TZ).date()


def midnight(day):
    return int(datetime.combine(day, datetime.min.time(), TZ).timestamp())


def cutoff(now, days=30):
    return midnight(local_date(now) - timedelta(days=days - 1))


class History:
    def __init__(self, path):
        if str(path) != ':memory:':
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), timeout=10)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA busy_timeout=10000')
        cols = ','.join(f'{m}_sum REAL NOT NULL DEFAULT 0,{m}_n INTEGER NOT NULL DEFAULT 0,{m}_max REAL' for m in METRICS)
        self.db.execute(f'CREATE TABLE IF NOT EXISTS minutes (ts INTEGER PRIMARY KEY,{cols})')
        self.db.execute('CREATE TABLE IF NOT EXISTS recent (ts INTEGER PRIMARY KEY,cpu REAL,gpu REAL,ram REAL)')
        self.db.commit()
        self.last_pruned_date = None
        self.last_recent_prune = 0

    def add(self, sample):
        now = float(sample['ts'])
        ts = int(now // 60) * 60
        values = [ts]
        cols = ['ts']
        updates = []
        for m in METRICS:
            v = sample.get(m)
            valid = isinstance(v, (int, float)) and math.isfinite(v) and v >= 0
            cols.extend((m+'_sum', m+'_n', m+'_max'))
            values.extend((v if valid else 0, int(valid), v if valid else None))
            updates.extend((f'{m}_sum={m}_sum+excluded.{m}_sum', f'{m}_n={m}_n+excluded.{m}_n',
                            f'{m}_max=CASE WHEN {m}_max IS NULL THEN excluded.{m}_max WHEN excluded.{m}_max IS NULL THEN {m}_max ELSE MAX({m}_max,excluded.{m}_max) END'))
        self.db.execute(f"INSERT INTO minutes ({','.join(cols)}) VALUES ({','.join('?' for _ in values)}) ON CONFLICT(ts) DO UPDATE SET {','.join(updates)}", values)
        recent_values = []
        for m in METRICS[:3]:
            v = sample.get(m)
            recent_values.append(v if isinstance(v, (int, float)) and math.isfinite(v) and 0 <= v <= 100 else None)
        self.db.execute('INSERT OR REPLACE INTO recent VALUES (?,?,?,?)', (int(now), *recent_values))
        if now-self.last_recent_prune >= 60 or now < self.last_recent_prune:
            self.db.execute('DELETE FROM recent WHERE ts < ?', (int(now)-3600,))
            self.last_recent_prune = now
        if self.last_pruned_date != local_date(now):
            self.db.execute('DELETE FROM minutes WHERE ts < ?', (cutoff(now),))
            self.last_pruned_date = local_date(now)
        self.db.commit()

    def query(self, kind, amount, metric, now, bins=120):
        if kind not in ('A', 'S') or not (1 <= bins <= 120):
            raise ValueError('invalid query')
        if kind == 'A' and amount not in (5, 15, 30, 60):
            raise ValueError('invalid minutes')
        if kind == 'S' and not (1 <= amount <= 30):
            raise ValueError('invalid days')
        if metric not in (0, 1, 2):
            raise ValueError('invalid metric')
        start = now - amount * 60 if kind == 'A' else cutoff(now, amount)
        # Minute aggregates whose minute starts before a rolling boundary are
        # excluded: no unrequested earlier samples leak into the graph.
        if kind == 'A':
            raw = self.db.execute('SELECT * FROM recent WHERE ts >= ? AND ts <= ? ORDER BY ts', (start, now)).fetchall()
            rows = [(r[0], *[v for m in r[1:] for v in (m if m is not None else 0, int(m is not None), m)]) for r in raw]
        else:
            rows = self.db.execute('SELECT * FROM minutes WHERE ts >= ? AND ts <= ? ORDER BY ts', (start, now)).fetchall()
        bucket_sums = [[0.0]*3 for _ in range(bins)]
        bucket_counts = [[0]*3 for _ in range(bins)]
        total, count, peak = 0.0, 0, None
        duration = max(1.0, now - start)
        for row in rows:
            # Analytics: oldest on left. Statistics: newest date/time on left.
            fraction = (row[0]-start)/duration if kind == 'A' else (now-row[0])/duration
            i = min(bins-1, max(0, int(fraction*bins)))
            for m in range(3):
                s, n, mx = row[1+m*3:4+m*3]
                bucket_sums[i][m] += s
                bucket_counts[i][m] += n
                if m == metric:
                    total += s; count += n
                    if mx is not None:
                        peak = mx if peak is None else max(peak, mx)
        points = [[bucket_sums[i][m]/bucket_counts[i][m] if bucket_counts[i][m] else None for m in range(3)] for i in range(bins)]
        return {'points': points, 'mean': total/count if count else None, 'max': peak,
                'start': int(start), 'end': int(now), 'count': count}

    def close(self):
        self.db.close()
