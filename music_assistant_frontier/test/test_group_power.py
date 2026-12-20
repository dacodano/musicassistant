"""Regression tests for the provider-local saved group power controls."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from music_assistant.constants import CONF_DYNAMIC_GROUP_MEMBERS, CONF_GROUP_MEMBERS
from music_assistant_models.errors import PlayerCommandFailed
from music_assistant.providers.frontier_silicon.group_power import GroupPowerControls
from music_assistant.providers.frontier_silicon.player import FrontierPlayer


class GroupPowerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.players = {}
        self.controller = SimpleNamespace(
            get_player=self.players.get,
            iter_players=lambda: list(self.players.values()),
            register_or_update_player_control=AsyncMock(),
            remove_player_control=Mock(),
            update_player_control=Mock(),
        )
        self.provider = SimpleNamespace(
            mass=SimpleNamespace(players=self.controller), instance_id="frontier_test",
            logger=Mock(), domain="frontier_silicon",
        )
        self.manager = GroupPowerControls(self.provider)
        self.a = self.radio("a", True)
        self.b = self.radio("b", False)
        self.settings = {CONF_GROUP_MEMBERS: ["a", "b"], CONF_DYNAMIC_GROUP_MEMBERS: False}
        self.group = SimpleNamespace(
            player_id="group", display_name="WohnKueche",
            provider=SimpleNamespace(domain="sync_group"),
            config=SimpleNamespace(get_value=self.settings.get), power_control=None,
        )
        self.players["group"] = self.group

    def radio(self, name, powered):
        p = Mock(spec=FrontierPlayer)
        p.player_id = name
        p.display_name = name
        p.provider = self.provider
        p.available = True
        p.powered = powered
        p.state = SimpleNamespace(enabled=True)
        async def set_power(value):
            p.powered = value
        p.power = AsyncMock(side_effect=set_power)
        self.players[name] = p
        return p

    async def register(self):
        await self.manager.reconcile()
        control = self.manager.controls["group"]
        self.group.power_control = control.id
        return control

    async def test_real_state_and_commands(self):
        ctl = await self.register()
        self.assertFalse(ctl.power_state)
        await ctl.power_on()
        self.assertTrue(ctl.power_state)
        self.a.power.assert_awaited_once_with(True)
        self.b.power.assert_awaited_once_with(True)
        await ctl.power_off()
        self.assertFalse(ctl.power_state)
        self.a.power.assert_awaited_with(False)
        self.b.power.assert_awaited_with(False)
        self.assertEqual(self.settings[CONF_GROUP_MEMBERS], ["a", "b"])

    async def test_individual_power_changes_refresh_without_commands(self):
        ctl = await self.register()
        self.b.powered = True
        await self.manager.reconcile()
        self.assertTrue(ctl.power_state)
        self.a.available = False
        await self.manager.reconcile()
        self.assertFalse(ctl.power_state)
        self.a.power.assert_not_awaited()
        self.b.power.assert_not_awaited()
        self.controller.register_or_update_player_control.assert_awaited_once()

    async def test_mixed_dynamic_removed_never_controls_other_devices(self):
        ctl = await self.register()
        self.settings[CONF_DYNAMIC_GROUP_MEMBERS] = True
        await self.manager.reconcile()
        self.controller.remove_player_control.assert_called_once_with(ctl.id)
        with self.assertRaises(PlayerCommandFailed):
            await ctl.power_on()
        self.settings[CONF_DYNAMIC_GROUP_MEMBERS] = False
        self.b.provider = SimpleNamespace(domain="other")
        await self.manager.reconcile()
        self.assertFalse(self.manager.controls)
        self.a.power.assert_not_awaited()

    async def test_partial_failure_is_not_reported_as_success(self):
        ctl = await self.register()
        self.a.powered = self.b.powered = False
        self.b.power.side_effect = PlayerCommandFailed("failed")
        with self.assertRaises(PlayerCommandFailed):
            await ctl.power_on()
        self.assertFalse(ctl.power_state)
        self.assertTrue(self.a.powered)

    async def test_unassigned_control_fails_and_unload_unregisters(self):
        ctl = await self.register()
        self.group.power_control = "none"
        with self.assertRaises(PlayerCommandFailed):
            await ctl.power_on()
        self.a.power.assert_not_awaited()
        await self.manager.close()
        self.controller.remove_player_control.assert_called_once_with(ctl.id)


if __name__ == "__main__":
    unittest.main()
