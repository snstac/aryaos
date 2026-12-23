# Combine aircraft and drone feeds

Use the `air` preset to select ADS-B, DJI DroneID, and receiver-based Remote ID.
Add explicit capabilities for UAT, Wi-Fi Remote ID, or Bluetooth Remote ID as needed.
See [Device roles](../config/device-roles.md) for the exact selections.

1. Connect the aircraft and drone receivers.
2. Select the role in **Cockpit > AryaOS Site > Device role**.
3. Confirm that the local receivers decode traffic.
4. Confirm that the tracks reach the chosen TAK destination.

GutCheck can send the device position from GPS. The local feeds use COTBridge to reach TAK.
See [ADS-B and UAT](air-adsb.md), [Drone detection](counter-uas.md), and [GPS](own-position-gps.md).
