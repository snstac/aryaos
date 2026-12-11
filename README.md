<img src="docs/brand/logo/mark-aryaos.svg" width="160" height="160" alt="AryaOS Signal Block mark">

# AryaOS - aircraft and drone awareness for TAK

AryaOS is an open-source Raspberry Pi image. It receives signals from nearby aircraft and drones. It sends tracks to the Team Awareness Kit (TAK) as Cursor on Target (CoT) messages.

[**Get started with AryaOS**](https://aryaos.org/get-started/quickstart/)

## Air missions

- **Wildland fire:** Give crews on the ground a local aircraft picture during aerial firefighting.
- **Search and rescue:** Share the local air picture with teams on the ground.
- **Drone awareness:** Show detected drones on the TAK map.

## Air receivers and roles

| Source | Capability |
|--------|------------|
| ADS-B at 1090 MHz | `adsb` |
| UAT at 978 MHz | `uat` |
| Remote ID over Wi-Fi | `wifi-rid` |
| Remote ID over Bluetooth LE | `ble-rid` |
| Remote ID from a serial receiver | `rid` |
| DJI DroneID | `dji` |

The Air role label describes the configured sources. It does not show whether the device receives a signal.

| Role | Configured sources |
|------|--------------------|
| `air` | At least one crewed aircraft source and one drone source |
| `air-manned` | ADS-B, UAT, or both |
| `air-unmanned` | Remote ID, DJI DroneID, or both |

## Local operation and setup

- **Offline operation:** A local TAK client can receive tracks over the AryaOS Wi-Fi hotspot without internet access.
- **Browser setup:** Use the Cockpit web console for basic setup. You do not need a terminal for the quickstart.
- **GPS position:** `gpsd` reads the GPS receiver. LINCOT sends the device position to TAK. GPSCOT shares GPS data with TAK clients.
- **TAK routing:** COTBridge routes CoT messages between configured TAK destinations.
- **Node-RED:** The image includes Node-RED. It is off by default.

## Development

- [Build the image](docs/build.md) with Docker and pi-gen.
- [Work with a development Pi](docs/dev-pi.md).
- [Review the contributor instructions](AGENTS.md).

## Stakeholders

The Colorado Center of Excellence for Advanced Technology Aerial Firefighting and the USDA Forest Service funded the original work.

## License & Copyright

<!-- simple-english: off -->

Copyright [Sensors & Signals LLC](https://www.snstac.com/)

Licensed under the Apache License, Version 2.0 (the "License").
You can not use this file except in compliance with the License.
You can obtain a copy of the License at [https://www.apache.org/licenses/LICENSE-2.0](https://www.apache.org/licenses/LICENSE-2.0)

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

<!-- simple-english: on -->
