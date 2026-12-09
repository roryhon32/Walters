"""Distribuições marginais de contagens com covariáveis disponíveis antes da decisão."""
from collections import defaultdict, deque
import math
import numpy as np
import pandas as pd
from scipy.special import gammaln
from scipy.stats import poisson, nbinom
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import PoissonRegressor
from .contratos import LINES

NAMES=("liga","hierarquico","binomial_negativa","regressao_poisson","gradient_boosting")


class History:
    def __init__(self, prior):
        self.prior=prior
        self.stats={}
        self.recent={}
        self.recent_ratios={}
        self.global_rel={}

    @staticmethod
    def key(*parts):
        return "|".join(str(p) for p in parts)

    def rate(self,key,prior,n):
        total,count=self.stats.get(key,(0.,0))
        return (total+n*prior)/(count+n)

    def rel_rate(self,key,n):
        total,count=self.global_rel.get(key,(0.,0))
        return (total+n*1.)/(count+n)

    def features(self,league,team,opponent,side,ref=""):
        k=self.key
        venue=self.rate(k(league,side),self.prior,12)
        g_att=venue*self.rel_rate(k(team,"for"),20)
        g_def=venue*self.rel_rate(k(opponent,"against"),20)
        attack=self.rate(k(league,team,"for",side),g_att,8)
        defence=self.rate(k(league,opponent,"against",side),g_def,8)
        if self.recent_ratios:
            rec_r=self.recent_ratios.get(k(league,team,"for"),[])
            agn_r=self.recent_ratios.get(k(league,opponent,"against"),[])
            rec=venue*((sum(rec_r)+6.)/(len(rec_r)+6.))
            against=venue*((sum(agn_r)+6.)/(len(agn_r)+6.))
        else:
            # Compatibilidade com históricos congelados legados: ajusta pela razão de mando da liga.
            other="A" if side=="H" else "H"
            league_avg=max(.05,.5*(venue+self.rate(k(league,other),self.prior,12)))
            scale=venue/league_avg
            rec=float(np.mean(self.recent.get(k(league,team),[league_avg])))*scale
            against=float(np.mean(self.recent.get(k(league,opponent,"against"),[league_avg])))*scale
        official=self.rate(k(league,ref,"ref"),venue,20) if ref else venue
        return [venue,attack,defence,rec,against,official]

    def update(self,league,h,a,x,y,ref):
        vh=self.rate(self.key(league,"H"),self.prior,12)
        va=self.rate(self.key(league,"A"),self.prior,12)
        for team,opp,side,val,v_side in [(h,a,"H",x,vh),(a,h,"A",y,va)]:
            ratio=val/max(.05,v_side)
            for key in (self.key(league,side),self.key(league,team,"for",side),self.key(league,opp,"against",side)):
                total,n=self.stats.get(key,(0.,0))
                self.stats[key]=(total+val,n+1)
            for gkey in (self.key(team,"for"),self.key(opp,"against")):
                total,n=self.global_rel.get(gkey,(0.,0))
                self.global_rel[gkey]=(total+ratio,n+1)
            if ref:
                key=self.key(league,ref,"ref")
                total,n=self.stats.get(key,(0.,0))
                self.stats[key]=(total+val,n+1)
            for key in [self.key(league,team),self.key(league,opp,"against")]:
                self.recent[key]=(self.recent.get(key,[])+[val])[-6:]
            for rkey in [self.key(league,team,"for"),self.key(league,opp,"against")]:
                self.recent_ratios[rkey]=(self.recent_ratios.get(rkey,[])+[ratio])[-6:]

    def dump(self):
        return dict(prior=self.prior,stats=self.stats,recent=self.recent,
                    recent_ratios=self.recent_ratios,global_rel=self.global_rel)

    @classmethod
    def restore(cls,data):
        obj=cls(data["prior"])
        obj.stats=data["stats"]
        obj.recent=data["recent"]
        obj.recent_ratios=data.get("recent_ratios",{})
        obj.global_rel=data.get("global_rel",{})
        return obj


def features(frame,stat,period):
    hcol,acol=f"{stat}_{period}_H",f"{stat}_{period}_A"
    frame=frame.dropna(subset=[hcol,acol]).sort_values(["date","event"]).reset_index(drop=True)
    hist=History(max(.05,LINES[stat]/(2 if period=="FT" else 4)))
    pending=deque()
    x,y=[],[]
    for row in frame.to_dict("records"):
        date=row["date"]
        while pending and pending[0][0] <= date-pd.Timedelta(days=7):
            _,args=pending.popleft()
            hist.update(*args)
        h,a=row[hcol],row[acol]
        if not all(np.isfinite(n) and n>=0 and int(n)==n for n in (h,a)):
            raise ValueError(f"Contagem inválida em {row['event']} / {stat}")
        args=(row["league"],row["home"],row["away"])
        # Árbitro da súmula pós-jogo não tem timestamp pré-jogo no histórico.
        x.extend([hist.features(*args,"H"),hist.features(args[0],args[2],args[1],"A")])
        y.extend([int(h),int(a)])
        pending.append((date,(*args,int(h),int(a),row["ref"])))
    while pending:
        hist.update(*pending.popleft()[1])
    return frame,np.array(x),np.array(y),hist


def hierarchy(x):
    v=np.maximum(.015,x[:,0])
    att=np.maximum(.015,x[:,1])/v
    dfn=np.maximum(.015,x[:,2])/v
    rec=np.maximum(.015,x[:,3])/v
    agn=np.maximum(.015,x[:,4])/v
    return np.maximum(.015,v*(att**.45)*(dfn**.45)*(rec**.15)*(agn**.15))


def estimate_dc_rho(mu_pairs,y_pairs):
    lh,la=mu_pairs[:,0],mu_pairs[:,1]
    hg,ag=y_pairs[:,0],y_pairs[:,1]
    m00=(hg==0)&(ag==0)
    m10=(hg==1)&(ag==0)
    m01=(hg==0)&(ag==1)
    m11=(hg==1)&(ag==1)
    if not (m00|m10|m01|m11).any():
        return 0.
    best_r,best_ll=0.,-np.inf
    for r in np.linspace(-.15,.15,61):
        f=np.ones(len(lh))
        f[m00]=1-lh[m00]*la[m00]*r
        f[m10]=1+la[m10]*r
        f[m01]=1+lh[m01]*r
        f[m11]=1-r
        if f.min()>.05:
            ll=float(np.log(f).sum())
            if ll>best_ll:
                best_ll,best_r=ll,float(r)
    return best_r


def tree_spec(tree):
    t=tree.tree_
    return dict(left=t.children_left.tolist(),right=t.children_right.tolist(),feature=t.feature.tolist(),
                threshold=t.threshold.tolist(),value=t.value.ravel().tolist())


def fit(x,y,*,low_score_corr=False):
    xlog=np.log(np.maximum(.015,x))
    z=y.mean()
    reg=PoissonRegressor(alpha=.2,max_iter=200).fit(xlog,y) if z>0 else None
    gb=GradientBoostingRegressor(n_estimators=28,max_depth=2,min_samples_leaf=20,learning_rate=.05,
                                 random_state=21).fit(xlog,y)
    mu=hierarchy(x)
    alpha=max(0.,float(np.sum((y-mu)**2-y)/np.sum(mu**2)))
    rho=estimate_dc_rho(mu.reshape(-1,2),y.reshape(-1,2)) if low_score_corr and len(y)%2==0 else 0.
    return dict(coef=reg.coef_.tolist() if reg else [0.]*x.shape[1],intercept=reg.intercept_ if reg else math.log(.015),
                alpha=min(5.,alpha),rho=rho,base=float(gb.init_.constant_.item()),
                trees=[tree_spec(t[0]) for t in gb.estimators_])


def estimate(model,x,name):
    x=np.atleast_2d(x)
    if name=="liga":
        pred=x[:,0]
    elif name in ("hierarquico","binomial_negativa"):
        pred=hierarchy(x)
    else:
        lx=np.log(np.maximum(.015,x))
        if name=="regressao_poisson":
            pred=np.exp(np.clip(lx@model["coef"]+model["intercept"],-5,6))
        elif name=="gradient_boosting":
            pred=np.full(len(x),model["base"])
            for t in model["trees"]:
                nodes=np.zeros(len(x),dtype=int)
                l,r,feat,th=map(np.asarray,(t["left"],t["right"],t["feature"],t["threshold"]))
                for _ in range(2):
                    active=l[nodes]>=0
                    n=nodes[active]
                    nodes[active]=np.where(lx[active,feat[n]]<=th[n],l[n],r[n])
                pred+=.05*np.asarray(t["value"])[nodes]
        else:
            raise ValueError("Modelo desconhecido")
    return np.clip(pred,.015,200),model["alpha"] if name=="binomial_negativa" else 0.


def distribution(mu,alpha):
    # Truncamento controlado por quantil, sem descartar massa relevante.
    law=nbinom(1/alpha,1/(1+mu*alpha)) if alpha>1e-6 else poisson(mu)
    end=int(law.ppf(1-1e-9))
    p=law.pmf(np.arange(end+1))
    return p/p.sum()


def nll(y,mu,alpha):
    if alpha>1e-6:
        return -nbinom.logpmf(y,1/alpha,1/(1+mu*alpha))
    return mu-y*np.log(mu)+gammaln(y+1)


def parameters(frame,stat,period):
    f,x,y,hist=features(frame,stat,period)
    folds=np.repeat(f.fold.to_numpy(),2)
    if any(np.sum(folds==k)<12 for k in ("treino","validacao","teste")):
        return None
    tr,va,te=(folds==k for k in ("treino","validacao","teste"))
    low_corr=stat=="gols" and period=="FT"
    model=fit(x[tr],y[tr],low_score_corr=low_corr)
    rows=[]
    for n in NAMES:
        mu,alpha=estimate(model,x[va],n)
        rows.append(dict(modelo=n,divisao="validacao",n_partidas=int(va.sum()//2),nll=nll(y[va],mu,alpha).mean()))
    winner=min(rows,key=lambda r:r["nll"])["modelo"]
    model=fit(x[tr|va],y[tr|va],low_score_corr=low_corr)
    predictions={}
    for name in dict.fromkeys((winner,"liga")):
        mu,alpha=estimate(model,x[te],name)
        predictions[name]=(mu.reshape(-1,2),alpha)
        rows.append(dict(modelo=name,divisao="teste",n_partidas=int(te.sum()//2),nll=nll(y[te],mu,alpha).mean()))
    # Parâmetros supervisionados congelados antes do teste; estado de contagens atualizado para o futuro.
    return f[f.fold=="teste"].reset_index(drop=True),predictions,dict(name=winner,model=model,history=hist.dump()),rows
