"""Materializa as previsões por partida de um estudo da Euro já publicado."""
import os
import pandas as pd
from threadpoolctl import threadpool_limits
from .estudo import REPORT,archive_predictions
from .contratos import LINES
from .observacoes import PERIODS
from .modelos import parameters
from .probabilidades import PairLaw


@threadpool_limits.wrap(limits=1)
def publish(report=REPORT):
    dest=report/"previsoes_euro.csv.gz"
    if dest.exists():
        return dest
    frame=pd.read_csv(report/"eventos_por_partida.csv",parse_dates=["date"],dtype={"season":str}).fillna({"ref":""})
    selected=pd.read_csv(report/"validacao.csv").query("fonte=='StatsBomb'")
    chunks=[]
    for stat in LINES:
        for period in PERIODS:
            test,preds,spec,_=parameters(frame,stat,period)
            names=selected[(selected.estatistica==stat)&(selected.periodo==period)].modelo.unique()
            if list(names)!=[spec["name"]]:
                raise ValueError("Modelo divergente da seleção arquivada")
            law=PairLaw(*preds[spec["name"]])
            chunks.append(archive_predictions(test,law,stat,period,spec["name"]))
    from uuid import uuid4
    tmp=report/(uuid4().hex+".csv.gz")
    pd.concat(chunks,ignore_index=True).to_csv(tmp,index=False)
    os.replace(tmp,dest)
    return dest
