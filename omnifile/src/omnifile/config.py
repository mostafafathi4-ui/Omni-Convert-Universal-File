"""Settings loading for OmniFile Engine.

Priority (low to high): built-in defaults, config file (TOML or JSON),
environment variables. Environment variables use the form
``OMNIFILE__<SECTION>__<FIELD>=value``. List and boolean values are JSON.
"""

from __future__ import annotations

import json
import os
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from omnifile.errors import ConfigError
from omnifile.models import OverwritePolicy

ENV_PREFIX = "OMNIFILE__"
ENV_CONFIG = "OMNIFILE_CONFIG"


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ToolsSettings(_Section):
    ffmpeg: str | None = None
    ffprobe: str | None = None
    soffice: str | None = None
    pandoc: str | None = None
    ebook_convert: str | None = None
    ocrmypdf: str | None = None
    tesseract: str | None = None
    seven_zip: str | None = None
    magick: str | None = None


ProfileName = Literal["economy", "balanced", "quality"]


class DoclingSettings(_Section):
    pdf_profile: Literal["native", "standard"] = "native"
    pdf_document_timeout: float | None = None
    do_ocr: bool = False
    ocr_engine: Literal["auto", "rapidocr", "tesseract", "tesseract_cli", "easyocr"] = (
        "auto"
    )
    ocr_language: str = "en"
    do_table_structure: bool = True
    artifacts_path: str | None = None
    max_pages: int = Field(default=500, ge=1)
    max_file_size: int = Field(default=200 * 1024 * 1024, ge=1)
    generate_page_images: bool = False


class ConversionSettings(_Section):
    overwrite: OverwritePolicy = OverwritePolicy.ERROR
    temp_dir: str | None = None
    atomic_publish: bool = True
    keep_temp: bool = False
    profile: ProfileName = "balanced"
    default_image_quality: int = Field(default=90, ge=1, le=100)
    default_background: str = "#ffffff"


class RoutingSettings(_Section):
    direct_first: bool = True
    allow_multistep: bool = True
    allow_lossy: bool = False
    max_hops: int = Field(default=2, ge=1, le=5)
    allow_unverified_direct: bool = True


class ResourcesSettings(_Section):
    max_workers: int = Field(default=1, ge=1)
    timeout_seconds: float = Field(default=300.0, gt=0)
    probe_timeout_seconds: float = Field(default=20.0, gt=0)
    max_file_size: int = Field(default=2 * 1024 * 1024 * 1024, ge=1)
    max_tool_memory_bytes: int = Field(default=1024 * 1024 * 1024, ge=1)
    max_tool_open_files: int = Field(default=256, ge=16)
    max_retries: int = Field(default=2, ge=0, le=5)
    retry_backoff_seconds: float = Field(default=0.5, ge=0, le=10)


# Real encoder/quality defaults per profile. Each value is passed to an adapter
# option that already exists; unknown keys are never added.
PROFILE_OPTION_DEFAULTS: dict[str, dict[str, Any]] = {
    "economy": {"quality": 70, "bitrate": "96k", "crf": 30, "preset": "faster"},
    "balanced": {"quality": 90, "bitrate": "192k", "crf": 23, "preset": "medium"},
    "quality": {"quality": 96, "bitrate": "256k", "crf": 18, "preset": "slow"},
}


def profile_options(profile: str, options: dict[str, Any]) -> dict[str, Any]:
    """Apply profile defaults without overriding explicit user options."""
    defaults = PROFILE_OPTION_DEFAULTS.get(profile, {})
    merged = dict(defaults)
    merged.update(options)
    return merged


class SecuritySettings(_Section):
    max_archive_members: int = Field(default=2000, ge=1)
    max_archive_member_bytes: int = Field(default=64 * 1024 * 1024, ge=1)
    max_archive_total_bytes: int = Field(default=256 * 1024 * 1024, ge=1)
    max_archive_ratio: float = Field(default=120.0, gt=0)
    allow_symlinks: bool = False
    network_fetch: bool = False
    allowed_roots: list[str] | None = None


class StorageSettings(_Section):
    db_path: str | None = None
    artifacts_dir: str | None = None
    retention_days: int = Field(default=30, ge=1)
    probe_cache_ttl_seconds: int = Field(default=3600, ge=0)


class LoggingSettings(_Section):
    level: str = "INFO"
    redact_paths: bool = True
    file: str | None = None


class Settings(_Section):
    tools: ToolsSettings = Field(default_factory=ToolsSettings)
    docling: DoclingSettings = Field(default_factory=DoclingSettings)
    conversion: ConversionSettings = Field(default_factory=ConversionSettings)
    routing: RoutingSettings = Field(default_factory=RoutingSettings)
    resources: ResourcesSettings = Field(default_factory=ResourcesSettings)
    security: SecuritySettings = Field(default_factory=SecuritySettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)


@dataclass(frozen=True)
class AppPaths:
    config_dir: Path
    config_file: Path
    cache_dir: Path
    data_dir: Path
    artifacts_dir: Path


def default_paths(platform_name: str | None = None) -> AppPaths:
    """Return config, cache and data paths for the current operating system.

    ``platform_name`` lets tests select a platform contract on any host
    (``nt``, ``darwin`` or ``posix``); production calls leave it as None.
    """
    home = Path.home()
    env = os.environ
    if platform_name is None:
        if os.name == "nt":
            platform_name = "nt"
        elif sys.platform == "darwin":
            platform_name = "darwin"
        else:
            platform_name = "posix"
    if platform_name == "nt":
        config_base = Path(env.get("APPDATA") or (home / "AppData" / "Roaming"))
        local_base = Path(env.get("LOCALAPPDATA") or (home / "AppData" / "Local"))
        config_dir = config_base / "omnifile"
        cache_dir = local_base / "omnifile" / "cache"
        data_dir = local_base / "omnifile"
    elif platform_name == "darwin":
        config_dir = home / "Library" / "Application Support" / "omnifile"
        cache_dir = home / "Library" / "Caches" / "omnifile"
        data_dir = home / "Library" / "Application Support" / "omnifile"
    else:
        config_dir = Path(env.get("XDG_CONFIG_HOME") or (home / ".config")) / "omnifile"
        cache_dir = Path(env.get("XDG_CACHE_HOME") or (home / ".cache")) / "omnifile"
        data_dir = (
            Path(env.get("XDG_DATA_HOME") or (home / ".local" / "share")) / "omnifile"
        )
    return AppPaths(
        config_dir=config_dir,
        config_file=config_dir / "config.toml",
        cache_dir=cache_dir,
        data_dir=data_dir,
        artifacts_dir=data_dir / "artifacts",
    )


def _deep_merge(base: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for key, value in new.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _parse_env_value(raw: str) -> Any:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


def env_overrides(env: dict[str, str] | None = None) -> dict[str, Any]:
    """Build a nested settings dict from OMNIFILE__ environment variables."""
    source = os.environ if env is None else env
    nested: dict[str, Any] = {}
    for key, raw in source.items():
        if not key.startswith(ENV_PREFIX):
            continue
        parts = key[len(ENV_PREFIX) :].split("__")
        if len(parts) != 2 or not all(parts):
            raise ConfigError(
                f"Invalid environment variable name: {key}",
                details={"expected": "OMNIFILE__<SECTION>__<FIELD>"},
            )
        section, field = parts[0].lower(), parts[1].lower()
        nested.setdefault(section, {})[field] = _parse_env_value(raw)
    return nested


def _read_config_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        if path.suffix.lower() == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
        else:
            with path.open("rb") as handle:
                data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError, json.JSONDecodeError) as exc:
        raise ConfigError(
            f"Cannot read config file {path}: {exc}", details={"path": str(path)}
        ) from exc
    if not isinstance(data, dict):
        raise ConfigError(f"Config file must contain a table/object: {path}")
    return data


def load_settings(
    config_path: str | Path | None = None,
    *,
    env: dict[str, str] | None = None,
) -> Settings:
    """Load settings from defaults, an optional config file and environment."""
    paths = default_paths()
    chosen: Path | None
    if config_path is not None:
        chosen = Path(config_path).expanduser()
        if not chosen.exists():
            raise ConfigError(
                f"Config file not found: {chosen}", details={"path": str(chosen)}
            )
    else:
        env_path = (os.environ if env is None else env).get(ENV_CONFIG)
        chosen = Path(env_path).expanduser() if env_path else paths.config_file
    data = _read_config_file(chosen)
    data = _deep_merge(data, env_overrides(env))
    try:
        return Settings.model_validate(data)
    except ValidationError as exc:
        raise ConfigError(
            f"Invalid configuration: {exc.error_count()} error(s)",
            details={"errors": json.loads(exc.json())},
        ) from exc


def settings_to_dict(settings: Settings) -> dict[str, Any]:
    return settings.model_dump(mode="json")
