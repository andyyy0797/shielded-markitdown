# Security Policy

## Supported versions

| Version | Supported |
| ------- | --------- |
| 0.2.x   | Yes       |

## Reporting a vulnerability

Please **do not** open a public issue for security vulnerabilities.

Report privately by emailing **andywong0797@gmail.com** with:

- a description of the issue and its impact,
- reproduction steps or a minimal proof of concept,
- the version and Python version you tested.

You can expect an acknowledgement within a few days. Once a fix is available, a
coordinated disclosure will be arranged and the reporter credited if desired.

## Scope

This project is a defense-in-depth preprocessing layer for document conversion.
It reduces a broad class of document-borne attacks (hidden text, injected
instructions, macros, embedded files, external references, invisible characters)
but is **not** a sandbox and does not guarantee safety against all malicious input.

Reports that are in scope include bypasses of:

- PDF sanitization (e.g. hidden text, JavaScript or attachments surviving `scrub`),
- DOCX sanitization (e.g. macros or external relationships surviving the rebuild),
- Markdown normalization (invisible/control characters that survive filtering),
- prompt-injection scanning (redaction that fails to cover a flagged region).

## Disclosure

Please give us a reasonable window to ship a fix before any public disclosure.
