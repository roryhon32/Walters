"""Estresse de banca com blocos semanais e reconciliação de cartões StatsBomb."""
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit
from .fontes import DATA,read_events
from .observacoes import seconds
from ..relatorios import digest,page,manifest,wilson


@dataclass(frozen=True)
class CardRule:
    yellow:int
    second:int
    red:int
    player_cap:int|None
    bench:bool=False


RULES={
    "eventos_em_campo":CardRule(1,1,1,None),
    "amarelos_inclui_segundo":CardRule(1,1,0,None),
    "amarelos_exclui_segundo":CardRule(1,0,0,None),
    "expulsoes":CardRule(0,1,1,None),
    "vermelho_direto":CardRule(0,0,1,None),
    "pontos_10_25_teto35":CardRule(10,25,25,35),
    "eventos_inclui_banco":CardRule(1,1,1,None,True)
}


def card_count(player,rule,period="FT"):
    if period not in ("FT","1T","2T"):
        raise ValueError("Período inválido")
    score=0
    result=[0,0]
    weights={"Yellow Card":rule.yellow,"Second Yellow":rule.second,"Red Card":rule.red}
    for card in sorted(player["cards"],key=lambda c:(c["period"],seconds(c["time"]))):
        half=card["period"]
        if half not in (1,2):
            continue
        clock=seconds(card["time"])
        eligible=any(p["from_period"]<=half and (p.get("to_period") is None or p["to_period"]>=half)
                     and seconds(p["from"])<=clock and (p["to"] is None or clock<=seconds(p["to"])) for p in player["positions"])
        if not (eligible or rule.bench):
            continue
        v=weights[card["card_type"]]
        change=v if rule.player_cap is None else min(v,max(0,rule.player_cap-score))
        result[half-1]+=change
        score+=change
    return score if period=="FT" else result[int(period[0])-1]


@njit(cache=True)
def trajectories(starts,gains,blocks,initial,target,total_limit):
    rows=np.empty((len(blocks),5))
    for i in range(len(blocks)):
        cash=peak=initial
        drawdown=0.
        stop=0
        accepted=0
        for w in blocks[i]:
            reserved=net=0
            for j in range(starts[w],starts[w+1]):
                # R$1 por entrada. Todas as entradas da semana reservadas antes de apurar.
                if reserved+100>cash or reserved+100>total_limit or (reserved+100)*5>cash:
                    break
                reserved+=100
                net+=gains[j]
                accepted+=1
            cash+=net
            peak=max(peak,cash)
            drawdown=max(drawdown,1-cash/peak)
            if cash>=target or cash<500:
                stop=1 if cash>=target else 2
                break
        rows[i,0]=cash
        rows[i,1]=drawdown
        rows[i,2]=stop
        rows[i,3]=accepted
        rows[i,4]=peak
    return rows


def extend(report):
    out=report/"complementos"
    if out.exists():
        return out
    from uuid import uuid4
    stage=report/(uuid4().hex+".tmp")
    stage.mkdir()
    rows=[]
    for season in ("2020","2024"):
        for game in read_events(DATA/f"sb/{season}.json.gz"):
            event=game["match_id"]
            for t in read_events(DATA/f"sb/lineups/{event}.json.gz"):
                for name,rule in RULES.items():
                    vals=[sum(card_count(p,rule,period) for p in t["lineup"]) for period in ("1T","2T")]
                    rows.append(dict(event=f"SB|{event}",equipe=t["team_name"],regra=name,primeiro=vals[0],segundo=vals[1],total=sum(vals)))
    cards=pd.DataFrame(rows)
    bets=pd.read_csv(report/"entradas.csv")
    offers=pd.read_csv(report/"odds_historicas.csv.gz",usecols=["date"])
    dates=pd.to_datetime(offers.date).dt.to_period("W")
    weeks=pd.period_range(dates.min(),dates.max(),freq="W")
    bets["week"]=pd.to_datetime(bets.date).dt.to_period("W")
    bets=bets.sort_values(["date","event","familia"])
    starts=np.r_[0,bets.groupby("week").size().reindex(weeks,fill_value=0).cumsum().to_numpy()]
    rng=np.random.default_rng(271828)
    blocks=rng.integers(0,len(weeks),size=(10000,len(weeks)))
    actual=trajectories(starts,bets.lucro_cent.to_numpy(),np.arange(len(weeks))[None,:],10000,200000,2000)[0]
    sim=trajectories(starts,bets.lucro_cent.to_numpy(),blocks,10000,200000,2000)
    events=int(sum(sim[:,2]==1))
    low,high=wilson(events,len(sim))
    data=dict(semanas=len(weeks),replicas=len(sim),meta=events/len(sim),ic_inf=low,ic_sup=high,
              inviabilidade=np.mean(sim[:,2]==2),saldo_p5=np.quantile(sim[:,0],.05)/100,
              saldo_mediano=np.median(sim[:,0])/100,saldo_p95=np.quantile(sim[:,0],.95)/100,
              queda_mediana=np.median(sim[:,1]),saldo_cronologico=actual[0]/100,entradas_cronologicas=int(actual[3]))
    page(stage,"Liquidação de cartões e risco da carteira","Reamostragem das semanas completas do teste observado, preservando os retornos conjuntos das entradas da partida. R$ 100 iniciais e R$ 1 por entrada. Limite semanal de 20% do saldo e R$ 20 absolutos. Resultados condicionados à amostra histórica.",
         [("Simulação de banca",pd.DataFrame([data]),"banca.csv"),("Contagens por convenção",cards,"cartoes.csv")])
    manifest(stage,dict(seed=271828),"historico_observado",[report/"entradas.csv",report/"fontes.json"])
    stage.rename(out)
    return out
