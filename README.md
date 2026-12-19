# Planter

Planter is a custom Home Assistant integration for monitoring a plant's moisture
sensor and configuring its watering setpoints.

## Installation

Copy `custom_components/planter` to your Home Assistant configuration's
`custom_components/planter` directory and restart Home Assistant. Add the
**Planter** integration from Settings > Devices & services and select an existing
device with a moisture sensor.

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
