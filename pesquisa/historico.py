import numpy as np
import pandas as pd
from .dados import SIDES, football_data, required
from .modelo import calibration, forecast, scores, split_weeks
from .relatorios import chart, manifest, page
from .forma import conditional_book, freeze


def evaluate(path, cfg, out, final=False):
    d, source = football_data(path,cfg)
    if source["origin"] != "historico_observado":
        raise ValueError("O benchmark exige histórico observado")
    out.mkdir(parents=True,exist_ok=True)
    d["divisao"] = split_weeks(d)
    d[["event_id","kickoff","divisao"]].to_csv(out/"divisoes.csv", index=False)
    stage = "teste" if final else "validacao"
    train = d[d.divisao == "treino"]
    sample = d[d.divisao == stage].copy()
    cols = ["B365"+s for s in SIDES]
    def probabilities(frame):
        required(frame,cols)
        x = frame[cols].to_numpy(float)
        if not np.isfinite(x).all() or (x <= 1).any():
            raise ValueError("Odd histórica B365 ausente ou inválida")
        return forecast(x)

    # Referência ajustada só com as probabilidades pré-jogo no treino.
    prior = probabilities(train).mean(axis=0)
    if not set(sample.FTR) <= set(SIDES):
        raise ValueError("Resultado final inválido")
    y = np.array([SIDES.index(v) for v in sample.FTR])
    pred = probabilities(sample)
    metrics, bins, curves = [], [], [("calibração perfeita",[0,1],[0,1])]
    models = [("referencia_liga",np.tile(prior,(len(y),1))),("mercado_sem_margem",pred)]
    extra, info = [], {}
    files = [path,path.parent/"fontes.json"]
    archive = path.parent / f"placares_{cfg['competition']}.json"
    if archive.is_file():
        predictor,schedule,ts,n = freeze(archive,train,sample.kickoff.min())
        models.append(("forma_mando",np.array([predictor(r.HomeTeam,r.AwayTeam) for r in sample.itertuples()])))
        first = sample.kickoff.min().date().isoformat()
        last = sample.kickoff.max().date().isoformat()
        finance,orders = conditional_book(sample,schedule,predictor,cfg,ts,source["collected_at"],first,last)
        extra.append(("Ordens condicionais do modelo de mando",finance,"financeiro.csv"))
        orders.to_csv(out/"ordens.csv",index=False)
        files.append(archive)
        info.update(placares_treino=n,modelo_mando_disponivel_em=str(ts))
    for name,probs in models:
        metrics.append(dict(modelo=name,**scores(y,probs)))
        bins.extend(calibration(y,probs,name))
        for i,s in enumerate(SIDES):
            sample[name+"_"+s] = probs[:,i]
            points = [r for r in bins if r["modelo"]==name and r["selecao"]==s]
            curves.append((f"{name} {s}",[r["prevista"] for r in points],[r["observada"] for r in points]))
    chart(out,curves,"Probabilidade prevista","Frequência observada","calibracao.png")
    sample["fonte"] = "Football-Data / B365 pre-closing"
    sample["disponibilidade"] = "pré-jogo segundo a fonte; instante exato desconhecido"
    sample["coleta_utc"] = source["collected_at"]
    sample["previsao_utc"] = pd.NaT
    sample[["event_id","kickoff","divisao","FTR","fonte","disponibilidade","coleta_utc","previsao_utc",
            *[f"{m['modelo']}_{s}" for m in metrics for s in SIDES]]].to_csv(out/"previsoes.csv",index=False)
    page(out,f"Histórico observado · {cfg['competition']} · {stage}",
         "Estimativas retrospectivas a partir do triplo pré-jogo B365. A referência é a média da liga no treino. O arquivo omite o relógio por fonte e não permite reconstruir execução entre casas. Evidência insuficiente de vantagem financeira.",
         [("Avaliação probabilística",pd.DataFrame(metrics),"metricas.csv"),
          ("Calibração por seleção",pd.DataFrame(bins),"calibracao.csv")]+extra,["calibracao.png"])
    manifest(out,cfg,source["origin"],files,fonte=source,divisao_avaliada=stage,
             contagens=d.divisao.value_counts().to_dict(),**info)
    return metrics
