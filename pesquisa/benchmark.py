"""Seleção cronológica, teste congelado e incerteza pareada por semana."""
import json
import numpy as np
import pandas as pd
from .dados import SIDES, football_data, metadata
from .esportivo import MODELS, TeamModel, archive_matches
from .forma import conditional_book, freeze
from .modelo import scores, calibration, split_weeks, forecast
from .relatorios import digest, manifest, page


def interval(values,weeks,seed):
    frame = pd.DataFrame({"v":values,"semana":weeks})
    blocks = frame.groupby("semana").v.agg(["sum","count"]).to_numpy()
    rng = np.random.default_rng(seed)
    resampled = blocks[rng.integers(len(blocks),size=(3000,len(blocks)))].sum(axis=1)
    return np.quantile(resampled[:,0]/resampled[:,1],[.025,.975])


def benchmark(path,cfg,out):
    out.mkdir(parents=True,exist_ok=False)
    games,source = football_data(path,cfg)
    archive = path.with_name("placares_"+cfg["competition"]+".json")
    games["divisao"] = split_weeks(games)
    train = games[games.divisao=="treino"]
    val = games[games.divisao=="validacao"]
    history = archive_matches(archive,train,val.kickoff.min())
    team = TeamModel(history)
    prior = forecast(train[["B365"+s for s in SIDES]].to_numpy()).mean(axis=0)
    _,schedule,published,_ = freeze(archive,train,val.kickoff.min())
    metrics,bins,predictions = [],[],[]
    finances = []
    winner = None
    for stage in ("validacao","teste"):
        sample = games[games.divisao==stage]
        model_names = MODELS if stage=="validacao" else [winner]
        models = {n:np.stack([team.predict(r.HomeTeam,r.AwayTeam,n) for r in sample.itertuples()]) for n in model_names}
        market = forecast(sample[["B365"+s for s in SIDES]].to_numpy())
        models.update(mercado=market,liga=np.tile(prior,(len(sample),1)))
        y = np.array([SIDES.index(v) for v in sample.FTR])
        baseline = -np.log(market[np.arange(len(y)),y])
        weeks = sample.kickoff.dt.strftime("%G-%V").to_numpy()
        for name,p in models.items():
            delta = -np.log(p[np.arange(len(y)),y])-baseline
            lo,hi = interval(delta,weeks,cfg["seed"])
            metrics.append(dict(divisao=stage,modelo=name,**scores(y,p),delta_log_mercado=delta.mean(),
                                ic_inf=lo,ic_sup=hi,semanas=len(set(weeks))))
            bins.extend(dict(divisao=stage,**v) for v in calibration(y,p,name))
            predictions.extend(dict(event_id=r.event_id,kickoff=r.kickoff,divisao=stage,modelo=name,
                                    H=z[0],D=z[1],A=z[2],resultado=r.FTR) for r,z in zip(sample.itertuples(),p))
        if stage=="validacao":
            winner = min((m for m in metrics if m["modelo"] in MODELS),key=lambda v:v["log_loss"])["modelo"]
            lock = dict(competition=cfg["competition"],modelo=winner,criterio="menor log loss na validação entre modelos esportivos",
                        congelado_em=pd.Timestamp.now(tz="UTC").isoformat(),fonte_treino=digest(archive),
                        fonte_avaliacao=digest(path),partidas_treino=len(history),rho=team.rho)
            (out/"selecao.json").write_text(json.dumps(lock,ensure_ascii=False,indent=2),encoding="utf-8")
        finance,orders = conditional_book(sample,schedule,lambda h,a:team.predict(h,a,winner),cfg,published,
                        source["collected_at"],sample.kickoff.min().date().isoformat(),sample.kickoff.max().date().isoformat())
        finances.append(finance.assign(modelo=winner,divisao=stage))
        orders.assign(modelo=winner,divisao=stage).to_csv(out/f"ordens_{stage}.csv",index=False)
    pd.DataFrame(predictions).to_csv(out/"previsoes.csv",index=False)
    page(out,"Avaliação dos modelos esportivos · "+cfg["competition"],
         "Seleção no período de validação e avaliação posterior do escolhido no teste. Delta é a diferença de log loss em relação ao mercado. IC percentil de 95% por reamostragem pareada de semanas. A escolha no período de validação torna seu backtest exploratório.",
         [("Modelos",pd.DataFrame(metrics),"metricas.csv"),("Calibração",pd.DataFrame(bins),"calibracao.csv"),
          ("Banca virtual em centavos",pd.concat(finances),"financeiro.csv")])
    manifest(out,cfg,"historico_observado",[path,archive,path.parent/"fontes.json"],selecao=winner)
    return winner
