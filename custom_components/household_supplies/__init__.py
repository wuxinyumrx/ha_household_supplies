"""The Household Supplies integration."""
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall

from .const import DOMAIN, PLATFORMS

_LOGGER = logging.getLogger(__name__)

async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up the Household Supplies component.
    
    Args:
        hass: HomeAssistant core object.
        config: The configuration dictionary.
        
    Returns:
        bool: True if setup was successful.
    """
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN]["entities"] = {}
    hass.data[DOMAIN]["entities_by_entry"] = {}

    async def handle_service(call: ServiceCall, action: str):
        """Handle service call.
        
        Args:
            call: The service call object.
            action: The action to perform (purchase, modify, undo).
        """
        entity_ids = call.data.get("entity_id", [])
        if isinstance(entity_ids, str):
            entity_ids = [entity_ids]
            
        quantity = float(call.data.get("quantity", 0))
        
        for eid in entity_ids:
            entity = hass.data[DOMAIN]["entities"].get(eid)
            if entity:
                if action == "purchase":
                    await entity.async_purchase(quantity)
                elif action == "modify":
                    await entity.async_modify(quantity)
                elif action == "undo":
                    await entity.async_undo()
            else:
                _LOGGER.warning("Entity %s not found for service %s", eid, action)

    async def async_purchase_service(call: ServiceCall):
        await handle_service(call, "purchase")

    async def async_modify_service(call: ServiceCall):
        await handle_service(call, "modify")

    async def async_undo_service(call: ServiceCall):
        await handle_service(call, "undo")

    hass.services.async_register(DOMAIN, "purchase", async_purchase_service)
    hass.services.async_register(DOMAIN, "modify", async_modify_service)
    hass.services.async_register(DOMAIN, "undo", async_undo_service)

    return True

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Household Supplies from a config entry.
    
    Args:
        hass: HomeAssistant core object.
        entry: The config entry to set up.
        
    Returns:
        bool: True if setup was successful.
    """
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN].setdefault("entities", {})
    hass.data[DOMAIN].setdefault("entities_by_entry", {})
    
    # Store the config entry data
    hass.data[DOMAIN][entry.entry_id] = entry.data

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry.
    
    Args:
        hass: HomeAssistant core object.
        entry: The config entry to unload.
        
    Returns:
        bool: True if unload was successful.
    """
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)

    return unload_ok
