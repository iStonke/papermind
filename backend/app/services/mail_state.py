"""Keep only opaque IMAP identities, visit cursors and content fingerprints."""
import hashlib
import json
from email.utils import parseaddr


def text(statement):
    from sqlalchemy import text as sql_text
    return sql_text(statement)


def identity(login, folder, validity, uid=0, part=""):
    return hashlib.sha256(json.dumps([login.strip().lower(), folder, validity, uid, part]).encode()).hexdigest()


def rule_identity(login, sender, name):
    """Opaque key of an "always ignore this file from this sender" rule, or None."""
    address = parseaddr(sender or "")[1].strip().lower()
    name = (name or "").strip().lower()
    if "@" not in address or not name:
        return None
    return hashlib.sha256(json.dumps(["rule", login.strip().lower(), address, name]).encode()).hexdigest()


def archived(db, owner, hashes):
    if not hashes:
        return {}
    rows = db.execute(text("""
        SELECT d.id, h.digest
        FROM documents d
        CROSS JOIN LATERAL (
            SELECT d.file_sha256 AS digest
            UNION ALL
            SELECT jsonb_array_elements_text(d.flags->'import_source_hashes')
        ) h
        WHERE d.owner_id = :owner AND NOT d.is_deleted AND h.digest = ANY(:hashes)
        ORDER BY d.created_at
    """), dict(owner=owner, hashes=list(hashes)))
    return {row.digest: str(row.id) for row in rows}


def available(db):
    return db.scalar(text("SELECT to_regclass('public.mail_state')")) is not None


def identify(login, folder, validity, page):
    cursor = identity(login, folder, validity)
    for item in page["items"]:
        item["key"] = identity(login, folder, validity, item["uid"], item["part"])
    return cursor


def annotate(db, owner, login, folder, validity, page):
    cursor = identify(login, folder, validity, page)
    for item in page["items"]:
        item["rule_key"] = rule_identity(login, item.get("sender"), item.get("name"))
    if not available(db):
        page["state_warning"] = "Für Besuchsstand und Ignorieren fehlt Datenbankmigration 122."
        page["state_issue"] = "migration"
        return
    rules = {item["rule_key"] for item in page["items"] if item["rule_key"]}
    keys = [cursor, *(item["key"] for item in page["items"]), *rules]
    states = {row.key: row for row in db.execute(text("""
        SELECT key, last_uid, ignored, digest FROM mail_state
        WHERE owner_id = :owner AND key = ANY(:keys)
    """), dict(owner=owner, keys=keys))}
    matches = archived(db, owner, {s.digest for s in states.values() if s.digest})
    last = states[cursor].last_uid if cursor in states else None
    page["cursor"] = cursor
    for item in page["items"]:
        state = states.get(item["key"])
        rule = states.get(item["rule_key"])
        # A rule row is "ignore" (ignored) or "declined" (offer turned down or rule lifted).
        by_rule = bool(rule and rule.ignored) and not (state and state.ignored)
        item.update(is_new=last is not None and item["uid"] > last,
                    ignored=bool(state and state.ignored) or by_rule, by_rule=by_rule,
                    rule=None if rule is None else ("ignore" if rule.ignored else "declined"),
                    checked=bool(state and state.digest),
                    document_id=matches.get(state.digest) if state else None)


def cursors(db, owner, keys):
    rows = db.execute(text("""
        SELECT key, last_uid FROM mail_state
        WHERE owner_id = :owner AND key = ANY(:keys) AND last_uid IS NOT NULL
    """), dict(owner=owner, keys=list(keys)))
    return {row.key: row.last_uid for row in rows}


def fresh(db, owner, login, folder, validity, items):
    """Open attachments among new messages: neither ignored, covered by a rule nor archived."""
    page = {"items": items}
    annotate(db, owner, login, folder, validity, page)
    return [item for item in items if not item.get("ignored") and not item.get("document_id")]


def remember(db, owner, key, pdf):
    digest = hashlib.sha256(pdf).hexdigest()
    if not available(db):
        return archived(db, owner, [digest]).get(digest)
    db.execute(text("""
        INSERT INTO mail_state (owner_id, key, digest) VALUES (:owner, :key, :digest)
        ON CONFLICT (owner_id, key) DO UPDATE SET digest = excluded.digest
    """), dict(owner=owner, key=key, digest=digest))
    match = archived(db, owner, [digest]).get(digest)
    db.commit()
    return match


def update(db, owner, keys, ignored, last_uid):
    if last_uid is not None:
        db.execute(text("""
            INSERT INTO mail_state (owner_id, key, last_uid) VALUES (:owner, :key, :uid)
            ON CONFLICT (owner_id, key) DO UPDATE
            SET last_uid = greatest(mail_state.last_uid, excluded.last_uid)
        """), dict(owner=owner, key=keys[0], uid=last_uid))
    else:
        db.execute(text("""
            INSERT INTO mail_state (owner_id, key, ignored) VALUES (:owner, :key, :ignored)
            ON CONFLICT (owner_id, key) DO UPDATE SET ignored = excluded.ignored
        """), [dict(owner=owner, key=key, ignored=ignored) for key in keys])
    db.commit()
