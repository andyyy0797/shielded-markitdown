# Releasing

This project publishes to PyPI with [Trusted Publishing](https://docs.pypi.org/trusted-publishers/)
(OIDC, no API tokens) and deploys the docs to GitHub Pages. Everything is driven
by GitHub Actions.

## One-time setup

1. Push the repository to GitHub as a public repository.
2. **Pages:** Settings → Pages → Build and deployment → Source → **GitHub Actions**.
3. **PyPI trusted publisher** (<https://pypi.org/manage/account/publishing/>):
   - Owner: `andyyy0797`
   - Repository: `shielded-markitdown`
   - Workflow: `release.yml`
   - Environment: `pypi`
4. **TestPyPI trusted publisher** (<https://test.pypi.org/manage/account/publishing/>):
   same fields, environment `testpypi`.
5. **Codecov:** connect the repository at <https://codecov.io> (public repos need
   no token). Coverage is uploaded by the CI workflow.

## Pre-release checks

```bash
uv sync --locked --extra dev --extra pdf --extra docx --extra pptx --extra xlsx --extra docs --extra ocr
uv run ruff check .
uv run mypy src
uv run pytest
uv run zensical build --strict
uv build
uv run --with twine twine check dist/*
```

The real Prompt Guard model can be smoke-tested locally (downloads ~1 GB):

```bash
uv sync --extra guard
uv run python scripts/smoke_pg2.py
```

## Release

1. Bump the version in `pyproject.toml` and `src/shielded_markitdown/__about__.py`.
2. Move `CHANGELOG.md` entries from `Unreleased` to the new version.
3. Commit and tag:

   ```bash
   git add -A
   git commit -m "release: vX.Y.Z"
   git tag vX.Y.Z
   git push origin main
   git push origin vX.Y.Z
   ```

4. The `Release` workflow verifies the tag matches the package version, builds the
   sdist and wheel, checks metadata, publishes to PyPI with attestations, and
   creates a GitHub Release.

## Dry run

Run the `Release` workflow manually (`workflow_dispatch`) with `target: testpypi`
(or `target: none` to build without publishing).

## Rollback

PyPI does not allow re-uploading the same version. If a release is broken, **yank**
it on PyPI and publish a patch release.
