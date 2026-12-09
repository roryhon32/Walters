from collections import defaultdict
from datetime import datetime,timezone
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import t as student
from threadpoolctl import threadpool_limits
from .contratos import Contract,contracts,credit,LINES
from .fontes import DATA,atomic
from .modelos import parameters
from .observacoes import PERIODS,football_games,tournament,verify_cache
from .probabilidades import GRADES,PairLaw,shares
from ..config import ROOT
from ..relatorios import digest,page,manifest

REPORT=ROOT/"relatorios/mercados_futebol"


def odds_contracts(line):
    return [("B365>2.5",Contract("gols","FT","total","over",2.5)),
            ("B365<2.5",Contract("gols","FT","total","under",2.5)),
            ("B365AHH",Contract("gols","FT","asiatico","H",line)),
            ("B365AHA",Contract("gols","FT","asiatico","A",line))]


def weekly(values,weeks):
    sums=np.bincount(weeks,weights=values)
    ns=np.bincount(weeks)
    n=ns.sum()
    diff=sums.sum()/n
    k=len(sums)
    if k<2:
        return diff,np.nan,np.nan,1.
    se=np.sqrt(k/(k-1)*np.sum((sums-diff*ns)**2))/n
    half=student.ppf(.975,k-1)*se
    p=student.cdf(diff/se,k-1) if se>1e-12 else (0. if diff<0 else 1.)
    return diff,diff-half,diff+half,p


def holm(p):
    p=np.asarray(p)
    order=np.argsort(p)
    adjusted=np.empty(len(p))
    adjusted[order]=np.minimum(1,np.maximum.accumulate(p[order]*np.arange(len(p),0,-1)))
    return adjusted


def metrics(frame,winner,base,stat,period):
    outcomes,cal=[],[]
    week=pd.factorize(frame.date.dt.to_period("W"),sort=True)[0]
    h,a=(frame[f"{stat}_{period}_{s}"].to_numpy() for s in "HA")
    for c in contracts(stat,period):
        pred=winner.probabilities(c)
        ref=base.probabilities(c)
        grades=c.grade(h,a)
        real=(grades[:,None]==GRADES).astype(float)
        brier=((pred-real)**2).sum(axis=1)
        delta=brier-((ref-real)**2).sum(axis=1)
        d,lo,hi,p=weekly(delta,week)
        hit=pred[:,4]
        rows=dict(contrato=c.key,estatistica=stat,periodo=period,n=len(h),semanas=int(week.max()+1),
                  brier=brier.mean(),delta_brier=d,ic_inf=lo,ic_sup=hi,p=p,positivos=int(sum(grades==1)))
        outcomes.append(rows)
        for group in np.unique(np.minimum((hit*10).astype(int),9)):
            mask=np.minimum((hit*10).astype(int),9)==group
            bin_weeks=pd.factorize(week[mask],sort=True)[0]
            _,b_lo,b_hi,_=weekly((grades[mask]==1).astype(float),bin_weeks)
            cal.append(dict(contrato=c.key,faixa=int(group),n=int(mask.sum()),prevista=hit[mask].mean(),
                            observada=(grades[mask]==1).mean(),ic_inf=max(0,b_lo) if np.isfinite(b_lo) else None,
                            ic_sup=min(1,b_hi) if np.isfinite(b_hi) else None,semanas=len(set(bin_weeks))))
    return outcomes,cal


def archive_predictions(frame,law,stat,period,model):
    output=[]
    for c in contracts(stat,period):
        p=law.probabilities(c)
        _,_,fair=shares(p)
        output.append(pd.DataFrame(dict(event=frame.event,contrato=c.key,modelo=model,p_integral=p[:,4],
                    p_meia_vitoria=p[:,3],p_devolucao=p[:,2],p_meia_perda=p[:,1],odd_justa=fair,
                    resultado=c.grade(frame[f"{stat}_{period}_H"],frame[f"{stat}_{period}_A"]))))
    return pd.concat(output,ignore_index=True)


def price_replay(f,law):
    orders=[]
    for line in sorted(f.AHh.dropna().unique()):
        if line*4!=round(line*4):
            raise ValueError("Linha asiática fora da grade")
    for col,c in odds_contracts(0)[:2]+[(col,c) for l in sorted(f.AHh.dropna().unique()) for col,c in odds_contracts(l)[2:]]:
        price=f[col].to_numpy(float)
        other={"B365>2.5":"B365<2.5","B365<2.5":"B365>2.5","B365AHH":"B365AHA","B365AHA":"B365AHH"}[col]
        opp=f[other].to_numpy(float)
        p=law.probabilities(c)
        win,loss,fair=shares(p)
        ev=win*(price-1)-loss
        valid=np.isfinite(price)&np.isfinite(opp)&(price>1)&(opp>1)
        if c.kind=="asiatico":
            valid &= f.AHh.to_numpy()==c.line
        grade=c.grade(f.FTHG.to_numpy(),f.FTAG.to_numpy())
        for i in np.flatnonzero(valid):
            r=f.iloc[i]
            orders.append(dict(event=r.event,date=str(r.date.date()),liga=r.league,familia=c.kind,contrato=c.key,
                               odd=price[i],odd_justa=fair[i],ev=ev[i],margem=1/price[i]+1/opp[i]-1,
                               p_sem_margem=(1/price[i])/(1/price[i]+1/opp[i]),grade=grade[i],
                               fonte="B365 pre-closing"))
    return orders


def financial(rows,seed):
    df=pd.DataFrame(rows)
    # Regra pré-fixada de pesquisa: até uma seleção por família por partida; stake unitária.
    chosen=df[df.ev>=.03].sort_values(["event","familia","ev","contrato"],ascending=[True,True,False,True]).drop_duplicates(["event","familia"])
    chosen=chosen.copy()
    chosen["lucro_cent"]=[credit(100,o,g)-100 for o,g in zip(chosen.odd,chosen.grade)]
    weeks=pd.to_datetime(df.date).dt.to_period("W")
    calendar=pd.period_range(weeks.min(),weeks.max(),freq="W")
    chosen["semana"]=pd.to_datetime(chosen.date).dt.to_period("W")
    matrix=chosen.pivot_table(index="semana",columns="familia",values="lucro_cent",aggfunc="sum",fill_value=0).reindex(index=calendar,columns=["total","asiatico"],fill_value=0).fillna(0)
    rng=np.random.default_rng(seed)
    ix=rng.integers(0,len(calendar),size=(10000,len(calendar)))
    summary=[]
    for family in ("total","asiatico","conjunto"):
        use=chosen if family=="conjunto" else chosen[chosen.familia==family]
        weekly_profit=matrix.sum(axis=1).to_numpy() if family=="conjunto" else matrix[family].to_numpy()
        weekly_count=use.groupby("semana").size().reindex(calendar,fill_value=0).to_numpy()
        den=weekly_count[ix].sum(axis=1)
        sim=weekly_profit[ix].sum(axis=1)[den>0]/(100*den[den>0])
        summary.append(dict(familia=family,entradas=len(use),lucro_reais=use.lucro_cent.sum()/100,
                            roi=use.lucro_cent.mean()/100,ic_inf=np.quantile(sim,.025) if len(sim) else np.nan,
                            ic_sup=np.quantile(sim,.975) if len(sim) else np.nan,
                            exposicao_max_evento_reais=use.groupby("event").size().max(),
                            semanas=len(calendar),replicas=10000))
    return chosen,pd.DataFrame(summary)


@threadpool_limits.wrap(limits=1)
def study(out=REPORT):
    out=Path(out)
    if out.exists():
        raise ValueError("Escolha diretório novo para preservar o estudo")
    from uuid import uuid4
    stage=out.with_name(out.name+"-"+uuid4().hex+".tmp")
    stage.mkdir(parents=True)
    sources=verify_cache()
    fd=football_games().copy()
    sb,players=tournament()
    fd["fold"]=fd.season.map({"2324":"treino","2425":"validacao","2526":"teste"})
    # Euro 2020 foi disputada em 2021. Divisão por data, sem misturar partidas do dia.
    sb["fold"]=np.where(sb.season=="2024","teste",np.where(sb.date<pd.Timestamp("2021-06-23"),"treino","validacao"))
    details,ranking,cal,prices,models=[],[],[],[],{}
    archive=[]
    for source,frame in [("Football-Data",fd),("StatsBomb",sb)]:
        for stat in LINES:
            for period in PERIODS:
                if f"{stat}_{period}_H" not in frame:
                    continue
                result=parameters(frame,stat,period)
                if result is None:
                    continue
                test,pred,spec,rows=result
                laws={name:PairLaw(mu,alpha) for name,(mu,alpha) in pred.items()}
                winner=laws[spec["name"]]
                m,b=metrics(test,winner,laws["liga"],stat,period)
                if source=="StatsBomb":
                    archive.append(archive_predictions(test,winner,stat,period,spec["name"]))
                details.extend(dict(fonte=source,modelo=spec["name"],**r) for r in m)
                cal.extend(dict(fonte=source,**r) for r in b)
                ranking.extend(dict(fonte=source,estatistica=stat,periodo=period,**r) for r in rows)
                if source=="Football-Data":
                    spec["ligas"]=sorted(test.league.unique())
                    models[stat+"_"+period]=spec
                    if stat=="gols" and period=="FT":
                        prices=price_replay(test,winner)
        print(source,"concluída",flush=True)
    detail=pd.DataFrame(details)
    detail["p_holm"]=holm(detail.p)
    detail["status"]=np.select([detail.n<100,detail.positivos<10,(detail.p_holm<.05)&(detail.ic_sup<0)],
              ["amostra pequena","evento raro","melhora fora da amostra"],default="avaliado sem superioridade demonstrada")
    bets,returns=financial(prices,271828)
    pd.DataFrame(prices).to_csv(stage/"odds_historicas.csv.gz",index=False)
    bets.to_csv(stage/"entradas.csv",index=False)
    fd.groupby(["league","season"]).size().to_csv(stage/"cobertura_ligas.csv")
    sb.to_csv(stage/"eventos_por_partida.csv",index=False)
    players.to_csv(stage/"jogadores.csv.gz",index=False)
    pd.concat(archive,ignore_index=True).to_csv(stage/"previsoes_euro.csv.gz",index=False)
    from .jogadores import player_study
    player_study(players,stage)
    associations=[]
    for (source,league),g in pd.concat([fd,sb],ignore_index=True).groupby(["source","league"]):
        sample=g[g.fold=="teste"]
        counts=pd.DataFrame({s:sample[f"{s}_FT_H"]+sample[f"{s}_FT_A"] for s in LINES if f"{s}_FT_H" in sample}).dropna(axis=1,how="all")
        for i,s in enumerate(counts):
            for other in counts.columns[i+1:]:
                pair=counts[[s,other]].dropna()
                if len(pair)>2 and (pair.nunique()>1).all():
                    associations.append(dict(fonte=source,liga=league,mercado=s,outro=other,
                                             n=len(pair),correlacao=pair.corr().iloc[0,1]))
    pd.DataFrame(associations).to_csv(stage/"correlacoes.csv",index=False)
    atomic(stage/"modelos.json",json.dumps(models,ensure_ascii=False,allow_nan=False).encode())
    atomic(stage/"fontes.json",json.dumps(sources,indent=2).encode())
    page(stage,"Pesquisa multimercado de futebol","Estatísticas regulamentares por contrato. Odds históricas somente onde publicadas. Crédito dos eventos e escalações da Euro: StatsBomb Open Data.",
         [("Resultados por contrato",detail,"validacao.csv"),("Modelos por contagem",pd.DataFrame(ranking),"comparacao.csv"),
          ("Calibração de vitória integral",pd.DataFrame(cal),"calibracao.csv"),("Política unitária retrospectiva",returns,"financeiro.csv")])
    import shutil
    shutil.copyfile(DATA/"sb/statsbomb.png",stage/"statsbomb.png")
    html=stage/"index.html"
    html.write_text(html.read_text(encoding="utf-8").replace("</h1>","</h1><img width='135' alt='StatsBomb' src='statsbomb.png'>",1),encoding="utf-8")
    manifest(stage,dict(seed=271828,finance_edge=.03,train="2324",valid="2425",test="2526"),"historico_observado",
             [stage/"fontes.json"],congelado_em=datetime.now(timezone.utc).isoformat(),n_fd=len(fd),n_sb=len(sb))
    # O manifesto referencia o destino publicado.
    mp=stage/"manifesto.json"
    meta=json.loads(mp.read_text(encoding="utf-8"))
    meta["dados_sha256"]={str(out/"fontes.json"):digest(stage/"fontes.json")}
    atomic(mp,json.dumps(meta,indent=2,ensure_ascii=False).encode())
    from .complementos import extend
    extend(stage)
    # Os insumos da extensão são publicados junto com o estudo.
    ext=stage/"complementos/manifesto.json"
    ext_meta=json.loads(ext.read_text(encoding="utf-8"))
    ext_meta["dados_sha256"]={str(out/Path(k).name):v for k,v in ext_meta["dados_sha256"].items()}
    atomic(ext,json.dumps(ext_meta,indent=2,ensure_ascii=False).encode())
    stage.rename(out)
    return out
