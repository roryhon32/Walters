"""Aquisição somente de arquivos públicos. Cache reproduzível por revisão e SHA."""
import gzip
import hashlib
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4

from ..config import ROOT

DATA = ROOT/"dados/mercados"
LEAGUES = ("E0","E1","E2","EC","I2","SP2")
SEASONS = ("2324","2425","2526")
REPO = "https://raw.githubusercontent.com/statsbomb/open-data"


def atomic(path, blob):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp = path.with_name(path.name+"."+uuid4().hex+".tmp")
    tmp.write_bytes(blob)
    os.replace(tmp,path)


def fetch(url):
    for i in range(3):
        try:
            with urlopen(Request(url,headers={"User-Agent":"FutebolPesquisaLocal/1.0"}),timeout=45) as r:
                return r.read()
        except OSError:
            if i == 2:
                raise
            time.sleep(i+1)


def item(url, name):
    path=DATA/name
    meta=path.with_name(path.name+".meta.json")
    if path.exists() and meta.exists():
        m=json.loads(meta.read_text(encoding="utf-8"))
        if m["url"]==url and m["sha256"]==hashlib.sha256(path.read_bytes()).hexdigest():
            return path
        raise ValueError("Cache diverge do manifesto: "+name)
    blob=fetch(url)
    if name.endswith(".gz"):
        json.loads(blob)
        blob=gzip.compress(blob,compresslevel=3,mtime=0)
    elif name.endswith(".csv") and b"HomeTeam" not in blob[:1000]:
        raise ValueError("CSV inesperado: "+url)
    atomic(path,blob)
    m=dict(url=url,sha256=hashlib.sha256(blob).hexdigest(),collected_at=datetime.now(timezone.utc).isoformat())
    atomic(meta,json.dumps(m,indent=2).encode())
    return path


def read_events(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def acquire():
    DATA.mkdir(parents=True,exist_ok=True)
    pin=DATA/"statsbomb_revision.txt"
    if not pin.exists():
        rev=json.loads(fetch("https://api.github.com/repos/statsbomb/open-data/commits/master"))["sha"]
        atomic(pin,rev.encode())
    base=f"{REPO}/{pin.read_text().strip()}"
    item(base+"/img/SB%20-%20Icon%20Lockup%20-%20Colour%20positive.png","sb/statsbomb.png")
    item(base+"/LICENSE.pdf","sb/LICENSE.pdf")
    jobs=[(f"https://football-data.co.uk/mmz4281/{s}/{c}.csv",f"fd/{s}/{c}.csv") for c in LEAGUES for s in SEASONS]
    comps=read_events(item(base+"/data/competitions.json","sb/competitions.json.gz"))
    for c in comps:
        if c["competition_name"]=="UEFA Euro" and c["season_name"] in ("2020","2024"):
            rel=f"matches/{c['competition_id']}/{c['season_id']}.json"
            matches=read_events(item(base+"/data/"+rel,f"sb/{c['season_name']}.json.gz"))
            for m in matches:
                for kind in ("events","lineups"):
                    rel=f"{kind}/{m['match_id']}.json"
                    jobs.append((base+"/data/"+rel,"sb/"+rel+".gz"))
    if not (DATA/"sb/2024.json.gz").is_file():
        raise ValueError("Competição UEFA Euro ausente no catálogo")
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i,_ in enumerate(pool.map(lambda pair:item(*pair),jobs),1):
            if i%25==0:
                print(f"{i}/{len(jobs)} arquivos conferidos",flush=True)
    return len(jobs)

if __name__=="__main__":
    print(acquire())
