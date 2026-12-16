"""The client's IP address, for rate limits and the audit log.

Behind the reverse proxy, uvicorn's proxy-headers middleware replaces the peer
address with the one in ``X-Forwarded-For``, but only when the peer is listed
in ``TRUSTED_PROXY_IPS`` (see ``app/server.py``). So ``request.client`` is
already the right address: this module never reads ``X-Forwarded-For`` itself,
which would let any client forge its IP.
"""

import ipaddress

from starlette.requests import HTTPConnection


def get_client_ip(request: HTTPConnection) -> str | None:
    """The client's IP in canonical form, or None if unknown or not an IP."""
    host = request.client.host if request.client else None
    if host is None:
        return None
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:  # e.g. "testclient"
        return None
