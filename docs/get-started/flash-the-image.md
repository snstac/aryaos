# Write the image to the microSD card {#flash-the-image}

Write the AryaOS image to a microSD card. Then start the Raspberry Pi from that card. AryaOS Imager downloads the image for you. You can also use Raspberry Pi Imager or balenaEtcher.

!!! caution "Data loss"
    Before you write the image, make sure that you selected the correct microSD card.
    The write operation erases all data on that card.

## Before you begin

- A supported Raspberry Pi and a microSD card of at least **16 GB** (32 GB recommended) - see [Hardware & requirements](hardware.md).
- A Windows or Linux workstation for AryaOS Imager v1.0.0. Use another supported writer on macOS.
- The AryaOS image file (next section).

## Get the image

**If you use AryaOS Imager you can skip this section** - it fetches the current image itself.

| Source | Where | When to use |
|---|---|---|
| AryaOS Imager | [github.com/snstac/aryaos-imager](https://github.com/snstac/aryaos-imager/releases) | Easiest: picks up the latest image automatically |
| GitHub Releases | [github.com/snstac/aryaos/releases](https://github.com/snstac/aryaos/releases) | Downloading the `.img.xz` by hand |
| CI artifacts | GitHub Actions build artifacts on the repo | Testing an unreleased build your team pointed you to |

Downloaded by hand, the image is a compressed `.img.xz`. Every tool below reads `.img.xz` directly - you do not need to decompress it first.

!!! info "Every release has signatures and bills of materials"
    Each image build attaches an SPDX and CycloneDX software bill of materials (SBOM) to its GitHub Release. All AryaOS packages install from the [signed apt repository](https://snstac.github.io/packages). See [SBOM & supply chain](../operations/sbom.md).

## Write the image {#flash-the-card}

=== "AryaOS Imager"

    [AryaOS Imager v1.0.0](https://github.com/snstac/aryaos-imager/releases) is a single-purpose build of Raspberry Pi Imager for Windows and Linux. It downloads the selected AryaOS image.

    | Platform | Download |
    |---|---|
    | Windows | `AryaOS-Imager-Setup-*.exe` (installer) or `aryaos-imager.exe` (portable) |
    | Linux | `aryaos-imager` - an x86-64 binary |
    | macOS | **not built yet** - use Raspberry Pi Imager or balenaEtcher |

    1. Download and install [AryaOS Imager](https://github.com/snstac/aryaos-imager/releases/latest) (Windows and Linux).
    2. Insert the microSD card into your workstation.
    3. Open AryaOS Imager and choose **AryaOS (latest release)**. A **latest dev** build is also offered - that one bakes in lab access and is not for field use.
    4. Under storage, select the microSD card.
    5. Make sure that you selected the correct microSD card.
    6. Write the image.
    7. Wait until verification is complete.

    !!! warning "Windows shows a SmartScreen warning, and you cannot yet checksum the fix"
        The installer is not code-signed, so Windows displays *"Windows protected your PC"*. Click **More info > Run anyway**.

        Releases publish a `SHA256SUMS.txt`, but as of `v1.0.0` it covers **only the Linux binary**. The Windows installer, the portable `.exe` and the callback relay have no published checksum. So on Windows there is currently no way to verify the download. The "run anyway" step is a genuine trust decision. Prefer the Linux build where you have the choice, and re-check `SHA256SUMS.txt` on newer releases.

    The image itself is a separate matter and *is* verifiable. Every AryaOS release publishes an SBOM and an uncompressed-image SHA. The imager verifies what it wrote after writing it.

    There is no OS-customization step to skip: AryaOS configures itself on [first boot](first-boot.md), so the imager deliberately leaves those settings alone.

=== "Raspberry Pi Imager"

    [Raspberry Pi Imager](https://www.raspberrypi.com/software/) is the recommended tool. It runs on Windows, macOS, and Linux.

    1. Install Raspberry Pi Imager if you do not already have it.
    2. Insert the microSD card into your workstation.
    3. Open Raspberry Pi Imager.
    4. Under **Choose OS**, scroll to the bottom and select **Use custom**, then pick the downloaded AryaOS `.img.xz`.
    5. Under **Choose Storage**, select the microSD card.
    6. Make sure that you selected the correct microSD card.
    7. Click **Next**.
    8. Confirm the write operation.
    9. Wait until verification is complete.

    !!! warning "Skip the OS customization prompt"
        If Imager offers to apply hostname, Wi-Fi, or user settings, choose **No** / skip it. AryaOS personalizes its own hostname and hotspot on [first boot](first-boot.md). pre-seeding those settings can conflict.

=== "balenaEtcher"

    [balenaEtcher](https://etcher.balena.io/) also writes AryaOS cards on Windows, macOS, and Linux.

    1. Download and install [balenaEtcher](https://etcher.balena.io/).
    2. Insert the target microSD card.
    3. Open balenaEtcher.
    4. Select **Flash from file** and choose the AryaOS image.
    5. Select the target microSD card.
    6. Make sure that you selected the correct microSD card.
    7. Click **Flash**.

    ![balenaEtcher writing an AryaOS image](../install/balenaEther_screenshot.png){ width="720" }

    When the write finishes, balenaEtcher verifies the image automatically and then ejects the card.

## Boot the Pi

1. Eject the microSD card from your workstation.
2. Insert it into the powered-off Raspberry Pi.
3. Attach any radios, antennas, and GPS you plan to use (see [Hardware & requirements](hardware.md)).
4. Apply power.

!!! note "First boot"
    The device expands the filesystem. It sets its identity. It generates a web certificate. Startup time can vary.

See [First boot & first login](first-boot.md) for connection and login instructions.

## Next step

<div class="grid cards" markdown>

- :material-power: **First boot & first login** - Connect to the hotspot, log in, and secure the device. [First boot & first login](first-boot.md)

</div>
