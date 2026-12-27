"""Shared pytest fixtures for OmniFile Engine tests."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from omnifile.config import Settings
from omnifile.registry import CapabilityRegistry
from omnifile.runner import JobManager


@pytest.fixture(scope="session")
def base_settings() -> Settings:
    return Settings(storage={"probe_cache_ttl_seconds": 0})


@pytest.fixture(scope="session")
def registry(base_settings: Settings) -> CapabilityRegistry:
    capabilities = CapabilityRegistry(base_settings)
    capabilities.probe_all()
    return capabilities


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        storage={
            "db_path": str(tmp_path / "state" / "jobs.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
            "probe_cache_ttl_seconds": 0,
        },
        resources={"timeout_seconds": 90.0, "probe_timeout_seconds": 10.0},
        docling={"max_pages": 50},
    )


@pytest.fixture
def manager(settings: Settings, registry: CapabilityRegistry) -> Iterator[JobManager]:
    job_manager = JobManager(settings, registry=registry)
    try:
        yield job_manager
    finally:
        job_manager.close()


def has_tool(name: str) -> bool:
    return shutil.which(name) is not None
