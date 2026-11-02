"""Offline current-source inventory; it never authorizes trading or release promotion."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path
import tarfile
import tempfile

SOURCE_MANIFEST = "evidence/SOURCE-MANIFEST.json"
EXCLUSIONS = ["credentials_and_local_config", "runtime", "targets_and_build_products", "cache",
              "local_evidence", "vendor_contents_gitlinks_only", "raw_receipt_logs"]


def forbidden(path: str) -> bool:
    parts = Path(path).parts
    name = parts[-1].lower()
    return (
        any(part in {"runtime", "target", "build", "dist", "__pycache__", ".pytest_cache", ".evidence-local",
                     ".mypy_cache", ".ruff_cache", ".cache", "node_modules"}
            or part.startswith(".venv") for part in parts)
        or name.startswith(".env") or "credential" in name or "secret" in name
        or name in {"id_rsa", "id_ed25519", "id_ecdsa"}
        or name.endswith((".pem", ".key", ".p12", ".so", ".dylib", ".pyd", ".whl", ".pyc", ".a", ".o", ".rlib", ".rmeta"))
        or (path.startswith("config/") and not (name.endswith(".example.json") or name == "schema.json"))
        or path.startswith("vendor/")
    )


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def check_credentials(path: str, content: bytes) -> None:
    if re.search(rb"(?m)^-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----\r?$", content):
        raise ValueError("credential payload")
    if not path.endswith(".json"):
        return
    def visit(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if (key.lower() in {"api_key", "api_secret", "private_key", "password", "access_token", "client_secret"}
                        and isinstance(item, (str, bytes))
                        and item not in ("", "NOT_CONFIGURED", "LOCAL_ONLY_AFTER_ROTATION")):
                    raise ValueError("credential payload")
                visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)
    visit(json.loads(content))


def safe_name(path: str) -> str:
    if (not path or path.startswith("/") or "\\" in path
            or any(part in {"", ".", "..", ".git"} for part in path.split("/"))
            or any(ord(char) < 32 for char in path)):
        raise ValueError("unsafe path")
    return path


def no_symlinks(path: Path) -> Path:
    path = path.absolute()
    if ".." in path.parts or any(parent.is_symlink() for parent in (path, *path.parents)):
        raise ValueError("unsafe symlink/path")
    return path


def safe_output(root: Path, output: Path) -> Path:
    output = no_symlinks(output)
    if output == root or root in output.parents:
        relative = output.relative_to(root)
        if (not relative.parts or relative.parts[0] != ".evidence-local"
                or not git(root, "check-ignore", "--", str(relative / "probe"))):
            raise ValueError("unsafe output inside source inventory")
    return output


def source_records(content: bytes, pins: dict[str, str]) -> list[dict]:
    try:
        sources = json.loads(content)["sources"]
        paths = [row["path"] for row in sources]
        if len(paths) != len(set(paths)) or set(paths) != set(pins):
            raise ValueError
        for row in sources:
            safe_name(row["path"])
            if (not row["name"] or row["revision"] != pins[row["path"]]
                    or not re.fullmatch(r"[0-9a-f]{40}", row["revision"])
                    or not re.fullmatch(r"[0-9a-f]{64}", row["tree_sha256"])):
                raise ValueError
        return sorted(sources, key=lambda row: row["path"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("source provenance missing or mismatched") from None


def receipt_manifest(payloads: dict[str, bytes]) -> list[dict]:
    receipts = []
    for path, content in sorted(payloads.items()):
        if path.startswith("evidence/") and path.endswith(".json") and path != SOURCE_MANIFEST:
            data = json.loads(content)
            if isinstance(data, dict) and {"gate", "status", "code_revision", "orders_submitted"} <= data.keys():
                receipts.append({"path": path, "sha256": sha256(content), **{
                    key: data[key] for key in ("gate", "status", "code_revision", "orders_submitted")
                }})
    return receipts


def build(root: Path, output: Path) -> dict:
    root = no_symlinks(root)
    output = safe_output(root, output)
    no_symlinks(output / "source.tar")
    no_symlinks(output / "release-manifest.json")
    no_symlinks(output / "release-manifest.sha256")
    files, payloads = [], {}
    entries = {}
    for entry in filter(None, git(root, "ls-files", "--stage", "-z").split("\0")):
        metadata, path = entry.split("\t", 1)
        mode, revision, stage = metadata.split()
        if stage != "0":
            raise ValueError("unmerged index")
        entries[path] = (mode, revision)
    paths = sorted(path for path, (mode, _) in entries.items() if mode != "160000")
    for path in paths:
        safe_name(path)
        no_symlinks(root / path)
    if SOURCE_MANIFEST not in paths or not (root / SOURCE_MANIFEST).is_file():
        raise ValueError("source provenance missing or mismatched")
    if any(forbidden(path) for path in paths):
        raise ValueError("forbidden tracked payload")
    excluded = [path for path in paths if path.startswith("evidence/raw/")]
    paths = [path for path in paths if path not in excluded]
    for path in paths:
        content = (root / path).read_bytes()
        check_credentials(path, content)
        payloads[path] = content
        files.append({"path": path, "sha256": sha256(content), "size": len(content),
                      "mode": 0o755 if entries[path][0] == "100755" else 0o644})

    sources = []
    pins = {path: revision for path, (mode, revision) in entries.items() if mode == "160000"}
    for source in source_records(payloads[SOURCE_MANIFEST], pins):
        path = safe_name(source["path"])
        checkout = no_symlinks(root / path)
        if git(checkout, "rev-parse", "--show-toplevel") != str(checkout):
            raise ValueError("source provenance checkout missing")
        checkout_revision = git(checkout, "rev-parse", "HEAD")
        if checkout_revision != source["revision"]:
            raise ValueError("source provenance checkout mismatched")
        dirty_source = sorted(filter(None, git(checkout, "diff", "HEAD", "--name-only", "-z").split("\0")))
        sources.append({
            "name": source["name"], "path": path, "revision": source["revision"],
            "gitlink_revision": entries[path][1], "checkout_revision": git(checkout, "rev-parse", "HEAD"),
            "tracked_clean": not dirty_source, "dirty_tracked_paths": dirty_source,
            "declared_tree_sha256": source["tree_sha256"], "declared_tree_hash_validation": "NOT_VERIFIED",
        })
    output.mkdir(parents=True, exist_ok=True)
    archive = output / "source.tar"
    with tarfile.open(archive, "w", format=tarfile.USTAR_FORMAT) as tar:
        for row in files:
            info = tarfile.TarInfo(row["path"])
            info.size = row["size"]
            info.mode = row["mode"]
            tar.addfile(info, io.BytesIO(payloads[row["path"]]))
    dirty = sorted(set(git(root, "diff", "HEAD", "--name-only", "-z").split("\0")) - {""})
    remotes = sorted(git(root, "remote").splitlines())
    manifest = {
        "schema_version": 1,
        "status": "LOCAL_RELEASE_CANDIDATE",
        "full_release_baseline": "NOT_VERIFIED",
        "production_readiness": "NOT_READY",
        "orders_submitted": 0,
        "code_revision": git(root, "rev-parse", "HEAD"),
        "git": {"dirty_tracked_paths": dirty, "tracked_clean": not dirty},
        "remote": {"present": bool(remotes), "names": remotes, "synchronization": "NOT_VERIFIED"},
        "exclusions": EXCLUSIONS,
        "excluded_tracked_paths": excluded,
        "sources": sources,
        "files": files,
        "source_manifest": {"path": SOURCE_MANIFEST, "sha256": sha256(payloads[SOURCE_MANIFEST])},
        "formal_receipt_manifest": receipt_manifest(payloads),
        "archive": {"path": archive.name, "sha256": sha256(archive.read_bytes())},
    }
    content = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    (output / "release-manifest.json").write_bytes(content)
    (output / "release-manifest.sha256").write_text(sha256(content) + "\n")
    return manifest


def verify(manifest_path: Path) -> tuple[dict, dict[str, bytes]]:
    manifest_path = no_symlinks(manifest_path)
    content = manifest_path.read_bytes()
    checksum = no_symlinks(manifest_path.with_suffix(".sha256")).read_text().strip()
    if sha256(content) != checksum:
        raise ValueError("manifest checksum mismatch")
    manifest = json.loads(content)
    if (manifest["schema_version"] != 1 or manifest["status"] != "LOCAL_RELEASE_CANDIDATE"
            or manifest["full_release_baseline"] != "NOT_VERIFIED"
            or manifest["production_readiness"] != "NOT_READY" or manifest["orders_submitted"] != 0
            or manifest["remote"]["synchronization"] != "NOT_VERIFIED"):
        raise ValueError("invalid local candidate boundary")
    archive = no_symlinks(manifest_path.parent / safe_name(manifest["archive"]["path"]))
    if sha256(archive.read_bytes()) != manifest["archive"]["sha256"]:
        raise ValueError("archive checksum mismatch")
    rows = manifest["files"]
    names = [safe_name(row["path"]) for row in rows]
    if names != sorted(set(names)) or any(forbidden(name) for name in names):
        raise ValueError("invalid inventory paths")
    payloads = {}
    with tarfile.open(archive, "r:") as tar:
        members = tar.getmembers()
        if [member.name for member in members] != names:
            raise ValueError("archive inventory mismatch")
        for member, row in zip(members, rows):
            if not member.isfile() or row["mode"] not in {0o644, 0o755} or member.mode != row["mode"]:
                raise ValueError("unsafe archive member")
            stream = tar.extractfile(member)
            if stream is None:
                raise ValueError("unsafe archive member")
            data = stream.read()
            if len(data) != row["size"] or sha256(data) != row["sha256"]:
                raise ValueError("archive file hash mismatch")
            check_credentials(member.name, data)
            payloads[member.name] = data
    if receipt_manifest(payloads) != manifest["formal_receipt_manifest"]:
        raise ValueError("formal receipt manifest mismatch")
    source = manifest["source_manifest"]
    if source["path"] != SOURCE_MANIFEST or sha256(payloads[SOURCE_MANIFEST]) != source["sha256"]:
        raise ValueError("source provenance hash mismatch")
    sources = manifest["sources"]
    pins = {row["path"]: row["gitlink_revision"] for row in sources}
    declared = source_records(payloads[SOURCE_MANIFEST], pins)
    if len(sources) != len(pins) or len(declared) != len(sources):
        raise ValueError("source provenance duplicate")
    for row, recorded in zip(declared, sources):
        if (row["revision"] != recorded["revision"] or row["revision"] != recorded["checkout_revision"]
                or row["tree_sha256"] != recorded["declared_tree_sha256"]):
            raise ValueError("source provenance mismatch")
    return manifest, payloads


def activate_local(root: Path, manifest_path: Path, release_root: Path) -> dict:
    manifest, payloads = verify(manifest_path)
    release_root = safe_output(no_symlinks(root), release_root)
    release_root.mkdir(parents=True, exist_ok=True)
    slot = no_symlinks(release_root / manifest["archive"]["sha256"])
    modes = {row["path"]: row["mode"] for row in manifest["files"]}
    current = release_root / "current"
    if current.is_symlink():
        previous = str(current.readlink())
        if not re.fullmatch(r"[0-9a-f]{64}", previous):
            raise ValueError("unsafe current symlink")
        previous_slot = no_symlinks(release_root / previous)
        if not previous_slot.is_dir():
            raise ValueError("unsafe current target")
    elif current.exists():
        raise ValueError("unsafe current path")
    if slot.exists():
        found = set()
        for path in slot.rglob("*"):
            no_symlinks(path)
            if path.is_dir():
                continue
            name = path.relative_to(slot).as_posix()
            if (not path.is_file() or name not in payloads or path.read_bytes() != payloads[name]
                    or path.stat().st_mode & 0o777 != modes[name]):
                raise ValueError("tampered local slot")
            found.add(name)
        if found != set(payloads):
            raise ValueError("tampered local slot inventory")
    if not slot.exists():
        with tempfile.TemporaryDirectory(prefix=".candidate-", dir=release_root) as temporary:
            staging = Path(temporary) / "source"
            staging.mkdir()
            for name, content in payloads.items():
                target = staging / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
                target.chmod(modes[name])
            staging.rename(slot)
    temporary_link = release_root / f".current-{os.getpid()}"
    try:
        temporary_link.symlink_to(slot.name, target_is_directory=True)
        os.replace(temporary_link, current)
    finally:
        temporary_link.unlink(missing_ok=True)
    if current.resolve() != slot:
        raise ValueError("local activation readback failed")
    return {"status": "LOCAL_RELEASE_CANDIDATE", "activation": "LOCAL_SYMLINK_REHEARSAL",
            "production_readiness": "NOT_READY", "orders_submitted": 0, "current": slot.name}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--output-dir", type=Path)
    action.add_argument("--verify", type=Path, metavar="MANIFEST")
    action.add_argument("--activate-local", type=Path, metavar="MANIFEST")
    parser.add_argument("--release-root", type=Path)
    args = parser.parse_args()
    if bool(args.activate_local) != bool(args.release_root):
        parser.error("--activate-local requires --release-root (activation only)")
    try:
        if args.activate_local:
            result = activate_local(args.root, args.activate_local, args.release_root)
        elif args.verify:
            verify(args.verify)
        else:
            build(args.root, args.output_dir)
    except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        if not isinstance(exc, ValueError) or isinstance(exc, json.JSONDecodeError):
            exc = ValueError("invalid or missing local release input")
        print(f"release_error={exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True) if args.activate_local else "inventory=LOCAL_RELEASE_CANDIDATE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
