"""Build the device manual and render its diagrams without a network."""

import hashlib
import re
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from mkdocs.commands.build import build
from mkdocs.config import load_config
from mkdocs.structure.files import get_files
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://device.test/docs/"
SHA256 = "581ed7d74bd9048d0e3a91363927d72ef22942d7722546b27f7cc29e35390eb8"


@pytest.fixture(scope="module")
def manual(tmp_path_factory):
    site = tmp_path_factory.mktemp("manual")
    config = load_config(
        config_file=str(ROOT / "mkdocs.device.yml"), site_dir=str(site), strict=True
    )
    build(config)
    return site, config


def test_local_mermaid_only(manual):
    site, _ = manual
    assets = site / "assets/mermaid"
    assert (
        hashlib.sha256((assets / "mermaid.min.js").read_bytes()).hexdigest() == SHA256
    )
    assert (assets / "LICENSE.txt").read_bytes() == (
        ROOT / "scripts/vendor/mermaid/LICENSE"
    ).read_bytes()

    remote_script = re.compile(
        r"""<script\b[^>]*\bsrc\s*=\s*["']?\s*(?:https?:)?//""", re.IGNORECASE
    )
    remote_mermaid = re.compile(r"""(?:https?:)?//[^\s"'<>]*mermaid""", re.IGNORECASE)
    for path in site.rglob("*.html"):
        html = path.read_text(encoding="utf-8")
        assert not remote_script.search(html), path
        assert not remote_mermaid.search(html), path


def test_diagrams_render_offline(manual):
    site, config = manual
    diagrams = {}
    for page in get_files(config).documentation_pages():
        count = page.content_string.count("```mermaid")
        if count:
            diagrams[page.url] = count
    assert "config/site-config/" in diagrams  # Original offline failure.

    # Material can inject a CDN script at runtime even if the HTML looks clean.
    # Serve only built files under the device's /docs/ prefix, without a server.
    unexpected = []

    def serve(route):
        url = route.request.url
        if url.startswith(BASE):
            path = site / urlsplit(url).path.removeprefix("/docs/")
            if path.is_dir():
                path /= "index.html"
            if path.resolve().is_relative_to(site) and path.is_file():
                route.fulfill(path=path)
                return
        unexpected.append(url)
        route.abort()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(offline=True, service_workers="block")
        context.route("**/*", serve)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        for url, count in diagrams.items():
            page.goto(BASE + url)
            assert not unexpected, (url, unexpected)
            assert not errors, (url, errors)
            # Material replaces each source block only after mermaid.render resolves.
            rendered = page.locator("div.mermaid")
            expect(rendered, url).to_have_count(count)
            for diagram in rendered.all():
                expect(diagram, url).to_be_visible()
            expect(page.locator("pre.mermaid"), url).to_have_count(0)
            assert not errors, (url, errors)
        browser.close()
    assert not unexpected
