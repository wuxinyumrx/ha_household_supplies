"""Config flow for Household Supplies integration."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult

from .const import DOMAIN, CONF_UNIT_OF_MEASUREMENT, CONF_MIN_STOCK, CONF_INITIAL_STOCK

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required("name"): str,
        vol.Required(CONF_UNIT_OF_MEASUREMENT, default="个"): str,
        vol.Required(CONF_INITIAL_STOCK, default=1.0): vol.Coerce(float),
        vol.Required(CONF_MIN_STOCK, default=1.0): vol.Coerce(float),
    }
)

class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Household Supplies.
    
    This class handles the UI configuration flow for the integration.
    """

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step.
        
        Args:
            user_input: Dictionary containing user input.
            
        Returns:
            FlowResult: The result of the flow step.
        """
        errors: dict[str, str] = {}
        if user_input is not None:
            return self.async_create_entry(title=user_input["name"], data=user_input)

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_DATA_SCHEMA, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Create the options flow."""
        return OptionsFlowHandler(config_entry)


class OptionsFlowHandler(config_entries.OptionsFlow):
    """Handle options flow to provide a built-in UI for inventory management."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        """Initialize options flow."""
        self._config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Manage the inventory from the options flow."""
        # Initialize an empty error dict
        errors: dict[str, str] = {}
        
        if user_input is not None:
            action = user_input.get("action")
            quantity = float(user_input.get("quantity", 0.0))

            entity = self.hass.data[DOMAIN].get("entities_by_entry", {}).get(self._config_entry.entry_id)
            if entity:
                if action == "purchase":
                    await entity.async_purchase(quantity)
                elif action == "modify":
                    await entity.async_modify(quantity)
                elif action == "undo":
                    await entity.async_undo()
                # We do not use abort here as some UI doesn't render it nicely, create a new entry instead
                return self.async_create_entry(title="", data=self._config_entry.options)
            else:
                errors["base"] = "unknown"

        options_schema = vol.Schema(
            {
                vol.Required("action", default="purchase"): vol.In(
                    {
                        "purchase": "补充库存 (新增记录)",
                        "modify": "修改上次补充数量",
                        "undo": "删除上次补充记录",
                    }
                ),
                vol.Required("quantity", default=1.0): vol.Coerce(float),
            }
        )

        return self.async_show_form(
            step_id="init",
            data_schema=options_schema,
            errors=errors
        )

