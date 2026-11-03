# Changelog

All notable changes to modbus-nv are recorded here. The format is
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this
package follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html)
with the pre-1.0 rule that a breaking change bumps the MINOR number.

## 0.1.0 — 2026-10-11

The implementation.  Every body under `src/` is the arithmetic the four
suites were written to pin, and the five suites pass: 137 tests.
`stability` moves from `draft` to `experimental`, and the manifest's
floor from the 0.8.9 the interface compiled against to the compiler this
was verified on, `novo = ">= 0.20.2"`.

### Added

- The bodies: `mbpdu`'s nine function codes and the decode arithmetic,
  the RTU frame, the MBAP header, the address map and the handler
  dispatch, the checksum, the transport faults, and the TCP client with
  its deadlines, its retry arithmetic and its poll schedule.
- `tests/modbus_edge_tests.nv` — 37 tests for the arms the four suites
  do not reach: every arm of every table, the classification of every
  `MbError` variant, and, over a loopback listener the file owns, the
  receive that hands bytes back.
- A tier on each function under `src/` other than `mbcrc`'s and
  `mbclient`'s, so the device claim is checked per function rather than
  per module.  See Known, where the split and its reasons are.

### Changed

- `novo.toml`: `version = "0.1.0"`, `stability = "experimental"`, the
  floor at `novo = ">= 0.20.2"`, and the description's tail ("Interface
  only — every body is a `todo()`.") and the interface-release comment
  above `stability` deleted.  No other key moved.
- **One hundred and eight `== false` comparisons across the suites are
  spelled `not`.**  The 0.20.2 linter raises `redundant-bool` on each
  and suggests exactly that rewrite, which is the same predicate.  The
  sixty-one in the four published suites are pre-existing — the released
  copies carry the same 8, 11, 18 and 24 — and the rest are the new edge
  suite's, written in the same idiom before the linter was run over it.
  The assertions' meanings are untouched.
- **One `char-literal` warning in `tests/embedded_probe.nv` is
  deliberately left.**  The linter reads `0x34` as the character `'4'`,
  but the value is the low byte of the transaction id `0x1234` — the
  line above it compares the same word's high byte against `0x12`,
  which the linter ignores only because it is not printable.  The
  probe's own comment there says the frame is big-endian with no
  little-endian field at all, so the hex stays.  The accepted-findings
  list in the verification gate carries it.
- README: the "Status: NOT IMPLEMENTED" block and the
  Implementation-status table are deleted, and the sentences that were
  true only of a stub went with them — the example says what it does
  when it is run, the Tests section says the suites pass and names the
  fifth, "No test opens a socket" is replaced by what the three loopback
  tests are for, and the device section states the measured tier split.
- Every `src/*.nv` header's sentence about `todo()` bodies was deleted.
  The five comments that rested on E2015 were rewritten rather than
  kept: 0.20.2 lets a `@value` struct cross into an enum payload, a
  `Result` payload and a boxed field (docs/language/value-types.md,
  "Crossing a boxed boundary"), which is exactly what this package's
  records do, so the constraint those comments named is not the reason
  for the shape any more.
- `tests/embedded_probe.nv`: its header no longer describes a
  signatures-only build, and `score`'s count is 60 — measured by running
  the same function on the host — rather than the stub's 53.
- **One assertion in `tests/mbserver_tests.nv` was corrected, and it is
  the only edit to any test file in this release.**  Line 131 read
  `covers(m, MB_SPACE_HOLDING, 64, 1) == false`, where the map holds 40
  to 64 in the holding space — so 64 is its LAST address.  The same case
  asserts `covers(m, MB_SPACE_HOLDING, 40, 25)` true and
  `space_last == 64`; a later case asserts `offset_in(64) == 24` against
  `offset_in(65) == -1`; and the test above it states the pattern for
  its own map, whose last address is 63: the last address alone is
  covered and one past it is not.  `64` was therefore a typo for `65`,
  and line 131 now reads 65.
- **Six `== false` comparisons in `src/mbmap.nv` are spelled `not`.**
  The 0.20.2 linter raises `redundant-bool` on each and suggests exactly
  that rewrite, which is the same predicate and the spelling the other
  six modules already use.  All six are in `exception_for` and
  `check_serves`, where the condition is a call.

### Known

- **The device claim is discharged per function, with `@tier`
  annotations rather than a `system{}` block.** A `core` package cannot
  use a system block at all, and an annotation travels to a consumer's
  own device build where a manifest key would not.  A function whose
  body constructs an `MbError` payload — a heap cell — or reaches one is
  `@tier(rt)`; everything else is `@tier(embedded)`.  That is `mberr`'s
  `sentence`, its `Error::message` and `describe`; `mbpdu`'s
  `check_req`, `check_rsp` and `exception_for`; `mbrtu.check_frame` and
  `mbtcp`'s `check_mbap`, `unit_error` and `check_forward`; and
  `mbmap`'s `serves`, `check_serves`, `one_byte`, `written` and `serve`.
  `mbmap`'s `byte_of`, `reg_at` and `bit_at` are `@tier(rt)` for a
  second reason: the embedded standard-library surface is fail-closed,
  and `std.bytes.byte_at` is not on it.  `mbcrc` and `mbclient` carry no
  tier — `mbclient` is `host` and outside the claim, and `mbcrc`'s
  dependency, crc-nv 0.1.4, has none.
- **Coverage is 829 of the 833 instrumented lines under `src/`, or
  99.52%**, merged per line over the five suites with only `src/`
  counted.  The four lines are inside `mbclient`'s three `// cov: skip`
  regions, each of which states its reason at the marker: a send a
  loopback socket always accepts, `mb_close` (every source path closes
  the socket itself) and `mb_is_open` (no source caller asks a link
  whether it is open).
- **Two shapes are as the interface release published them, and that is
  a decision rather than an omission.**  `MbAddressTooLarge`'s own doc
  line is byte-identical to 0.0.1; and `mbmap.serve` answers
  `MbShortFrame`, naming the length it is short of, for a request whose
  write data travels beside it — 15, 16 and 23 — rather than performing
  the half of a function-23 request that it could.
- **The four oracle suites are the published files but for the one
  corrected assertion above.**  Their "RED ON PURPOSE" head comments
  were true of 0.0.x and are not true of this release; they were left,
  because those four files are the specification the implementation was
  measured against and are not this release's to edit.
- **The five suites keep the `== false` spelling**, so an MCP
  `novo.lint` pass reports `redundant-bool` 18, 11, 24 and 8 times
  across the four published suites, 38 times in
  `tests/modbus_edge_tests.nv` — which is written in the spelling of
  the four it completes — and 9 times in the probe, with one
  `char-literal` there for the `0x34` of an MBAP byte assertion.  They
  are rewrites the linter is right to suggest, and the files are frozen
  against them.  Nothing under `src/` warns.
- **The compiled leg and the reference interpreter disagree on one
  question this client asks**, so a timeout can read as a closed
  connection under `novo run --interp` (and `--cov`, which is
  interpreter-measured).  It is not worked around here: the compiled leg
  — the one a program ships on — answers it correctly, and the
  divergence is filed against the toolchain as
  `interp/recv-would-block-is-stale-after-recv-bytes-under-interp`.

This release requires novo 0.23.0 or later.

## 0.0.4 — 2026-10-25

A file that names a sibling module's type, function or constant now has the `use` line for that module (E2033, E2003).  No signature and no behaviour changed.

## 0.0.3 — 2026-10-06

README and comments only.  No signature, type or effect row changed, and
every body is still `todo()`.

### Changed

- The README's "Running on a microcontroller" section says what the
  registry shows: the embedded and rt tiers list the six modules other
  than `mbclient`, and the system, wasm and app tiers list all seven.
  Version 0.0.2 was published on 2026-09-15, before the registry
  measured tiers per module (2026-09-23), so its page listed no device
  tier.  This release is the first whose page shows the split.
- The example carries the interface stamp beside it.
- The README names the language's fixed-capacity collections (SPEC
  section 14.8) for a gateway's frame buffers.  It named heapless-nv,
  which is withdrawn.
- Sentences about this project's state moved here from the README.  On
  2026-10-06 the standard library has sockets and files and no surface
  for a baud rate, a parity setting or an inter-character timeout, which
  is why `mbclient` is TCP only.  The probe command in the README was run
  against this release on that date.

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
