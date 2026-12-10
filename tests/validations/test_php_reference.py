# run, assert_rejected, FancyHosts, EICAR
# API CONTRACT PHP_CASES only
"""Cross-check against the PHP reference implementation (Job1 only).

Each PHP verdict maps to the validator (Job1) outcome:
  Invalid                       -> must be rejected here
  Safe / Unsafe / Unreachable   -> must be *valid* here; reachability and
                                   security are decided by Job2/Job3 and need
                                   an integration test with network access.
"""

import json

import pytest

from tests.validations.helpers import EICAR_Q, run


def case(label, valid, url, normalized=None, marks=()):
    return pytest.param(valid, url, normalized, id=label, marks=marks)


PHP_CASES = [
    case(
        "Simple page (Safe)", True, "https://ip4.restena.lu/", "https://ip4.restena.lu/"
    ),
    case("Root zone apex", False, "http://./"),
    case(
        "Absolute host (Safe)",
        True,
        "https://ip4.restena.lu./",
        "https://ip4.restena.lu/",
    ),
    case(
        "Authentication (Safe)",
        True,
        "https://u:p@ip4.restena.lu/",
        "https://ip4.restena.lu/",
        marks=pytest.mark.xfail(
            reason="validator rejects credentials in http(s) URLs; PHP accepts them",
            strict=False,
        ),
    ),
    case("Fancy host _", False, "https://_.restena.lu/"),
    case("Fancy host -", False, "https://-.restena.lu/"),
    case("EICAR-attr", False, "data:text/plain," + EICAR_Q),
    case("Fancy host /", False, "https://%2f.restena.lu/"),
    case(
        "Fancy host 0 (Unreachable)",
        True,
        "https://0.restena.lu/",
        "https://0.restena.lu/",
    ),
    case(
        "IPv4 address (Unreachable)", True, "https://127.0.0.1/", "https://127.0.0.1/"
    ),
    case("IPv6 address (Unreachable)", True, "https://[::1]/", "https://[::1]/"),
    case(
        "EICAR-data (Unsafe)",
        True,
        "https://ip4.restena.lu/?data=" + EICAR_Q,
        "https://ip4.restena.lu/?data=" + EICAR_Q,
    ),
    case(
        "E-Set EICAR (Unsafe)",
        True,
        "https://secure.eicar.org/eicar.com.txt",
        "https://secure.eicar.org/eicar.com.txt",
    ),
    case("Empty label ..", False, "https://../"),
    case("Empty label a..b", False, "https://a..b/"),
    case("IPv4 short", False, "https://127.1/"),
    case("IPv4 hex", False, "https://0x7f.0x1/"),
    case("IPv4 decimal", False, "https://2130706433/"),
    case("Bad port", False, "https://example.com:99999/"),
    case("file scheme", False, "file:///etc/passwd"),
    case("javascript scheme", False, "javascript:alert(1)"),
]


@pytest.mark.parametrize("valid,url,normalized", PHP_CASES)
def test_php_reference_cases_job1(valid, url, normalized):
    r = run(url)
    json.dumps(r.details)
    assert r.is_valid is valid, r.error_message
    assert r.normalized_url == (normalized if valid else None)
