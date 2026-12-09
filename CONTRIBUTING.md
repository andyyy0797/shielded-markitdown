# Contributing to Shielded MarkItDown

Thanks for your interest! This project welcomes issues, feature requests and pull
requests.

## Development setup

```bash
git clone https://github.com/andyyy0797/shielded-markitdown.git
cd shielded-markitdown
uv sync --extra dev --extra pdf --extra docx
```

## Checks

Please run these before opening a pull request:

```bash
uv run ruff check .
uv run mypy src
uv run pytest
```

The PDF sanitizer tests require `pymupdf`; the DOCX round-trip test requires
`mammoth`. Both are installed by the command above and skipped automatically when
absent.

## Guidelines

- Keep changes focused and add tests for new behavior.
- Follow the existing style; the project is `mypy` strict.
- Update `CHANGELOG.md` under the `Unreleased` section when behavior changes.
- Do not commit generated caches (`.venv`, `__pycache__`, `.pytest_cache`, `dist/`).

## Docs

The site is built with [Zensical](https://zensical.org/) and configured in
`zensical.toml`. `project.theme.variant = "classic"` keeps the familiar Material
look.

```bash
uv sync --extra docs
uv run zensical serve          # live preview at http://127.0.0.1:8000
uv run zensical build --strict # verify the site builds without warnings
```

The `Docs` workflow builds with Zensical and deploys to GitHub Pages. To enable
publishing, set **Settings → Pages → Build and deployment → Source** to
**GitHub Actions** once.

## Releasing

Releases are published from CI with PyPI Trusted Publishing (OIDC), so no API
tokens are stored. See [`RELEASING.md`](RELEASING.md) for the one-time setup,
pre-release checks, release steps and rollback procedure.

## Reporting security issues

Please follow [`SECURITY.md`](SECURITY.md) instead of opening a public issue.
