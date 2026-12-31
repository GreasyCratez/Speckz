"""A small host for the built native library (ctypes), used by tests/test.py and tools/level.py."""
import ctypes as C
import json
import sys
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SR, B = 44100, 128
PARAMS = json.loads((ROOT / "build/params.json").read_text(encoding="utf-8"))["params"]
sys.path.insert(0, str(ROOT / "tools"))
import spec  # noqa: E402
IDS = spec.IDS
assert len(IDS) == len(PARAMS)
RANGE = {"volume": (-48.0, 6.0)}


class AE(C.Structure):
    pass


DISP = C.CFUNCTYPE(C.c_ssize_t, C.POINTER(AE), C.c_int32, C.c_int32, C.c_ssize_t, C.c_void_p, C.c_float)
SETP = C.CFUNCTYPE(None, C.POINTER(AE), C.c_int32, C.c_float)
GETP = C.CFUNCTYPE(C.c_float, C.POINTER(AE), C.c_int32)
PROC = C.CFUNCTYPE(None, C.POINTER(AE), C.c_void_p, C.c_void_p, C.c_int32)
AE._fields_ = [("magic", C.c_int32), ("dispatcher", DISP), ("process", C.c_void_p), ("setParameter", SETP), ("getParameter", GETP),
               ("numPrograms", C.c_int32), ("numParams", C.c_int32), ("numInputs", C.c_int32), ("numOutputs", C.c_int32),
               ("flags", C.c_int32), ("r1", C.c_ssize_t), ("r2", C.c_ssize_t), ("initialDelay", C.c_int32), ("a", C.c_int32),
               ("b", C.c_int32), ("c", C.c_float), ("object", C.c_void_p), ("user", C.c_void_p), ("uid", C.c_int32),
               ("version", C.c_int32), ("processReplacing", PROC)]


class TimeInfo(C.Structure):
    _fields_ = [("samplePos", C.c_double), ("sampleRate", C.c_double), ("nano", C.c_double), ("ppq", C.c_double), ("tempo", C.c_double),
                ("bar", C.c_double), ("cs", C.c_double), ("ce", C.c_double), ("num", C.c_int32), ("den", C.c_int32),
                ("smpte", C.c_int32), ("rate", C.c_int32), ("clock", C.c_int32), ("flags", C.c_int32)]


class Midi(C.Structure):
    _fields_ = [("type", C.c_int32), ("size", C.c_int32), ("delta", C.c_int32), ("flags", C.c_int32), ("len", C.c_int32),
                ("off", C.c_int32), ("data", C.c_ubyte * 4), ("detune", C.c_byte), ("vel", C.c_byte), ("r1", C.c_byte), ("r2", C.c_byte)]


class Events(C.Structure):
    _fields_ = [("n", C.c_int32), ("reserved", C.c_ssize_t), ("events", C.c_void_p * 32)]


HOST = C.CFUNCTYPE(C.c_ssize_t, C.c_void_p, C.c_int32, C.c_int32, C.c_ssize_t, C.c_void_p, C.c_float)
FAILS, NOTES = [], []


def check(ok, text):
    print(("ok   " if ok else "FAIL ") + text, flush=True)
    if not ok:
        FAILS.append(text)


lib = C.CDLL(str(ROOT / "build/native/speckz.dll"))
lib.VSTPluginMain.restype = C.POINTER(AE)
lib.VSTPluginMain.argtypes = [HOST]


class Plug:
    def __init__(self, sr=SR, block=B, **kw):
        self.sr, self.B, self.pos, self.playing = sr, block, 0, False
        self.ti = TimeInfo(sampleRate=sr, tempo=120.0, num=4, den=4, flags=(1 << 9) | (1 << 10))

        def host(e, op, index, value, ptr, opt):
            if op == 1:
                return 2400
            if op == 7:
                return C.addressof(self.ti)
            return 0

        self.cb = HOST(host)
        self.e = lib.VSTPluginMain(self.cb)
        self.a = self.e.contents
        self.d(0)
        self.d(10, opt=sr)
        self.d(11, value=block)
        self.d(12, value=1)
        self.set(**kw)

    def close(self):
        self.d(1)

    def d(self, op, index=0, value=0, ptr=None, opt=0.0):
        return self.a.dispatcher(self.e, op, index, value, ptr, opt)

    def set(self, **kw):
        """plain values by id (a choice may be given as its word)"""
        for k, v in kw.items():
            i = IDS.index(k)
            kind, choices = spec.P[i][2], spec.P[i][4]      # params.json calls a list of numbers "int": go by the spec
            if kind == spec.C:
                n = (choices.index(v) if isinstance(v, str) else v) / (len(choices) - 1)
            else:
                lo, hi = RANGE.get(k, (0.0, 1.0))
                n = (v - lo) / (hi - lo)
            self.a.setParameter(self.e, i, float(n))

    def norm(self, k):
        return self.a.getParameter(self.e, IDS.index(k))

    def text(self, k):
        b = C.create_string_buffer(256)
        self.d(7, index=IDS.index(k), ptr=C.cast(b, C.c_void_p))
        return b.value.decode()

    def program(self, n):
        self.d(2, value=n)

    def midi(self, *msgs):
        self.ms = [Midi(type=1, size=C.sizeof(Midi), data=(C.c_ubyte * 4)(*m, 0)) for m in msgs]
        ev = Events(n=len(msgs))
        for i, m in enumerate(self.ms):
            ev.events[i] = C.addressof(m)
        self.ev = ev
        self.d(25, ptr=C.addressof(ev))

    def on(self, note, vel=100):
        self.midi((0x90, note, vel))

    def off(self, note):
        self.midi((0x80, note, 0))

    def run(self, seconds, stereo=False):
        n = max(1, int(round(seconds * self.sr / self.B)))
        L, R = np.empty(n * self.B, np.float32), np.empty(n * self.B, np.float32)
        l, r = (C.c_float * self.B)(), (C.c_float * self.B)()
        vl, vr = np.ctypeslib.as_array(l), np.ctypeslib.as_array(r)
        chans = (C.c_void_p * 2)(C.addressof(l), C.addressof(r))
        for i in range(n):
            self.ti.flags = (1 << 9) | (1 << 10) | ((1 << 1) if self.playing else 0)
            self.ti.samplePos = self.pos
            self.ti.ppq = self.pos / self.sr * self.ti.tempo / 60.0
            self.a.processReplacing(self.e, chans, chans, self.B)
            self.pos += self.B
            L[i * self.B:(i + 1) * self.B] = vl
            R[i * self.B:(i + 1) * self.B] = vr
        return (L.astype(float), R.astype(float)) if stereo else L.astype(float)

    def state(self):
        ptr = C.c_void_p()
        n = self.d(23, ptr=C.cast(C.byref(ptr), C.c_void_p))
        return C.string_at(ptr, n)

    def restore(self, blob):
        buf = C.create_string_buffer(blob, len(blob))
        self.d(24, value=len(blob), ptr=C.cast(buf, C.c_void_p))


def db(v):
    return 20 * np.log10(max(float(v), 1e-12))


def rms(x):
    return db(np.sqrt(np.mean(np.square(x))))


def write_wav(path, x, sr=SR):
    x = np.atleast_2d(np.asarray(x).T).T
    with wave.open(str(path), "wb") as w:
        w.setnchannels(x.shape[1])
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
