"""Previsões condicionais à participação, sem escalações retrospectivas como entrada."""
from collections import defaultdict
import numpy as np
import pandas as pd
from scipy.stats import poisson
from .estudo import weekly,holm
from .contratos import player_grade

PLAYER_LINES={"gols":.5,"chutes":1.5,"no_alvo":.5,"amarelos":.5,"vermelhos":.5,"faltas":.5,
              "sofridas":.5,"impedimentos":.5,"defesas":2.5,"penaltis":.5}


def player_study(players,out):
    data=players.sort_values(["date","event","player"])
    columns=list(PLAYER_LINES)
    sums,roles={},{}
    past={}
    logs=[]
    # Os papéis e o histórico individual ficam congelados na Euro anterior.
    for r in data[data.season=="2020"].itertuples():
        key=(r.team,r.player)
        role=r.position
        y=np.array([getattr(r,k) for k in columns],float)
        for store,index in [(sums,key),(roles,role)]:
            old,n=store.get(index,(np.zeros(len(columns)),0))
            store[index]=(old+y,n+1)
        past[key]=(r.name,role)
    for event,g in data[data.season=="2024"].groupby("event"):
        actual=g.set_index("player")
        for (team,pid),(name,role) in past.items():
            if team not in set(g.team):
                continue
            total,n=sums[team,pid]
            role_total,role_n=roles[role]
            rates=(total+5*(role_total+.1)/(role_n+1))/(n+5)
            for i,stat in enumerate(columns):
                if stat=="defesas" and role!="Goalkeeper":
                    continue
                line=PLAYER_LINES[stat]
                p=poisson.sf(line,rates[i])
                ref=poisson.sf(line,(role_total[i]+.1)/(role_n+1))
                played=pid in actual.index
                if played and stat=="defesas" and actual.loc[pid,"position"]!="Goalkeeper":
                    played=False
                y=int(actual.loc[pid,stat]) if played else np.nan
                settlement=player_grade(y,line,"over",played=played)
                logs.append(dict(event=event,date=g.date.iloc[0],team=team,player=pid,nome=name,mercado=stat,liquidacao=settlement,
                                 linha=line,participou=played,contagem=y,p=p,referencia=ref,odd_justa=1/p if p>0 else np.nan))
    df=pd.DataFrame(logs)
    df.to_csv(out/"previsoes_jogador.csv.gz",index=False)
    metrics=[]
    for stat,g in df.groupby("mercado"):
        use=g[g.participou]
        y=(use.contagem>use.linha).astype(float)
        loss=(y-use.p)**2
        weeks=pd.factorize(use.date.dt.to_period("W"),sort=True)[0]
        delta,lo,hi,p=weekly(loss-(y-use.referencia)**2,weeks)
        metrics.append(dict(mercado=stat,n=len(use),devolvidas=len(g)-len(use),partidas=use.event.nunique(),
                            positivos=int(y.sum()),brier=loss.mean(),delta=delta,ic_inf=lo,ic_sup=hi,p=p,
                            status="exploratório; condicionado a jogar, sem odds"))
    metrics=pd.DataFrame(metrics)
    metrics["p_holm"]=holm(metrics.p)
    metrics.to_csv(out/"jogadores_validacao.csv",index=False)
