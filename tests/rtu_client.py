#!/usr/bin/env python3
# rtu_client.py — a Modbus RTU client that drives the modbus_demo
# server and checks every answer.
#
# Usage:
#   rtu_client.py --qemu <image.elf> [--soak N]
#   rtu_client.py --serial <device> [--baud 115200] [--soak N]
#
# With --qemu the client starts the emulated MPS2 AN386 itself.  The
# server reads the machine's UART, which QEMU connects to a TCP socket
# the client writes requests into, and writes its replies through
# semihosting, which QEMU connects to its standard output; a TCP socket
# carries every byte value, where QEMU's -nographic console takes
# Control-A, byte 0x01 and every unit-1 frame's first byte, as its
# escape.  With --serial the client opens a serial port in raw mode,
# 8N1, as the probe's virtual COM port is.
#
# The client is written from the specifications, independently of the
# package: its CRC is the bitwise definition and its frames are built
# here.  It runs the session below, printing each request and its
# answer, then `--soak N` transactions of mixed function codes checked
# against a model of the server's registers, and reads the server's
# arena figures from input registers 0 to 3 before and after the soak.
# It exits 0 when every answer matched.

import argparse, os, random, select, socket, struct, subprocess, sys, termios, time


def crc16(data):
    c = 0xFFFF
    for x in data:
        c ^= x
        for _ in range(8):
            c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    return c


def frame(body):
    c = crc16(body)
    return bytes(body) + bytes([c & 0xFF, c >> 8])


class QemuLine:
    def __init__(self, elf):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        self.p = subprocess.Popen(
            ["qemu-system-arm", "-machine", "mps2-an386", "-display", "none",
             "-monitor", "none", "-chardev", "stdio,id=sh,signal=off",
             "-semihosting-config", "enable=on,target=native,chardev=sh",
             "-serial", "tcp:127.0.0.1:%d,server=on,wait=off" % port,
             "-kernel", elf],
            stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
        end = time.time() + 10
        while True:
            try:
                self.sock = socket.create_connection(("127.0.0.1", port))
                break
            except OSError:
                if time.time() > end:
                    raise
                time.sleep(0.05)
        self.rfd = self.p.stdout.fileno()
        self.timeout = 1.0

    def write(self, b):
        self.sock.sendall(b)

    def read(self, n, timeout):
        out = b""
        end = time.time() + timeout
        while len(out) < n and time.time() < end:
            r, _, _ = select.select([self.rfd], [], [], max(0.0, end - time.time()))
            if r:
                chunk = os.read(self.rfd, n - len(out))
                if not chunk:
                    break
                out += chunk
        return out

    def drain(self):
        while select.select([self.rfd], [], [], 0.02)[0]:
            if not os.read(self.rfd, 4096):
                return

    def close(self):
        self.sock.close()
        self.p.kill()
        self.p.wait()


class SerialLine:
    def __init__(self, dev, baud):
        self.fd = os.open(dev, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        a = termios.tcgetattr(self.fd)
        speed = getattr(termios, "B%d" % baud)
        a[0] = 0                                   # iflag: nothing translated
        a[1] = 0                                   # oflag: raw output
        a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        a[3] = 0                                   # lflag: no echo, no canonical
        a[4] = speed
        a[5] = speed
        a[6][termios.VMIN] = 0
        a[6][termios.VTIME] = 0
        termios.tcsetattr(self.fd, termios.TCSANOW, a)
        termios.tcflush(self.fd, termios.TCIOFLUSH)
        self.timeout = 0.25

    def write(self, b):
        os.write(self.fd, b)
        termios.tcdrain(self.fd)

    def read(self, n, timeout):
        out = b""
        end = time.time() + timeout
        while len(out) < n and time.time() < end:
            r, _, _ = select.select([self.fd], [], [], max(0.0, end - time.time()))
            if r:
                try:
                    chunk = os.read(self.fd, n - len(out))
                except BlockingIOError:
                    continue
                out += chunk
        return out

    def drain(self):
        time.sleep(0.01)
        termios.tcflush(self.fd, termios.TCIFLUSH)

    def close(self):
        os.close(self.fd)


class Fault(Exception):
    pass


class Client:
    def __init__(self, line, unit):
        self.line = line
        self.unit = unit
        self.sent = 0
        self.retries = 0
        self.retried = 0

    # Sends one request and answers (function code, payload), the payload
    # being the reply's PDU after the function code; or raises Fault.
    # A request whose reply does not arrive is sent again, up to
    # `retries` times, as a Modbus master does on a timeout.  Every
    # request the soak sends is idempotent, so a repeat is harmless.
    def transact(self, pdu, unit=None, expect_reply=True, corrupt=False):
        n = 0
        while True:
            try:
                return self.transact_once(pdu, unit, expect_reply, corrupt)
            except Fault as e:
                if str(e) != "no reply" or corrupt or n >= self.retries:
                    raise
                n += 1
                self.retried += 1

    def transact_once(self, pdu, unit, expect_reply, corrupt):
        unit = self.unit if unit is None else unit
        f = bytearray(frame([unit] + list(pdu)))
        if corrupt:
            f[-1] ^= 0xFF
        self.line.drain()
        time.sleep(0.004)                          # > 3.5 characters of silence
        self.line.write(bytes(f))
        self.sent += 1
        if not expect_reply:
            got = self.line.read(1, self.line.timeout)
            if got:
                raise Fault("a reply came where none is due: %s" % got.hex())
            return None
        head = self.line.read(2, self.line.timeout)
        if len(head) < 2:
            raise Fault("no reply")
        if head[0] != unit:
            raise Fault("reply from unit %d" % head[0])
        fc = head[1]
        if fc & 0x80:
            rest = self.line.read(3, self.line.timeout)
        elif fc in (1, 2, 3, 4, 23):
            bc = self.line.read(1, self.line.timeout)
            if not bc:
                raise Fault("short reply")
            rest = bc + self.line.read(bc[0] + 2, self.line.timeout)
        else:
            rest = self.line.read(6, self.line.timeout)
        whole = head + rest
        if crc16(whole[:-2]) != whole[-2] | (whole[-1] << 8):
            raise Fault("bad CRC in %s" % whole.hex())
        return fc, whole[2:-2]

    def read_regs(self, fc, start, count):
        fc_r, p = self.transact([fc, start >> 8, start & 0xFF, count >> 8, count & 0xFF])
        if fc_r & 0x80:
            return ("exception", p[0])
        if p[0] != 2 * count:
            raise Fault("byte count %d for %d registers" % (p[0], count))
        return [struct.unpack(">H", p[1 + 2 * i:3 + 2 * i])[0] for i in range(count)]

    def read_bits(self, fc, start, count):
        fc_r, p = self.transact([fc, start >> 8, start & 0xFF, count >> 8, count & 0xFF])
        if fc_r & 0x80:
            return ("exception", p[0])
        if p[0] != (count + 7) // 8:
            raise Fault("byte count %d for %d bits" % (p[0], count))
        return [(p[1 + i // 8] >> (i % 8)) & 1 for i in range(count)]

    def write_reg(self, addr, value, unit=None, expect_reply=True):
        r = self.transact([6, addr >> 8, addr & 0xFF, value >> 8, value & 0xFF], unit, expect_reply)
        if r is None:
            return None
        fc_r, p = r
        if fc_r & 0x80:
            return ("exception", p[0])
        if p != bytes([addr >> 8, addr & 0xFF, value >> 8, value & 0xFF]):
            raise Fault("echo %s" % p.hex())
        return "ok"

    def write_coil(self, addr, on):
        v = 0xFF00 if on else 0
        fc_r, p = self.transact([5, addr >> 8, addr & 0xFF, v >> 8, v & 0xFF])
        if fc_r & 0x80:
            return ("exception", p[0])
        return "ok"

    def write_regs(self, start, values):
        n = len(values)
        body = [16, start >> 8, start & 0xFF, n >> 8, n & 0xFF, 2 * n]
        for v in values:
            body += [v >> 8, v & 0xFF]
        fc_r, p = self.transact(body)
        if fc_r & 0x80:
            return ("exception", p[0])
        if p != bytes([start >> 8, start & 0xFF, n >> 8, n & 0xFF]):
            raise Fault("echo %s" % p.hex())
        return "ok"

    def write_coils(self, start, bits):
        n = len(bits)
        packed = [0] * ((n + 7) // 8)
        for i, b in enumerate(bits):
            if b:
                packed[i // 8] |= 1 << (i % 8)
        fc_r, p = self.transact([15, start >> 8, start & 0xFF, n >> 8, n & 0xFF, len(packed)] + packed)
        if fc_r & 0x80:
            return ("exception", p[0])
        return "ok"

    def read_write(self, rstart, rcount, wstart, values):
        n = len(values)
        body = [23, rstart >> 8, rstart & 0xFF, rcount >> 8, rcount & 0xFF,
                wstart >> 8, wstart & 0xFF, n >> 8, n & 0xFF, 2 * n]
        for v in values:
            body += [v >> 8, v & 0xFF]
        fc_r, p = self.transact(body)
        if fc_r & 0x80:
            return ("exception", p[0])
        return [struct.unpack(">H", p[1 + 2 * i:3 + 2 * i])[0] for i in range(rcount)]

    def arena(self):
        r = self.read_regs(4, 0, 10)
        return {"live": r[0] | (r[1] << 16), "high": r[2] | (r[3] << 16),
                "answered": r[4] | (r[5] << 16), "exceptions": r[6],
                "crc_errors": r[7], "dropped": r[8], "others": r[9]}


def check(label, got, want):
    ok = got == want
    print("%s %s -> %s" % ("ok  " if ok else "FAIL", label, got))
    if not ok:
        print("     wanted %s" % (want,))
    return ok


def session(c):
    good = True
    good &= check("read holding 0..9 (fc 3)", c.read_regs(3, 0, 10), [0] * 10)
    good &= check("write holding 5 = 0x1234 (fc 6)", c.write_reg(5, 0x1234), "ok")
    good &= check("read holding 4..6", c.read_regs(3, 4, 3), [0, 0x1234, 0])
    good &= check("write holdings 10..13 (fc 16)", c.write_regs(10, [1, 2, 3, 0xFFFF]), "ok")
    good &= check("read holding 10..13", c.read_regs(3, 10, 4), [1, 2, 3, 0xFFFF])
    good &= check("read/write: write 20..21, read 20..22 (fc 23, write first)",
                  c.read_write(20, 3, 20, [7, 8]), [7, 8, 0])
    good &= check("write coil 3 on (fc 5)", c.write_coil(3, True), "ok")
    good &= check("write coils 8..17 (fc 15)", c.write_coils(8, [1, 0, 1, 1, 0, 0, 0, 1, 1, 0]), "ok")
    good &= check("read coils 0..17 (fc 1)", c.read_bits(1, 0, 18),
                  [0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 1, 1, 0, 0, 0, 1, 1, 0])
    good &= check("read discrete inputs 0..9 (fc 2)", c.read_bits(2, 0, 10), [0, 1] * 5)
    good &= check("read input registers 10..12 (fc 4)", c.read_regs(4, 10, 3), [10000, 11000, 12000])
    good &= check("exception 2: holding 60..69, past the map", c.read_regs(3, 60, 10), ("exception", 2))
    good &= check("exception 3: 126 holding registers", c.read_regs(3, 0, 126), ("exception", 3))
    fc7, p7 = c.transact([7])
    good &= check("exception 1: function 7, not implemented, ended by the silence",
                  (fc7, p7[0]), (0x87, 1))
    good &= check("exception 3: the program refuses 0xDEAD", c.write_reg(1, 0xDEAD), ("exception", 3))
    good &= check("exception 4: the program fails register 63", c.write_reg(63, 1), ("exception", 4))
    good &= check("exception 2: a coil write past the map", c.write_coil(40, True), ("exception", 2))
    try:
        c.transact([3, 0, 0, 0, 1], corrupt=True)
        good &= check("a frame with a bad CRC gets no reply", "a reply", "no reply")
    except Fault as e:
        good &= check("a frame with a bad CRC gets no reply", str(e), "no reply")
    good &= check("unit 2 gets no reply", c.write_reg(2, 99, unit=2, expect_reply=False), None)
    good &= check("broadcast write holding 2 = 77 gets no reply", c.write_reg(2, 77, unit=0, expect_reply=False), None)
    good &= check("the broadcast was acted on", c.read_regs(3, 2, 1), [77])
    return good


def soak(c, n, seed):
    rnd = random.Random(seed)
    holding = c.read_regs(3, 0, 63)
    coils = c.read_bits(1, 0, 32)
    before = c.arena()
    print("arena before: live %d B, high-water %d B" % (before["live"], before["high"]))
    done = 0
    faults = 0
    retried0 = c.retried
    t0 = time.time()
    while done < n:
        k = rnd.randrange(8)
        try:
            if k == 0:
                a = rnd.randrange(63); v = rnd.randrange(65536)
                if v == 0xDEAD:
                    v = 0xBEEF
                assert c.write_reg(a, v) == "ok"
                holding[a] = v
            elif k == 1:
                a = rnd.randrange(60); cnt = rnd.randrange(1, 4)
                vals = [rnd.randrange(65536) for _ in range(cnt)]
                vals = [0xBEEF if v == 0xDEAD else v for v in vals]
                assert c.write_regs(a, vals) == "ok"
                holding[a:a + cnt] = vals
            elif k == 2:
                a = rnd.randrange(54); cnt = rnd.randrange(1, 10)
                got = c.read_regs(3, a, cnt)
                if got != holding[a:a + cnt]:
                    raise Fault("holding %d..%d read %s, model %s" % (a, a + cnt - 1, got, holding[a:a + cnt]))
            elif k == 3:
                a = rnd.randrange(32); on = rnd.randrange(2)
                assert c.write_coil(a, on) == "ok"
                coils[a] = on
            elif k == 4:
                a = rnd.randrange(16); cnt = rnd.randrange(1, 17)
                got = c.read_bits(1, a, cnt)
                if got != coils[a:a + cnt]:
                    raise Fault("coils %d.. read %s, model %s" % (a, got, coils[a:a + cnt]))
            elif k == 5:
                got = c.read_regs(4, 10, 6)
                if got != [10000, 11000, 12000, 13000, 14000, 15000]:
                    raise Fault("input registers %s" % got)
            elif k == 6:
                a = rnd.randrange(55); vals = [rnd.randrange(65536) for _ in range(2)]
                vals = [0xBEEF if v == 0xDEAD else v for v in vals]
                got = c.read_write(a, 3, a, vals)
                holding[a:a + 2] = vals
                if got != holding[a:a + 3]:
                    raise Fault("fc 23 read %s, model %s" % (got, holding[a:a + 3]))
            else:
                got = c.read_regs(3, 60, 10)
                if got != ("exception", 2):
                    raise Fault("past the map answered %s" % (got,))
            done += 1
        except Fault as e:
            faults += 1
            print("fault at transaction %d: %s" % (done, e))
            if faults > 5:
                break
    dt = time.time() - t0
    after = c.arena()
    print("soak: %d transactions in %.1f s, %d faults, %d sent again after a timeout" %
          (done, dt, faults, c.retried - retried0))
    print("arena after:  live %d B, high-water %d B" % (after["live"], after["high"]))
    print("server: answered %d, exceptions %d, CRC errors %d, dropped %d, other units %d" %
          (after["answered"], after["exceptions"], after["crc_errors"], after["dropped"], after["others"]))
    ok = faults == 0 and done == n and before["live"] == after["live"] and before["high"] == after["high"]
    print("soak %s: live %d -> %d B, high-water %d -> %d B" %
          ("PASS" if ok else "FAIL", before["live"], after["live"], before["high"], after["high"]))
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qemu")
    ap.add_argument("--serial")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--unit", type=int, default=1)
    ap.add_argument("--soak", type=int, default=0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--no-session", action="store_true")
    ap.add_argument("--retries", type=int, default=0)
    a = ap.parse_args()
    line = QemuLine(a.qemu) if a.qemu else SerialLine(a.serial, a.baud)
    try:
        c = Client(line, a.unit)
        c.retries = a.retries
        # The first request also waits out the boot.
        for _ in range(20):
            try:
                c.read_regs(4, 0, 1)
                break
            except Fault:
                time.sleep(0.25)
        good = True
        if not a.no_session:
            good &= session(c)
        if a.soak:
            good &= soak(c, a.soak, a.seed)
        print("RESULT %s" % ("PASS" if good else "FAIL"))
        return 0 if good else 1
    finally:
        line.close()


sys.exit(main())
