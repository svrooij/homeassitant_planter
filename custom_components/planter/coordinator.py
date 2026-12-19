"""Runtime state shared by Planter entities."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
import math
from typing import Any

from homeassistant.core import Event, HomeAssistant, State
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_MOISTURE_SENSOR,
    DEFAULT_MAX_MOISTURE,
    DEFAULT_MIN_MOISTURE,
    DOMAIN,
    EVENT_NEEDS_WATER,
    EVENT_TOO_MUCH_WATER,
    MAX_MOISTURE,
    MIN_MOISTURE,
    WATERING_RISE_THRESHOLD,
    WATERING_RISE_WINDOW,
)


class PlanterRuntime:
    """Track moisture, setpoints, and inferred watering events."""

    def __init__(self, hass: HomeAssistant, entry: Any) -> None:
        self.hass = hass
        self.entry = entry
        self.moisture_sensor = entry.data[CONF_MOISTURE_SENSOR]
        self.device_id = entry.data["device_id"]
        device = dr.async_get(hass).async_get(self.device_id)
        if device is None:
            raise ValueError(f"Selected device {self.device_id} no longer exists")
        self._device_info = DeviceInfo(
            identifiers=frozenset(device.identifiers),
            connections=frozenset(device.connections),
        )
        self._store = Store(hass, 1, f"{DOMAIN}_{entry.entry_id}.json")
        self._listeners: set[Callable[[], None]] = set()
        self._unsub_state_change: Callable[[], None] | None = None
        self.min_moisture = DEFAULT_MIN_MOISTURE
        self.max_moisture = DEFAULT_MAX_MOISTURE
        self.last_watered: datetime | None = None
        self.moisture: float | None = None
        self._rise_samples: list[tuple[float, datetime]] = []
        self._status: str | None = None

    @property
    def device_info(self) -> DeviceInfo:
        """Return the chosen sensor's existing device identifiers."""
        return self._device_info

    @property
    def needs_water(self) -> bool:
        """Whether the current moisture reading is below the minimum."""
        return self.moisture is not None and self.moisture < self.min_moisture

    @property
    def available(self) -> bool:
        """Whether a valid percentage reading is currently available."""
        return self.moisture is not None

    async def async_setup(self) -> None:
        """Restore persisted values and begin tracking the source sensor."""
        saved = await self._store.async_load() or {}
        self.min_moisture = self._valid_setpoint(
            saved.get("min_moisture"), DEFAULT_MIN_MOISTURE
        )
        self.max_moisture = self._valid_setpoint(
            saved.get("max_moisture"), DEFAULT_MAX_MOISTURE
        )
        if self.min_moisture > self.max_moisture:
            self.min_moisture = DEFAULT_MIN_MOISTURE
            self.max_moisture = DEFAULT_MAX_MOISTURE
        saved_time = saved.get("last_watered")
        if isinstance(saved_time, str):
            self.last_watered = dt_util.parse_datetime(saved_time)

        self._unsub_state_change = async_track_state_change_event(
            self.hass, [self.moisture_sensor], self._handle_state_change
        )
        # A reading present during startup is the baseline, not evidence that
        # watering just occurred or that a new notification should be emitted.
        await self._async_process_state(self.hass.states.get(self.moisture_sensor))

    async def async_unload(self) -> None:
        """Stop listening to the source sensor."""
        if self._unsub_state_change is not None:
            self._unsub_state_change()
            self._unsub_state_change = None

    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Register an entity state writer and return its removal callback."""
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    async def async_set_setpoint(self, name: str, value: float) -> None:
        """Update a setpoint without allowing the two thresholds to cross."""
        value = float(value)
        if not math.isfinite(value) or not MIN_MOISTURE <= value <= MAX_MOISTURE:
            raise ValueError("Setpoint must be between 0 and 100")
        previous_status = self._status
        if name == "min_moisture":
            if value > self.max_moisture:
                raise ValueError("Minimum moisture cannot exceed maximum moisture")
            self.min_moisture = value
        elif name == "max_moisture":
            if value < self.min_moisture:
                raise ValueError("Maximum moisture cannot be below minimum moisture")
            self.max_moisture = value
        else:
            raise ValueError(f"Unknown setpoint: {name}")
        self._status = self._get_status()
        if previous_status is not None and self._status != previous_status:
            self._fire_status_event()
        await self._async_save()
        self._notify()

    @staticmethod
    def _valid_setpoint(value: Any, default: int) -> float:
        """Return a restored value if it is a valid finite percentage."""
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            return float(default)
        if math.isfinite(numeric) and MIN_MOISTURE <= numeric <= MAX_MOISTURE:
            return numeric
        return float(default)

    @staticmethod
    def _parse_moisture(state: State | None) -> float | None:
        """Parse a valid percentage reading; unavailable and non-percent values are ignored."""
        if state is None or state.state in ("unknown", "unavailable"):
            return None
        if state.attributes.get("unit_of_measurement") not in (None, "%"):
            return None
        try:
            value = float(state.state)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(value) or not MIN_MOISTURE <= value <= MAX_MOISTURE:
            return None
        return value

    async def _handle_state_change(self, event: Event) -> None:
        """Process updates from the configured moisture sensor."""
        await self._async_process_state(event.data.get("new_state"))

    async def _async_process_state(self, state: State | None) -> None:
        """Update readings, infer watering, and emit boundary-transition events."""
        reading = self._parse_moisture(state)
        if reading is None:
            self.moisture = None
            self._rise_samples.clear()
            self._status = None
            self._notify()
            return

        now = dt_util.utcnow()
        previous_status = self._status
        self.moisture = reading
        self._rise_samples = [
            sample
            for sample in self._rise_samples
            if timedelta(0) <= timedelta_between(now, sample[1]) <= WATERING_RISE_WINDOW
        ]
        lowest_sample = min(self._rise_samples, key=lambda sample: sample[0], default=None)
        if (
            lowest_sample is not None
            and reading - lowest_sample[0] >= WATERING_RISE_THRESHOLD
        ):
            self.last_watered = now
            await self._async_save()
            self._rise_samples = [(reading, now)]
        else:
            self._rise_samples.append((reading, now))
        self._status = self._get_status()
        if previous_status is not None and self._status != previous_status:
            self._fire_status_event()
        self._notify()

    def _get_status(self) -> str | None:
        """Classify a current moisture reading against configured setpoints."""
        if self.moisture is None:
            return None
        if self.moisture < self.min_moisture:
            return "dry"
        if self.moisture > self.max_moisture:
            return "wet"
        return "normal"

    def _fire_status_event(self) -> None:
        """Fire an event when a reading or edited threshold enters an alert state."""
        event_type = {
            "dry": EVENT_NEEDS_WATER,
            "wet": EVENT_TOO_MUCH_WATER,
        }.get(self._status)
        if event_type is not None:
            self.hass.bus.async_fire(event_type, self._event_data())

    def _event_data(self) -> dict[str, Any]:
        """Build a consistent device-associated event payload."""
        return {
            "device_id": self.device_id,
            "entity_id": self.moisture_sensor,
            "config_entry_id": self.entry.entry_id,
            "moisture": self.moisture,
            "min_moisture": self.min_moisture,
            "max_moisture": self.max_moisture,
        }

    async def _async_save(self) -> None:
        """Persist setpoints and the inferred last-watered timestamp."""
        await self._store.async_save(
            {
                "min_moisture": self.min_moisture,
                "max_moisture": self.max_moisture,
                "last_watered": (
                    self.last_watered.isoformat() if self.last_watered else None
                ),
            }
        )

    def _notify(self) -> None:
        """Write all entities sharing this runtime."""
        for listener in tuple(self._listeners):
            listener()


def timedelta_between(later: datetime, earlier: datetime) -> timedelta:
    """Return a non-negative elapsed duration for timestamp comparison."""
    return later - earlier
