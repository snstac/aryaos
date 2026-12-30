"""Bundle Mermaid for the device manual without changing the public site."""

import gzip
from pathlib import Path

from mkdocs.structure.files import File
from mkdocs.utils import get_relative_url

VENDOR = Path(__file__).parent / "vendor" / "mermaid"
SCRIPT = "assets/mermaid/mermaid.min.js"


def on_files(files, *, config):
    script = gzip.decompress((VENDOR / "mermaid.min.js.gz").read_bytes())
    files.append(File.generated(config, SCRIPT, content=script))
    files.append(
        File.generated(
            config,
            "assets/mermaid/LICENSE.txt",
            content=(VENDOR / "LICENSE").read_bytes(),
        )
    )


def on_page_content(html, *, page, **kwargs):
    # Material loads Mermaid from unpkg if the global is missing. Load it
    # synchronously before Material's bundle, not afterwards via extra_javascript.
    if '<pre class="mermaid">' in html:
        src = get_relative_url(SCRIPT, page.url)
        return f'{html}\n<script src="{src}"></script>'
    return html
