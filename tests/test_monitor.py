import json
import tempfile
from pathlib import Path
import random
import time
import unittest
from unittest.mock import patch

from monitor.protocol import encode, decode, fixed, MAX_FRAME
from monitor.storage import History, cutoff, midnight, local_date
from monitor.bridge import Bridge
from monitor.collector import Collector, number

NOW=1796559000  # 2026-12-06, fixed reference for repeatable tests.


def sample(ts, cpu=25, gpu=50, ram=40, **extra):
    return dict(ts=ts,cpu=cpu,gpu=gpu,ram=ram,cpu_temp=55,gpu_temp=60,ram_used=13000,ram_total=32768,rx=1024,tx=2048,**extra)


class ProtocolTests(unittest.TestCase):
    def test_roundtrip(self):
        self.assertEqual(decode(encode('M',1,-1,1000)),['M','1','-1','1000'])

    def test_crc_and_truncation(self):
        data=encode('HELLO',1,'2432')
        with self.assertRaises(ValueError): decode(data[:-1])
        with self.assertRaises(ValueError): decode(data.replace(b'2432',b'2433'))
        with self.assertRaises(ValueError): decode(b'x'*(MAX_FRAME+1)+b'\n')

    def test_fixed_missing(self):
        self.assertEqual(fixed(None),-1)
        self.assertEqual(fixed(48.7),487)
        self.assertEqual(fixed(2048,1/1024),2)

    def test_control_injection(self):
        for field in ('x\ny','x*y','x\ry'):
            with self.assertRaises(ValueError): encode(field)


class HistoryTests(unittest.TestCase):
    def setUp(self): self.h=History(':memory:')
    def tearDown(self): self.h.close()

    def test_calendar_retention(self):
        boundary=cutoff(NOW)
        self.h.add(sample(boundary-60))
        self.h.add(sample(boundary))
        self.h.add(sample(NOW))
        rows=self.h.db.execute('SELECT ts FROM minutes').fetchall()
        self.assertEqual(len(rows),2)
        self.assertTrue(all(r[0]>=boundary for r in rows))

    def test_weighted_mean_and_real_peak(self):
        start=midnight(local_date(NOW))
        for delta,value in [(1,10),(2,30),(61,80)]: self.h.add(sample(start+delta,cpu=value))
        q=self.h.query('S',1,0,NOW)
        self.assertAlmostEqual(q['mean'],40)
        self.assertEqual(q['max'],80)
        self.assertEqual(q['count'],3)

    def test_missing_gpu_is_not_zero(self):
        self.h.add(sample(NOW-1,gpu=None))
        q=self.h.query('S',1,1,NOW)
        self.assertIsNone(q['mean']);self.assertIsNone(q['max'])
        self.assertTrue(all(p[1] is None for p in q['points']))

    def test_recent_seconds_and_direction(self):
        for dt,value in [(240,10),(120,50),(1,90)]:self.h.add(sample(NOW-dt,cpu=value))
        a=self.h.query('A',5,0,NOW)['points']
        self.assertEqual([p[0] for p in a if p[0] is not None],[10,50,90])
        h=History(':memory:')
        try:
            start=midnight(local_date(NOW))
            for ts,value in [(start+60,10),((start+NOW)//2,50),(NOW-1,90)]:h.add(sample(ts,cpu=value))
            s=h.query('S',1,0,NOW)['points']
            self.assertEqual([p[0] for p in s if p[0] is not None],[90,50,10])
        finally:h.close()

    def test_sleep_gaps_and_empty_period(self):
        self.h.add(sample(NOW-60))
        q=self.h.query('A',5,0,NOW)
        self.assertGreater(sum(p[0] is None for p in q['points']),110)
        empty=self.h.query('A',5,0,NOW+3601)
        self.assertIsNone(empty['mean'])

    def test_recent_pruned(self):
        self.h.add(sample(NOW-3700));self.h.add(sample(NOW))
        self.assertEqual(self.h.db.execute('SELECT COUNT(*) FROM recent').fetchone()[0],1)

    def test_range_validation(self):
        for args in [('S',0,0),('S',31,0),('A',7,0),('A',5,3),('x',5,0)]:
            with self.assertRaises(ValueError):self.h.query(*args,NOW)

    def test_restart_retains_records(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'history.db';h=History(path);h.add(sample(NOW));h.close()
            h=History(path);self.assertEqual(h.query('S',1,0,NOW)['count'],1);h.close()

    def test_new_calendar_date_prunes(self):
        t=midnight(local_date(NOW))+86399
        old=cutoff(t)
        self.h.add(sample(old));self.h.add(sample(t));self.h.add(sample(t+2))
        self.assertEqual(self.h.db.execute('SELECT COUNT(*) FROM minutes WHERE ts=?',(old,)).fetchone()[0],0)

    def test_nan_ignored(self):
        self.h.add(sample(NOW,cpu=float('nan')))
        self.assertIsNone(self.h.query('S',1,0,NOW)['mean'])


class FakeSerial:
    def __init__(self,**kw): self.incoming=bytearray();self.sent=[];self.opened=False
    def open(self):self.opened=True
    def close(self):self.opened=False
    @property
    def in_waiting(self):return len(self.incoming)
    def read(self,n):r=bytes(self.incoming[:n]);del self.incoming[:n];return r
    def write(self,data):self.sent.append(data);return len(data)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.h=History(':memory:');self.h.add(sample(NOW))
        self.b=Bridge(serial_factory=FakeSerial);self.b.connect();self.p=self.b.serial
    def tearDown(self):self.b.close();self.h.close()

    def test_does_not_send_to_unknown_firmware(self):
        self.b.live(sample(NOW));self.assertEqual(self.p.sent,[])
        self.p.incoming.extend(b'boot stock firmware\n');self.b.poll(self.h,NOW)
        self.assertFalse(self.b.ready);self.assertEqual(self.p.sent,[])

    def test_fragmented_handshake(self):
        hello=encode('HELLO',1,'2432')
        self.p.incoming.extend(hello[:5]);self.b.poll(self.h,NOW);self.assertFalse(self.b.ready)
        self.p.incoming.extend(hello[5:]);self.b.poll(self.h,NOW);self.assertTrue(self.b.ready)
        self.assertEqual(decode(self.p.sent[-1]),['ACK','1'])
        self.b.live(sample(NOW));self.assertEqual(decode(self.p.sent[-1])[0],'M')

    def test_validated_complete_graph(self):
        self.p.incoming.extend(encode('HELLO',1,'2432'));self.b.poll(self.h,NOW)
        self.p.incoming.extend(encode('Q',1,'S',7,0,9));self.b.poll(self.h,NOW)
        frames=[decode(f) for f in self.p.sent]
        self.assertEqual(frames[1][0:4],['B','9','S','120'])
        self.assertEqual(sum(f[0]=='P' for f in frames),120)
        self.assertEqual(frames[-1],['E','9'])

    def test_bad_request_no_response(self):
        self.b.ready=True
        for fields in [('Q',1,'S',31,0,1),('Q',1,'A',7,0,1)]:
            self.p.incoming.extend(encode(*fields));self.b.poll(self.h,NOW)
        self.assertEqual(self.p.sent,[])

    def test_overlong_line_recovers(self):
        self.p.incoming.extend(b'x'*1000+b'\n'+encode('HELLO',1,'2432'))
        self.b.poll(self.h,NOW);self.assertTrue(self.b.ready)

    def test_disconnect(self):
        self.b.ready=True
        self.p.write=lambda _: (_ for _ in ()).throw(OSError('unplugged'))
        self.b.live(sample(NOW));self.assertIsNone(self.b.serial);self.assertFalse(self.b.ready)


class CollectorTests(unittest.TestCase):
    def test_number(self):
        for v in ('N/A','nan','-1',None):self.assertIsNone(number(v))
        self.assertEqual(number('63'),63)

    def test_cpu_sensor_missing_stale_and_valid(self):
        with tempfile.TemporaryDirectory() as d:
            c=Collector(d)
            self.assertIsNone(c.cpu_temperature(time.time()))
            p=Path(d)/'cpu-sensor.json';p.write_text(json.dumps({'cpu_temp':56}),encoding='utf-8')
            self.assertEqual(c.cpu_temperature(time.time()),56)
            self.assertIsNone(c.cpu_temperature(time.time()+10))

    def test_unknown_network_no_invented_rate(self):
        with tempfile.TemporaryDirectory() as d:
            c=Collector(d,interface='DOES-NOT-EXIST');c.smi=None
            data=c.sample();self.assertIsNone(data['rx']);self.assertIsNone(data['tx'])


if __name__=='__main__':unittest.main()
