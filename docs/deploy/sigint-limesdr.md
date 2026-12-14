# LimeSDR Mini support status

The stock AryaOS Air image does not support the LimeSDR Mini. The stock build no longer installs these components:

- LimeSuite tools (`limesuite`).
- The LimeSDR driver for SoapySDR (`soapysdr-module-lms7`).
- SoapyRemote (`soapysdr-module-remote`), its `aryaos-soapyremote.service` unit, and its firewall service definition.
- The spectrum survey tool (`aryaos-spectrum-survey`).
- The FM demodulation tool (`aryaos-sdr-fm`).

See [Radios & SDRs](../config/radios-sdr.md) for supported stock receivers. SoapySDR tools on the stock image do not include the LimeSDR driver.

## New installations

AryaOS does not provide a supported LimeSDR installation path. New installations require a separate build or provisioning recipe. No such recipe is available in this repository. The `scripts/readsb-use-lime.sh` source script configures `readsb`. It does not install the LimeSDR driver or tools.

## Existing installations

Do not reflash a working LimeSDR device with the stock Air image if you need to keep LimeSDR support. The stock image does not restore the missing components.

An in-place package update is different from a reflash. Package cleanup can remove dependencies that the package manager no longer considers necessary. An overlay update can also remove files that the old package supplied. Do not assume that an update will preserve the LimeSDR setup.

Before an update or reflash, record the installed packages and configuration. Keep a tested recovery image or spare boot medium. Verify the update and recovery on separate hardware or media before you change the working installation.
