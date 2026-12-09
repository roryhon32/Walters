"""Contratos bilaterais de contagens e liquidação proporcional da unidade."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
import math
import numpy as np


@dataclass(frozen=True)
class Contract:
    stat: str
    period: str
    kind: str
    pick: str
    line: float = 0.
    score: tuple = ()

    def __post_init__(self):
        if self.period not in ("FT","1T","2T") or not math.isfinite(self.line) or self.line*4 != round(self.line*4):
            raise ValueError("Período ou linha inválida")
        valid = {"total":("over","under"),"casa":("over","under"),"fora":("over","under"),
                 "asiatico":("H","A"),"europeu":("H","D","A"),"ambas":("sim","nao"),"placar":("exato",)}
        if self.pick not in valid.get(self.kind,()):
            raise ValueError("Seleção incompatível com o contrato")
        if self.kind=="europeu" and self.line!=int(self.line):
            raise ValueError("Handicap europeu exige linha inteira")
        if self.kind=="placar" and (len(self.score)!=2 or any(type(i)!=int or i<0 for i in self.score)):
            raise ValueError("Placar exato inválido")

    @property
    def key(self):
        return f"{self.stat} / {self.period} / {self.kind} / {self.pick} / "+(":".join(map(str,self.score)) if self.score else f"{self.line:g}")

    def grade(self,h,a):
        if self.kind=="ambas":
            win=(h>0)&(a>0)
            return np.where(win if self.pick=="sim" else ~np.asarray(win),1,-1)
        if self.kind=="placar":
            return np.where((h==self.score[0])&(a==self.score[1]),1,-1)
        if self.kind=="europeu":
            diff=h-a+self.line
            return np.where(np.sign(diff)=={"H":1,"D":0,"A":-1}[self.pick],1,-1)
        if self.kind=="asiatico":
            value=h-a+self.line  # linha indicada sempre da perspectiva do mandante
            direction=1 if self.pick=="H" else -1
        else:
            value={"casa":h,"fora":a,"total":h+a}[self.kind]-self.line
            direction=1 if self.pick=="over" else -1
        if round(self.line*4)%2:
            return direction*(np.sign(value-.25)+np.sign(value+.25))/2
        return direction*np.sign(value)


def credit(stake,price,grade):
    if grade not in (-1,-.5,0,.5,1) or type(stake)!=int or stake<0 or not math.isfinite(price) or price<=1:
        raise ValueError("Crédito virtual inválido")
    g=Decimal(str(grade))
    factor=1+max(g,0)*(Decimal(str(price))-1)+min(g,0)
    return int((stake*factor).quantize(Decimal("1"),rounding=ROUND_HALF_UP))


def player_grade(count,line,pick,*,played,starter=False,participation="entrou"):
    if participation not in ("entrou","titular") or pick not in ("under","over"):
        raise ValueError("Regra individual desconhecida")
    if not played or (participation=="titular" and not starter):
        return 0.
    if count is None or not math.isfinite(count) or count<0 or int(count)!=count:
        raise ValueError("Contagem individual ausente ou inválida")
    return float(Contract("jogador","FT","total",pick,line).grade(count,0))


# Linhas experimentais declaradas antes de observar o retorno da política.
LINES={"gols":2.5,"escanteios":9.5,"amarelos":3.5,"vermelhos":.5,"cartoes":4.5,
       "pontos_disciplina":40.5,"chutes":23.5,"no_alvo":8.5,"faltas":21.5,
       "sofridas":20.5,"impedimentos":3.5,"defesas":5.5,"penaltis":.5}


@lru_cache(None)
def contracts(stat,period):
    base=LINES[stat]
    threshold=base if period=="FT" else max(.5,math.floor(base/2)+.5)
    lines={threshold}
    if stat=="gols":
        lines.update([.5,1.5,2.25,2.5,2.75,3.5])
    family=[Contract(stat,period,kind,pick,line)
            for kind in ("total","casa","fora")
            for line in (sorted(lines) if kind=="total" else [max(.5,math.floor(threshold/2)+.5)])
            for pick in ("over","under")]
    if stat in ("gols","escanteios"):
        family.extend(Contract(stat,period,"asiatico",pick,line) for line in (-1,-.75,-.5,-.25,0,.25,.5,.75,1) for pick in ("H","A"))
    if stat=="gols":
        family.extend(Contract(stat,period,"europeu",pick,line) for line in (-1,0,1) for pick in "HDA")
        family.extend(Contract(stat,period,"ambas",pick) for pick in ("sim","nao"))
        family.extend(Contract(stat,period,"placar","exato",score=(h,a)) for h in range(4) for a in range(4))
    return tuple(family)
