"""Generate CycloneDX and SPDX JSON SBOMs from artifacts/sbom/packages.json.

Usage:
    python scripts/generate_sbom.py \
        --packages ../artifacts/sbom/packages.json \
        --out-dir ../artifacts/sbom
"""

from __future__ import annotations

import argparse
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

VERSION = "0.1.0"
NAME = "omnifile-engine"


def _purl(name: str, version: str) -> str:
    return f"pkg:pypi/{name.lower().replace('_', '-')}@{version}"


def build_cyclonedx(packages: list[dict], timestamp: str) -> dict:
    return {
        "$schema": "http://cyclonedx.org/schema/bom-1.5.schema.json",
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, NAME + VERSION)}",
        "version": 1,
        "metadata": {
            "timestamp": timestamp,
            "tools": [
                {
                    "vendor": "OmniFile",
                    "name": "generate_sbom.py",
                    "version": "1",
                }
            ],
            "component": {
                "type": "application",
                "bom-ref": f"{NAME}@{VERSION}",
                "name": NAME,
                "version": VERSION,
            },
        },
        "components": [
            {
                "type": "library",
                "bom-ref": _purl(pkg["name"], pkg["version"]),
                "name": pkg["name"],
                "version": pkg["version"],
                "purl": _purl(pkg["name"], pkg["version"]),
                "licenses": (
                    [{"license": {"name": pkg["license"]}}]
                    if pkg.get("license")
                    else []
                ),
            }
            for pkg in packages
        ],
    }


def build_spdx(packages: list[dict], timestamp: str) -> dict:
    return {
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "SPDXID": "SPDXRef-DOCUMENT",
        "name": f"{NAME}-{VERSION}",
        "documentNamespace": (
            f"https://github.com/mostafafathi4-ui/Omni-Convert-Universal-File/"
            f"sbom/{NAME}-{VERSION}-{uuid.uuid5(uuid.NAMESPACE_URL, timestamp)}"
        ),
        "creationInfo": {
            "created": timestamp,
            "creators": ["Tool: OmniFile generate_sbom.py 1"],
        },
        "packages": [
            {
                "SPDXID": "SPDXRef-Package-" + pkg["name"],
                "name": pkg["name"],
                "versionInfo": pkg["version"],
                "downloadLocation": "NOASSERTION",
                "licenseConcluded": pkg.get("license") or "NOASSERTION",
                "licenseDeclared": pkg.get("license") or "NOASSERTION",
                "externalRefs": [
                    {
                        "referenceCategory": "PACKAGE-MANAGER",
                        "referenceType": "purl",
                        "referenceLocator": _purl(pkg["name"], pkg["version"]),
                    }
                ],
            }
            for pkg in packages
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--packages", required=True)
    parser.add_argument("--out-dir", required=True)
    options = parser.parse_args()
    source = json.loads(Path(options.packages).read_text(encoding="utf-8"))
    packages = source["packages"]
    timestamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    out_dir = Path(options.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cdx = build_cyclonedx(packages, timestamp)
    spdx = build_spdx(packages, timestamp)
    (out_dir / "omnifile-engine-0.1.0.cdx.json").write_text(
        json.dumps(cdx, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "omnifile-engine-0.1.0.spdx.json").write_text(
        json.dumps(spdx, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "packages": len(packages),
                "cyclonedx_components": len(cdx["components"]),
                "spdx_packages": len(spdx["packages"]),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
