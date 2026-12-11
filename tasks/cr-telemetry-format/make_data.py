"""Generator for cr-telemetry-format.

Writes data/: partial format notes, three example .tlg logs with the vendor
tool's CSV export of each, and the target log. Prints the ground truth, taken
from the generator's own record list (never from decoding the bytes).
"""
import sys
sys.dont_write_bytecode = True  # keep data/ free of __pycache__
import csv
import datetime as dt
import json
import os
import random
import shutil
import struct
import zlib
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
SEED = 7051

UNITS = ["C", "kPa", "V", "A", "rpm", "%"]

T_DATA, T_NOTE, T_CLOCK, T_SCALE = 0x01, 0x02, 0x03, 0x05


def varint(n):
    assert n >= 0
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def zz(n):
    return n * 2 if n >= 0 else -n * 2 - 1


def block(kind, payload):
    head = struct.pack("<BH", kind, len(payload))
    return head + payload + struct.pack("<I", zlib.crc32(head + payload))


def corrupt(raw, rng):
    """Flip one payload byte of an encoded block, keeping type and length."""
    raw = bytearray(raw)
    n = struct.unpack_from("<H", raw, 1)[0]
    i = 3 + rng.randrange(n)
    raw[i] ^= 1 << rng.randrange(8)
    return bytes(raw)


class Device:
    def __init__(self, ident, name, scale, unit, level, step):
        self.ident, self.name, self.scale, self.unit = ident, name, scale, unit
        self.level, self.step = level, step


class LogBuilder:
    """Builds one log and the list of readings a correct reader reports."""

    def __init__(self, rng, base, devices):
        self.rng, self.base, self.devices = rng, base, devices
        self.blocks = []           # encoded blocks in file order
        self.records = []          # (time_ms_utc, device, stored, scale) a reader reports
        self.offset = 0            # cumulative clock correction, ms
        self.clock_ms = 0          # device clock, ms since base
        self.dropped = 0
        self.initial_scale = {d.ident: d.scale for d in devices}

    def header(self):
        body = bytearray(b"TLG\x02")
        body += struct.pack("<HHI", 3, 0, self.base)
        body.append(len(self.devices))
        for d in self.devices:
            name = d.name.encode()
            body += struct.pack("<BB", d.ident, len(name)) + name + struct.pack("<BB", self.initial_scale[d.ident], UNITS.index(d.unit))
        return bytes(body) + struct.pack("<I", zlib.crc32(bytes(body)))

    def data_block(self, n_records, bad=False, disorder=0.0):
        rng = self.rng
        start = self.clock_ms
        payload = bytearray(struct.pack("<I", start))
        payload += varint(n_records)
        t = start
        last = {}
        recs = []
        for _ in range(n_records):
            d = rng.choice(self.devices)
            if rng.random() < disorder:
                dt_ms = -rng.randrange(1, 900)
            else:
                dt_ms = rng.randrange(20, 1600)
            t += dt_ms
            d.level += rng.gauss(0, d.step)
            stored = int(round(d.level * 10 ** d.scale))
            delta = stored - last[d.ident] if d.ident in last else stored
            last[d.ident] = stored
            payload.append(d.ident)
            payload += varint(zz(dt_ms))
            payload += varint(zz(delta))
            recs.append((self.base * 1000 + t + self.offset, d, stored, d.scale))
        self.clock_ms = max(t, start) + rng.randrange(500, 5000)
        raw = block(T_DATA, bytes(payload))
        if bad:
            raw = corrupt(raw, rng)
            self.dropped += 1
        else:
            self.records.extend(recs)
        self.blocks.append(raw)

    def note(self, text, bad=False):
        raw = block(T_NOTE, text.encode())
        if bad:
            raw = corrupt(raw, self.rng)
            self.dropped += 1
        self.blocks.append(raw)

    def clock(self, delta_ms):
        self.offset += delta_ms
        self.blocks.append(block(T_CLOCK, struct.pack("<i", delta_ms)))

    def rescale(self, device, scale):
        device.scale = scale
        self.blocks.append(block(T_SCALE, struct.pack("<BB", device.ident, scale)))

    def gap(self, ms):
        self.clock_ms += ms

    def bytes(self):
        return self.header() + b"".join(self.blocks)


def iso(ms):
    t = dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc) + dt.timedelta(milliseconds=ms)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (ms % 1000)


def value_text(stored, scale):
    return str(Decimal(stored).scaleb(-scale))


def write_csv(path, records):
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["time", "device", "value", "unit"])
        for ms, d, stored, scale in records:
            w.writerow([iso(ms), d.name, value_text(stored, scale), d.unit])


def make_devices(rng, specs):
    idents = rng.sample(range(0x10, 0xF0), len(specs))
    return [Device(i, name, scale, unit, level, step)
            for i, (name, scale, unit, level, step) in zip(idents, specs)]


NOTES = ["boot ok", "fw 3.4.1", "operator: shift change", "maintenance window",
         "sensor recalibrated", "link restored", "self-test passed", "buffer flush"]


def example1(rng):
    devs = make_devices(rng, [("tank-a", 1, "C", 21.0, 0.3), ("tank-b", 2, "kPa", 101.3, 0.05),
                              ("feed-v", 3, "V", 12.0, 0.01)])
    b = LogBuilder(rng, 1_735_700_000, devs)
    b.note("boot ok")
    for _ in range(4):
        b.data_block(rng.randrange(25, 45))
    b.note("self-test passed")
    for _ in range(2):
        b.data_block(rng.randrange(25, 45))
    return b


def example2(rng):
    devs = make_devices(rng, [("pump-1", 0, "rpm", 1450.0, 6.0), ("pump-1-i", 2, "A", 4.2, 0.05),
                              ("inlet", 1, "C", 9.0, 0.4), ("outlet", 1, "C", 11.0, 0.4)])
    b = LogBuilder(rng, 1_738_000_000, devs)
    b.note("fw 3.4.1")
    b.data_block(40)
    b.data_block(35)
    b.data_block(38, bad=True)
    b.data_block(30, disorder=0.15)
    b.clock(-3_600_000)
    b.data_block(33)
    b.note("link restored")
    b.data_block(36)
    return b


def example3(rng):
    devs = make_devices(rng, [("mixer", 1, "rpm", 300.0, 2.0), ("mixer-temp", 2, "C", 45.0, 0.2),
                              ("level", 1, "%", 60.0, 0.6)])
    b = LogBuilder(rng, 1_740_000_000, devs)
    b.data_block(30, disorder=0.2)
    b.clock(90_000)
    b.data_block(32)
    b.rescale(devs[2], 3)
    b.data_block(31)
    b.note("sensor recalibrated", bad=True)
    b.clock(-15_500)
    b.data_block(34, disorder=0.2)
    b.rescale(devs[0], 0)
    b.data_block(30)
    b.note("buffer flush")
    return b


def target(rng):
    specs = [("boiler-1", 2, "C", 71.0, 0.15), ("boiler-2", 2, "C", 69.0, 0.15),
             ("feed-pump", 0, "rpm", 2900.0, 8.0), ("feed-pump-i", 2, "A", 6.1, 0.04),
             ("header-p", 1, "kPa", 850.0, 1.2), ("stack", 1, "C", 180.0, 0.8),
             ("o2", 3, "%", 4.5, 0.01), ("drum-level", 1, "%", 50.0, 0.5),
             ("aux-v", 3, "V", 24.0, 0.004)]
    devs = make_devices(rng, specs)
    by_name = {d.name: d for d in devs}
    b = LogBuilder(rng, 1_748_736_000, devs)  # 2025-06-01T00:00:00Z
    b.note("boot ok")
    events = {
        60: ("clock", 7_200_000),
        95: ("rescale", "boiler-2", 3),
        130: ("clock", -5_400_000),
        170: ("rescale", "boiler-2", 1),
        205: ("clock", 42_750),
        240: ("rescale", "o2", 2),
        262: ("clock", -1_234),
    }
    for i in range(320):
        ev = events.get(i)
        if ev and ev[0] == "clock":
            b.clock(ev[1])
        elif ev and ev[0] == "rescale":
            b.rescale(by_name[ev[1]], ev[2])
        if rng.random() < 0.06:
            b.note(rng.choice(NOTES), bad=rng.random() < 0.3)
        if rng.random() < 0.03:
            b.gap(rng.randrange(60_000, 1_800_000))
        b.data_block(rng.randrange(80, 220), bad=rng.random() < 0.045,
                     disorder=0.08 if rng.random() < 0.3 else 0.0)
    return b


FORMAT_NOTES = """TLG telemetry log, format 3 -- engineering notes (INCOMPLETE)
===============================================================

Status: these notes were reconstructed from the firmware team's wiki after it
was lost. Several sections were never written down; see TODO markers.

General
-------
* All fixed-size integers are little-endian.
* Inside block payloads, integers are written in a variable-length form:
  7 bits per byte, least significant group first, high bit set on every byte
  except the last. Signed quantities are first mapped to unsigned with the
  zig-zag mapping (0, -1, 1, -2, 2, ... -> 0, 1, 2, 3, 4, ...).
* Times are UTC.

File header
-----------
* 4 bytes magic: "TLG" followed by 0x02.
* format version (16 bits; 3 for this format), flags (16 bits, unused).
* base time: unix seconds, 32 bits.
* device table: TODO (count, then one entry per device: id, name, scale, unit).
* header checksum. TODO: confirm what it covers.

Blocks
------
After the header the file is a sequence of blocks to the end of the file:

    type (1 byte) | payload length (16 bits) | payload | CRC-32 (32 bits)

The CRC-32 is the common one (as in zip/zlib). TODO: write down exactly which
bytes it covers.

A block whose checksum does not match must be discarded whole: a reader
reports nothing from it, applies nothing from it, and continues with the
next block.

Block types
-----------
  1  readings. TODO: layout. Each reading has a device, a time and a value.
     Values are fixed-point: the stored integer divided by 10^scale, where
     scale is the device's current number of decimals.
  2  free-text note (UTF-8). Readers ignore it.
  3  TODO (added in firmware 3.4)
  5  TODO (added in firmware 3.4)

Readers must not skip block types they do not understand; they should stop
and report the type.

The vendor export tool writes one CSV row per reading, in file order, with
the time to the millisecond, the device name, the value with exactly `scale`
decimals and the device's unit.
"""


def main():
    rng = random.Random(SEED)
    if os.path.exists(DATA):
        shutil.rmtree(DATA)
    os.makedirs(os.path.join(DATA, "examples"))
    with open(os.path.join(DATA, "FORMAT.txt"), "w") as fh:
        fh.write(FORMAT_NOTES)
    for name, fn in (("site1", example1), ("site2", example2), ("site3", example3)):
        b = fn(rng)
        with open(os.path.join(DATA, "examples", name + ".tlg"), "wb") as fh:
            fh.write(b.bytes())
        write_csv(os.path.join(DATA, "examples", name + ".csv"), b.records)
    b = target(rng)
    with open(os.path.join(DATA, "plant.tlg"), "wb") as fh:
        fh.write(b.bytes())

    lo = 1_748_736_000_000 + 3 * 3_600_000          # 2025-06-01T03:00:00Z
    hi = 1_748_736_000_000 + 9 * 3_600_000          # 2025-06-01T09:00:00Z
    sel = [(ms, stored, scale) for ms, d, stored, scale in b.records if d.name == "boiler-2" and lo <= ms < hi]
    total = sum((Decimal(s).scaleb(-sc) for _, s, sc in sel), Decimal(0))
    import sys
    times = [ms for ms, *_ in b.records]
    print("records:", len(b.records), "blocks:", len(b.blocks), "dropped:", b.dropped,
          "span:", iso(min(times)), iso(max(times)), "selected:", len(sel),
          "scales in window:", sorted({sc for *_, sc in sel}), file=sys.stderr)
    print(json.dumps({"count": len(sel), "total": float(total), "dropped_blocks": b.dropped}))
    print("exact total:", total, file=sys.stderr)


if __name__ == "__main__":
    main()
