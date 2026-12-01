"""
Write a minimal FIT activity file (file_id + one record per second). For tests and for trying the
training-data import without a bike computer.

    python scripts/make_fit.py out.fit --start 2026-11-12T10:00:00Z --seconds 600 --power 230 --cadence 88
"""
import argparse
import math
import random
import struct
from datetime import datetime, timezone

FIT_EPOCH = datetime(1989, 12, 31, tzinfo=timezone.utc)
_CRC = [0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
        0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400]


def _crc(data, crc=0):
    for byte in data:
        tmp = _CRC[crc & 0xF]
        crc = (crc >> 4) & 0x0FFF
        crc = crc ^ tmp ^ _CRC[byte & 0xF]
        tmp = _CRC[crc & 0xF]
        crc = (crc >> 4) & 0x0FFF
        crc = crc ^ tmp ^ _CRC[(byte >> 4) & 0xF]
    return crc


def _ts(dt):
    return int((dt - FIT_EPOCH).total_seconds())


def _definition(local, global_num, fields):
    out = struct.pack('<BBBHB', 0x40 | local, 0, 0, global_num, len(fields))
    for num, size, base in fields:
        out += struct.pack('<BBB', num, size, base)
    return out


def write_fit(path, start, samples):
    """samples: [{'power', 'cadence', 'heart_rate', 'speed_kmh'}] one per second from start (UTC)."""
    body = _definition(0, 0, [(0, 1, 0x00), (1, 2, 0x84), (4, 4, 0x86)])
    body += struct.pack('<BBHI', 0, 4, 255, _ts(start))
    rec_fields = [(253, 4, 0x86), (3, 1, 0x02), (4, 1, 0x02), (7, 2, 0x84), (6, 2, 0x84)]
    body += _definition(1, 20, rec_fields)
    for i, s in enumerate(samples):
        def u8(v):
            return 0xFF if v is None else max(0, min(254, int(round(v))))

        def u16(v):
            return 0xFFFF if v is None else max(0, min(65534, int(round(v))))
        speed = None if s.get('speed_kmh') is None else s['speed_kmh'] / 3.6 * 1000
        body += struct.pack('<BIBBHH', 1, _ts(start) + i, u8(s.get('heart_rate')), u8(s.get('cadence')),
                            u16(s.get('power')), u16(speed))
    header = struct.pack('<BBHI4s', 14, 0x10, 2093, len(body), b'.FIT')
    header += struct.pack('<H', _crc(header))
    data = header + body
    with open(path, 'wb') as f:
        f.write(data + struct.pack('<H', _crc(data)))


def synthetic(seconds, power=230, cadence=88, hr=145, speed=34, seed=1, cadence_wave=0.0):
    """A plausible steady ride; cadence_wave adds a slow cadence change (rpm amplitude, 40 s period)."""
    rng = random.Random(seed)
    out = []
    for i in range(seconds):
        cad = cadence + cadence_wave * math.sin(2 * math.pi * i / 40) + rng.gauss(0, 1)
        out.append({'power': power + rng.gauss(0, 12), 'cadence': cad, 'heart_rate': hr + i * 0.01 + rng.gauss(0, 1),
                    'speed_kmh': speed + rng.gauss(0, 0.5)})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('out')
    ap.add_argument('--start', required=True, help='UTC start, e.g. 2026-11-12T10:00:00Z')
    ap.add_argument('--seconds', type=int, default=600)
    ap.add_argument('--power', type=float, default=230)
    ap.add_argument('--cadence', type=float, default=88)
    ap.add_argument('--hr', type=float, default=145)
    args = ap.parse_args(argv)
    start = datetime.fromisoformat(args.start.replace('Z', '+00:00'))
    write_fit(args.out, start, synthetic(args.seconds, args.power, args.cadence, args.hr))
    print(args.out)


if __name__ == '__main__':
    main()
