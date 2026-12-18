import http.client
import io
import unittest
import wave
import threading
from unittest.mock import Mock
from types import SimpleNamespace

import pcm_direct as pont
from reference import digest
from wav_stream import BPS, FRAME, RATE, STEP, serve, synchronize, next_write


class Pipe(unittest.TestCase):
    def test_reopening_does_not_accumulate_delay(self):
        # Le lecteur met 600 ms à rouvrir le flux après chaque changement de titre.
        now = 0
        pending = BPS // 2
        for _ in range(50):
            pending += 12 * STEP
            start = now
            for n in range(1, 101):
                pending -= STEP
                start, delay = next_write(start, n * STEP, STEP, pending, now)
                self.assertGreaterEqual(delay, 0)
                now += delay
                pending += round(delay * BPS)
            self.assertLessEqual(pending, BPS // 2 + STEP)
            self.assertGreaterEqual(pending, BPS // 2)
        self.assertEqual(next_write(1, STEP, STEP, BPS, 2), (1, 0))

    def test_exact(self):
        marker = pont.expected()
        self.assertEqual(len(marker), RATE // 4 * FRAME)
        self.assertEqual(digest(marker), "7124abedbc65b7183164d1cdfa8da9c168da154b8be78915883c1b1e80d178e7")
        output = pont.Stream("ecoute")
        for i in range(0, len(marker), 137):
            output.feed(marker[i:i+137])
        self.assertEqual(output(len(marker)), marker)
        self.assertEqual(output.padded, 0)
        self.assertFalse(output.overflow)

    def test_low(self):
        values = [-8388608, -8388607, -65535, -1, 0, 1, 65535, 8388607]
        packed = b"".join(v.to_bytes(3, "little", signed=True) for v in values)
        out = pont.low_level(packed)
        self.assertEqual([int.from_bytes(out[i:i+3], "little", signed=True) for i in range(0, len(out), 3)],
                         [-2, -2, -2, 0, 0, 0, 2, 2])
        self.assertEqual(pont.low_level(bytes(60)), bytes(60))
        stream = pont.Stream("niveau-test")
        stream.feed(pont.expected())
        self.assertEqual(stream(STEP), pont.low_level(pont.expected()[:STEP]))
        self.assertGreater(stream.output_nonzero, 0)

    def test_silence(self):
        st = pont.Stream()
        st.feed(pont.expected())
        self.assertEqual(st(STEP), bytes(STEP))
        self.assertTrue(st.nonzero)
        self.assertFalse(st.output_nonzero)
        with self.assertRaises(ValueError):
            pont.Stream("autre")

    def test_buffer(self):
        st = pont.Stream("ecoute")
        marker = pont.expected()
        st.feed(marker * 12)
        for i in range(12):
            self.assertEqual(st(len(marker)), marker)
        self.assertEqual(st.padded, 0)
        st.feed(bytes(pont.BUFFER_BYTES + 1))
        self.assertTrue(st.overflow)
        with self.assertRaises(ValueError):
            st(STEP)

    def test_http_listen(self):
        st = pont.Stream("ecoute")
        source = pont.expected() * 4
        st.feed(source)
        unit = SimpleNamespace(ip="127.0.0.1", local="127.0.0.1")
        with serve(unit, 1, st) as srv:
            conn = http.client.HTTPConnection(unit.ip, srv.server_port, timeout=4)
            try:
                conn.request("GET", srv.path)
                reply = conn.getresponse()
                self.assertEqual(reply.status, 200)
                wav = reply.read()
            finally:
                conn.close()
        with wave.open(io.BytesIO(wav)) as f:
            self.assertEqual(f.readframes(RATE), source)
        self.assertEqual(st.real, RATE)
        self.assertEqual(st.padded, 0)
        self.assertEqual(len(source), BPS)

    def test_synchronize(self):
        device = Mock()
        srv = SimpleNamespace(url="test", paused=threading.Event())
        device.call.return_value = {"CurrentURI": srv.url}
        synchronize(device, srv, "PLAYING", True)
        device.call.assert_called_with("Pause")
        self.assertTrue(srv.paused.is_set())
        synchronize(device, srv, "PAUSED_PLAYBACK", False)
        device.call.assert_called_with("Play", Speed="1")
        self.assertFalse(srv.paused.is_set())

    def test_no_interference(self):
        device = Mock()
        srv = SimpleNamespace(url="test", paused=threading.Event())
        device.call.return_value = {"CurrentURI": "other"}
        with self.assertRaises(ValueError):
            synchronize(device, srv, "PLAYING", True)
        device.call.assert_called_once_with("GetMediaInfo")
