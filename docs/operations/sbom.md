# SBOM & supply chain

Every AryaOS image build emits a **Software Bill of Materials (SBOM)**. This machine-readable
inventory lists the software installed in the image. Each GitHub Release includes SPDX and
CycloneDX files. This page explains their purpose, contents, and use.

## What an SBOM is

An SBOM is a complete, itemized list of the software components in a build:
every package, its version, and its license. Think of it as the ingredients
label for the OS image. When a new vulnerability is announced against some
library, an SBOM lets you answer *"is that library in our fielded units, and at
what version?"* in seconds instead of guessing.

!!! info "Why AryaOS ships one - the government context"
    AryaOS is funded by the Colorado Center of Excellence and the USDA Forest
    Service and is deployed on wildland fire and other public-safety missions.
    US federal guidance (Executive Order 14028 and the NTIA minimum elements)
    directs agencies to obtain SBOMs for the software they field. An SBOM is required in that
    context and provides a useful software inventory
    for every deployment.

## What each build produces

The SBOM covers the **full rootfs** of the loop-mounted image - Debian packages,
Python site-packages, and the Node-RED npm tree - generated with
[syft](https://github.com/anchore/syft) by `scripts/generate-sbom.sh`:

| File | Format | Notes |
| --- | --- | --- |
| `<image>.spdx.json` | SPDX 2.3 (JSON) | The interchange standard used by most SBOM tooling and government workflows. |
| `<image>.cdx.json` | CycloneDX (JSON) | The OWASP format, strong for vulnerability tooling. |

Both files are attached to the **GitHub Release** alongside the image they
describe, so an SBOM always matches a specific, downloadable build.

## Fetch an SBOM

Grab the SBOM files from the release page that matches your image.

=== "GitHub web"

    1. Open the [AryaOS releases](https://github.com/snstac/aryaos/releases).
    2. Pick the release matching your fielded image.
    3. Under **Assets**, download the `*.spdx.json` and/or `*.cdx.json` files.

=== "GitHub CLI"

    ```bash
    # List assets on a release, then download the SBOMs
    gh release view <tag> --repo snstac/aryaos
    gh release download <tag> --repo snstac/aryaos --pattern '*.spdx.json' --pattern '*.cdx.json'
    ```

!!! tip "Match the SBOM to the running build"
    The image version is in `/etc/aryaos-version` and the **Software updates** card.
    Fetch the SBOM for that release to examine the original image inventory.
    Package upgrades can change the installed inventory.
    Check installed versions on the device separately, for example with `dpkg-query`.

## Read an SBOM

The files are JSON, so any tool that speaks SPDX or CycloneDX works. A couple of
quick starts:

```bash
# Count and list packages in an SPDX file
jq '.packages | length' aryaos.spdx.json
jq -r '.packages[] | "\(.name) \(.versionInfo)"' aryaos.spdx.json | sort

# Scan the SBOM for known vulnerabilities with grype
grype sbom:aryaos.cdx.json
```

!!! note "Regenerate one yourself"
    If you built a custom image, produce matching SBOMs the same way CI does:

    ```bash
    sudo scripts/generate-sbom.sh path/to/aryaos.img.xz out/aryaos
    # writes out/aryaos.spdx.json and out/aryaos.cdx.json
    ```

    It loop-mounts the image read-only and runs syft over the rootfs. Set `SYFT_BIN` to point at a
    specific syft binary if it is not on `PATH`.

## The trust anchor

An image SBOM describes the packages detected in that image build. AryaOS uses
Debian, Raspberry Pi, and the **GPG-signed snstac apt repository** for packages.
Package signatures and repository trust are separate from SBOM completeness.
After an [update](updates.md), compare installed package versions with the image SBOM.

## Related

<div class="grid cards" markdown>

- :material-update: **Updates** - the signed repo in the update path. [Updates](updates.md)
- :material-shield-lock: **Security posture** - image verification and the broader trust story. [Security posture](../security.md)
- :material-briefcase-search: **Support bundles** - capture the installed-package state from a live unit. [Support bundles](support-bundles.md)

</div>
