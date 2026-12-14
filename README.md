# FanCars maps

Public copy of the CoMaps offline regional maps (version **261004**, series 2026.06.28) used by the FanCars game.

- `catalog/261004/countries.txt`: the CoMaps catalog of this version (region ids, sizes, SHA-1).
- `catalog/261004/manifest.json`: download URL, size and SHA-1 of every mirrored region.
- The `.mwm` files are in this repo's **Releases** (`maps-261004-1`, `maps-261004-2`).
- `tools/mirror.py` and `.github/workflows/mirror.yml` make the copy. Each file is checked against the catalog SHA-1 before upload.

## License and attribution

Map data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, available under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/).
The map files were built by [CoMaps](https://codeberg.org/comaps/comaps) and are redistributed unchanged.
