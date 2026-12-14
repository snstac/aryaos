"""Display names for CoT URLs. Never use these names for routing."""

import re
from urllib.parse import urlsplit


_MESH_URL = re.compile(r"(udp\+wo|udp\+ro|udp)://239\.2\.3\.1:6969/?", re.IGNORECASE | re.ASCII)
_MESH_LABELS = {
    "udp+wo": "ATAK Mesh SA (1-way)",
    "udp+ro": "ATAK Mesh SA (receive-only)",
    "udp": "ATAK Mesh SA (2-way)",
}


def target_label(url, *, mesh_only=False):
    """Return a display label, or an empty string if the URL stands alone."""
    mesh = _MESH_URL.fullmatch(url)
    if mesh:
        return _MESH_LABELS[mesh[1].lower()]
    if mesh_only:
        return ""
    try:
        parts = urlsplit(url)
        if parts.scheme in {"tls", "tcp"} and parts.hostname:
            # Check the port, if given, before labeling a malformed URI.
            if parts.port == 0:
                return ""
            return f"TAK Server ({parts.hostname})"
    except ValueError:
        pass
    return ""
