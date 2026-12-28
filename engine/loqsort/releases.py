"""Explicit version lookup; never used by the local Health Check or scan."""

import http.client
import json
import re
import ssl

from .local_model import VERSION, installed_version
from .privacy import Problem

HOST = "api.github.com"
PATH = "/repos/ollama/ollama/releases/latest"
_MAX_RESPONSE = 2_000_000


def latest_stable():
    # Fixed official repository, no redirects, proxy, cookies, model identifiers,
    # document inputs or local version in the request. TLS verifies GitHub.
    conn = None
    try:
        conn = http.client.HTTPSConnection(HOST, timeout=15, context=ssl.create_default_context())
        conn.request(
            "GET",
            PATH,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "LoqSort-version-check",
            },
        )
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError()
        raw = response.read(_MAX_RESPONSE + 1)
        if len(raw) > _MAX_RESPONSE:
            raise ValueError()
        release = json.loads(raw)
        if (
            not isinstance(release, dict)
            or release.get("draft") is not False
            or release.get("prerelease") is not False
        ):
            raise ValueError()
        tag = release.get("tag_name")
        if not isinstance(tag, str) or not re.fullmatch(r"v?" + VERSION, tag):
            raise ValueError()
        version = tag.removeprefix("v")
        if "-" in version.split("+", 1)[0]:
            raise ValueError()
        return version
    except (OSError, ValueError, http.client.HTTPException):
        raise Problem(
            "The official latest stable Ollama release could not be checked. Try again later."
        ) from None
    finally:
        if conn is not None:
            conn.close()


def version_key(value):
    base, _, suffix = value.split("+", 1)[0].partition("-")
    return tuple(int(component) for component in base.split(".")), not bool(suffix)


def compare():
    installed = installed_version()
    latest = latest_stable()
    local, remote = version_key(installed), version_key(latest)
    relation = "update-available" if local < remote else "current" if local == remote else "ahead"
    return {"installed": installed, "latest": latest, "relation": relation}
