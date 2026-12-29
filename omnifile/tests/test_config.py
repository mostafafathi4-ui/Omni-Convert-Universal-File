from __future__ import annotations

import os
from pathlib import Path

import pytest

from omnifile.config import (
    Settings,
    default_paths,
    env_overrides,
    load_settings,
    settings_to_dict,
)
from omnifile.errors import ConfigError
from omnifile.models import OverwritePolicy


def test_defaults_are_safe_and_sequential() -> None:
    settings = Settings()
    assert settings.routing.allow_lossy is False
    assert settings.routing.max_hops == 2
    assert settings.resources.max_workers == 1
    assert settings.security.network_fetch is False
    assert settings.conversion.overwrite == OverwritePolicy.ERROR
    assert settings.docling.pdf_profile == "native"
    assert settings.docling.do_ocr is False


def test_load_toml_and_json_files(tmp_path: Path) -> None:
    toml_file = tmp_path / "config.toml"
    toml_file.write_text(
        '[docling]\npdf_profile = "standard"\nmax_pages = 12\n'
        "[routing]\nallow_lossy = true\n",
        encoding="utf-8",
    )
    settings = load_settings(toml_file)
    assert settings.docling.pdf_profile == "standard"
    assert settings.docling.max_pages == 12
    assert settings.routing.allow_lossy is True

    json_file = tmp_path / "config.json"
    json_file.write_text(
        '{"conversion": {"overwrite": "rename"}, "resources": {"timeout_seconds": 30}}',
        encoding="utf-8",
    )
    settings = load_settings(json_file)
    assert settings.conversion.overwrite == OverwritePolicy.RENAME
    assert settings.resources.timeout_seconds == 30


def test_env_overrides_have_highest_priority(tmp_path: Path) -> None:
    config = tmp_path / "config.toml"
    config.write_text('[docling]\npdf_profile = "standard"\n', encoding="utf-8")
    env = {
        "OMNIFILE__DOCLING__PDF_PROFILE": "native",
        "OMNIFILE__ROUTING__MAX_HOPS": "3",
        "OMNIFILE__ROUTING__ALLOW_LOSSY": "true",
        "OMNIFILE__SECURITY__ALLOWED_ROOTS": '["/tmp/a", "/tmp/b"]',
    }
    settings = load_settings(config, env=env)
    assert settings.docling.pdf_profile == "native"
    assert settings.routing.max_hops == 3
    assert settings.routing.allow_lossy is True
    assert settings.security.allowed_roots == ["/tmp/a", "/tmp/b"]


def test_env_config_path_is_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "custom.toml"
    config.write_text('[logging]\nlevel = "DEBUG"\n', encoding="utf-8")
    monkeypatch.setenv("OMNIFILE_CONFIG", str(config))
    # Clear any inherited OMNIFILE__ overrides so the test is deterministic.
    for key in list(os.environ):
        if key.startswith("OMNIFILE__"):
            monkeypatch.delenv(key)
    assert load_settings().logging.level == "DEBUG"


def test_invalid_env_name_and_invalid_values_raise_clear_errors(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="Invalid environment variable name"):
        env_overrides({"OMNIFILE__BAD": "1"})
    config = tmp_path / "bad.toml"
    config.write_text('[docling]\npdf_profile = "turbo"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="Invalid configuration"):
        load_settings(config)
    config.write_text("[unknown_section]\nx = 1\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_settings(config)
    with pytest.raises(ConfigError, match="Config file not found"):
        load_settings(tmp_path / "missing.toml")


def test_default_paths_are_under_user_dirs(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    paths = default_paths(platform_name="posix")
    assert paths.config_file == tmp_path / "cfg" / "omnifile" / "config.toml"
    assert paths.cache_dir == tmp_path / "cache" / "omnifile"
    assert paths.data_dir == tmp_path / "data" / "omnifile"


def test_windows_default_paths_use_appdata_and_localappdata(
    tmp_path: Path, monkeypatch
) -> None:
    roaming = tmp_path / "Roaming"
    local = tmp_path / "Local"
    monkeypatch.setenv("APPDATA", str(roaming))
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    paths = default_paths(platform_name="nt")
    assert paths.config_file == roaming / "omnifile" / "config.toml"
    assert paths.cache_dir == local / "omnifile" / "cache"
    assert paths.data_dir == local / "omnifile"
    assert paths.artifacts_dir == local / "omnifile" / "artifacts"


def test_macos_default_paths(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("omnifile.config.Path.home", lambda: tmp_path)
    paths = default_paths(platform_name="darwin")
    assert paths.config_dir == tmp_path / "Library" / "Application Support" / "omnifile"
    assert paths.cache_dir == tmp_path / "Library" / "Caches" / "omnifile"


def test_settings_to_dict_is_json_serializable() -> None:
    import json

    payload = settings_to_dict(Settings())
    text = json.dumps(payload)
    assert json.loads(text)["routing"]["max_hops"] == 2
