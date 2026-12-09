import numpy as np
import pandas as pd
from .config import ENGINES
from .simulacao import many, one, catalogue, REASONS, FIELDS
from .relatorios import chart, manifest, page, wilson


def summarize(frame, cfg, keys):
    out = keys.copy()
    n = len(frame)
    out["trajetorias"] = n
    checks = {"parada_" + v if v == "horizonte" else v: frame.motivo == i for i,v in enumerate(REASONS)}
    for pct in (50, 20, 5):
        checks[f"abaixo_{pct}pct"] = frame.min_cent * 100 < cfg["initial_cents"] * pct
    for label, mask in checks.items():
        k = int(mask.sum())
        out[label] = k/n
        out[label + "_ic_inf"], out[label + "_ic_sup"] = wilson(k, n)
    successes = frame.loc[checks["meta"], "liquidadas"]
    for q in (5,25,50,75,95):
        out[f"saldo_p{q}_reais"] = np.percentile(frame.saldo_cent, q) / 100
        out[f"queda_p{q}"] = np.percentile(frame.queda_max, q)
        out[f"apostas_meta_p{q}"] = np.percentile(successes,q) if len(successes) else np.nan
    out["exposicao_max_reais"] = frame.exposicao_max_cent.max()/100
    for k in FIELDS[4:11]:
        out[k + "_total"] = int(frame[k].sum())
    return out


def run(cfg, out):
    out.mkdir(exist_ok=True, parents=True)
    seeds = np.random.SeedSequence(cfg["seed"]).generate_state(cfg["paths"])
    rows, curves, samples, assumptions = [], [], [], []
    for ix, (scenario, edge, bias) in enumerate(cfg["scenarios"]):
        book = catalogue(cfg, edge)
        assumptions.append(catalogue(cfg,edge,audit_bias=bias).assign(cenario=scenario))
        for engine in cfg["engines"]:
            for frac in cfg["fractions_bp"]:
                for h in cfg["horizons"]:
                    args = (cfg["initial_cents"],cfg["target_cents"],cfg["floor_cents"],
                            cfg["min_cents"],frac,cfg["event_limit_bp"],cfg["total_limit_bp"],
                            cfg["cost_bp"],ENGINES[engine],h,h*cfg["opportunities_per_bet"],
                            int(round(bias*100)), int(round(cfg["persistent_pp"]*100)))
                    dynamic = cfg.get("stake_mode") == "drawdown"
                    frame = pd.DataFrame(many(seeds, book, args, dynamic), columns=FIELDS)
                    keys = dict(cenario=scenario,motor=engine,fracao_bp=frac,horizonte=h)
                    rows.append(summarize(frame,cfg,keys))
                    if ix == 0 and engine == cfg["engines"][-1] and frac == cfg["fractions_bp"][len(cfg["fractions_bp"])//2] and h == max(cfg["horizons"]):
                        order = np.argsort(frame.saldo_cent,kind="stable")
                        for q in (0,.25,.5,.95,1):
                            i = order[int(q*(len(order)-1))]
                            trace = np.full(h+1,-1,dtype=np.int64)
                            one(seeds[i],book,args,trace,dynamic)
                            y = trace[trace>=0]/100
                            label = f"{scenario} {engine} {frac/100:g}% · P{q*100:g} · #{i}"
                            curves.append((label,np.arange(len(y)),y))
                            samples.extend(dict(trajetoria=int(i),quantil=q,liquidadas=j,saldo_reais=v,**keys) for j,v in enumerate(y))
        print(f"{scenario}: {len(rows)} combinações calculadas", flush=True)
    df = pd.DataFrame(rows)
    neutral = [s[0] for s in cfg["scenarios"] if s[1:] == [0,0]]
    if neutral:
        cols = ["motor","fracao_bp","horizonte"]
        base = df[df.cenario == neutral[0]][cols+["meta","saldo_p50_reais"]]
        df = df.merge(base,on=cols,how="left",suffixes=("","_neutro"),validate="many_to_one")
        df["delta_meta_pp"] = 100*(df.meta-df.meta_neutro)
        df["delta_mediana_reais"] = df.saldo_p50_reais - df.saldo_p50_reais_neutro
    if len(df) != len(cfg["scenarios"])*len(cfg["engines"])*len(cfg["fractions_bp"])*len(cfg["horizons"]):
        raise RuntimeError("Grade de experimentos incompleta")
    pd.DataFrame(samples).to_csv(out/"trajetorias.csv",index=False)
    chart(out,curves,"Entradas liquidadas","Saldo liquidado (R$)","trajetorias.png",cfg["initial_cents"]/100)
    page(out,"Monte Carlo · banca virtual", "Dados sintéticos. Frequências e quedas em escala 0–1. IC de Wilson de 95% medem apenas o erro amostral do Monte Carlo sob as premissas e o catálogo fixados. Apostas até a meta usam somente as trajetórias que chegaram. O gráfico seleciona trajetórias por quantil de saldo final.",[("Cenários e políticas",df,"cenarios.csv"),("Amostra das probabilidades e odds do gerador",pd.concat(assumptions),"premissas_amostra.csv")],["trajetorias.png"])
    manifest(out,cfg,"sintetico",gerador="catalogo_1x2_v1",semente=cfg["seed"])
    return df
