"""Run with python -m unittest -v. No running server required."""
import concurrent.futures
import json
import socket
import sqlite3
import tempfile
import threading
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import uvicorn
from app import make_app
from ledger import Ledger

@contextmanager
def serving(app):
    sock=socket.socket()
    sock.bind(("127.0.0.1",0))
    port=sock.getsockname()[1]
    server=uvicorn.Server(uvicorn.Config(app,log_level="error"))
    thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
    thread.start()
    for _ in range(300):
        if server.started:break
        time.sleep(.01)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit=True
        thread.join(5)

class Flow(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.app=make_app(self.root/"writer","secret")
        self.url=self.enterContext(serving(self.app))
        self.info={"name":"Test tea","category":"Food & drink","actor":"Farm","location":"Coonoor","note":"Picked"}
    def req(self,path,payload=None,key="secret"):
        req=Request(self.url+path,data=json.dumps(payload).encode() if payload is not None else None,headers={"Content-Type":"application/json","X-Operator-Key":key})
        try:
            with urlopen(req) as r:
                return r.status, r.read().decode()
        except HTTPError as e:
            return e.code,e.read().decode()
    def add(self):
        status,body=self.req("/api/products",self.info)
        self.assertEqual(status,201)
        return json.loads(body)
    def step(self,b,stage):
        return self.req("/api/products/"+b["product"]+"/events",dict(stage=stage,expected=b["hash"],location="Factory",actor="Team",note="Checked"))
    def test_complete_journey(self):
        b=self.add()
        for stage in range(1,6):
            status,body=self.step(b,stage)
            self.assertEqual(status,201)
            b=json.loads(body)
        self.assertEqual(len(json.loads(self.req("/api/products/"+b["product"])[1])),6)
        self.assertEqual(self.step(b,5)[0],409)
        self.assertTrue(self.app.state.ledger.audit()["ok"])
    def test_auth_and_validation(self):
        self.assertEqual(self.req("/api/products",self.info,key="wrong")[0],401)
        self.assertEqual(self.req("/api/products",dict(self.info,name="  "))[0],422)
        self.assertEqual(self.req("/api/products/MISSING")[0],404)
    def test_stale_and_parallel_updates(self):
        b=self.add()
        self.assertEqual(self.step(b,2)[0],409)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            statuses=list(pool.map(lambda _:self.step(b,1)[0],range(2)))
        self.assertEqual(sorted(statuses),[201,409])
    def test_qr_and_public_passport(self):
        b=self.add()
        self.assertIn("<svg",self.req("/api/products/"+b["product"]+"/qr.svg")[1])
        self.assertEqual(self.req("/p/"+b["product"])[0],200)
    def test_persistence(self):
        b=self.add()
        ledger=Ledger(self.root/"writer")
        self.assertEqual(ledger.audit()["head"],b["hash"])
        self.assertEqual(ledger.public,self.app.state.ledger.public)
    def test_tampering(self):
        b=self.add()
        ledger=self.app.state.ledger
        b["note"]="Altered"
        with ledger.connect() as db:
            db.execute("UPDATE blocks SET entry=?",(json.dumps(b),))
        self.assertFalse(json.loads(self.req("/api/verify")[1])["ok"])
    def test_replication_and_read_only(self):
        b=self.add()
        replica=make_app(self.root/"reader",None,self.url,self.app.state.ledger.public)
        replica.state.sync_once()
        with serving(replica) as replica_url:
            with urlopen(replica_url+"/api/verify") as r:
                self.assertEqual(json.load(r)["head"],b["hash"])
            writer=self.url
            try:
                self.url=replica_url
                self.assertEqual(self.req("/api/products",self.info)[0],403)
            finally:
                self.url=writer
        with self.app.state.ledger.connect() as db:
            db.execute("DELETE FROM blocks")
        with self.assertRaisesRegex(ValueError,"diverged"):
            replica.state.sync_once()
    def test_untrusted_batch_is_atomic(self):
        b=self.add()
        second=json.loads(self.step(b,1)[1])
        replica=Ledger(self.root/"reader",self.app.state.ledger.public)
        second["signature"]=b["signature"]
        with self.assertRaisesRegex(ValueError,"signature"):
            replica.import_batch([b,second])
        self.assertEqual(replica.all(),[])

if __name__=="__main__":
    unittest.main()
