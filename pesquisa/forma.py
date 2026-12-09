"""Modelo de frequências por mando, congelado no commit histórico."""
from collections import defaultdict
import json
import numpy as np
import pandas as pd
from .dados import metadata, SIDES
from .banca import Bank

NAMES = {
    "Manchester United":"Man United","Ipswich Town":"Ipswich","Newcastle United":"Newcastle",
    "Nottingham Forest":"Nott'm Forest","West Ham United":"West Ham","Leicester City":"Leicester",
    "Brighton & Hove Albion":"Brighton","Manchester City":"Man City","Tottenham Hotspur":"Tottenham",
    "Wolverhampton Wanderers":"Wolves","Blackburn Rovers":"Blackburn","Preston North End":"Preston",
    "Cardiff City":"Cardiff","Hull City":"Hull","Leeds United":"Leeds","Oxford United":"Oxford",
    "Queens Park Rangers":"QPR","Stoke City":"Stoke","Sheffield Wednesday":"Sheffield Weds",
    "Luton Town":"Luton","Coventry City":"Coventry","Derby County":"Derby",
    "West Bromwich Albion":"West Brom","Norwich City":"Norwich","Plymouth Argyle":"Plymouth",
    "Swansea City":"Swansea"}


def short(name):
    base = name.removeprefix("AFC ").removesuffix(" AFC").removesuffix(" FC")
    return NAMES.get(base,base)


def freeze(path,train,first):
    meta = metadata(path)
    published = pd.Timestamp(meta["published_at"])
    if published >= first or meta["origin"] != "historico_observado":
        raise ValueError("Fonte de treino indisponível antes da avaliação")
    # Apenas a identidade do evento vem do índice de treino. O rótulo vem do commit.
    keys = {(r.kickoff.date().isoformat(),r.HomeTeam,r.AwayTeam) for r in train.itertuples()}
    home,away = defaultdict(lambda: np.zeros(3)),defaultdict(lambda: np.zeros(3))
    league = np.ones(3)
    fixtures = []
    for m in json.loads(path.read_text(encoding="utf-8"))["matches"]:
        h,a = short(m["team1"]),short(m["team2"])
        fixtures.append((m["date"],h,a))
        ft = m.get("score",{}).get("ft")
        if not ft or (m["date"],h,a) not in keys:
            continue
        which = 0 if ft[0]>ft[1] else (1 if ft[0]==ft[1] else 2)
        home[h][which] += 1
        away[a][which] += 1
        league[which] += 1
    count = int(league.sum()-3)
    if not count:
        raise ValueError("Nenhum placar publicado corresponde a uma partida do treino")
    prior = league / league.sum()
    def predict(h,a):
        hc,ac = home[h],away[a]
        return ((hc+6*prior)/(hc.sum()+6) + (ac+6*prior)/(ac.sum()+6))/2
    return predict,sorted(fixtures),published,count


def conditional_book(sample, schedule, predict, cfg, published, collected, start, end):
    # O lote de ordens é congelado antes de consultar as odds históricas.
    # A única baixa ocorre na leitura do arquivo de resultados.
    games = {r.event_id:r for r in sample.itertuples()}
    summaries,logs = [],[]
    for frac in cfg["fractions_bp"]:
        bank = Bank(cfg["initial_cents"],frac,cfg)
        orders = []
        for day,h,a in schedule:
            if not start <= day <= end:
                continue
            probs = predict(h,a)
            i = int(probs.argmax())
            event = f"{cfg['competition']}|{day}|{h}|{a}"
            key = (event,SIDES[i])
            # Reserva para ordem condicional. Preço limite só é comparado na avaliação.
            if key in bank.open:
                raise ValueError("Partida repetida no calendário congelado")
            stake = bank.stake(event)
            if stake < cfg["min_cents"]:
                continue
            bank.reserve(key,event,None)
            orders.append((key,h,a,probs[i],stake))
        peak = bank.reserved
        filled = 0
        for key,h,a,p,stake in orders:
            r = games.get(key[0])
            side = key[1]
            price = getattr(r,"B365"+side) if r is not None else np.nan
            ev = p*(price-1)*(1-cfg["cost_bp"]/10000)-(1-p)
            accepted = bool(ev >= cfg["edge"])
            if accepted:
                bank.open[key] = (key[0],stake,int(round(price*1000)))
                credit = bank.settle(key,r.FTR==side)
                filled += 1
            else:
                credit = bank.settle(key,void=True)
            logs.append(dict(fracao_bp=frac,event_id=key[0],selection=side,p_model=p,fonte="B365 pre-closing",
                             previsao_disponivel_em=published,coleta_resultado=collected,odd=price,
                             stake_cent=stake,credito_cent=credit,execucao="liquidada" if accepted else "expirada"))
        summaries.append(dict(modelo="forma_mando",fracao_bp=frac,ordens=len(orders),liquidadas=filled,
                              expiradas=len(orders)-filled,exposicao_max_cent=peak,saldo_final_cent=bank.cash))
    return pd.DataFrame(summaries),pd.DataFrame(logs)
