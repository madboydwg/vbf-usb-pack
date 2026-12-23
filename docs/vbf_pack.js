/*
 * vbf_pack.js - build and inspect a USB-installable DATA/CDDB VBF for the
 * Volvo Sensus (SPA-era) IHU, entirely in the browser (or Node).
 *
 * Byte-for-byte compatible with vbf_pack.py. No network, no server: files
 * never leave the page. See docs/FORMAT.md for the format.
 *
 * Contains no keys, no SBL, no security-access, no OEM binaries.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.VBF = factory();
}(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // CRC-16/CCITT-FALSE table (poly 0x1021, init 0xFFFF).
  var CRC16_TABLE = [
    0x0000,0x1021,0x2042,0x3063,0x4084,0x50A5,0x60C6,0x70E7,0x8108,0x9129,0xA14A,0xB16B,0xC18C,0xD1AD,0xE1CE,0xF1EF,
    0x1231,0x0210,0x3273,0x2252,0x52B5,0x4294,0x72F7,0x62D6,0x9339,0x8318,0xB37B,0xA35A,0xD3BD,0xC39C,0xF3FF,0xE3DE,
    0x2462,0x3443,0x0420,0x1401,0x64E6,0x74C7,0x44A4,0x5485,0xA56A,0xB54B,0x8528,0x9509,0xE5EE,0xF5CF,0xC5AC,0xD58D,
    0x3653,0x2672,0x1611,0x0630,0x76D7,0x66F6,0x5695,0x46B4,0xB75B,0xA77A,0x9719,0x8738,0xF7DF,0xE7FE,0xD79D,0xC7BC,
    0x48C4,0x58E5,0x6886,0x78A7,0x0840,0x1861,0x2802,0x3823,0xC9CC,0xD9ED,0xE98E,0xF9AF,0x8948,0x9969,0xA90A,0xB92B,
    0x5AF5,0x4AD4,0x7AB7,0x6A96,0x1A71,0x0A50,0x3A33,0x2A12,0xDBFD,0xCBDC,0xFBBF,0xEB9E,0x9B79,0x8B58,0xBB3B,0xAB1A,
    0x6CA6,0x7C87,0x4CE4,0x5CC5,0x2C22,0x3C03,0x0C60,0x1C41,0xEDAE,0xFD8F,0xCDEC,0xDDCD,0xAD2A,0xBD0B,0x8D68,0x9D49,
    0x7E97,0x6EB6,0x5ED5,0x4EF4,0x3E13,0x2E32,0x1E51,0x0E70,0xFF9F,0xEFBE,0xDFDD,0xCFFC,0xBF1B,0xAF3A,0x9F59,0x8F78,
    0x9188,0x81A9,0xB1CA,0xA1EB,0xD10C,0xC12D,0xF14E,0xE16F,0x1080,0x00A1,0x30C2,0x20E3,0x5004,0x4025,0x7046,0x6067,
    0x83B9,0x9398,0xA3FB,0xB3DA,0xC33D,0xD31C,0xE37F,0xF35E,0x02B1,0x1290,0x22F3,0x32D2,0x4235,0x5214,0x6277,0x7256,
    0xB5EA,0xA5CB,0x95A8,0x8589,0xF56E,0xE54F,0xD52C,0xC50D,0x34E2,0x24C3,0x14A0,0x0481,0x7466,0x6447,0x5424,0x4405,
    0xA7DB,0xB7FA,0x8799,0x97B8,0xE75F,0xF77E,0xC71D,0xD73C,0x26D3,0x36F2,0x0691,0x16B0,0x6657,0x7676,0x4615,0x5634,
    0xD94C,0xC96D,0xF90E,0xE92F,0x99C8,0x89E9,0xB98A,0xA9AB,0x5844,0x4865,0x7806,0x6827,0x18C0,0x08E1,0x3882,0x28A3,
    0xCB7D,0xDB5C,0xEB3F,0xFB1E,0x8BF9,0x9BD8,0xABBB,0xBB9A,0x4A75,0x5A54,0x6A37,0x7A16,0x0AF1,0x1AD0,0x2AB3,0x3A92,
    0xFD2E,0xED0F,0xDD6C,0xCD4D,0xBDAA,0xAD8B,0x9DE8,0x8DC9,0x7C26,0x6C07,0x5C64,0x4C45,0x3CA2,0x2C83,0x1CE0,0x0CC1,
    0xEF1F,0xFF3E,0xCF5D,0xDF7C,0xAF9B,0xBFBA,0x8FD9,0x9FF8,0x6E17,0x7E36,0x4E55,0x5E74,0x2E93,0x3EB2,0x0ED1,0x1EF0
  ];

  function crc16(bytes) {
    var num = 0xFFFF;
    for (var i = 0; i < bytes.length; i++) {
      num = ((num << 8) ^ CRC16_TABLE[((num >> 8) ^ bytes[i]) & 0xFF]) & 0xFFFF;
    }
    return num;
  }

  var CRC32_TABLE = (function () {
    var t = new Uint32Array(256);
    for (var n = 0; n < 256; n++) {
      var c = n;
      for (var k = 0; k < 8; k++) c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
      t[n] = c >>> 0;
    }
    return t;
  })();

  function crc32(bytes) {
    var c = 0xFFFFFFFF;
    for (var i = 0; i < bytes.length; i++) c = CRC32_TABLE[(c ^ bytes[i]) & 0xFF] ^ (c >>> 8);
    return (c ^ 0xFFFFFFFF) >>> 0;
  }

  // ---- format constants (identifiers / fixed tags, not secrets) ----
  var DEFAULT_PART_NUMBER = '32218469';
  var DEFAULT_ECU_ADDRESS = 0x1201;
  var DESC = { BANNER: '"SPA_PPLICATION  "', S: '46', N: '00000001', B: 'CDDB',
               A: '00000000', I: '00000000', W: '001', V: '0103110F1400' };
  var ROW_WIDTH = 76;
  var FRAME_OVERHEAD = 10;

  function hex(n, width) {
    var s = (n >>> 0).toString(16).toUpperCase();
    while (s.length < width) s = '0' + s;
    return s;
  }
  function dec2(n) { return (n < 10 ? '0' : '') + n; }

  function asciiBytes(str) {
    var out = new Uint8Array(str.length);
    for (var i = 0; i < str.length; i++) {
      var code = str.charCodeAt(i);
      if (code > 0xFF) throw new Error('non-ASCII in header/descriptor: ' + str[i]);
      out[i] = code;
    }
    return out;
  }
  function asciiString(bytes) {
    var s = '';
    for (var i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);
    return s;
  }
  function concat(arrs) {
    var total = 0, i;
    for (i = 0; i < arrs.length; i++) total += arrs[i].length;
    var out = new Uint8Array(total), off = 0;
    for (i = 0; i < arrs.length; i++) { out.set(arrs[i], off); off += arrs[i].length; }
    return out;
  }

  function outerHeader(partNumber, version, ecuAddress, checksum) {
    return 'vbf_version = 2.5;\r\n' +
      'header {\r\n' +
      '    sw_part_number = "' + partNumber + '";\r\n' +
      '    sw_version = "' + version + '";\r\n' +
      '    sw_part_type = DATA;\r\n' +
      '    data_format_identifier = 0x00;\r\n' +
      '    ecu_address = 0x' + hex(ecuAddress, 4) + ';\r\n' +
      '    file_checksum = 0x' + hex(checksum, 8) + ';\r\n' +
      '}';
  }

  function frame(data, startAddress) {
    startAddress = startAddress || 0;
    var head = new Uint8Array(8);
    var dv = new DataView(head.buffer);
    dv.setUint32(0, startAddress >>> 0, false);
    dv.setUint32(4, data.length >>> 0, false);
    var tail = new Uint8Array(2);
    new DataView(tail.buffer).setUint16(0, crc16(data), false);
    return concat([head, data, tail]);
  }

  function descriptorRows(files, dest, offsets) {
    var total = 0, i;
    for (i = 0; i < files.length; i++) total += files[i].data.length;
    var parts = ['M=' + dec2(files.length) + ',Z=' + hex(total, 8) + ',W=' + DESC.W + ',V=' + DESC.V];
    for (i = 0; i < files.length; i++) {
      var d = files[i].data;
      parts.push('S=' + DESC.S + ',N=' + DESC.N + ',B=' + DESC.B + ',L=' + hex(d.length, 8) +
                 ',A=' + DESC.A + ',C=' + hex(crc32(d), 8) + ',P=' + dest);
      parts.push('F=' + files[i].name + ',a=' + hex(offsets[i], 8) + ',l=' + hex(d.length, 8) + ',i=' + DESC.I);
    }
    var text = parts.join(',');
    var rows = [DESC.BANNER];
    for (i = 0; i < text.length; i += ROW_WIDTH) rows.push('"' + text.substr(i, ROW_WIDTH) + '"');
    return rows;
  }

  function innerDescriptor(partNumber, version, ecuAddress, rows) {
    var base = outerHeader(partNumber, version, ecuAddress, 0);
    var injected = base.replace('header {\r\n',
      'header {\r\n    description = {\r\n        ' + rows.join(',\r\n        ') + '\r\n    };\r\n');
    return asciiBytes(injected + '\r\n');
  }

  // files: [{name, data: Uint8Array}]
  function build(files, dest, opts) {
    opts = opts || {};
    var partNumber = opts.partNumber || DEFAULT_PART_NUMBER;
    var version = opts.version || 'AA';
    var ecuAddress = (opts.ecuAddress != null) ? opts.ecuAddress : DEFAULT_ECU_ADDRESS;
    if (!files.length) throw new Error('at least one file is required');
    files.forEach(function (f) {
      if (!f.name || /[\\/]/.test(f.name)) throw new Error('file name must be a bare name: ' + f.name);
    });

    var headerLen = outerHeader(partNumber, version, ecuAddress, 0).length;
    var sizingRows = descriptorRows(files, dest, files.map(function () { return 0; }));
    var sizingInner = innerDescriptor(partNumber, version, ecuAddress, sizingRows);

    var offset = headerLen + FRAME_OVERHEAD + sizingInner.length + 8;
    var offsets = [];
    files.forEach(function (f) { offsets.push(offset); offset += f.data.length + FRAME_OVERHEAD; });

    var rows = descriptorRows(files, dest, offsets);
    var inner = innerDescriptor(partNumber, version, ecuAddress, rows);
    if (inner.length !== sizingInner.length) throw new Error('descriptor length changed between passes');

    var blocks = [frame(inner)];
    files.forEach(function (f) { blocks.push(frame(f.data)); });
    var body = concat(blocks);
    var checksum = crc32(body);
    var raw = concat([asciiBytes(outerHeader(partNumber, version, ecuAddress, checksum)), body]);
    verify(raw, files, dest); // never return a package that fails its own checks
    return raw;
  }

  function headerFields(raw) {
    var end = raw.indexOf(0x7D) + 1; // '}'
    var head = asciiString(raw.subarray(0, end)).replace(/[{}]/g, ';');
    var out = {};
    head.split(';').forEach(function (tok) {
      tok = tok.trim();
      var eq = tok.indexOf('=');
      if (eq > 0) out[tok.slice(0, eq).trim()] = tok.slice(eq + 1).trim().replace(/^"|"$/g, '');
    });
    return out;
  }

  function readBlocks(raw) {
    var pos = raw.indexOf(0x7D) + 1;
    var endOfHeader = pos;
    var blocks = [];
    var dv = new DataView(raw.buffer, raw.byteOffset, raw.byteLength);
    while (pos < raw.length) {
      if (pos + 8 > raw.length) throw new Error('truncated block header at ' + pos);
      var start = dv.getUint32(pos, false);
      var length = dv.getUint32(pos + 4, false);
      var dataOff = pos + 8;
      if (dataOff + length + 2 > raw.length) throw new Error('block at ' + pos + ' overruns file');
      var data = raw.subarray(dataOff, dataOff + length);
      var stored = dv.getUint16(dataOff + length, false);
      blocks.push({ start: start, data: data, crc16: stored, offset: dataOff });
      pos = dataOff + length + 2;
    }
    return { endOfHeader: endOfHeader, blocks: blocks };
  }

  function normalizeWinPath(p) {
    var parts = ('\\' + p).split('\\'), stack = [];
    parts.forEach(function (seg) {
      if (seg === '' || seg === '.') return;
      if (seg === '..') { if (stack.length) stack.pop(); }
      else stack.push(seg);
    });
    return '\\' + stack.join('\\');
  }

  function parseDescriptor(innerText) {
    var seg = innerText.slice(innerText.indexOf('description'), innerText.indexOf('};'));
    var joined = (seg.match(/"([^"\r\n]*)"/g) || []).map(function (s) { return s.slice(1, -1); }).join('');
    var re = /S=\d+,N=[0-9A-F]+,B=\w+,L=([0-9A-F]{8}),A=[0-9A-F]+,C=([0-9A-F]{8}),P=([^,]+),F=([^,]+),a=([0-9A-F]{8}),l=([0-9A-F]{8}),i=[0-9A-F]+/g;
    var entries = [], m;
    while ((m = re.exec(joined))) entries.push(m);
    return entries;
  }

  function verify(raw, files, dest) {
    var fields = headerFields(raw);
    var rb = readBlocks(raw);
    var body = raw.subarray(rb.endOfHeader);
    if (crc32(body) !== parseInt(fields.file_checksum || '0x0', 16) >>> 0) throw new Error('outer file_checksum mismatch');
    rb.blocks.forEach(function (b, i) { if (crc16(b.data) !== b.crc16) throw new Error('block ' + i + ' CRC16 mismatch'); });

    var innerText = asciiString(rb.blocks[0].data);
    var entries = parseDescriptor(innerText);
    if (entries.length !== rb.blocks.length - 1) throw new Error('descriptor count != data block count');

    var described = entries.map(function (m, idx) {
      var length = parseInt(m[1], 16), wantCrc = parseInt(m[2], 16) >>> 0, P = m[3], name = m[4],
          off = parseInt(m[5], 16), length2 = parseInt(m[6], 16);
      var data = rb.blocks[idx + 1].data;
      if (!(length === length2 && length === data.length)) throw new Error('length mismatch for ' + name);
      if (crc32(data) !== wantCrc) throw new Error('descriptor CRC32 mismatch for ' + name);
      var at = raw.subarray(off, off + length);
      for (var i = 0; i < length; i++) if (at[i] !== data[i]) throw new Error('offset for ' + name + ' wrong');
      var resolved = normalizeWinPath(P);
      if (resolved.split('\\').indexOf('..') >= 0) throw new Error('install path for ' + name + ' does not resolve cleanly');
      return { name: name, dest: P, resolvedDir: resolved, bytes: length, crc32: wantCrc, offset: off };
    });

    if (files) {
      if (files.length !== described.length) throw new Error('file set size mismatch');
      described.forEach(function (d) {
        var f = files.filter(function (x) { return x.name === d.name; })[0];
        if (!f) throw new Error('missing packed file ' + d.name);
        var at = raw.subarray(d.offset, d.offset + d.bytes);
        if (f.data.length !== at.length) throw new Error('payload length differs for ' + d.name);
        for (var i = 0; i < at.length; i++) if (f.data[i] !== at[i]) throw new Error('payload bytes differ for ' + d.name);
        if (dest != null && d.dest !== dest) throw new Error('destination mismatch for ' + d.name);
      });
    }
    return {
      partNumber: fields.sw_part_number, version: fields.sw_version, ecuAddress: fields.ecu_address,
      partType: fields.sw_part_type, fileChecksum: fields.file_checksum, totalBytes: raw.length, files: described
    };
  }

  // Build a UTF-16LE (BOM, CRLF) ManifestFile.ini from a field object.
  function buildManifest(m) {
    var L = [
      '[Common]',
      '',
      'FormatVersion           = 4',
      'PackageID               = ' + (m.packageId || '0xDEADBEEF'),
      'PartNumber              = "' + (m.partNumber || 'DEADBEEF01AA') + '"',
      'QtVersionRequirement    = 511',
      ';; 0=NAVIGATION 1=MEDIA 2=TELEPHONY 3=OTHER',
      'ApplicationCategory     = ' + (m.category != null ? m.category : 1),
      ';; 0=ENTERTAINMENT_MEDIA 1=INFOTAINMENT_OTHER 2=INFOTAINMENT_NAVI 3=INFOTAINMENT_TEL',
      'AudioOutputPriority     = ' + (m.audio != null ? m.audio : 0),
      'ApplicationVersion      = ' + (m.appVersion || 100000),
      'UseApplicationMemory    = ' + (m.memKB || 10240),
      'IconPath                = "icon.png"',
      'IconPathOTA             = "otaicon.png"',
      'EnableMaximizedTile     = 1',
      'IconPathMinimized       = "miniicon.png"',
      'ViewProcessName         = "' + (m.exe || 'MyApp.exe') + '"',
      'ApplicationName         = "' + (m.name || 'MyApp') + '"',
      '',
      '[ApplicationNameENG_US]',
      'ApplicationName         = "' + (m.name || 'MyApp') + '"',
      '',
      '[Framework]',
      'AppStatus               = "Release"',
      'AppIcon                 = "appicon.png"',
      'EnableAnalytics         = false',
      'ProjectApplicationName  = "' + (m.name || 'MyApp') + '"',
      'ProjectName             = "' + (m.name || 'MyApp') + '"',
      ''
    ];
    var text = L.join('\r\n');
    var out = new Uint8Array(2 + text.length * 2);
    out[0] = 0xFF; out[1] = 0xFE;
    for (var i = 0; i < text.length; i++) {
      var c = text.charCodeAt(i);
      out[2 + i * 2] = c & 0xFF;
      out[2 + i * 2 + 1] = (c >> 8) & 0xFF;
    }
    return out;
  }

  function destForPackageId(id) {
    return 'HDD4\\z\\..\\..\\HDD3\\Qt\\' + id + '\\app\\';
  }

  return {
    crc16: crc16, crc32: crc32, build: build, verify: verify,
    buildManifest: buildManifest, destForPackageId: destForPackageId,
    DEFAULT_PART_NUMBER: DEFAULT_PART_NUMBER, DEFAULT_ECU_ADDRESS: DEFAULT_ECU_ADDRESS
  };
}));
