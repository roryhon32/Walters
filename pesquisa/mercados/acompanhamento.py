"""Carteira multimercado persistente, independente da carteira 1X2."""
from collections import defaultdict
from contextlib import closing
from dataclasses import asdict
import json
import math
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd
from ..dados import metadata
from ..fluxo import connect,download,now
from ..relatorios import digest
from .contratos import Contract,contracts,credit
from .estudo import REPORT,odds_contracts
from .fontes import LEAGUES
from .modelos import History,estimate
from .observacoes import COLUMNS
from .probabilidades import PairLaw,shares

SCHEMA="""
CREATE TABLE IF NOT EXISTS fixtures(event TEXT PRIMARY KEY, league TEXT,home TEXT,away TEXT,kickoff TEXT,seen TEXT);
CREATE TABLE IF NOT EXISTS predictions(event TEXT,contract TEXT,decision TEXT,data TEXT,actual REAL,settled TEXT,
 PRIMARY KEY(event,contract));
CREATE TABLE IF NOT EXISTS positions(event TEXT,family TEXT,contract TEXT,stake INTEGER,price REAL,paid INTEGER,
 PRIMARY KEY(event,family));
CREATE TABLE IF NOT EXISTS snapshots(kind TEXT,sha TEXT,stamp TEXT,path TEXT,PRIMARY KEY(kind,sha,stamp));
CREATE TABLE IF NOT EXISTS journal(id INTEGER PRIMARY KEY,stamp TEXT,level TEXT,message TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE IF NOT EXISTS quotes(event TEXT,contract TEXT,stamp TEXT,price REAL,PRIMARY KEY(event,contract,stamp));
CREATE TABLE IF NOT EXISTS reference_prices(event TEXT,contract TEXT,stamp TEXT,price REAL,PRIMARY KEY(event,contract,stamp));
"""


def database(root):
    root.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(root/"mercados.sqlite",timeout=120)
    db.executescript(SCHEMA)
    return db


def timestamped(raw):
    df=raw.dropna(subset=["Div","Date","Time","HomeTeam","AwayTeam"]).copy()
    local=pd.to_datetime(df.Date+" "+df.Time,dayfirst=True,format="mixed")
    df["kickoff"]=local.dt.tz_localize("Europe/London").dt.tz_convert("UTC")
    df["event"]=df.Div+"|"+local.dt.strftime("%Y-%m-%d")+"|"+df.HomeTeam+"|"+df.AwayTeam
    if df.event.duplicated().any():
        raise ValueError("Eventos duplicados na fonte")
    return df


def actual_counts(row,stat,period):
    if stat=="gols" and period in ("1T","2T"):
        vals=[row.get(k,np.nan) for k in ("HTHG","HTAG")]
        if period=="2T":
            vals=[row.get(k,np.nan)-v for k,v in zip(("FTHG","FTAG"),vals)]
    elif period=="FT" and stat=="cartoes":
        vals=[row.get(s+"Y",np.nan)+row.get(s+"R",np.nan) for s in "HA"]
    elif period=="FT" and stat in COLUMNS:
        vals=[row.get(k,np.nan) for k in COLUMNS[stat]]
    else:
        return None
    if any(pd.isna(x) for x in vals):
        return None
    if not all(np.isfinite(x) and x>=0 and int(x)==x for x in vals):
        raise ValueError("Contagens inválidas no resultado "+row["event"])
    return tuple(map(int,vals))


def freeze_models(path):
    return json.loads((path/"modelos.json").read_text(encoding="utf-8"))


def prices(row):
    line=row.get("AHh")
    output={}
    for col,c in odds_contracts(float(line) if pd.notna(line) else 0.):
        if c.kind=="asiatico" and pd.isna(line):
            continue
        val=row.get(col)
        if pd.notna(val):
            if not math.isfinite(val) or not 1<float(val)<=1000:
                raise ValueError("Odd inválida em "+col)
            output[c.key]=float(val)
    return output


def build_predictions(row,models,context):
    observed=prices(row)
    for key,spec in models.items():
        stat,period=key.rsplit("_",1)
        league=row["Div"]
        if league not in spec["ligas"]:
            continue
        hist=context[key]
        h,a=row["HomeTeam"],row["AwayTeam"]
        x=[hist.features(league,h,a,"H"),hist.features(league,a,h,"A")]
        mu,alpha=estimate(spec["model"],x,spec["name"])
        law=PairLaw(mu.reshape(1,2),alpha)
        group=contracts(stat,period)
        if key=="gols_FT" and pd.notna(row.get("AHh")):
            group=tuple(dict.fromkeys([*group,*[c for _,c in odds_contracts(float(row["AHh"]))]]))
        for c in group:
            p=law.probabilities(c)[0]
            win,loss,fair=shares(p)
            price=observed.get(c.key)
            ev=float(win*(price-1)-loss) if price else None
            yield c,dict(c=asdict(c),modelo=spec["name"],p=p.tolist(),justa=float(fair) if np.isfinite(fair) else None,
                         odd=price,ev=ev,media_casa=float(mu[0]),media_fora=float(mu[1]),
                         diagnostico_arbitro=hist.features(league,h,a,"H",row.get("Referee",""))[-1]
                         if pd.notna(row.get("Referee")) and row.get("Referee") else None)


def bankroll(db):
    initial=10000
    pnl,reserved=db.execute("SELECT COALESCE(SUM(CASE WHEN paid IS NOT NULL THEN paid-stake ELSE 0 END),0),COALESCE(SUM(CASE WHEN paid IS NULL THEN stake ELSE 0 END),0) FROM positions").fetchone()
    return dict(saldo=initial+pnl,disponivel=initial+pnl-reserved,reservado=reserved,lucro=pnl)


def reconcile(db,frame,stamp):
    for row in frame[frame.FTR.notna()].to_dict("records"):
        event=row["event"]
        if row["kickoff"]>=stamp:
            raise ValueError("Resultado antes do jogo")
        for contract,payload,old in db.execute("SELECT contract,data,actual FROM predictions WHERE event=?",(event,)).fetchall():
            c=Contract(**json.loads(payload)["c"])
            counts=actual_counts(row,c.stat,c.period)
            if counts is None:
                continue
            grade=float(c.grade(*counts))
            if old is not None:
                if old!=grade:
                    raise ValueError("Revisão de liquidação exige conciliação: "+event)
                continue
            db.execute("UPDATE predictions SET actual=?,settled=? WHERE event=? AND contract=?",(grade,str(stamp),event,contract))
            pos=db.execute("SELECT stake,price FROM positions WHERE event=? AND contract=? AND paid IS NULL",(event,contract)).fetchone()
            if pos:
                db.execute("UPDATE positions SET paid=? WHERE event=? AND contract=?",(credit(pos[0],pos[1],grade),event,contract))


def register(db,path,kind):
    meta=metadata(path)
    last=db.execute("SELECT sha,stamp,path FROM snapshots WHERE kind=? ORDER BY rowid DESC LIMIT 1",(kind,)).fetchone()
    if last and last[0]==meta["sha256"]:
        return pd.Timestamp(last[1]),False
    stamp=pd.Timestamp(meta["collected_at"])
    if last and stamp<pd.Timestamp(last[1]):
        raise ValueError("Fonte fora de ordem: "+kind)
    db.execute("INSERT INTO snapshots VALUES (?,?,?,?)",(kind,meta["sha256"],str(stamp),str(path.resolve())))
    return stamp,True


def apply(db,quotes,scores,report,decision):
    stamp,_=register(db,quotes,"cotacoes")
    if stamp>decision:
        raise ValueError("Fotografia posterior à decisão")
    if not (report/"manifesto.json").is_file():
        raise ValueError("Estudo multimercado indisponível")
    model_sha=digest(report/"modelos.json")
    origin=json.loads((report/"manifesto.json").read_text(encoding="utf-8"))["congelado_em"]
    if pd.Timestamp(origin)>decision:
        raise ValueError("Seleção posterior à decisão")
    models=freeze_models(report)
    context={k:History.restore(v["history"]) for k,v in models.items()}
    training={}
    for league,path in scores.items():
        seen,changed=register(db,path,league)
        if seen>decision:
            raise ValueError("Placar posterior à decisão")
        frame=timestamped(pd.read_csv(path))
        if set(frame.Div)!={league}:
            raise ValueError("Arquivo de outra liga")
        reconcile(db,frame,seen)
        training[league]=(digest(path),str(seen))
        # Complementa o histórico fechado em 2025/26 com a temporada corrente.
        for row in frame[frame.FTR.notna()].sort_values("kickoff").to_dict("records"):
            if row["kickoff"]>=decision or row["kickoff"].year<2026 or row["kickoff"]<pd.Timestamp("2026-07-01",tz="UTC"):
                continue
            for key,hist in context.items():
                stat,period=key.rsplit("_",1)
                values=actual_counts(row,stat,period)
                if values:
                    hist.update(league,row["HomeTeam"],row["AwayTeam"],*values,row.get("Referee",""))
    frame=timestamped(pd.read_csv(quotes))
    n=0
    for r in frame.sort_values(["kickoff","event"]).to_dict("records"):
        event=r["event"]
        old=db.execute("SELECT kickoff FROM fixtures WHERE event=?",(event,)).fetchone()
        if old and pd.Timestamp(old[0])!=r["kickoff"]:
            raise ValueError("Alteração de horário a conciliar: "+event)
        db.execute("INSERT OR IGNORE INTO fixtures VALUES (?,?,?,?,?,?)",(event,r["Div"],r["HomeTeam"],r["AwayTeam"],str(r["kickoff"]),str(stamp)))
        if stamp<r["kickoff"]:
            for key,price in prices(r).items():
                db.execute("INSERT OR IGNORE INTO quotes VALUES (?,?,?,?)",(event,key,str(stamp),price))
            refrow=dict(r)
            for col in ("B365AHH","B365AHA","B365>2.5","B365<2.5"):
                refrow[col]=r.get(col.replace("B365","Avg"))
            for key,price in prices(refrow).items():
                db.execute("INSERT OR IGNORE INTO reference_prices VALUES (?,?,?,?)",(event,key,str(stamp),price))
        if r["kickoff"]<=decision or old and db.execute("SELECT 1 FROM predictions WHERE event=? LIMIT 1",(event,)).fetchone():
            continue
        if r["Div"] not in training:
            continue
        conflict=db.execute("SELECT kickoff FROM fixtures WHERE league=? AND home=? AND away=? AND event<>?",(r["Div"],r["HomeTeam"],r["AwayTeam"],event)).fetchall()
        season=lambda t:t.year-int(t.month<7)
        if any(season(pd.Timestamp(t[0]))==season(r["kickoff"]) for t in conflict):
            continue
        picks={}
        for c,data in build_predictions(r,models,context):
            data.update(foto=str(stamp),origem_odds="B365 pré-jogo" if data["odd"] else None,treino=training[r["Div"]],
                        modelo_sha=model_sha,idade_min=(decision-stamp).total_seconds()/60)
            db.execute("INSERT INTO predictions VALUES (?,?,?,?,NULL,NULL)",(event,c.key,str(decision),json.dumps(data,allow_nan=False)))
            if data["ev"] is not None and data["ev"]>=.03 and data["idade_min"]<=360:
                if c.kind not in picks or data["ev"]>picks[c.kind][1]["ev"]:
                    picks[c.kind]=(c,data)
            n+=1
        for family,(c,data) in sorted(picks.items()):
            bank=bankroll(db)
            if bank["disponivel"]>=100 and bank["reservado"]+100<=min(2000,bank["saldo"]//5):
                db.execute("INSERT INTO positions VALUES (?,?,?,?,?,NULL)",(event,family,c.key,100,data["odd"]))
    db.execute("INSERT INTO journal(stamp,level,message) VALUES (?,?,?)",(str(decision),"INFO",f"{len(frame)} partidas na fotografia; {n} previsões novas; {len(scores)} ligas com apuração"))
    return n


def sync(root,season="2627",online=False,report=REPORT):
    if not (report/"modelos.json").is_file():
        raise ValueError("Execute o estudo multimercado antes do acompanhamento")
    if not season.isdigit() or len(season)!=4:
        raise ValueError("Temporada inválida")
    root=Path(root).resolve()
    with closing(connect(root)) as legacy:
        snaps={k:Path(p) for k,p in legacy.execute("SELECT kind,path FROM snapshots ORDER BY id")}
    if "cotacoes" not in snaps:
        raise ValueError("Execute o ciclo inicial para registrar a fotografia")
    quotes=snaps["cotacoes"]
    wanted=set(pd.read_csv(quotes,usecols=["Div"]).Div.dropna())&set(LEAGUES)
    scores={}
    with closing(database(root)) as db:
        try:
            db.execute("BEGIN IMMEDIATE")
            wanted.update(r[0] for r in db.execute("SELECT DISTINCT f.league FROM fixtures f JOIN predictions p USING(event) WHERE p.actual IS NULL"))
            for league in sorted(wanted):
                previous=db.execute("SELECT path FROM snapshots WHERE kind=? ORDER BY rowid DESC LIMIT 1",(league,)).fetchone()
                if previous:
                    scores[league]=Path(previous[0])
                if league in ("E0","E1") and "placares" in snaps and pd.read_csv(snaps["placares"],nrows=1).Div.iloc[0]==league:
                    scores[league]=snaps["placares"]
                elif online:
                    try:
                        scores[league]=download(f"https://football-data.co.uk/mmz4281/{season}/{league}.csv","placares",root/"raw"/league)
                    except (OSError,ValueError) as exc:
                        db.execute("INSERT INTO journal(stamp,level,message) VALUES (?,?,?)",(str(now()),"AVISO",f"{league}: {exc}"))
            n=apply(db,quotes,scores,report,now())
            db.commit()
            return n
        except Exception as exc:
            db.rollback()
            db.execute("INSERT INTO journal(stamp,level,message) VALUES (?,?,?)",(str(now()),"ERRO",str(exc)))
            db.commit()
            raise
