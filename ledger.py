"""Signed blocks, lifecycle rules and transactional storage."""
import base64
import hashlib
import json
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

STAGES = ["Raw materials", "Manufacturing", "Distribution", "Retail", "Customer usage", "End-of-life"]
ZERO = "0" * 64
FIELDS = ("height", "previous", "product", "name", "category", "stage", "location", "actor", "note", "time")
CATEGORIES = ["Apparel", "Electronics", "Food & drink", "Home goods", "Other"]

def encoded(raw):
    return base64.b64encode(raw).decode()

def body(block):
    return json.dumps({k:block[k] for k in FIELDS}, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()

class LedgerConnection(sqlite3.Connection):
    """Finish the transaction and release the database file on context exit."""

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


class Ledger:
    def __init__(self, root, trusted=None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "ledger.sqlite3"
        self.signer = None
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE IF NOT EXISTS settings (k TEXT PRIMARY KEY, v TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS blocks (height INTEGER PRIMARY KEY, product TEXT NOT NULL, entry TEXT NOT NULL)")
            db.execute("CREATE INDEX IF NOT EXISTS by_product ON blocks(product,height)")
            db.execute("BEGIN IMMEDIATE")
            def setting(k, value):
                db.execute("INSERT OR IGNORE INTO settings VALUES (?,?)", (k,value))
                return db.execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()[0]
            if trusted:
                self.public = trusted
            else:
                raw = setting("signer", encoded(Ed25519PrivateKey.generate().private_bytes_raw()))
                self.signer = Ed25519PrivateKey.from_private_bytes(base64.b64decode(raw))
                self.public = encoded(self.signer.public_key().public_bytes_raw())
            if setting("authority", self.public) != self.public or setting("mode", "writer" if self.signer else "replica") != ("writer" if self.signer else "replica"):
                raise ValueError("This database belongs to another authority or node type")
        self.verify_key = Ed25519PublicKey.from_public_bytes(base64.b64decode(self.public, validate=True))

    def connect(self):
        return sqlite3.connect(self.path, timeout=20, factory=LedgerConnection)

    @staticmethod
    def rows(db, product=None):
        query, args = ("SELECT entry FROM blocks ORDER BY height", ()) if product is None else ("SELECT entry FROM blocks WHERE product=? ORDER BY height",(product,))
        return [json.loads(r[0]) for r in db.execute(query,args)]

    def all(self):
        with self.connect() as db:
            return self.rows(db)

    def validate(self, b, height, previous, prior):
        if b["height"] != height or b["previous"] != previous:
            raise ValueError("Broken block link")
        digest = hashlib.sha256(body(b)).hexdigest()
        if digest != b["hash"]:
            raise ValueError("Changed block content")
        try:
            self.verify_key.verify(base64.b64decode(b["signature"],validate=True),bytes.fromhex(digest))
        except InvalidSignature as exc:
            raise ValueError("Invalid authority signature") from exc
        stage = 0 if prior is None else prior["stage"] + 1
        if b["stage"] != stage or stage >= len(STAGES):
            raise ValueError("Invalid lifecycle transition")
        if prior and (b["name"],b["category"]) != (prior["name"],prior["category"]):
            raise ValueError("Product identity changed")

    def audit(self):
        latest, previous = {}, ZERO
        for height, b in enumerate(self.all(),1):
            try:
                self.validate(b,height,previous,latest.get(b["product"]))
            except (ValueError,TypeError,KeyError) as exc:
                return {"ok":False,"height":height,"error":str(exc)}
            previous = b["hash"]
            latest[b["product"]] = b
        return {"ok":True,"height":height if latest else 0,"head":previous,"authority":self.public}

    def append(self, fields, expected=None):
        if not self.signer:
            raise ValueError("Replica is read only")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            last = db.execute("SELECT entry FROM blocks ORDER BY height DESC LIMIT 1").fetchone()
            tail = json.loads(last[0]) if last else {}
            pid = fields.get("product") or ("TC-" + secrets.token_hex(5).upper())
            history = self.rows(db,pid)
            prior = history[-1] if history else None
            if expected is not None and (not prior or expected != prior["hash"]):
                raise ValueError("History changed. Reopen the passport and try again.")
            b = dict(fields,product=pid, height=tail.get("height",0)+1, previous=tail.get("hash",ZERO), time=datetime.now(timezone.utc).isoformat(timespec="microseconds"))
            if prior:
                b.update(name=prior["name"], category=prior["category"])
            b["hash"] = hashlib.sha256(body(b)).hexdigest()
            b["signature"] = encoded(self.signer.sign(bytes.fromhex(b["hash"])))
            self.validate(b,b["height"],b["previous"],prior)
            db.execute("INSERT INTO blocks VALUES (?,?,?)",(b["height"],pid,json.dumps(b)))
            return b

    def import_batch(self, blocks):
        if self.signer:
            raise ValueError("Writer cannot import replica blocks")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            tail = db.execute("SELECT entry FROM blocks ORDER BY height DESC LIMIT 1").fetchone()
            last = json.loads(tail[0]) if tail else {}
            for b in blocks:
                history = self.rows(db,b["product"])
                self.validate(b,last.get("height",0)+1,last.get("hash",ZERO),history[-1] if history else None)
                db.execute("INSERT INTO blocks VALUES (?,?,?)",(b["height"],b["product"],json.dumps(b)))
                last = b
