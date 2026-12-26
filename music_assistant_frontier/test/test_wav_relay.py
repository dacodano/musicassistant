"""HTTP and binary regression checks; runs both offline and in the MA image."""
import asyncio
import importlib.util
import logging
from pathlib import Path
import struct
import unittest
from types import SimpleNamespace
import wave
import io

from aiohttp import ClientPayloadError, ClientSession, web

try:
    from music_assistant.providers.frontier_silicon.wav_relay import (
        WavRelayManager, ReplayBuffer, byte_range, wave_header, wave_size,
    )
except ModuleNotFoundError:
    path = Path(__file__).resolve().parents[1] / "overlay/providers/frontier_silicon/wav_relay.py"
    spec = importlib.util.spec_from_file_location("frontier_wav_relay", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    WavRelayManager = module.WavRelayManager
    ReplayBuffer = module.ReplayBuffer
    byte_range = module.byte_range
    wave_header = module.wave_header
    wave_size = module.wave_size


class BinaryTests(unittest.TestCase):
    def test_wave_format(self):
        for rate in (44100, 48000):
            size = wave_size(rate, 25)
            header = wave_header(rate, size)
            self.assertEqual(len(header), 44)
            self.assertEqual(struct.unpack_from("<I", header, 4)[0], size - 8)
            self.assertEqual(struct.unpack_from("<I", header, 40)[0], size - 44)
            with wave.open(io.BytesIO(header)) as w:
                self.assertEqual((w.getframerate(), w.getsampwidth(), w.getnchannels(), w.getnframes()),
                                 (rate, 3, 2, rate * 25))
        self.assertEqual(wave_size(44100, None), 952560044)
        self.assertEqual(wave_size(44100, 25), 6615044)

    def test_wave_16_bit(self):
        for rate in (44100, 48000):
            size = wave_size(rate, 25, 16)
            header = wave_header(rate, size, 16)
            self.assertEqual(size, 44 + 25 * rate * 4)
            self.assertEqual(struct.unpack_from("<I", header, 4)[0], size - 8)
            self.assertEqual(struct.unpack_from("<I", header, 28)[0], rate * 4)
            self.assertEqual(struct.unpack_from("<I", header, 40)[0], size - 44)
            with wave.open(io.BytesIO(header)) as w:
                self.assertEqual((w.getframerate(), w.getsampwidth(), w.getnchannels(),
                                  w.getnframes()), (rate, 2, 2, rate * 25))
            self.assertEqual(wave_size(rate, None, 16), 44 + 7200 * rate * 4)
            self.assertEqual(wave_size(rate, None, 24), 44 + 3600 * rate * 6)

    def test_ranges(self):
        self.assertEqual(byte_range("bytes=308940-", 952560044), (206, 308940, 952560043))
        self.assertEqual(byte_range("bytes=0-63", 100), (206, 0, 63))
        self.assertEqual(byte_range("bytes=-12", 100), (206, 88, 99))
        self.assertEqual(byte_range(None, 100), (200, 0, 99))
        for bad in ("bytes=100-", "bytes=-0", "bytes=4-2", "bytes=1-2,3-4"):
            with self.assertRaises(ValueError):
                byte_range(bad, 100)

    def test_window(self):
        buffer = ReplayBuffer(b"HEAD", 12)
        buffer.append(b"0123456789")
        buffer.append(b"abcdef")
        self.assertEqual(buffer.start, 8)
        self.assertEqual(buffer.end, 20)
        self.assertEqual(buffer.read(8, 1024), b"456789")
        self.assertEqual(buffer.read(14, 1024), b"abcdef")
        with self.assertRaises(ValueError):
            buffer.read(7, 4)


class HttpTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = 0
        self.live_gate = asyncio.Event()
        self.active = 0
        self.max_active = 0
        self.data = bytes(range(251)) * 6325
        self.data = self.data[:len(self.data) // 6 * 6]
        self.routes = {}
        app = web.Application()
        app.router.add_get("/single/a.pcm", self.pcm)
        app.router.add_route("*", "/frontier-wav/{name}", self.route)
        app.router.add_route("*", "/frontier-lpcm/{name}", self.route)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        self.base = "http://127.0.0.1:" + str(site._server.sockets[0].getsockname()[1])
        self.client = ClientSession()
        def register(path, handler):
            self.routes[path] = handler
            return lambda: self.routes.pop(path, None)
        streams = SimpleNamespace(base_url=self.base, register_dynamic_route=register)
        self.manager = WavRelayManager(streams, self.client, logging.getLogger("test"))

    async def asyncTearDown(self):
        self.live_gate.set()
        await self.manager.close()
        await self.client.close()
        await self.runner.cleanup()

    async def route(self, request):
        if request.path not in self.routes:
            raise web.HTTPNotFound()
        return await self.routes[request.path](request)

    async def pcm(self, request):
        self.calls += 1
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        bits = int(request.query.get("bits", "24"))
        frame_bytes = 2 * (bits // 8)
        payload = self.data[:len(self.data) // frame_bytes * frame_bytes]
        truncate = int(request.query.get("truncate", "0"))
        if truncate:
            payload = payload[:-truncate]
        response = web.StreamResponse(headers={"Content-Type": f"audio/pcm;rate=44100;bitrate={bits};channels=2"})
        await response.prepare(request)
        try:
            for i in range(0, len(payload), 16384):
                await response.write(payload[i:i+16384])
                if i == 0 and request.query.get("gate") == "1":
                    await self.live_gate.wait()
                await asyncio.sleep(.001)
        except ConnectionError:
            pass
        finally:
            self.active -= 1
        return response

    def new(self, ip="127.0.0.1"):
        return self.manager.create("radio", ip, self.base + "/single/a.pcm", 44100,
                                   len(self.data) / (44100 * 6))

    async def test_head_then_reconnect(self):
        relay = self.new()
        size = len(self.data) + 44
        async with self.client.head(relay.url) as r:
            self.assertEqual(r.headers["Content-Length"], str(size))
            self.assertEqual(r.headers["Content-Type"], "audio/x-wav")
            self.assertEqual(r.status, 200)
        self.assertEqual(self.calls, 0)
        async with self.client.get(relay.url, headers={"Range": "bytes=0-400000"}) as r:
            self.assertEqual(r.status, 206)
            self.assertEqual(r.headers["Content-Range"], f"bytes 0-400000/{size}")
            first = await r.read()
        full = wave_header(44100, size) + self.data
        self.assertEqual(first, full[:400001])
        async with self.client.get(relay.url, headers={"Range": "bytes=308940-"}) as r:
            self.assertEqual(r.status, 206)
            self.assertEqual(await asyncio.wait_for(r.read(), 10), full[308940:])
        self.assertEqual(self.calls, 1)
        self.assertFalse(relay.failed)
        async with self.client.get(relay.url, headers={"Range": f"bytes={size}-"}) as r:
            self.assertEqual(r.status, 416)

    async def test_drop_full_connection_and_resume(self):
        relay = self.new()
        r = await self.client.get(relay.url, headers={"Range": "bytes=0-"})
        first = await r.content.readexactly(442260)
        r.close()
        async with self.client.get(relay.url, headers={"Range": "bytes=308940-"}) as r:
            self.assertEqual(r.status, 206)
            data = await asyncio.wait_for(r.read(), 10)
        full = wave_header(44100, relay.size) + self.data
        self.assertEqual(first, full[:442260])
        self.assertEqual(data, full[308940:])
        self.assertEqual(self.calls, 1)

    async def test_next_waits_for_current_source(self):
        a, b = self.new(), self.new()
        first = await self.client.get(a.url)
        await first.content.readexactly(1000)
        second = await self.client.get(b.url)
        async def read_b():
            return await second.read()
        pending = asyncio.create_task(read_b())
        await first.read()
        self.assertEqual(await asyncio.wait_for(pending, 10), wave_header(44100, b.size) + self.data)
        self.assertEqual(self.calls, 2)
        self.assertEqual(self.max_active, 1)

    async def test_16_bit_group_http_reconnect(self):
        payload = self.data[:len(self.data) // 4 * 4]
        for rate in (44100, 48000):
            relay = self.manager.create("radio", "127.0.0.1",
                                        self.base + "/single/a.pcm?bits=16", rate,
                                        len(payload) / (rate * 4), 16)
            size = len(payload) + 44
            full = wave_header(rate, size, 16) + payload
            async with self.client.head(relay.url) as r:
                self.assertEqual(r.headers["Content-Length"], str(size))
            before = self.calls
            async with self.client.get(relay.url, headers={"Range": "bytes=0-400000"}) as r:
                self.assertEqual(r.status, 206)
                self.assertEqual(await asyncio.wait_for(r.read(), 10), full[:400001])
            async with self.client.get(relay.url, headers={"Range": "bytes=308940-"}) as r:
                self.assertEqual(r.status, 206)
                self.assertEqual(await asyncio.wait_for(r.read(), 10), full[308940:])
            self.assertEqual(self.calls, before + 1)
            self.assertFalse(relay.failed)
            self.assertEqual(relay.byte_rate, rate * 4)
            self.manager.discard(relay.url)

    async def test_finite_partial_final_frame(self):
        # The source sends an odd Byte count, reproducing the .17 ValueError.
        # Only the incomplete frame may be replaced by the existing EOF padding.
        for bits in (16, 24):
            for missing in (1, 3, 48001):
                with self.subTest(bits=bits, missing=missing):
                    frame_bytes = 2 * (bits // 8)
                    payload = self.data[:len(self.data) // frame_bytes * frame_bytes]
                    relay = self.manager.create(
                        "radio", "127.0.0.1",
                        self.base + f"/single/a.pcm?bits={bits}&truncate={missing}",
                        48000, len(payload) / (48000 * frame_bytes), bits,
                    )
                    cutoff = (len(payload) - missing) // frame_bytes * frame_bytes
                    with self.assertLogs("test", level="WARNING") as logs:
                        async with self.client.get(relay.url) as r:
                            result = await asyncio.wait_for(r.read(), 10)
                        await asyncio.wait_for(relay.producer, 10)
                    self.assertTrue(any("incomplete final PCM frame" in line for line in logs.output))
                    self.assertEqual(result, wave_header(48000, relay.size, bits)
                                     + payload[:cutoff] + bytes(len(payload) - cutoff))
                    self.assertFalse(relay.failed)
                    self.assertEqual(relay.high_water, relay.size)
                    self.manager.discard(relay.url)

    async def test_finite_large_shortfall_is_not_padded(self):
        bits = 16
        frame_bytes = 4
        payload = self.data[:len(self.data) // frame_bytes * frame_bytes]
        missing = 498089  # reproduced from the I Amnesia -> Pictures user log
        relay = self.manager.create(
            "radio", "127.0.0.1",
            self.base + f"/single/a.pcm?bits={bits}&truncate={missing}",
            48000, len(payload) / (48000 * frame_bytes), bits,
        )
        cutoff = (len(payload) - missing) // frame_bytes * frame_bytes
        with self.assertLogs("test", level="WARNING") as logs:
            async with self.client.get(relay.url) as r:
                with self.assertRaises(ClientPayloadError):
                    await asyncio.wait_for(r.read(), 10)
            await asyncio.wait_for(relay.producer, 10)
        self.assertTrue(relay.failed)
        self.assertEqual(relay.buffer.end, cutoff + 44)
        self.assertEqual(relay.high_water, cutoff + 44)
        self.assertTrue(any("source ended" in line and "bytes early" in line
                            for line in logs.output))
        self.manager.discard(relay.url)

    async def test_byte_backpressure_no_two_second_ceiling(self):
        relay = self.new()
        # Smaller capacity for a deterministic check; source is not opened.
        relay.prefetch_bytes = 4 * 44100 * 6
        relay.reader = asyncio.current_task()
        relay.cursor = 44
        chunk = bytes(64 * 1024)
        limit = relay.prefetch_bytes // len(chunk)
        for _ in range(limit):
            await asyncio.wait_for(relay._append(chunk), 1)
        self.assertGreater(relay.buffer.end - relay.cursor, 3 * 44100 * 6)
        pending = asyncio.create_task(relay._append(chunk))
        await asyncio.sleep(.01)
        self.assertFalse(pending.done(), "Memory limit must apply real backpressure")
        async with relay.changed:
            relay.cursor += len(chunk)
            relay.changed.notify_all()
        await asyncio.wait_for(pending, 1)
        self.assertLessEqual(relay.buffer.end - relay.cursor, relay.prefetch_bytes)
        # Reconnect behind the old cursor while a read is in flight: wait
        # until the new reader catches up rather than dropping unread data.
        async with relay.changed:
            relay.cursor = 44
            relay.changed.notify_all()
        pending = asyncio.create_task(relay._append(chunk))
        await asyncio.sleep(.01)
        self.assertFalse(pending.done())
        self.assertEqual(relay.buffer.read(44, len(chunk)), chunk)
        async with relay.changed:
            relay.cursor += 2 * len(chunk)
            relay.changed.notify_all()
        await asyncio.wait_for(pending, 1)
        relay.reader = None

    async def test_live_immediate_pcm_and_range(self):
        relay = self.manager.create("radio", "127.0.0.1",
                                    self.base + "/single/a.pcm?gate=1", 44100, None)
        target = 44 + 44100 * 6 * 3
        end = target + 65535
        async with self.client.get(relay.url, headers={"Range": f"bytes=0-{end}"}) as r:
            try:
                # The source sends one small chunk, then deliberately waits.
                # Playback must receive it before the former 3s reserve exists.
                first = await asyncio.wait_for(r.content.readexactly(44 + 16384), 2)
                self.assertLess(relay.buffer.end, target)
                header = first[:44]
            finally:
                self.live_gate.set()
            rest = first[44:] + await asyncio.wait_for(r.read(), 8)
        self.assertEqual(header, wave_header(44100, relay.size))
        self.assertEqual(rest, self.data[:end + 1 - 44])
        async with self.client.get(relay.url, headers={"Range": "bytes=308940-374475"}) as r:
            self.assertEqual(await asyncio.wait_for(r.read(), 8),
                             (header + self.data)[308940:374476])
        self.assertEqual(self.calls, 1)

    async def test_live_16_bit_immediate_pcm(self):
        relay = self.manager.create("radio", "127.0.0.1",
                                    self.base + "/single/a.pcm?bits=16&gate=1", 48000, None, 16)
        target = 44 + 48000 * 4 * 3
        end = target + 65535
        async with self.client.get(relay.url, headers={"Range": f"bytes=0-{end}"}) as r:
            try:
                # The source sends one small chunk, then deliberately waits.
                # Playback must receive it before the former 3s reserve exists.
                first = await asyncio.wait_for(r.content.readexactly(44 + 16384), 2)
                self.assertLess(relay.buffer.end, target)
                header = first[:44]
            finally:
                self.live_gate.set()
            rest = first[44:] + await asyncio.wait_for(r.read(), 8)
        self.assertEqual(header, wave_header(48000, relay.size, 16))
        self.assertEqual(rest, self.data[:end + 1 - 44])
        self.assertEqual(self.calls, 1)

    async def test_group_live_rollover(self):
        # Accelerated segments: verify one HTTP source, virtual WAV headers,
        # exact PCM continuity, replay, and bounded URI count.
        from unittest.mock import patch
        globals_ = WavRelayManager.create.__globals__
        with patch.dict(globals_, {"GROUP_LIVE_SECONDS": 1}):
            relay = self.manager.create("radio", "127.0.0.1",
                                        self.base + "/single/a.pcm?bits=16", 48000, None, 16)
        relay.prefetch_bytes = 2 * 65536
        n = relay.segment_bytes
        header = wave_header(48000, 44 + n, 16)
        async with self.client.head(relay.url) as r:
            self.assertEqual(int(r.headers["Content-Length"]), 44+n)
        self.assertEqual(self.calls, 0)
        async with self.client.get(relay.url, headers={"Range":"bytes=0-65535"}) as r:
            a = await r.read()
        # Early GET of next URI cannot steal the current reader.
        b_url = relay.prepare_next_segment()
        self.assertIsNotNone(b_url)
        relay.next_segment_staged = True
        async with self.client.head(b_url) as r:
            self.assertEqual(r.status, 200)
        async with self.client.get(b_url) as r:
            self.assertEqual(r.status, 416)
        async with self.client.get(relay.url, headers={"Range":"bytes=65536-"}) as r:
            a += await r.read()
        self.assertEqual(a, header + self.data[:n])
        async with self.client.get(b_url) as r:
            b = await asyncio.wait_for(r.read(), 5)
        self.assertTrue(relay.confirm_segment(b_url))
        self.assertEqual(b, header + self.data[n:2*n])
        # Relative ranges must map to the second segment, not restart source.
        async with self.client.get(b_url, headers={"Range":"bytes=100-199"}) as r:
            self.assertEqual(await r.read(), b[100:200])
        c_url = relay.prepare_next_segment()
        self.assertIsNotNone(c_url)
        relay.next_segment_staged = True
        async with self.client.get(c_url) as r:
            c = await asyncio.wait_for(r.read(), 5)
        self.assertTrue(relay.confirm_segment(c_url))
        self.assertEqual(c, header + self.data[2*n:3*n])
        self.assertEqual(self.calls, 1)
        self.assertEqual(self.max_active, 1)
        self.assertTrue(relay.rolling)
        self.assertEqual(relay.high_water, 44+3*n)
        self.assertEqual(len(relay.segment_routes), 2)
        self.assertNotIn(b_url, relay.segment_routes)
        self.assertLessEqual(relay.buffer.end - relay.buffer.start, relay.buffer.capacity)
        self.manager.discard(c_url)
        self.assertEqual(len(self.routes), 0)

    async def test_group_live_header_two_hours(self):
        for rate in (44100, 48000):
            relay = self.manager.create("radio", "127.0.0.1",
                                        self.base + "/single/a.pcm?bits=16", rate, None, 16)
            self.assertEqual(relay.size, 44+2*3600*rate*4)
            self.assertEqual(struct.unpack_from("<I", relay.buffer.header, 40)[0], relay.size-44)
            self.assertIsNone(relay.prepare_next_segment())
            self.manager.discard(relay.url)
        self.assertEqual(self.calls, 0)

    async def test_group_live_renewal_only_near_limit_and_queue_priority(self):
        relay = self.manager.create("radio", "127.0.0.1",
                                    self.base + "/single/a.pcm?bits=16", 48000, None, 16)
        # No stage at start or during an ordinary track transition.
        relay.high_water = 44 + relay.byte_rate * 300
        self.assertIsNone(relay.prepare_next_segment())
        relay.producer = asyncio.create_task(asyncio.sleep(60))
        self.assertIsNone(relay.prepare_next_segment())
        relay.high_water = relay.size - relay.byte_rate * 60
        next_url = relay.prepare_next_segment()
        self.assertIsNotNone(next_url)
        relay.next_segment_staged = True
        self.assertFalse(relay.renewal_pending())
        self.assertIs(self.manager.get(next_url), relay)
        relay.yield_to_queue()
        self.assertEqual(relay.ordinary_next_boundary, relay.size)
        self.assertIsNone(self.manager.get(next_url))
        self.assertIsNone(relay.prepare_next_segment())
        async with self.client.head(next_url) as response:
            self.assertEqual(response.status, 404)
        self.assertFalse(relay.renewal_pending())
        self.assertEqual(self.calls, 0)
        self.manager.discard(relay.url)

    async def test_queue_priority_ends_old_pcm_at_current_boundary(self):
        from unittest.mock import patch
        with patch.dict(WavRelayManager.create.__globals__, {"GROUP_LIVE_SECONDS": 1}):
            relay = self.manager.create("radio", "127.0.0.1",
                                        self.base + "/single/a.pcm?bits=16", 48000, None, 16)
        relay.prefetch_bytes = 65536
        async with self.client.get(relay.url, headers={"Range":"bytes=0-65535"}) as r:
            first = await r.read()
        b_url = relay.prepare_next_segment()
        self.assertIsNotNone(b_url)
        relay.next_segment_staged = True
        relay.yield_to_queue()
        async with self.client.get(relay.url, headers={"Range":"bytes=65536-"}) as r:
            rest = await asyncio.wait_for(r.read(), 5)
        await asyncio.wait_for(relay.producer, 5)
        self.assertEqual(first + rest, relay.buffer.header + self.data[:relay.segment_bytes])
        self.assertLessEqual(relay.buffer.end, relay.size)
        self.assertTrue(relay.done)
        self.assertFalse(relay.failed)
        self.assertEqual(self.calls, 1)
        async with self.client.get(b_url) as r:
            self.assertEqual(r.status, 404)

    async def test_lpcm_finite_range_and_endian(self):
        for rate in (44100, 48000):
            with self.subTest(rate=rate):
                data = self.data[:len(self.data)//4*4]
                expected = bytearray(len(data))
                expected[::2], expected[1::2] = data[1::2], data[::2]
                relay = self.manager.create("radio", "127.0.0.1",
                    self.base + "/single/a.pcm?bits=16", rate, len(data)/(rate*4), 16, lpcm=True)
                before = self.calls
                async with self.client.head(relay.url) as r:
                    self.assertEqual(r.headers["Content-Type"], f"audio/L16;rate={rate};channels=2")
                    self.assertEqual(r.content_length, len(data))
                self.assertEqual(self.calls, before)
                async with self.client.get(relay.url, headers={"Range":"bytes=0-1023"}) as r:
                    self.assertEqual(r.status, 206)
                    self.assertEqual(await r.read(), expected[:1024])
                async with self.client.get(relay.url, headers={"Range":"bytes=1024-"}) as r:
                    self.assertEqual(await r.read(), expected[1024:])
                self.assertEqual(self.calls, before+1)
                self.assertFalse(relay.rolling)
                self.manager.discard(relay.url)

    async def test_lpcm_live_chunked_and_stop(self):
        data = self.data[:len(self.data)//4*4]
        expected = bytearray(len(data))
        expected[::2], expected[1::2] = data[1::2], data[::2]
        relay = self.manager.create("radio", "127.0.0.1",
            self.base + "/single/a.pcm?bits=16", 48000, None, 16, lpcm=True)
        self.assertIsNone(relay.size)
        self.assertFalse(relay.rolling)
        self.assertIsNone(relay.prepare_next_segment())
        async with self.client.head(relay.url) as r:
            self.assertNotIn("Content-Length", r.headers)
        self.assertEqual(self.calls, 0)
        async with self.client.get(relay.url) as r:
            self.assertNotIn("Content-Length", r.headers)
            self.assertEqual(r.headers["Transfer-Encoding"], "chunked")
            self.assertEqual(await r.read(), expected)
        self.assertEqual(self.calls, 1)
        self.manager.discard_player("radio")
        self.assertIsNone(self.manager.get(relay.url))
        async with self.client.get(relay.url) as r:
            self.assertEqual(r.status, 404)

    async def test_lpcm_pause_reconnect_same_source(self):
        relay = self.manager.create("radio", "127.0.0.1",
            self.base + "/single/a.pcm?bits=16&gate=1", 44100, None, 16, lpcm=True)
        r = await self.client.get(relay.url)
        first = await r.content.readexactly(16384)
        relay.mark_paused(True, 0)
        r.close()
        relay._expire_reader()
        self.assertIs(self.manager.get(relay.url), relay)
        self.assertEqual(relay.resume_offset, 0)
        self.live_gate.set()
        async with self.client.get(relay.url) as resumed:
            relay.mark_paused(False)
            self.assertEqual(await resumed.content.readexactly(len(first)), first)
            await resumed.read()
        self.assertEqual(self.calls, 1)
        self.manager.discard_player("radio")

    async def test_wrong_ip_forbidden(self):
        relay = self.new("192.168.7.40")
        async with self.client.get(relay.url) as r:
            self.assertEqual(r.status, 403)
        self.assertEqual(self.calls, 0)
        self.manager.discard(relay.url)
        async with self.client.get(relay.url) as r:
            self.assertEqual(r.status, 404)


if __name__ == "__main__":
    unittest.main()
