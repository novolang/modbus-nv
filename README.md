# modbus-nv

**Modbus** is a request-and-reply protocol by which one machine reads and
writes numbered values in another. It is how a programmable controller talks
to a variable-speed drive, a flow meter or a temperature transmitter. It is
specified by the Modbus Organization in
[Application Protocol v1.1b3](https://modbus.org/specs.php), with
[Serial Line v1.02](https://modbus.org/specs.php) and
[Messaging on TCP/IP v1.0b](https://modbus.org/specs.php) for the two ways of
putting it on a wire. This package brings both to novo-lang, on the client
side and the server side, and runs the serial half on a microcontroller with
nothing allocated after start-up.

## What Modbus is

A **client** sends a request and a **server** answers it. The request is a
**function code** and its arguments. Together they are the **protocol data
unit**, which is the part of the message that is the same on every wire.

A server holds four separate spaces of numbered values, and an address means
a different thing in each.

| Space | Width | Written by a client | Function codes |
| --- | --- | --- | --- |
| Coils | 1 bit | yes | 1, 5, 15 |
| Discrete inputs | 1 bit | no | 2 |
| Holding registers | 16 bits | yes | 3, 6, 16, 23 |
| Input registers | 16 bits | no | 4 |

An **exception** is a reply in which the server says it will not do what was
asked. The reply's function code has its top bit set and one byte says why:
the function is not supported, the address does not exist on this device, the
value is out of range, and so on.

Two ways of putting a protocol data unit on a wire matter today.

**Modbus RTU** runs over a serial line, usually RS-485, with many servers on
one pair of wires. A frame is a one-byte server address, the protocol data
unit, and a two-byte checksum, CRC-16/MODBUS. Nothing marks where a frame
ends: what separates two frames is **3.5 character times of silence** on the
line.

**Modbus TCP** runs over a socket. A frame is a seven-byte header called the
**MBAP header**, holding a transaction identifier, a protocol identifier, a
length and a unit identifier, followed by the protocol data unit. The length
field means a receiver counts rather than waits.

| Quantity | Value |
| --- | --- |
| Function codes this package implements | 1 to 6, 15, 16, 23 |
| Longest protocol data unit | 253 bytes |
| Longest RTU frame, longest TCP frame | 256, 260 bytes |
| RTU frame overhead: address and checksum | 3 bytes |
| MBAP header | 7 bytes |
| TCP service port | 502 |
| Server addresses on a serial line | 1 to 247, and 0 for a broadcast |
| Coils read at once, registers read at once | 2000, 125 |
| Coils written at once, registers written at once | 1968, 123 |
| Function 23: registers read, registers written | 125, 121 |
| Bits per character on a serial line | 11 |
| Silence between frames at 19200 baud and above | 1750 µs |
| Silence inside a frame that breaks it, at 19200 baud and above | 750 µs |
| Highest address in any space | 65535 |
| Checksum of `123456789` under CRC-16/MODBUS | 0x4B37 |

## Install

```
novo pkg add modbus-nv
```

## Example

This program is a Modbus RTU server, unit 1 at 115200 baud, on the board's
console UART. It serves 64 holding registers and refuses the value 0xDEAD
with exception 3. It builds for every board in the catalogue.

```novo norun:needs-pkg
use embedded_hal
use mbpdu
use mbmap
use mbserial

// The board's UART and its microsecond timer.
@value
struct Line
    id: Int

impl MbPort[hw] for Line
    @tier(embedded)
    fn take_byte(self) -> Int [hw]
        let u = BoardUart { id: self.id }
        match u.try_read_byte()
            Some(b) => b
            None => -1

    @tier(embedded)
    fn put_byte(self, b: Int) [hw]
        let u = BoardUart { id: self.id }
        u.write_byte(b)

    @tier(embedded)
    fn now_us(self) -> Int [hw]
        let t = BoardTimer { id: self.id }
        t.ticks_us()

    @tier(embedded)
    fn pause_us(self, us: Int) [hw]
        let t = BoardTimer { id: self.id }
        t.delay_us(us)

// The registers, and the server, in static memory.
var holding: Vec[u16; 64] = Vec.new()
var srv: MbServer = mbserial.server(1, 115200, mbmap.holding_only(0, 64))

@value
struct Registers
    id: Int

impl MbRegisters[hw, mutate] for Registers
    @tier(embedded)
    fn mb_accept(self, q: MbReq) -> Int [hw, mutate]
        0

    @tier(embedded)
    fn mb_bit(self, space: Int, address: Int) -> Bool [hw, mutate]
        false

    @tier(embedded)
    fn mb_reg(self, space: Int, address: Int) -> Int [hw, mutate]
        holding[address] as Int

    @tier(embedded)
    fn mb_set_bit(self, address: Int, on: Bool) -> Int [hw, mutate]
        mbpdu.MB_EX_ILLEGAL_FUNCTION

    // A value the program will not store is answered with exception 3.
    @tier(embedded)
    fn mb_set_reg(self, address: Int, value: Int) -> Int [hw, mutate]
        if value == 0xDEAD
            return mbpdu.MB_EX_ILLEGAL_DATA_VALUE
        holding[address] = value as u16
        0

// Answers what the line has waiting.  The build refuses this function if
// anything it reaches allocates.
@no_alloc
@tier(embedded)
fn service() [hw, mutate]
    let line = Line { id: 0 }
    if mbserial.receive(srv, line, 64)
        if mbserial.answer(srv, Registers { id: 0 }) > 0
            mbserial.send(srv, line)

@tier(rt)
fn main() [hw, time, async, mutate]
    bsp.board.init()
    let u = BoardUart { id: 0 }
    u.init(115200)
    for _i in 0..64
        let _ = holding.push(0 as u16)
    while true
        service()
```

`examples/embedded/modbus_demo` in the novo-lang repository is the whole
program with all four spaces and the arena's figures as input registers. A
session with it on the NUCLEO-H723ZG, built with `--hci-uart=physical` so the
UART is the one the ST-LINK's virtual COM port reaches, and a client on the
host at 115200 baud:

```text
ok   read holding 0..9 (fc 3) -> [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
ok   write holding 5 = 0x1234 (fc 6) -> ok
ok   read/write: write 20..21, read 20..22 (fc 23, write first) -> [7, 8, 0]
ok   read coils 0..17 (fc 1) -> [0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 1, 1, 0, 0, 0, 1, 1, 0]
ok   exception 2: holding 60..69, past the map -> ('exception', 2)
ok   exception 1: function 7, not implemented, ended by the silence -> (135, 1)
ok   a frame with a bad CRC gets no reply -> no reply
ok   the broadcast was acted on -> [77]
arena before: live 80 B, high-water 80 B
soak: 2000 transactions in 32.1 s, 0 faults, 0 sent again after a timeout
arena after:  live 80 B, high-water 80 B
```

## What the package contains

| Module | Contents |
| --- | --- |
| `mbpdu` | The request and the reply as values, the nine function codes, the per-code quantity limits, the exception codes, and the byte-count arithmetic both sides do. |
| `mbrtu` | The serial frame: the address byte, the checksum's byte order, how many bytes a frame will be once its header is read, and the three timings. |
| `mbtcp` | The MBAP header, framing by counting, pairing a reply with its request, and the conversion to and from an RTU address for a gateway. |
| `mbmap` | A server's address map: which spaces exist and where, the range check, the handler trait over `Bytes`, and the bit and word packing a reply needs. |
| `mbcrc` | CRC-16/MODBUS, one-shot and streaming, from a constant table. |
| `mbserial` | The RTU server and client that move bytes: the line trait `MbPort`, the register trait `MbRegisters`, `MbServer` and `MbMaster`, each holding its frames in fixed buffers. |
| `mberr` | The transport faults, and the two questions a caller asks of one. |
| `mbclient` | A client over TCP and a client over any transport: the connection, the nine requests, the retry arithmetic and the poll schedule. |

## How to choose an entry point

**A server on a device uses `mbserial`.** Implement `MbPort[e]` for the
line and `MbRegisters[e]` for what is behind the addresses, and hold an
`MbServer` in a module-level `var`. The main loop calls
`mbserial.receive`, which reads the line until a frame is ready, then
`mbserial.answer`, which runs the frame against the registers, then
`mbserial.send` when the answer has a reply.

**A client on a device uses `mbserial.MbMaster`.** `begin` starts a request,
`add_reg` and `add_bits` add a multiple write's data, `exchange` sends it and
waits for the reply, and `reply_reg`, `reply_bit` and `reply_exception` read
the answer.

**A client on a host uses `mbclient`.** `connect` opens a Modbus TCP
connection and the nine request functions answer the reply's data.
`mbclient.exchange_rtu` and `exchange` run the same requests over any
transport that implements `MbTransport[e]`.

**A gateway uses `mbpdu`, `mbrtu` and `mbtcp`** to decode a frame from one
wire and encode it for the other, without serving anything.

**A host program that serves from `Bytes` implements `mbmap.MbHandler[e]`**
and calls `mbmap.serve_data`.

## The rules a user needs

1. **A refusal by the server and a silence on the wire are different
   failures, and they need opposite reactions.** A transport fault — a
   timeout, a checksum mismatch, a closed socket — means nobody answered, and
   the request may be retried. An exception means the server received the
   request, understood it, and refused it. Retrying exception 2, "that
   address does not exist on this device", retries something that will never
   succeed.
2. **The exception is a field on the reply, not an error value.**
   `mbpdu.rsp_is_exception` asks, `mbpdu.rsp_exception` reads the code, and
   `mberr.MbError` has no exception arm. `mbserial.exchange` answers `MB_OK`
   for an exception, and `mbserial.reply_exception` reads it.
3. **Check the quantity before sending.** Each function code has its own
   maximum, listed in the table above. A request past its limit gets
   exception 3 from a conforming server. `mbpdu.max_count` and
   `max_write_count` are that table, and both clients refuse such a request
   before it is sent.
4. **An RTU frame has no delimiter.** What separates two frames is 3.5
   character times of silence (Serial Line v1.02 § 2.5.1.1). `MbServer`
   counts a request's length from its function code and its byte count, and
   answers it when its last byte arrives. A frame whose length cannot be
   counted ends at the silence. A gap longer than 1.5 character times inside a
   frame breaks it, and the server drops it.
5. **Above 19200 baud the two timers are fixed** at 1750 and 750
   microseconds, as Serial Line v1.02 § 2.5.1.1 requires.
6. **The checksum goes out low byte first**, the one little-endian field in a
   protocol that is otherwise big-endian (Serial Line v1.02 § 2.5.1.2).
7. **Addresses are wire addresses.** Address 0 is the coil a manual calls
   000001. `mbmap.wire_from_manual` and `manual_from_wire` convert.
8. **The range check belongs to the map, not to the handler.** `MbRegisters`
   is called only for an address the map holds. A request that runs off the
   map is answered with exception 2 as a whole, and a space the device does
   not have with exception 1.
9. **A broadcast expects no reply.** Address 0 on a serial line goes to every
   server and none of them answers. A server acts on it and sends nothing; a
   client waits the turnaround delay, 100 ms (Serial Line v1.02 § 2.4.1), and
   returns.
10. **Function 23 writes before it reads** (Application Protocol v1.1b3
    § 6.17). Where the two ranges overlap, the read answers the values just
    written.
11. **A TCP reply is paired by transaction identifier and by unit
    identifier.** `mbtcp.mbap_answers` compares both.
12. **A request function takes its connection as a `var`.** The transaction
    identifier and the last reply's header change with each request, and a
    struct is written only through a `var` name.

## Running on a microcontroller

The serial half runs on a device and allocates nothing after start-up. The
build checks it: the example's `service` loop is marked `@no_alloc`, and the
build follows every call it makes, through the receiver, the map, the
program's registers and the reply, and refuses the program if any of them
reaches the heap.

The server and the client keep their frames in two 256-byte buffers inside a
`@value` struct, so one held in a module-level `var` is static memory. The
example measured the same on every board: 80 bytes of heap taken at start-up,
and the same 80 bytes live after 2,000 transactions.

| Value | Bytes |
| --- | ---: |
| `MbServer` | 704 |
| `MbMaster` | 648 |
| `MbRegMap` | 64 |
| `MbReq` | 48 |
| `MbRsp` | 40 |

| Board | Image, bytes | Static memory, bytes |
| --- | ---: | ---: |
| nRF52840-DK | 51,832 | 10,812 |
| nRF52832-DK | 48,896 | 7,768 |
| nRF5340-DK | 47,664 | 7,280 |
| STM32F3DISCOVERY | 47,760 | 7,248 |
| STM32F407G-DISC1 | 48,012 | 7,280 |
| NUCLEO-H723ZG | 47,064 | 7,280 |
| Raspberry Pi Pico (RP2040) | 54,460 | 7,264 |
| Raspberry Pi Pico 2 | 47,656 | 7,264 |
| FRDM-MCXN947 | 48,260 | 7,280 |

The modules a device program calls are `mbpdu`, `mbrtu`, `mbtcp`, `mbmap`,
`mbcrc` and `mbserial`. Some of their functions answer a value a device
cannot build without the heap, and those are host functions:

- **A function that answers `?MbError`** — `check_req`, `check_rsp`,
  `check_frame`, `check_mbap`, `check_forward`, `check_serves`. Each
  `MbError` variant carries a payload, which is a heap block on a device. The
  same refusals are `Int` exception codes there: `mbpdu.exception_for` and
  `mbmap.exception_for`.
- **A function that takes or answers `Bytes`** — `mbcrc.crc16` and
  `crc16_update`, `mbmap.serve`, `serve_data`, `reg_at`, `bit_at`, and the
  `MbHandler[e]` trait. A device uses `mbcrc.crc16_step`, `MbRegisters` and
  the buffers inside `MbServer`.
- **`mbclient`**, which opens sockets and reads the clock.

On a device, a client fault is an `Int` code from `mbserial`, `MB_FAULT_*`,
and `mbserial.fault_error` turns one into an `MbError` on a host.

## What is not included

- **A serial port on a host.** The standard library has sockets and files
  and no surface for a baud rate, a parity setting or an inter-character
  timeout. A host program reaches a serial line through its own
  `MbTransport[e]` or `MbPort[e]`.
- **The file-access and diagnostic function codes**, which are 7, 8, 11, 12,
  17, 20, 21 and 43. A server answers each with exception 1.
- **Modbus ASCII**, a third framing that no new device uses.
- **RS-485 direction control.** A transceiver whose driver must be switched
  on to send needs a pin driven around `put_byte`, which is the line's
  business and goes in its `MbPort` implementation.
- **A device profile.** What holding register 40001 means is the device's
  business.

## Related packages

- [crc-nv](https://novo-lang.org/packages/crc-nv) carries CRC-16/MODBUS
  among four algorithms, with the same check value. It does not build for a
  device, so this package holds its own table.
- [shell-nv](https://novo-lang.org/packages/shell-nv) is a command console
  on a microcontroller. Its `ShellPort[e]` is the same shape as `MbPort[e]`.
- [embedded-hal-nv](https://novo-lang.org/packages/embedded-hal-nv) is the
  set of traits every board implements; the example's line is its `UartRx`,
  `UartTx` and `Timer`.
- [can-nv](https://novo-lang.org/packages/can-nv) is the other industrial
  bus. CAN is a broadcast with no addresses and no request and reply.

## Tests

```bash
novo test                              # 169 tests
novo test tests/mbpdu_tests.nv         # 26: the function codes, the limits, the exceptions
novo test tests/mbframe_tests.nv       # 29: the RTU frame, the MBAP header, the timings, the CRC
novo test tests/mbserver_tests.nv      # 27: the address map, the range check, the packing
novo test tests/mbclient_tests.nv      # 18: the retry arithmetic and the poll schedule
novo test tests/mbedge_tests.nv        # 25: every refusal and boundary, a handler served
novo test tests/mbserial_tests.nv      # 33: the RTU server and client over an in-memory line
novo test tests/mbtcp_client_tests.nv  # 11: the TCP client against a socket on this host
```

The numbers — the quantity limits, the exception codes, the timers and the
MBAP header — are transcriptions from the three Modbus specifications. The
CRC table is checked against the bitwise definition of Serial Line v1.02
§ 6.2.2 for every byte, and against the published check value. The serial
suite runs every function code from `MbMaster` to `MbServer`, each exception,
both timers, the frames a server must not answer, a thousand round trips, and
the `Bytes` client against the device server.

`tests/rtu_client.py` is a client written from the specifications alone,
with its own CRC. It drives the example on the emulated MPS2 AN386 and over a
board's serial port: every function code, each exception, the three frames
that get no reply, then a run of mixed transactions checked against a model
of the registers, with the arena's figures read before and after.

## Licence

Apache-2.0. See `LICENSE`.

<!-- docs/writing-a-readme.md is the style guide for this page. -->
