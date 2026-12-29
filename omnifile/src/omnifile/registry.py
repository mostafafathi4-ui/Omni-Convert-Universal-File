"""Capability registry built from real adapter probes.

A capability is ``supported`` only when the adapter is available and the
capability was verified by automated tests. ``optional`` means the adapter is
present but the capability is not covered by automated tests on this machine.
``unavailable`` means a required tool or Python package is missing.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

from omnifile.adapters.archive import ArchiveAdapter
from omnifile.adapters.base import Adapter, make_probe
from omnifile.adapters.calibre import CalibreAdapter
from omnifile.adapters.content import DoclingAdapter
from omnifile.adapters.image import ImageAdapter
from omnifile.adapters.imagemagick import ImageMagickAdapter
from omnifile.adapters.media import MediaAdapter
from omnifile.adapters.ocr import OcrAdapter
from omnifile.adapters.office import OfficeAdapter
from omnifile.adapters.pandoc import PandocAdapter
from omnifile.adapters.subtitle import SubtitleAdapter
from omnifile.adapters.textdata import TextDataAdapter
from omnifile.config import Settings, default_paths
from omnifile.models import (
    SCHEMA_VERSION,
    AdapterProbe,
    Capability,
    CapabilityStatus,
    FormatId,
    OperationKind,
    ValidationLevel,
)
from omnifile.store import now_iso

ADAPTER_CLASSES: list[type[Adapter]] = [
    DoclingAdapter,
    ImageAdapter,
    SubtitleAdapter,
    ArchiveAdapter,
    TextDataAdapter,
    OfficeAdapter,
    PandocAdapter,
    CalibreAdapter,
    MediaAdapter,
    OcrAdapter,
    ImageMagickAdapter,
]

_STATUS_RANK = {
    CapabilityStatus.SUPPORTED: 0,
    CapabilityStatus.OPTIONAL: 1,
    CapabilityStatus.DISABLED: 2,
    CapabilityStatus.UNAVAILABLE: 3,
}


class CapabilityRegistry:
    """Probe adapters and expose the real capability set."""

    def __init__(
        self,
        settings: Settings,
        *,
        adapters: list[Adapter] | None = None,
        use_cache: bool = False,
        cache_dir: Path | None = None,
    ) -> None:
        self.settings = settings
        self._adapters: list[Adapter] = (
            adapters
            if adapters is not None
            else [cls(settings) for cls in ADAPTER_CLASSES]
        )
        self._probes: dict[str, AdapterProbe] = {}
        self._capabilities: list[Capability] | None = None
        self.conflicts: list[dict[str, str]] = []
        self.use_cache = use_cache
        self.cache_dir = cache_dir or default_paths().cache_dir
        self._probed = False

    @property
    def adapters(self) -> list[Adapter]:
        return list(self._adapters)

    def adapter(self, adapter_id: str) -> Adapter | None:
        for adapter in self._adapters:
            if adapter.adapter_id == adapter_id:
                return adapter
        return None

    def _cache_file(self) -> Path:
        return self.cache_dir / "probes.json"

    def _cache_fingerprint(self) -> str:
        """Hash the inputs that change tool detection.

        A cache entry is only valid for the same configured tool paths, tool
        resolution PATH, platform and Docling settings. A changed tool path
        forces a fresh probe instead of reusing a stale result.
        """
        payload = {
            "tools": self.settings.tools.model_dump(mode="json"),
            "docling": self.settings.docling.model_dump(mode="json"),
            "path": os.environ.get("PATH", ""),
            "platform": sys.platform,
        }
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _load_cache(self) -> dict[str, dict]:
        try:
            data = json.loads(self._cache_file().read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
            return {}
        if data.get("fingerprint") != self._cache_fingerprint():
            return {}
        adapters = data.get("adapters")
        return adapters if isinstance(adapters, dict) else {}

    def _save_cache(self) -> None:
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            payload = {
                "schema_version": SCHEMA_VERSION,
                "fingerprint": self._cache_fingerprint(),
                "adapters": {
                    key: {"time": time.time(), "probe": probe.model_dump(mode="json")}
                    for key, probe in self._probes.items()
                },
            }
            tmp = self._cache_file().with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self._cache_file())
        except OSError:
            pass

    def probe_all(self, *, force: bool = False) -> dict[str, AdapterProbe]:
        cache = self._load_cache() if (self.use_cache and not force) else {}
        ttl = self.settings.storage.probe_cache_ttl_seconds
        now = time.time()
        for adapter in self._adapters:
            entry = cache.get(adapter.adapter_id)
            if (
                entry is not None
                and ttl > 0
                and isinstance(entry.get("time"), (int, float))
                and now - float(entry["time"]) < ttl
            ):
                try:
                    self._probes[adapter.adapter_id] = AdapterProbe.model_validate(
                        entry.get("probe")
                    )
                    continue
                except Exception:  # noqa: S110 - a corrupt cache entry is ignored
                    pass
            try:
                probe = adapter.probe()
            except Exception as exc:  # probe must never break the registry
                probe = make_probe(
                    adapter.adapter_id,
                    available=False,
                    message=f"probe failed: {exc}",
                )
            self._probes[adapter.adapter_id] = probe
        self._probed = True
        self._capabilities = None
        if self.use_cache and not force:
            self._save_cache()
        return dict(self._probes)

    def _ensure_probed(self) -> None:
        if not self._probed:
            self.probe_all()

    @staticmethod
    def _rank(capability: Capability) -> tuple[int, int, str]:
        return (
            _STATUS_RANK[capability.status],
            capability.priority,
            capability.adapter_id,
        )

    def _finalize(self) -> None:
        if self._capabilities is not None:
            return
        self._ensure_probed()
        chosen: dict[tuple[FormatId, FormatId, OperationKind], Capability] = {}
        conflicts: list[dict[str, str]] = []
        for adapter in self._adapters:
            probe = self._probes.get(adapter.adapter_id) or make_probe(
                adapter.adapter_id, available=False, message="adapter was not probed"
            )
            try:
                caps = adapter.capabilities(probe)
            except Exception:  # pragma: no cover - defensive
                caps = []
            for cap in caps:
                candidate = cap.model_copy(deep=True)
                # A supported capability must carry a test id and a real
                # validation level (MASTER_PLAN P16-T01-S02).
                if candidate.verified and (
                    not candidate.test_id
                    or candidate.validation_level == ValidationLevel.NONE
                ):
                    candidate.verified = False
                if not probe.available:
                    candidate.status = CapabilityStatus.UNAVAILABLE
                    candidate.disabled_reason = (
                        probe.message or "required tool is not available"
                    )
                elif candidate.verified:
                    candidate.status = CapabilityStatus.SUPPORTED
                    candidate.last_verified_version = probe.version
                    candidate.last_verified_at = candidate.last_verified_at or now_iso()
                else:
                    candidate.status = CapabilityStatus.OPTIONAL
                key = (
                    candidate.source_format,
                    candidate.target_format,
                    candidate.operation_kind,
                )
                current = chosen.get(key)
                if current is None:
                    chosen[key] = candidate
                elif self._rank(candidate) < self._rank(current):
                    conflicts.append(
                        {
                            "kept": candidate.capability_id,
                            "dropped": current.capability_id,
                        }
                    )
                    chosen[key] = candidate
                else:
                    conflicts.append(
                        {
                            "kept": current.capability_id,
                            "dropped": candidate.capability_id,
                        }
                    )
        self.conflicts = conflicts
        self._capabilities = sorted(
            chosen.values(),
            key=lambda c: (
                c.source_format.value,
                c.target_format.value,
                c.operation_kind.value,
            ),
        )

    @staticmethod
    def _public_copy(cap: Capability) -> Capability:
        """Shallow copy with fresh lists; much cheaper than a deep copy."""
        return cap.model_copy(
            update={
                "quality_notes": list(cap.quality_notes),
                "requires": list(cap.requires),
                "supported_options": list(cap.supported_options),
            }
        )

    def all_capabilities(self) -> list[Capability]:
        self._finalize()
        return [self._public_copy(cap) for cap in (self._capabilities or [])]

    def get(self, capability_id: str) -> Capability | None:
        for cap in self.all_capabilities():
            if cap.capability_id == capability_id:
                return cap
        return None

    def capabilities_for(
        self,
        *,
        source: FormatId | None = None,
        target: FormatId | None = None,
        only_usable: bool = False,
    ) -> list[Capability]:
        result = []
        for cap in self.all_capabilities():
            if source is not None and cap.source_format != source:
                continue
            if target is not None and cap.target_format != target:
                continue
            if only_usable and cap.status not in (
                CapabilityStatus.SUPPORTED,
                CapabilityStatus.OPTIONAL,
            ):
                continue
            result.append(cap)
        return result

    def probes(self) -> dict[str, AdapterProbe]:
        self._ensure_probed()
        return {key: probe.model_copy(deep=True) for key, probe in self._probes.items()}

    def snapshot(self) -> dict:
        self._finalize()
        return {
            "schema_version": SCHEMA_VERSION,
            "adapters": [
                probe.model_dump(mode="json") for probe in self.probes().values()
            ],
            "capabilities": [
                cap.model_dump(mode="json") for cap in self.all_capabilities()
            ],
            "conflicts": list(self.conflicts),
        }
