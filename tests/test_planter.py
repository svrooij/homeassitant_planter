"""Focused tests for Planter config, moisture handling, and persistence."""

import json
from pathlib import Path

import pytest

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import PERCENTAGE
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.planter.const import (
    CONF_MOISTURE_SENSOR,
    DOMAIN,
    EVENT_NEEDS_WATER,
    EVENT_TOO_MUCH_WATER,
)
from custom_components.planter import device_trigger
from pytest_homeassistant_custom_component.common import MockConfigEntry


def test_hacs_manifest():
    hacs_manifest = json.loads(
        (Path(__file__).parents[1] / "hacs.json").read_text()
    )

    assert hacs_manifest["name"] == "Planter"


def test_integration_manifest_has_required_metadata():
    manifest = json.loads(
        (
            Path(__file__).parents[1]
            / "custom_components/planter/manifest.json"
        ).read_text()
    )

    assert {
        "domain",
        "documentation",
        "issue_tracker",
        "codeowners",
        "name",
        "version",
    }.issubset(manifest)


async def _create_moisture_sensor(hass, sensor_id="sensor.plant_moisture"):
    """Create a registered percent moisture sensor on a test device."""
    source_entry = MockConfigEntry(domain="test_source")
    source_entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source_entry.entry_id,
        identifiers={("test_source", "plant-1")},
        name="Plant",
    )
    er.async_get(hass).async_get_or_create(
        "sensor",
        "test_source",
        "plant_moisture",
        suggested_object_id=sensor_id.split(".", 1)[1],
        device_id=device.id,
        original_device_class=SensorDeviceClass.MOISTURE,
        unit_of_measurement=PERCENTAGE,
    )
    hass.states.async_set(
        sensor_id,
        "40",
        {
            "device_class": SensorDeviceClass.MOISTURE,
            "unit_of_measurement": PERCENTAGE,
            "friendly_name": "Plant moisture",
        },
    )
    return device


async def _setup_planter(hass, device, sensor_id="sensor.plant_moisture"):
    """Set up a Planter entry using an already-registered sensor."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_MOISTURE_SENSOR: sensor_id, "device_id": device.id},
        title="Plant moisture",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _entity_id_for_unique_id(hass, platform, unique_id):
    """Find an entity created by a test config entry."""
    entity = er.async_get(hass).async_get_entity_id(platform, DOMAIN, unique_id)
    assert entity is not None
    return entity


async def test_config_flow_requires_registered_moisture_sensor(hass):
    """The flow selects a device, auto-selects its sole sensor, and is unique."""
    device = await _create_moisture_sensor(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] == "form"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"device_id": device.id}
    )
    assert result["type"] == "create_entry"
    assert result["data"]["device_id"] == device.id

    duplicate = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    duplicate = await hass.config_entries.flow.async_configure(
        duplicate["flow_id"], {"device_id": device.id}
    )
    assert duplicate["type"] == "abort"
    assert duplicate["reason"] == "already_configured"

    unsupported_device = dr.async_get(hass).async_get_or_create(
        config_entry_id=next(iter(device.config_entries)),
        identifiers={("test_source", "unsupported")},
        name="Unsupported",
    )
    unsupported = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    unsupported = await hass.config_entries.flow.async_configure(
        unsupported["flow_id"], {"device_id": unsupported_device.id}
    )
    assert unsupported["type"] == "form"
    assert unsupported["errors"]["base"] == "invalid_device"

async def test_rise_detection_threshold_and_unavailability(hass):
    """Cumulative rises update last watering; unavailability clears the baseline."""
    device = await _create_moisture_sensor(hass)
    entry = await _setup_planter(hass, device)
    timestamp_entity = _entity_id_for_unique_id(
        hass, "sensor", f"{entry.entry_id}_last_watering"
    )
    assert hass.states.get(timestamp_entity).state == "unknown"

    hass.states.async_set("sensor.plant_moisture", "42", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert hass.states.get(timestamp_entity).state == "unknown"

    hass.states.async_set("sensor.plant_moisture", "44", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert hass.states.get(timestamp_entity).state == "unknown"

    hass.states.async_set("sensor.plant_moisture", "45", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert hass.states.get(timestamp_entity).state != "unknown"

    # An unavailable interval clears the baseline; recovery is not inferred as watering.
    hass.states.async_set("sensor.plant_moisture", "unavailable", {})
    await hass.async_block_till_done()
    previous_value = hass.states.get(timestamp_entity).state
    hass.states.async_set("sensor.plant_moisture", "70", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert hass.states.get(timestamp_entity).state == previous_value


async def test_rise_detection_expires_after_window(hass, freezer):
    """A partial increase older than the 30-minute window does not count."""
    freezer.move_to("2026-01-01 10:00:00")
    device = await _create_moisture_sensor(hass)
    entry = await _setup_planter(hass, device)
    timestamp_entity = _entity_id_for_unique_id(
        hass, "sensor", f"{entry.entry_id}_last_watering"
    )

    hass.states.async_set("sensor.plant_moisture", "42", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    freezer.move_to("2026-01-01 10:31:00")
    hass.states.async_set("sensor.plant_moisture", "45", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert hass.states.get(timestamp_entity).state == "unknown"

    hass.states.async_set("sensor.plant_moisture", "50", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert hass.states.get(timestamp_entity).state != "unknown"


async def test_needs_water_events_and_setpoint_constraints(hass):
    """Boundary events are strict, discoverable, and include the source device."""
    device = await _create_moisture_sensor(hass)
    entry = await _setup_planter(hass, device)
    runtime = hass.data[DOMAIN][entry.entry_id]["runtime"]
    binary_entity = _entity_id_for_unique_id(
        hass, "binary_sensor", f"{entry.entry_id}_needs_water"
    )
    min_entity = _entity_id_for_unique_id(
        hass, "number", f"{entry.entry_id}_min_moisture"
    )
    max_entity = _entity_id_for_unique_id(
        hass, "number", f"{entry.entry_id}_max_moisture"
    )
    assert hass.states.get(binary_entity).state == "off"
    assert float(hass.states.get(min_entity).state) == 30
    assert float(hass.states.get(max_entity).state) == 70
    triggers = await device_trigger.async_get_triggers(hass, device.id)
    assert {trigger["type"] for trigger in triggers} == {
        "needs_water",
        "too_much_water_given",
    }
    translations = json.loads(
        (
            Path(__file__).parents[1]
            / "custom_components/planter/strings.json"
        ).read_text()
    )
    assert set(translations["device_automation"]["trigger_type"]) == {
        trigger["type"] for trigger in triggers
    }
    assert all(trigger["entity_id"] == "sensor.plant_moisture" for trigger in triggers)
    for entity_id in (binary_entity, min_entity, max_entity):
        assert er.async_get(hass).async_get(entity_id).device_id == device.id

    needs_events = []
    wet_events = []
    device_trigger_events = []

    @callback
    def record_needs(event):
        needs_events.append(event.data)

    @callback
    def record_wet(event):
        wet_events.append(event.data)

    async def record_device_trigger(variables, context):
        device_trigger_events.append(variables["trigger"])

    hass.bus.async_listen(EVENT_NEEDS_WATER, record_needs)
    hass.bus.async_listen(EVENT_TOO_MUCH_WATER, record_wet)
    remove_trigger = await device_trigger.async_attach_trigger(
        hass,
        next(trigger for trigger in triggers if trigger["type"] == "needs_water"),
        record_device_trigger,
        {
            "domain": DOMAIN,
            "name": "Test",
            "home_assistant_start": False,
            "variables": {},
            "trigger_data": {},
        },
    )
    hass.states.async_set("sensor.plant_moisture", "30", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert hass.states.get(binary_entity).state == "off"
    assert not needs_events
    hass.states.async_set("sensor.plant_moisture", "29", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert hass.states.get(binary_entity).state == "on"
    assert len(needs_events) == 1
    assert needs_events[0]["device_id"] == device.id
    await hass.async_block_till_done()
    assert len(device_trigger_events) == 1
    assert device_trigger_events[0]["platform"] == "device"
    assert device_trigger_events[0]["event"].data["device_id"] == device.id

    hass.states.async_set("sensor.plant_moisture", "50", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    hass.states.async_set("sensor.plant_moisture", "75", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    hass.states.async_set("sensor.plant_moisture", "80", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert len(wet_events) == 1
    assert wet_events[0]["entity_id"] == "sensor.plant_moisture"

    # Setpoint edits that place the current reading in a new boundary zone
    # produce the same device-associated event as sensor-driven transitions.
    await runtime.async_set_setpoint("max_moisture", 90)
    await runtime.async_set_setpoint("min_moisture", 81)
    assert len(needs_events) == 2
    assert needs_events[-1]["device_id"] == device.id

    await runtime.async_set_setpoint("min_moisture", 50)
    assert runtime.min_moisture == 50
    try:
        await runtime.async_set_setpoint("max_moisture", 49)
    except ValueError:
        pass
    else:
        raise AssertionError("Maximum setpoint below the minimum was accepted")
    remove_trigger()


async def test_persistent_setpoints_and_multiple_sensors(hass):
    """Each sensor has independent unique entities and its setpoints survive reload."""
    first_device = await _create_moisture_sensor(hass)
    first_entry = await _setup_planter(hass, first_device)
    runtime = hass.data[DOMAIN][first_entry.entry_id]["runtime"]
    await runtime.async_set_setpoint("min_moisture", 25)
    await runtime.async_set_setpoint("max_moisture", 65)
    await hass.config_entries.async_unload(first_entry.entry_id)
    await hass.config_entries.async_setup(first_entry.entry_id)
    await hass.async_block_till_done()
    restored = hass.data[DOMAIN][first_entry.entry_id]["runtime"]
    assert restored.min_moisture == 25
    assert restored.max_moisture == 65

    second_source_entry = MockConfigEntry(domain="test_source_2")
    second_source_entry.add_to_hass(hass)
    second_device = dr.async_get(hass).async_get_or_create(
        config_entry_id=second_source_entry.entry_id,
        identifiers={("test_source_2", "plant-2")},
        name="Plant Two",
    )
    second_sensor = er.async_get(hass).async_get_or_create(
        "sensor",
        "test_source_2",
        "moisture",
        device_id=second_device.id,
        original_device_class=SensorDeviceClass.MOISTURE,
        unit_of_measurement=PERCENTAGE,
    )
    hass.states.async_set(
        second_sensor.entity_id,
        "45",
        {
            "device_class": SensorDeviceClass.MOISTURE,
            "unit_of_measurement": PERCENTAGE,
        },
    )
    second_entry = await _setup_planter(hass, second_device, second_sensor.entity_id)
    assert first_entry.entry_id != second_entry.entry_id
    assert (
        _entity_id_for_unique_id(
            hass, "number", f"{first_entry.entry_id}_min_moisture"
        )
        != _entity_id_for_unique_id(
            hass, "number", f"{second_entry.entry_id}_min_moisture"
        )
    )


async def test_device_flow_selects_entity_when_device_has_multiple_sensors(hass):
    """The chosen device determines the second-step sensor choices."""
    device = await _create_moisture_sensor(hass)
    second_sensor = er.async_get(hass).async_get_or_create(
        "sensor",
        "test_source",
        "plant_moisture_2",
        device_id=device.id,
        original_device_class=SensorDeviceClass.MOISTURE,
        unit_of_measurement=PERCENTAGE,
    )
    assert hass.states.get(second_sensor.entity_id) is None

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"device_id": device.id}
    )
    assert result["type"] == "form"
    assert result["step_id"] == "select_sensor"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MOISTURE_SENSOR: second_sensor.entity_id}
    )
    assert result["type"] == "create_entry"
    assert result["data"][CONF_MOISTURE_SENSOR] == second_sensor.entity_id


async def test_setup_does_not_create_device_when_source_device_is_missing(hass):
    """A stale entry fails setup instead of creating a synthetic Planter device."""
    device = await _create_moisture_sensor(hass)
    before = len(dr.async_get(hass).devices)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_MOISTURE_SENSOR: "sensor.plant_moisture",
            "device_id": "missing-device",
        },
    )
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert len(dr.async_get(hass).devices) == before
    assert dr.async_get(hass).async_get(device.id) is not None
