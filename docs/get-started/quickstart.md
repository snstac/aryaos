# Quickstart

Use this guide to set up an AryaOS device with an ADS-B receiver. The first login steps apply to other sensor configurations.

!!! tip "What you need"
    - A supported Raspberry Pi and a microSD card of at least 16 GB ([hardware requirements](hardware.md)).
    - A USB [SDR](../reference/glossary.md#sdr) and a 1090 MHz antenna for ADS-B.
    - A phone or tablet with ATAK or iTAK, or a computer with WinTAK.
    - A workstation to write the image to the microSD card.

## 1. Write the image {#1-flash-the-card}

!!! caution "Data loss"
    Before you write the image, make sure that you selected the correct microSD card.
    The write operation erases all data on that card.

If you use [AryaOS Imager](https://github.com/snstac/aryaos-imager/releases), do these steps:

1. Install AryaOS Imager.
2. Insert the microSD card in the workstation.
3. Open AryaOS Imager.
4. Select **AryaOS (latest release)**.
5. Select the microSD card.
6. Write the image.
7. Wait until verification is complete.

For Raspberry Pi Imager or balenaEtcher, see [Write the image to the microSD card](flash-the-image.md).

## 2. Start the device {#2-boot-the-box}

1. With the power off, insert the microSD card in the Raspberry Pi.
2. Connect the antenna to the receiver.
3. Connect the receiver to the Raspberry Pi.
4. Apply power.
5. Wait for the `AryaOS-xxxx` Wi-Fi network to appear.

The device examines attached hardware during first boot. It can start with no sensor services enabled. Do not use the initial role as proof of which sensors operate.

## 3. Connect and log in {#3-connect-a-device}

1. Join `AryaOS-xxxx` from your phone, tablet, or computer.
2. Open `https://aryaos-xxxx.local/` to see the portal.
3. If the name does not resolve on the hotspot, open `https://10.41.0.1/`.
4. Before you enter credentials, follow the [certificate instructions](first-boot.md#connect-to-the-device). A new device uses a self-signed certificate.
5. Open `https://aryaos-xxxx.local/admin/` for Cockpit.
6. If you use the hotspot address, open `https://10.41.0.1/admin/` instead.
7. Log in as `pi`.
8. Change the public default password at first login. If there is no prompt, see [First login](first-boot.md#first-login).

For an Ethernet connection, see [Connect to the device](first-boot.md#connect-to-the-device). Set a [hotspot password](../networking/wifi-hotspot.md) before field use.

## 4. Check the device role and TAK setup {#4-point-tak-at-the-gateway}

1. In Cockpit, open **AryaOS Site**.
2. Check **Device role**.
3. If the role does not include the sensors you need, follow the [device role procedure](first-boot.md#check-and-set-the-device-role).

For a TAK Server, use **TAK connection** in **Cockpit > AryaOS Site**, not the portal. See [Connect a TAK Server](../deploy/connect-tak-server.md).

For local TAK use, the default AryaOS output is Mesh SA multicast. Enable Mesh SA multicast in your TAK app. For the exact setting, see the instructions for your app version. If your network blocks multicast, see [Connect a TAK Server](../deploy/connect-tak-server.md).

## 5. Confirm you see tracks

1. In Cockpit, open **AryaOS Site**.
2. In **Sensor services**, check that `adsbcot` and the configured 1090 MHz decoder are active.
3. Check the TAK map for aircraft tracks when traffic is in range.

An active service is not proof that it receives aircraft data. A track on the TAK map shows that the app received track data. If you see no tracks, see [Troubleshooting](../troubleshooting.md).

On the portal, **SYSTEM** opens **Power details**. In the detailed view, select **POWER**. A flag recorded since power-on does not mean the condition is active now. See [Check power status](first-boot.md#check-power-status).

## Where to next

<div class="grid cards" markdown>

-   :material-airplane: **[Tune the ADS-B setup](../deploy/air-adsb.md)** - decoder choice, UAT, gain, dual SDRs.
-   :material-map-marker-path: **[Other missions](../deploy/index.md)** - maritime, drones, GPS, multi-sensor.
-   :material-server-network: **[Connect a TAK Server](../deploy/connect-tak-server.md)** - forward tracks to a server.
-   :material-application-cog: **[Tour Cockpit](../admin/index.md)** - review the configuration options.
-   :material-shield-check: **[Secure the device](first-boot.md#secure-the-device)** - passwords, Wi-Fi, VPN.

</div>