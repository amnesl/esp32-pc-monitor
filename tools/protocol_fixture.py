"""Deterministic, synthetic fixture for the actual Python-to-C++ wire protocol.
Run from the project root: python tools/protocol_fixture.py <output-path>.
"""
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from monitor.storage import History
from monitor.bridge import Bridge

class Capture:
    def __init__(self):self.frames=[]
    def write(self,frame):self.frames.append(frame);return len(frame)

now=1796559000
h=History(':memory:')
for i in range(300):
    h.add(dict(ts=now-300+i,cpu=38+14*math.sin(i*.05),gpu=62+22*math.sin(i*.04),ram=41))
b=Bridge();b.serial=Capture()
b.graph(9,'A',0,h.query('A',5,0,now))
Path(sys.argv[1]).write_bytes(b''.join(b.serial.frames))
h.close()
print('120-point Python/C++ protocol fixture written')
