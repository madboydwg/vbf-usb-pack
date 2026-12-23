# Contributing

Thanks for helping map the Sensus IHU USB-install path.

## Most useful reports

This tooling was validated on a limited set of units. Please open an issue if
your unit behaves differently, especially:

- **Version acceptance** — does yours really accept any *different* `sw_version`
  (up or down), or does it enforce monotonic / higher-only? Which firmware and
  market?
- **`sw_part_number`** — which DATA part number does your unit's USB
  software-load accept?
- **Signed-container requirement** — does the USB `DATA` path install an
  unsigned package on your unit, or is a signature required?
- Install path quirks, manifest fields the framework rejects, icon sizing, etc.

Please say which model year, market/region and firmware version you tested.

## Please do NOT include

- OEM binaries, firmware images, or decompiled OEM sources.
- Certificates, signing keys, security-access (seed/key) material, or SBL.
- Anyone's VIN, unit serial, or other personal/vehicle-identifying data.

Ship only your own files and your own findings.

## Code

- The Python CLI (`vbf_pack.py`) and the browser packer (`docs/vbf_pack.js`)
  must stay **byte-identical** in their output. If you change packing logic,
  change both and check they still match.
- No third-party dependencies in either — standard library / vanilla JS only.

## Scope

Interoperability and repair for end-of-life hardware: user-space apps on top of
existing firmware, no firmware modification, no vehicle-control ECUs.
