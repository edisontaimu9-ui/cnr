"""The client itself. The routes are in routes.py, which generate.py writes."""

import json
import re
import urllib.error
import urllib.parse
import urllib.request

from .routes import GROUPS

DEFAULT_BASE_URL = "https://api.chakudya.xyz"
__version__ = "2.0.0"


class ChakudyaApiError(Exception):
    """Any answer that is not a success. `status` is 0 when there was no answer at all."""

    def __init__(self, message, status=0, body=None, retry_after=None, request_id=None):
        super().__init__(message)
        self.message, self.status, self.body = message, status, body
        self.retry_after = retry_after  # seconds to wait after a 429
        self.request_id = request_id  # quote this when you report a problem

    def __str__(self):
        return f"ChakudyaApiError({self.status}): {self.message}"


def _written(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    return ",".join(map(str, value)) if isinstance(value, (list, tuple)) else value


def _decoded(content_type, text):
    if "json" in content_type or re.match(r"\s*[\[{]", text):
        try:
            return json.loads(text)
        except ValueError:
            pass
    return None


class ChakudyaClient:
    """The registry, with a group of methods for each kind of route.

        cnr = ChakudyaClient(api_key="YOUR_API_KEY")
        cnr.foods.search(q="maize")
        cnr.growth.assess(sex="girls", age_months=12, weight_kg=9)
        cnr.meals.analyze({"meal_type": "lunch", "ingredients": [...]})

    The path's parameters come first: cnr.foods.get(9). GET and DELETE take the query as named
    arguments; the others take the JSON body, and named arguments are still the query. Each gives the
    answer's `data`, or its text for a CSV file, and raises ChakudyaApiError otherwise.
    """

    def __init__(self, base_url=DEFAULT_BASE_URL, api_key=None, timeout=20):
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        for name, group in GROUPS.items():
            setattr(self, name, group(self))
        self.pediatric = self.paediatric  # the API takes both spellings

    def request(self, method, path, params=None, body=None):
        """One request to any route."""
        query = {k: _written(v) for k, v in (params or {}).items() if v is not None and v != ""}
        url = self.base_url + path + ("?" + urllib.parse.urlencode(query) if query else "")
        # Some hosts turn away the name that urllib gives itself
        headers = {"Accept": "application/json", "User-Agent": f"chakudya-python/{__version__}"}
        sent = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            sent = json.dumps(body).encode()
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        asked = urllib.request.Request(url, data=sent, headers=headers, method=method)
        try:
            try:
                answer = urllib.request.urlopen(asked, timeout=self.timeout)
            except urllib.error.HTTPError as error:
                answer = error
            with answer:
                status, heads = answer.status if hasattr(answer, "status") else answer.code, answer.headers
                text = answer.read().decode("utf-8", errors="replace")
        except OSError as error:  # URLError and time-outs are both of these
            reason = getattr(error, "reason", error)
            raise ChakudyaApiError(f"Request timed out after {self.timeout}s" if isinstance(
                reason, TimeoutError) or "timed out" in str(reason) else
                f"Network error: {reason}") from None

        said = _decoded(heads.get("Content-Type", ""), text)
        whole = said if isinstance(said, dict) else {}
        if not 200 <= status < 300 or whole.get("status") == "error":
            issue = (whole.get("issue") or [{}])[0]
            wait = heads.get("Retry-After") or ""
            raise ChakudyaApiError(
                str(whole.get("message") or whole.get("error") or issue.get("diagnostics")
                    or f"Request failed ({status})"),
                status, text if said is None else said, int(wait) if wait.isdigit() else None,
                heads.get("X-Request-Id"))
        return text if said is None else whole.get("data", said)

    def get(self, path, **params):
        return self.request("GET", path, params)

    def post(self, path, body=None, **params):
        return self.request("POST", path, params, body)

    def put(self, path, body=None, **params):
        return self.request("PUT", path, params, body)

    def patch(self, path, body=None, **params):
        return self.request("PATCH", path, params, body)

    def delete(self, path, **params):
        return self.request("DELETE", path, params)

    def root(self):
        """What the API is and where its routes are. Needs no key."""
        return self.request("GET", "/")
