"""Offline regression checks for actual native group transactions and DIDL."""

import asyncio
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock
from xml.etree import ElementTree as ET

from music_assistant.providers.frontier_silicon.fsapi import parse, decode_value, decode_list, FSAPI, FSError, TRANSPORT_OPTIMISATION, EQ_PRESET, EQ_PRESETS
from music_assistant.providers.frontier_silicon.groups import GroupState, change_members, native_udn, read_group, apply_transport_optimisation
from music_assistant.providers.frontier_silicon.metadata import didl
from music_assistant.providers.frontier_silicon.player import FrontierPlayer, GROUP_PCM_OVERRIDE, CONF_GROUP_PCM, group_network_config, GROUP_NETWORK_OVERRIDE, CONF_GROUP_NETWORK, parse_eq_presets
from music_assistant.providers.frontier_silicon.provider import FrontierProvider
from music_assistant_models.enums import PlayerFeature
from music_assistant_models.errors import PlayerCommandFailed

UDN = "12345678-1234-1234-1234-123456789abc"

class Radio:
    def __init__(self, ip):
        self.radio_name = ip
        self.group = GroupState(0, None)
        self.api = SimpleNamespace(ip=ip, set=AsyncMock(), list=AsyncMock())
        self.ensure_power = AsyncMock()
        self.refresh_group = AsyncMock()
        self.stop_for_group = AsyncMock()
        self.playback_state_is_active = False
        self.logger = SimpleNamespace(warning=lambda *a: None)


class NativeTests(unittest.IsolatedAsyncioTestCase):
    def eq_radio(self, ip, role, rows, current):
        radio = Radio(ip)
        radio.group = GroupState(role, "g" if role else None)
        radio._command_lock = asyncio.Lock()
        radio._last_eq_refresh = None
        radio._last_eq_log_state = None
        radio.logger = Mock()
        radio._eq_presets = {}
        radio._attr_sound_mode_list = []
        radio._attr_active_sound_mode = None
        radio._attr_supported_features = set()
        radio._optional = FrontierPlayer._optional.__get__(radio)
        radio._refresh_sound_modes = FrontierPlayer._refresh_sound_modes.__get__(radio)
        radio.api.list.return_value = rows
        radio.api.get = AsyncMock(return_value=current)
        radio.update_state = Mock()
        return radio

    async def test_native_eq_per_receiver(self):
        master = self.eq_radio("192.168.7.40", 2, [
            {"key": "0", "label": "Normal"}, {"key": "3", "label": "Rock"},
        ], 0)
        client = self.eq_radio("192.168.7.31", 1, [
            {"key": "1", "label": "Pop"}, {"key": "7", "label": "Jazz"},
        ], 1)
        for radio in (master, client):
            await radio._refresh_sound_modes()
            radio.api.list.assert_awaited_once_with(EQ_PRESETS)
            self.assertIn(PlayerFeature.SELECT_SOUND_MODE, radio._attr_supported_features)
        self.assertEqual([(m.id, m.name) for m in client._attr_sound_mode_list],
                         [("frontier_eq_1", "Pop"), ("frontier_eq_7", "Jazz")])
        self.assertEqual(client._attr_active_sound_mode, "frontier_eq_1")
        client.api.get.side_effect = [1, 7]
        await FrontierPlayer.select_sound_mode(client, "frontier_eq_7")
        client.api.set.assert_awaited_once_with(EQ_PRESET, 7)
        master.api.set.assert_not_awaited()
        client.ensure_power.assert_not_awaited()
        client.stop_for_group.assert_not_awaited()
        client.refresh_group.assert_not_awaited()
        self.assertEqual(client._attr_active_sound_mode, "frontier_eq_7")
        self.assertEqual(master._attr_active_sound_mode, "frontier_eq_0")
        client.api.get.side_effect = None
        client.api.get.return_value = 1
        await client._refresh_sound_modes()
        self.assertEqual(client._attr_active_sound_mode, "frontier_eq_1")

    async def test_native_eq_unsupported_and_invalid(self):
        radio = self.eq_radio("192.168.7.31", 1, [], None)
        await radio._refresh_sound_modes()
        self.assertNotIn(PlayerFeature.SELECT_SOUND_MODE, radio._attr_supported_features)
        radio.api.get.assert_not_awaited()
        with self.assertRaises(PlayerCommandFailed):
            await FrontierPlayer.select_sound_mode(radio, "frontier_eq_7")
        radio.api.set.assert_not_awaited()
        radio.api.list.return_value = [{"key": "5", "label": "Rock"}]
        radio.api.get.return_value = 0
        with self.assertRaises(PlayerCommandFailed):
            await FrontierPlayer.select_sound_mode(radio, "frontier_eq_7")
        radio.api.set.assert_not_awaited()
        with self.assertRaises(PlayerCommandFailed):
            await FrontierPlayer.select_sound_mode(radio, "frontier_eq_5")
        self.assertIsNone(radio._attr_active_sound_mode)
        radio.api.list.side_effect = FSError("temporary failure")
        await radio._refresh_sound_modes()
        self.assertEqual(radio._attr_sound_mode_list[0].name, "Rock")

    async def test_native_eq_diagnostic_state(self):
        radio = self.eq_radio("192.168.7.31", 0, [
            {"key": "0", "label": "Normal"}, {"key": "2", "label": "Pop"},
        ], 2)
        await radio._refresh_sound_modes()
        radio.state = SimpleNamespace(
            powered=True, available=True, supported_features=radio._attr_supported_features,
            sound_mode_list=radio._attr_sound_mode_list,
            active_sound_mode=radio._attr_active_sound_mode,
        )
        radio.logger.reset_mock()
        FrontierPlayer._log_sound_mode_state(radio)
        FrontierPlayer._log_sound_mode_state(radio)
        radio.logger.info.assert_called_once()
        self.assertIn(("frontier_eq_2", "Pop", False), radio.logger.info.call_args.args[-2])
        radio.state.sound_mode_list = []
        FrontierPlayer._log_sound_mode_state(radio)
        self.assertEqual(radio.logger.info.call_count, 2)
        radio.api.list.assert_awaited_once_with(EQ_PRESETS)
        radio.api.get.assert_awaited_once_with(EQ_PRESET)
        radio.api.set.assert_not_awaited()

    async def test_native_eq_fsapi_allowlist(self):
        root = parse(b'<fsapiResponse><status>FS_OK</status><item key="4"><field name="label"><c8_array>Rock</c8_array></field></item><listend/></fsapiResponse>')
        api = FSAPI(None, "192.168.7.40", "1234")
        api._request = AsyncMock(return_value=root)
        self.assertEqual(parse_eq_presets(await api.list(EQ_PRESETS)), {4: "Rock"})
        api._request.assert_awaited_once_with("LIST_GET_NEXT", EQ_PRESETS + "/-1", {"maxItems": "100"})
        await api.set(EQ_PRESET, 4)
        api._request.assert_awaited_with("SET", EQ_PRESET, {"value": "4"})
        for value in (True, -1, 256, "4"):
            with self.assertRaises(ValueError):
                await api.set(EQ_PRESET, value)
        self.assertEqual(parse_eq_presets([{"key": "256", "label": "bad"},
                         {"key": "1", "label": ""}, {"key": "3", "label": " Pop "}]), {3: "Pop"})

    async def test_group_network_defaults_off(self):
        self.assertEqual(group_network_config().default_value, "off")
        radio = Radio("192.168.7.40")
        radio.group = GroupState(2, "g", attached=1)
        radio.logger = Mock()
        radio.get_config_value = Mock(side_effect=lambda key, default: default)
        radio.api.get = AsyncMock(side_effect=[1, 0])
        await FrontierPlayer._apply_group_network_optimisation(radio)
        radio.get_config_value.assert_called_once_with(CONF_GROUP_NETWORK, "off")
        radio.api.set.assert_awaited_once_with(TRANSPORT_OPTIMISATION, 0)
        radio.api.set.reset_mock()
        radio.api.get = AsyncMock(side_effect=[0, 1])
        token = GROUP_NETWORK_OVERRIDE.set("on")
        try:
            await FrontierPlayer._apply_group_network_optimisation(radio)
        finally:
            GROUP_NETWORK_OVERRIDE.reset(token)
        radio.api.set.assert_awaited_once_with(TRANSPORT_OPTIMISATION, 1)

    async def test_group_network_optimisation(self):
        radio = Radio("192.168.7.40")
        radio.api.get = AsyncMock(side_effect=[1, 0])
        radio.logger = Mock()
        radio.group = GroupState(2, "group", attached=1)
        await apply_transport_optimisation(radio, "off")
        radio.api.set.assert_awaited_once_with(TRANSPORT_OPTIMISATION, 0)
        self.assertEqual(radio.api.get.await_count, 2)
        radio.api.set.reset_mock()
        radio.api.get = AsyncMock(side_effect=[0, 1])
        await apply_transport_optimisation(radio, "on")
        radio.api.set.assert_awaited_once_with(TRANSPORT_OPTIMISATION, 1)

    async def test_group_network_optimisation_no_write(self):
        radio = Radio("192.168.7.40")
        radio.api.get = AsyncMock(return_value=0)
        radio.logger = Mock()
        for group, choice in [(GroupState(0, None), "off"), (GroupState(1, "g"), "off"),
                              (GroupState(None, None), "off"), (GroupState(2, "g", attached=0), "off"),
                              (GroupState(2, "g", attached=1), "device")]:
            radio.group = group
            await apply_transport_optimisation(radio, choice)
        radio.api.get.assert_not_awaited()
        radio.api.set.assert_not_awaited()
        await apply_transport_optimisation(radio, "off")
        radio.api.set.assert_not_awaited()
        radio.api.get.return_value = None
        await apply_transport_optimisation(radio, "off")
        radio.api.set.assert_not_awaited()
        radio.logger.warning.assert_called_once()

    async def test_group_network_optimisation_failure_is_nonfatal(self):
        radio = Radio("192.168.7.40")
        radio.group = GroupState(2, "g", attached=1)
        radio.logger = Mock()
        radio.api.get = AsyncMock(return_value=1)
        radio.api.set.side_effect = FSError("unsupported")
        await apply_transport_optimisation(radio, "off")
        radio.logger.warning.assert_called_once()
        radio.logger.reset_mock()
        radio.api.set.side_effect = None
        await apply_transport_optimisation(radio, "off")
        radio.logger.warning.assert_called_once()

    async def test_group_network_optimisation_value_validation(self):
        api = FSAPI(None, "192.168.7.40", "1234")
        for value in (2, -1, "0", True):
            with self.assertRaises(ValueError):
                await api.set(TRANSPORT_OPTIMISATION, value)

    def test_xml(self):
        xml = parse(b"<fsapiResponse><status>FS_OK</status><value><c8_array>Wohnzimmer</c8_array></value></fsapiResponse>")
        self.assertEqual(decode_value(xml.find("value")), "Wohnzimmer")
        xml = parse(b"<fsapiResponse><status>FS_OK</status><value><u32>0</u32></value></fsapiResponse>")
        self.assertEqual(decode_value(xml.find("value")), 0)
        xml = parse(b'<fsapiResponse><status>FS_OK</status><item key="4"><field name="label"><c8_array>DAB</c8_array></field><field name="selectable"><u8>1</u8></field></item><listend/></fsapiResponse>')
        self.assertEqual(decode_list(xml), [{"key":"4","label":"DAB","selectable":1}])
        with self.assertRaises(FSError):
            parse(b'<!DOCTYPE foo><fsapiResponse/>')

    async def test_no_arbitrary_writes(self):
        api = FSAPI(None, "192.168.1.1", "1234")
        with self.assertRaises(ValueError):
            await api.set("play.info.name", "fake title")
        with self.assertRaises(ValueError):
            await api.set("debug.sntpclient.adjustlocaltime", 1)
        with self.assertRaises(ValueError):
            FSAPI(None, "8.8.8.8", "1234")

    async def test_group_create_join_remove_destroy(self):
        a,b = Radio("192.168.1.1"),Radio("192.168.1.2")
        a.api.list.return_value = [{"udn": UDN, "ipaddress": b.api.ip}]
        async def set_(node, value):
            if node.endswith("create"): a.group = GroupState(2,"group",attached=0)
            elif node.endswith("addClient"):
                self.assertEqual(value, UDN)
                a.group = GroupState(2,"group",attached=1)
                b.group = GroupState(1,"group")
            elif node.endswith("removeClient"):
                self.assertEqual(value, UDN)
                a.group = GroupState(2,"group",attached=0)
                b.group = GroupState(0,None)
            elif node.endswith("destroy"): a.group = GroupState(0,None)
        a.api.set.side_effect = set_
        await change_members(a,[b],[])
        self.assertEqual(b.group.role, 1)
        await change_members(a,[],[b])
        self.assertEqual((a.group.role,b.group.role),(0,0))
        self.assertEqual([x.args[0] for x in a.api.set.await_args_list],
                         ["multiroom.group.create","multiroom.group.addClient",
                          "multiroom.group.removeClient","multiroom.group.destroy"])

    async def test_existing_other_group_is_not_changed(self):
        a,b=Radio("192.168.1.1"),Radio("192.168.1.2")
        b.group=GroupState(1,"someone-elses-group")
        with self.assertRaises(FSError):
            await change_members(a,[b],[])
        a.api.set.assert_not_awaited()

    async def test_failed_add_rolls_back_own_group(self):
        a,b=Radio("192.168.1.1"),Radio("192.168.1.2")
        a.api.list.return_value=[{"udn":UDN,"ipaddress":b.api.ip}]
        async def set_(node,value):
            if node.endswith("create"): a.group=GroupState(2,"ours",attached=0)
            elif node.endswith("addClient"): raise FSError("denied")
            elif node.endswith("destroy"): a.group=GroupState(0,None)
        a.api.set.side_effect=set_
        with self.assertRaises(FSError):
            await change_members(a,[b],[])
        self.assertEqual(a.group.role,0)

    def test_udn_not_renderer_id(self):
        rows=[{"ipaddress":"192.168.1.2","udn":UDN}]
        self.assertEqual(native_udn(rows,"192.168.1.2"),UDN)
        with self.assertRaises(FSError):
            native_udn(rows,"192.168.1.3")

    async def test_native_spotify_paused_group_join(self):
        states = {"sys.mode": 7, "play.status": 3}
        player = SimpleNamespace(
            _command_lock=asyncio.Lock(), _ma_media=None,
            radio_name="kitchen", logger=Mock(), update_state=Mock(),
            api=SimpleNamespace(list=AsyncMock(return_value=[
                {"key":"7","id":"Spotify","label":"Spotify"},
                {"key":"0","id":"IR","label":"Internet Radio"}])),
            _optional=AsyncMock(side_effect=lambda node: states[node]),
            _stop_locked=AsyncMock(),
        )
        player._native_spotify_paused = lambda: FrontierPlayer._native_spotify_paused(player)
        await FrontierPlayer.stop_for_group(player)
        player._stop_locked.assert_not_awaited()
        # A paused non-Spotify source must still use the existing stop.
        states["sys.mode"] = 0
        await FrontierPlayer.stop_for_group(player)
        self.assertEqual(player._stop_locked.await_count, 1)
        # Native Spotify actually playing also needs the existing stop.
        states.update({"sys.mode":7, "play.status":2})
        await FrontierPlayer.stop_for_group(player)
        self.assertEqual(player._stop_locked.await_count, 2)
        # MA-owned playback never takes the native Spotify exception.
        states["play.status"] = 3
        player._ma_media = object()
        await FrontierPlayer.stop_for_group(player)
        self.assertEqual(player._stop_locked.await_count, 3)
        player._ma_media = None
        # Unknown capabilities must fail closed to the existing stop.
        player.api.list.side_effect = FSError("unavailable")
        await FrontierPlayer.stop_for_group(player)
        self.assertEqual(player._stop_locked.await_count, 4)

    async def test_native_pause_resume_keeps_ma_stream(self):
        media, next_media = object(), object()
        for role in (0, 2):
            with self.subTest(role=role):
                player = SimpleNamespace(
                    _command_lock=asyncio.Lock(), _ma_media=media, _next_media=next_media,
                    get_config_value=Mock(return_value=False), _get_renderer=AsyncMock(),
                    api=SimpleNamespace(get=AsyncMock(return_value=role), set=AsyncMock()),
                    stop=AsyncMock(), _clear_media=Mock(),
                    _refresh_transport_status=AsyncMock(),
                )
                player._transport = lambda action: FrontierPlayer._transport(player, action)
                await FrontierPlayer.pause(player)
                await FrontierPlayer.play(player)
                self.assertEqual([x.args for x in player.api.set.await_args_list],
                                 [("play.control", 2), ("play.control", 1)])
                self.assertEqual([x.args for x in player.api.get.await_args_list],
                                 [("multiroom.group.state",), ("multiroom.group.state",)])
                self.assertIs(player._ma_media, media)
                self.assertIs(player._next_media, next_media)
                player._get_renderer.assert_not_awaited()
                player.stop.assert_not_awaited()
                player._clear_media.assert_not_called()
                self.assertEqual([x.args for x in player._refresh_transport_status.await_args_list],
                                 [("pause",), ("play",)])

    async def test_fast_transport_status_confirmed_and_clock_continuous(self):
        import time
        from music_assistant_models.enums import PlaybackState
        player = SimpleNamespace(
            _optional=AsyncMock(side_effect=[2, 3, 1, 2]),
            _attr_playback_state=PlaybackState.PLAYING,
            _attr_elapsed_time=12.0, _attr_elapsed_time_last_updated=time.time() - 2,
            update_state=Mock(), logger=Mock(),
        )
        media = player._ma_media = object()
        await FrontierPlayer._refresh_transport_status(player, "pause")
        self.assertEqual(player._attr_playback_state, PlaybackState.PAUSED)
        self.assertGreaterEqual(player._attr_elapsed_time, 14)
        parked = player._attr_elapsed_time
        player.update_state.assert_called_once()
        await FrontierPlayer._refresh_transport_status(player, "play")
        self.assertEqual(player._attr_playback_state, PlaybackState.PLAYING)
        self.assertEqual(player._attr_elapsed_time, parked)
        self.assertEqual(player.update_state.call_count, 2)
        self.assertIs(player._ma_media, media)

    async def test_fast_transport_status_no_unconfirmed_update(self):
        from music_assistant_models.enums import PlaybackState
        player = SimpleNamespace(
            _optional=AsyncMock(side_effect=[None, 2, 2]),
            _attr_playback_state=PlaybackState.PLAYING,
            _attr_elapsed_time=7, _attr_elapsed_time_last_updated=123,
            update_state=Mock(), logger=Mock(),
        )
        await FrontierPlayer._refresh_transport_status(player, "pause")
        self.assertEqual(player._attr_playback_state, PlaybackState.PLAYING)
        self.assertEqual(player._attr_elapsed_time, 7)
        self.assertEqual(player._attr_elapsed_time_last_updated, 123)
        player.update_state.assert_not_called()
        player._optional = AsyncMock(side_effect=TimeoutError)
        await FrontierPlayer._refresh_transport_status(player, "pause")
        player.update_state.assert_not_called()
        player._optional = AsyncMock(return_value=2)
        await FrontierPlayer._refresh_transport_status(player, "play")
        player.update_state.assert_not_called()

    async def test_native_pause_resume_refuses_client_and_unknown(self):
        from music_assistant_models.errors import PlayerCommandFailed
        for role in (1, None, 255, False):
            with self.subTest(role=role):
                player = SimpleNamespace(
                    _command_lock=asyncio.Lock(), _ma_media=object(),
                    get_config_value=Mock(return_value=False), _get_renderer=AsyncMock(),
                    api=SimpleNamespace(get=AsyncMock(return_value=role), set=AsyncMock()),
                )
                for action in ("pause", "play"):
                    with self.assertRaises(PlayerCommandFailed):
                        await FrontierPlayer._transport(player, action)
                player.api.set.assert_not_awaited()
                player._get_renderer.assert_not_awaited()

    async def test_pause_resume_preserves_stop_option_and_other_actions(self):
        renderer = SimpleNamespace(async_play=AsyncMock(), async_next=AsyncMock(),
                                   async_previous=AsyncMock())
        player = SimpleNamespace(
            _command_lock=asyncio.Lock(), _ma_media=object(),
            get_config_value=Mock(return_value=True), _get_renderer=AsyncMock(return_value=renderer),
            api=SimpleNamespace(get=AsyncMock(return_value=3), set=AsyncMock()),
            stop=AsyncMock(),
        )
        player._transport = lambda action: FrontierPlayer._transport(player, action)
        await FrontierPlayer.pause(player)
        player.stop.assert_awaited_once()
        await FrontierPlayer.play(player)
        renderer.async_play.assert_awaited_once()
        player.get_config_value.return_value = False
        await FrontierPlayer._transport(player, "next")
        await FrontierPlayer._transport(player, "previous")
        renderer.async_next.assert_awaited_once()
        renderer.async_previous.assert_awaited_once()
        player.api.set.assert_not_awaited()
        # Native sources keep their existing direct FSAPI path.
        player._ma_media = None
        await FrontierPlayer.pause(player)
        await FrontierPlayer.play(player)
        self.assertEqual([x.args for x in player.api.set.await_args_list],
                         [("play.control", 2), ("play.control", 1)])

    async def test_group_live_renewal_respects_ma_enqueue(self):
        from dataclasses import dataclass
        from async_upnp_client.profiles.dlna import TransportState
        from music_assistant_models.enums import PlaybackState

        @dataclass
        class Media:
            uri: str
            title: str
            queue_item_id: str

        base = "http://ma.test:8097"
        a, b, c, d = [base + "/frontier-wav/" + x + ".wav" for x in "abcd"]
        media = Media(a, "MA flow", "flow")
        incoming = Media("provider://track", "Next song", "song")
        relay = SimpleNamespace(
            rolling=True, confirm_segment=Mock(return_value=True),
            prepare_next_segment=Mock(return_value=None), next_segment_staged=False,
            renewal_pending=Mock(return_value=False), yield_to_queue=Mock(),
            segment_index=0, segment_bytes=1382400000, byte_rate=192000,
        )
        finite = SimpleNamespace(live=False, rolling=False)
        renderer = SimpleNamespace(
            async_update=AsyncMock(), current_track_uri=a,
            transport_state=TransportState.PLAYING, media_position=10,
            media_position_updated_at=None, async_set_next_transport_uri=AsyncMock(),
        )
        p = SimpleNamespace(
            _get_renderer=AsyncMock(return_value=renderer), _ma_media=media,
            _next_media=None, _clear_media=Mock(), mass=SimpleNamespace(
                streams=SimpleNamespace(base_url=base)),
            provider=SimpleNamespace(wav_relays=SimpleNamespace(
                get=Mock(side_effect=lambda url: relay if url in (a, b, d) else finite),
                discard=Mock())),
            group=GroupState(2, "group", attached=1), radio_name="group",
            logger=Mock(), _transport_metadata=Mock(return_value="metadata"),
            _command_lock=asyncio.Lock(), _resolve_url=AsyncMock(return_value=(c, "wav")),
            _is_live=Mock(return_value=False),
        )
        # Normal playback and queue identity are untouched before the renewal window.
        self.assertTrue(await FrontierPlayer._poll_ma(p))
        renderer.async_set_next_transport_uri.assert_not_awaited()
        self.assertEqual(p._attr_elapsed_time, 10)
        self.assertIs(p._attr_current_media, media)
        # Near the limit, prepare only the next *transport* URI.
        renderer.media_position = 7140
        relay.prepare_next_segment.return_value = b
        self.assertTrue(await FrontierPlayer._poll_ma(p))
        renderer.async_set_next_transport_uri.assert_awaited_once_with(b, "MA flow", "metadata")
        self.assertTrue(relay.next_segment_staged)
        self.assertIsNone(p._next_media)
        # A temporary native STOPPED at the actual boundary must not clear the MA queue.
        relay.renewal_pending.return_value = True
        renderer.transport_state = TransportState.STOPPED
        renderer.media_position = 0
        self.assertTrue(await FrontierPlayer._poll_ma(p))
        self.assertEqual(p._attr_playback_state, PlaybackState.PLAYING)
        self.assertEqual(p._attr_elapsed_time, 7140)
        p._clear_media.assert_not_called()
        # A new segment keeps the logical queue item and continuous elapsed clock.
        renderer.current_track_uri = b
        renderer.transport_state = TransportState.PLAYING
        renderer.media_position = 3
        relay.segment_index = 1
        relay.next_segment_staged = False
        relay.renewal_pending.return_value = False
        relay.prepare_next_segment.return_value = None
        self.assertTrue(await FrontierPlayer._poll_ma(p))
        self.assertEqual(p._attr_elapsed_time, 7203)
        self.assertIs(p._attr_current_media, media)
        # Approaching the next boundary can stage a further transport renewal.
        relay.prepare_next_segment.return_value = d
        await FrontierPlayer._poll_ma(p)
        renderer.async_set_next_transport_uri.assert_awaited_with(d, "MA flow", "metadata")
        # A new MA finite item takes the SetNext slot even if renewal is staged.
        await FrontierPlayer.enqueue_next_media(p, incoming)
        renderer.async_set_next_transport_uri.assert_awaited_with(c, "Next song", "metadata")
        relay.yield_to_queue.assert_called_once()
        self.assertEqual(p._next_media.uri, c)
        relay.prepare_next_segment.reset_mock()
        renderer.transport_state = TransportState.PLAYING
        await FrontierPlayer._poll_ma(p)
        relay.prepare_next_segment.assert_not_called()
        # The real next title replaces the previous relay and gets its own clock.
        renderer.current_track_uri = c
        renderer.media_position = 3
        self.assertTrue(await FrontierPlayer._poll_ma(p))
        self.assertEqual(p._attr_current_media.queue_item_id, "song")
        self.assertEqual(p._attr_elapsed_time, 3)
        p.provider.wav_relays.discard.assert_called_once_with(a)
        self.assertIsNone(p._next_media)

    def test_metadata(self):
        media=SimpleNamespace(title="A & B",artist="Ärtist",album="Record",image_url="http://example.test/a?x=1&y=2",
                              duration=257,stream_duration=256.25,queue_item_id="song")
        xml=ET.fromstring(didl(media,"http://example.test/t.flac","flac"))
        ns={"u":"urn:schemas-upnp-org:metadata-1-0/upnp/","d":"urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/"}
        self.assertEqual(xml.find(".//u:artist",ns).get("role"),"Performer")
        self.assertEqual(xml.find(".//d:res",ns).get("duration"),"0:04:16.250")
        self.assertEqual(xml.find(".//d:res",ns).get("protocolInfo"),"http-get:*:audio/flac:*")
        live=ET.fromstring(didl(media,"http://example.test/t.flac","flac",live=True))
        self.assertIsNone(live.find(".//d:res",ns).get("duration"))
        wav=ET.fromstring(didl(media,"http://example.test/t.wav","wav",size=6615044))
        self.assertEqual(wav.find(".//d:res",ns).get("size"),"6615044")
        self.assertEqual(wav.find(".//d:res",ns).get("protocolInfo"),"http-get:*:audio/x-wav:*")

        lpcm = ET.fromstring(didl(media, "http://example.test/t.l16", "lpcm", live=True, lpcm_rate=48000))
        res = lpcm.find(".//d:res", ns)
        self.assertEqual(res.get("protocolInfo"), "http-get:*:audio/L16;rate=48000;channels=2:DLNA.ORG_PN=LPCM")
        self.assertIsNone(res.get("duration"))
        self.assertIsNone(res.get("size"))

    async def test_codec_selection(self):
        from music_assistant_models.enums import ContentType, MediaType
        base = "http://ma.test:8097"
        media = SimpleNamespace(media_type=MediaType.TRACK, source_id="queue", queue_item_id="track",
                                duration=123, stream_duration=123)
        fmt = SimpleNamespace(codec_type=ContentType.FLAC, content_type=ContentType.FLAC, sample_rate=44100)
        values = {"frontier_codec": "auto"}
        relay = SimpleNamespace(url=base + "/frontier-wav/token.wav", live=False, size=32545844)
        create = Mock(return_value=relay)
        p = SimpleNamespace(
            mass=SimpleNamespace(streams=SimpleNamespace(base_url=base, resolve_stream_url=AsyncMock()),
                                 player_queues=SimpleNamespace(get_item=lambda *_: SimpleNamespace(
                                     streamdetails=SimpleNamespace(audio_format=fmt)))),
            player_id="player", radio_name="Radio", logger=SimpleNamespace(debug=lambda *a: None, info=lambda *a: None),
            group=GroupState(0, None), api=SimpleNamespace(ip="192.168.7.40"),
            provider=SimpleNamespace(wav_relays=SimpleNamespace(create=create, get=lambda _: relay)),
            get_config_value=lambda key, default=None: values.get(key, default),
        )
        p._legacy_codec = lambda: FrontierPlayer._legacy_codec(p)
        p._is_live = FrontierPlayer._is_live
        single = base + "/single/session/queue/track/player"
        p.mass.streams.resolve_stream_url.return_value = single + ".flac?x=1"
        async def resolve():
            return await FrontierPlayer._resolve_url(p, media)
        self.assertEqual(await resolve(), (single + ".flac?x=1", "flac"))
        p.group = GroupState(2, "group", attached=1)
        self.assertEqual(await resolve(), (relay.url, "lpcm"))
        create.assert_called_with("player", p.api.ip, single + ".pcm;frontier_rate=44100;frontier_bits=16?x=1", 44100, 123, 16, lpcm=True)
        fmt.sample_rate = 48000
        self.assertEqual((await resolve())[1], "lpcm")
        create.assert_called_with("player", p.api.ip, single + ".pcm;frontier_rate=48000;frontier_bits=16?x=1", 48000, 123, 16, lpcm=True)
        token = GROUP_PCM_OVERRIDE.set("wav")
        try:
            self.assertEqual((await resolve())[1], "wav")
            create.assert_called_with("player", p.api.ip, single + ".pcm;frontier_rate=48000;frontier_bits=16?x=1", 48000, 123, 16)
        finally:
            GROUP_PCM_OVERRIDE.reset(token)
        self.assertEqual((await resolve())[1], "lpcm")
        values[CONF_GROUP_PCM] = "wav"
        self.assertEqual((await resolve())[1], "wav")
        del values[CONF_GROUP_PCM]
        for source in (ContentType.AAC, ContentType.MP4A, ContentType.MP3):
            fmt.codec_type = source
            self.assertEqual(await resolve(), (single + ".mp3?x=1", "mp3"))
        fmt.codec_type = ContentType.FLAC
        media.media_type = MediaType.RADIO
        self.assertEqual((await resolve())[1], "lpcm")
        create.assert_called_with("player", p.api.ip, single + ".pcm;frontier_rate=48000;frontier_bits=16?x=1", 48000, None, 16, lpcm=True)
        p.group = GroupState(0, None)
        self.assertEqual((await resolve())[1], "flac")
        values["frontier_codec"] = "wav"
        self.assertEqual((await resolve())[1], "wav")
        create.assert_called_with("player", p.api.ip, single + ".pcm;frontier_rate=48000?x=1",
                                  48000, None, 24)
        values["frontier_codec"] = "auto"
        fmt.codec_type = ContentType.UNKNOWN
        fmt.content_type = ContentType.UNKNOWN
        self.assertEqual((await resolve())[1], "mp3")
        values["frontier_codec"] = "aac"
        self.assertEqual((await resolve())[1], "mp3")
        media.media_type = MediaType.FLOW_STREAM
        p.mass.streams.resolve_stream_url.return_value = base + "/flow/session/queue/player.flac"
        values["frontier_codec"] = "mp3"
        self.assertEqual(await resolve(), (base + "/flow/session/queue/player.mp3", "mp3"))
        p.mass.streams.resolve_stream_url.return_value = "http://other.test/audio.flac"
        self.assertEqual(await resolve(), ("http://other.test/audio.flac", None))
        entries = await FrontierPlayer.get_config_entries(p)
        entry = next(e for e in entries if e.key == "frontier_codec")
        self.assertFalse(entry.advanced)
        self.assertEqual([o.value for o in entry.options], ["auto", "flac", "mp3", "wav"])
        group_entry = next(e for e in entries if e.key == CONF_GROUP_PCM)
        self.assertEqual(group_entry.default_value, "lpcm")
        self.assertEqual([o.value for o in group_entry.options], ["lpcm", "wav"])
        del values["frontier_codec"]
        values.update(automatic_codec=False, output_codec="aac")
        self.assertEqual(p._legacy_codec(), "mp3")

    async def test_patched_audio_format(self):
        from music_assistant.controllers.streams.audio import StreamsAudio
        from music_assistant_models.enums import ContentType, MediaType
        audio = object.__new__(StreamsAudio)
        audio._get_output_channels = lambda *a: "stereo"
        p = SimpleNamespace(provider=SimpleNamespace(domain="frontier_silicon"), player_id="radio",
                            get_supported_sample_rates=lambda: [(44100, 16), (44100, 24), (48000, 16), (48000, 24)])
        for rate in (44100, 48000):
            fmt = await audio.get_output_format(
                f"pcm;frontier_rate={rate}", p, 44100, 16, MediaType.RADIO)
            self.assertTrue(fmt.content_type.is_pcm())
            self.assertEqual((fmt.sample_rate, fmt.bit_depth, fmt.channels), (rate, 24, 2))
            for source_bits in (16, 24):
                fmt = await audio.get_output_format(
                    f"pcm;frontier_rate={rate};frontier_bits=16", p, 48000, source_bits, MediaType.TRACK)
                self.assertEqual(fmt.content_type, ContentType.from_bit_depth(16))
                self.assertEqual((fmt.sample_rate, fmt.bit_depth, fmt.channels), (rate, 16, 2))
        # Test all four native rate/depth combinations, including 32-bit
        # internal processing, and all source handlers that can emit FLAC.
        for rate in (44100, 48000):
            for source_bits in (16, 24):
                for internal_bits in (source_bits, 32):
                    for media_type in (MediaType.TRACK, MediaType.RADIO,
                                       MediaType.AUDIO_SOURCE, MediaType.FLOW_STREAM):
                        fmt = await audio.get_output_format(
                            "flac", p, rate, internal_bits, media_type,
                            frontier_source_bit_depth=source_bits)
                        self.assertEqual(fmt.content_type, ContentType.FLAC)
                        self.assertEqual((fmt.sample_rate, fmt.bit_depth, fmt.channels),
                                         (rate, source_bits, 2))
                # Source metadata must not change either WAV profile or MP3.
                fmt = await audio.get_output_format(
                    f"pcm;frontier_rate={rate}", p, rate, source_bits, MediaType.TRACK,
                    frontier_source_bit_depth=source_bits)
                self.assertEqual((fmt.sample_rate, fmt.bit_depth, fmt.channels), (rate, 24, 2))
                fmt = await audio.get_output_format(
                    f"pcm;frontier_rate={rate};frontier_bits=16", p, rate, source_bits,
                    MediaType.TRACK, frontier_source_bit_depth=source_bits)
                self.assertEqual((fmt.sample_rate, fmt.bit_depth, fmt.channels), (rate, 16, 2))
                fmt = await audio.get_output_format(
                    "mp3", p, rate, 32, MediaType.TRACK, frontier_source_bit_depth=source_bits)
                self.assertEqual((fmt.content_type, fmt.bit_depth), (ContentType.MP3, 16))
        for unknown in (None, 0, 32):
            fmt = await audio.get_output_format("flac", p, 44100, 32, MediaType.TRACK,
                                                frontier_source_bit_depth=unknown)
            self.assertEqual(fmt.bit_depth, 24)
        p.provider.domain = "dlna"
        fmt = await audio.get_output_format("flac", p, 44100, 16, MediaType.TRACK,
                                            frontier_source_bit_depth=24)
        self.assertEqual(fmt.bit_depth, 16)
        fmt = await audio.get_output_format("flac", p, 48000, 32, MediaType.TRACK,
                                            frontier_source_bit_depth=16)
        self.assertEqual(fmt.bit_depth, 24)

    def test_frontier_source_depth_forwarded(self):
        # Check the patched upstream controller forwards source metadata,
        # not its selected internal PCM precision, on all three endpoints.
        import ast
        import inspect
        import textwrap
        from music_assistant.controllers.streams.controller import StreamsController
        tree = ast.parse(textwrap.dedent(inspect.getsource(StreamsController)))
        source_depths = []
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "get_output_format"):
                args = {kw.arg: ast.unparse(kw.value) for kw in node.keywords}
                source_depths.append(args["frontier_source_bit_depth"])
        self.assertCountEqual(source_depths, [
            "queue_item.streamdetails.audio_format.bit_depth",
            "start_queue_item.streamdetails.audio_format.bit_depth",
            "streamdetails.audio_format.bit_depth",
        ])

    def test_frontier_burst_scope(self):
        # Exercise the actual patched condition from the pinned MA controller,
        # not a copy of the selection logic.
        import ast
        import inspect
        import textwrap
        from music_assistant.controllers.streams.controller import StreamsController
        from music_assistant_models.enums import MediaType
        tree = ast.parse(textwrap.dedent(inspect.getsource(StreamsController.serve_queue_item_stream)))
        conditions = [node.test for node in ast.walk(tree) if isinstance(node, ast.If)
                      and "pcm;frontier_rate=44100" in ast.unparse(node.test)
                      and "needs_gapless_burst" in ast.unparse(node.test)]
        self.assertEqual(len(conditions), 1)
        expr = compile(ast.Expression(conditions[0]), "<pacing_scope>", "eval")
        player = SimpleNamespace(provider=SimpleNamespace(domain="frontier_silicon"),
                                 needs_gapless_burst=False)
        queue_item = SimpleNamespace(media_type=MediaType.TRACK,
                                     streamdetails=SimpleNamespace(is_realtime=False))
        request = SimpleNamespace(match_info={"fmt": "pcm;frontier_rate=44100"})
        def selected():
            return eval(expr, {}, dict(player=player, queue_item=queue_item, request=request,
                                      MediaType=MediaType))
        self.assertTrue(selected())
        request.match_info["fmt"] = "pcm;frontier_rate=48000"
        self.assertTrue(selected())
        for rate in (44100, 48000):
            request.match_info["fmt"] = f"pcm;frontier_rate={rate};frontier_bits=16"
            self.assertTrue(selected())
        request.match_info["fmt"] = "mp3"
        self.assertFalse(selected())
        request.match_info["fmt"] = "pcm;frontier_rate=44100"
        queue_item.streamdetails.is_realtime = True
        self.assertFalse(selected())
        queue_item.streamdetails.is_realtime = False
        queue_item.media_type = MediaType.RADIO
        self.assertFalse(selected())
        queue_item.media_type = MediaType.TRACK
        player.provider.domain = "dlna"
        self.assertFalse(selected())
        player.needs_gapless_burst = True
        self.assertTrue(selected())  # preserve MA's existing behavior

    async def test_frontier_close_flac_wire_framing(self):
        from aiohttp import web
        from music_assistant_models.enums import ContentType
        from music_assistant.controllers.streams.controller import _frontier_close_flac

        for domain, role, codec, enabled, profile, length, expected in (
            ("frontier_silicon", 0, "flac", True, "default", None, True),
            ("frontier_silicon", 0, "flac", True, "chunked", None, True),
            ("frontier_silicon", 0, "flac", False, "default", None, False),
            ("frontier_silicon", 2, "flac", True, "default", None, False),
            ("frontier_silicon", 1, "flac", True, "default", None, False),
            ("frontier_silicon", None, "flac", True, "default", None, False),
            ("dlna", 0, "flac", True, "default", None, False),
            ("frontier_silicon", 0, "mp3", True, "default", None, False),
            ("frontier_silicon", 0, "wav", True, "default", None, False),
            ("frontier_silicon", 0, "pcm", True, "default", None, False),
            ("frontier_silicon", 0, "flac", True, "forced_content_length", 6, False),
            ("frontier_silicon", 0, "flac", True, "default", 6, False),
        ):
            with self.subTest(domain=domain, role=role, codec=codec, enabled=enabled,
                              profile=profile, length=length):
                player = SimpleNamespace(
                    provider=SimpleNamespace(domain=domain),
                    group=SimpleNamespace(role=role),
                    get_config_value=lambda key, default: enabled
                    if key == "frontier_flac_http_close" else default,
                )
                fmt = SimpleNamespace(content_type=ContentType.try_parse(codec))
                applied = []
                async def handler(request):
                    resp = web.StreamResponse(headers={"Content-Type": "audio/" + codec,
                                                       "Connection": "keep-alive"})
                    if length is not None:
                        resp.content_length = length
                    selected = _frontier_close_flac(resp, player, fmt.content_type, profile, request)
                    applied.append(selected)
                    if not selected and profile == "chunked":
                        resp.enable_chunked_encoding()
                    await resp.prepare(request)
                    await resp.write(b"abc")
                    await resp.write(b"def")
                    await resp.write_eof()
                    return resp

                app = web.Application()
                app.router.add_get("/", handler)
                runner = web.AppRunner(app)
                await runner.setup()
                try:
                    site = web.TCPSite(runner, "127.0.0.1", 0)
                    await site.start()
                    reader, writer = await asyncio.open_connection(*runner.addresses[0])
                    try:
                        writer.write(b"GET / HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
                        await writer.drain()
                        wire = await asyncio.wait_for(reader.read(), 5)
                    finally:
                        writer.close()
                        await writer.wait_closed()
                    headers, body = wire.split(b"\r\n\r\n", 1)
                    self.assertEqual(applied, [expected])
                    if length is not None:
                        self.assertIn(b"content-length: 6", headers.lower())
                        self.assertEqual(body, b"abcdef")
                    elif expected:
                        self.assertIn(b"connection: close", headers.lower())
                        self.assertNotIn(b"transfer-encoding:", headers.lower())
                        self.assertNotIn(b"content-length:", headers.lower())
                        self.assertEqual(body, b"abcdef")
                    else:
                        self.assertIn(b"transfer-encoding: chunked", headers.lower())
                        self.assertEqual(body, b"3\r\nabc\r\n3\r\ndef\r\n0\r\n\r\n")
                finally:
                    await runner.cleanup()

    async def test_hybrid_resume_arms_only_current_paused_stream(self):
        path = "/flow/session/queue/item/player.flac"
        for role, status, enabled, current, expected in (
            (0, 3, True, path, True),
            (0, 2, True, path, False),
            (0, 3, False, path, False),
            (0, 3, True, "/flow/new/queue/item/player.flac", False),
            (2, 3, True, path, False),
        ):
            with self.subTest(role=role, status=status, enabled=enabled, current=current):
                player = SimpleNamespace(
                    _command_lock=asyncio.Lock(), _ma_media=SimpleNamespace(uri="http://ma" + current),
                    _frontier_flac_close_path=path, _frontier_flac_resume_path=None,
                    _optional=AsyncMock(return_value=status),
                    _refresh_transport_status=AsyncMock(),
                    get_config_value=lambda key, default: enabled
                    if key == "frontier_flac_http_close" else False,
                    api=SimpleNamespace(get=AsyncMock(return_value=role), set=AsyncMock()),
                    logger=Mock(),
                )
                async def set_(node, value):
                    self.assertEqual((node, value), ("play.control", 1))
                    # The radio may issue its GET while the command is still awaiting a reply.
                    self.assertEqual(player._frontier_flac_resume_path, path if expected else None)
                player.api.set.side_effect = set_
                await FrontierPlayer._transport(player, "play")
                player.api.set.assert_awaited_once()
                player._refresh_transport_status.assert_awaited_once_with("play")

        player.provider = SimpleNamespace(wav_relays=SimpleNamespace(discard_player=Mock()))
        player.player_id = "test"
        player._frontier_flac_resume_path = path
        FrontierPlayer._clear_media(player)
        self.assertIsNone(player._frontier_flac_resume_path)
        self.assertIsNone(player._frontier_flac_close_path)

    async def test_hybrid_resume_wire_same_uri_and_fresh_uri(self):
        from aiohttp import web
        from music_assistant_models.enums import ContentType
        from music_assistant.controllers.streams.controller import _frontier_close_flac

        player = SimpleNamespace(provider=SimpleNamespace(domain="frontier_silicon"),
                                 group=SimpleNamespace(role=0),
                                 get_config_value=lambda key, default: True)
        async def handler(request):
            resp = web.StreamResponse(headers={"Content-Type": "audio/flac"})
            self.assertTrue(_frontier_close_flac(resp, player, ContentType.FLAC, "default", request))
            await resp.prepare(request)
            if request.method == "GET":
                await resp.write(b"abc")
                await resp.write(b"def")
            await resp.write_eof()
            return resp
        app = web.Application()
        app.router.add_get("/{session}", handler)
        runner = web.AppRunner(app)
        await runner.setup()
        try:
            site = web.TCPSite(runner, "127.0.0.1", 0)
            await site.start()
            async def wire(method, path):
                reader, writer = await asyncio.open_connection(*runner.addresses[0])
                try:
                    writer.write(f"{method} {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n".encode())
                    await writer.drain()
                    data = await asyncio.wait_for(reader.read(), 5)
                    return data.split(b"\r\n\r\n", 1)
                finally:
                    writer.close()
                    await writer.wait_closed()
            headers, body = await wire("HEAD", "/old")
            self.assertFalse(hasattr(player, "_frontier_flac_close_path"))
            self.assertEqual(body, b"")
            headers, body = await wire("GET", "/old")
            self.assertNotIn(b"transfer-encoding:", headers.lower())
            self.assertEqual(body, b"abcdef")
            self.assertEqual(player._frontier_flac_close_path, "/old")
            player._frontier_flac_resume_path = "/old"
            headers, body = await wire("HEAD", "/old")
            self.assertEqual(body, b"")
            headers, body = await wire("GET", "/old")
            self.assertIn(b"transfer-encoding: chunked", headers.lower())
            self.assertEqual(body, b"3\r\nabc\r\n3\r\ndef\r\n0\r\n\r\n")
            headers, body = await wire("GET", "/new")
            self.assertNotIn(b"transfer-encoding:", headers.lower())
            self.assertEqual(body, b"abcdef")
            self.assertEqual(player._frontier_flac_close_path, "/new")
        finally:
            await runner.cleanup()

    def test_frontier_close_flac_wiring(self):
        import inspect
        from music_assistant.controllers.streams.controller import StreamsController
        for method in (StreamsController.serve_queue_flow_stream,
                       StreamsController._prepare_audio_source_stream):
            self.assertIn("_frontier_close_flac(resp, player, output_format.content_type, http_profile, request)",
                          inspect.getsource(method))
        single = inspect.getsource(StreamsController.serve_queue_item_stream)
        self.assertIn("queue_item.media_type in (MediaType.RADIO, MediaType.AUDIO_SOURCE)\n"
                      "                and _frontier_close_flac", single)

    def test_actual_ma_api(self):
        from music_assistant_models.enums import MediaType, PlayerFeature
        from music_assistant_models.config_entries import ConfigEntry
        from music_assistant_models.player import PlayerSource
        self.assertTrue(hasattr(PlayerFeature,"SELECT_SOURCE"))
        self.assertTrue(hasattr(PlayerFeature,"GAPLESS_PLAYBACK"))
        self.assertTrue(hasattr(MediaType,"AUDIO_SOURCE"))
        self.assertTrue(FrontierPlayer.prefer_native_grouping.fget(None))
        self.assertTrue(callable(FrontierProvider.change_group))
        PlayerSource(id="frontier_mode_0", name="Radio", passive=False,
                     can_play_pause=True, can_seek=False, can_next_previous=False)
        from music_assistant_models.enums import ConfigEntryType
        ConfigEntry(key="test", type=ConfigEntryType.BOOLEAN, label="Test", default_value=True)

if __name__ == "__main__":
    unittest.main()
