from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from pesquisa.config import load, check, ROOT
from pesquisa.banca import Bank, size, payout
from pesquisa.simulacao import catalogue, many, one, result_at, FIELDS
from pesquisa.dados import RESULT, validate_quotes, validate_results
from pesquisa.experimento import run
from pesquisa.replay import scan, replay
from pesquisa.modelo import split_weeks, scores
from pesquisa.relatorios import wilson
from pesquisa.forma import freeze
from pesquisa.dados import football_data


def cfg(**changes):
    return dict(load(),**changes)


def quotes():
    rows = []
    for source,odds in [("B365",[2.,3.,4.]),("X",[3.,3.,4.]),("Y",[2.,3.,4.])]:
        rows.append(dict(origin="sintetico",sport="futebol",competition="E0",home="Casa",away="Fora",
                         event_id="1",period="FT",market="1X2",rules="90min+acrescimos",line="sem_linha",
                         kickoff="2025-01-01T15:00Z",prediction_at="2025-01-01T14:00Z",
                         quote_at="2025-01-01T13:55Z",available_at="2025-01-01T13:55Z",
                         collected_at="2025-01-01T13:56Z",clock_basis="sintetico",source=source,
                         **dict(zip("HDA",odds))))
    return pd.DataFrame(rows)


def result(outcome="H"):
    return pd.DataFrame([dict(origin="sintetico",event_id="1",outcome=outcome,source="resultado",
                              available_at="2025-01-01T17:00Z",collected_at="2025-01-01T17:05Z")])


def test_money():
    b = Bank(10000,2000,cfg())
    assert b.reserve("a","m",2000) == 2000
    assert b.reserve("b","m",3000) == 1000
    assert b.reserve("c","n",1500) == 1000
    assert not b.reserve("d","n",1500)
    assert b.cash == 6000 and b.reserved == 4000
    assert b.settle("a",True) == 4000
    assert b.settle("b",void=True) == 1000
    assert b.settle("c") == 0
    assert b.cash == b.equity == 11000 and b.pnl == 1000
    assert payout(1,1500,True,False,0) == 2
    assert payout(100,2000,True,False,100) == 199
    assert size(4999,0,0,100,3000,4000) == 49


@pytest.mark.parametrize("u,p,a,out",[(0.,1.,0.,0),(.999,1.,0.,0),(0.,0.,1.,1),(.3,0.,0.,2)])
def test_exact_probabilities(u,p,a,out):
    assert result_at(u,p,a)==out


def test_simulation_analytic_and_shared_event():
    def book(winner):
        p = np.zeros((1,2))
        if winner < 2:
            p[0,winner] = 1
        mask = np.full((1,2),3)
        off = np.zeros((1,2),bool)
        return p,np.full((1,2),2000),mask,mask,off,off,off,np.array([False])
    args = (10000,200000,100,50,1000,3000,4000,0,3,2,2,0,0)
    # R$10 no mandante e R$9 no visitante, um único vencedor.
    for winner,expected in enumerate([10100,9900,8100]):
        row = one(42,book(winner),args,np.empty(0,np.int64))
        assert row[0] == expected and row[8] == 2 and row[3] == 1900
    b = list(book(0))
    b[6] = np.ones((1,2),bool)
    row = one(42,tuple(b),args,np.empty(0,np.int64))
    assert row[0] == 10000 and row[7] == 2 and row[8] == 0 and row[11] == 4


def test_no_signal_vs_financial_stop_and_seed():
    c = cfg(book_size=50)
    book = catalogue(c,0)
    args = (10000,200000,100,50,100,3000,4000,0,0,10,40,0,100)
    seeds = np.array([12,50],dtype=np.uint32)
    a = many(seeds,book,args)
    np.testing.assert_array_equal(a,many(seeds,book,args))
    assert (a[:,11]==4).all() and (a[:,4]==40).all()
    args = (4999,)+args[1:]
    assert (many(seeds,book,args)[:,11]==2).all()


def test_scope_freshness_and_asof():
    base = quotes()
    additions = []
    for source,upd in [("F",{"collected_at":"2025-01-01T14:05Z"}),("stale",{"quote_at":"2024-12-31T14:00Z"}),
                       ("half",{"period":"HT"}),("rule",{"rules":"prorrogacao"}),("linha",{"line":"+1"})]:
        additions.append(base.iloc[[0]].assign(source=source,H=100.,**upd))
    audit = scan(pd.concat([base,*additions]),cfg())
    chosen = audit[(audit.source=="X")&(audit.selection=="H")].iloc[0]
    assert chosen["mask"] == 3 and chosen.reference == 2 and chosen.discrepancy == .5
    assert np.isclose(chosen.p_model, (1/2)/(1/2+1/3+1/4))
    assert set(audit.source) == {"B365","X","Y","stale"}
    assert not audit.loc[audit.source=="stale","mask"].any()


@pytest.mark.parametrize("update,err", [({"H":float("inf")},"Odd"),({"H":1.0001},"Odd"),
                                        ({"prediction_at":"2025-01-01T15:00Z"},"Cronologia"),
                                        ({"quote_at":"2025-01-01 13:00"},"fuso"),
                                        ({"home":"Fora"},"Participantes")])
def test_reject_invalid(update,err):
    with pytest.raises(ValueError,match=err):
        validate_quotes(quotes().assign(**update))


def test_results_require_unambiguous_event_metadata():
    events = validate_quotes(quotes())
    assert len(validate_results(result(), events)) == 1
    with pytest.raises(ValueError, match="evento desconhecido"):
        validate_results(result().assign(event_id="2"), events)
    conflicting = pd.concat([events, events.iloc[[0]].assign(
        kickoff=pd.Timestamp("2025-01-01T16:00Z")
    )])
    with pytest.raises(ValueError, match="Metadados conflitantes"):
        validate_results(result(), conflicting)


@pytest.mark.parametrize("outcome,expected,action",[("H",12000,"liquidada"),("D",9000,"liquidada"),("V",10000,"anulada")])
def test_replay_once_per_selection_and_result_time(outcome,expected,action):
    raw = quotes()
    q = validate_quotes(pd.concat([raw,raw.assign(prediction_at="2025-01-01T14:10Z")]))
    audit = scan(q,cfg())
    r = validate_results(result(outcome),q)
    first,_ = replay(audit,r,cfg(),"AB",1000,pd.Timestamp("2025-01-01T17:04Z"))
    assert first["abertas"]==1 and first["disponivel_cent"]==9000
    final,ledger = replay(audit,r,cfg(),"AB",1000)
    assert final["entradas"]==1 and final["saldo_liquidado_cent"]==expected
    assert [v["acao"] for v in ledger] == ["aberta",action]


def test_time_split_and_frozen_training():
    d,_ = football_data(ROOT/"dados/E0_2425.csv",cfg())
    d["divisao"] = split_weeks(d)
    train, val = d[d.divisao=="treino"],d[d.divisao=="validacao"]
    assert train.kickoff.max()<val.kickoff.min()<d[d.divisao=="teste"].kickoff.min()
    archive = ROOT/"dados/placares_E0.json"
    predictor,_,_,n = freeze(archive,train,val.kickoff.min())
    assert n>100 and np.isclose(predictor("novo","novo").sum(),1)
    with pytest.raises(ValueError,match="indisponível"):
        freeze(archive,train,train.kickoff.min())
    assert scores(np.array([1]),np.array([[0.,1.,0.]]))["brier"]==0
    assert np.allclose(wilson(0,100),[0,.0369935])


def test_report_grid(tmp_path):
    c = cfg(paths=16,book_size=60,horizons=[2,4],fractions_bp=[500],engines=["AB"],
            scenarios=[["neutro",0,0],["negativo",-.04,0]])
    a = run(c,tmp_path/"a")
    b = run(c,tmp_path/"b")
    pd.testing.assert_frame_equal(a,b)
    assert set(a.horizonte)=={2,4} and len(a)==4
    assert np.allclose(a[["meta","piso","inviavel","parada_horizonte","limite_oportunidades"]].sum(axis=1),1)
    assert np.all(a.entradas_total == a.anulacoes_total+a.liquidadas_total)
    assert (tmp_path/"a"/"index.html").is_file()


def test_configuration_rejects_unsupported_market():
    with pytest.raises(ValueError,match="1X2"):
        check(cfg(market="over_under"))


def test_execution_risks_and_opportunity_limit():
    prob = np.array([[.4,.3]])
    mask = np.full((1,2),3)
    yes = np.ones((1,2),bool)
    no = np.zeros_like(yes)
    book = (prob,np.full((1,2),2000),mask,mask,yes,yes,no,np.array([False]))
    args = (10000,200000,100,50,1000,3000,4000,0,3,10,4,0,0)
    row = dict(zip(FIELDS,one(44,book,args,np.empty(0,np.int64))))
    assert row["recusas"] == row["alteradas"] == row["observadas"] == 4
    assert row["entradas"] == 0 and row["motivo"] == 4
    book = (prob,book[1],mask,mask,no,no,no,np.array([True]))
    row = dict(zip(FIELDS,one(44,book,args,np.empty(0,np.int64))))
    assert row["liquidadas"] == row["por_atraso"] == 2
    assert row["observadas"] == 4


def test_extreme_discrepancy_and_generator_assumptions():
    q = quotes()
    q.loc[q.source=="X","H"] = 600.
    a = scan(q,cfg())
    extreme = a[(a.source=="X") & (a.selection=="H")].iloc[0]
    assert extreme.discrepancy == 299 and extreme.cause == "desconhecida"
    s = catalogue(cfg(book_size=30),0,audit_bias=10)
    assert set(s[s.odd.notna()].selecao) == set("HDA")
    groups = s.groupby(["evento_sintetico","erro_persistente_pp"])
    assert np.allclose(groups.p_geradora.sum(),1)
    assert np.allclose(groups.p_modelo.sum(),1)
    assert s.p_geradora.between(0,1).all()


def test_single_bet_known_chance():
    # Uma entrada de 10% a odd 2 atinge R$110 com probabilidade analítica de 25%.
    p = np.array([[.25,.30]])
    m = np.array([[3,0]])
    off = np.zeros((1,2),bool)
    b = (p,np.full((1,2),2000),m,m,off,off,off,np.array([False]))
    args = (10000,11000,100,50,1000,3000,4000,0,3,1,2,0,0)
    a = many(np.arange(10000,dtype=np.uint32),b,args)
    assert set(a[:,0]) == {9000.,11000.}
    assert abs(np.mean(a[:,11]==0)-.25) < .015
