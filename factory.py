"""Factory records are derived from a separate signed stream on the writer."""
import base64
import hashlib
import hmac
import os
import html
import io
import json
import secrets
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal
from fastapi import APIRouter, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter
from openpyxl import Workbook, load_workbook
from reportlab.graphics.barcode.qr import QrCodeWidget
from zipfile import ZipFile

Code=Annotated[str,StringConstraints(strip_whitespace=True,pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,59}$")]
Text=Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=250)]
Qty=Annotated[int,Field(gt=0,le=1_000_000_000)]
Role=Literal["production","quality","dispatch","viewer"]
class Entry(BaseModel):
    model_config=ConfigDict(extra="forbid")
class Receipt(Entry):
    kind:Literal["receipt"]
    code:Code
    item:Text
    supplier:Text
    quantity:Qty
class Input(Entry):
    code:Code
    quantity:Qty
class Batch(Entry):
    kind:Literal["batch"]
    code:Code
    item:Text
    quantity:Qty
    inputs:list[Input]=Field(min_length=1,max_length=100)
class Release(Entry):
    kind:Literal["release"]
    code:Code
    evidence:Text
    document_hash:Annotated[str,Field(pattern="^[a-f0-9]{64}$")]|None=None
class Shipment(Entry):
    kind:Literal["shipment"]
    code:Code
    batch:Code
    distributor:Text
    contact:Text
    quantity:Qty
class Recall(Entry):
    kind:Literal["recall"]
    code:Code
    source:Code
    reason:Text
class Followup(Entry):
    kind:Literal["followup"]
    code:Code
    shipment:Code
    returned_total:Annotated[int,Field(ge=0)]
    note:Text
class Staff(Entry):
    name:Code
    role:Role
Operation=Annotated[Receipt|Batch|Release|Shipment|Recall|Followup,Field(discriminator="kind")]
access={"receipt":"production","batch":"production","release":"quality","shipment":"dispatch","recall":"quality","followup":"quality"}
def reject(message):
    raise HTTPException(409,message)
def allowed(role,needed):
    if role not in ("admin",needed):
        raise HTTPException(403,"This action requires "+needed+" access")
def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()
def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False)

class Inventory:
    def __init__(self):
        self.lots={}
        self.shipments={}
        self.recalls={}
    def trace(self,code):
        if code not in self.lots:raise HTTPException(404,"Unknown lot or batch")
        upstream=set()
        affected={code}
        for lot in reversed(list(self.lots.values())):
            if lot["code"]==code or lot["code"] in upstream:
                upstream.update(i["code"] for i in lot.get("inputs",[]))
        for lot in self.lots.values():
            if any(i["code"] in affected for i in lot.get("inputs",[])):
                affected.add(lot["code"])
        return dict(upstream=[l for k,l in self.lots.items() if k in upstream],affected=[l for k,l in self.lots.items() if k in affected],shipments=[s for s in self.shipments.values() if s["batch"] in affected])
    def apply(self,op,actor):
        o=op.model_dump()
        code=op.code
        if isinstance(op,(Receipt,Batch)):
            if code in self.lots:reject("Lot or batch ID already exists")
            if isinstance(op,Batch):
                seen=set()
                for i in op.inputs:
                    lot=self.lots.get(i.code)
                    if i.code in seen or not lot or lot["held"] or lot["remaining"]<i.quantity:
                        reject("Duplicate, unknown, held or insufficient input lot: "+i.code)
                    if lot["kind"]=="batch" and not lot["released"]:reject("Input batch needs quality release")
                    seen.add(i.code)
                for i in op.inputs:self.lots[i.code]["remaining"]-=i.quantity
            self.lots[code]=dict(o,remaining=op.quantity,held=False,released=False)
        elif isinstance(op,Release):
            lot=self.lots.get(code)
            if not lot or lot["kind"]!="batch" or lot["held"] or lot["released"]:reject("Select an unreleased batch without a hold")
            lot.update(released=True,evidence=op.evidence,approved_by=actor,document_hash=op.document_hash)
        elif isinstance(op,Shipment):
            lot=self.lots.get(op.batch)
            if code in self.shipments or not lot or not lot["released"] or lot["held"] or lot["remaining"]<op.quantity:reject("Check shipment ID, quality release, hold and available stock")
            lot["remaining"]-=op.quantity
            self.shipments[code]=dict(o,returned=0,acknowledgements={})
        elif isinstance(op,Recall):
            if code in self.recalls:reject("Recall ID already exists")
            exposure=self.trace(op.source)
            for lot in exposure["affected"]:lot["held"]=True
            self.recalls[code]=dict(o,shipments=[s["code"] for s in exposure["shipments"]])
        elif isinstance(op,Followup):
            r=self.recalls.get(code)
            if not r or op.shipment not in r["shipments"]:reject("Shipment is outside this recall")
            s=self.shipments[op.shipment]
            if not s["returned"]<=op.returned_total<=s["quantity"]:reject("Returned total must be cumulative and within shipped quantity")
            s["returned"]=op.returned_total
            s["acknowledgements"][code]=dict(note=op.note,recorded_by=actor)

adapter=TypeAdapter(Operation)
def factory_routes(ledger,admin):
    router=APIRouter()
    with closing(ledger.connect()) as db:
        db.executescript("""CREATE TABLE IF NOT EXISTS staff(name TEXT PRIMARY KEY, role TEXT, token TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS documents(hash TEXT PRIMARY KEY, body BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS factory_events(seq INTEGER PRIMARY KEY, payload TEXT NOT NULL, hash TEXT NOT NULL, signature TEXT NOT NULL);""")
    def auth(db,key):
        if key and admin and hmac.compare_digest(key.encode(),admin.encode()):return "administrator","admin"
        row=db.execute("SELECT name, role FROM staff WHERE token=?",(digest(key or ""),)).fetchone()
        if not row:raise HTTPException(401,"Enter your factory access key")
        return row
    def verified_rows(db):
        prev="0"*64
        for index,(seq,p,h,sig) in enumerate(db.execute("SELECT * FROM factory_events ORDER BY seq"),1):
            try:
                row=json.loads(p)
                if seq!=index or row["seq"]!=seq or row["previous"]!=prev or digest(p)!=h:
                    raise ValueError("Broken event link")
                ledger.verify_key.verify(base64.b64decode(sig),bytes.fromhex(h))
            except Exception as exc:
                raise HTTPException(409,f"Integrity check failed at event {seq}") from exc
            prev=h
            yield row,h
    def read(db):
        inv=Inventory()
        for row,_ in verified_rows(db):
            inv.apply(adapter.validate_python(row["operation"]),row["actor"])
        return inv
    def write(db,inv,op,actor,role):
        allowed(role,access[op.kind])
        if isinstance(op,Release) and op.document_hash and not db.execute("SELECT 1 FROM documents WHERE hash=?",(op.document_hash,)).fetchone():reject("Unknown evidence document")
        inv.apply(op,actor)
        prev=db.execute("SELECT seq,hash FROM factory_events ORDER BY seq DESC LIMIT 1").fetchone() or (0,"0"*64)
        payload=canonical(dict(seq=prev[0]+1,previous=prev[1],utc=datetime.now(timezone.utc).isoformat(),actor=actor,operation=op.model_dump()))
        head=digest(payload)
        sig=base64.b64encode(ledger.signer.sign(bytes.fromhex(head))).decode()
        db.execute("INSERT INTO factory_events VALUES(?,?,?,?)",(prev[0]+1,payload,head,sig))
    @router.get("/factory")
    def page():return FileResponse(Path(__file__).parent/"static/factory.html")
    @router.get("/api/factory")
    def dashboard(x_factory_key:str=Header(default="")):
        with closing(ledger.connect()) as db:
            actor,role=auth(db,x_factory_key)
            inv=read(db)
            return dict(actor=actor,role=role,lots=list(inv.lots.values()),shipments=list(inv.shipments.values()),recalls=list(inv.recalls.values()))
    @router.post("/api/factory/events")
    def record(op:Operation,x_factory_key:str=Header(default="")):
        with closing(ledger.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            actor,role=auth(db,x_factory_key)
            write(db,read(db),op,actor,role)
        return {"saved":True}
    @router.get("/api/factory/trace/{code}")
    def trace(code:str,x_factory_key:str=Header(default="")):
        with closing(ledger.connect()) as db:
            auth(db,x_factory_key)
            return read(db).trace(code)
    @router.post("/api/factory/staff")
    def staff(member:Staff,x_factory_key:str=Header(default="")):
        with closing(ledger.connect()) as db,db:
            _,role=auth(db,x_factory_key)
            allowed(role,"admin")
            if member.name.lower()=="administrator":reject("Reserved account name")
            token=secrets.token_urlsafe(32)
            if db.execute("INSERT OR IGNORE INTO staff VALUES(?,?,?)",(member.name,member.role,digest(token))).rowcount!=1:reject("Name already exists")
            return {"key":token}
    @router.delete("/api/factory/staff/{name}")
    def revoke(name:str,x_factory_key:str=Header(default="")):
        with closing(ledger.connect()) as db,db:
            _,role=auth(db,x_factory_key)
            allowed(role,"admin")
            if not db.execute("UPDATE staff SET token=NULL WHERE name=? AND token IS NOT NULL",(name,)).rowcount:raise HTTPException(404,"Unknown staff account")
            return {"revoked":name}
    @router.get("/api/factory/audit")
    def audit(x_factory_key:str=Header(default="")):
        with closing(ledger.connect()) as db:
            auth(db,x_factory_key)
            prev="0"*64
            count=0
            for _,prev in verified_rows(db):
                count+=1
            return dict(events=count,head=prev,authority=ledger.public)
    @router.post("/api/factory/documents")
    async def document(request:Request,x_factory_key:str=Header(default="")):
        with closing(ledger.connect()) as db,db:
            _,role=auth(db,x_factory_key)
            allowed(role,"quality")
            buf=bytearray()
            async for chunk in request.stream():
                buf.extend(chunk)
                if len(buf)>3_000_000:raise HTTPException(413,"PDF limit is 3 MB")
            if not buf.startswith(b"%PDF-"):raise HTTPException(422,"Choose a PDF")
            h=hashlib.sha256(buf).hexdigest()
            db.execute("INSERT OR IGNORE INTO documents VALUES(?,?)",(h,bytes(buf)))
            return {"hash":h}
    @router.get("/api/factory/documents/{h}")
    def download_document(h:str,x_factory_key:str=Header(default="")):
        with closing(ledger.connect()) as db:
            auth(db,x_factory_key)
            row=db.execute("SELECT body FROM documents WHERE hash=?",(h,)).fetchone()
            if not row:raise HTTPException(404,"Unknown document")
            if hashlib.sha256(row[0]).hexdigest()!=h:reject("Document integrity check failed")
            return Response(row[0],media_type="application/pdf",headers={"Content-Disposition":"attachment; filename=quality-report.pdf"})
    @router.get("/batch/{code}")
    def public_batch(code:str):
        with closing(ledger.connect()) as db:
            lot=read(db).lots.get(code)
            if not lot:raise HTTPException(404,"Unknown batch")
            status="On hold" if lot["held"] else ("Quality released" if lot["released"] else "Registered")
            return Response('<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/static/style.css"><main><section class="panel"><small>Tattva Chain · Batch passport</small><h1>'+html.escape(lot["item"])+'</h1><p>'+html.escape(code)+'</p><strong>'+status+'</strong></section></main>',media_type="text/html")
    @router.get("/api/factory/label/{code}")
    def label(code:Code,request:Request):
        public_batch(code)
        url=(os.getenv("PUBLIC_BASE_URL") or str(request.base_url)).rstrip("/")+"/batch/"+code
        qr=QrCodeWidget(url)
        qr.qr.make()
        cells=qr.qr.modules
        n=len(cells)+8
        path="".join(f"M{x+4},{y+4}h1v1h-1z" for y,row in enumerate(cells) for x,dark in enumerate(row) if dark)
        return Response(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" shape-rendering="crispEdges"><rect width="100%" height="100%" fill="white"/><path d="{path}"/></svg>',media_type="image/svg+xml")
    sheets={"Purchases":["code","item","supplier","quantity"],"Production":["code","item","quantity","input_code","input_quantity"],"Dispatch":["code","batch","distributor","contact","quantity"]}
    @router.get("/api/factory/template")
    def template():
        wb=Workbook()
        wb.remove(wb.active)
        for title,cols in sheets.items():wb.create_sheet(title).append(cols)
        buf=io.BytesIO()
        wb.save(buf)
        return Response(buf.getvalue(),media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    @router.post("/api/factory/import")
    async def upload(request:Request,x_factory_key:str=Header(default="")):
        with closing(ledger.connect()) as db,db:
            actor,role=auth(db,x_factory_key)
            raw=bytearray()
            async for chunk in request.stream():
                raw.extend(chunk)
                if len(raw)>2_000_000:raise HTTPException(413,"Maximum workbook size is 2 MB")
            try:
                with ZipFile(io.BytesIO(raw)) as archive:
                    if sum(i.file_size for i in archive.infolist())>12_000_000:raise ValueError("Workbook too large")
                wb=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
                ops=[]
                for title,cols in sheets.items():
                    ws=wb[title]
                    if ws.max_row and ws.max_row>2001:raise ValueError("Maximum 2000 rows per sheet")
                    rows=iter(ws.values)
                    if tuple(next(rows))!=tuple(cols):raise ValueError("Use the supplied headers in "+title)
                    batches={}
                    for idx,row in enumerate(rows,2):
                        if not any(v is not None for v in row):continue
                        d=dict(zip(cols,row))
                        if title=="Production":
                            inp=dict(code=d.pop("input_code"),quantity=d.pop("input_quantity"))
                            prior=batches.setdefault(d["code"],dict(kind="batch",**d,inputs=[]))
                            if any(prior[k]!=v for k,v in d.items()):raise ValueError("Inconsistent batch details")
                            prior["inputs"].append(inp)
                        else:ops.append(adapter.validate_python(dict(kind="receipt" if title=="Purchases" else "shipment",**d)))
                    ops.extend(adapter.validate_python(b) for b in batches.values())
            except Exception as exc:raise HTTPException(422,"Invalid workbook. Check the template, IDs and quantities.") from exc
            if not ops:reject("Workbook has no records")
            db.execute("BEGIN IMMEDIATE")
            inv=read(db)
            for op in ops:write(db,inv,op,actor,role)
            return {"imported":len(ops)}
    return router
