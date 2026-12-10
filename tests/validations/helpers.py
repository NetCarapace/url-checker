"""Shared helpers for the URL validation tests."""

import json
from urllib.parse import quote_plus

from url_checker.main.validators import URLValidator

# Built in two pieces so antivirus doesn't quarantine this file.
EICAR = r"X5O!P%@AP[4\PZX54(P^)7CC)7}$" + "EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
EICAR_Q = quote_plus(EICAR)  # same as PHP urlencode()


class FancyHosts:
    """Settings stub enabling the non-strict hostname pattern."""

    allow_fancy_hosts = True


def run(url, settings_obj=None):
    return URLValidator(url, settings_obj).validate()


def assert_rejected(url, expected=None):
    r = run(url)
    assert r.is_valid is False, f"{url!r} should be rejected"
    assert r.normalized_url is None
    assert r.error_message
    json.dumps(r.details)  # no Enum or other non-serializable leaks
    if expected is not None:
        assert r.validation_result == expected.value
    return r


def assert_accepted(url, normalized=None):
    r = run(url)
    assert r.is_valid is True, f"{url!r} should be accepted: {r.error_message}"
    json.dumps(r.details)
    if normalized is not None:
        assert r.normalized_url == normalized
    return r
