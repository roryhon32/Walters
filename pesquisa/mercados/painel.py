"""Projeção de leitura para o painel compartilhado com 1X2."""
from collections import defaultdict
from contextlib import closing
from pathlib import Path
import json
import os
import pandas as pd
import numpy as np
from .acompanhamento import database,bankroll
from .contratos import Contract,credit
from .estudo import REPORT


def rows(p,cols=None):
    frame=pd.read_csv(p,usecols=cols)
    return json.loads(frame.to_json(orient="records",force_ascii=False))


def payload(root,report=REPORT):
    if not (report/"validacao.csv").is_file():
        return None
    out={"metrics":rows(report/"validacao.csv"),"models":rows(report/"comparacao.csv"),"finance":rows(report/"financeiro.csv"),
         "players":rows(report/"jogadores_validacao.csv"),"corr":rows(report/"correlacoes.csv"),
         "playerHistory":rows(report/"previsoes_jogador.csv.gz",["event","nome","mercado","participou","contagem","p","linha"]),
         "events":[], "forecast":[], "exposure":[], "positions":[], "sources":[], "logs":[], "live":[],"bank":None,
         "link":os.path.relpath(report/"index.html",root).replace(os.sep,"/"),
         "logo":os.path.relpath(report/"statsbomb.png",root).replace(os.sep,"/")}
    calibration=rows(report/"calibracao.csv")
    extra=report/"complementos"
    out["bankStudy"]=rows(extra/"banca.csv") if (extra/"banca.csv").is_file() else []
    out["cards"]=rows(extra/"cartoes.csv") if (extra/"cartoes.csv").is_file() else []
    bins={(v["contrato"],v["faixa"]):v for v in calibration if v["fonte"]=="Football-Data"}
    out["archive"]=rows(report/"eventos_por_partida.csv")
    euro=report/"previsoes_euro.csv.gz"
    fields=["event","contrato","modelo","p_integral","p_meia_vitoria","p_devolucao","p_meia_perda","odd_justa","resultado"]
    out["euroForecasts"]=json.loads(pd.read_csv(euro)[fields].to_json(orient="values")) if euro.exists() else []
    out["observedPlayers"]=rows(report/"jogadores.csv.gz",["event","name","team","starter","chutes","no_alvo","gols","amarelos","vermelhos","defesas"])
    if not (root/"mercados.sqlite").exists():
        return out
    with closing(database(root)) as db:
        db.execute("BEGIN")
        out["bank"]=bankroll(db)
        out["events"]=db.execute("SELECT event,league,home,away,kickoff,seen FROM fixtures ORDER BY kickoff,event").fetchall()
        out["sources"]=db.execute("SELECT kind,stamp,sha FROM snapshots WHERE rowid IN (SELECT MAX(rowid) FROM snapshots GROUP BY kind)").fetchall()
        out["logs"]=db.execute("SELECT stamp,level,message FROM journal ORDER BY id DESC LIMIT 15").fetchall()
        quoted={(e,c):(s,p) for e,c,s,p in db.execute("SELECT event,contract,stamp,price FROM quotes ORDER BY stamp")}
        references={(e,c,s):p for e,c,s,p in db.execute("SELECT event,contract,stamp,price FROM reference_prices")}
        out["radar"]=[]
        exposure=defaultdict(list)
        grades=defaultdict(list)
        for event,c,ts,value,actual in db.execute("SELECT event,contract,decision,data,actual FROM predictions ORDER BY event,contract"):
            v=json.loads(value)
            p=v["p"][4]
            b=bins.get((c,min(9,int(p*10))),{})
            stamp,odd=quoted.get((event,c),(v["foto"],v["odd"]))
            win=v["p"][4]+.5*v["p"][3]
            loss=v["p"][0]+.5*v["p"][1]
            ev=win*(odd-1)-loss if odd else None
            if odd is not None:
                ref=references.get((event,c,stamp))
                out["radar"].append([event,c,stamp,odd,ref,odd/ref-1 if ref else None,v["justa"],ev])
            out["forecast"].append([event,c,v["modelo"],p,v["justa"],odd,ev,b.get("ic_inf"),b.get("ic_sup"),stamp,ts,actual,
                                    v["p"][1],v["p"][2],v["p"][3],b.get("n"),v["treino"][1],v["idade_min"],
                                    v.get("diagnostico_arbitro")])
            if actual is not None:
                grades[c].append(float(sum((prob-(g==actual))**2 for g,prob in zip((-1,-.5,0,.5,1),v["p"]))))
        out["live"]=[[c,len(scores),np.mean(scores)] for c,scores in grades.items()]
        for event,family,c,stake,odd,paid,raw in db.execute("SELECT b.event,b.family,b.contract,b.stake,b.price,b.paid,p.data FROM positions b JOIN predictions p USING(event,contract) ORDER BY b.rowid"):
            out["positions"].append([event,c,stake,odd,paid])
            if paid is None:
                exposure[event].append((Contract(**json.loads(raw)["c"]),stake,odd))
        for event,pos in exposure.items():
            # Todos os contratos financeiros aqui dependem do mesmo placar regulamentar.
            limit=int(max(abs(c.line) for c,_,_ in pos))+5
            nets=[sum(credit(int(stake),odd,float(c.grade(h,a)))-stake for c,stake,odd in pos)
                  for h in range(limit+1) for a in range(limit+1)]
            out["exposure"].append([event,len(pos),sum(s for _,s,_ in pos),min(nets),max(nets)])
    return out
