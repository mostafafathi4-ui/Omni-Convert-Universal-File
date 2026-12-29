#!/usr/bin/env bash
# Provision the optional OCR lane outside the product wheel.
# Linux x86_64, Python 3.12. Needs network. Writes only under /tmp by default.
set -euo pipefail

ROOT="${1:-/tmp/omni-ocr}"
mkdir -p "$ROOT/bin" "$ROOT/fonts"
cd "$ROOT"

# 1. Static micromamba (single binary, no root).
if [ ! -x "$ROOT/bin/micromamba" ]; then
  curl -Ls https://micro.mamba.pm/api/micromamba/linux-64/latest -o micromamba.tar.bz2
  tar -xjf micromamba.tar.bz2 bin/micromamba
  mv bin/micromamba "$ROOT/bin/micromamba"
  rmdir bin 2>/dev/null || true
fi

# 2. Tesseract + OCRmyPDF + Ghostscript + all tessdata_fast languages.
export MAMBA_ROOT_PREFIX="$ROOT/conda"
if [ ! -x "$ROOT/env/bin/tesseract" ]; then
  "$ROOT/bin/micromamba" create -y -p "$ROOT/env" -c conda-forge tesseract ocrmypdf
fi

# 3. Separate Python venv: product wheel + lock deps + OCR pins.
python3.12 -m venv "$ROOT/venv"
"$ROOT/venv/bin/python" -m pip install --upgrade pip
cd "$ROOT"
# Build or copy the product wheel first (omnifile_engine-*.whl).
if ! ls "$ROOT"/omnifile_engine-*.whl >/dev/null 2>&1; then
  echo "Put the built omnifile_engine wheel in $ROOT first (uv build --out-dir $ROOT)." >&2
  exit 2
fi
"$ROOT/venv/bin/python" -m pip install "$ROOT"/omnifile_engine-*.whl
"$ROOT/venv/bin/python" -m pip install -r requirements-ocr.txt
"$ROOT/venv/bin/python" -m pip install pytest reportlab hypothesis pytest-timeout

echo "OCR lane ready: $ROOT/env/bin/tesseract and $ROOT/venv/bin/python"
