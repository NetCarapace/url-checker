"""Tests for the Marshmallow request schemas.

Layering: the schemas check payload hygiene; scheme/host policy belongs to
the deep validator (see test_validator.py).
"""

# URLValidationSchema, AnalysisQuerySchema

import pytest
from marshmallow import ValidationError

from tests.validations.helpers import assert_rejected
from url_checker.main.enums import ValidationResult as VALIDATION_RESULT
from url_checker.main.schema import AnalysisQuerySchema, URLValidationSchema
from url_checker.settings.settings import settings

MAX_LEN = settings.url["max_length"]


# --------------------------------------------------------- URLValidationSchema
@pytest.mark.parametrize(
    "payload",
    [
        {},  # required
        {"url": None},  # null
        {"url": 123},  # wrong type
        {"url": ["http://a.com"]},
        {"url": ""},  # empty
        {"url": "x" * (MAX_LEN + 1)},  # too long
        {"url": " http://a.com"},  # leading space
        {"url": "http://a.com "},  # trailing space
        {"url": "http://a.com/a b"},
        {"url": "http://a.com/\x00"},
        {"url": "http://a.com/\u00a0"},
        {"url": "http://a.com/\u202e"},
        {"url": "http://a.com", "extra": 1},  # unknown field
    ],
    ids=repr,
)
def test_schema_rejects_bad_payloads(payload):
    with pytest.raises(ValidationError):
        URLValidationSchema().load(payload)


@pytest.mark.parametrize("payload", [None, [], "http://a.com", 42], ids=repr)
def test_schema_rejects_non_object_bodies(payload):
    with pytest.raises(ValidationError):
        URLValidationSchema().load(payload)


def test_schema_does_not_decide_scheme_policy():
    assert URLValidationSchema().load({"url": "file:///etc/passwd"}) == {
        "url": "file:///etc/passwd"
    }
    assert_rejected("file:///etc/passwd", VALIDATION_RESULT.INVALID_SCHEME)


def test_schema_accepts_valid_payload():
    assert URLValidationSchema().load({"url": "https://example.com"}) == {
        "url": "https://example.com"
    }


# ------------------------------------------------------ AnalysisQuerySchema
@pytest.mark.parametrize(
    "payload",
    [
        {"limit": 0},
        {"limit": 101},
        {"limit": 100000},
        {"limit": -1},
        {"limit": "abc"},
        {"offset": -1},
        {"offset": "x"},
        {"status": "foo"},
        {"status": ""},
        {"status": "PENDING"},
    ],
    ids=repr,
)
def test_query_schema_rejects_bad_values(payload):
    # regression: marshmallow 4 ignores validators that return False
    with pytest.raises(ValidationError):
        AnalysisQuerySchema().load(payload)


def test_query_schema_defaults_and_valid_values():
    assert AnalysisQuerySchema().load({}) == {"limit": 20, "offset": 0}
    ok = AnalysisQuerySchema().load({"status": "failed", "limit": 100, "offset": 5})
    assert ok == {"status": "failed", "limit": 100, "offset": 5}
