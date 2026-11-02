from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "tools" / "release_baseline.py"


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def put(root: Path, path: str, content: str) -> None:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "source"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "fixture@example.invalid")
    git(root, "config", "user.name", "Fixture")
    put(root, ".gitignore", ".evidence-local/\nconfig/testnet.json\nruntime/\ntarget/\n")
    put(root, "Cargo.lock", "version = 4\n")
    put(root, "src/main.rs", "fn main() {}\n")
    put(root, "evidence/SOURCE-MANIFEST.json", json.dumps({"project": "Fixture", "sources": []}))
    put(root, "evidence/formal.json", json.dumps({"gate": "P8", "status": "BLOCKED", "code_revision": "historical", "orders_submitted": 0}))
    git(root, "add", ".")
    git(root, "commit", "-qm", "fixture baseline")
    return root


def run_tool(root: Path, output: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(TOOL), "--root", str(root), "--output-dir", str(output), *args],
        capture_output=True, text=True, check=False,
    )


def load(output: Path) -> dict:
    return json.loads((output / "release-manifest.json").read_text())


def test_deterministic_inventory_archives_current_tracked_bytes(project: Path, tmp_path: Path):
    put(project, "untracked.txt", "must not ship")
    output = tmp_path / "release"
    completed = run_tool(project, output)
    assert completed.returncode == 0, completed.stderr
    manifest = load(output)
    files = manifest["files"]
    assert [row["path"] for row in files] == sorted(git(project, "ls-files").splitlines())
    for row in files:
        content = (project / row["path"]).read_bytes()
        assert row["sha256"] == hashlib.sha256(content).hexdigest()
        assert row["size"] == len(content)
    assert manifest["source_manifest"]["path"] == "evidence/SOURCE-MANIFEST.json"
    assert manifest["formal_receipt_manifest"] == [{
        "path": "evidence/formal.json", "sha256": hashlib.sha256((project / "evidence/formal.json").read_bytes()).hexdigest(),
        "gate": "P8", "status": "BLOCKED", "code_revision": "historical", "orders_submitted": 0,
    }]
    archive = output / "source.tar"
    with tarfile.open(archive) as tar:
        assert tar.getnames() == [row["path"] for row in files]
        for row in files:
            assert tar.extractfile(row["path"]).read() == (project / row["path"]).read_bytes()
    before = ((output / "release-manifest.json").read_bytes(), archive.read_bytes())
    assert run_tool(project, output).returncode == 0
    assert before == ((output / "release-manifest.json").read_bytes(), archive.read_bytes())


def test_dirty_inventory_keeps_local_candidate_with_remote_unverified(project: Path, tmp_path: Path):
    put(project, "src/main.rs", "fn main() { /* current dirty source */ }\n")
    output = tmp_path / "release"
    assert run_tool(project, output).returncode == 0
    manifest = load(output)
    assert manifest["code_revision"] == git(project, "rev-parse", "HEAD")
    assert manifest["git"]["dirty_tracked_paths"] == ["src/main.rs"]
    assert manifest["git"]["tracked_clean"] is False
    assert manifest["remote"] == {"present": False, "names": [], "synchronization": "NOT_VERIFIED"}
    assert manifest["status"] == "LOCAL_RELEASE_CANDIDATE"
    assert manifest["full_release_baseline"] == "NOT_VERIFIED"
    assert manifest["production_readiness"] == "NOT_READY"
    assert manifest["orders_submitted"] == 0
    with tarfile.open(output / "source.tar") as tar:
        assert b"current dirty source" in tar.extractfile("src/main.rs").read()


@pytest.mark.parametrize("forbidden", ["config/testnet.json", ".env", "runtime/state.json", "target/debug/build.so", "vendor/lib/target/build.bin"])
def test_forbidden_tracked_payload_is_rejected_before_packaging(project: Path, tmp_path: Path, forbidden: str):
    put(project, forbidden, "SYNTHETIC_CREDENTIAL_DO_NOT_PRINT")
    git(project, "add", "-f", forbidden)
    output = tmp_path / "release"
    completed = run_tool(project, output)
    assert completed.returncode == 1
    assert "forbidden tracked payload" in completed.stderr
    assert "SYNTHETIC_CREDENTIAL_DO_NOT_PRINT" not in completed.stdout + completed.stderr
    assert not (output / "source.tar").exists()


def test_ignored_credentials_never_enter_inventory(project: Path, tmp_path: Path):
    put(project, "config/testnet.json", "SYNTHETIC_CREDENTIAL_DO_NOT_PRINT")
    put(project, "runtime/secret.json", "SYNTHETIC_CREDENTIAL_DO_NOT_PRINT")
    output = tmp_path / "release"
    completed = run_tool(project, output)
    assert completed.returncode == 0, completed.stderr
    manifest = load(output)
    assert manifest["exclusions"] == ["credentials_and_local_config", "runtime", "targets_and_build_products", "cache", "local_evidence", "vendor_contents_gitlinks_only", "raw_receipt_logs"]
    assert "SYNTHETIC_CREDENTIAL_DO_NOT_PRINT" not in (output / "source.tar").read_bytes().decode(errors="ignore")
    assert "SYNTHETIC_CREDENTIAL_DO_NOT_PRINT" not in completed.stdout + completed.stderr


@pytest.mark.parametrize("kind", ["file_symlink", "parent_symlink", "unsafe_name", "inside_output", "output_symlink"])
def test_paths_cannot_escape_source_or_overwrite_inventory(project: Path, tmp_path: Path, kind: str):
    output = tmp_path / "release"
    if kind == "file_symlink":
        (project / "src/main.rs").unlink()
        (project / "src/main.rs").symlink_to(tmp_path / "outside")
    elif kind == "parent_symlink":
        (project / "src/main.rs").unlink()
        (project / "src").rmdir()
        outside = tmp_path / "outside"
        outside.mkdir()
        put(outside, "main.rs", "external bytes")
        (project / "src").symlink_to(outside, target_is_directory=True)
    elif kind == "unsafe_name":
        put(project, "bad\\\\name.txt", "ambiguous archive path")
        git(project, "add", "bad\\\\name.txt")
    elif kind == "inside_output":
        output = project / "release"
    elif kind == "output_symlink":
        output.symlink_to(project / "src", target_is_directory=True)
    completed = run_tool(project, output)
    assert completed.returncode == 1
    assert "unsafe" in completed.stderr
    assert not (output / "source.tar").exists()


def test_ignored_local_evidence_output_is_allowed(project: Path):
    output = project / ".evidence-local" / "candidate"
    completed = run_tool(project, output)
    assert completed.returncode == 0, completed.stderr
    assert (output / "source.tar").is_file()


def add_source(project: Path) -> tuple[Path, str]:
    vendor = project / "vendor" / "fixture"
    vendor.mkdir(parents=True)
    git(vendor, "init", "-q")
    git(vendor, "config", "user.email", "fixture@example.invalid")
    git(vendor, "config", "user.name", "Fixture")
    put(vendor, "lib.rs", "pub fn native_owner() {}\n")
    git(vendor, "add", ".")
    git(vendor, "commit", "-qm", "pinned source")
    revision = git(vendor, "rev-parse", "HEAD")
    git(project, "update-index", "--add", "--cacheinfo", f"160000,{revision},vendor/fixture")
    put(project, "evidence/SOURCE-MANIFEST.json", json.dumps({"project": "Fixture", "sources": [{
        "name": "fixture", "path": "vendor/fixture", "revision": revision, "tree_sha256": "a" * 64,
    }]}))
    return vendor, revision


def test_gitlink_provenance_records_pinned_head_and_dirty_submodule(project: Path, tmp_path: Path):
    vendor, revision = add_source(project)
    put(vendor, "lib.rs", "pub fn dirty_owner() {}\n")
    output = tmp_path / "release"
    completed = run_tool(project, output)
    assert completed.returncode == 0, completed.stderr
    assert load(output)["sources"] == [{
        "name": "fixture", "path": "vendor/fixture", "revision": revision,
        "gitlink_revision": revision, "checkout_revision": revision,
        "tracked_clean": False, "dirty_tracked_paths": ["lib.rs"],
        "declared_tree_sha256": "a" * 64, "declared_tree_hash_validation": "NOT_VERIFIED",
    }]
    with tarfile.open(output / "source.tar") as tar:
        assert not any(name.startswith("vendor/") for name in tar.getnames())


@pytest.mark.parametrize("mismatch", ["missing_manifest", "missing_pin", "revision", "checkout", "duplicate", "tree_hash"])
def test_source_provenance_must_cover_and_match_gitlinks(project: Path, tmp_path: Path, mismatch: str):
    vendor, _ = add_source(project)
    path = project / "evidence/SOURCE-MANIFEST.json"
    data = json.loads(path.read_text())
    if mismatch == "missing_manifest":
        path.unlink()
    elif mismatch == "missing_pin":
        data["sources"] = []
    elif mismatch == "revision":
        data["sources"][0]["revision"] = "b" * 40
    elif mismatch == "checkout":
        put(vendor, "lib.rs", "pub fn changed() {}")
        git(vendor, "add", ".")
        git(vendor, "commit", "-qm", "unexpected checkout")
    elif mismatch == "duplicate":
        data["sources"] *= 2
    elif mismatch == "tree_hash":
        data["sources"][0]["tree_sha256"] = "invalid"
    if mismatch != "missing_manifest":
        path.write_text(json.dumps(data))
    output = tmp_path / "release"
    completed = run_tool(project, output)
    assert completed.returncode == 1
    assert "source provenance" in completed.stderr
    assert not (output / "source.tar").exists()


def verify(output: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(TOOL), "--verify", str(output / "release-manifest.json")],
                          capture_output=True, text=True, check=False)


@pytest.mark.parametrize("tamper", ["none", "archive", "manifest", "missing_file_hash", "source_provenance"])
def test_verify_detects_manifest_and_archive_tampering(project: Path, tmp_path: Path, tamper: str):
    add_source(project)
    output = tmp_path / "release"
    assert run_tool(project, output).returncode == 0
    path = output / "release-manifest.json"
    if tamper == "archive":
        with (output / "source.tar").open("ab") as stream:
            stream.write(b"tampered")
    elif tamper != "none":
        data = load(output)
        if tamper == "manifest":
            data["status"] = "PASS_FULL_RELEASE"
        elif tamper == "missing_file_hash":
            data["files"].pop()
        elif tamper == "source_provenance":
            data["sources"][0]["revision"] = "b" * 40
        path.write_text(json.dumps(data))
        if tamper != "manifest":
            (output / "release-manifest.sha256").write_text(hashlib.sha256(path.read_bytes()).hexdigest() + "\n")
    completed = verify(output)
    assert completed.returncode == (0 if tamper == "none" else 1), completed.stderr
    if tamper == "none":
        assert "LOCAL_RELEASE_CANDIDATE" in completed.stdout
    else:
        assert "release_error=" in completed.stderr


@pytest.mark.parametrize("mutation", ["traversal", "symlink", "forbidden", "receipt"])
def test_verify_checks_archive_structure_and_receipt_manifest(project: Path, tmp_path: Path, mutation: str):
    import io

    output = tmp_path / "release"
    assert run_tool(project, output).returncode == 0
    manifest = load(output)
    archive = output / "source.tar"
    if mutation == "receipt":
        manifest["formal_receipt_manifest"][0]["status"] = "PASS_RELEASE"
    else:
        with tarfile.open(archive) as tar:
            contents = {member.name: tar.extractfile(member).read() for member in tar.getmembers()}
        original = "src/main.rs"
        name = {"traversal": "../outside", "symlink": original, "forbidden": "config/testnet.json"}[mutation]
        contents[name] = contents.pop(original)
        manifest["files"] = [{"path": path, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "mode": 0o644}
                             for path, data in sorted(contents.items())]
        with tarfile.open(archive, "w") as tar:
            for path, data in sorted(contents.items()):
                info = tarfile.TarInfo(path)
                info.size = len(data)
                info.mode = 0o644
                if mutation == "symlink" and path == name:
                    info.type = tarfile.SYMTYPE
                    info.linkname = "../../outside"
                    info.size = 0
                    tar.addfile(info)
                else:
                    tar.addfile(info, io.BytesIO(data))
        manifest["archive"]["sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
    path = output / "release-manifest.json"
    path.write_text(json.dumps(manifest))
    (output / "release-manifest.sha256").write_text(hashlib.sha256(path.read_bytes()).hexdigest() + "\n")
    completed = verify(output)
    assert completed.returncode == 1, completed.stdout
    assert "release_error=" in completed.stderr


def activate(project: Path, output: Path, slots: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(TOOL), "--root", str(project), "--activate-local",
                           str(output / "release-manifest.json"), "--release-root", str(slots)],
                          capture_output=True, text=True, check=False)


def test_verified_local_switch_and_rollback(project: Path, tmp_path: Path):
    first, second, slots = (tmp_path / name for name in ("first", "second", "slots"))
    assert run_tool(project, first).returncode == 0
    put(project, "src/main.rs", "fn main() { /* candidate two */ }\n")
    assert run_tool(project, second).returncode == 0
    current = slots / "current"
    for candidate in (first, second, first):
        completed = activate(project, candidate, slots)
        assert completed.returncode == 0, completed.stderr
        result = json.loads(completed.stdout)
        assert result["status"] == "LOCAL_RELEASE_CANDIDATE"
        assert result["activation"] == "LOCAL_SYMLINK_REHEARSAL"
        assert result["production_readiness"] == "NOT_READY"
        assert result["orders_submitted"] == 0
        assert current.is_symlink()
        assert current.resolve().name == load(candidate)["archive"]["sha256"]
        with tarfile.open(candidate / "source.tar") as tar:
            assert (current / "src/main.rs").read_bytes() == tar.extractfile("src/main.rs").read()


@pytest.mark.parametrize("tamper", ["archive", "slot_bytes", "slot_extra", "slot_symlink", "current_escape", "inside_source"])
def test_local_activation_refuses_tampered_target_without_switch(project: Path, tmp_path: Path, tamper: str):
    first, second, slots = (tmp_path / name for name in ("first", "second", "slots"))
    assert run_tool(project, first).returncode == 0
    assert activate(project, first, slots).returncode == 0
    previous = (slots / "current").readlink()
    put(project, "src/main.rs", "fn main() { /* candidate two */ }\n")
    assert run_tool(project, second).returncode == 0
    target = slots / load(second)["archive"]["sha256"]
    if tamper.startswith("slot_"):
        if tamper == "slot_symlink":
            target.symlink_to((slots / previous), target_is_directory=True)
        else:
            with tarfile.open(second / "source.tar") as tar:
                for member in tar.getmembers():
                    path = target / member.name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(tar.extractfile(member).read())
            if tamper == "slot_bytes":
                put(target, "src/main.rs", "tampered")
            else:
                put(target, "extra.txt", "unexpected")
    elif tamper == "archive":
        with (second / "source.tar").open("ab") as stream:
            stream.write(b"tampered")
    elif tamper == "current_escape":
        (slots / "current").unlink()
        (slots / "current").symlink_to(tmp_path / "outside", target_is_directory=True)
        previous = (slots / "current").readlink()
    elif tamper == "inside_source":
        slots = project / "release-slots"
    completed = activate(project, second, slots)
    assert completed.returncode == 1, completed.stdout
    assert "release_error=" in completed.stderr
    if tamper != "inside_source":
        assert (slots / "current").readlink() == previous


def test_tracked_raw_logs_are_excluded_from_source_archive(project: Path, tmp_path: Path):
    put(project, "evidence/raw/historical.log", "SYNTHETIC_LOG_PAYLOAD")
    git(project, "add", "evidence/raw/historical.log")
    output = tmp_path / "release"
    assert run_tool(project, output).returncode == 0
    assert load(output)["excluded_tracked_paths"] == ["evidence/raw/historical.log"]
    assert b"SYNTHETIC_LOG_PAYLOAD" not in (output / "source.tar").read_bytes()


@pytest.mark.parametrize(("path", "expected_error"), [
    ("config/credential-scan.json", "forbidden tracked payload"),
    ("config/testnet.example.json", "credential payload"),
    ("evidence/leaked.json", "credential payload"),
])
def test_non_placeholder_credential_fields_are_rejected_without_value_output(project: Path, tmp_path: Path, path: str, expected_error: str):
    put(project, path, json.dumps({"credentials": {"api_key": "SYNTHETIC_NON_PLACEHOLDER", "api_secret": "NOT_CONFIGURED"}}))
    git(project, "add", "-f", path)
    output = tmp_path / "release"
    completed = run_tool(project, output)
    assert completed.returncode == 1
    assert completed.stderr == f"release_error={expected_error}\n"
    assert "SYNTHETIC_NON_PLACEHOLDER" not in completed.stdout + completed.stderr
    assert not (output / "source.tar").exists()


@pytest.mark.parametrize("path", [".mypy_cache/state.json", ".ruff_cache/data", ".cache/data", "node_modules/pkg/index.js", "id_rsa", "lib.a"])
def test_cache_or_native_build_payload_cannot_be_tracked(project: Path, tmp_path: Path, path: str):
    put(project, path, "excluded")
    git(project, "add", "-f", path)
    completed = run_tool(project, tmp_path / "release")
    assert completed.returncode == 1
    assert "forbidden tracked payload" in completed.stderr


def test_manifest_checksum_output_cannot_follow_symlink(project: Path, tmp_path: Path):
    output = tmp_path / "release"
    output.mkdir()
    outside = tmp_path / "outside"
    outside.write_text("preserve")
    (output / "release-manifest.sha256").symlink_to(outside)
    completed = run_tool(project, output)
    assert completed.returncode == 1
    assert outside.read_text() == "preserve"


def test_secret_detector_source_can_be_archived_without_false_positive(project: Path, tmp_path: Path):
    put(project, "tools/release_baseline.py", TOOL.read_text())
    git(project, "add", "tools/release_baseline.py")
    output = tmp_path / "release"
    completed = run_tool(project, output)
    assert completed.returncode == 0, completed.stderr


def test_real_private_key_header_in_text_is_rejected(project: Path, tmp_path: Path):
    put(project, "docs/leak.txt", "-----BEGIN RSA PRIVATE KEY-----\nsynthetic\n")
    git(project, "add", "docs/leak.txt")
    completed = run_tool(project, tmp_path / "release")
    assert completed.returncode == 1
    assert "credential payload" in completed.stderr


def test_executable_git_mode_is_preserved(project: Path, tmp_path: Path):
    put(project, "tools/check.sh", "#!/bin/sh\nexit 0\n")
    (project / "tools/check.sh").chmod(0o755)
    git(project, "add", "tools/check.sh")
    output = tmp_path / "release"
    assert run_tool(project, output).returncode == 0
    with tarfile.open(output / "source.tar") as tar:
        assert tar.getmember("tools/check.sh").mode == 0o755
    slots = tmp_path / "slots"
    assert activate(project, output, slots).returncode == 0
    assert (slots / "current/tools/check.sh").stat().st_mode & 0o777 == 0o755
