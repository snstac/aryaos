# Bluetooth PAN payload

AryaOS Bluetooth PAN (Network Access Point) helpers and systemd units apply
only to legacy custom images through **stage-bt-pan**. The stock Air image
excludes these helpers. A custom image can use `pan0` for a local phone-to-box
IP link when Wi-Fi or Ethernet is unavailable.
