"""Verificação reproduzível dos artefatos e cenários pareados de risco."""
from itertools import product
import json
import numpy as np
import pandas as pd
from .banca import Bank
from .config import ROOT
from .relatorios import manifest, page, wilson, digest

KEYS = ["cenario","motor","fracao_bp","horizonte"]
STOPS = ["meta","piso","inviavel","parada_horizonte","limite_oportunidades"]


def require(ok, message):
    if not ok:
        raise ValueError("Falha na auditoria: "+message)


def verify_grid(df,cfg):
    expected=set(product([s[0] for s in cfg["scenarios"]],cfg["engines"],cfg["fractions_bp"],cfg["horizons"]))
    require(not df.duplicated(KEYS).any() and set(map(tuple,df[KEYS].values))==expected,"grade de cenários")
    require((df.trajetorias==cfg["paths"]).all(),"tamanho da amostra")
    require(np.allclose(df[STOPS].sum(axis=1),1),"partição das paradas")
    require((df.entradas_total==df.anulacoes_total+df.liquidadas_total).all(),"conservação das entradas")
    require((df.liquidadas_total<=df.trajetorias*df.horizonte).all(),"limite de liquidações")
    require((df.observadas_total<=df.trajetorias*df.horizonte*cfg["opportunities_per_bet"]).all(),"limite de oportunidades")
    require((df.abaixo_50pct>=df.abaixo_20pct).all() and (df.abaixo_20pct>=df.abaixo_5pct).all(),"limiares cumulativos")
    for label in STOPS+["abaixo_50pct","abaixo_20pct","abaixo_5pct"]:
        require(df[label].between(0,1).all(),"frequência "+label)
        bounds=np.array([wilson(round(f*n),n) for f,n in zip(df[label],df.trajetorias)])
        require(np.allclose(bounds,df[[label+"_ic_inf",label+"_ic_sup"]],rtol=0,atol=1e-12),"IC "+label)
    for prefix,suffix in [("saldo_p","_reais"),("queda_p",""),("apostas_meta_p","")]:
        quantiles=df[[f"{prefix}{q}{suffix}" for q in [5,25,50,75,95]]].dropna().to_numpy()
        require((np.diff(quantiles,axis=1)>=0).all(),"ordem dos percentis "+prefix)
    require(df.queda_p95.between(0,1).all(),"domínio da queda")


def audit(cfg,out):
    reports=ROOT/"relatorios"
    dirs=[reports/x for x in ("monte_carlo","reproducao_fixa","risco_dinamico")]
    paths=[d/"cenarios.csv" for d in dirs]
    frames=[pd.read_csv(p) for p in paths]
    for frame in frames:
        verify_grid(frame,cfg)
    pd.testing.assert_frame_equal(frames[0],frames[1],check_exact=True)
    equity_cols=["meta","inviavel","abaixo_50pct","saldo_p50_reais","queda_p50"]
    comparison=frames[0][KEYS+equity_cols].merge(frames[2][KEYS+equity_cols],on=KEYS,validate="one_to_one",suffixes=("_fixa","_dinamica"))
    stress=[]
    for mode,frac in product(["fixa","drawdown"],cfg["fractions_bp"]):
        bank=Bank(cfg["initial_cents"],frac,dict(cfg,stake_mode=mode))
        for loss in range(1,21):
            stake=bank.reserve(loss,loss,2000)
            if stake:
                bank.settle(loss,False)
            stress.append(dict(politica=mode,fracao_bp=frac,tentativa=loss,entrada_cent=stake,
                               saldo_cent=bank.cash,estado="liquidada" if stake else "inviavel"))
    results=pd.DataFrame([dict(arquivo=d.name,celulas=len(df),trajetorias=int(df.trajetorias.sum()),
                          sha256=digest(p)) for d,p,df in zip(dirs,paths,frames)])
    out.mkdir(parents=True,exist_ok=True)
    page(out,"Auditoria de Monte Carlo e risco","A reprodução fixa foi comparada célula a célula, incluindo todos os percentis e intervalos. O estresse de derrotas consecutivas é determinístico. As simulações fixa e dinâmica usam as mesmas sementes iniciais.",
         [("Grades verificadas",results,"verificacao.csv"),("Sensibilidade à política",comparison,"politicas.csv"),
          ("Sequência de vinte derrotas potenciais",pd.DataFrame(stress),"sequencias.csv")])
    manifest(out,cfg,"sintetico",paths,reproducao_exata=True)
    return results
