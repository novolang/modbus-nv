# Changelog

All notable changes to modbus-nv are recorded here. The format is
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this
package follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html)
with the pre-1.0 rule that a breaking change bumps the MINOR number.

## [0.1.2] — 2026-12-02

### Changed

- `src/mbclient.nv` and `tests/mbclient_tests.nv` are in the form `novo fmt` prints.  No signature and no answer changes.

## [0.1.1] — 2026-11-28

### Changed

- The README example discards the answer of `holding.push` with `let _ =`, the discard a heapless push's full report takes, in place of a binding the example never read. No signature and no behaviour changed.

## [0.1.0] — 2026-10-01

Modbus RTU and TCP, on a host and on a microcontroller.

### Added

- Bodies for every function the interface declared, in `mbpdu`, `mbrtu`,
  `mbtcp`, `mbmap`, `mbcrc`, `mberr` and `mbclient`.
- `mbserial`, Modbus RTU on a serial line with nothing allocated after
  start-up: the line trait `MbPort[e]` (a byte in, a byte out, a
  microsecond clock and a pause), the register trait `MbRegisters[e]`,
  whose methods answer an exception code, and `MbServer` with `feed`,
  `idle`, `receive`, `answer` and `send`.  The server counts a request's
  length from its header, ends a frame it cannot count at 3.5 character
  times of silence, drops a frame with a gap of more than 1.5 character
  times, and answers nothing to a bad CRC, another unit's frame or a
  broadcast.  `MbMaster` is the client: `begin`, `add_reg`, `add_bits`,
  `exchange` with a timeout on the line's clock, `reply_reg`,
  `reply_bit`, `reply_exception`, the `MB_FAULT_*` codes and
  `fault_error`.
- `mbserial.MB_OK` and `MB_FAULT_TIMEOUT`, `MB_FAULT_CRC`,
  `MB_FAULT_UNIT`, `MB_FAULT_FUNCTION`, `MB_FAULT_BYTE_COUNT`,
  `MB_FAULT_REQUEST`, `MB_FAULT_TOO_LONG`.
- `mbrtu.rsp_bytes_needed`, the counterpart of `header_bytes_needed` for
  a reply, and the constants `MB_FIXED_CHAR_TIMEOUT_US` (750) and
  `MB_TURNAROUND_US` (100,000).
- `mbmap.serve_data`, which serves a request together with the data
  bytes a multiple write carries; `serve` is it with no data.

### Changed

- Function 23 writes before it reads, as Application Protocol v1.1b3
  § 6.17 says.  The 0.0.x comments said the read came first.
- `MbClient`'s request functions and `close` take the connection as a
  `var` parameter, since the transaction identifier and the last reply's
  header change with each request.  `MbClient.socket` is a `Sock`, the
  handle `std.net` answers, and the struct gains the last reply's header
  as five fields.
- `mbclient.connect` gives up after the options' reply timeout, through
  `net.connect_timeout`.
- `mbrtu.header_bytes_needed` counts a request frame's bytes, the
  address included: 2 for a read or a single write, 7 for a multiple
  write, 11 for function 23.
- `mbcrc` holds CRC-16/MODBUS as a constant table and no longer depends
  on crc-nv, which does not build for a device.
- The functions that answer `?MbError` or take `Bytes` are host
  functions (`@tier(app)`); a device uses the `Int` exception codes of
  `exception_for` and the buffers of `mbserial`.

### Fixed

- `tests/mbserver_tests.nv` said address 64 was outside a map of 25
  holding registers from 40, whose last address is 64.
- `tests/embedded_probe.nv` checks 60 answers and prints PASS on the
  emulator; it said 53.

## 0.0.2 — 2026-09-15

README rewritten to the package README style guide (docs/writing-a-readme.md); no change to the interface.

## 0.0.1 — 2026-09-12

The **interface**: every signature and every effect row, and no bodies.
`stability = "draft"`, and the release is recorded `implemented = false`.

### Added

- `mbpdu` — `MbReq` and `MbRsp`, the nine function codes, the
  per-code quantity limits as functions, the eleven exception codes,
  the bit and word byte-count arithmetic, and the coil values.
- `mbrtu` — the frame, the address ranges, the CRC's low-byte-first
  order, the lengths that can be counted rather than timed, and the
  two timers with the specification's 19200-baud exception.
- `mbtcp` — the MBAP header, framing by counting, pairing by
  transaction and unit, and the RTU bridge a gateway needs.
- `mbmap` — `MbRegMap` over the four address spaces, `MbHandler[e]`,
  the range check made once, the bit and register packing, and the
  wire-versus-manual address conversion.
- `mbcrc` — the one module that reaches crc-nv.
- `mberr` — the transport faults, `is_retryable` and `is_local`.
- `mbclient` — the `host` module: `MbTransport[e]`, `MbOptions` with
  its backoff table, the TCP connection, the nine requests, and the
  poll-schedule arithmetic. `[net, time]`.

### Known

- **The load-bearing interface is that an exception is a field on the
  response.** A transport fault means nobody answered; an exception
  means the server answered and refused. They carry opposite
  instructions, and `Result<MbRsp, MbError>` with the exception as the
  error makes conflating them the natural thing to write. `MbError`
  has no exception variant and will not get one.
- **The layer is `core` with one `host` module**, not the plan's
  `host`: the consumer that decided it is a gateway on a
  microcontroller.
- **The count limits are functions rather than prose**, so a client
  checks before it sends rather than spending a round trip on a
  request a conforming server was always going to refuse.
- **The RTU silence is a number this package answers and the caller
  times**, with the specification's own fixed 1750 µs at and above
  19200 baud — because 3.5 characters at 115200 is 304 µs and nothing
  with an operating system can measure that.
- **A `@value` struct cannot be a boxed struct's field** (E2015), so
  `MbClient` carries its six option numbers flat and `client_options`
  assembles an `MbOptions`. The same rule kept `last_response` a
  separate reader and `mbmap.response_for` separate from
  `mbmap.serve`.
- **The device claim covers `mbpdu`, `mbrtu` and `mbtcp`** and
  `tests/embedded_probe.nv` builds them for a Cortex-M4. `mbcrc` is
  deliberately outside it.
- **The biggest missing row is a serial port in the standard
  library.** There is no surface for a baud rate, a parity setting or
  an inter-character timeout, so `mbclient` is TCP-only and an RTU
  client on a host brings its own transport — for a protocol whose
  serial half is the older and more widely deployed one.
- The file-access and diagnostic function codes, Modbus ASCII, a
  serial port and a device profile are deliberately outside.
