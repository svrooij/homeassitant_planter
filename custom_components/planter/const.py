"""Constants for the Planter integration."""

from datetime import timedelta

DOMAIN = "planter"
CONF_MOISTURE_SENSOR = "moisture_sensor"

DEFAULT_MIN_MOISTURE = 30
DEFAULT_MAX_MOISTURE = 70
MIN_MOISTURE = 0
MAX_MOISTURE = 100
WATERING_RISE_THRESHOLD = 5
WATERING_RISE_WINDOW = timedelta(minutes=30)

EVENT_NEEDS_WATER = "planter_needs_water"
EVENT_TOO_MUCH_WATER = "planter_too_much_water_given"

PLATFORMS = ("sensor", "binary_sensor", "number")
RUNTIME_DATA = "runtime"
