"""
Marshmallow schemas for request validation.
Used for API endpoint input validation (payload hygiene only).
Policy checks (schemes, domain rules) live in url_checker.main.validators.
"""

from marshmallow import Schema, ValidationError, fields, post_load, validate, validates

from url_checker.main.url_rules import find_forbidden_char
from url_checker.settings.settings import settings


class URLValidationSchema(Schema):
    """
    Schema for validating URL input in API requests.

    This validates the basic structure and format, but doesn't
    perform deep validation (that's done by the ValidationJob):
    Cheap first-pass checks on the URL payload (type, length, characters).
    """

    url = fields.Str(
        required=True,
        # min=1 controls the empty string otherwise it passes by defautl with Marshmallow
        validate=validate.Length(min=1, max=settings.url["max_length"]),
        error_messages={
            "required": "URL is required",
            "null": "URL cannot be null",
            "invalid": "URL must be a string",
        },
    )

    @validates("url")
    # Kepp **kwargs for Marshmallow 4.x
    def validate_payload(self, value, **kwargs):
        bad = find_forbidden_char(value)
        if bad:
            raise ValidationError(f"URL contains forbidden character U+{ord(bad):04X}")

    @post_load
    def normalize_url(self, data, **kwargs):
        return data  # nothing to normalize yet; see below


class AnalysisQuerySchema(Schema):
    """Schema for querying analysis results"""

    status = fields.Str(validate=validate.OneOf(["pending", "completed", "failed"]))
    limit = fields.Int(validate=validate.Range(min=1, max=100), load_default=20)
    offset = fields.Int(validate=validate.Range(min=0), load_default=0)
