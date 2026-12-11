"""Reference solution for cr-telemetry-format: a TLG reader checked against the example exports."""
import sys
sys.dont_write_bytecode = True  # keep data/ free of __pycache__
import csv
import datetime as dt
import glob
import json
import struct
import zlib
from decimal import Decimal


def uvarint(buf, i):
    shift = n = 0
    while True:
        b = buf[i]
        i += 1
        n |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            return n, i


def unzz(n):
    return (n >> 1) if not n & 1 else -((n + 1) >> 1)


def read_tlg(path):
    buf = open(path, "rb").read()
    assert buf[:4] == b"TLG\x02", path
    version, flags, base = struct.unpack_from("<HHI", buf, 4)
    assert version == 3
    i = 12
    ndev = buf[i]
    i += 1
    devices = {}
    for _ in range(ndev):
        ident, ln = buf[i], buf[i + 1]
        name = buf[i + 2:i + 2 + ln].decode()
        scale, unit = buf[i + 2 + ln], buf[i + 3 + ln]
        devices[ident] = {"name": name, "scale": scale, "unit": ["C", "kPa", "V", "A", "rpm", "%"][unit]}
        i += 4 + ln
    assert struct.unpack_from("<I", buf, i)[0] == zlib.crc32(buf[:i]), "header crc"
    i += 4
    offset = 0
    rows, dropped = [], 0
    while i < len(buf):
        kind, n = struct.unpack_from("<BH", buf, i)
        payload = buf[i + 3:i + 3 + n]
        crc = struct.unpack_from("<I", buf, i + 3 + n)[0]
        ok = crc == zlib.crc32(buf[i:i + 3 + n])
        i += 7 + n
        if not ok:
            dropped += 1
            continue
        if kind == 1:
            t = struct.unpack_from("<I", payload, 0)[0]
            count, j = uvarint(payload, 4)
            last = {}
            for _ in range(count):
                ident = payload[j]
                d, j = uvarint(payload, j + 1)
                v, j = uvarint(payload, j)
                t += unzz(d)
                v = unzz(v)
                v = v + last[ident] if ident in last else v
                last[ident] = v
                dev = devices[ident]
                rows.append((base * 1000 + t + offset, dev["name"], Decimal(v).scaleb(-dev["scale"]), dev["unit"]))
            assert j == len(payload)
        elif kind == 2:
            pass
        elif kind == 3:
            offset += struct.unpack("<i", payload)[0]
        elif kind == 5:
            devices[payload[0]]["scale"] = payload[1]
        else:
            raise ValueError("unknown block type %d in %s" % (kind, path))
    return rows, dropped


def iso(ms):
    t = dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc) + dt.timedelta(milliseconds=ms)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (ms % 1000)


for path in sorted(glob.glob("data/examples/*.tlg")):
    rows, _ = read_tlg(path)
    mine = [[iso(ms), name, str(v), unit] for ms, name, v, unit in rows]
    theirs = list(csv.reader(open(path[:-4] + ".csv")))[1:]
    assert mine == theirs, path

rows, dropped = read_tlg("data/plant.tlg")
lo = int(dt.datetime(2025, 6, 1, 3, tzinfo=dt.timezone.utc).timestamp() * 1000)
hi = int(dt.datetime(2025, 6, 1, 9, tzinfo=dt.timezone.utc).timestamp() * 1000)
sel = [v for ms, name, v, _ in rows if name == "boiler-2" and lo <= ms < hi]
print(json.dumps({"count": len(sel), "total": float(sum(sel)), "dropped_blocks": dropped}))
