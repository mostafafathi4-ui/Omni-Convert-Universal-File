# D-001: Product package layout

- Date: 2026-12-26
- Status: accepted
- Branch: `freebuff/41ee5608e33fffa80a00ae96`

## Decision

Build the product layer as a separate package in `omnifile/` with its own
`pyproject.toml`, `uv.lock`, `.venv` and `src/omnifile/` source tree.

## Reasons

1. The root repository is upstream Docling. `AGENTS.md` and the master plan
   require that Docling core is not forked or rewritten.
2. A separate package keeps the pinned core (`docling-slim[extras]==2.159.2`)
   as a normal dependency, so upgrades go through a dependency gate.
3. Tests, CI and the console script `omnifile` stay separate from the
   upstream test suite and its heavy dev environment.
4. Root `pyproject.toml`, `docling/` and root `tests/` remain unchanged.

## Consequences

- Run product commands from `omnifile/` (or install the package).
- Root `make validate` does not know the product package. The product uses
  `ruff`, `ty`, `pytest` from `omnifile/.venv`.
- The upstream `tests/__init__.py` is kept in place; an accidental deletion
  during work was restored with `git checkout`.
- Dependencies: `docling-slim[convert-core,format-pdf,format-office,
  format-opendocument,format-web,format-email]==2.159.2` and
  `pysubs2>=1.9,<2`. Dev tools: pytest, pytest-cov, pytest-timeout, hypothesis,
  ruff 0.17.2, ty 0.0.33, reportlab, pip-audit.
