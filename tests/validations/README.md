# URL Validation Policy

> **Status of this document.** Every rule below is the behaviour *asserted* by the tests in `tests/validations/`.
> It describes intended policy, not a recorded pytest run. Rows marked **xfail** or **open** are decisions or known gaps.
> Update this file whenever a test expectation changes.

## 1. Layering

| Layer | Responsibility | Decides scheme / host policy? | Tests |
|---|---|---|---|
| `url_rules` | Shared character rules (`find_forbidden_char`) | No | `test_url_rules.py` |
| `URLValidationSchema` | Payload hygiene: type, presence, length, forbidden characters, unknown fields | **No** | `test_schemas.py` |
| `URLValidator` | Deep validation: scheme, host, port, credentials, normalization, security flags | **Yes** | `test_validator.py`, `test_php_reference.py` |
| `AnalysisQuerySchema` | Query-string validation for analysis listing | n/a | `test_schemas.py` |

A payload such as `{"url": "file:///etc/passwd"}` passes the schema and is rejected by the validator as `INVALID_SCHEME`.

## 2. Outcome model

| Outcome | Meaning | Normalized URL |
|---|---|---|
| Valid | Passes Job1; may carry non-blocking security flags | Returned |
| Rejected | Fails Job1 with a `ValidationResult` code and an error message | `None` |

`details` must always be JSON-serializable for both outcomes.

| `ValidationResult` code | Used for |
|---|---|
| `INVALID_SCHEME` | Scheme not allowed (`file`, `javascript`, `data`, `gopher`, `vbscript`) |
| `MISSING_SCHEME` | No scheme (`example.com`, `//example.com`, `/path`, `?q=1`) |
| `MISSING_DOMAIN` | No hostname (`https://`, `https://:80`, `https://user@`, `http:///path`, `mailto:`) |
| `INVALID_FORMAT` | Bad port, credentials on http(s), forbidden characters, malformed IPv6 |
| *(any rejection)* | Domain-name rule violations: tests assert rejection only, not a specific code |

## 3. Schemes

| Input | Policy | Code |
|---|---|---|
| `http`, `https` | Allowed; full checks and Job2/Job3 chain | n/a |
| `ftp`, `ssh` | Allowed at Job1 (`ftp://example.com/file`, `ssh://git@example.com`) | n/a |
| `file`, `FILE`, `javascript`, `data`, `gopher`, `vbscript` | Rejected (case-insensitive) | `INVALID_SCHEME` |
| `mailto:a@b.c` | Rejected: scheme is listed as valid but has no host | `MISSING_DOMAIN` |
| `localhost://x` | Rejected: host `x` is invalid. `localhost` as a scheme is a policy smell | any |
| Missing scheme | Rejected | `MISSING_SCHEME` |

## 4. Host names

| Rule | Example rejected | Example accepted |
|---|---|---|
| No empty labels | `a..com`, `https://a..b/`, `https://../` | n/a |
| DNS root alone is not a host | `http://./` | n/a |
| One trailing root dot is stripped | n/a | `http://example.com./` becomes `http://example.com/` |
| No leading or trailing hyphen in a label | `-a.com`, `a-.com`, `https://-.restena.lu/` | n/a |
| No underscore by default | `a_b.com`, `https://_.restena.lu/` | allowed with `allow_fancy_hosts=True` |
| No percent-encoding in host | `https://%2f.restena.lu/` | n/a |
| TLD must not be numeric | `example.123` | n/a |
| Label length at most 63 | 64 `a` characters | n/a |
| Whole domain length at most 253 | six labels of 50 characters | n/a |
| IDN label too long after conversion | 64 `ü` characters | n/a |
| Illegal characters | `exa!mple.com` | n/a |
| IDN converted to punycode | n/a | `münchen.de` becomes `xn--mnchen-3ya.de` |
| Numeric label as subdomain is fine | n/a | `https://0.restena.lu/` |

### Alternative IPv4 spellings and single-label hosts

| Input | Policy |
|---|---|
| `2130706433`, `017700000001`, `127.1`, `0x7f.0.0.1`, `0x7f.0x1` | Rejected (no non-standard IPv4 notation) |
| `localhost`, `localhost:8080`, `intranet` | Rejected: single-label hosts are invalid (**open**: flip if intranet names become valid) |
| `127.0.0.1` | Valid, flagged `Uses IP address instead of domain`; unreachable is a Job2 outcome |
| `[::1]` | Valid; IPv6 flag expectation is **xfail** (suspected defect) |
| `[fe80::1%25eth0]` (scope id) | Should be rejected: **xfail**, not implemented |
| `http://[::1`, `http://::1]/`, `http://[::1]:abc/` | Rejected, `INVALID_FORMAT` |

## 5. Ports

| Input | Policy |
|---|---|
| `:0`, `:99999`, `:abc`, `:-1` | Rejected, `INVALID_FORMAT` |
| Default port (`http` 80, `https` 443) | Dropped in normalized URL |
| `http://example.com:443` | Kept (443 is not http's default) |
| Non-default port such as 8081 | Valid, flagged `Unusual port: 8081` |

## 6. Credentials

| Input | Policy | Status |
|---|---|---|
| `https://u:p@example.com`, `http://user@example.com`, `https://example.com@evil.com` | Rejected, `INVALID_FORMAT` | Asserted by `test_rejects_credentials_in_http_urls` |
| `https://u:p@ip4.restena.lu/` | PHP reference says valid | **xfail**: contradicts the row above |
| `ssh://git@example.com` | Valid, flagged `Contains credentials in URL` | Asserted |
| `@` inside the query (`?mail=a@b.c`) | Valid, no flags | Asserted |

- anonymous@ is also rejected in the case of ftp: we will not test against a username allow list !

## 7. Characters and whitespace

| Rule | Examples |
|---|---|
| Outer whitespace is stripped by the validator | `"  http://a.com  "` is valid |
| The schema rejects outer whitespace instead | `" http://a.com"`, `"http://a.com "` |
| Rejected anywhere in the URL (`INVALID_FORMAT`) | space, tab, LF, CR, NUL, VT, FF, DEL (`\x7f`), C1 control (`\x85`), NBSP, line separator (`\u2028`), bidi override (`\u202e`), zero-width space (`\u200b`), BOM (`\ufeff`) |
| Data URLs carrying a payload (EICAR) | Rejected by scheme before content is considered |

## 8. Normalization

| Input | Normalized |
|---|---|
| `HTTP://Example.COM` | `http://example.com/` |
| `https://example.com` | `https://example.com/` (path defaults to `/`) |
| `http://example.com:80/` | `http://example.com/` |
| `http://a.com/p?q=1#frag` | `http://a.com/p?q=1` (fragment dropped) |
| `http://[::1]:80/` | `http://[::1]/` |
| `https://ip4.restena.lu./` | `https://ip4.restena.lu/` |
| Query strings, including percent-encoded EICAR | Preserved as-is |

## 9. Non-blocking security flags

| Flag | Trigger |
|---|---|
| `Uses IP address instead of domain` (+ `is_ip_address: true`) | Host is an IP literal |
| `Unusual port: N` | Port other than the scheme default |
| `URL is excessively long` | About 2000+ characters (tested with a 2000-character path) |
| `Suspicious host pattern` | Host such as `a---b.com` |
| `Contains credentials in URL` | Credentials on non-http(s) schemes |

Flags never make a URL invalid. A URL without anything suspicious has `security_flags == []`.

## 10. Request schemas

### `URLValidationSchema`

| Input | Result |
|---|---|
| `{}`, `{"url": null}` | Rejected (required, not null) |
| `{"url": 123}`, `{"url": ["http://a.com"]}` | Rejected (must be a string) |
| `{"url": ""}` | Rejected (`Length(min=1)`) |
| URL longer than `settings.url["max_length"]` | Rejected |
| Leading or trailing space, inner space, NUL, NBSP, bidi override | Rejected |
| Unknown field (`"extra": 1`) | Rejected |
| Body `None`, `[]`, `"http://a.com"`, `42` | Rejected |
| `{"url": "file:///etc/passwd"}` | **Accepted** (scheme policy belongs to the validator) |

### `AnalysisQuerySchema`

| Field | Valid | Rejected |
|---|---|---|
| `limit` | 1 to 100, default 20 | `0`, `101`, `100000`, `-1`, `"abc"` |
| `offset` | 0 or more, default 0 | `-1`, `"x"` |
| `status` | `pending`, `completed`, `failed` (lowercase) | `"foo"`, `""`, `"PENDING"` |

Marshmallow 4 ignores validators that return `False`; validators must raise `ValidationError` (`OneOf`, `Range`).

## 11. PHP reference cross-check (Job1 only)

"Safe", "Unsafe" and "Unreachable" are Job2/Job3 outcomes, so at Job1 they all mean *valid*.

| Label | PHP verdict | Job1 policy | Note |
|---|---|---|---|
| Simple page | Safe | Valid | |
| Root zone apex `http://./` | Invalid | Rejected | |
| Absolute host `ip4.restena.lu.` | Safe | Valid | Trailing dot normalized away |
| Authentication `u:p@` | Safe | Valid expected | **xfail**: see section 6 |
| Fancy host `_` | Invalid | Rejected | Valid with `allow_fancy_hosts=True` |
| Fancy host `-` | Invalid | Rejected | Loose regex would accept a bare `-` (**open**) |
| EICAR-attr (`data:`) | Invalid | Rejected | `INVALID_SCHEME` |
| Fancy host `%2f` | Invalid | Rejected | Rejected early, WHATWG-style |
| Fancy host `0` | Unreachable | Valid | |
| IPv4 `127.0.0.1` | Unreachable | Valid | Flagged |
| IPv6 `[::1]` | Unreachable | Valid | |
| EICAR-data (query) | Unsafe | Valid | Content judged by Job3 |
| E-Set EICAR | Unsafe | Valid | |
| `https://../`, `https://a..b/` | Invalid | Rejected | Empty labels |
| `127.1`, `0x7f.0x1`, `2130706433` | Invalid | Rejected | Non-standard IPv4 |
| `:99999` | Invalid | Rejected | `INVALID_FORMAT` |
| `file:///etc/passwd`, `javascript:alert(1)` | Invalid | Rejected | `INVALID_SCHEME` |

## 12. Endpoint behaviour (from the `POST /urls` review, not yet tested)

| Situation | Current behaviour |
|---|---|
| Payload fails view pre-checks or the schema | 400 with an error body (three different shapes today) |
| Validator rejects the URL | **201**, Job1 `FAILED`, Job2/Job3 `SKIPPED`, message "URL is invalid" |
| Valid HTTP(S) | 201, Job2+Job3 chain started asynchronously |
| Valid non-HTTP (for example `ftp`) | 201, Job2/Job3 `SKIPPED` |
| Normalized URL | Not used for storage or de-duplication (known gap) |

## 13. Open questions and known gaps

| # | Item | Current state |
|---|---|---|
| 1 | IPv6 scope id | Not rejected yet (xfail) |
| 2 | Bare `-` label with `allow_fancy_hosts=True` | Loose regex accepts it |
| 3 | Endpoint pre-checks vs schema | Inconsistent error bodies; list or integer bodies can cause 500 |
| 4 | Normalized URL storage and de-duplication | View uses the raw URL |
