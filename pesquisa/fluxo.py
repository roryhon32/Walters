"""Ciclo transacional de pesquisa local. O banco é o registro de previsões congeladas."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import urlopen
from uuid import uuid4

import pandas as pd
from .config import ROOT
from .dados import QUOTE, RESULT, fixtures, football_data, metadata, published_results, validate_quotes
from .esportivo import TeamModel
from .relatorios import digest
from .replay import analyze

FIXTURES = "https://football-data.co.uk/fixtures.csv"
SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots (id INTEGER PRIMARY KEY, kind TEXT, path TEXT, sha TEXT, stamp TEXT);
CREATE TABLE IF NOT EXISTS quotes (id INTEGER PRIMARY KEY, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forecasts (event TEXT, decision TEXT, payload TEXT, PRIMARY KEY(event,decision));
CREATE TABLE IF NOT EXISTS results (event TEXT PRIMARY KEY, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS logs (id INTEGER PRIMARY KEY, stamp TEXT, level TEXT, message TEXT);
CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, stamp TEXT, report TEXT, mode TEXT);
"""


def now():
    return pd.Timestamp.now(tz="UTC")


def connect(root):
    root.mkdir(parents=True,exist_ok=True)
    db = sqlite3.connect(root/"pesquisa.sqlite",timeout=90)
    db.executescript(SCHEMA)
    return db


def log(db,level,message):
    db.execute("INSERT INTO logs(stamp,level,message) VALUES (?,?,?)",(now().isoformat(),level,str(message)))


def download(url, kind, raw):
    for attempt in range(3):
        try:
            with urlopen(url,timeout=20) as response:
                dest = urlsplit(response.geturl())
                if dest.scheme != "https" or dest.hostname not in ("football-data.co.uk","www.football-data.co.uk"):
                    raise ValueError("Fonte final fora do adaptador Football-Data")
                data = response.read(8_000_001)
            break
        except (TimeoutError,URLError,OSError):
            if attempt==2:
                raise
            time.sleep(2**attempt)
    if len(data)>8_000_000 or not data.decode("utf-8-sig").startswith("Div,Date,Time,"):
        raise ValueError("Resposta incompatível com CSV Football-Data")
    stamp = now()
    folder = raw / (stamp.strftime("%Y%m%dT%H%M%S%fZ")+"_"+kind)
    folder.mkdir(parents=True)
    path = folder/(kind+".csv")
    path.write_bytes(data)
    info = dict(origin="historico_observado" if kind=="placares" else "acompanhamento_virtual",
                sha256=hashlib.sha256(data).hexdigest(),url=url,collected_at=stamp.isoformat())
    (folder/"fontes.json").write_text(json.dumps({path.name:info}),encoding="utf-8")
    return path


def append_quotes(db,frame):
    for row in validate_quotes(frame).to_dict("records"):
        db.execute("INSERT INTO quotes(payload) VALUES (?)",(json.dumps(row,default=str),))


def load_frame(db,table,columns):
    if table not in ("quotes","results"):
        raise ValueError("Tabela de dados desconhecida")
    rows = db.execute("SELECT payload FROM "+table+" ORDER BY rowid")
    return pd.DataFrame([json.loads(v[0]) for v in rows],columns=columns)


def boot(db,cfg):
    settings = {k:cfg[k] for k in ("sport","competition","market","period","line","rules","initial_cents",
                  "target_cents","floor_cents","min_cents","event_limit_bp","total_limit_bp","cost_bp",
                  "fractions_bp","engines","anomaly","edge","max_age_minutes","stake_mode")}
    signature = json.dumps(settings,sort_keys=True)
    old = db.execute("SELECT value FROM settings WHERE key='politica'").fetchone()
    if old:
        if old[0]!=signature:
            raise ValueError("Esta carteira já possui outra configuração. Use outro diretório de estado.")
        return
    db.execute("INSERT INTO settings VALUES ('politica',?)",(signature,))
    if cfg["competition"]=="E1":
        p = ROOT/"relatorios/coleta_E1_20261208/cotacoes.csv"
        manifest = json.loads((p.parent/"manifesto.json").read_text(encoding="utf-8"))
        expected = next(v for k,v in manifest["dados_sha256"].items() if Path(k.replace(chr(92),"/")).name==p.name)
        if digest(p)!=expected:
            raise ValueError("Coleta inicial diverge do manifesto")
        append_quotes(db,pd.read_csv(p))
        record_snapshot(db,ROOT/"dados/fixtures.csv","cotacoes")
        log(db,"INFO","Importada fotografia histórica do acompanhamento, com decisões originais")


def record_snapshot(db,path,kind):
    meta = metadata(path)
    last = db.execute("SELECT path,sha,stamp FROM snapshots WHERE kind=? ORDER BY id DESC LIMIT 1",(kind,)).fetchone()
    if last and pd.Timestamp(meta["collected_at"]) < pd.Timestamp(last[2]):
        raise ValueError(f"Fotografia fora de ordem: {kind}")
    if last and last[1]==meta["sha256"]:
        return Path(last[0]),False
    db.execute("INSERT INTO snapshots(kind,path,sha,stamp) VALUES (?,?,?,?)",
               (kind,str(path.resolve()),meta["sha256"],meta["collected_at"]))
    return path,True


def learn(scores,cfg):
    games,info = football_data(scores,cfg)
    observed = pd.Timestamp(info["collected_at"])
    history = []
    for r in games[games.FTR.notna()].itertuples():
        hg,ag = float(r.FTHG),float(r.FTAG)
        if not (hg.is_integer() and ag.is_integer() and min(hg,ag)>=0):
            raise ValueError("Gols inválidos no placar publicado")
        if r.FTR != ("H" if hg>ag else "A" if hg<ag else "D") or r.kickoff >= observed:
            raise ValueError("Resultado inconsistente com o placar ou seu relógio")
        history.append((r.kickoff.date().isoformat(),r.HomeTeam,r.AwayTeam,int(hg),int(ag)))
    return TeamModel(history) if history else None


def append_results(db,rows):
    for row in rows.to_dict("records"):
        old = db.execute("SELECT payload FROM results WHERE event=?",(row["event_id"],)).fetchone()
        if old and json.loads(old[0])["outcome"]!=row["outcome"]:
            raise ValueError(f"Resultado conflitante: {row['event_id']}")
        if not old:
            db.execute("INSERT INTO results VALUES (?,?)",(row["event_id"],json.dumps(row,default=str)))


def compatible_quotes(db,quotes):
    previous = load_frame(db,"quotes",QUOTE)
    if previous.empty or quotes.empty:
        return quotes
    def identity(row):
        kickoff = pd.Timestamp(row.kickoff)
        season = kickoff.year - int(kickoff.month < 7)
        return (row.sport,row.competition,season,row.home,row.away)
    known = {identity(r):(r.event_id,pd.Timestamp(r.kickoff)) for r in previous.itertuples()}
    conflict = set()
    for row in quotes.drop_duplicates("event_id").itertuples():
        old = known.get(identity(row))
        if old and old != (row.event_id,row.kickoff):
            conflict.add(row.event_id)
            log(db,"AVISO",f"Calendário divergente, nova previsão isolada: {row.event_id}; registro anterior {old[0]}")
    return quotes[~quotes.event_id.isin(conflict)]


def cycle(cfg,root,season="2627",offline=False,*,sources=None,model_file=None):
    root = Path(root).resolve()
    if not re.fullmatch(r"[0-9]{4}",season) or not re.fullmatch(r"[A-Z0-9]+",cfg["competition"]):
        raise ValueError("Identificador de competição ou temporada inválido")
    mode = "arquivos locais" if offline or sources else "coleta pública"
    with closing(connect(root)) as db:
        try:
            db.execute("BEGIN IMMEDIATE")
            boot(db,cfg)
            if sources:
                score_path,quote_path = sources
            elif offline:
                if cfg["competition"]!="E1":
                    raise ValueError("O exemplo offline de acompanhamento cobre a Championship")
                score_path = ROOT/"dados/apuracoes/20261208T165946668445Z/resultados.csv"
                quote_path = ROOT/"dados/fixtures.csv"
            else:
                score_path = download(f"https://football-data.co.uk/mmz4281/{season}/{cfg['competition']}.csv","placares",root/"raw")
                quote_path = download(FIXTURES,"cotacoes",root/"raw")
            scores,new_scores = record_snapshot(db,score_path,"placares")
            quotes,new_quotes = record_snapshot(db,quote_path,"cotacoes")
            if model_file and not Path(model_file).is_file():
                raise ValueError("Arquivo de seleção solicitado não encontrado")
            model_file = Path(model_file) if model_file else ROOT/f"relatorios/modelos_{cfg['competition']}/selecao.json"
            policy = json.loads(model_file.read_text(encoding="utf-8")) if model_file.exists() else None
            model_sha = digest(model_file) if policy else ""
            previous = db.execute("SELECT value FROM settings WHERE key='modelo_sha'").fetchone()
            if previous is None:
                stored = db.execute("SELECT payload FROM forecasts ORDER BY rowid DESC LIMIT 1").fetchone()
                previous = (json.loads(stored[0]).get("selection_sha",""),) if stored else ("",)
            if new_quotes or new_scores or previous[0]!=model_sha:
                # O aquecimento com a fotografia legada nunca retrodata o novo modelo.
                model = learn(scores,cfg) if policy else None
                if not model:
                    log(db,"AVISO","Sem seleção esportiva ou placares de treino. Referência B365 quando disponível.")
                if policy and policy["competition"]!=cfg["competition"]:
                    raise ValueError("Modelo congelado de outra competição")
                decision = now()
                try:
                    q = fixtures(quotes,cfg,decision)
                except ValueError as exc:
                    if "Nenhuma partida futura" not in str(exc) and "ausente no arquivo" not in str(exc):
                        raise
                    q = pd.DataFrame(columns=QUOTE)
                    log(db,"INFO",str(exc))
                q = compatible_quotes(db,q)
                if len(q):
                    append_quotes(db,q)
                    if model:
                        available = max(pd.Timestamp(metadata(scores)["collected_at"]),pd.Timestamp(policy["congelado_em"]))
                        if available>decision:
                            raise ValueError("Modelo indisponível na decisão")
                        for r in q.drop_duplicates("event_id").itertuples():
                            p = model.predict(r.home,r.away,policy["modelo"])
                            value = dict(zip(("H","D","A"),p))
                            value.update(available_at=str(available),model=policy["modelo"],
                                         training_sha=metadata(scores)["sha256"],selection_sha=model_sha)
                            db.execute("INSERT INTO forecasts VALUES (?,?,?)",(r.event_id,str(decision),json.dumps(value)))
            db.execute("INSERT OR REPLACE INTO settings VALUES ('modelo_sha',?)",(model_sha,))
            all_quotes = load_frame(db,"quotes",QUOTE)
            if len(all_quotes):
                append_results(db,published_results(scores,all_quotes,cfg))
            results = load_frame(db,"results",RESULT)
            preds = {(e,pd.Timestamp(t)):json.loads(v) for e,t,v in db.execute("SELECT * FROM forecasts")}
            run_id = uuid4().hex
            out = root/"rodadas"/run_id
            out.mkdir(parents=True)
            stamp = now()
            if len(all_quotes):
                all_quotes.to_csv(out/"cotacoes.csv",index=False)
                results.to_csv(out/"resultados.csv",index=False)
                forecast_file = out/"previsoes_congeladas.json"
                forecast_file.write_text(json.dumps([dict(event_id=e,prediction_at=str(t),**v) for (e,t),v in preds.items()]),encoding="utf-8")
                analyze(all_quotes,results,cfg,out,[out/"cotacoes.csv",out/"resultados.csv",forecast_file,scores,quotes],stamp,forecasts=preds)
            db.execute("INSERT INTO runs(stamp,report,mode) VALUES (?,?,?)",(str(stamp),run_id,mode))
            log(db,"INFO",f"Ciclo concluído. {len(all_quotes)} cotações, {len(results)} resultados confirmados, {len(preds)} previsões esportivas")
            db.commit()
        except Exception as exc:
            db.rollback()
            log(db,"ERRO",f"{type(exc).__name__}: {exc}")
            db.commit()
            raise
    return out
