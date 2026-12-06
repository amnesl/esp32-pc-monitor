"""ASCII frames, bounded length and CRC16-CCITT (poly 0x1021, init 0xffff)."""
import binascii

MAX_FRAME = 240
VERSION = 1


def encode(*fields):
    body = ','.join(str(x) for x in fields).encode('ascii')
    if any(c in body for c in (b'\n', b'\r', b'*')) or len(body) > MAX_FRAME - 6:
        raise ValueError('invalid frame')
    return body + b'*%04X\n' % binascii.crc_hqx(body, 0xffff)


def decode(line):
    if len(line) > MAX_FRAME or not line.endswith(b'\n'):
        raise ValueError('invalid frame length or terminator')
    body, crc = line.rstrip(b'\r\n').rsplit(b'*', 1)
    if len(crc) != 4 or int(crc, 16) != binascii.crc_hqx(body, 0xffff):
        raise ValueError('CRC mismatch')
    return body.decode('ascii').split(',')


def fixed(value, scale=10):
    return -1 if value is None else round(value * scale)
