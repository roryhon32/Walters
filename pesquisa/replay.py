import heapq
import json
import numpy as np
import pandas as pd
from .banca import Bank
from .config import ENGINES
from .dados import CONTRACT, EVENT, QUOTE, RESULT, SIDES, validate_quotes, validate_results
from .modelo import forecast, calibration, scores, split_weeks
from .motores import signals
from .relatorios import manifest, page


def scan(quotes,cfg,forecasts=None):
    q = validate_quotes(quotes)
    for k in ("sport","competition",*CONTRACT):
        q = q[q[k] == cfg[k]]
    if q.empty:
        raise ValueError("Nenhuma observação no escopo solicitado")
    rows = []
    for _,group in q.groupby(["event_id","prediction_at",*CONTRACT],sort=True):
        decision = group.prediction_at.iloc[0]
        known = group[(group.collected_at <= decision) & (group.available_at <= decision)]
        # Uma contribuição por fonte. Empates de relógio desempatados por coleta.
        known = known.sort_values(["source","quote_at","collected_at"]).drop_duplicates("source",keep="last")
        known = known.assign(age=(decision-known.quote_at).dt.total_seconds()/60)
        fresh = known[known.age <= cfg["max_age_minutes"]].set_index("source",drop=False)
        probs = forecast(fresh.loc["B365",list(SIDES)].to_numpy(float)) if "B365" in fresh.index else np.full(3,np.nan)
        model_name = "B365"
        key = (group.event_id.iloc[0],decision)
        if forecasts and key in forecasts:
            f = forecasts[key]
            probs = np.array([f[s] for s in SIDES],dtype=float)
            if (pd.Timestamp(f["available_at"]) > decision or not np.isfinite(probs).all()
                    or (probs<0).any() or (probs>1).any() or not np.isclose(probs.sum(),1)):
                raise ValueError("Previsão esportiva inválida ou posterior à decisão")
            model_name = f["model"]
        for row in known.itertuples(index=False):
            refs = fresh[fresh.source != row.source]
            for i,side in enumerate(SIDES):
                price = getattr(row,side)
                ref = refs[side].median() if len(refs) else np.nan
                disc,ev,mask = signals(price,ref,probs[i],cfg)
                active = row.age <= cfg["max_age_minutes"]
                ref_log = np.log(refs[side].to_numpy(float))
                mad = np.median(abs(ref_log-np.median(ref_log))) if len(ref_log)>=3 else np.nan
                robust_z = (np.log(price)-np.median(ref_log))/(1.4826*mad) if mad>1e-10 else np.nan
                rows.append(dict(**{k:getattr(row,k) for k in EVENT+CONTRACT},source=row.source,
                                 quote_at=row.quote_at,collected_at=row.collected_at,available_at=row.available_at,
                                 clock_basis=row.clock_basis,age_minutes=row.age,selection=side,price=price,
                                 reference=ref,references=json.dumps({s:{"odd":r[side],"quote_at":str(r.quote_at),
                                 "available_at":str(r.available_at),"collected_at":str(r.collected_at)}
                                 for s,r in refs.iterrows()},ensure_ascii=False),
                                 discrepancy=disc,robust_z=robust_z,p_model=probs[i],model_source=model_name,ev=ev,
                                 integrity="vencida" if not active else ("sem_referencia" if refs.empty else "completa"),
                                 cause="desconhecida",mask=int(mask) if active else 0))
    cols = EVENT+CONTRACT+["source","quote_at","collected_at","available_at","clock_basis","age_minutes",
            "selection","price","reference","references","discrepancy","robust_z","p_model","model_source","ev","integrity","cause","mask"]
    audit = pd.DataFrame(rows,columns=cols).sort_values("prediction_at",kind="stable")
    history = {}
    previous, movements = [], []
    for row in audit.itertuples():
        key = (row.event_id,row.market,row.period,row.line,row.rules,row.source,row.selection)
        old = history.get(key)
        previous.append(old[1] if old else np.nan)
        movements.append(row.price/old[1]-1 if old and row.quote_at>old[0] else np.nan)
        if old is None or row.quote_at>old[0]:
            history[key] = (row.quote_at,row.price)
    audit["previous_price"] = previous
    audit["movement"] = movements
    audit["unusual_move"] = audit.movement.abs() >= cfg["anomaly"]
    audit["statistical_outlier"] = audit.robust_z.abs() >= 3.5
    return audit


def replay(audit, results, cfg, engine, frac, until=None):
    bank = Bank(cfg["initial_cents"],frac,cfg)
    ledger, pending = [], []
    used, scheduled = set(), set()
    results = results.set_index("event_id")
    openings = max_reserved = max_event = opportunities = 0
    stop = "fim_periodo"
    def log(time,action,event,side,source,amount=0,odd=None):
        ledger.append(dict(horario=time,acao=action,event_id=event,selection=side,source=source,
                           valor_cent=amount,odd=odd,disponivel_cent=bank.cash,reservado_cent=bank.reserved,
                           liquidado_cent=bank.equity,pnl_cent=bank.pnl))
    def drain(time):
        nonlocal stop
        while pending and pending[0][0] <= time:
            ts = pending[0][0]
            while pending and pending[0][0] == ts:
                _,event = heapq.heappop(pending)
                outcome = results.loc[event,"outcome"]
                for key in sorted(k for k in bank.open if k[0]==event):
                    _,side,source = key
                    credit = bank.settle(key,side==outcome,outcome=="V")
                    log(ts,"anulada" if outcome=="V" else "liquidada",event,side,source,credit)
            bank.peak = max(bank.peak, bank.equity)
            if bank.equity >= cfg["target_cents"] and stop == "fim_periodo":
                stop = "meta"
            elif bank.equity <= cfg["floor_cents"] and stop == "fim_periodo":
                stop = "piso"

    for (ts,event),g in audit.groupby(["prediction_at","event_id"],sort=True):
        if until is not None and ts > until:
            continue
        drain(ts)
        opportunities += len(g)
        if stop != "fim_periodo":
            continue
        if not bank.open and bank.stake(event) < cfg["min_cents"]:
            stop = "inviavel"
            continue
        eligible = g[(g["mask"] & ENGINES[engine]) != 0]
        # Uma entrada por evento/contrato/seleção, na melhor odd sinalizada.
        eligible = eligible.sort_values(["selection","price","source"],ascending=[True,False,True]).drop_duplicates("selection")
        for row in eligible.itertuples():
            if (event,row.selection) in used:
                continue
            key = (event,row.selection,row.source)
            stake = bank.reserve(key,event,int(round(row.price*1000)))
            if stake:
                used.add((event,row.selection))
                openings += 1
                log(ts,"aberta",*key,stake,row.price)
                max_reserved = max(max_reserved,bank.reserved)
                max_event = max(max_event,sum(v[1] for v in bank.open.values() if v[0]==event))
            else:
                log(ts,"sem_limite",*key)
        if event not in scheduled and event in results.index and any(k[0]==event for k in bank.open):
            heapq.heappush(pending,(results.loc[event,"collected_at"],event))
            scheduled.add(event)
    drain(until if until is not None else pd.Timestamp.max.tz_localize("UTC"))
    if stop == "fim_periodo" and not bank.open and bank.stake("") < cfg["min_cents"]:
        stop = "inviavel"
    return dict(motor=engine,fracao_bp=frac,observadas=opportunities,entradas=openings,abertas=len(bank.open),
                recusas=0,anulacoes=sum(r["acao"]=="anulada" for r in ledger),
                liquidadas=sum(r["acao"]=="liquidada" for r in ledger),
                saldo_liquidado_cent=bank.equity,disponivel_cent=bank.cash,reservado_cent=bank.reserved,
                pnl_cent=bank.pnl,exposicao_max_cent=max_reserved,exposicao_evento_max_cent=max_event,
                parada=stop),ledger


def analyze(quotes, results, cfg, out, files, until=None, stage=None, forecasts=None):
    q = validate_quotes(quotes)
    events = q[[k for k in EVENT if k != "prediction_at"]].drop_duplicates().copy()
    divisions = None
    if stage is not None:
        divisions = events.assign(divisao=split_weeks(events))
        ids = set(divisions.loc[divisions.divisao == stage,"event_id"])
        results = results[results.event_id.isin(ids)]
        q = q[q.event_id.isin(ids)]
    result = validate_results(results,q)
    audit = scan(q,cfg,forecasts)
    if until is not None:
        audit = audit[audit.prediction_at <= until]
        result = result[result.collected_at <= until]
    out.mkdir(parents=True,exist_ok=True)
    if divisions is not None:
        divisions[["event_id","kickoff","divisao"]].to_csv(out/"divisoes.csv",index=False)
    audit.to_csv(out/"radar.csv",index=False)
    summaries,ledgers = [],[]
    for engine in cfg["engines"]:
        for frac in cfg["fractions_bp"]:
            summary,logs = replay(audit,result,cfg,engine,frac,until)
            summaries.append(summary)
            ledgers.extend(dict(motor=engine,fracao_bp=frac,**v) for v in logs)
    ledger = pd.DataFrame(ledgers,columns=["motor","fracao_bp","horario","acao","event_id","selection","source","valor_cent","odd","disponivel_cent","reservado_cent","liquidado_cent","pnl_cent"])
    tables = [("Políticas virtuais",pd.DataFrame(summaries),"bancas.csv"),("Movimentações",ledger,"movimentos.csv")]
    if len(result) and len(audit):
        metric_rows,bin_rows = [],[]
        for model_name, observed in audit[audit.p_model.notna()].groupby("model_source"):
            first = observed.sort_values("prediction_at").drop_duplicates(["event_id","selection"])
            prob = first.pivot(index="event_id",columns="selection",values="p_model")
            scored = prob.reindex(columns=SIDES).dropna().join(result.set_index("event_id").outcome,how="inner")
            scored = scored[scored.outcome.isin(SIDES)]
            if scored.empty:
                continue
            y = np.array([SIDES.index(x) for x in scored.outcome])
            preds = scored[list(SIDES)].to_numpy()
            for n,p in [(model_name,preds),("uniforme / "+model_name,np.full_like(preds,1/3))]:
                metric_rows.append(dict(modelo=n,**scores(y,p)))
                bin_rows.extend(calibration(y,p,n))
        if metric_rows:
            tables.extend([("Qualidade das probabilidades",pd.DataFrame(metric_rows),"metricas.csv"),
                           ("Calibração",pd.DataFrame(bin_rows),"calibracao.csv")])
    page(out,f"Pesquisa 1X2 · {q.origin.iloc[0]}",
         "Execução virtual à odd observada, condicionada a disponibilidade e limites. Liquidação no horário de coleta do resultado. Saldos e exposições em centavos. Cada política começa com banca própria. Evidência insuficiente de vantagem.",tables)
    manifest(out,cfg,q.origin.iloc[0],files,corte=str(until),divisao=stage,previsoes=len(q.event_id.unique()))
    return pd.DataFrame(summaries)
