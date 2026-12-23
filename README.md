# vbf-usb-pack

Build and inspect **USB-installable app packages** (`DATA`/`CDDB` VBF) for the
Volvo **Sensus** (SPA-era) IHU head unit — from a tiny Python CLI or a
**100% in-browser** tool.

[![Web tool](https://img.shields.io/badge/web%20tool-madboydwg.github.io-39d0d8)](https://madboydwg.github.io/vbf-usb-pack/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
![No keys](https://img.shields.io/badge/no%20keys%20%C2%B7%20no%20SBL%20%C2%B7%20no%20flashing-informational)
![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-3776ab)

> Interoperability / repair tooling for **end-of-life** hardware the
> manufacturer no longer updates. It installs a **user-space application** on
> top of the existing firmware. It does **not** modify firmware and has no
> effect on any vehicle-control ECU. Use on your own unit, at your own risk —
> back up first.

**Contains no security-access / seed-key, no SBL, no UDS/DoIP flashing, no
signing keys, and no OEM binaries.** It only lays out bytes and computes CRCs;
the head unit's own software-download feature does the install. This is an
**unsigned** `DATA` container — if your unit requires a signed container for
this path, this method does not apply to it.

---

## Contents

- [Web tool](#web-tool)
- [Command line](#command-line)
- [How a package is installed](#how-a-package-is-installed)
- [The version rule (read this)](#the-version-rule-read-this)
- [The manifest](#the-manifest)
- [Repository layout](#repository-layout)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [License](#license)

## Web tool

**→ [madboydwg.github.io/vbf-usb-pack](https://madboydwg.github.io/vbf-usb-pack/)**

Drag in your files, build a `.vbf`, inspect/verify an existing one, or generate
a correctly encoded `ManifestFile.ini`. Everything runs in your browser — your
files are never uploaded. The browser packer produces **byte-identical** output
to the Python tool.

## Command line

Python 3.8+, standard library only.

```bash
# sanity check (packs dummy files in memory, verifies every CRC/offset)
python vbf_pack.py selftest

# build from a JSON spec
python vbf_pack.py pack -c examples/example_config.json -o MyApp.vbf

# or straight from the command line
python vbf_pack.py pack \
    -f ManifestFile.ini \
    -f App.exe=build/App.exe \
    -f icon.png \
    -d 'HDD4\z\..\..\HDD3\Qt\0xDEADBEEF\app\' \
    --version AA \
    -o MyApp.vbf

# parse and verify any .vbf
python vbf_pack.py inspect MyApp.vbf
```

`-f` takes `PATH` or `NAME=PATH`. File order is preserved — put your manifest
first. `pack` always verifies the result before writing, so it never emits a
package that fails its own CRC/offset checks.

## How a package is installed

1. Build the `.vbf`.
2. Copy it to a USB stick, **then flush, eject, re-insert, and re-hash against
   the source** — a hash taken right after copy can read the OS write cache
   while the stick is still incomplete, and a half-written VBF can be rejected
   or half-install.
3. Install via the unit's own software-download path. The installer checks each
   file's CRC-32 and writes it under your PackageID; your app then launches as
   an ordinary IHU application.

### What it changes on the unit

So you know exactly what the install touches:

- **Your files**, written to your app directory (`\HDD3\Qt\<PackageID>\app\`).
- **One metadata record.** Because the package borrows the CDDB software part
  (`32218469`), the install bumps that part's version (e.g. `AA → AB`) and adds
  a download-target record in the unit's part-number store
  (`\SD\PartNumber\PartNumber3.bin`). This is the only persistent metadata
  change. It is **IHU-local** — it is **not** reported to any other ECU or sent
  over UDS/DoIP — and it is **reversible** (restore the prior bytes and
  recompute the file's checksum).
- Nothing else: no firmware, kernel, bootloader, registry persistence, or
  vehicle-control ECU is modified.

## The version rule (read this)

The installer uses the VBF header's `sw_version` to decide whether a package is
new. **If it equals the version already installed, the package is skipped** —
you flash it and nothing happens. Any *different* value is accepted; the
direction does not matter (up or down both work), only "same as installed" is
rejected.

So **bump the version on every build**, even a rebuild of identical bytes, and
never reuse the version currently on the car. Gaps are fine.

## The manifest

`ManifestFile.ini` is one of the files you pack; the unit's app framework reads
it to register your app. It must be **UTF-16LE with BOM, CRLF**. The two fields
people most often ask about:

- `ApplicationCategory`: `0` = NAVIGATION, `1` = MEDIA, `2` = TELEPHONY, `3` = OTHER
- `AudioOutputPriority`: `0` = ENTERTAINMENT_MEDIA, `1` = INFOTAINMENT_OTHER, `2` = INFOTAINMENT_NAVI, `3` = INFOTAINMENT_TEL

Full field reference in [docs/FORMAT.md](docs/FORMAT.md#4-the-manifest-manifestfileini).
A ready-to-edit template is in [`examples/ManifestFile.template.ini`](examples/ManifestFile.template.ini),
and the web tool can generate one for you.

Icon slots and sizes: `icon.png` 84×84, `otaicon.png` 84×84, `miniicon.png`
80×80, `appicon.png` 176×176 — ship a separate PNG for each.

## Repository layout

```
vbf_pack.py                      # CLI packer / inspector (no dependencies)
docs/
  index.html                     # the web tool (GitHub Pages)
  vbf_pack.js                    # browser packer (byte-identical to the CLI)
  styles.css
  FORMAT.md                      # full byte-level format + manifest reference
examples/
  example_config.json            # sample pack spec
  ManifestFile.template.ini      # minimal manifest (UTF-16LE)
```

## Documentation

[**docs/FORMAT.md**](docs/FORMAT.md) covers the container framing, CRC-16/CRC-32,
the outer `DATA` header, the CDDB install descriptor field by field, the exact
byte layout, and the full manifest reference.

## Contributing

Reports of units / firmware / markets where behaviour differs are especially
welcome — above all the **version-acceptance rule** and the accepted
`sw_part_number`. Please do **not** include OEM binaries, certificates or keys
in issues or PRs. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE). Interoperability / repair tooling, not affiliated with or
endorsed by Volvo, Gracenote, or any component vendor. "Volvo", "Sensus",
"Gracenote", "CDDB" and all other names are trademarks of their respective
owners and are used here only descriptively, to identify the hardware and
formats this tool interoperates with.
