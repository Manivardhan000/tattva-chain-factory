"""Single local entry point. Run without arguments for a seeded workspace."""
import argparse
import os
from pathlib import Path
import uvicorn
from app import create_app
from ledger import STAGES

def seed(ledger):
    samples = [
        ("Nilgiri single-origin tea","Food & drink",3,["Coonoor","Kotagiri","Coimbatore","Hyderabad"]),
        ("Loop cotton overshirt","Apparel",2,["Warangal","Tiruppur","Hyderabad"]),
        ("Terra ceramic vessel","Home goods",1,["Jaipur","Khurja"]),
        ("Cirrus audio module","Electronics",5,["Pune","Bengaluru","Chennai","Kochi","Kochi","Aluva"]),
        ("Kaveri linen throw","Home goods",0,["Mysuru"])]
    notes = ["Source batch registered.","Assembly and quality inspection complete.","Shipment handed to distribution.","Retail intake recorded.","Customer usage recorded with consent.","Recovery and recycling recorded."]
    actors = ["Sourcing team","Production team","Logistics team","Store team","Service team","Recovery team"]
    for name,category,end,places in samples:
        pid,head=None,None
        for i in range(end+1):
            b=ledger.append(dict(product=pid,name=name,category=category,stage=i,location=places[i],actor=actors[i],note=notes[i]),head)
            pid,head=b["product"],b["hash"]

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--replica",action="store_true",help="Mirror the local writer on port 8001")
    parser.add_argument("--empty",action="store_true",help="Skip demo records on first startup")
    args=parser.parse_args()
    here=Path(__file__).resolve().parent
    if args.replica:
        import json
        from urllib.request import urlopen
        os.environ["UPSTREAM"]="http://127.0.0.1:8000"
        os.environ["DATA_DIR"]=str(here/"replica-data")
        try:
            with urlopen(os.environ["UPSTREAM"]+"/api/blocks?after=0",timeout=4) as r:
                os.environ["TRUSTED_KEY"]=json.load(r)["authority"]
        except OSError:
            parser.exit(1,"Start python run.py in another terminal first.\n")
    app=create_app()
    ledger=app.state.ledger
    if ledger.signer:
        if not args.empty and not ledger.all():
            seed(ledger)
        key=os.getenv("OPERATOR_KEY") or (ledger.root/"operator.key").read_text()
        print(f"Local operator key (keep private): {key}",flush=True)
    port=8001 if args.replica else 8000
    print(f"Open http://127.0.0.1:{port}",flush=True)
    uvicorn.run(app,host="127.0.0.1",port=port)
