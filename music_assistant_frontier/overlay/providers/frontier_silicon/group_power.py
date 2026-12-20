"""Physical power control for saved MA sync groups, through MA's PlayerControl API.

No native group creation, dissolution, transport or queue handling here.
A power control is assigned to its saved group in MA's normal player settings.
"""
from __future__ import annotations

import asyncio
from functools import partial

from music_assistant.constants import CONF_DYNAMIC_GROUP_MEMBERS, CONF_GROUP_MEMBERS
from music_assistant_models.errors import PlayerCommandFailed
from music_assistant_models.player_control import PlayerControl

from .player import FrontierPlayer


class GroupPowerControls:
    def __init__(self, provider):
        self.provider = provider
        self.controller = provider.mass.players
        self.controls = {}
        self.task = None
        self.lock = asyncio.Lock()

    def start(self):
        if self.task is None:
            self.task = asyncio.create_task(self._run())

    async def close(self):
        if self.task is not None:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.task = None
        for control in self.controls.values():
            self.controller.remove_player_control(control.id)
        self.controls.clear()

    def _members(self, group):
        """Only saved, static, exclusively native Frontier groups qualify."""
        if (group is None or group.provider.domain != "sync_group"
                or group.config.get_value(CONF_DYNAMIC_GROUP_MEMBERS, False)):
            return None
        ids = list(dict.fromkeys(group.config.get_value(CONF_GROUP_MEMBERS, []) or []))
        if not ids:
            return None
        members = [self.controller.get_player(pid) for pid in ids]
        if not all(isinstance(p, FrontierPlayer) and p.provider is self.provider
                   and p.state.enabled for p in members):
            return None
        return members

    @staticmethod
    def _powered(members):
        return bool(members and all(p.available and p.powered is True for p in members))

    async def _run(self):
        while True:
            try:
                await self.reconcile()
            except asyncio.CancelledError:
                raise
            except Exception:
                self.provider.logger.exception("Frontier group power refresh failed")
            await asyncio.sleep(5)

    async def reconcile(self):
        """Use already polled physical power; don't send FSAPI writes on refresh."""
        async with self.lock:
            wanted = {}
            for group in self.controller.iter_players():
                members = self._members(group)
                if members is not None:
                    wanted[group.player_id] = (group, members)
            for group_id in self.controls.keys() - wanted.keys():
                self.controller.remove_player_control(self.controls.pop(group_id).id)
            for group_id, (group, members) in wanted.items():
                name = f"Frontier: {group.display_name} – Ein/Aus"
                powered = self._powered(members)
                if control := self.controls.get(group_id):
                    if control.power_state != powered or control.name != name:
                        control.power_state = powered
                        control.name = name
                        self.controller.update_player_control(control.id, include_configured=True)
                    continue
                control = PlayerControl(
                    id=f"{self.provider.instance_id}_group_power_{group_id}",
                    provider=self.provider.instance_id,
                    name=name,
                )
                control.supports_power = True
                control.power_state = powered
                control.power_on = partial(self.set_power, group_id, True)
                control.power_off = partial(self.set_power, group_id, False)
                await self.controller.register_or_update_player_control(control)
                self.controls[group_id] = control

    async def set_power(self, group_id, powered):
        """Switch only the selected preset's physical radios using their native power."""
        async with self.lock:
            group = self.controller.get_player(group_id)
            members = self._members(group)
            if members is None:
                raise PlayerCommandFailed("Frontier-Gruppe nicht mehr verfügbar")
            # Refuse a stale/misassigned control rather than changing a different group.
            control = self.controls.get(group_id)
            if control is None or group.power_control != control.id:
                raise PlayerCommandFailed("Frontier-Stromsteuerung ist der Gruppe nicht zugeordnet")
            failures = []
            # Use the existing native per-device power command. No forced
            # grouping and no MA auto-play on individual members.
            for player in members:
                if not player.available:
                    failures.append(player.display_name)
                    continue
                try:
                    await player.power(powered)
                    if player.powered is not powered:
                        failures.append(player.display_name)
                except (PlayerCommandFailed, TimeoutError):
                    failures.append(player.display_name)
            control.power_state = self._powered(members)
            self.controller.update_player_control(control.id, include_configured=True)
            if failures:
                raise PlayerCommandFailed("Frontier Ein/Aus nicht bestätigt: " + ", ".join(failures))
