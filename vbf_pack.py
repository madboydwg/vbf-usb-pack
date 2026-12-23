#!/usr/bin/env python3
"""
vbf_pack - build and inspect a USB-installable DATA/CDDB VBF for the Volvo
Sensus (SPA-era) IHU head unit.

This packs one or more ordinary files (an app .exe, a manifest, icons, a DLL,
...) into a single `.vbf` whose embedded CDDB install descriptor tells the head
unit's own software-download routine where to copy each file. You drop the
resulting .vbf on a USB stick and install it through the unit's normal
software-download path.

What this tool DOES NOT do and does NOT contain:
  * No security access / seed-key. No SBL. No DoIP/UDS flashing.
  * No signing keys, no OEM certificates, no OEM binaries.
  * It only lays out bytes and computes CRCs. The head unit's own installer
    does the actual install; this tool never touches a car, a USB device or a
    registry.

Pure standard library (Python 3.8+). See VBF_USB_INSTALL_FORMAT.md for the
on-disk format and field meanings.

Scope: interoperability / repair tooling for end-of-life hardware the
manufacturer no longer updates. It installs a user-space application on top of
the existing firmware; it does not modify firmware and has no effect on any
vehicle-control ECU. Use on your own unit, at your own risk. Back up first.
"""

import argparse
import json
import ntpath
import struct
import sys
import zlib
from pathlib import Path


# --------------------------------------------------------------------------
# CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF) - the per-block checksum the
# VBF container uses. Table reproduced from the published Volvo VBF format.
# --------------------------------------------------------------------------
CRC16_TABLE = [
    0x0000, 0x1021, 0x2042, 0x3063, 0x4084, 0x50A5, 0x60C6, 0x70E7,
    0x8108, 0x9129, 0xA14A, 0xB16B, 0xC18C, 0xD1AD, 0xE1CE, 0xF1EF,
    0x1231, 0x0210, 0x3273, 0x2252, 0x52B5, 0x4294, 0x72F7, 0x62D6,
    0x9339, 0x8318, 0xB37B, 0xA35A, 0xD3BD, 0xC39C, 0xF3FF, 0xE3DE,
    0x2462, 0x3443, 0x0420, 0x1401, 0x64E6, 0x74C7, 0x44A4, 0x5485,
    0xA56A, 0xB54B, 0x8528, 0x9509, 0xE5EE, 0xF5CF, 0xC5AC, 0xD58D,
    0x3653, 0x2672, 0x1611, 0x0630, 0x76D7, 0x66F6, 0x5695, 0x46B4,
    0xB75B, 0xA77A, 0x9719, 0x8738, 0xF7DF, 0xE7FE, 0xD79D, 0xC7BC,
    0x48C4, 0x58E5, 0x6886, 0x78A7, 0x0840, 0x1861, 0x2802, 0x3823,
    0xC9CC, 0xD9ED, 0xE98E, 0xF9AF, 0x8948, 0x9969, 0xA90A, 0xB92B,
    0x5AF5, 0x4AD4, 0x7AB7, 0x6A96, 0x1A71, 0x0A50, 0x3A33, 0x2A12,
    0xDBFD, 0xCBDC, 0xFBBF, 0xEB9E, 0x9B79, 0x8B58, 0xBB3B, 0xAB1A,
    0x6CA6, 0x7C87, 0x4CE4, 0x5CC5, 0x2C22, 0x3C03, 0x0C60, 0x1C41,
    0xEDAE, 0xFD8F, 0xCDEC, 0xDDCD, 0xAD2A, 0xBD0B, 0x8D68, 0x9D49,
    0x7E97, 0x6EB6, 0x5ED5, 0x4EF4, 0x3E13, 0x2E32, 0x1E51, 0x0E70,
    0xFF9F, 0xEFBE, 0xDFDD, 0xCFFC, 0xBF1B, 0xAF3A, 0x9F59, 0x8F78,
    0x9188, 0x81A9, 0xB1CA, 0xA1EB, 0xD10C, 0xC12D, 0xF14E, 0xE16F,
    0x1080, 0x00A1, 0x30C2, 0x20E3, 0x5004, 0x4025, 0x7046, 0x6067,
    0x83B9, 0x9398, 0xA3FB, 0xB3DA, 0xC33D, 0xD31C, 0xE37F, 0xF35E,
    0x02B1, 0x1290, 0x22F3, 0x32D2, 0x4235, 0x5214, 0x6277, 0x7256,
    0xB5EA, 0xA5CB, 0x95A8, 0x8589, 0xF56E, 0xE54F, 0xD52C, 0xC50D,
    0x34E2, 0x24C3, 0x14A0, 0x0481, 0x7466, 0x6447, 0x5424, 0x4405,
    0xA7DB, 0xB7FA, 0x8799, 0x97B8, 0xE75F, 0xF77E, 0xC71D, 0xD73C,
    0x26D3, 0x36F2, 0x0691, 0x16B0, 0x6657, 0x7676, 0x4615, 0x5634,
    0xD94C, 0xC96D, 0xF90E, 0xE92F, 0x99C8, 0x89E9, 0xB98A, 0xA9AB,
    0x5844, 0x4865, 0x7806, 0x6827, 0x18C0, 0x08E1, 0x3882, 0x28A3,
    0xCB7D, 0xDB5C, 0xEB3F, 0xFB1E, 0x8BF9, 0x9BD8, 0xABBB, 0xBB9A,
    0x4A75, 0x5A54, 0x6A37, 0x7A16, 0x0AF1, 0x1AD0, 0x2AB3, 0x3A92,
    0xFD2E, 0xED0F, 0xDD6C, 0xCD4D, 0xBDAA, 0xAD8B, 0x9DE8, 0x8DC9,
    0x7C26, 0x6C07, 0x5C64, 0x4C45, 0x3CA2, 0x2C83, 0x1CE0, 0x0CC1,
    0xEF1F, 0xFF3E, 0xCF5D, 0xDF7C, 0xAF9B, 0xBFBA, 0x8FD9, 0x9FF8,
    0x6E17, 0x7E36, 0x4E55, 0x5E74, 0x2E93, 0x3EB2, 0x0ED1, 0x1EF0,
]


def crc16(data: bytes) -> int:
    """CRC-16/CCITT-FALSE over `data`."""
    num = 0xFFFF
    for b in data:
        num = ((num << 8) ^ CRC16_TABLE[(num >> 8) ^ b]) & 0xFFFF
    return num


def crc32(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


# --------------------------------------------------------------------------
# Format constants.
#
# These default to the values observed to be accepted by the USB
# software-download path on a Sensus IHU. They are identifiers / fixed format
# tags, NOT secrets. On a different unit, firmware or market you may need other
# values; override DATA part number and ECU address on the command line.
# --------------------------------------------------------------------------
DEFAULT_PART_NUMBER = "32218469"   # sw_part_number of the DATA container
DEFAULT_ECU_ADDRESS = 0x1201       # IHU logical address

# Install-descriptor tags. Fixed byte-for-byte in every package we have seen.
# Meaning (best current understanding) is documented in VBF_USB_INSTALL_FORMAT.md.
DESC_BANNER = '"SPA_PPLICATION  "'   # first descriptor row, literal (note spacing)
DESC_S = "46"                        # segment/record kind
DESC_N = "00000001"                  # record count for this entry
DESC_B = "CDDB"                      # storage backend tag
DESC_A = "00000000"                  # attributes (none)
DESC_I = "00000000"                  # index / flags (none)
DESC_W = "001"                       # writer revision
DESC_V = "0103110F1400"              # descriptor format stamp
ROW_WIDTH = 76                       # descriptor text is wrapped at 76 chars/row

# Per-block framing overhead: 4-byte start addr + 4-byte length + 2-byte CRC16.
FRAME_OVERHEAD = 10


def outer_header(part_number: str, version: str, ecu_address: int, checksum: int) -> str:
    """The container header the VBF loader parses (no install descriptor here)."""
    return (
        'vbf_version = 2.5;\r\n'
        'header {\r\n'
        '    sw_part_number = "%s";\r\n'
        '    sw_version = "%s";\r\n'
        '    sw_part_type = DATA;\r\n'
        '    data_format_identifier = 0x00;\r\n'
        '    ecu_address = 0x%04X;\r\n'
        '    file_checksum = 0x%08X;\r\n'
        '}' % (part_number, version, ecu_address, checksum)
    )


def frame(data: bytes, start_address: int = 0) -> bytes:
    """One container block: >I start, >I length, data, >H CRC16."""
    return (struct.pack('>II', start_address, len(data))
            + data
            + struct.pack('>H', crc16(data)))


def descriptor_rows(files, dest: str, offsets):
    """Build the CDDB install-descriptor text and wrap it into quoted rows.

    `files`   : list of (name, data_bytes)
    `dest`    : install destination path string (see format doc; may use the
                `HDD4\\z\\..\\..\\HDD3\\...` normalisation trick)
    `offsets` : absolute byte offset of each file's data within the final VBF
    """
    total = sum(len(d) for _, d in files)
    parts = ['M=%02d,Z=%08X,W=%s,V=%s' % (len(files), total, DESC_W, DESC_V)]
    for (name, data), off in zip(files, offsets):
        parts.append('S=%s,N=%s,B=%s,L=%08X,A=%s,C=%08X,P=%s'
                     % (DESC_S, DESC_N, DESC_B, len(data), DESC_A, crc32(data), dest))
        parts.append('F=%s,a=%08X,l=%08X,i=%s' % (name, off, len(data), DESC_I))
    text = ','.join(parts)
    return [DESC_BANNER] + ['"%s"' % text[i:i + ROW_WIDTH]
                            for i in range(0, len(text), ROW_WIDTH)]


def inner_descriptor(part_number, version, ecu_address, rows) -> bytes:
    """Block 0: a header-shaped text that carries the CDDB descriptor.

    The installer reads this block as the install manifest; the VBF loader does
    not parse it as a header (that is the outer header's job)."""
    base = outer_header(part_number, version, ecu_address, 0)
    injected = base.replace(
        'header {\r\n',
        'header {\r\n    description = {\r\n        '
        + ',\r\n        '.join(rows) + '\r\n    };\r\n')
    return (injected + '\r\n').encode('ascii')


def build(files, dest, part_number=DEFAULT_PART_NUMBER,
          version="AA", ecu_address=DEFAULT_ECU_ADDRESS) -> bytes:
    """Return the complete .vbf bytes for `files` installed to `dest`.

    `files` is a list of (name, data_bytes). `name` is the filename the unit
    will write; `data_bytes` is the file content.
    """
    if not files:
        raise ValueError("at least one file is required")
    for name, _ in files:
        if ntpath.basename(name) != name or not name:
            raise ValueError("file name must be a bare name, not a path: %r" % name)

    # The outer header's byte length is constant regardless of the checksum
    # value (always 8 hex digits), so we can size with a placeholder.
    header_len = len(outer_header(part_number, version, ecu_address, 0))

    # Size the descriptor with zero offsets first (its length must not change
    # when the real offsets are filled in - they are all fixed 8-hex-digit).
    sizing_rows = descriptor_rows(files, dest, [0] * len(files))
    sizing_inner = inner_descriptor(part_number, version, ecu_address, sizing_rows)

    # Absolute offset of the first file's data:
    #   header + frame(inner){8 hdr + inner + 2 crc} + next frame's 8-byte hdr
    offset = header_len + FRAME_OVERHEAD + len(sizing_inner) + 8
    offsets = []
    for _, data in files:
        offsets.append(offset)
        offset += len(data) + FRAME_OVERHEAD

    rows = descriptor_rows(files, dest, offsets)
    inner = inner_descriptor(part_number, version, ecu_address, rows)
    if len(inner) != len(sizing_inner):
        raise RuntimeError("descriptor length changed between sizing passes")

    body = frame(inner) + b''.join(frame(d) for _, d in files)
    checksum = crc32(body)
    raw = outer_header(part_number, version, ecu_address, checksum).encode('ascii') + body

    verify(raw, files, dest)  # never emit a package that fails its own checks
    return raw


# --------------------------------------------------------------------------
# Parsing / verification (standalone; does not import the project parser).
# --------------------------------------------------------------------------
def _read_blocks(raw: bytes):
    """Yield (start_address, data, stored_crc16, data_abs_offset) per block."""
    end_of_header = raw.index(b'}') + 1
    pos = end_of_header
    n = len(raw)
    blocks = []
    while pos < n:
        if pos + 8 > n:
            raise ValueError("truncated block header at offset %d" % pos)
        start, length = struct.unpack('>II', raw[pos:pos + 8])
        data_off = pos + 8
        if data_off + length + 2 > n:
            raise ValueError("block at %d claims length %d past end of file" % (pos, length))
        data = raw[data_off:data_off + length]
        (stored_crc,) = struct.unpack('>H', raw[data_off + length:data_off + length + 2])
        blocks.append((start, data, stored_crc, data_off))
        pos = data_off + length + 2
    return end_of_header, blocks


def _header_fields(raw: bytes):
    head = raw[:raw.index(b'}') + 1].decode('ascii', 'replace')
    out = {}
    for token in head.replace('{', ';').replace('}', ';').split(';'):
        token = token.strip()
        if '=' in token:
            k, v = token.split('=', 1)
            out[k.strip()] = v.strip().strip('"')
    return out


def _parse_descriptor(inner_text: str):
    seg = inner_text[inner_text.index('description'):inner_text.index('};')]
    import re
    joined = ''.join(re.findall(r'"([^"\r\n]*)"', seg))
    entries = re.findall(
        r'S=\d+,N=[0-9A-F]+,B=\w+,L=([0-9A-F]{8}),A=[0-9A-F]+,C=([0-9A-F]{8}),'
        r'P=([^,]+),F=([^,]+),a=([0-9A-F]{8}),l=([0-9A-F]{8}),i=[0-9A-F]+',
        joined)
    return joined, entries


def verify(raw: bytes, files=None, dest=None):
    """Re-parse `raw` and check every CRC and offset. Raises on any mismatch.

    If `files`/`dest` are given, also checks the payload matches exactly.
    Returns a dict describing the package.
    """
    fields = _header_fields(raw)
    end_of_header, blocks = _read_blocks(raw)

    body = raw[end_of_header:]
    if crc32(body) != int(fields.get('file_checksum', '0x0'), 16):
        raise ValueError("outer file_checksum mismatch")
    for i, (_, data, stored, _) in enumerate(blocks):
        if crc16(data) != stored:
            raise ValueError("block %d CRC16 mismatch" % i)

    inner_text = blocks[0][1].decode('ascii', 'replace')
    joined, entries = _parse_descriptor(inner_text)
    if len(entries) != len(blocks) - 1:
        raise ValueError("descriptor lists %d files but %d data blocks present"
                         % (len(entries), len(blocks) - 1))

    described = []
    for idx, (L, C, P, name, a, l) in enumerate(entries, start=1):
        length, length2, off, want_crc = int(L, 16), int(l, 16), int(a, 16), int(C, 16)
        data = blocks[idx][1]
        if not (length == length2 == len(data)):
            raise ValueError("length mismatch for %s" % name)
        if crc32(data) != want_crc:
            raise ValueError("descriptor CRC32 mismatch for %s" % name)
        if raw[off:off + length] != data:
            raise ValueError("descriptor offset for %s does not point at its data" % name)
        resolved = ntpath.normpath('\\' + P)
        if '..' in resolved.split('\\'):
            raise ValueError("install path for %s does not resolve cleanly: %s" % (name, P))
        described.append(dict(name=name, dest=P, resolved_dir=resolved,
                              bytes=length, crc32=want_crc, offset=off))

    if files is not None:
        want = {n: d for n, d in files}
        got = {d['name']: raw[d['offset']:d['offset'] + d['bytes']] for d in described}
        if set(want) != set(got):
            raise ValueError("file set mismatch: %s vs %s" % (sorted(want), sorted(got)))
        for n in want:
            if want[n] != got[n]:
                raise ValueError("payload bytes differ for %s" % n)
        if dest is not None:
            for d in described:
                if d['dest'] != dest:
                    raise ValueError("destination mismatch for %s" % d['name'])

    return dict(part_number=fields.get('sw_part_number'),
                version=fields.get('sw_version'),
                ecu_address=fields.get('ecu_address'),
                part_type=fields.get('sw_part_type'),
                file_checksum=fields.get('file_checksum'),
                total_bytes=len(raw),
                files=described)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def _load_spec(args):
    """Return (files, dest) from either --config JSON or --file/--dest args."""
    if args.config:
        cfg = json.loads(Path(args.config).read_text(encoding='utf-8'))
        base = Path(args.config).resolve().parent
        dest = cfg['dest']
        files = []
        for entry in cfg['files']:
            name = entry.get('name') or Path(entry['path']).name
            path = Path(entry['path'])
            if not path.is_absolute():
                path = base / path
            files.append((name, path.read_bytes()))
        extra = {k: cfg[k] for k in ('part_number', 'version', 'ecu_address') if k in cfg}
        if 'ecu_address' in extra and isinstance(extra['ecu_address'], str):
            extra['ecu_address'] = int(extra['ecu_address'], 0)
        return files, dest, extra
    if not args.file or not args.dest:
        raise SystemExit("pack: give --config, or at least one --file and --dest")
    files = []
    for spec in args.file:
        if '=' in spec:
            name, _, path = spec.partition('=')
        else:
            name, path = Path(spec).name, spec
        files.append((name, Path(path).read_bytes()))
    extra = {}
    if args.part_number:
        extra['part_number'] = args.part_number
    if args.version:
        extra['version'] = args.version
    if args.ecu_address:
        extra['ecu_address'] = int(args.ecu_address, 0)
    return files, args.dest, extra


def cmd_pack(args):
    files, dest, extra = _load_spec(args)
    raw = build(files, dest, **extra)
    out = Path(args.output)
    out.write_bytes(raw)
    info = verify(raw, files, dest)
    print("Wrote %s (%d bytes)" % (out, len(raw)))
    print("  sw_part_number : %s" % info['part_number'])
    print("  sw_version     : %s" % info['version'])
    print("  ecu_address    : %s" % info['ecu_address'])
    print("  file_checksum  : %s" % info['file_checksum'])
    for f in info['files']:
        print("  + %-22s %8d bytes  crc32=%08X  -> %s"
              % (f['name'], f['bytes'], f['crc32'], f['resolved_dir']))


def cmd_inspect(args):
    raw = Path(args.vbf).read_bytes()
    info = verify(raw)
    print(json.dumps(info, indent=2))


def cmd_selftest(args):
    files = [("ManifestFile.ini", "\ufeff[App]\r\nPackageID=0xDEADBEEF\r\n".encode('utf-16-le')),
             ("App.exe", b"MZ" + bytes(5000)),
             ("icon.png", b"\x89PNG\r\n\x1a\n" + bytes(300))]
    dest = r"HDD4\z\..\..\HDD3\Qt\0xDEADBEEF\app\\"
    raw = build(files, dest, version="ZZ")
    info = verify(raw, files, dest)
    assert len(info['files']) == 3
    roundtrip = verify(raw)  # no payload args: structural checks only
    assert roundtrip['files'][1]['name'] == "App.exe"
    print("selftest OK: packed %d files, %d bytes, all CRCs and offsets verified"
          % (len(files), len(raw)))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)

    pk = sub.add_parser('pack', help='build a .vbf from files')
    pk.add_argument('-o', '--output', required=True, help='output .vbf path')
    pk.add_argument('-c', '--config', help='JSON spec (see example_config.json)')
    pk.add_argument('-f', '--file', action='append',
                    help='file to include, as PATH or NAME=PATH (repeatable)')
    pk.add_argument('-d', '--dest', help='install destination path string')
    pk.add_argument('--part-number', help='DATA sw_part_number (default %s)' % DEFAULT_PART_NUMBER)
    pk.add_argument('--version', help='sw_version string (default AA)')
    pk.add_argument('--ecu-address', help='ECU address, e.g. 0x1201')
    pk.set_defaults(func=cmd_pack)

    ins = sub.add_parser('inspect', help='parse and verify an existing .vbf')
    ins.add_argument('vbf', help='.vbf file to inspect')
    ins.set_defaults(func=cmd_inspect)

    st = sub.add_parser('selftest', help='pack+verify dummy files in memory')
    st.set_defaults(func=cmd_selftest)

    args = p.parse_args(argv)
    try:
        args.func(args)
    except (ValueError, KeyError, FileNotFoundError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
