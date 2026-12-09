import json
import os
from contextlib import closing
from uuid import uuid4
import pandas as pd
from .config import ROOT
from .fluxo import connect


def records(path):
    if not path.exists():
        return []
    return json.loads(pd.read_csv(path).to_json(orient="records",force_ascii=False))


def render(root):
    root = root.resolve()
    with closing(connect(root)) as db:
        db.execute("BEGIN IMMEDIATE")
        run = db.execute("SELECT stamp,report,mode FROM runs ORDER BY id DESC LIMIT 1").fetchone()
        configuration = db.execute("SELECT value FROM settings WHERE key='politica'").fetchone()
        cfg = json.loads(configuration[0]) if configuration else {}
        logs = db.execute("SELECT stamp,level,message FROM logs ORDER BY id DESC LIMIT 60").fetchall()
        captures = db.execute("SELECT kind,stamp,sha FROM snapshots WHERE id IN (SELECT max(id) FROM snapshots GROUP BY kind)").fetchall()
        payload = dict(run=run,config=cfg,logs=logs,sources=captures,bank=[],radar=[],ledger=[],mc=[],models=[],live=[])
        if run:
            path = root/"rodadas"/run[1]
            for name,file in (("bank","bancas"),("radar","radar"),("ledger","movimentos"),("live","metricas")):
                payload[name] = records(path/(file+".csv"))
        for policy,folder in (("Fixa","monte_carlo"),("Dinâmica","risco_dinamico")):
            for row in records(ROOT/"relatorios"/folder/"cenarios.csv"):
                row["politica"] = policy
                payload["mc"].append(row)
        payload["models"] = records(ROOT/f"relatorios/modelos_{cfg.get('competition','E1')}/metricas.csv")
        from .mercados.painel import payload as market_view
        payload["multi"] = market_view(root)
        template = (ROOT/"pesquisa/painel.html").read_text(encoding="utf-8")
        assets=ROOT/"pesquisa/mercados"
        template=template.replace("<!--MERCADOS-->",(assets/"interface.html").read_text(encoding="utf-8"))
        template=template.replace("/*MERCADOS*/",(assets/"interface.js").read_text(encoding="utf-8"))
        data = json.dumps(payload,ensure_ascii=False,allow_nan=False,separators=(",",":")).replace("<",r"\u003c")
        target = root/"painel.html"
        temp = root/(uuid4().hex+".tmp")
        temp.write_text(template.replace("/*__DADOS__*/",data),encoding="utf-8")
        os.replace(temp,target)
        db.commit()
        return target
