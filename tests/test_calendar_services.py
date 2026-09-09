"""Tests for Clockwork calendar services."""
import pytest
from unittest.mock import MagicMock

from homeassistant.core import HomeAssistant

from custom_components.clockwork.const import DOMAIN


async def _setup_and_collect_registrations():
    """Run async_setup against a mock hass and return its service registrations.

    Returns a dict of service name -> handler.
    """
    hass = MagicMock(spec=HomeAssistant)
    hass.data = {}
    hass.services = MagicMock()

    from custom_components.clockwork import async_setup

    assert await async_setup(hass, {}) is True

    registrations = {}
    for call_args in hass.services.async_register.call_args_list:
        domain, service, handler = call_args[0][0], call_args[0][1], call_args[0][2]
        assert domain == DOMAIN
        registrations[service] = handler
    return registrations


class TestCalendarServiceRegistration:
    """Test that calendar services are properly registered."""

    @pytest.mark.asyncio
    async def test_calendar_services_registered(self):
        """delete_event, update_event and delete_events_in_range are registered."""
        registrations = await _setup_and_collect_registrations()

        assert set(registrations) == {
            "delete_event",
            "update_event",
            "delete_events_in_range",
        }

    @pytest.mark.asyncio
    async def test_services_use_clockwork_domain(self):
        """All services register under the clockwork domain."""
        # _setup_and_collect_registrations asserts the domain on every call.
        assert await _setup_and_collect_registrations()

    @pytest.mark.asyncio
    async def test_services_are_registered_for_non_admins(self):
        """Calendar services are deliberately callable by non-admin users.

        They are registered with hass.services.async_register rather than
        async_register_admin_service; regressing that would lock out non-admins.
        """
        hass = MagicMock(spec=HomeAssistant)
        hass.data = {}
        hass.services = MagicMock()

        import custom_components.clockwork as clockwork

        assert not hasattr(clockwork, "async_register_admin_service")

        await clockwork.async_setup(hass, {})
        assert hass.services.async_register.call_count == 3

    @pytest.mark.asyncio
    async def test_delete_event_service_handler_exists(self):
        """delete_event is wired to a callable handler."""
        registrations = await _setup_and_collect_registrations()

        assert callable(registrations["delete_event"])

    @pytest.mark.asyncio
    async def test_update_event_service_handler_exists(self):
        """update_event is wired to a callable handler."""
        registrations = await _setup_and_collect_registrations()

        assert callable(registrations["update_event"])

    @pytest.mark.asyncio
    async def test_delete_events_in_range_service_handler_exists(self):
        """delete_events_in_range is wired to a callable handler."""
        registrations = await _setup_and_collect_registrations()

        assert callable(registrations["delete_events_in_range"])


async def _setup_with_calendar(entity):
    """Register the services against a hass whose calendar component holds `entity`."""
    hass = MagicMock(spec=HomeAssistant)
    entity_component = MagicMock()
    entity_component.entities = [entity]
    hass.data = {"entity_components": {"calendar": entity_component}}
    hass.services = MagicMock()

    from custom_components.clockwork import async_setup

    assert await async_setup(hass, {}) is True

    return {
        call_args[0][1]: call_args[0][2]
        for call_args in hass.services.async_register.call_args_list
    }


def _calendar_entity(entity_id, features, platform_name=None):
    """A stand-in calendar entity advertising `features`."""
    entity = MagicMock()
    entity.entity_id = entity_id
    entity.supported_features = features
    if platform_name is None:
        entity.platform = None
    else:
        entity.platform = MagicMock()
        entity.platform.platform_name = platform_name
    return entity


class TestUnsupportedCalendarErrors:
    """The 'not supported' errors name the calendar and what it can actually do."""

    @pytest.mark.asyncio
    async def test_update_names_calendar_and_supported_operations(self):
        """A Google-style calendar (create + delete, no update) explains itself."""
        from homeassistant.components.calendar.const import CalendarEntityFeature
        from homeassistant.exceptions import HomeAssistantError

        entity = _calendar_entity(
            "calendar.family",
            CalendarEntityFeature.CREATE_EVENT | CalendarEntityFeature.DELETE_EVENT,
            platform_name="google",
        )
        registrations = await _setup_with_calendar(entity)

        call = MagicMock()
        call.data = {"calendar_id": "calendar.family", "event_id": "uid-1", "event": {}}

        with pytest.raises(HomeAssistantError) as err:
            await registrations["update_event"](call)

        message = str(err.value)
        assert "calendar.family" in message
        assert "(google)" in message
        assert "updating" in message
        assert "create, delete" in message

    @pytest.mark.asyncio
    async def test_delete_on_read_only_calendar_reports_no_support(self):
        """A calendar with no features at all says so rather than listing nothing."""
        from homeassistant.exceptions import HomeAssistantError

        entity = _calendar_entity("calendar.holidays", None)
        registrations = await _setup_with_calendar(entity)

        call = MagicMock()
        call.data = {"calendar_id": "calendar.holidays", "event_id": "uid-1"}

        with pytest.raises(HomeAssistantError) as err:
            await registrations["delete_event"](call)

        message = str(err.value)
        assert "calendar.holidays" in message
        assert "deleting" in message
        assert "none" in message
        # No platform on the entity, so no parenthetical origin.
        assert "(" not in message

    @pytest.mark.asyncio
    async def test_delete_events_in_range_uses_the_same_error(self):
        """The range variant reports support the same way as single-event delete."""
        from homeassistant.components.calendar.const import CalendarEntityFeature
        from homeassistant.exceptions import HomeAssistantError

        entity = _calendar_entity(
            "calendar.work",
            CalendarEntityFeature.CREATE_EVENT,
            platform_name="caldav",
        )
        registrations = await _setup_with_calendar(entity)

        call = MagicMock()
        call.data = {
            "calendar_id": "calendar.work",
            "start_date": "2026-01-01",
            "end_date": "2026-01-31",
        }

        with pytest.raises(HomeAssistantError) as err:
            await registrations["delete_events_in_range"](call)

        message = str(err.value)
        assert "calendar.work (caldav)" in message
        assert "it supports: create" in message
