"""Read-only iCloud attachment browser. Never fetch the message body for listing."""
import base64
import imaplib
import os
import re
import ssl
from contextlib import contextmanager
from email import policy
from email.errors import MessageError
from email.message import EmailMessage
from email.parser import BytesHeaderParser

PAGE = 100
MAX_BYTES = 25 * 1024 * 1024
TOKEN = re.compile(rb'"((?:[^"\\]|\\.)*)"|([()])|([^()"\s]+)')


def configured(owner):
    return str(owner) == os.getenv("ICLOUD_OWNER_ID") and bool(
        os.getenv("ICLOUD_LOGIN") and os.getenv("ICLOUD_APP_PASSWORD")
    )


def checked(result):
    status, data = result
    if status != "OK":
        raise imaplib.IMAP4.error("IMAP request failed")
    return data


class LoginRejected(Exception):
    pass


def folder_label(name):
    # IMAP modified UTF-7 uses UTF-16BE with a modified base64 alphabet.
    def decode(match):
        value = match[1]
        if not value:
            return "&"
        try:
            return base64.b64decode(value + "===", altchars=b"+,").decode("utf-16-be")
        except ValueError:
            return match[0]

    return re.sub(r"&([A-Za-z0-9+,]*)-", decode, name)


def folders(client):
    result = {}
    excluded = {br"\noselect", br"\nonexistent", br"\sent", br"\trash", br"\junk",
                br"\drafts", br"\all", br"\flagged", br"\important"}
    for row in checked(client.list('""', '*')):
        head = row[0] if isinstance(row, tuple) else row
        match = re.match(rb'^\(([^)]*)\)\s+(?:"(?:\\.|[^"])*"|NIL)\s+(.+)$', head or b"")
        if not match or excluded.intersection(match[1].lower().split()):
            continue
        raw = match[2]
        if isinstance(row, tuple):
            raw = row[1]
        elif raw.startswith(b'"') and raw.endswith(b'"'):
            raw = re.sub(rb'\\(.)', rb'\1', raw[1:-1])
        if not re.fullmatch(rb'[ -~]{1,1024}', raw):
            continue
        name = raw.decode("ascii")
        if name.lower() in {"inbox", "sent messages", "deleted messages", "junk", "drafts", "notes"}:
            continue
        result[name] = folder_label(name)
    return [{"folder": key, "label": label} for key, label in result.items()]


def select_folder(client, folder):
    if not re.fullmatch(r'[ -~]{1,1024}', folder):
        raise ValueError
    quoted = '"' + folder.replace('\\', '\\\\').replace('"', '\\"') + '"'
    checked(client.select("INBOX" if folder == "INBOX" else quoted, readonly=True))
    return int(client.response("UIDVALIDITY")[1][0])


@contextmanager
def mailbox(login, password, folder="INBOX"):
    with imaplib.IMAP4_SSL("imap.mail.me.com", 993, ssl_context=ssl.create_default_context(), timeout=15) as client:
        try:
            client.login(login, password)
        except imaplib.IMAP4.abort:
            raise
        except imaplib.IMAP4.error:
            raise LoginRejected from None
        yield client, select_folder(client, folder)


def structures(data):
    # imaplib splits a FETCH record at each literal, e.g. a UTF-8 filename.
    prefix = b""
    for record in data:
        if isinstance(record, tuple):
            head, literal = record
            prefix += head.rsplit(b"{", 1)[0] + b'"' + literal.replace(
                b"\\", b"\\\\").replace(b'"', b'\\"') + b'"'
            continue
        raw, prefix = prefix + (record or b""), b""
        if b"BODYSTRUCTURE" not in raw.upper():
            continue
        stack = [[]]
        for match in TOKEN.finditer(raw):
            quoted, bracket, atom = match.groups()
            if bracket == b"(":
                stack.append([])
            elif bracket == b")":
                group = stack.pop()
                stack[-1].append(group)
            elif quoted is not None:
                stack[-1].append(re.sub(rb"\\(.)", rb"\1", quoted).decode("utf8", "replace"))
            else:
                stack[-1].append(atom.decode("ascii", "replace"))
        fields = stack[0][1]
        attrs = dict(zip(fields[::2], fields[1::2]))
        if "BODYSTRUCTURE" in attrs:
            yield int(attrs["UID"]), attrs["BODYSTRUCTURE"]


def pdf_parts(node, path=""):
    if not isinstance(node, list) or not node:
        return
    if isinstance(node[0], list):
        for index, child in enumerate(node, 1):
            if not isinstance(child, list):
                break
            yield from pdf_parts(child, f"{path}.{index}" if path else str(index))
        return
    if len(node) < 7 or not all(isinstance(value, str) for value in node[:2]):
        return
    kind = "/".join(node[:2]).lower()
    if kind == "message/rfc822" and len(node) > 8 and isinstance(node[8], list) and node[8]:
        yield from pdf_parts(node[8], path if isinstance(node[8][0], list) else (path or "1") + ".1")
        return
    params = node[2]
    disposition = next((v for v in node[7:] if isinstance(v, list) and len(v) == 2
                        and isinstance(v[1], list) and str(v[0]).lower() in ("attachment", "inline")), None)
    meta = EmailMessage()
    for values, key in [(params, "name"), (disposition[1] if disposition else None, "filename")]:
        if isinstance(values, list):
            pairs = zip(values[::2], values[1::2])
            attrs = [f'{k}="{v.replace(chr(34), "")}"' for k, v in pairs
                     if re.fullmatch(key + r"(?:\*\d*)?\*?", k, re.I)]
            if attrs:
                try:
                    meta["Content-Disposition" if key == "filename" else "Content-Type"] = (
                        "attachment" if key == "filename" else "application/octet-stream"
                    ) + "; " + "; ".join(attrs)
                except (MessageError, ValueError, IndexError):
                    # A broken filename must not prevent a valid application/pdf from being listed.
                    continue
    name = re.sub(r"[/\\\x00-\x1f]", "_", meta.get_filename() or "Anhang")[:200]
    if name.lower().endswith(".pdf") or kind == "application/pdf":
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        yield path or "1", name, node[5], int(node[6])


def browse(client, before):
    ids = sorted((int(x) for x in checked(client.uid("SEARCH", None, "UNDELETED"))[0].split()
                  if not before or int(x) < before), reverse=True)
    items = listing(client, ids[:PAGE])
    return dict(highest_uid=ids[0] if ids else 0, items=items, before=ids[PAGE-1] if len(ids) > PAGE else None)


def since(client, last_uid):
    """PDF attachments of messages newer than the visit cursor (at most one page)."""
    # "N:*" always answers with the highest UID, even when it is lower than N.
    found = checked(client.uid("SEARCH", None, f"UID {int(last_uid) + 1}:* UNDELETED"))[0].split()
    ids = sorted((int(x) for x in found if int(x) > last_uid), reverse=True)
    return listing(client, ids[:PAGE])


def listing(client, ids):
    items = []
    if ids:
        batch = ",".join(map(str, ids))
        for uid, tree in structures(checked(client.uid("FETCH", batch, "(UID BODYSTRUCTURE)"))):
            for part, name, _, size in pdf_parts(tree):
                items.append(dict(uid=uid, part=part, name=name, encoded_size=size))
    if items:
        hits = ",".join({str(item["uid"]) for item in items})
        headers = {}
        rows = checked(client.uid("FETCH", hits, "(UID BODY.PEEK[HEADER.FIELDS (FROM DATE SUBJECT)]<0.16384>)"))
        for index, row in enumerate(rows):
            if isinstance(row, tuple):
                # Some servers return UID after the header literal.
                tail = rows[index + 1] if index + 1 < len(rows) else b""
                match = re.search(rb"\bUID (\d+)", row[0] + (tail if isinstance(tail, bytes) else b""))
                if not match:
                    continue
                uid = int(match[1])
                msg = BytesHeaderParser(policy=policy.default).parsebytes(row[1])
                headers[uid] = {}
                for field, attr in (("From", "sender"), ("Subject", "subject"), ("Date", "date")):
                    try:
                        headers[uid][attr] = str(msg.get(field, ""))
                    except (MessageError, ValueError, IndexError, TypeError):
                        continue
        for item in items:
            item.update(headers.get(item["uid"], {}))
    return sorted(items, key=lambda x: -x["uid"])


def download(client, uid, section):
    rows = checked(client.uid("FETCH", str(uid), "(UID BODYSTRUCTURE)"))
    for found, tree in structures(rows):
        if found != uid:
            continue
        for part, _, encoding, size in pdf_parts(tree):
            if part != section:
                continue
            if size > MAX_BYTES * 2:
                raise ValueError
            result = checked(client.uid("FETCH", str(uid), f"(BODY.PEEK[{part}]<0.{size+1}>)"))
            raw = next((r[1] for r in result if isinstance(r, tuple)), b"")
            msg = EmailMessage()
            msg["Content-Transfer-Encoding"] = encoding
            msg.set_payload(raw)
            pdf = msg.get_payload(decode=True)
            if len(raw) != size or len(pdf) > MAX_BYTES or not pdf.startswith(b"%PDF-"):
                raise ValueError
            return pdf
    raise LookupError
