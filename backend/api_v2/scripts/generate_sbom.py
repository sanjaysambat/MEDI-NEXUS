#!/usr/bin/env python3
"""MediNexus AI API v2 - Lightweight Software Bill of Materials (SBOM) Generator.

Generates a CycloneDX 1.5 JSON SBOM for the production container runtime
and verifies that development/test dependencies are excluded.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

API_V2_DIR = Path(__file__).resolve().parent.parent
PROD_REQ_FILE = API_V2_DIR / "requirements-prod.txt"
DOCKERFILE = API_V2_DIR / "Dockerfile"
OUTPUT_SBOM_FILE = API_V2_DIR / "sbom-api-v2.json"

PROHIBITED_PACKAGES = {
    "pytest",
    "pytest-asyncio",
    "aiosqlite",
    "coverage",
    "mock",
    "ruff",
    "mypy",
    "black",
    "flake8",
}


def parse_requirements(req_path: Path) -> list[dict[str, str]]:
    """Parse requirement strings into structured package metadata."""
    if not req_path.exists():
        raise FileNotFoundError(f"Requirements file not found at: {req_path}")

    packages = []
    lines = req_path.read_text(encoding="utf-8").splitlines()

    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue

        # Split package name and version specifier
        match = re.match(r"^([a-zA-Z0-9_\-\[\]]+)\s*([><=!~^].*)?$", line)
        if not match:
            continue

        raw_name = match.group(1).strip()
        version_spec = (match.group(2) or "latest").strip()

        # Clean brackets if extras present (e.g. uvicorn[standard])
        base_name = re.sub(r"\[.*\]", "", raw_name).lower()

        # Security check: Ensure test-only dependencies do not leak into production
        if base_name in PROHIBITED_PACKAGES:
            raise ValueError(
                f"Prohibited development/test dependency '{base_name}' detected in production requirements!"
            )

        packages.append({
            "name": raw_name,
            "base_name": base_name,
            "version_spec": version_spec,
            "purl": f"pkg:pypi/{base_name}@{version_spec.lstrip('>=^=~')}",
        })

    return packages


def extract_base_image(dockerfile_path: Path) -> str:
    """Extract runtime base image from Dockerfile."""
    if not dockerfile_path.exists():
        return "python:3.12-slim"

    content = dockerfile_path.read_text(encoding="utf-8")
    matches = re.findall(r"FROM\s+([^\s]+)\s+AS\s+runtime", content)
    if matches:
        return matches[-1]
    return "python:3.12-slim"


def generate_cyclonedx_sbom(output_path: Path | None = None) -> dict:
    """Generate CycloneDX 1.5 JSON SBOM manifest."""
    packages = parse_requirements(PROD_REQ_FILE)
    base_image = extract_base_image(DOCKERFILE)
    now_iso = datetime.now(timezone.utc).isoformat()

    components = []
    for pkg in packages:
        components.append({
            "type": "library",
            "name": pkg["name"],
            "version": pkg["version_spec"],
            "purl": pkg["purl"],
            "scope": "required",
            "evidence": {
                "source": "requirements-prod.txt"
            }
        })

    sbom = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": f"urn:uuid:medinexus-api-v2-sbom-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
        "version": 1,
        "metadata": {
            "timestamp": now_iso,
            "tools": {
                "components": [
                    {
                        "type": "application",
                        "name": "MediNexus SBOM Generator",
                        "version": "1.0.0"
                    }
                ]
            },
            "component": {
                "type": "container",
                "name": "medinexus-api-v2",
                "version": "2.0.0",
                "description": "MediNexus AI Clean API v2 Production Service",
                "properties": [
                    {"name": "docker:base_image", "value": base_image},
                    {"name": "runtime:python_version", "value": "3.12"}
                ]
            }
        },
        "components": components
    }

    target = output_path or OUTPUT_SBOM_FILE
    target.write_text(json.dumps(sbom, indent=2), encoding="utf-8")
    return sbom


if __name__ == "__main__":
    try:
        sbom_data = generate_cyclonedx_sbom()
        pkg_count = len(sbom_data["components"])
        print(f"Successfully generated CycloneDX SBOM with {pkg_count} production components.")
        print(f"Output saved to: {OUTPUT_SBOM_FILE}")
        sys.exit(0)
    except Exception as e:
        print(f"SBOM Generation Failed: {e}", file=sys.stderr)
        sys.exit(1)
