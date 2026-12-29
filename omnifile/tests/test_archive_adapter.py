from __future__ import annotations

import tarfile
import zipfile
from pathlib import Path

import pytest

from omnifile.adapters.archive import safe_member_path
from omnifile.config import Settings
from omnifile.errors import SecurityError
from omnifile.models import JobStatus
from omnifile.runner import JobManager, exit_code_for_result
from tests.helpers import make_zip, request


def _members_zip(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def _members_tar(path: Path) -> dict[str, bytes]:
    with tarfile.open(path, mode="r:*") as archive:
        return {
            member.name: archive.extractfile(member).read()
            for member in archive.getmembers()
            if member.isfile()
        }


def test_zip_to_tar_variants_and_back(manager, tmp_path: Path) -> None:
    source = make_zip(
        tmp_path / "bundle.zip",
        {"a.txt": "alpha\n", "nested/b.txt": "beta\n", "unicode-فارسی.txt": "gamma\n"},
    )
    expected = _members_zip(source)
    tgz = tmp_path / "step.tar.gz"
    assert (
        manager.run_file(request(source, "tar.gz", tgz)).status == JobStatus.SUCCEEDED
    )
    assert _members_tar(tgz) == expected

    tbz = tmp_path / "step.tar.bz2"
    assert manager.run_file(request(tgz, "tar.bz2", tbz)).status == JobStatus.SUCCEEDED
    assert _members_tar(tbz) == expected

    txz = tmp_path / "step.tar.xz"
    assert manager.run_file(request(tbz, "tar.xz", txz)).status == JobStatus.SUCCEEDED
    assert _members_tar(txz) == expected

    back = tmp_path / "back.zip"
    result = manager.run_file(request(txz, "zip", back))
    assert result.status == JobStatus.SUCCEEDED
    assert result.operation_kind.value == "archive_operation"
    assert _members_zip(back) == expected


def _evil_zip(path: Path, name: str) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("ok.txt", "fine")
        archive.writestr(name, "evil")
    return path


@pytest.mark.security
@pytest.mark.parametrize(
    "name",
    [
        "../evil.txt",
        "..\\evil.txt",
        "/absolute/evil.txt",
        "C:/evil.txt",
        "a/../../evil.txt",
        "CON.txt",
        "nested/LPT1",
    ],
)
def test_zip_slip_and_unsafe_names_are_rejected(
    manager, tmp_path: Path, name: str
) -> None:
    source = _evil_zip(tmp_path / "evil.zip", name)
    out = tmp_path / "out.tar"
    result = manager.run_file(request(source, "tar", out))
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "SECURITY_VIOLATION"
    assert exit_code_for_result(result) == 6
    assert not out.exists()
    assert not (tmp_path / "evil.txt").exists()
    assert not (tmp_path.parent / "evil.txt").exists()


def test_tar_traversal_is_rejected(manager, tmp_path: Path) -> None:
    source = tmp_path / "evil.tar.gz"
    with tarfile.open(source, "w:gz") as archive:
        data = b"evil"
        info = tarfile.TarInfo("../escape.txt")
        info.size = len(data)
        import io

        archive.addfile(info, io.BytesIO(data))
    out = tmp_path / "out.zip"
    result = manager.run_file(request(source, "zip", out))
    assert result.status == JobStatus.FAILED
    assert result.errors[0].code == "SECURITY_VIOLATION"
    assert not out.exists()


def test_symlink_member_is_skipped_with_warning(manager, tmp_path: Path) -> None:
    source = tmp_path / "link.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("real.txt", "data")
        info = zipfile.ZipInfo("link.txt")
        info.external_attr = 0o120777 << 16
        archive.writestr(info, "real.txt")
    out = tmp_path / "out.tar"
    result = manager.run_file(request(source, "tar", out))
    assert result.status == JobStatus.SUCCEEDED
    assert any(w.code == "SYMLINK_SKIPPED" for w in result.warnings)
    assert set(_members_tar(out)) == {"real.txt"}


@pytest.mark.security
def test_archive_limits_member_size_ratio_count(tmp_path: Path, registry) -> None:
    security = {
        "max_archive_members": 4,
        "max_archive_member_bytes": 1024,
        "max_archive_total_bytes": 2048,
        "max_archive_ratio": 10.0,
    }
    settings = Settings(
        storage={
            "db_path": str(tmp_path / "jobs.sqlite"),
            "artifacts_dir": str(tmp_path / "artifacts"),
        },
        security=security,
        resources={"timeout_seconds": 60.0},
    )
    with JobManager(settings, registry=registry) as manager:
        # Bomb: 64 KiB of zeros compresses very small.
        bomb = tmp_path / "bomb.zip"
        with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("zeros.bin", b"\x00" * 65536)
        result = manager.run_file(request(bomb, "tar", tmp_path / "bomb.tar"))
        assert result.status == JobStatus.FAILED
        assert result.errors[0].code == "SECURITY_VIOLATION"
        assert not (tmp_path / "bomb.tar").exists()

        # Too many members.
        many = tmp_path / "many.zip"
        with zipfile.ZipFile(many, "w") as archive:
            for index in range(6):
                archive.writestr(f"f{index}.txt", "x")
        result = manager.run_file(request(many, "tar", tmp_path / "many.tar"))
        assert result.errors[0].code == "SECURITY_VIOLATION"

        # Total size limit: five 900-byte files are stored, ratio is fine.
        total = tmp_path / "total.zip"
        with zipfile.ZipFile(total, "w", zipfile.ZIP_STORED) as archive:
            for index in range(3):
                archive.writestr(f"f{index}.txt", "y" * 900)
        result = manager.run_file(request(total, "tar", tmp_path / "total.tar"))
        assert result.errors[0].code == "SECURITY_VIOLATION"


@pytest.mark.security
def test_safe_member_path_unit(tmp_path: Path) -> None:
    root = tmp_path / "extract"
    root.mkdir()
    path, parts = safe_member_path("nested/ünicode file.txt", root)
    assert parts == ("nested", "ünicode file.txt")
    assert str(path).startswith(str(root.resolve()))
    for bad in ("../x", "/x", "C:\\x", "a/../../x", "NUL", "COM3.txt", "a\\..\\..\\b"):
        with pytest.raises(SecurityError):
            safe_member_path(bad, root)


def _encrypted_zip(path: Path) -> Path:
    import struct

    name = b"secret.txt"
    data = b"secret"
    local = (
        struct.pack(
            "<I5H3I2H",
            0x04034B50,
            20,
            0x0001,
            0,
            0,
            0,
            0,
            len(data),
            len(data),
            len(name),
            0,
        )
        + name
        + data
    )
    central = (
        struct.pack(
            "<I6H3I5H2I",
            0x02014B50,
            20,
            20,
            0x0001,
            0,
            0,
            0,
            0,
            len(data),
            len(data),
            len(name),
            0,
            0,
            0,
            0,
            0,
            0,
        )
        + name
    )
    eocd = struct.pack(
        "<I4H2IH", 0x06054B50, 0, 0, 1, 1, len(central), len(central) + len(local), 0
    )
    path.write_bytes(local + central + eocd)
    return path


def test_encrypted_zip_is_unsupported(manager, tmp_path: Path) -> None:
    source = _encrypted_zip(tmp_path / "enc.zip")
    out = tmp_path / "out.tar"
    result = manager.run_file(request(source, "tar", out))
    assert result.status == JobStatus.BLOCKED
    assert result.errors[0].code == "UNSUPPORTED_FORMAT"
    assert result.errors[0].message.startswith("Encrypted archives")
    assert not out.exists()


def test_member_with_dotdot_component_is_rejected_even_when_inside(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "dest"
    destination.mkdir()
    for name in ("a/../b.txt", "../dest/b.txt", "dir/..", "a/./../b.txt"):
        with pytest.raises(SecurityError) as info:
            safe_member_path(name, destination)
        assert (
            "traversal" in info.value.message.lower()
            or "outside" in info.value.message.lower()
        )
