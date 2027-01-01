"""Calls to systems that other people run, such as DHIS2 and OpenMRS, with a login.

https only, unless the host is this computer, and redirects are never followed: either would show
the login to someone else. Addresses come from settings, never from a request.
"""

import base64
import http.client
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

log = logging.getLogger(__name__)
MOST = 1_000_000


@dataclass
class Reply:
    status: int
    headers: dict = field(default_factory=dict)  # names in lower case
    text: str = ""

    @property
    def ok(self):
        return 200 <= self.status < 300

    def json(self):
        try:
            return json.loads(self.text)
        except (ValueError, RecursionError):
            return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def problem_with(address):
    """ "invalid", "must_be_https", or None."""
    try:
        url = urllib.parse.urlsplit(address.strip())
        _ = url.port
    except ValueError:
        return "invalid"
    if not url.hostname or url.username or url.query or url.fragment:
        return "invalid"
    local = url.hostname in ("localhost", "127.0.0.1")
    return None if url.scheme == "https" or (local and url.scheme == "http") else "must_be_https"


def basic(user, password):
    return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()


def call(method, url, headers, body=None, timeout=20):
    """The reply, whatever its status, or None if there was none."""
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    request = urllib.request.Request(url, data, {"User-Agent": "chakudya-api", **headers},
                                     method=method)
    try:
        try:
            response = _opener.open(request, timeout=timeout)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            return Reply(response.status, {k.lower(): v for k, v in response.headers.items()},
                         response.read(MOST).decode("utf-8", "replace"))
    except (OSError, ValueError, http.client.HTTPException) as error:
        log.warning("no answer from %s: %s", urllib.parse.urlsplit(url).hostname,
                    type(error).__name__)
        return None
