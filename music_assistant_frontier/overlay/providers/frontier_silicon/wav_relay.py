"""One MA PCM response, one Frontier renderer, resumable canonical RIFF/WAVE.

The firmware distributes the audio. The relay never contacts an individual
group member. MA supplies one ordinary PCM stream; HEAD is side-effect free.
"""
from __future__ import annotations

import asyncio
import logging
import math
import re
import struct
from collections import deque
from uuid import uuid4

from aiohttp import ClientError, ClientTimeout, web

MIME = "audio/x-wav"
LIVE_SECONDS = 3600  # unchanged standalone WAV24 declaration
GROUP_LIVE_SECONDS = 2 * 3600
RENEW_LEAD_SECONDS = 120
REPLAY_SECONDS = 60
# Buffer bytes, not a playback-speed throttle. The renderer pulls at its
# own pace; only finite memory and HTTP backpressure limit the relay.
PREFETCH_BYTES = 16 * 1024 * 1024
RECONNECT_SECONDS = 25
CHUNK = 64 * 1024


def wave_size(rate: int, duration: float | None, bits: int = 24) -> int:
    if rate not in (44100, 48000):
        raise ValueError("Unsupported Frontier sample rate")
    if bits not in (16, 24):
        raise ValueError("Unsupported Frontier WAV bit depth")
    frame_bytes = 2 * (bits // 8)
    seconds = (GROUP_LIVE_SECONDS if bits == 16 else LIVE_SECONDS) if duration is None else float(duration)
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("Invalid WAV duration")
    frames = round(seconds * rate)
    if not 0 < frames * frame_bytes <= 0xFFFFFFFF - 36:
        raise ValueError("WAV exceeds the RIFF size limit")
    return 44 + frames * frame_bytes


def wave_header(rate: int, size: int, bits: int = 24) -> bytes:
    if bits not in (16, 24):
        raise ValueError("Unsupported Frontier WAV bit depth")
    frame_bytes = 2 * (bits // 8)
    return struct.pack(
        "<4sI4s4sIHHIIHH4sI", b"RIFF", size - 8, b"WAVE", b"fmt ", 16,
        1, 2, rate, rate * frame_bytes, frame_bytes, bits, b"data", size - 44,
    )


def byte_range(value: str | None, size: int) -> tuple[int, int, int]:
    """Inclusive endpoints; one RFC byte range only."""
    if value is None:
        return 200, 0, size - 1
    match = re.fullmatch(r"bytes=(\d{0,16})-(\d{0,16})", value.strip())
    if not match or not any(match.groups()):
        raise ValueError("Invalid or multiple Range")
    first, last = match.groups()
    if not first:
        suffix = int(last)
        if suffix <= 0:
            raise ValueError("Empty suffix")
        return 206, max(0, size - suffix), size - 1
    start = int(first)
    end = min(int(last), size - 1) if last else size - 1
    if start >= size or end < start:
        raise ValueError("Unsatisfiable Range")
    return 206, start, end


class ReplayBuffer:
    """Absolute byte positions, retaining a bounded window of the PCM body."""

    def __init__(self, header: bytes, capacity: int):
        self.header = header
        self.capacity = capacity
        self.start = self.end = len(header)
        self.chunks: deque[tuple[int, bytes]] = deque()

    def append(self, chunk: bytes):
        if not chunk:
            return
        self.chunks.append((self.end, chunk))
        self.end += len(chunk)
        while self.chunks and self.end - self.chunks[0][0] > self.capacity:
            offset, data = self.chunks.popleft()
            if self.end - offset - len(data) < self.capacity:
                # Trim just the portion outside the window.
                n = self.end - offset - self.capacity
                self.chunks.appendleft((offset + n, data[n:]))
                break
        self.start = self.chunks[0][0] if self.chunks else self.end

    def available(self, offset: int) -> bool:
        return (offset < len(self.header) and self.start == len(self.header)) or offset >= self.start

    def read(self, offset: int, limit: int) -> bytes:
        if offset < len(self.header):
            return self.header[offset:offset + limit]
        if offset < self.start:
            raise ValueError("Requested audio is outside the replay window")
        for start, data in self.chunks:
            if start <= offset < start + len(data):
                idx = offset - start
                return data[idx:idx + limit]
        return b""


class WavRelay:
    def __init__(self, manager, player_id, ip, upstream, rate, duration, bits: int = 24):
        self.manager = manager
        self.player_id = player_id
        self.ip = ip
        self.upstream = upstream
        self.rate = rate
        self.live = duration is None
        self.bits = bits
        self.rolling = self.live and bits == 16
        self.size = wave_size(rate, duration, bits)
        self.segment_bytes = self.size - 44
        self.frame_bytes = 2 * (bits // 8)
        self.byte_rate = rate * self.frame_bytes
        # Keep approximately the same audio-duration budget when switching
        # between 16- and 24-bit PCM, rather than increasing latency.
        self.prefetch_bytes = PREFETCH_BYTES * self.frame_bytes // 6
        self.buffer = ReplayBuffer(
            wave_header(rate, self.size, bits),
            self.byte_rate * REPLAY_SECONDS + self.prefetch_bytes
        )
        self.path = "/frontier-wav/" + uuid4().hex + ".wav"
        self.url = manager.streams.base_url + self.path
        self.changed = asyncio.Condition()
        self.reader = None
        self.cursor = 0
        self.high_water = 0
        self.producer = None
        self.expiry = None
        self.done = False
        self.closed = False
        self.failed = False
        self.max_source_wait = 0.0
        self.unregister = manager.streams.register_dynamic_route(self.path, self.serve)
        self.logger = manager.logger
        self.segment_index = 0
        self.highest_get_segment = 0
        self.next_segment_url = None
        self.next_segment_staged = False
        self.next_stage_attempt_at = 0.0
        self.ordinary_next_boundary = None
        self.boundary_sent_at = None
        self.segment_routes = {}  # url -> (segment index, unregister)
        self.segment_routes[self.url] = (0, self.unregister)

    def confirm_segment(self, url):
        """Keep one upstream and bounded route count as the hardware changes URI."""
        if not self.rolling or url not in self.segment_routes:
            return False
        index = self.segment_routes[url][0]
        if index < self.segment_index or index > self.highest_get_segment:
            return False
        if index > self.segment_index:
            self.segment_index = index
            self.boundary_sent_at = None
            self.next_segment_url = None
            self.next_segment_staged = False
            self.next_stage_attempt_at = 0.0
            for old_url, (old_index, unregister) in list(self.segment_routes.items()):
                if old_index < index and old_url != self.url:
                    unregister()
                    del self.segment_routes[old_url]
            self.logger.info("Frontier live WAV segment %d confirmed for %s", index, self.player_id)
        return True

    def prepare_next_segment(self):
        """Allocate one future URI only near the current byte limit; HEAD is inert."""
        if (not self.rolling or self.closed or self.done or self.failed
                or self.next_segment_staged or self.ordinary_next_boundary is not None):
            return None
        if self.highest_get_segment != self.segment_index:
            return None
        boundary = 44 + (self.segment_index + 1) * self.segment_bytes
        if self.high_water < boundary - self.byte_rate * RENEW_LEAD_SECONDS:
            return None
        if self.producer is None or self.high_water < 44:
            return None
        now = asyncio.get_running_loop().time()
        if now < self.next_stage_attempt_at:
            return None
        self.next_stage_attempt_at = now + 20
        if self.next_segment_url is None:
            index = self.segment_index + 1
            path = "/frontier-wav/" + uuid4().hex + ".wav"
            url = self.manager.streams.base_url + path
            async def handle(request):
                return await self.serve(request, segment=index)
            self.segment_routes[url] = (index, self.manager.streams.register_dynamic_route(path, handle))
            self.next_segment_url = url
        return self.next_segment_url

    def yield_to_queue(self):
        """A successfully staged MA queue item always owns the next-URI slot."""
        if not self.rolling:
            return
        index = self.highest_get_segment
        self.ordinary_next_boundary = 44 + (index + 1) * self.segment_bytes
        if self.next_segment_url is not None:
            pending = self.segment_routes.get(self.next_segment_url)
            if pending and pending[0] > index:
                self.segment_routes.pop(self.next_segment_url)
                pending[1]()
                self.next_segment_url = None
                self.next_segment_staged = False

    def renewal_pending(self):
        """Only tolerate a brief STOPPED report at an actually delivered boundary."""
        return (self.next_segment_staged and self.ordinary_next_boundary is None
                and self.boundary_sent_at is not None
                and not self.closed and not self.failed
                and asyncio.get_running_loop().time() - self.boundary_sent_at < RECONNECT_SECONDS)

    def close(self):
        if self.closed:
            return
        self.closed = True
        for _, unregister in self.segment_routes.values():
            unregister()
        self.segment_routes.clear()
        if self.expiry:
            self.expiry.cancel()
            self.expiry = None
        if self.producer and not self.producer.done():
            self.producer.cancel()
        # Wake handlers blocked on data even if the task was cancelled before it ran.
        if self.reader:
            self.reader.cancel()
        self.reader = None

    def _expire_reader(self):
        self.expiry = None
        if self.reader is None and not self.done:
            self.logger.debug("Frontier WAV reconnect window expired for %s", self.player_id)
            self.manager.discard(self.url)

    def _has_room(self, size: int) -> bool:
        return self.reader is not None and (
            self.buffer.end - max(self.cursor, len(self.buffer.header)) + size
            <= self.prefetch_bytes
        )

    async def _wait_for_room(self):
        async with self.changed:
            await self.changed.wait_for(lambda: self.closed or self._has_room(CHUNK))

    async def _append(self, data: bytes):
        async with self.changed:
            # Re-check after the async upstream read: a reconnect may have
            # moved the active reader backwards meanwhile. Never overwrite
            # unread PCM even if the request changed during that read.
            await self.changed.wait_for(lambda: self.closed or self._has_room(len(data)))
            if self.closed:
                return
            self.buffer.append(data)
            self.changed.notify_all()

    async def _produce(self):
        # HTTP read boundaries are arbitrary; finite PCM may end mid-frame.
        # Do not publish a partial sample frame to the renderer or replay cache.
        tail = b""
        source_bytes = 0
        try:
            # One producer per URL and at most one source HTTP request per radio.
            # A prefetch GET for SetNext cannot start a second source concurrently.
            async with self.manager.locks.setdefault(self.player_id, asyncio.Lock()):
                if self.closed:
                    return
                async with self.manager.http_session.get(
                    self.upstream, allow_redirects=False, auto_decompress=False,
                    timeout=ClientTimeout(total=None, connect=10, sock_read=35),
                    headers={"Accept-Encoding": "identity"},
                ) as source:
                    if source.status != 200:
                        raise ValueError(f"MA PCM response status {source.status}")
                    # The internal endpoint requests raw PCM at exactly the
                    # bit depth advertised in the WAV header. Reject explicitly
                    # mismatched PCM formats and non-PCM responses.
                    if not (source.content_type.startswith("audio/")
                            and ("pcm" in source.content_type or f"s{self.bits}le" in source.content_type)):
                        raise ValueError(f"Unexpected MA PCM content type {source.content_type}")
                    depth = re.search(r"(?:bitrate|bit_depth)=([0-9]+)",
                                      source.headers.get("Content-Type", ""))
                    if depth is not None and int(depth.group(1)) != self.bits:
                        raise ValueError("MA PCM depth does not match Frontier WAV header")
                    while not self.closed:
                        if self.ordinary_next_boundary is not None and self.buffer.end >= self.ordinary_next_boundary:
                            break
                        if self.rolling or self.buffer.end < self.size:
                            await self._wait_for_room()
                        if self.closed:
                            break
                        loop = asyncio.get_running_loop()
                        read_started = loop.time()
                        data = await source.content.read(CHUNK)
                        self.max_source_wait = max(self.max_source_wait, loop.time() - read_started)
                        if not data:
                            break
                        source_bytes += len(data)
                        if not self.live or self.rolling:
                            data = tail + data
                            aligned = len(data) // self.frame_bytes * self.frame_bytes
                            tail, data = data[aligned:], data[:aligned]
                            if not data:
                                continue
                        if self.rolling:
                            if self.ordinary_next_boundary is not None:
                                remaining = self.ordinary_next_boundary - self.buffer.end
                                if remaining <= 0:
                                    break
                                data = data[:remaining]
                            await self._append(data)
                            continue
                        remaining = self.size - self.buffer.end
                        if remaining <= 0:
                            self.logger.warning("Frontier WAV exceeded its declared duration for %s", self.player_id)
                            self.failed = True
                            break
                        await self._append(data[:remaining])
                        if len(data) > remaining:
                            self.logger.warning("Frontier WAV exceeded its declared duration for %s", self.player_id)
                            self.failed = True
                            break
                        if self.live and self.buffer.end == self.size:
                            self.logger.info("Frontier WAV live declaration reached its limit for %s", self.player_id)
                            break
                    if not self.closed and not self.live:
                        missing = self.size - self.buffer.end
                        if tail:
                            self.logger.warning(
                                "Frontier WAV discarded incomplete final PCM frame for %s: "
                                "%d bytes (frame size %d)",
                                self.player_id, len(tail), self.frame_bytes,
                            )
                        self.logger.debug(
                            "Frontier WAV source EOF for %s: uri=%s source_bytes=%d "
                            "complete_pcm_bytes=%d declared_pcm_bytes=%d missing_bytes=%d "
                            "tail_bytes=%d failed=%s",
                            self.player_id, self.path, source_bytes, self.buffer.end - 44,
                            self.size - 44, missing, len(tail), self.failed,
                        )
                        # MA duration is metadata, not necessarily an exact sample count.
                        # Only compensate sub-second rounding at a natural EOF. A
                        # substantial shortfall is an error, not minutes of silence.
                        if 0 < missing <= self.byte_rate and not self.failed:
                            if (self.buffer.end - 44) % self.frame_bytes:
                                raise ValueError("Incomplete PCM sample frame")
                            self.logger.debug("Frontier WAV duration rounding: %d bytes", missing)
                            while missing:
                                await self._wait_for_room()
                                if self.closed:
                                    break
                                n = min(missing, CHUNK // self.frame_bytes * self.frame_bytes)
                                await self._append(bytes(n))
                                missing -= n
                        elif missing > 0:
                            self.failed = True
                            self.logger.warning("Frontier WAV source ended %d bytes early for %s", missing, self.player_id)
        except asyncio.CancelledError:
            raise
        except (ClientError, TimeoutError, ValueError, OSError) as exc:
            self.failed = True
            self.logger.warning(
                "Frontier WAV source failed for %s: %s: %s (uri=%s source_bytes=%d "
                "buffered_pcm_bytes=%d declared_pcm_bytes=%d)",
                self.player_id, type(exc).__name__, exc, self.path, source_bytes,
                self.buffer.end - 44, self.size - 44,
            )
        finally:
            async with self.changed:
                self.done = True
                self.changed.notify_all()

    async def serve(self, request: web.Request, segment: int = 0):
        if self.closed:
            raise web.HTTPNotFound()
        if request.remote != self.ip:
            raise web.HTTPForbidden()
        if request.method not in ("GET", "HEAD"):
            raise web.HTTPMethodNotAllowed(request.method, ["GET", "HEAD"])
        base = segment * self.segment_bytes
        try:
            status, start, end = byte_range(request.headers.get("Range"), self.size)
            # Later headers are virtual; there is one absolute PCM address space.
            data_start = base + max(44, start) if segment else start
            if request.method == "GET" and (
                (self.rolling and (
                    segment < self.highest_get_segment
                    or (self.ordinary_next_boundary is not None and base + 44 >= self.ordinary_next_boundary)
                    or (segment > self.highest_get_segment and self.high_water < base + 44)
                ))
                or not self.buffer.available(data_start)
                or data_start > self.buffer.end
                or (self.done and data_start >= self.buffer.end)
            ):
                raise ValueError("Range unavailable in replay window")
        except ValueError:
            raise web.HTTPRequestRangeNotSatisfiable(headers={"Content-Range": f"bytes */{self.size}"}) from None
        headers = {
            "Content-Type": MIME, "Content-Length": str(end - start + 1),
            "Accept-Ranges": "bytes", "Cache-Control": "no-store",
            "transferMode.dlna.org": "Streaming",
        }
        if status == 206:
            headers["Content-Range"] = f"bytes {start}-{end}/{self.size}"
        if request.method == "HEAD":
            return web.Response(status=status, headers=headers)
        current = asyncio.current_task()
        if self.expiry:
            self.expiry.cancel()
            self.expiry = None
        prior = self.reader
        self.reader = current
        self.cursor = base + start if not segment else base + max(44, start)
        self.highest_get_segment = max(self.highest_get_segment, segment)
        # The newest GET supersedes a stranded previous socket, not the PCM source.
        if prior and prior is not current:
            prior.cancel()
        async with self.changed:
            self.changed.notify_all()
        if self.producer is None:
            self.producer = asyncio.create_task(self._produce())
        self.logger.debug("Frontier WAV GET for %s offset=%d replay=%s", self.player_id, start, start < self.high_water)
        resp = web.StreamResponse(status=status, headers=headers)
        pos = start
        loop = asyncio.get_running_loop()
        report_at = loop.time() + 15
        last_report_pos = start
        max_data_wait = max_write_wait = 0.0
        try:
            # Serve available PCM immediately; leave buffering to the renderer.
            await resp.prepare(request)
            while pos <= end and not self.closed:
                waiting_since = loop.time()
                async with self.changed:
                    await self.changed.wait_for(lambda: self.closed or self.done or pos < 44 or base + pos < self.buffer.end)
                    if self.closed:
                        break
                    limit = min(CHUNK, end - pos + 1)
                    data = (self.buffer.header[pos:pos + limit] if pos < 44
                            else self.buffer.read(base + pos, limit))
                max_data_wait = max(max_data_wait, loop.time() - waiting_since)
                if not data:
                    break
                write_started = loop.time()
                await resp.write(data)
                max_write_wait = max(max_write_wait, loop.time() - write_started)
                pos += len(data)
                async with self.changed:
                    if self.reader is current:
                        self.cursor = base + max(44, pos) if segment else pos
                        self.high_water = max(self.high_water, base + pos)
                        if (self.rolling and self.next_segment_staged and pos == self.size
                                and segment == self.segment_index and self.boundary_sent_at is None):
                            self.boundary_sent_at = loop.time()
                        self.changed.notify_all()
                if loop.time() >= report_at:
                    self.logger.debug(
                        "Frontier WAV delivery %s: offset=%d delivered=%d queued_audio=%.2fs "
                        "source_read_max=%.3fs wait_pcm_max=%.3fs write_max=%.3fs",
                        self.player_id, pos, pos - last_report_pos,
                        max(0, self.buffer.end - base - pos) / (self.byte_rate),
                        self.max_source_wait, max_data_wait, max_write_wait,
                    )
                    report_at = loop.time() + 15
                    last_report_pos = pos
                    self.max_source_wait = max_data_wait = max_write_wait = 0.0
            if pos <= end:
                resp.force_close()
                if request.transport is not None:
                    request.transport.close()
            return resp
        except (ConnectionError, TimeoutError, ValueError):
            resp.force_close()
            return resp
        except asyncio.CancelledError:
            resp.force_close()
            if request.transport is not None:
                request.transport.close()
            raise
        finally:
            if not self.live:
                self.logger.debug(
                    "Frontier WAV GET finished for %s: uri=%s offset=%d end=%d "
                    "delivered=%d complete=%s source_done=%s closed=%s failed=%s",
                    self.player_id, self.path, pos, end, pos - start,
                    pos > end, self.done, self.closed, self.failed,
                )
            if self.reader is current:
                self.reader = None
                if not self.closed and not self.done:
                    self.expiry = asyncio.get_running_loop().call_later(RECONNECT_SECONDS, self._expire_reader)


class LpcmRelay(WavRelay):
    """Headerless signed big-endian stereo PCM; no live duration or rollover."""
    lpcm = True

    def __init__(self, manager, player_id, ip, upstream, rate, duration):
        if rate not in (44100, 48000):
            raise ValueError("Unsupported LPCM sample rate")
        self.manager, self.player_id, self.ip = manager, player_id, ip
        self.upstream, self.rate, self.bits = upstream, rate, 16
        self.live = duration is None
        self.rolling = False
        # Known finite tracks retain MA's existing duration/range behavior.
        # Live streams are truly lengthless, not a fictional huge file.
        self.size = None if self.live else wave_size(rate, duration, 16) - 44
        self.frame_bytes, self.byte_rate = 4, rate * 4
        self.prefetch_bytes = PREFETCH_BYTES * 4 // 6
        self.buffer = ReplayBuffer(b"", self.byte_rate * REPLAY_SECONDS + self.prefetch_bytes)
        self.mime = f"audio/L16;rate={rate};channels=2"
        self.path = "/frontier-lpcm/" + uuid4().hex + ".l16"
        self.url = manager.streams.base_url + self.path
        self.changed = asyncio.Condition()
        self.reader = self.producer = self.expiry = None
        self.cursor = self.high_water = 0
        self.done = self.closed = self.failed = False
        self.paused = False
        self.resume_offset = None
        self.logger = manager.logger
        self.unregister = manager.streams.register_dynamic_route(self.path, self.serve)
        self.segment_routes = {self.url: (0, self.unregister)}

    def mark_paused(self, paused, position_ms=None):
        self.paused = paused
        if paused:
            if self.expiry:
                self.expiry.cancel()
                self.expiry = None
            if type(position_ms) is int and position_ms >= 0:
                offset = (position_ms * self.rate // 1000) * 4
                if self.buffer.start <= offset <= self.high_water:
                    self.resume_offset = offset
        elif self.reader is None and not self.done and not self.closed:
            if self.expiry:
                self.expiry.cancel()
            self.expiry = asyncio.get_running_loop().call_later(RECONNECT_SECONDS, self._expire_reader)

    def _expire_reader(self):
        if self.paused:
            self.expiry = None
        else:
            super()._expire_reader()

    async def _produce(self):
        tail = b""
        try:
            async with self.manager.locks.setdefault(self.player_id, asyncio.Lock()):
                if self.closed:
                    return
                async with self.manager.http_session.get(
                    self.upstream, allow_redirects=False, auto_decompress=False,
                    timeout=ClientTimeout(total=None, connect=10, sock_read=35),
                    headers={"Accept-Encoding": "identity"},
                ) as source:
                    if source.status != 200 or not (
                        source.content_type.startswith("audio/")
                        and ("pcm" in source.content_type or "s16le" in source.content_type)
                    ):
                        raise ValueError("Unexpected internal LPCM source")
                    depth = re.search(r"(?:bitrate|bit_depth)=([0-9]+)", source.headers.get("Content-Type", ""))
                    if depth is not None and int(depth.group(1)) != 16:
                        raise ValueError("LPCM requires 16-bit source PCM")
                    while not self.closed:
                        if self.size is not None and self.buffer.end >= self.size:
                            break
                        await self._wait_for_room()
                        if self.closed:
                            break
                        chunk = await source.content.read(CHUNK)
                        if not chunk:
                            break
                        data = tail + chunk
                        aligned = len(data) // 4 * 4
                        tail, data = data[aligned:], data[:aligned]
                        if self.size is not None:
                            data = data[:self.size - self.buffer.end]
                        if data:
                            # MA produces little-endian PCM. Swap every complete
                            # sample without touching its value or channel order.
                            out = bytearray(len(data))
                            out[0::2], out[1::2] = data[1::2], data[0::2]
                            await self._append(bytes(out))
                    if tail:
                        self.logger.debug("Frontier LPCM discarded incomplete final frame")
                    if self.size is not None and not self.closed:
                        missing = self.size - self.buffer.end
                        if 0 < missing <= self.byte_rate:
                            while missing and not self.closed:
                                await self._wait_for_room()
                                n = min(missing, CHUNK)
                                await self._append(bytes(n))
                                missing -= n
                        elif missing > 0:
                            raise ValueError("Finite LPCM source ended early")
        except asyncio.CancelledError:
            raise
        except (ClientError, TimeoutError, ValueError, OSError) as exc:
            self.failed = True
            self.logger.warning("Frontier LPCM source failed for %s: %s", self.player_id, exc)
        finally:
            async with self.changed:
                self.done = True
                self.changed.notify_all()

    async def serve(self, request):
        if self.closed:
            raise web.HTTPNotFound()
        if request.remote != self.ip:
            raise web.HTTPForbidden()
        if request.method not in ("GET", "HEAD"):
            raise web.HTTPMethodNotAllowed(request.method, ["GET", "HEAD"])
        headers = {"Content-Type": self.mime, "Cache-Control": "no-store",
                   "transferMode.dlna.org": "Streaming", "Connection": "close"}
        status, pos, end = 200, 0, None
        if self.size is not None:
            try:
                status, pos, end = byte_range(request.headers.get("Range"), self.size)
            except ValueError:
                raise web.HTTPRequestRangeNotSatisfiable(headers={"Content-Range": f"bytes */{self.size}"}) from None
            headers.update({"Content-Length": str(end - pos + 1), "Accept-Ranges": "bytes"})
            if status == 206:
                headers["Content-Range"] = f"bytes {pos}-{end}/{self.size}"
        elif request.method == "GET":
            # The radio's lengthless GET has no Range. Resume from a reported
            # pause position in the bounded replay window, otherwise from the
            # last delivered frame; never restart the whole live source.
            pos = self.resume_offset if self.resume_offset is not None else self.high_water
            self.resume_offset = None
        if request.method == "GET" and not self.buffer.start <= pos <= self.buffer.end:
            raise web.HTTPRequestRangeNotSatisfiable()
        if request.method == "HEAD":
            resp = web.StreamResponse(status=status, headers=headers)
            if self.live:
                resp.enable_chunked_encoding()
                resp.headers["Transfer-Encoding"] = "chunked"
            resp.force_close()
            return resp
        if self.expiry:
            self.expiry.cancel()
            self.expiry = None
        current = asyncio.current_task()
        prior = self.reader
        self.reader, self.cursor = current, pos
        if prior and prior is not current:
            prior.cancel()
        async with self.changed:
            self.changed.notify_all()
        if self.producer is None:
            self.producer = asyncio.create_task(self._produce())
        resp = web.StreamResponse(status=status, headers=headers)
        if self.live:
            resp.enable_chunked_encoding()
        resp.force_close()
        self.logger.debug("Frontier LPCM GET %s offset=%d live=%s", self.player_id, pos, self.live)
        try:
            await resp.prepare(request)
            while not self.closed and (end is None or pos <= end):
                async with self.changed:
                    await self.changed.wait_for(lambda: self.closed or self.done or pos < self.buffer.end)
                    if self.closed:
                        break
                    data = self.buffer.read(pos, CHUNK if end is None else min(CHUNK, end - pos + 1))
                if not data:
                    break
                await resp.write(data)
                pos += len(data)
                async with self.changed:
                    if self.reader is current:
                        self.cursor = pos
                        self.high_water = max(self.high_water, pos)
                        if not self.paused:
                            self.resume_offset = None
                        self.changed.notify_all()
            if self.failed or self.closed or (end is not None and pos <= end):
                if request.transport is not None:
                    request.transport.close()
            return resp
        except (ConnectionError, TimeoutError, ValueError):
            resp.force_close()
            return resp
        except asyncio.CancelledError:
            if request.transport is not None:
                request.transport.close()
            raise
        finally:
            if self.reader is current:
                self.reader = None
                if not self.closed and not self.done and not self.paused:
                    self.expiry = asyncio.get_running_loop().call_later(RECONNECT_SECONDS, self._expire_reader)


class WavRelayManager:
    def __init__(self, streams, http_session, logger: logging.Logger):
        self.streams = streams
        self.http_session = http_session
        self.logger = logger
        self.sessions: dict[str, WavRelay] = {}
        self.locks: dict[str, asyncio.Lock] = {}

    def create(self, player_id, ip, upstream, rate, duration, bits: int = 24, *, lpcm: bool = False):
        if not upstream.startswith(self.streams.base_url + "/"):
            raise ValueError("Only MA-generated internal streams may be relayed")
        if lpcm and bits != 16:
            raise ValueError("LPCM requires 16 bits")
        relay = (LpcmRelay(self, player_id, ip, upstream, rate, duration) if lpcm
                 else WavRelay(self, player_id, ip, upstream, rate, duration, bits))
        self.sessions[relay.url] = relay
        return relay

    def get(self, url):
        if url in self.sessions:
            return self.sessions[url]
        return next((relay for relay in self.sessions.values() if url in relay.segment_routes), None)

    def discard(self, url):
        if relay := self.get(url):
            self.sessions.pop(relay.url, None)
            relay.close()

    def discard_player(self, player_id):
        for url, relay in list(self.sessions.items()):
            if relay.player_id == player_id:
                self.discard(url)

    async def close(self):
        tasks = [relay.producer for relay in self.sessions.values() if relay.producer]
        for url in list(self.sessions):
            self.discard(url)
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
