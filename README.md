# Python-Utils

A collection of small command-line Python utilities for images, files and links.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Pillow](https://img.shields.io/badge/Pillow-8CAAE6?logo=python&logoColor=white)](https://python-pillow.org/)
[![NumPy](https://img.shields.io/badge/NumPy-013243?logo=numpy&logoColor=white)](https://numpy.org/)
[![Matplotlib](https://img.shields.io/badge/Matplotlib-11557C?logo=python&logoColor=white)](https://matplotlib.org/)
[![BLAKE3](https://img.shields.io/badge/BLAKE3-222222?logo=python&logoColor=white)](https://github.com/oconnor663/blake3-py)
[![Requests](https://img.shields.io/badge/Requests-2C5BB4?logo=python&logoColor=white)](https://requests.readthedocs.io/)
[![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Tor](https://img.shields.io/badge/Tor-7D4698?logo=torproject&logoColor=white)](https://www.torproject.org/)

## Requirements

On Debian/Ubuntu:

```bash
sudo apt update
sudo apt install -y python3-venv python3-tk fontconfig fonts-dejavu-core python3-pil.imagetk

# Optional:
sudo apt install -y tor

python3 -m venv .venv

source .venv/bin/activate

pip install --upgrade pip

pip install -r requirements.txt

python {name} [OPTIONS]
```

Run any script with `--help` to see all options.

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
