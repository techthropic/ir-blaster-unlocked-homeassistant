# SPDX-License-Identifier: GPL-3.0-or-later
"""Un botón por acción, para usarlas en automatizaciones y en otros tableros."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError

from .bridge import BridgeError
from .entity import IREntity, track_items
from .manager import Manager


class ActionButton(IREntity, ButtonEntity):
    def __init__(self, manager: Manager, action_id: str) -> None:
        super().__init__(manager, f"action_{action_id}")
        self._id = action_id

    @property
    def _action(self) -> dict:
        return self.manager.actions.get(self._id, {})

    @property
    def name(self) -> str | None:
        return self._action.get("name")

    @property
    def icon(self) -> str | None:
        return self._action.get("icon") or None

    @property
    def available(self) -> bool:
        return self.manager.bridge.online and self._id in self.manager.actions

    @callback
    def _updated(self) -> None:
        if self._id in self.manager.actions:
            super()._updated()

    async def async_press(self) -> None:
        try:
            await self.manager.start_action(self._id)
        except BridgeError as err:
            raise HomeAssistantError(str(err)) from err
        run = await self.manager.wait_action()
        if run and run["status"] == "failed":
            raise HomeAssistantError(run["error"]["detail"] or run["error"]["code"])


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    manager = entry.runtime_data
    track_items(
        hass, manager, "button", "action", lambda: manager.actions, lambda i: ActionButton(manager, i), async_add_entities
    )
