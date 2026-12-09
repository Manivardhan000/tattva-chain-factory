import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from openpyxl import load_workbook
from app import make_app
from test_tattva import serving

class FactoryDrill(unittest.TestCase):
    def setUp(self):
        folder=self.enterContext(tempfile.TemporaryDirectory())
        self.app=make_app(folder,"chief")
        self.url=self.enterContext(serving(self.app))
    def call(self,path="",data=None,key="chief",method=None,status=200):
        raw=data if isinstance(data,bytes) else json.dumps(data).encode() if data is not None else None
        req=Request(self.url+"/api/factory"+path,data=raw,method=method,headers={"X-Factory-Key":key,"Content-Type":"application/json"})
        try:r=urlopen(req)
        except HTTPError as e:r=e
        with r:
            body=r.read()
            self.assertEqual(r.status,status,body[:300])
            return json.loads(body) if "application/json" in r.headers.get("Content-Type","") else body
    def event(self,kind,**fields):
        return self.call("/events",dict(kind=kind,**fields))
    def seed(self):
        with open(Path(__file__).parent/"examples/Factory-drill.xlsx","rb") as f:self.call("/import",f.read())
    def test_full_recall(self):
        self.seed()
        self.event("release",code="MAS-01",evidence="QC passed")
        self.event("shipment",code="DEL-1",batch="MAS-01",distributor="Dealer A",contact="Demo contact",quantity=20)
        self.assertEqual(len(self.call("/trace/MAS-01")["upstream"]),2)
        report=self.call("/trace/CH-17")
        self.assertEqual([r["remaining"] for r in report["affected"]],[1000,40,40])
        self.assertEqual(len(report["shipments"]),1)
        self.event("recall",code="R-1",source="CH-17",reason="Supplier warning")
        self.event("followup",code="R-1",shipment="DEL-1",returned_total=8,note="Dealer confirmed")
        self.call("/events",dict(kind="shipment",code="S-2",batch="MAS-01",distributor="Other",contact="Demo",quantity=1),status=409)
        self.call("/events",dict(kind="followup",code="R-1",shipment="DEL-1",returned_total=21,note="Excess"),status=409)
        self.assertEqual(self.call("/audit")["events"],8)
        with urlopen(self.url+"/batch/MAS-01") as r:
            public=r.read()
            self.assertIn(b"On hold",public)
            self.assertNotIn(b"Dealer A",public)
        self.assertIn(b"<svg",self.call("/label/MAS-01"))
    def test_staff_documents_and_revocation(self):
        self.call(key="",status=401)
        staff=self.call("/staff",{"name":"quality-1","role":"quality"})["key"]
        self.call("/events",dict(kind="receipt",code="A",item="Test",supplier="Test",quantity=10),key=staff,status=403)
        self.seed()
        blob=b"%PDF-1.4\nmock test bytes"
        h=self.call("/documents",blob,key=staff)["hash"]
        self.call("/events",dict(kind="release",code="MAS-01",evidence="QA-55",document_hash=h),key=staff)
        self.assertEqual(self.call("/documents/"+h,key=staff),blob)
        self.assertEqual(self.call("/trace/MAS-01")["affected"][0]["approved_by"],"quality-1")
        self.call("/staff/quality-1",method="DELETE")
        self.call(key=staff,status=401)
    def test_import_rollback(self):
        w=load_workbook(io.BytesIO(self.call("/template")))
        w['Purchases'].append(['A','Leaf','Farm',20])
        w['Production'].append(['C','Tea',3,'A',21])
        buf=io.BytesIO();w.save(buf)
        self.call("/import",buf.getvalue(),status=409)
        self.assertEqual(self.call()["lots"],[])
    def test_corruption_blocks_operations(self):
        self.seed()
        with self.app.state.ledger.connect() as db:db.execute("UPDATE factory_events SET hash='corrupt' WHERE seq=2")
        self.call("/audit",status=409)
        self.call(status=409)
