# validators.py
"""
URL validation module.
Contains validators for deep URL inspection (Job1: URL Validation).
"""

import ipaddress
import logging
import re
from dataclasses import dataclass
from typing import Dict, Optional
from urllib.parse import ParseResult, urlparse, urlunparse

from url_checker.main.enums import URLScheme, ValidationResult, ValidityStatus
from url_checker.main.url_rules import find_forbidden_char

logger = logging.getLogger(__name__)


@dataclass
class URLValidationResult:
    """Result of URL validation"""

    is_valid: bool
    validation_result: str
    details: Dict[str, any]
    validity_status: str | None = None
    error_message: Optional[str] = None
    normalized_url: str | None = None


class URLValidator:
    """
    Deep URL validator for Job1 (URL Validation).

    Performs comprehensive validation including:
    - Format validation
    - Scheme validation
    - Domain validation
    - IP address detection
    - Security checks
    """

    # Domain name regex (RFC 1035)
    LABEL_RE_STRICT = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?")
    LABEL_RE_LOOSE = re.compile(r"[a-z0-9_\-](?:[a-z0-9_\--]*[a-z0-9_\-])?")
    TLD_RE = re.compile(r"[a-z][a-z0-9-]*")  # must start with a letter

    # Maximum domain length
    MAX_DOMAIN_LENGTH = 253
    MAX_LABEL_LENGTH = 63

    # Suspicious patterns
    SUSPICIOUS_PATTERNS = re.compile(r"\.{2,}|-{3,}")

    def __init__(self, url: str, settings=None):
        """
        Initialize validator with URL.

        Args:
            url: URL string to validate
            settings: Optional settings object (for custom rules)
        """
        self.url = url.strip()
        self.settings = settings
        self.parsed: Optional[ParseResult] = None
        self._port: Optional[int] = None

        allow_fancy_hosts = getattr(settings, "allow_fancy_hosts", False)
        self._label_re = (
            self.LABEL_RE_LOOSE if allow_fancy_hosts else self.LABEL_RE_STRICT
        )

    @staticmethod
    def _fail(result, error):
        return {"is_valid": False, "result": result, "error": error}

    def _invalid(self, result, error, details=None):
        return URLValidationResult(
            is_valid=False,
            validation_result=result.value,
            validity_status=ValidityStatus.INVALID.value,
            error_message=error,
            details={"error": error, **(details or {})},
        )

    # Private methods
    def _parse_url(self) -> Dict:
        """Parse URL and check basic structure"""

        bad = find_forbidden_char(self.url)  # shared Unicode helper
        if bad:
            return self._fail(
                ValidationResult.INVALID_FORMAT,
                f"URL contains forbidden character U+{ord(bad):04X}",
            )

        try:
            parsed = urlparse(self.url)
            port = parsed.port  # may raise ValueError
        except ValueError as e:
            logger.debug("URL parse failure for %r: %s", self.url[:200], e)
            return self._fail(
                ValidationResult.INVALID_FORMAT, "Malformed URL (bad port or host)"
            )

        scheme = parsed.scheme.lower()

        if not scheme:
            return self._fail(
                ValidationResult.MISSING_SCHEME, ValidationResult.MISSING_SCHEME.label
            )

        # Scheme before domain: file:///x, data:, javascript: have no netloc
        if scheme not in URLScheme.valid_schemes():
            return self._fail(
                ValidationResult.INVALID_SCHEME,
                f"{ValidationResult.INVALID_SCHEME.label}: {scheme[:20]!r} is not supported",
            )

        # hostname (not netloc) so https://:80 and https://user@ count as missing
        if not parsed.hostname:
            return self._fail(
                ValidationResult.MISSING_DOMAIN, ValidationResult.MISSING_DOMAIN.label
            )

        if parsed.username is not None or parsed.password is not None:
            # anonymous@ is also rejected in the case of ftp: we will not test against a username allow list !
            # only ssh may carry a user name, and never a password
            if scheme != "ssh" or parsed.password is not None:
                return self._fail(
                    ValidationResult.INVALID_FORMAT,
                    "Credentials in URL are not allowed",
                )

        # .port raises ValueError for out-of-range or non-numeric ports;
        # read it once here, then reuse self._port everywhere else
        if port == 0:
            return self._fail(ValidationResult.INVALID_FORMAT, "Port 0 is not valid")
        self._port = parsed.port

        return {
            "is_valid": True,
            "parsed": parsed,
        }

    def _normalize(self, host: str) -> str:
        p = self.parsed
        if ":" in host:
            host = f"[{host}]"
        default = {"http": 80, "https": 443}.get(p.scheme)
        netloc = host if self._port in (None, default) else f"{host}:{self._port}"

        return urlunparse((p.scheme, netloc, p.path or "/", p.params, p.query, ""))

    def _validate_scheme(self) -> Dict:
        """Validate URL scheme"""
        scheme = self.parsed.scheme.lower()

        if scheme not in URLScheme.valid_schemes():
            return {
                "is_valid": False,
                "error": f"Unsupported scheme: {scheme}",
                "allowed_schemes": URLScheme.valid_schemes(),
            }

        return {
            "is_valid": True,
            "scheme": scheme,
            "is_http": URLScheme.is_http_scheme(scheme),
            "is_secure": scheme in URLScheme.secure_schemes(),
        }

    def _validate_domain(self) -> Dict:
        """Validate domain name or IP address"""
        # hostname: no userinfo, no port, no IPv6 brackets, lowercased
        domain = self.parsed.hostname or ""
        if not domain:
            return {
                "is_valid": False,
                "error": "Domain is empty",
            }

        # Check if it's an IP address
        ip_result = self._check_ip_address(domain)
        if ip_result["is_ip"]:
            return {
                "is_valid": True,
                "is_ip_address": True,
                "ip_version": ip_result["version"],
                "domain": domain,
                **{
                    k: v
                    for k, v in ip_result.items()
                    if k.startswith("is_") and k != "is_ip"
                },
            }

        # Validate as domain name
        domain_result = self._validate_domain_name(domain)
        return domain_result

    def _check_ip_address(self, domain: str) -> Dict:
        """Check if domain is an IP address"""
        try:
            ip = ipaddress.ip_address(domain)
        except ValueError:
            return {"is_ip": False}

        version = ip.version
        if version == 6 and ip.ipv4_mapped:
            ip = ip.ipv4_mapped  # judge the embedded IPv4
        return {
            "is_ip": True,
            "version": f"IPv{ip.version}",
            "is_global": ip.is_global,
            "is_private": ip.is_private,
            "is_loopback": ip.is_loopback,
            "is_link_local": ip.is_link_local,
            "is_multicast": ip.is_multicast,
            "is_unspecified": ip.is_unspecified,
        }

    def _validate_domain_name(self, domain: str) -> Dict:
        """Validate domain name according to RFC 1035"""
        domain = domain.lower()
        had_trailing_dot = domain.endswith(".")
        if had_trailing_dot:
            domain = domain[:-1]  # one FQDN root dot only

        if not domain.isascii():
            try:
                domain = domain.encode("idna").decode("ascii")
            except UnicodeError:
                return {"is_valid": False, "error": "Invalid internationalized domain"}

        # Remove brackets for IPv6
        if domain.startswith("[") and domain.endswith("]"):
            domain = domain[1:-1]

        # Check length
        if len(domain) > self.MAX_DOMAIN_LENGTH:
            return {
                "is_valid": False,
                "error": f"Domain exceeds maximum length ({self.MAX_DOMAIN_LENGTH})",
            }

        # Check each label
        labels = domain.split(".")
        for label in labels:
            if not label:
                return {
                    "is_valid": False,
                    "error": "Domain contains empty label",
                }

            if len(label) > self.MAX_LABEL_LENGTH:
                return {
                    "is_valid": False,
                    "error": f"Domain label '{label}' exceeds maximum length ({self.MAX_LABEL_LENGTH})",
                }

            # Check label format
            if not self._label_re.fullmatch(label):
                return {
                    "is_valid": False,
                    "error": f"Invalid domain label: '{label[:20]!r}'",
                }

        # Must have at least TLD
        if len(labels) < 2:
            return {
                "is_valid": False,
                "error": "Domain must have at least a subdomain and TLD",
            }
        if not self.TLD_RE.fullmatch(labels[-1]):
            return {"is_valid": False, "error": f"Invalid TLD: {labels[-1][:20]!r}"}

        return {
            "is_valid": True,
            "is_ip_address": False,
            "domain": domain,
            "labels": labels,
            "tld": labels[-1],
        }

    def _check_security_issues(self) -> Dict:
        """Check for suspicious patterns"""
        flags, host = [], self.parsed.hostname
        if self._check_ip_address(host)["is_ip"]:
            flags.append("Uses IP address instead of domain")
        if self.SUSPICIOUS_PATTERNS.search(host):
            flags.append("Suspicious host pattern")
        if self.parsed.username is not None:
            flags.append("Contains credentials in URL")
        if len(self.url) > 2000:
            flags.append("URL is excessively long")
        if (
            self._port
            and self.parsed.scheme in ("http", "https")
            and self._port not in (None, 80, 443, 8080, 8443)
        ):
            flags.append(f"Unusual port: {self._port}")

        return {"flags": flags, "has_issues": bool(flags)}

    # Public methods
    def validate(self) -> URLValidationResult:
        parse_result = self._parse_url()
        if not parse_result["is_valid"]:
            return self._invalid(parse_result["result"], parse_result["error"])
        self.parsed = parse_result["parsed"]

        scheme_result = self._validate_scheme()
        if not scheme_result["is_valid"]:
            return self._invalid(
                ValidationResult.INVALID_SCHEME, scheme_result["error"], scheme_result
            )

        domain_result = self._validate_domain()
        if not domain_result["is_valid"]:
            return self._invalid(
                domain_result.get("result", ValidationResult.INVALID_FORMAT),
                domain_result["error"],
            )

        normalized = self._normalize(domain_result["domain"])
        security = self._check_security_issues()
        is_http = URLScheme.is_http_scheme(self.parsed.scheme)

        details = {
            "scheme": self.parsed.scheme,
            "domain": domain_result["domain"],  # validated host, no userinfo
            "path": self.parsed.path,
            "is_http": is_http,
            "is_secure": scheme_result["is_secure"],
            "is_ip_address": domain_result.get("is_ip_address", False),
            "has_port": self._port is not None,
            "port": self._port,
            "security_flags": security["flags"],
        }
        return URLValidationResult(
            is_valid=True,
            validation_result=ValidationResult.VALID.value,
            details=details,
            validity_status=(
                ValidityStatus.VALID_HTTP if is_http else ValidityStatus.VALID_NON_HTTP
            ).value,
            normalized_url=normalized,
        )


def validate_url(url: str, settings=None) -> URLValidationResult:
    """
    Convenience function to validate a URL.

    Args:
        url: URL string to validate
        settings: Optional settings object

    Returns:
        URLValidationResult

    Example:
        >>> result = validate_url("https://example.com")
        >>> if result.is_valid:
        >>>     print(f"Valid URL: {result.validity_status}")
    """
    validator = URLValidator(url, settings)
    return validator.validate()
