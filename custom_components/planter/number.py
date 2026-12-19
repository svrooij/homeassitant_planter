"""Configurable moisture setpoint entities for Planter."""

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE
from homeassistant.helpers.entity import EntityCategory

from .const import DOMAIN, MAX_MOISTURE, MIN_MOISTURE
from .coordinator import PlanterRuntime
from .entity import PlanterEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Set up minimum and maximum moisture setpoints."""
    runtime: PlanterRuntime = hass.data[DOMAIN][entry.entry_id]["runtime"]
    async_add_entities(
        [
            MoistureSetpoint(runtime, entry.entry_id, "min_moisture"),
            MoistureSetpoint(runtime, entry.entry_id, "max_moisture"),
        ]
    )


class MoistureSetpoint(PlanterEntity, NumberEntity):
    """A persistent percentage threshold bounded by its paired setpoint."""

    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, runtime: PlanterRuntime, entry_id: str, setpoint: str
    ) -> None:
        """Initialize a setpoint."""
        super().__init__(runtime)
        self.setpoint = setpoint
        self._attr_unique_id = f"{entry_id}_{setpoint}"
        self._attr_name = (
            "Minimum moisture" if setpoint == "min_moisture" else "Maximum moisture"
        )

    @property
    def native_value(self) -> float:
        """Return the configured threshold."""
        return getattr(self.runtime, self.setpoint)

    @property
    def native_min_value(self) -> float:
        """Return the lower range bound, including the other threshold."""
        if self.setpoint == "max_moisture":
            return self.runtime.min_moisture
        return MIN_MOISTURE

    @property
    def native_max_value(self) -> float:
        """Return the upper range bound, including the other threshold."""
        if self.setpoint == "min_moisture":
            return self.runtime.max_moisture
        return MAX_MOISTURE

    async def async_set_native_value(self, value: float) -> None:
        """Persist a valid threshold and refresh both number ranges."""
        await self.runtime.async_set_setpoint(self.setpoint, value)
