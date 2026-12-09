# First boot & first login

This page explains the first power-on, connection, login, and security steps for a new AryaOS device.

## The first-boot sequence {#the-first-boot-sequence-120-seconds}

A new AryaOS device performs first-boot setup when it starts. Startup time varies with the hardware. During this setup, the device:

1. **Resizes its filesystem** to fill the whole microSD card.
2. **Derives [`DEVICE_SUFFIX`](../reference/glossary.md#device_suffix)** - four lowercase hex characters taken from the last four characters of `/etc/machine-id` (or the primary NIC MAC if machine-id is unavailable).
3. **Sets the hostname** to `aryaos-xxxx`, where `xxxx` is the `DEVICE_SUFFIX`. This is also the mDNS name `aryaos-xxxx.local`.
4. **Names the Wi-Fi hotspot** `AryaOS-xxxx` (same suffix) via comitup.
5. **Stamps the CoT source id** `COT_HOST_ID=aryaos-xxxx`, used in Cursor on Target (CoT) flow-tags and remarks.
6. **Generates a self-signed web certificate** for the portal and the Cockpit HTTPS proxy.
7. **Expires the default `pi` password** on a fresh release image without lab access.
8. **Scans for sensor hardware.** The image starts with no sensor capabilities enabled. AryaOS attempts to enable the capabilities it detects.

The site configuration is in `/etc/aryaos/aryaos-config.txt`.

!!! warning "Do not edit `DEVICE_SUFFIX` by hand"
    `DEVICE_SUFFIX` ties together the hostname, the mDNS name (`aryaos-xxxx.local`), and the hotspot SSID. Changing it after first boot desynchronizes those. See [`DEVICE_SUFFIX`](../reference/glossary.md#device_suffix) in the glossary.

## LED behavior

The LEDs can flash during startup. Wait for the onboarding hotspot before you try to connect by Wi-Fi.

## Connect to the device

Once first boot completes, the device brings up an onboarding Wi-Fi hotspot.

1. Join the `AryaOS-xxxx` Wi-Fi network. The `xxxx` matches the end of the hostname.
2. Open the portal at `https://aryaos-xxxx.local/`.
3. If that name does not resolve on the hotspot, open `https://10.41.0.1/`.

The onboarding hotspot is open until you set a password. For Ethernet, connect the device to your local network. If the name does not resolve, use the device address from your network administrator or router.

!!! danger "Security: verify the web certificate before you log in"
    Do not enter credentials if you cannot verify the device's identity.
    A new device uses a self-signed web certificate. Your browser can show a certificate warning.
    A warning does not confirm that you reached your device.
    If you see a warning, use your organization's approved procedure to verify the device certificate and establish trust.
    If you cannot verify it, stop and contact your administrator.

See [Wi-Fi & onboarding hotspot](../networking/wifi-hotspot.md) or [Bluetooth PAN](../bluetooth-pan.md) for other connection options.

## First login

!!! danger "Security: change the default password at first login"
    Change the `pi` password at first login. The default password is public.

1. After you verify the device certificate, open Cockpit at `https://aryaos-xxxx.local/admin/`.
2. If you use the hotspot address, open `https://10.41.0.1/admin/` instead.
3. Log in as `pi` with the published default password for your image.
4. If Cockpit asks for a new password, set a strong, unique password.

If you do not get a prompt, change the password from the local console before you continue. Log in there as `pi`. Run `passwd`. Development images can skip password expiry. Use development images only in the lab.

## Secure the device {#secure-the-device}

Before you field a unit, walk this checklist. Each item links to the fuller page. All of it can be done from the web admin - SSH is optional.

- [ ] **Change the `pi` login password.** Forced at first login on release images. Set a strong password.
- [ ] **Set a Wi-Fi hotspot (WPA2) password.** The onboarding hotspot is open by default. In **Cockpit > AryaOS Site > Onboarding hotspot password**, set a WPA2 passphrase of 8-63 characters. See [Wi-Fi & onboarding hotspot](../networking/wifi-hotspot.md).
- [ ] **Rotate the Node-RED admin password.** AryaOS ships Node-RED with a publicly known default admin password. The Node-RED editor can run arbitrary code. Rotate it in **Cockpit > AryaOS Site > Node-RED admin password** (or run [`aryaos-set-nodered-password`](../reference/cli-helpers.md#aryaos-set-nodered-password)). See [Node-RED dashboard](../node-red.md).
- [ ] **(Optional) Join a VPN.** For remote management, join the device to Tailscale from **Cockpit > AryaOS Site > VPN**. See [VPN (Tailscale)](../networking/vpn-tailscale.md).

!!! tip "Review the full security posture"
    AryaOS ships with a hardened SSH daemon, fail2ban, sysctl hardening, per-device TLS, firewalld, and Debian-security unattended-upgrades. See [Security posture](../security.md) for details.

## Check and set the device role

First-boot detection can enable only the sensors it identifies. A device with no detected sensors can remain in the `relay` role. A role does not confirm that a receiver has data.

1. In Cockpit, open **AryaOS Site**.
2. In **Device role**, check the current role and its sensor services.
3. If the role does not include the sensors you need, select the correct preset in **Role**.
4. Before you apply the role, check which services it includes. Applying a role stops managed sensor services outside that role.
5. Select **Apply role**.
6. Confirm the change.
7. In **Sensor services**, check the state of the services you need.

The role names and presets depend on the installed version. Before you select `air`, check for at least one crewed-aircraft source and one uncrewed-aircraft source. A crewed-aircraft source can use ADS-B or UAT. An uncrewed-aircraft source can use Remote ID or DJI DroneID.

## Check power status

On the portal, select **SYSTEM**. If you use the detailed view, select **POWER**.
Both controls open **Power details**.

- **Active now** lists current Raspberry Pi power and throttling flags.
- **Recorded since power-on** lists flags the device recorded in this power cycle. An earlier undervoltage flag does not mean that the condition is active now.
- **Input voltage now** shows the measured 5 V input when that value is available. An unavailable value does not tell you whether the voltage is normal.

## Self-assembled devices: set SDR serials

If you built the device yourself, assign each RTL-SDR a unique serial so the decoders can tell them apart. Do this from **Cockpit > AryaOS Site > Radios** or with [`aryaos-sdr`](../reference/cli-helpers.md#aryaos-sdr):

```bash
sudo aryaos-sdr list
sudo aryaos-sdr set-serial 0 stx:1090:0
```

See [Radios & SDRs](../config/radios-sdr.md) for details.

## Next steps

<div class="grid cards" markdown>

- :material-cog: **Pick a mission** - Deploy for aircraft, vessels, drones, or position. [Deploy guides](../deploy/index.md)
- :material-view-dashboard: **Web admin tour** - The AryaOS Site page and gateway plugins. [AryaOS Site page](../admin/aryaos-site.md)
- :material-help-circle: **Something wrong?** - Symptom-to-fix checks. [Troubleshooting](../troubleshooting.md)

</div>
