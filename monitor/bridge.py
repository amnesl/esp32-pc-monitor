import logging
import time
from .protocol import encode, decode, fixed, MAX_FRAME


class Bridge:
    def __init__(self, port='COM3', serial_factory=None):
        self.port = port
        self.factory = serial_factory
        self.serial = None
        self.ready = False
        self.retry_at = 0
        self.last_hello = 0
        self.last_query = 0
        self.sequence = 0
        self.buffer = bytearray()
        self.discard = False

    def close(self):
        if self.serial:
            self.serial.close()
        self.serial = None
        self.ready = False
        self.buffer.clear()
        self.discard = False

    def connect(self):
        if self.serial or time.monotonic() < self.retry_at:
            return
        self.retry_at = time.monotonic()+5
        try:
            factory = self.factory
            if factory is None:
                import serial
                factory = serial.Serial
            # Set control lines before opening: avoid resetting the board each
            # reconnect. Firmware sends HELLO periodically until acknowledged.
            p = factory(port=None, baudrate=115200, timeout=0.03, write_timeout=1)
            p.dtr = False; p.rts = False; p.port = self.port
            p.open()
            self.serial = p
            self.ready = False
            self.last_hello = time.monotonic()
            logging.info('Opened %s; awaiting monitor firmware handshake', self.port)
        except (OSError, ImportError) as e:
            logging.warning('USB unavailable: %s', e)

    def send(self, *fields):
        if not self.serial:
            return
        try:
            data = encode(*fields)
            if self.serial.write(data) != len(data):
                raise OSError('incomplete serial write')
        except OSError as e:
            logging.warning('USB write: %s', e)
            self.close()

    def poll(self, history, now):
        self.connect()
        if not self.serial:
            return
        try:
            data = self.serial.read(min(2048, self.serial.in_waiting)) if self.serial.in_waiting else b''
            lines=[]
            for byte in data:
                if byte == 10:
                    if not self.discard:
                        lines.append(bytes(self.buffer)+b'\n')
                    self.buffer.clear(); self.discard=False
                elif not self.discard:
                    self.buffer.append(byte)
                    if len(self.buffer) >= MAX_FRAME:
                        self.buffer.clear();self.discard=True
            for line in lines:
                try:
                    f = decode(line)
                except (ValueError, UnicodeError):
                    continue
                if f[:2] == ['HELLO', '1'] and len(f) == 3:
                    self.ready = True
                    self.last_hello = time.monotonic()
                    self.send('ACK', 1)
                elif self.ready and len(f) == 6 and f[:2] == ['Q', '1']:
                    if time.monotonic()-self.last_query < 0.15:
                        continue
                    try:
                        kind, amount, metric, req = f[2], int(f[3]), int(f[4]), int(f[5])
                        if not 1 <= req <= 0x7fffffff:
                            raise ValueError('request id')
                        result = history.query(kind, amount, metric, now)
                    except ValueError:
                        continue
                    self.last_query = time.monotonic()
                    self.graph(req, kind, metric, result)
            if not self.ready and time.monotonic()-self.last_hello > 15:
                self.close()  # Never send anything to an unrecognized firmware.
        except OSError as e:
            logging.warning('USB read: %s', e)
            self.close()

    def graph(self, req, kind, metric, result):
        self.send('B', req, kind, len(result['points']), fixed(result['mean']), fixed(result['max']), result['start'], result['end'], metric)
        for i, point in enumerate(result['points']):
            if not self.serial:
                return
            self.send('P', req, i, *(fixed(x) for x in point))
        self.send('E', req)

    def live(self, sample):
        if not self.ready:
            return
        self.sequence = (self.sequence+1) % 0x7fffffff
        self.send('M', self.sequence, int(sample['ts']), *(fixed(sample[k]) for k in ('cpu','gpu','ram','cpu_temp','gpu_temp')),
                  sample['ram_used'], sample['ram_total'], fixed(sample['rx'], 1/1024), fixed(sample['tx'], 1/1024))
