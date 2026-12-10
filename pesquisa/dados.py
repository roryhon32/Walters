import json
from pathlib import Path
import numpy as np
import pandas as pd
from .relatorios import digest

SIDES = ("H","D","A")
KINDS = {"sintetico","historico_observado","acompanhamento_virtual"}
EVENT = ["origin","sport","competition","event_id","home","away","kickoff","prediction_at"]
CONTRACT = ["market","period","line","rules"]
QUOTE = EVENT + CONTRACT + ["source","quote_at","available_at","collected_at","clock_basis",*SIDES]
RESULT = ["origin","event_id","outcome","source","available_at","collected_at"]


def required(df, cols):
    missing = set(cols) - set(df.columns)
    if missing:
        raise ValueError(f"Colunas ausentes: {sorted(missing)}")
    for k in cols:
        if df[k].isna().any() or df[k].astype(str).str.strip().eq("").any():
            raise ValueError(f"Valor vazio em {k}")


def utc(series, name):
    if not series.astype(str).str.contains(r"(?:Z|[+-]\d\d:\d\d)$").all():
        raise ValueError(f"{name} exige data e fuso explícito")
    return pd.to_datetime(series,utc=True,format="mixed",errors="raise")


def validate_quotes(df):
    df = df.copy()
    required(df, QUOTE)
    for k in ("kickoff","prediction_at","quote_at","available_at","collected_at"):
        df[k] = utc(df[k], k)
    if (df.prediction_at >= df.kickoff).any() or (df.quote_at > df.available_at).any():
        raise ValueError("Cronologia inválida: previsão pré-jogo ou disponibilidade da odd")
    if (df.available_at > df.collected_at).any():
        raise ValueError("Disponibilidade posterior à coleta")
    if not set(df.origin) <= KINDS or len(df.origin.unique()) != 1:
        raise ValueError("Escolha uma única origem de dados válida")
    if (df.home == df.away).any():
        raise ValueError("Participantes idênticos")
    for col in SIDES:
        x = pd.to_numeric(df[col],errors="raise")
        if not np.isfinite(x).all() or not x.between(1.001,1000).all() or not np.allclose(x*1000,np.rint(x*1000),rtol=0,atol=1e-7):
            raise ValueError(f"Odd {col} inválida (1.001 a 1000, até três decimais)")
        df[col] = x
    if df[[k for k in EVENT if k != "prediction_at"]].drop_duplicates().event_id.duplicated().any():
        raise ValueError("Metadados conflitantes para o mesmo evento")
    key = ["event_id","prediction_at",*CONTRACT,"source","quote_at","collected_at"]
    if df.duplicated(key).any():
        raise ValueError("Cotação duplicada")
    return df


def validate_results(df, events):
    df = df.copy()
    required(df,RESULT)
    if df.event_id.duplicated().any() or not set(df.outcome) <= {*SIDES,"V"}:
        raise ValueError("Resultado duplicado ou seleção desconhecida")
    for col in ("available_at","collected_at"):
        df[col] = utc(df[col],col)
    if (df.available_at > df.collected_at).any():
        raise ValueError("Resultado coletado antes da publicação")
    event_metadata = events[["event_id", "origin", "kickoff"]].drop_duplicates()
    event_metadata = event_metadata[event_metadata.event_id.isin(df.event_id)]
    if event_metadata.event_id.duplicated().any():
        raise ValueError("Metadados conflitantes para o evento do resultado")
    if not df.event_id.isin(event_metadata.event_id).all():
        raise ValueError("Resultado para evento desconhecido")
    matches = df[["event_id", "origin", "available_at"]].merge(
        event_metadata, on="event_id", suffixes=("", "_evento"), validate="one_to_one"
    )
    if (matches.origin != matches.origin_evento).any() or (matches.available_at < matches.kickoff).any():
        raise ValueError("Origem ou data de divulgação do resultado incompatível")
    return df


def metadata(path):
    meta_path = path.parent / "fontes.json"
    source = json.loads(meta_path.read_text(encoding="utf-8-sig"))[path.name]
    if source["sha256"] != digest(path):
        raise ValueError("SHA-256 diverge do manifesto de origem")
    return source


def football_data(path, cfg):
    if cfg["sport"] != "futebol" or [cfg[k] for k in CONTRACT] != ["1X2","FT","sem_linha","90min+acrescimos"]:
        raise ValueError("Adaptador Football-Data requer futebol 1X2 no tempo regulamentar")
    source = metadata(path)
    raw = pd.read_csv(path,encoding="utf-8-sig")
    required(raw, ["Div"])
    if cfg["competition"] not in set(raw.Div):
        raise ValueError(f"Competição {cfg['competition']} ausente no arquivo")
    d = raw[raw.Div == cfg["competition"]].copy()
    required(d,["Date","Time","HomeTeam","AwayTeam"])
    local = pd.to_datetime(d.Date+" "+d.Time,format="%d/%m/%Y %H:%M")
    d["kickoff"] = local.dt.tz_localize("Europe/London").dt.tz_convert("UTC")
    d["event_id"] = d.Div+"|"+local.dt.strftime("%Y-%m-%d")+"|"+d.HomeTeam+"|"+d.AwayTeam
    if d.event_id.duplicated().any() or (d.HomeTeam == d.AwayTeam).any():
        raise ValueError("Partida duplicada ou inválida")
    return d.sort_values(["kickoff","event_id"]),source


def fixtures(path, cfg, prediction):
    d, meta = football_data(path,cfg)
    if meta["origin"] != "acompanhamento_virtual":
        raise ValueError("Arquivo de acompanhamento esperado")
    clock = pd.Timestamp(meta["collected_at"])
    if prediction.tzinfo is None or prediction < clock:
        raise ValueError("Previsão deve ter fuso e ocorrer após a coleta")
    rows = []
    for _,r in d[d.kickoff > prediction].iterrows():
        for book in ("B365","BFD","BV","BW","PP","SKB","WH","PS"):
            keys = [book+s for s in SIDES]
            if not set(keys) <= set(d.columns) or r[keys].isna().any():
                continue
            rows.append(dict(origin=meta["origin"],sport=cfg["sport"],competition=cfg["competition"],
                             event_id=r.event_id,home=r.HomeTeam,away=r.AwayTeam,kickoff=r.kickoff,
                             prediction_at=prediction,source=book,quote_at=clock,available_at=clock,
                             collected_at=clock,clock_basis="observacao_no_csv; relogio_original_desconhecido",
                             **{k:cfg[k] for k in CONTRACT},**dict(zip(SIDES,r[keys]))))
    if not rows:
        raise ValueError("Nenhuma partida futura com cotações completas nessa fotografia")
    return validate_quotes(pd.DataFrame(rows))


def published_results(path, quotes, cfg):
    games, source = football_data(path,cfg)
    if source["origin"] != "historico_observado":
        raise ValueError("Esperado arquivo público de resultados")
    if "FTR" not in games.columns:
        raise ValueError("Colunas ausentes: ['FTR']")
    events = validate_quotes(quotes)
    if set(events.origin) != {"acompanhamento_virtual"}:
        raise ValueError("A apuração requer eventos do acompanhamento virtual")
    known = games[games.event_id.isin(events.event_id) & games.FTR.notna()]
    rows = [dict(origin="acompanhamento_virtual",event_id=r.event_id,outcome=r.FTR,
                 source=source["url"],available_at=source["collected_at"],
                 collected_at=source["collected_at"]) for r in known.itertuples()]
    return validate_results(pd.DataFrame(rows,columns=RESULT),events)
