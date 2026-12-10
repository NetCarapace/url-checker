"""Tests for the deep URL validator (URLValidator / validate_url)."""

# scheme, host, port, normalization, flags

import json

import pytest

from tests.validations.helpers import FancyHosts, assert_accepted, assert_rejected, run
from url_checker.main.enums import ValidationResult as VALIDATION_RESULT
from url_checker.main.enums import ValidityStatus
from url_checker.main.validators import validate_url


# ------------------------------------------------------------ scheme policy
@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "FILE:///etc/passwd",
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "gopher://example.com/",
        "vbscript:msgbox(1)",
    ],
)
def test_rejects_unsupported_schemes(url):
    assert_rejected(url, VALIDATION_RESULT.INVALID_SCHEME)


@pytest.mark.parametrize(
    "url", ["example.com", "//example.com", "/just/a/path", "?q=1"]
)
def test_rejects_missing_scheme(url):
    assert_rejected(url, VALIDATION_RESULT.MISSING_SCHEME)


def test_mailto_has_no_host():
    # mailto is in valid_schemes but has no hostname
    assert_rejected("mailto:a@b.c", VALIDATION_RESULT.MISSING_DOMAIN)


def test_localhost_is_not_a_real_scheme():
    # 'localhost' appears in valid_schemes (policy smell); the host 'x' fails anyway
    assert_rejected("localhost://x")


# ------------------------------------------------------------- missing host
@pytest.mark.parametrize(
    "url", ["https://:80", "https://user@", "https://", "http:///path"]
)
def test_rejects_missing_hostname(url):
    assert_rejected(url, VALIDATION_RESULT.MISSING_DOMAIN)


# ------------------------------------------------------ ports / credentials
@pytest.mark.parametrize(
    "url",
    [
        "http://a.com:0",
        "http://a.com:99999",
        "https://example.com:99999/",
        "http://a.com:abc",
        "http://a.com:-1",
    ],
)
def test_rejects_bad_ports(url):
    assert_rejected(url, VALIDATION_RESULT.INVALID_FORMAT)


@pytest.mark.parametrize(
    "url",
    [
        "https://u:p@example.com",
        "http://user@example.com",
        "https://example.com@evil.com",
        "ftp://user:secret@example.com/file",
        "ftp://anonymous@example.com/file",
        "ftp://ftp:you%40example.com@ftp.scene.org/",
        "ftp://@example.com/file",
        "ftp://user:@example.com/file",
        "ftps://user:secret@example.com/file",
        "smb://user:secret@example.com/share",
        "ssh://git:token@example.com",
    ],
)
def test_rejects_credentials_in_urls(url):
    # every scheme except ssh; ssh accepts a user name but never a password
    assert_rejected(url, VALIDATION_RESULT.INVALID_FORMAT)


@pytest.mark.parametrize(
    "url,normalized",
    [
        ("ftp://example.com/file", "ftp://example.com/file"),
        (
            "ftp://ftp.scene.org/",
            "ftp://ftp.scene.org/",
        ),  # anonymous access is implicit
    ],
)
def test_accepts_plain_ftp_urls(url, normalized):
    assert_accepted(url, normalized)


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/file",
        "ftp://ftp.scene.org/",
        "ssh://git@example.com",
    ],
)
def test_non_http_urls_are_valid_non_http(url):
    # Job2/Job3 only run for http(s); everything else stops at Job1
    r = assert_accepted(url)
    assert r.validity_status == ValidityStatus.VALID_NON_HTTP.value


def test_ssh_user_is_accepted_and_flagged():
    r = assert_accepted("ssh://git@example.com")
    assert "Contains credentials in URL" in r.details["security_flags"]


def test_ssh_user_is_not_kept_in_normalized_url():
    r = assert_accepted("ssh://git@example.com")
    assert "@" not in r.normalized_url


# ------------------------------------------------ whitespace / control chars
@pytest.mark.parametrize(
    "url",
    [
        "http://a.com/a b",
        "http://a.com/a\tb",
        "http://a.com/a\nb",
        "http://a.com/a\rb",
        "http://a.com/a\x00b",
        "http://a.com/a\x0bb",
        "http://a.com/a\x0cb",
        "http://a.com/a\x7fb",
        "http://a.com/a\u00a0b",
        "http://a.com/a\u202eb",
        "http://a\u200b.com",
        "http://a.com/\u2028x",
    ],
    ids=repr,
)
def test_rejects_whitespace_and_control_characters(url):
    assert_rejected(url, VALIDATION_RESULT.INVALID_FORMAT)


def test_validator_strips_outer_whitespace():
    # documents current behaviour: __init__ strips; the schema rejects instead
    assert run("  http://a.com  ").is_valid is True


# ----------------------------------------------------------- malformed URLs
@pytest.mark.parametrize("url", ["http://[::1", "http://::1]/", "http://[::1]:abc/"])
def test_rejects_malformed_ipv6(url):
    assert_rejected(url, VALIDATION_RESULT.INVALID_FORMAT)


@pytest.mark.xfail(
    reason="not implemented yet: reject '%' (IPv6 scope id) in host", strict=False
)
def test_rejects_ipv6_scope_id():
    assert_rejected("http://[fe80::1%25eth0]/")


# ------------------------------------------------------- domain name rules
@pytest.mark.parametrize(
    "url",
    [
        "http://a..com",  # empty label
        "https://../",  # only empty labels
        "https://a..b/",
        "http://./",  # DNS root, zero labels
        "http://-a.com",  # leading hyphen
        "http://a-.com",  # trailing hyphen
        "http://a_b.com",  # underscore (strict mode)
        "https://_.restena.lu/",
        "https://-.restena.lu/",
        "https://%2f.restena.lu/",  # percent-encoded slash in host
        "http://example.123",  # numeric TLD
        "http://" + "a" * 64 + ".com",  # label > 63
        "http://" + ".".join(["a" * 50] * 6),  # domain > 253
        "http://" + "ü" * 64 + ".com",  # IDN label too long
        "http://exa!mple.com",
    ],
)
def test_rejects_invalid_domain_names(url):
    assert_rejected(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://2130706433/",  # decimal IPv4 bypass
        "http://0x7f.0.0.1/",  # hex IPv4 bypass
        "https://0x7f.0x1/",
        "http://127.1/",  # shortened IPv4
        "http://017700000001/",  # octal IPv4
    ],
)
def test_rejects_numeric_host_bypasses(url):
    assert_rejected(url)


@pytest.mark.parametrize(
    "url", ["http://localhost/", "http://localhost:8080/", "http://intranet/"]
)
def test_rejects_single_label_hosts_current_policy(url):
    # Open policy question: flip these if single-label hosts become valid.
    assert_rejected(url)


# --------------------------------------------------------------- valid cases
@pytest.mark.parametrize(
    "url,normalized",
    [
        ("https://example.com", "https://example.com/"),
        ("HTTP://Example.COM", "http://example.com/"),
        ("http://example.com:80/", "http://example.com/"),
        ("https://example.com:443/x", "https://example.com/x"),
        (
            "HTTP://Example.COM:443",
            "http://example.com:443/",
        ),  # 443 is not http's default
        ("http://example.com./", "http://example.com/"),  # trailing root dot
        ("http://a.com/p?q=1#frag", "http://a.com/p?q=1"),  # fragment dropped
        ("http://[::1]:80/", "http://[::1]/"),
        ("http://münchen.de", "http://xn--mnchen-3ya.de/"),
        ("ftp://example.com/file", "ftp://example.com/file"),
    ],
)
def test_valid_urls_and_normalization(url, normalized):
    r = run(url)
    assert r.is_valid is True, r.error_message
    assert r.validation_result == VALIDATION_RESULT.VALID.value
    assert r.normalized_url == normalized
    json.dumps(r.details)


def test_works_without_settings():
    assert validate_url("https://example.com", None).is_valid is True


def test_fancy_hosts_are_strict_by_default_and_opt_in():
    assert run("https://_.restena.lu/").is_valid is False
    assert run("https://_.restena.lu/", FancyHosts()).is_valid is True


# ----------------------------------------------------------- flags, not errors
@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        pytest.param(
            "https://[::1]/",
            marks=pytest.mark.xfail(
                reason="IPv6 literal handling in security checks is a suspected defect",
                strict=False,
            ),
        ),
    ],
)
def test_ip_host_is_flagged(url):
    r = run(url)
    assert r.is_valid is True
    assert "Uses IP address instead of domain" in r.details["security_flags"]
    assert r.details["is_ip_address"] is True


def test_unusual_port_is_flagged():
    r = run("http://example.com:8081/")
    assert r.is_valid is True
    assert "Unusual port: 8081" in r.details["security_flags"]


def test_excessively_long_url_is_flagged():
    r = run("http://example.com/" + "a" * 2000)
    assert r.is_valid is True
    assert "URL is excessively long" in r.details["security_flags"]


def test_suspicious_host_pattern_is_flagged():
    r = run("http://a---b.com/")
    assert r.is_valid is True
    assert "Suspicious host pattern" in r.details["security_flags"]


def test_credentials_flagged_for_non_http_scheme():
    r = run("ssh://git@example.com")
    assert r.is_valid is True
    assert "Contains credentials in URL" in r.details["security_flags"]


def test_at_sign_in_query_is_not_flagged():
    r = run("http://example.com/?mail=a@b.c")
    assert r.is_valid is True
    assert r.details["security_flags"] == []
