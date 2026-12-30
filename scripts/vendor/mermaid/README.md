# Mermaid for the device manual

The device build uses [Mermaid 11.17.2](https://registry.npmjs.org/mermaid/-/mermaid-11.17.2.tgz)
from npm. The [MIT license](LICENSE) permits redistribution with the copyright
and permission notices. The standalone script retains its bundled notices.

The archive contains `package/dist/mermaid.min.js` (3,572,661 bytes).
Git stores a gzip copy (975,694 bytes). The MkDocs hook expands the script
and ships the license beside it. Neither the build nor the device needs npm.

Script SHA-256: `581ed7d74bd9048d0e3a91363927d72ef22942d7722546b27f7cc29e35390eb8`

## Reproduce the files

Run these commands from this directory on a connected host:

```sh
npm pack --ignore-scripts mermaid@11.17.2
tar -xOf mermaid-11.17.2.tgz package/dist/mermaid.min.js | gzip -n -9 > mermaid.min.js.gz
tar -xOf mermaid-11.17.2.tgz package/LICENSE > LICENSE
gzip -dc mermaid.min.js.gz | sha256sum
```

For an upgrade, check the license and size again. Update the digest in
`tests/test_device_docs.py`.

## Verify the device manual

From the repository root, install the test dependencies on a connected host:

```sh
python -m pip install -r docs/requirements.txt -r scripts/docs-screenshots/requirements.txt pytest pytest-socket
python -m playwright install --only-shell chromium
```

Run the strict build and browser checks offline:

```sh
python -m pytest --disable-socket --allow-unix-socket -q tests/test_device_docs.py
```
