# Planter

Planter is a custom Home Assistant integration for monitoring a plant's moisture
sensor and configuring its watering setpoints.

## Installation

Home Assistant 2025.1 or later is required.

Copy `custom_components/planter` to your Home Assistant configuration's
`custom_components/planter` directory and restart Home Assistant. Add the
**Planter** integration from Settings > Devices & services and select an existing
device with a moisture sensor.

## Monitoring

The minimum and maximum moisture setpoints default to 30% and 70%. They
remain between 0% and 100%, with the minimum no greater than the maximum.
The needs-water sensor turns on when moisture is below the minimum.

Last water time is inferred when moisture rises by at least 5 percentage
points within 30 minutes. The first reading and readings after an unavailable
period establish a new baseline instead of implying watering.

The device exposes **Needs water** and **Too much water given** automation
triggers when a reading or setpoint change enters the corresponding range.
They also fire the `planter_needs_water` and
`planter_too_much_water_given` events, respectively. The latter indicates
moisture above the maximum; it does not establish what caused it.

## Development

Open the repository in VS Code and select **Reopen in Container**. The dev
container installs the dependencies in `requirements_test.txt`. Start the
**Home Assistant** launch configuration and open
<http://localhost:8123>. The `config` directory is a local Home Assistant
configuration; its `custom_components` link points to the integration in this
checkout. Runtime data in `config` is ignored by Git.

To run outside the container, use Python 3.12 and install the same requirements:

```sh
python -m pip install -r requirements_test.txt
python -m homeassistant --config config --debug
```

Run the tests with `pytest`.
