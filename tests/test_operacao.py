from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd
import pytest
from pesquisa.banca import risk_fraction
from pesquisa.config import ROOT, load
from pesquisa.dados import fixtures, validate_quotes
from pesquisa.esportivo import MODELS,TeamModel
from pesquisa.fluxo import cycle, connect, compatible_quotes, append_quotes
from pesquisa.relatorios import digest
from pesquisa.replay import scan, replay
from pesquisa.painel import render


def public_file(folder,name,rows,at,kind):
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/name
    rows.to_csv(path,index=False)
    meta=dict(sha256=digest(path),origin=kind,collected_at=at,url="fonte de teste")
    (folder/"fontes.json").write_text(json.dumps({name:meta}),encoding="utf-8")
    return path


def inputs(tmp_path):
    now = pd.Timestamp.now(tz="UTC")
    day = (now+pd.Timedelta(days=3)).strftime("%d/%m/%Y")
    row=dict(Div="E0",Date=day,Time="16:00",HomeTeam="Casa",AwayTeam="Fora",B365H=2.,B365D=3.,B365A=4.,
             BWH=3.2,BWD=3.,BWA=4.)
    score=dict(row,HomeTeam="Antigo",Date="01/12/2020",FTHG=2,FTAG=1,FTR="H")
    q=public_file(tmp_path/"q","fixtures.csv",pd.DataFrame([row]),str(now),"acompanhamento_virtual")
    s=public_file(tmp_path/"s","scores.csv",pd.DataFrame([score]),str(now),"historico_observado")
    return s,q


@pytest.mark.parametrize("name",MODELS)
def test_models_valid_and_independent_of_quote(name):
    games = [("2025-01-01","Casa","Fora",2,0),("2025-01-08","Fora","Casa",1,1)]
    model=TeamModel(games)
    for h,a in [("Casa","Fora"),("Nova","Outra")]:
        p=model.predict(h,a,name)
        assert np.all(p>0) and np.isclose(p.sum(),1)
        assert np.allclose(p,TeamModel(games).predict(h,a,name))


def test_dynamic_fraction():
    assert risk_fraction(1500,8000,10000,True)==750
    assert risk_fraction(1500,8001,10000,True)==1500
    assert risk_fraction(1500,1000,10000,False)==1500


def test_radar_time_and_prediction_cutoff(tmp_path):
    _,path=inputs(tmp_path)
    cfg=load()
    t=pd.Timestamp.now(tz="UTC")
    q=fixtures(path,cfg,t)
    q2=q.copy()
    t2=t+pd.Timedelta(minutes=2)
    q2[["collected_at","available_at","quote_at","prediction_at"]]=t2
    q2.loc[q2.source=="BW","H"]=4.
    key=(q.event_id.iloc[0],t2)
    pred={key:dict(model="poisson",available_at=str(t),H=.6,D=.2,A=.2)}
    audit=scan(pd.concat([q2,q]),cfg,pred)
    a=audit[(audit.source=="BW")&(audit.selection=="H")].sort_values("prediction_at")
    assert pd.isna(a.iloc[0].movement) and np.isclose(a.iloc[1].movement,.25)
    assert a.iloc[1].unusual_move and a.iloc[1].p_model==.6
    pred[key]["available_at"]=str(t2+pd.Timedelta(seconds=1))
    with pytest.raises(ValueError,match="posterior"):
        scan(q2,cfg,pred)


def test_conflict_isolates_rescheduled_event(tmp_path):
    _,path=inputs(tmp_path)
    cfg=load()
    q=fixtures(path,cfg,pd.Timestamp.now(tz="UTC"))
    with closing(connect(tmp_path/"state")) as db:
        append_quotes(db,q)
        changed=q.assign(kickoff=q.kickoff+pd.Timedelta(hours=1))
        assert compatible_quotes(db,changed).empty
        assert len(compatible_quotes(db,q))==len(q)
        assert db.execute("select count(*) from logs where level='AVISO'").fetchone()[0]==1


def test_pipeline_restart_and_concurrency(tmp_path):
    s,q=inputs(tmp_path)
    root=tmp_path/"state"
    cfg=load()
    def run():
        return cycle(cfg,root,sources=(s,q))
    first=run()
    with ThreadPoolExecutor(max_workers=2) as pool:
        outputs=list(pool.map(lambda _:run(),range(2)))
    for out in outputs:
        assert (out/"movimentos.csv").read_bytes()==(first/"movimentos.csv").read_bytes()
    with closing(connect(root)) as db:
        assert db.execute("select count(*) from quotes").fetchone()[0]==2
        assert db.execute("select count(*) from forecasts").fetchone()[0]==1
    assert render(root).is_file()
    q.write_text("corrompido",encoding="utf-8")
    with pytest.raises(ValueError,match="SHA-256"):
        run()
    with closing(connect(root)) as db:
        assert db.execute("select count(*) from runs").fetchone()[0]==3
        assert db.execute("select level from logs order by id desc limit 1").fetchone()[0]=="ERRO"


def test_real_format_result_settlement_and_retry(tmp_path,monkeypatch):
    from pesquisa import fluxo
    s,q=inputs(tmp_path)
    root=tmp_path/"state"
    cfg=load()
    first=cycle(cfg,root,sources=(s,q))
    qframe=pd.read_csv(q)
    kickoff=pd.Timestamp(pd.read_csv(first/"cotacoes.csv").kickoff.iloc[0])
    later=kickoff+pd.Timedelta(hours=3)
    monkeypatch.setattr(fluxo,"now",lambda:later)
    score=pd.concat([pd.read_csv(s),qframe.assign(FTHG=3,FTAG=1,FTR="H")])
    new=public_file(tmp_path/"fim","scores.csv",score,str(later),"historico_observado")
    second=cycle(cfg,root,sources=(new,q))
    third=cycle(cfg,root,sources=(new,q))
    banks=pd.read_csv(second/"bancas.csv")
    assert banks.liquidadas.sum()>0 and banks.abertas.sum()==0
    assert (banks.disponivel_cent==banks.saldo_liquidado_cent).all()
    assert (third/"bancas.csv").read_bytes()==(second/"bancas.csv").read_bytes()
    # Divergência do resultado não reescreve uma liquidação.
    altered=score.copy()
    altered.loc[altered.HomeTeam=="Casa",["FTHG","FTAG","FTR"]]=[0,2,"A"]
    conflict=public_file(tmp_path/"conflito","scores.csv",altered,str(later),"historico_observado")
    with pytest.raises(ValueError,match="conflitante"):
        cycle(cfg,root,sources=(conflict,q))
    with closing(connect(root)) as db:
        assert json.loads(db.execute("select payload from results").fetchone()[0])["outcome"]=="H"
