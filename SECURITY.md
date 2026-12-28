# Security Policy

## Supported Versions

| Version | Supported |
|---------|-----------|
| 1.x     | yes       |

## Reporting a Vulnerability

Do NOT open a public Issue for vulnerabilities.

Send the report to the maintainer or use GitHub Security Advisories (tab Security -> Report a vulnerability).

Please include: version and OS, reproduction steps, potential impact (DLP vault leak, masking bypass, path traversal, HMAC bridge auth bypass, etc.).

Initial response within 72 hours. We practice coordinated disclosure.

## Threat Model (brief)

DLP-Bunker is a local tool. Its defensive mechanisms:
- secret masking (BunkerDLP) + vault encryption via Windows DPAPI;
- loopback-only HTTP bridge + HMAC token + CORS whitelist;
- path-traversal guard and mandatory patch confirmation (ast.parse + Unified Diff).

Reports about any bypass of these mechanisms are welcome.
