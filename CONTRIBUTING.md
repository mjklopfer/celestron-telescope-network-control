# Contributing to Celestron Telescope Network Control

## Report a problem or suggest a change

Use the [issue templates](https://github.com/mjklopfer/celestron-telescope-network-control/issues/new/choose) for bugs and feature requests. Include the operating system, mount and adapter models, connection profile, client application and their versions. Say whether the client discovered the Bridge and whether both motor controllers replied. Remove credentials, private observing locations and unrelated network traffic from logs or screenshots. For a security concern, use the [private reporting instructions](SECURITY.md).

## Test a change

Install the development dependencies with `python -m pip install -e '.[dev]'`. Run `ruff check .` and `python -m unittest discover -v`. On Linux without a display, run the tests with `xvfb-run -a python -m unittest discover -v`. See the [README](README.md) for setup and the [user guide](docs/USER-GUIDE.md) for operating instructions.

In your pull request, describe the user-visible change and the checks you ran. For hardware results, identify the equipment and what you observed. Simulator results and physical mount results should each be identifiable.

## Licensing and conduct

Original contributions use the [MIT License](LICENSE). Third-party materials retain their own terms. Link to vendor firmware, SDKs and manuals when referencing them. The [code of conduct](CODE_OF_CONDUCT.md) applies to project discussions and contributions.
