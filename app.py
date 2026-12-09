import asyncio
import hmac
import json
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import quote
from typing import Annotated, Literal
from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from reportlab.graphics.barcode.qr import QrCodeWidget
from ledger import Ledger, STAGES, CATEGORIES

HERE = Path(__file__).resolve().parent
Short = Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=100)]
class Place(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location: Short
    actor: Short
    note: Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=500)]

class Product(Place):
    name: Short
    category: Literal["Apparel","Electronics","Food & drink","Home goods","Other"]

class Event(Place):
    stage: int = Field(ge=1,le=5)
    expected: str = Field(pattern="^[0-9a-f]{64}$")

def make_app(root, token=None, upstream=None, trusted=None):
    if bool(upstream) != bool(trusted):
        raise ValueError("Set both UPSTREAM and TRUSTED_KEY for a replica")
    ledger = Ledger(root,trusted)
    state = {"sync":"Waiting for first sync" if upstream else "Signing node"}
    def sync():
        after = ledger.audit()
        if not after["ok"]:
            raise ValueError("Replica failed its local audit")
        with urlopen(upstream.rstrip("/") + f'/api/blocks?after={after["height"]}',timeout=8) as r:
            page = json.load(r)
        if page["authority"] != trusted or page["previous"] != after["head"]:
            raise ValueError("Peer history diverged")
        ledger.import_batch(page["blocks"])
        state["sync"] = "Catching up" if len(page["blocks"]) == 100 else "In sync at last poll"
    async def poll():
        while True:
            try:
                await asyncio.to_thread(sync)
            except Exception as exc:
                state["sync"] = "Sync paused: " + type(exc).__name__
            await asyncio.sleep(5)
    @asynccontextmanager
    async def life(app):
        worker = asyncio.create_task(poll()) if upstream else None
        yield
        if worker:
            worker.cancel()
            try:
                await worker
            except asyncio.CancelledError:
                pass
    app = FastAPI(title="Tattva Chain",version="1.0",lifespan=life)
    app.state.ledger = ledger
    app.state.sync_once = sync
    def authorize(key):
        if upstream:
            raise HTTPException(403,"This replica is read only")
        if not token or not hmac.compare_digest((key or "").encode(),token.encode()):
            raise HTTPException(401,"Enter the operator key printed in your terminal or configured on the server.")
    def save(fields, expected=None):
        try:
            return ledger.append(fields,expected)
        except ValueError as exc:
            raise HTTPException(409,str(exc)) from exc
    @app.get("/api/workspace")
    def workspace():
        blocks = ledger.all()
        latest = {b["product"]:b for b in blocks}
        return dict(products=list(reversed(sorted(latest.values(),key=lambda b:b["height"]))),events=blocks[-8:][::-1],total=len(blocks),stages=STAGES,categories=CATEGORIES,authority=ledger.public,replica=bool(upstream),**state)
    @app.get("/api/blocks")
    def blocks(after:int=Query(default=0,ge=0)):
        with ledger.connect() as db:
            prev = db.execute("SELECT entry FROM blocks WHERE height=?", (after,)).fetchone()
            batch = [json.loads(r[0]) for r in db.execute("SELECT entry FROM blocks WHERE height>? ORDER BY height LIMIT 100",(after,))]
            return dict(blocks=batch,authority=ledger.public,previous=json.loads(prev[0])["hash"] if prev else ("0"*64 if after==0 else None))
    @app.get("/api/products/{pid}")
    def passport(pid:str):
        with ledger.connect() as db:
            history = ledger.rows(db,pid)
        if not history:
            raise HTTPException(404,"Product ID was not found")
        return history
    @app.post("/api/products",status_code=201)
    def register(data:Product,x_operator_key:str|None=Header(None)):
        authorize(x_operator_key)
        return save(dict(data.model_dump(),stage=0))
    @app.post("/api/products/{pid}/events",status_code=201)
    def advance(pid:str,data:Event,x_operator_key:str|None=Header(None)):
        authorize(x_operator_key)
        passport(pid)
        return save(dict(data.model_dump(exclude={"expected"}),product=pid),data.expected)
    @app.get("/api/verify")
    def verify():
        return ledger.audit()
    @app.get("/api/products/{pid}/qr.svg")
    def qr(pid:str,request:Request):
        passport(pid)
        base = os.environ.get("PUBLIC_BASE_URL") or str(request.base_url)
        widget = QrCodeWidget(base.rstrip("/")+"/p/"+quote(pid,safe=""))
        widget.qr.make()
        cells = widget.qr.modules
        size = len(cells)+8
        paths = "".join(f"M{x+4},{y+4}h1v1h-1z" for y,row in enumerate(cells) for x,dark in enumerate(row) if dark)
        return Response(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" shape-rendering="crispEdges"><rect width="100%" height="100%" fill="white"/><path d="{paths}"/></svg>',media_type="image/svg+xml")
    @app.get("/")
    @app.get("/p/{pid}")
    def home():
        return FileResponse(HERE/"static"/"index.html")
    app.mount("/static",StaticFiles(directory=HERE/"static"),name="static")
    if ledger.signer:
        from factory import factory_routes
        app.include_router(factory_routes(ledger,token))
    return app

def create_app():
    root = Path(os.getenv("DATA_DIR",HERE/"data"))
    upstream = os.getenv("UPSTREAM")
    key = os.getenv("OPERATOR_KEY")
    if not upstream and not key:
        root.mkdir(parents=True,exist_ok=True)
        path = root/"operator.key"
        if not path.exists():
            with open(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"w") as out:
                out.write(secrets.token_urlsafe(32))
        key = path.read_text().strip()
    return make_app(root,key,upstream,os.getenv("TRUSTED_KEY"))
