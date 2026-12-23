# USB app install via a DATA/CDDB VBF — Volvo Sensus IHU

This documents how we package a user-space application into a single `.vbf`
that the head unit's own software-download routine installs from a USB stick.
It is reverse-engineered interoperability documentation for **end-of-life**
hardware the manufacturer no longer updates. It installs an app *on top of* the
existing firmware; it does **not** modify firmware and has no effect on any
vehicle-control ECU.

> **Not covered here, on purpose:** no security-access / seed-key, no SBL, no
> UDS/DoIP flashing, no signing keys, no OEM certificates, no OEM binaries.
> This install path uses the unit's own software-download feature; the file is
> an unsigned `DATA` container. If your unit requires a signed container for
> this path, this method will not apply to it.

The companion tool `vbf_pack.py` builds and verifies these files. It reproduces
our shipping packages **byte-for-byte** (verified against an installed build).

---

## 1. Container at a glance

A `.vbf` here is:

```
<outer header (ASCII)>}        <-- parsed by the VBF loader
<block 0>                      <-- the CDDB install descriptor (ASCII text)
<block 1>                      <-- file 1 bytes (e.g. ManifestFile.ini)
<block 2>                      <-- file 2 bytes (e.g. App.exe)
...
<block N>                      <-- file N bytes
```

Everything after the outer header's closing `}` is "the body". The outer
header's `file_checksum` is a CRC-32 over the whole body.

### 1.1 Block framing

Every block (the descriptor and each file) is framed identically, all integers
**big-endian**:

| Field        | Size | Notes                              |
|--------------|------|------------------------------------|
| start address| 4    | `0x00000000` for these DATA blocks |
| length       | 4    | length of the block data           |
| data         | len  | the block payload                  |
| CRC-16       | 2    | CRC-16/CCITT-FALSE over `data`     |

CRC-16 is poly `0x1021`, init `0xFFFF`, no reflection, no final xor (the table
is in `vbf_pack.py`). CRC-32 is standard zlib/PKZIP CRC-32.

---

## 2. Outer header

Plain ASCII, CRLF line endings, terminated by the first balanced `}`:

```
vbf_version = 2.5;
header {
    sw_part_number = "32218469";
    sw_version = "AO";
    sw_part_type = DATA;
    data_format_identifier = 0x00;
    ecu_address = 0x1201;
    file_checksum = 0x1A2B3C4D;
}
```

| Field                    | Meaning                                                        |
|--------------------------|----------------------------------------------------------------|
| `vbf_version`            | `2.5` (the loader also accepts `2.6`).                         |
| `sw_part_number`         | Part number of the DATA container. `32218469` is the value we observed accepted by the USB software-load; it is an identifier, not a key. Other units/markets may need a different one. |
| `sw_version`             | Version string. **Must differ from the version currently installed** — see 2.1. Free-form; we use a rolling 2-letter code (…, `AN`, `AO`, …). |
| `sw_part_type`           | `DATA` — a data payload, not executable flash. **Key to this method:** DATA parts go through the install-descriptor path below, not a raw flash-to-address. |
| `data_format_identifier` | `0x00` (uncompressed).                                         |
| `ecu_address`            | `0x1201` = the IHU. Must be non-zero or the loader rejects the header. |
| `file_checksum`          | CRC-32 over the body (everything after `}`).                  |

### 2.1 `sw_version` must change every install

The installer uses `sw_version` to decide whether a package is new. **If the
version equals the one already installed, the package is treated as
already-present and is not applied** — you flash it and nothing happens. Any
*different* value is accepted.

The direction does not matter: the value may go **up or down**, it only has to
differ from what is currently on the unit. There is no ordering requirement and
no "must be higher" rule — `AO` → `AP` works, and so does `AO` → `AN` or
`AO` → `AA`. Only "same as installed" is rejected.

Practical consequences:

- **Bump the version on every build, even a rebuild of identical bytes.** Two
  packages that are byte-identical except for `sw_version` are, to the unit,
  "the same app at a different version" — and the one whose version differs
  from the installed one will install.
- **Never reuse the version that is currently on the car.** If you are not sure
  what is installed, just pick a value you have not used recently.
- **Gaps are fine.** A failed or abandoned build can consume a version; skip it
  and move on. Do not go back and reuse it.
- Our packager reserves a fresh 2-letter code (`AA`…`ZZ`) per build from a
  small state file, never reusing one; a failed build simply leaves a hole in
  the sequence. The 2-letter scheme is only our convention — the field is a
  string, so any differing value works.

> This is the one field you must treat as "change it every time". Everything
> else in the header can stay constant across builds.

---

## 3. Block 0 — the CDDB install descriptor

Block 0 is itself ASCII text shaped like a second header, but the loader treats
it as opaque data and hands it to the installer. The installer reads the
`description = { … }` list to learn **which files to write and where**.

This grammar is the head unit's **Gracenote CDDB "CXF/HUB" update manifest**,
reused here to deliver ordinary files: the USB software-download path is the
installer's normal, keyless route for a Gracenote/CDDB database update, so a
package shaped like one is accepted and its files are written to disk. The field
meanings below marked *(verified)* were read directly from the decompiled
installer, not guessed. (The 16-character banner `"SPA_PPLICATION  "` tags the
stream as a DATA sub-type; main-application packages use `SPA_APPLICATION`.)

The descriptor is one long comma-separated string, wrapped into 76-character
quoted rows, with a fixed banner row first:

```
header {
    description = {
        "SPA_PPLICATION  ",
        "M=02,Z=00001388,W=001,V=0103110F1400,S=46,N=00000001,B=CDDB,L=0000",
        "04E2,A=00000000,C=1234ABCD,P=HDD4\z\..\..\HDD3\Qt\0xDEADBEEF\app\,F",
        "=App.exe,a=000002C6,l=000004E2,i=00000000, ... (next file) ..."
    };
    sw_part_number = "32218469";
    ...
}
```

### 3.1 Leading summary field (once)

```
M=<nn>,Z=<total8hex>,W=001,V=0103110F1400
```

| Token | Meaning                                                           |
|-------|-------------------------------------------------------------------|
| `M`   | **module count**, 2 decimal digits *(verified)*. A module may hold several files; our packer emits **one module per file**, so here `M` equals the file count. |
| `Z`   | total size of all module data, 8 hex digits *(verified)*.         |
| `W`   | sub-version, 3 digits *(verified field name)*. Observed `001`.    |
| `V`   | 12-hex version stamp *(verified)*. We emit `0103110F1400`; the exact value is not critical (genuine Gracenote packages use other stamps, e.g. `050806110F00`) — it just has to be a well-formed stamp. |

### 3.2 Per-file entry (repeated)

Two logical records per file:

```
S=46,N=00000001,B=CDDB,L=<len8hex>,A=00000000,C=<crc32_8hex>,P=<dest>
F=<name>,a=<abs_offset8hex>,l=<len8hex>,i=00000000
```

| Token | Meaning                                                                                 |
|-------|-----------------------------------------------------------------------------------------|
| `S`   | **SW-Type** — a 1-byte section/software-type code *(verified)*. The installer reads it (at `module+0x1d0`) and **dispatches on it** to choose a write handler: `0x02`/`0x2d`/`0x1b`/`0x46` → `Write_Hdd` (write the payload as files into a directory), `0x2c` → `Write_HddSect`, anything else → skipped. `0x46` is the **CDDB/Gracenote** type; we use it because it is the installer's normal, keyless way to accept a package from USB and write it as files. |
| `N`   | number of files in this module *(verified)*. Our packer uses one file per module → `00000001`. |
| `B`   | block / partition name, ≤16 chars *(verified)*. Genuine CDDB packages use a versioned name (e.g. `CDDB_17_13_300`); we use `CDDB`. |
| `L`   | module data length, 8 hex (equals the file length, since one file per module).          |
| `A`   | load address; `00000000` on this path *(verified: addr)*.                               |
| `C`   | **CRC-32 of the module's raw data** (the file), 8 hex *(verified)*. The installer checks this. |
| `P`   | **destination directory** *(verified)*. The installer builds the path as `_snwprintf("%s%s", P, F)` — `P` concatenated with the filename, **verbatim, with no sanitisation** (so `..` works; see 3.3). For the known SW-Types (`16`/`2B`/`1D`/`46`) genuine packages leave `P` **empty** and the device fixes the destination (CDDB → `\HDD4\CDDB`); we set `P` ourselves to redirect into our app directory. |
| `F`   | the filename to write, ≤64 chars *(verified)*.                                          |
| `a`   | **absolute byte offset of this file's data within the whole `.vbf`**, 8 hex *(verified)*. Points at the file's bytes (after that block's 8-byte frame header). |
| `l`   | file length again, 8 hex (equals `L`).                                                   |
| `i`   | payload-block index, 0-based *(verified)*. We emit `00000000` for every entry (matching the genuine CDDB file). |

These field names are **verified from the decompiled installer** — the
`Write_Hdd` dispatcher keyed on the SW-Type at `module+0x1d0`, and the
destination built by `_snwprintf("%s%s", P, F)` with no sanitisation. The other
named SW-Types are `0x16` LocalConfig, `0x2B` TrafficInfo and `0x1D`
PstBuildSignalDB; we use `0x46` (CDDB/Gracenote) because it dispatches to
`Write_Hdd` and is accepted off a USB stick. The byte values we emit for `S`,
`N`, `B`, `A`, `W`, `V`, `i` are otherwise constant across our packages.

### 3.3 The destination path and the `..` trick

`P` is written verbatim as, for example:

```
HDD4\z\..\..\HDD3\Qt\0xDEADBEEF\app\
```

The leading `HDD4\z\..\..` is a historical artifact of the installer's path
handling: it normalises to `\HDD3\…`. What matters is that the **resolved**
path (prepend a leading `\`, collapse `..`) lands in your app's own directory,
e.g. `\HDD3\Qt\<PackageID>\app`. `vbf_pack.py` refuses to emit a package whose
`P` does not resolve cleanly (no residual `..`), so a path that would escape
the app directory is rejected at build time.

`<PackageID>` is **your app's** id. It is not in the VBF header — it lives in
your `ManifestFile.ini` (one of the files you pack) and in the destination
path. Pick an id that does not collide with an OEM app.

---

## 4. The manifest (`ManifestFile.ini`)

`ManifestFile.ini` is one of the files you pack. It is **not** part of the VBF
format — the unit's app framework reads it after install to register your app
(launcher tile, category, audio priority, which exe to run, name, icons). The
VBF just delivers it to your app directory like any other file.

**Encoding: UTF-16LE with BOM, CRLF line endings.** `FormatVersion` and
`QtVersionRequirement` in particular are validated. A UTF-8 manifest will not
be read correctly.

Comments start with `;`. Keys are grouped under `[Common]`, plus optional
per-language `[ApplicationName<LANG>]` / `[TTSName<LANG>]` sections and a
`[Framework]` section. The field meanings below are taken verbatim from the
manifest's own `;; !MANDATORY!` annotations.

### 4.1 `[Common]` — mandatory keys

| Key                    | Meaning / values                                                                                 |
|------------------------|--------------------------------------------------------------------------------------------------|
| `FormatVersion`        | Manifest format version. Range 1–UINTMAX. Use `4`.                                               |
| `PackageID`            | Value **uniquely** set per package, e.g. `0x00000051`. This is your app id; it also appears in the install destination path. Keep it clear of OEM apps. |
| `PartNumber`           | Control number for the OTA update, e.g. `"32500051AA"`. Your app's part number (distinct from the DATA container's `sw_part_number` in the VBF header). |
| `QtVersionRequirement` | Minimum Qt version the app guarantees itself against. `511` = Qt 5.1.1.                          |
| `ApplicationCategory`  | Display category of the Qt application: **`0` = NAVIGATION, `1` = MEDIA (multimedia), `2` = TELEPHONY, `3` = OTHER**. This is what slots your app into the right group in the UI. |
| `AudioOutputPriority`  | Priority for the app's audio output: **`0` = ENTERTAINMENT_MEDIA, `1` = INFOTAINMENT_OTHER, `2` = INFOTAINMENT_NAVI, `3` = INFOTAINMENT_TEL**. Governs how your audio is ducked/prioritised against other sources. |
| `ApplicationVersion`   | Version information of the Qt application (integer, your own scheme), e.g. `150200`. Distinct from the VBF `sw_version`. |
| `UseApplicationMemory` | Minimum memory for startup, in **KB**, e.g. `10240` (10 MiB). The framework uses this to decide it can launch you. |
| `IconPath`             | Icon shown in the Application Launch pane (include extension), e.g. `"icon.png"`.                 |
| `IconPathOTA`          | Icon shown during OTA update, e.g. `"otaicon.png"`.                                               |
| `IconPathMinimized`    | Icon shown in minimized mode, e.g. `"miniicon.png"`.                                              |
| `ViewProcessName`      | The exe that manages the GUI (include extension), e.g. `"OpenIHU.exe"`. This is what the unit launches. |
| `ApplicationName`      | Application name for text display, e.g. `"MyApp"`.                                                |

`EnableMaximizedTile = 1` enables the large/maximized launcher tile (requires
the `AppIcon` tile image in `[Framework]`).

### 4.2 `[Common]` — optional service keys

Register background service executables that launch alongside the GUI:

| Key                      | Meaning / values                                              |
|--------------------------|---------------------------------------------------------------|
| `ServiceProcessName1..4` | Service exe names (include extension). Up to four.            |
| `ServicePriorityLevel1..4` | Priority of the service with the same number: **`0` = High, `1` = Medium, `2` = Low**. |

Leave them commented out if your app has no background service.

### 4.3 Per-language name sections (optional)

- `[ApplicationName<LANG>]` with `ApplicationName = "…"` — the displayed name
  per language (`ENG_US`, `GERMAN`, `SWEDISH`, `ROMANIAN`, …). Fill the ones you
  care about; the `[Common]` `ApplicationName` is the fallback.
- `[TTSName<LANG>]` with `ApplicationNameTTS = "…"` — the name the unit speaks
  (text-to-speech) per language.

### 4.4 `[Framework]` section

Framework/build metadata. The functional ones:

| Key                  | Meaning                                                        |
|----------------------|----------------------------------------------------------------|
| `AppStatus`          | `"Release"` or `"Debug"`; affects naming/behaviour.            |
| `AppIcon`            | The maximized-tile image (include extension), e.g. `"appicon.png"`. Needed when `EnableMaximizedTile = 1`. |
| `EnableAnalytics`    | `true`/`false`.                                                |
| `ProjectApplicationName` / `ProjectName` | Build-system labels; free text.           |

The remaining `[Framework]` keys (`JenkinsBuildNumber`, `AppGitHash`,
`FrameworkGitHash`, `QtBaseGitHash`, `BuildToolsGitHash`, …) are build-tracking
strings from the OEM build pipeline. They are informational; set your own or
drop them. **Do not copy another project's git hashes** — they are meaningless
to your build.

A minimal working manifest is in `ManifestFile.template.ini`.

### 4.5 Icon sizes

The four icon slots expect fixed PNG sizes (from OEM app packages):

| Slot                 | Key                 | Size (px) |
|----------------------|---------------------|-----------|
| Launch pane          | `IconPath`          | 84 × 84   |
| OTA update           | `IconPathOTA`       | 84 × 84   |
| Minimized            | `IconPathMinimized` | 80 × 80   |
| Maximized tile       | `[Framework] AppIcon` | 176 × 176 |

Ship a separate PNG for each slot at its size; pointing several slots at one
image makes the wrong-sized icons appear.

---

## 5. Exact byte layout

```
offset 0                      : outer header text, through the first "}"
                                (its length is constant for a given header —
                                 the checksum is always 8 hex digits)
then, for block 0 (descriptor):
  +0   >I start address = 0
  +4   >I length        = len(descriptor)
  +8      descriptor bytes
  +..  >H CRC-16(descriptor)
then, for each file block:
  +0   >I start address = 0
  +4   >I length        = len(file)
  +8      file bytes        <-- the "a=" offset in the descriptor points HERE
  +..  >H CRC-16(file)
```

So the absolute data offset of the first file is:

```
len(outer_header) + 10 + len(descriptor) + 8
```

(`10` = the descriptor block's 4+4 frame header plus its 2-byte CRC; `8` = the
first file block's 4+4 frame header.) Each subsequent file's offset is the
previous file's offset + its length + 10.

Because the `a=` offsets live *inside* the descriptor and change its content
but not its length (offsets are fixed-width 8 hex digits), the descriptor is
sized once with zero offsets, the real offsets are computed, then the
descriptor is rebuilt — its length is asserted unchanged. `vbf_pack.py` does
exactly this.

---

## 6. Installing from USB

1. Build the `.vbf` with `vbf_pack.py` (see README).
2. Copy it to a USB stick. **After copying, flush and re-verify**: Windows can
   report a good hash straight from its write cache while the stick itself is
   still incomplete. Flush the volume, eject, re-insert, then compare the file
   against the source by hash. A half-written VBF can be rejected — or worse,
   half-install.
3. Insert the stick in the car and use the unit's own software-download /
   update path to install it.
4. The installer validates each file's CRC-32 and writes it to the `P`
   destination under your PackageID. Your app then launches as an ordinary IHU
   application.

Installing a new package does **not** remove files or settings left by a
previous install; clean those separately if you need to.

---

## 7. What to check before sharing a package

- No OEM binaries, certificates or keys inside the payload (ship only your own
  files).
- Your PackageID does not collide with an OEM app.
- The build self-verifies (`vbf_pack.py` runs `verify()` before writing, and
  `inspect` re-checks any `.vbf`).
- You tested on your own unit and documented which firmware/market it was.
