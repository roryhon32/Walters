"""Modelos 1X2 treinados com placares publicados, sem usar odds como entrada."""
import json
import math
from collections import defaultdict
import numpy as np
import pandas as pd
from .dados import metadata
from .forma import short

MODELS = ("poisson", "dixon_coles", "elo", "logistica")


def archive_matches(path, train, cutoff):
    meta = metadata(path)
    if pd.Timestamp(meta["published_at"]) >= cutoff:
        raise ValueError("Arquivo de treino posterior ao corte")
    keys = {(r.kickoff.date().isoformat(),r.HomeTeam,r.AwayTeam) for r in train.itertuples()}
    games = []
    for m in json.loads(path.read_text(encoding="utf-8"))["matches"]:
        key = (m["date"], short(m["team1"]), short(m["team2"]))
        goals = m.get("score",{}).get("ft")
        if goals and key in keys:
            games.append((*key,*goals))
    return sorted(games)


def softmax(x):
    exp = np.exp(x - x.max(axis=-1,keepdims=True))
    return exp / exp.sum(axis=-1,keepdims=True)


def pmf(rate):
    values = [math.exp(-rate)]
    for k in range(1,32):
        values.append(values[-1]*rate/k)
    return np.array(values)


class TeamModel:
    def __init__(self, games):
        if not games:
            raise ValueError("Nenhum placar disponível para treino")
        self.ratings = defaultdict(lambda: 1500.)
        self.home = defaultdict(lambda: np.zeros(3))
        self.away = defaultdict(lambda: np.zeros(3))
        self.league = np.array([1.45,1.12,1.])
        self.draw_rate = .26
        self.rho = 0.
        self.weights = np.zeros((4,3))
        x, y, low_scores = [], [], []
        games = sorted(games)
        last = pd.Timestamp(games[-1][0])
        for day,h,a,hg,ag in games:
            if any(int(g)!=g or g<0 for g in (hg,ag)):
                raise ValueError("Placar inválido")
            lh,la,delta = self.strength(h,a)
            x.append([1,math.log(lh),math.log(la),delta])
            y.append(0 if hg>ag else (1 if hg==ag else 2))
            low_scores.append((lh,la,hg,ag))
            change = 20*((1 if hg>ag else (.5 if hg==ag else 0))-1/(1+10**(-delta)))
            self.ratings[h] += change
            self.ratings[a] -= change
            weight = 2**(-(last-pd.Timestamp(day)).days/120)
            record = weight*np.array([hg,ag,1.])
            self.home[h] += record
            self.away[a] += record
            self.league += record
        self.draw_rate = (y.count(1)+1)/(len(y)+3)
        # Verossimilhança dos quatro placares baixos, apenas no treino.
        def likelihood(rho):
            factors = [self.factor(h,a,i,j,rho) for h,a,i,j in low_scores]
            return np.log(factors).sum() if min(factors)>0 else -np.inf
        self.rho = max(np.linspace(-.12,.12,25),key=likelihood)
        features,labels = np.asarray(x),np.eye(3)[y]
        for _ in range(400):
            grad = features.T @ (softmax(features@self.weights)-labels)/len(labels)
            grad[1:] += .03*self.weights[1:]
            self.weights -= .3*grad

    def strength(self,h,a):
        league = self.league[:2]/self.league[2]
        hv,av = self.home[h],self.away[a]
        home = (hv[:2]+6*league)/(hv[2]+6)
        away = (av[:2]+6*league)/(av[2]+6)
        lh,la = np.clip(home*away/league,.08,5.)
        return lh,la,(self.ratings[h]-self.ratings[a]+65)/400

    @staticmethod
    def factor(h,a,i,j,r):
        if (i,j)==(0,0):
            return 1-h*a*r
        if (i,j)==(1,0):
            return 1+a*r
        if (i,j)==(0,1):
            return 1+h*r
        if (i,j)==(1,1):
            return 1-r
        return 1.

    def predict(self,h,a,name):
        lh,la,delta = self.strength(h,a)
        if name == "logistica":
            return softmax(np.array([1,math.log(lh),math.log(la),delta])@self.weights)
        if name == "elo":
            ratio = 10**delta
            draws = 2*self.draw_rate/(1-self.draw_rate)*math.sqrt(ratio)
            w = np.array([ratio,draws,1])
            return w/w.sum()
        if name not in ("poisson","dixon_coles"):
            raise ValueError(f"Modelo desconhecido: {name}")
        matrix = np.outer(pmf(lh),pmf(la))
        if name == "dixon_coles":
            rho = np.clip(self.rho, -.99/max(lh,la), .99/(lh*la))
            for i in range(2):
                for j in range(2):
                    matrix[i,j] *= self.factor(lh,la,i,j,rho)
        probs = np.array([np.tril(matrix,-1).sum(),np.trace(matrix),np.triu(matrix,1).sum()])
        return probs/probs.sum()
