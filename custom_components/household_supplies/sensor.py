"""Sensor platform for Household Supplies."""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta

from homeassistant.components.sensor import (
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN

from .const import DOMAIN, CONF_UNIT_OF_MEASUREMENT, CONF_MIN_STOCK, CONF_INITIAL_STOCK

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensor platform."""
    async_add_entities([HouseholdSupplySensor(entry)])


class HouseholdSupplySensor(RestoreEntity, SensorEntity):
    """Representation of a Household Supply Sensor."""

    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, entry: ConfigEntry) -> None:
        """Initialize the sensor."""
        self.entry = entry
        self._attr_name = entry.data.get("name", "Unknown Supply")
        self._attr_unique_id = f"{entry.entry_id}_supply"
        self._attr_native_unit_of_measurement = entry.data.get(CONF_UNIT_OF_MEASUREMENT, "个")
        self._min_stock = float(entry.data.get(CONF_MIN_STOCK, 1.0))
        self._initial_stock = float(entry.data.get(CONF_INITIAL_STOCK, 1.0))
        
        self._state = 0.0
        self._history = []
        self._added_to_list = False

    async def async_added_to_hass(self) -> None:
        """Handle entity which will be added."""
        await super().async_added_to_hass()
        
        self.hass.data[DOMAIN].setdefault("entities", {})[self.entity_id] = self
        self.hass.data[DOMAIN].setdefault("entities_by_entry", {})[self.entry.entry_id] = self

        state = await self.async_get_last_state()
        use_initial = False

        if state is not None:
            restored_entry_id = state.attributes.get("entry_id")

            # Check if this state belongs to a deleted integration with the same entity_id
            if restored_entry_id and restored_entry_id != self.entry.entry_id:
                _LOGGER.info("Found leftover state from old entry %s, starting fresh", restored_entry_id)
                use_initial = True
            else:
                if state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN):
                    try:
                        self._state = float(state.state)
                    except ValueError:
                        self._state = 0.0

                if "history" in state.attributes:
                    self._history = state.attributes["history"]
                if "added_to_list" in state.attributes:
                    self._added_to_list = state.attributes["added_to_list"]

                if not self._history and self._initial_stock > 0:
                    use_initial = True
                elif self._history and len(self._history) == 1:
                    if abs(self._history[0]["q"] - self._initial_stock) > 0.01:
                        self._history[0]["q"] = self._initial_stock
                        self._state = self._initial_stock
        else:
            use_initial = True

        if use_initial and self._initial_stock > 0:
            self._history = [{"t": time.time(), "q": self._initial_stock}]
            self._state = self._initial_stock
            self._added_to_list = False

        self._recalculate()
        
        self.async_on_remove(
            async_track_time_interval(
                self.hass, self._check_shopping_list, timedelta(hours=6)
            )
        )

    async def async_will_remove_from_hass(self) -> None:
        """Handle entity which will be removed."""
        if self.entity_id in self.hass.data[DOMAIN].get("entities", {}):
            self.hass.data[DOMAIN]["entities"].pop(self.entity_id)
        if self.entry.entry_id in self.hass.data[DOMAIN].get("entities_by_entry", {}):
            self.hass.data[DOMAIN]["entities_by_entry"].pop(self.entry.entry_id)

    @property
    def native_value(self) -> float:
        """Return the state of the sensor (Total restocked amount)."""
        return self._state

    async def async_purchase(self, quantity: float):
        """Handle purchase service."""
        self._history.append({"t": time.time(), "q": quantity})
        self._state += quantity
        self._added_to_list = False
        self._update_state()

    async def async_modify(self, quantity: float):
        """Handle modify last restock service."""
        if self._history:
            old_q = self._history[-1]["q"]
            self._state = self._state - old_q + quantity
            self._history[-1]["q"] = quantity
            self._added_to_list = False
            self._update_state()

    async def async_undo(self):
        """Handle undo last restock service."""
        if self._history:
            old_q = self._history.pop()["q"]
            self._state -= old_q
            self._added_to_list = False
            self._update_state()

    def _recalculate(self):
        """Recalculate predictions."""
        if len(self._history) < 2:
            est_current = self._history[0]["q"] if self._history else 0.0
            self._attr_extra_state_attributes = {
                "entry_id": self.entry.entry_id,
                "history": self._history,
                "estimated_depletion_date": "数据不足(至少需2次补充)",
                "daily_consumption_rate": 0.0,
                "estimated_current_stock": est_current,
                "added_to_list": self._added_to_list
            }
            return

        first_t = self._history[0]["t"]
        last_t = self._history[-1]["t"]
        total_days = (last_t - first_t) / 86400.0

        if total_days <= 0:
            total_days = 1.0

        total_consumed = sum(item["q"] for item in self._history[:-1])
        rate = total_consumed / total_days
        last_q = self._history[-1]["q"]

        if rate > 0:
            days_remaining = last_q / rate
            depletion_t = last_t + days_remaining * 86400
            depletion_date = datetime.fromtimestamp(depletion_t).strftime('%Y-%m-%d')
            
            passed_days = (time.time() - last_t) / 86400.0
            est_current = max(0.0, last_q - rate * passed_days)
        else:
            depletion_date = "未知"
            rate = 0.0
            est_current = last_q

        self._attr_extra_state_attributes = {
            "entry_id": self.entry.entry_id,
            "history": self._history,
            "estimated_depletion_date": depletion_date,
            "daily_consumption_rate": round(rate, 4),
            "estimated_current_stock": round(est_current, 2),
            "added_to_list": self._added_to_list
        }

    def _update_state(self):
        self._recalculate()
        self.async_write_ha_state()
        self.hass.async_create_task(self._check_shopping_list())

    async def _check_shopping_list(self, _now=None):
        """Check if we need to add or remove from shopping list."""
        self._recalculate()
        est_stock = self._attr_extra_state_attributes.get("estimated_current_stock", 0.0)
        
        # Add to list if stock drops below threshold
        if est_stock <= self._min_stock and not self._added_to_list:
            self._added_to_list = True
            self._attr_extra_state_attributes["added_to_list"] = True
            self.async_write_ha_state()
            
            try:
                # First, check if the item is already in the list but marked as completed
                response = await self.hass.services.async_call(
                    "todo",
                    "get_items",
                    {
                        "entity_id": "todo.shopping_list",
                        "status": "completed"
                    },
                    blocking=True,
                    return_response=True
                )
                
                reactivated = False
                target_name = f"补充日用品: {self._attr_name}"
                
                if response and "todo.shopping_list" in response:
                    items = response["todo.shopping_list"].get("items", [])
                    for item in items:
                        if item.get("summary") == target_name:
                            await self.hass.services.async_call(
                                "todo",
                                "update_item",
                                {
                                    "entity_id": "todo.shopping_list",
                                    "item": item.get("uid"),
                                    "status": "needs_action"
                                },
                                blocking=False
                            )
                            _LOGGER.info("Reactivated %s in shopping list", self._attr_name)
                            reactivated = True
                            break
                            
                # If it wasn't found in completed items, add it as a new item
                if not reactivated:
                    await self.hass.services.async_call(
                        "todo",
                        "add_item",
                        {
                            "entity_id": "todo.shopping_list",
                            "item": target_name
                        },
                        blocking=False
                    )
                    _LOGGER.info("Added %s to shopping list", self._attr_name)
            except Exception as e:
                _LOGGER.error("Failed to manage %s in shopping list: %s", self._attr_name, e)

        # Complete/remove from list if stock is replenished above threshold
        elif est_stock > self._min_stock and self._added_to_list:
            self._added_to_list = False
            self._attr_extra_state_attributes["added_to_list"] = False
            self.async_write_ha_state()
            
            try:
                # We fetch the todo items to find the specific task and complete it
                response = await self.hass.services.async_call(
                    "todo",
                    "get_items",
                    {
                        "entity_id": "todo.shopping_list",
                        "status": "needs_action"
                    },
                    blocking=True,
                    return_response=True
                )
                
                # Check if the response contains our item and complete it
                if response and "todo.shopping_list" in response:
                    items = response["todo.shopping_list"].get("items", [])
                    target_name = f"补充日用品: {self._attr_name}"
                    for item in items:
                        if item.get("summary") == target_name:
                            await self.hass.services.async_call(
                                "todo",
                                "update_item",
                                {
                                    "entity_id": "todo.shopping_list",
                                    "item": item.get("uid"),
                                    "status": "completed"
                                },
                                blocking=False
                            )
                            _LOGGER.info("Completed %s in shopping list", self._attr_name)
                            break
            except Exception as e:
                _LOGGER.error("Failed to complete %s in shopping list: %s", self._attr_name, e)
