from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from datetime import timedelta, datetime
import logging
from .eps_api import get_eps_full_data, get_meters

DOMAIN = "eps_srbija"
PLATFORMS = ["sensor"]
_LOGGER = logging.getLogger(__name__)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if entry.version == 1:
        meters = await hass.async_add_executor_job(
            get_meters, entry.data["email"], entry.data["password"]
        )
        if not meters:
            return False
        meter_id, meter = next(iter(meters.items()))
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, **meter, "legacy_entity_ids": True},
            unique_id=meter_id, version=2
        )
    return entry.version == 2


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    async def _fetch():
        data = await hass.async_add_executor_job(
            get_eps_full_data, entry.data["email"], entry.data["password"],
            entry.data["contract_id"], entry.data["delivery_id"]
        )
        if data and data.get("status") == "OK":
            data["last_updated"] = datetime.now().strftime("%d.%m.%Y. %H:%M")
            return data
        return None

    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        name=DOMAIN,
        update_method=_fetch,
        update_interval=timedelta(hours=4),
    )
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok
