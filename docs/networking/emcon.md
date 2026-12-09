# Radio control

Use **Radio control** in **Cockpit > AryaOS Site** or the `aryaos-radio` command.
You can turn off just the Wi-Fi hotspot or turn off both Wi-Fi and Bluetooth.

!!! info "Ethernet stays on"
    You can still reach the device over Ethernet.

## Disable the Wi-Fi hotspot

If the device uses Ethernet, you can turn off the `aryaos-xxxx` hotspot. Disabling the hotspot stops the broadcast and keeps it off across reboots.

=== "In Cockpit"

    In **AryaOS Site > Radio control**, select **Disable Wi-Fi hotspot**.

=== "From the shell"

    ```bash
    sudo aryaos-radio ap off      # stop the aryaos-xxxx broadcast (persists across reboot)
    sudo aryaos-radio ap on       # bring it back
    sudo aryaos-radio ap status
    ```

The Wi-Fi radio itself stays available (e.g. to join a Wi-Fi network as a
client). Only the hotspot is off. To turn off both Wi-Fi and Bluetooth, use radio silence.

## Radio silence

Radio silence turns off **Wi-Fi and Bluetooth**. Ethernet stays on.
Receivers keep running. Radio silence stays on after a restart.
AryaOS reapplies the radio block before it starts the network.

=== "In Cockpit"

    If you are connected over Wi-Fi or Bluetooth, switching on radio silence disconnects you.
    In **AryaOS Site > Radio control**, select **Turn on radio silence**.
    To remove the block, select **Turn off radio silence**.

=== "From the shell"

    ```bash
    sudo aryaos-radio silence on      # turn off Wi-Fi and Bluetooth
    sudo aryaos-radio silence off     # remove the block
    sudo aryaos-radio silence status  # show radio silence status
    ```

!!! warning "Radio silence does not turn off receivers"
    If you need to turn off an attached receiver, unplug it.

## Hotspot clients cannot reach the wired network

Whether radio silence is on or off, AryaOS **never bridges or routes** a wireless onboarding
client onto the wired ethernet. The firewalld default zone ships with no
intra-zone forwarding. A hotspot or Bluetooth PAN client can reach the device's
onboarding and administration services. The firewall never routes that client
to `eth0` or the upstream network. This rule also applies when the host enables
`net.ipv4.ip_forward`. See
[Firewall](firewall.md) for the zone details.

## Related

<div class="grid cards" markdown>

- :material-wifi: **Wi-Fi & onboarding** - the hotspot and how a box joins Wi-Fi. [Wi-Fi & onboarding hotspot](wifi-hotspot.md)
- :material-wall-fire: **Firewall** - the zone allowlist and AP/PAN isolation. [Firewall](firewall.md)
- :material-radio-tower: **Radios & SDRs** - SDR dongle management. [Radios & SDRs](../config/radios-sdr.md)

</div>
