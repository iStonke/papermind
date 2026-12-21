"""Private NAS reader and isolated database checks for the bfdeab4 dossier drill."""
import fcntl
import json
from pathlib import Path
import re
import shutil

from sqlalchemy import text

from app.db.session import SessionLocal
from app.routers import case_files
from app.services.backup import BackupService, _BACKUP_FORMAT_VERSION
from app.services.backup_crypto import backup_encryption_key, decrypt_file, sha256_file
from app.services.case_file_rules import normalize_rules
from app.services.maintenance import system_state_dir


def require_idle_lock(name, reason):
    try:
        with (system_state_dir() / name).open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except FileNotFoundError:
        return
    except BlockingIOError:
        raise AssertionError(reason) from None


def download(directory):
    assert re.fullmatch(r"/tmp/papermind-dossier-restore-[a-f0-9]{12}", directory)
    directory = Path(directory)
    directory.mkdir(mode=0o700)
    phase = "backup_preflight"
    try:
        require_idle_lock("maintenance-owner.lock", "maintenance active")
        require_idle_lock("backup-operation.lock", "backup or restore active")
        with SessionLocal() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            service = BackupService(db)
            targets = service._targets(service.get_config())
            db.rollback()

            phase = "archive_inventory"
            available = []
            readable_targets = 0
            for label, target in targets:
                try:
                    candidate = next((archive for archive in service._list_archives_from_target(target)
                                      if archive["complete"] and archive["encrypted"] and archive["verified"]), None)
                except Exception:
                    continue
                readable_targets += 1
                if candidate:
                    available.append((candidate["name"], label, target))
            assert readable_targets, "NAS archive inventory unreachable"
            assert available, "no verified encrypted backup available"
            key = backup_encryption_key()
            assert key is not None, "backup key unavailable"
            phase = "archive_artifact"
            last_error = "no selected database dump could be verified"
            for name, label, target in sorted(available, key=lambda item: (item[0], item[1]), reverse=True):
                try:
                    info = prepare_dump(service, target, name, key, directory)
                except Exception as error:
                    last_error = str(error) if isinstance(error, AssertionError) else type(error).__name__
                    for item in directory.iterdir():
                        item.unlink()
                    continue
                print(json.dumps({**info, "archive": name, "target": label}))
                return
            raise AssertionError(last_error)
    except Exception as error:
        shutil.rmtree(directory)
        reason = str(error) if isinstance(error, AssertionError) and str(error) else type(error).__name__
        print(json.dumps({"backup_error": phase + ": " + reason}))


def prepare_dump(service, target, name, key, directory):
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}_\d{6}", name)
    manifest_path = directory / "manifest.json"
    service._download(target, name, "manifest.json", manifest_path)
    assert 0 < manifest_path.stat().st_size <= 1024 * 1024, "manifest size outside limits"
    manifest = json.loads(manifest_path.read_text())
    assert manifest["stamp"] == name and manifest["encrypted"] is True, "manifest identity differs"
    assert manifest["format_version"] == _BACKUP_FORMAT_VERSION, "manifest format differs"
    service._verify_manifest_signature(manifest, key)
    artifacts = [entry for entry in manifest["artifacts"] if entry["logical_name"] == "database.dump"]
    assert len(artifacts) == 1, "database artifact missing or ambiguous"
    entry = artifacts[0]
    assert entry["filename"] == "database.dump.enc", "unexpected artifact name"
    size, plain_size = int(entry["size_bytes"]), int(entry["plaintext_size_bytes"])
    assert 0 < size <= 768 * 1024**2 and 0 < plain_size <= 768 * 1024**2, "database size outside limits"
    assert shutil.disk_usage(directory).free > (size + plain_size + 256 * 1024**2), "temporary space unavailable"
    encrypted, dump = directory / "database.dump.enc", directory / "database.dump"
    service._download(target, name, encrypted.name, encrypted)
    assert encrypted.stat().st_size == size and sha256_file(encrypted) == entry["sha256"], "encrypted dump mismatch"
    decrypt_file(encrypted, dump, key)
    assert dump.stat().st_size == plain_size and sha256_file(dump) == entry["plaintext_sha256"], "decrypted dump mismatch"
    encrypted.unlink()
    return {"schema": manifest["database"]["alembic_revision"], "bytes": plain_size}


# Only the disposable cluster is used here. Return outcomes without titles, IDs
# or document metadata from the archive.
def validate_restored(schema):
    with SessionLocal() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        db.execute(text("SET LOCAL statement_timeout = '12s'"))
        assert db.scalar(text("SELECT current_database()")) == "papermind_dossier_restore"
        assert db.scalars(text("SELECT version_num FROM alembic_version")).all() == [schema]

        candidates = db.execute(text("""
            SELECT f.id, f.owner_id, f.rules_json
            FROM case_files f
            WHERE f.rules_enabled AND f.rules_json IS NOT NULL AND EXISTS (
                SELECT 1 FROM case_file_links l WHERE l.file_id = f.id AND l.owner_id = f.owner_id
            )
            ORDER BY f.updated_at DESC, f.id LIMIT 15
        """)).mappings().all()
        checked = None
        for row in candidates:
            normalize_rules(row["rules_json"])
            files = case_files.Files(db, type("RestoredOwner", (), {"id": row["owner_id"]})())
            restored = case_files.detail(row["id"], files)
            assert restored["rules_enabled"] and restored["rules_json"] == row["rules_json"]
            expected = set(db.scalars(text("""
                SELECT id FROM case_file_links WHERE file_id = :file AND owner_id = :owner
            """), {"file": row["id"], "owner": row["owner_id"]}))
            manual = [link for link in restored["links"]
                      if link["origin"] in {"manual", "both"} and link["id"] in expected]
            if not manual:
                continue
            preview = case_files.preview_rules(
                row["id"], case_files.RulePreviewInput(rules_json=row["rules_json"]), files,
            )
            recounted = sum(link["origin"] in {"rule", "both"} for link in restored["links"])
            assert preview["total"] >= recounted
            if not restored["documents_truncated"]:
                assert preview["total"] == recounted
            checked = {
                "dossier": True, "rules": True, "manual_links": len(manual),
                "link_kinds": sorted({kind for kind in ("document", "correspondent", "note", "related")
                                      if any(link.get(kind + "_id") for link in manual)}),
                "automatic_matches": preview["total"],
                "exclusions": len(restored["exclusions"]),
            }
            if preview["total"]:
                break

        if checked is None:
            checked = {"dossier": False, "reason": "no usable archived dossier with both active rules and links"}
        print(json.dumps(checked))
