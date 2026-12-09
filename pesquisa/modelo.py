import numpy as np
import pandas as pd
from .dados import SIDES
from .motores import market_prob


def split_weeks(events):
    dates = events.kickoff.dt.tz_convert("UTC").dt.tz_localize(None).dt.to_period("W-SUN")
    weeks = sorted(dates.unique())
    if len(weeks) < 5:
        raise ValueError("São necessárias pelo menos cinco semanas com eventos")
    i = max(1,int(.6*len(weeks)))
    j = min(len(weeks)-1,max(i+1,int(.8*len(weeks))))
    return np.select([dates < weeks[i],dates < weeks[j]],["treino","validacao"],default="teste")


def scores(y, p):
    truth = np.eye(3)[y]
    return dict(brier=np.mean(np.square(truth-p).sum(axis=1)),
                log_loss=-np.log(p[np.arange(len(y)),y]).mean(),partidas=len(y))


def calibration(y, p, name):
    rows = []
    for i,side in enumerate(SIDES):
        for bin_id in np.unique(np.minimum((p[:,i]*10).astype(int),9)):
            use = np.minimum((p[:,i]*10).astype(int),9) == bin_id
            rows.append(dict(modelo=name,selecao=side,faixa=int(bin_id),n=int(use.sum()),
                             prevista=p[use,i].mean(),observada=(y[use]==i).mean()))
    return rows


def forecast(prices):
    return market_prob(prices)
