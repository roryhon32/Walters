import json
from contextlib import closing
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from pesquisa.mercados.contratos import Contract,credit,player_grade
from pesquisa.mercados.probabilidades import PairLaw,shares
from pesquisa.mercados.complementos import card_count,RULES,trajectories
from pesquisa.mercados.modelos import features
from pesquisa.mercados.acompanhamento import database,apply,bankroll,reconcile,timestamped,prices
from pesquisa.mercados.estudo import REPORT,holm,weekly
from pesquisa.relatorios import digest


@pytest.mark.parametrize("pick,line,h,a,grade",[
    ("H",-.25,1,1,-.5),("A",-.25,1,1,.5),("H",.25,1,1,.5),("H",-1,2,1,0),
    ("A",.75,1,2,.5),("H",-.75,2,1,.5),("A",-1.25,2,1,.5)])
def test_handicap(pick,line,h,a,grade):
    assert Contract("gols","FT","asiatico",pick,line).grade(h,a)==grade


@pytest.mark.parametrize("line,pick,h,a,grade",[(2.25,"over",1,1,-.5),(2.75,"under",2,1,-.5),(2.75,"over",2,1,.5),(2,"under",1,1,0)])
def test_goal_lines(line,pick,h,a,grade):
    assert Contract("gols","FT","total",pick,line).grade(h,a)==grade


def test_score_markets_and_cent_rounding():
    assert credit(101,2.5,.5)==177
    assert credit(101,2.5,-.5)==51
    assert credit(101,2.5,0)==101
    assert Contract("gols","1T","europeu","D",-1).grade(2,1)==1
    assert Contract("gols","2T","placar","exato",score=(0,0)).grade(0,0)==1
    assert Contract("gols","FT","ambas","nao").grade(0,3)==1
    with pytest.raises(ValueError):Contract("gols","FT","europeu","H",.5)
    with pytest.raises(ValueError):Contract("gols","FT","total","over",2.1)


@pytest.mark.parametrize("kind,pick,line",[("total","over",2.25),("asiatico","A",-.75),("fora","under",1.5),("europeu","D",1),("ambas","sim",0)])
def test_payout_distribution_matches_joint_score(kind,pick,line):
    law=PairLaw([[1.3,.87]],.25)
    c=Contract("gols","FT",kind,pick,line)
    p=law.probabilities(c)[0]
    grid=np.indices((law.h.shape[1],law.a.shape[1]))
    grades=c.grade(*grid)
    joint=np.outer(law.h[0],law.a[0])
    expected=[joint[grades==g].sum() for g in (-1,-.5,0,.5,1)]
    np.testing.assert_allclose(p,expected,atol=1e-12)
    w,l,o=shares(p)
    assert np.isclose(p.sum(),1) and np.isclose(w*(o-1)-l,0)


def test_card_conventions_and_cap():
    pl=dict(positions=[{"from":"00:00","to":"80:00","from_period":1,"to_period":2}],
            cards=[dict(period=1,time="25:00",card_type="Yellow Card"),
                   dict(period=2,time="79:00",card_type="Second Yellow"),
                   dict(period=2,time="90:00",card_type="Red Card")])
    assert card_count(pl,RULES["amarelos_inclui_segundo"])==2
    assert card_count(pl,RULES["amarelos_exclui_segundo"])==1
    assert card_count(pl,RULES["vermelho_direto"])==0
    assert card_count(pl,RULES["pontos_10_25_teto35"],"2T")==25
    assert card_count(pl,RULES["eventos_inclui_banco"])==3


def test_player_participation_and_push():
    assert player_grade(None,.5,"over",played=False)==0
    assert player_grade(2,.5,"over",played=True,starter=False,participation="titular")==0
    assert player_grade(1,1.25,"over",played=True)==-.5
    with pytest.raises(ValueError):
        player_grade(None,1.25,"over",played=True)


def test_temporal_features():
    d=pd.DataFrame([dict(event=str(i),date=pd.Timestamp("2025-01-01")+pd.Timedelta(days=i),
                    league="A",home="X",away="Y",ref="R",gols_FT_H=i,gols_FT_A=1) for i in range(9)])
    _,x,_,_=features(d,"gols","FT")
    d.loc[d.index>=1,"gols_FT_H"]=99
    _,other,_,_=features(d,"gols","FT")
    np.testing.assert_equal(x[:16],other[:16])
    assert not np.array_equal(x[16:],other[16:])


def test_multiple_tests_and_joint_bank():
    np.testing.assert_allclose(holm([.03,.001,.04]),[.06,.003,.06])
    r=trajectories(np.array([0,2]),np.array([100,-100]),np.array([[0,0]]),10000,200000,2000)[0]
    assert r[0]==10000 and r[3]==4


def snapshot(folder,df,stamp,name="input.csv"):
    folder.mkdir()
    p=folder/name
    df.to_csv(p,index=False)
    (folder/"fontes.json").write_text(json.dumps({name:dict(collected_at=str(stamp),sha256=digest(p))}),encoding="utf-8")
    return p


def test_sync_restart_payout_and_conflict(tmp_path):
    import sqlite3
    ts=pd.Timestamp("2027-01-01T10:00Z")
    q=dict(Div="E1",Date="02/01/2027",Time="15:00",HomeTeam="Alpha",AwayTeam="Beta",
           AHh=-.25,B365AHH=3.,B365AHA=1.1,**{"B365>2.5":4.,"B365<2.5":1.1})
    quote=snapshot(tmp_path/"q",pd.DataFrame([q]),ts)
    old=dict(q,Date="01/10/2026",FTHG=2,FTAG=1,FTR="H",HTHG=1,HTAG=0)
    p=snapshot(tmp_path/"r",pd.DataFrame([old]),ts)
    rpath=tmp_path/"db"
    with closing(database(rpath)) as db:
        with db:
            assert apply(db,quote,{"E1":p},REPORT,ts)>0
        initial=bankroll(db)
        assert initial["reservado"]==200 and initial["saldo"]==10000
        with db: assert apply(db,quote,{"E1":p},REPORT,ts)==0
        assert bankroll(db)==initial
    new=dict(q,FTHG=1,FTAG=1,FTR="D",HTHG=0,HTAG=1)
    frame=timestamped(pd.DataFrame([new]))
    with closing(database(rpath)) as db:
        with db:reconcile(db,frame,ts+pd.Timedelta(days=2))
        assert bankroll(db)==dict(saldo=9850,disponivel=9850,reservado=0,lucro=-150)
        with db:reconcile(db,frame,ts+pd.Timedelta(days=3))
        with pytest.raises(ValueError,match="Revisão"):
            with db:reconcile(db,frame.assign(FTHG=5,FTR="H"),ts+pd.Timedelta(days=3))
        assert bankroll(db)["saldo"]==9850


def test_indeterminate_counts_and_future():
    from pesquisa.mercados.acompanhamento import actual_counts
    assert actual_counts({"FTHG":3,"FTAG":1,"HTHG":2,"HTAG":0},"gols","2T")== (1,1)
    assert actual_counts({},"escanteios","FT") is None
    with pytest.raises(ValueError):prices({"B365>2.5":.2})


def test_published_artifacts():
    d=pd.read_csv(REPORT/"validacao.csv")
    assert not d.duplicated(["fonte","contrato"]).any()
    assert d.p_holm.between(0,1).all() and (d.p_holm>=d.p-1e-10).all()
    assert set(d.fonte)=={"StatsBomb","Football-Data"}
    g=pd.read_csv(REPORT/"eventos_por_partida.csv")
    assert len(g)==g.event.nunique()==102
    for k in ("gols","escanteios","amarelos","penaltis","impedimentos","defesas"):
        assert (g[k+"_FT_H"]==g[k+"_1T_H"]+g[k+"_2T_H"]).all()
