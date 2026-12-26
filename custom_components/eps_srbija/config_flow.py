import requests
import voluptuous as vol
from homeassistant import config_entries
from .eps_api import get_meters

class EPSConfigFlow(config_entries.ConfigFlow, domain="eps_srbija"):
    VERSION = 2

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                meters = await self.hass.async_add_executor_job(
                    get_meters, user_input["email"], user_input["password"]
                )
            except (requests.RequestException, ValueError, KeyError):
                errors["base"] = "cannot_connect"
            else:
                if meters is None:
                    errors["base"] = "invalid_auth"
                elif not meters:
                    errors["base"] = "no_meters"
                else:
                    self._credentials = user_input
                    self._meters = meters
                    return await self.async_step_meter()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required("email"): str,
                vol.Required("password"): str,
            }),
            errors=errors
        )

    async def async_step_meter(self, user_input=None):
        if user_input is not None:
            meter_id = user_input["meter"]
            await self.async_set_unique_id(meter_id)
            self._abort_if_unique_id_configured()
            meter = self._meters[meter_id]
            return self.async_create_entry(
                title=f"EPS Srbija - {meter['meter_name']}",
                data={**self._credentials, **meter}
            )

        configured = {entry.unique_id for entry in self._async_current_entries()}
        options = {key: meter["meter_name"] for key, meter in self._meters.items()
                   if key not in configured}
        if not options:
            return self.async_abort(reason="all_meters_configured")

        return self.async_show_form(
            step_id="meter",
            data_schema=vol.Schema({vol.Required("meter"): vol.In(options)})
        )
