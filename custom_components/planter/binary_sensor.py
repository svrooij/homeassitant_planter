"""Binary sensor entities for Planter."""

from homeassistant.components.binary_sensor import BinarySensorEntity

from .const import DOMAIN
from .coordinator import PlanterRuntime
from .entity import PlanterEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Set up the needs-water binary sensor."""
    runtime: PlanterRuntime = hass.data[DOMAIN][entry.entry_id]["runtime"]
    async_add_entities([NeedsWaterBinarySensor(runtime, entry.entry_id)])


class NeedsWaterBinarySensor(PlanterEntity, BinarySensorEntity):
    """Indicate when moisture is below the minimum setpoint."""

    _attr_name = "Needs water"

    def __init__(self, runtime: PlanterRuntime, entry_id: str) -> None:
        """Initialize the binary sensor."""
        super().__init__(runtime)
        self._attr_unique_id = f"{entry_id}_needs_water"

    @property
    def available(self) -> bool:
        """Unavailable when the source moisture sensor has no valid reading."""
        return self.runtime.available

    @property
    def is_on(self) -> bool:
        """Return whether the plant is below its minimum setpoint."""
        return self.runtime.needs_water
