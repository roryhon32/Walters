import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "config/base.json"
ENGINES = {"A": 1, "B": 2, "AB": 3}


def load(path=BASE):
    cfg = json.loads(BASE.read_text(encoding="utf-8"))
    if Path(path).resolve() != BASE:
        updates = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        unknown = updates.keys() - cfg.keys()
        if unknown:
            raise ValueError(f"Chaves de configuração desconhecidas: {unknown}")
        cfg.update(updates)
    check(cfg)
    return cfg


def check(c):
    if c["stake_mode"] not in ("fixa", "drawdown"):
        raise ValueError("stake_mode exige fixa ou drawdown")
    if c["market"] != "1X2" or not all(isinstance(c[k], str) and c[k].strip()
                                       for k in ("sport", "competition", "period", "line", "rules")):
        raise ValueError("O adaptador exige mercado 1X2 e identificadores de escopo preenchidos.")
    for k in ("paths", "book_size", "initial_cents", "min_cents", "opportunities_per_bet",
              "total_limit_bp", "event_limit_bp", "target_cents", "max_age_minutes"):
        if type(c[k]) is not int or c[k] < 1:
            raise ValueError(f"{k} exige um inteiro positivo")
    for k in ("seed", "floor_cents", "cost_bp"):
        if type(c[k]) is not int or c[k] < 0:
            raise ValueError(f"{k} exige um inteiro não negativo")
    if not c["floor_cents"] < c["initial_cents"] < c["target_cents"] <= 100_000_000:
        raise ValueError("Exige piso < inicial < meta, em centavos, até 100 milhões de centavos.")
    for k in ("fractions_bp", "horizons", "engines"):
        if not c[k] or len(set(c[k])) != len(c[k]):
            raise ValueError(f"Lista {k} vazia ou com duplicatas")
    if not set(c["engines"]) <= ENGINES.keys():
        raise ValueError("Motores aceitos: A, B, AB")
    if any(type(x) is not int or x < 1 for x in c["fractions_bp"] + c["horizons"]):
        raise ValueError("Frações e horizontes devem ser inteiros positivos")
    if max(c["fractions_bp"] + [c["event_limit_bp"], c["total_limit_bp"], c["cost_bp"]]) > 10000:
        raise ValueError("Limite acima de 100%")
    for k in ("refuse_base","void_base","reprice_base","delay_base"):
        if not 0 <= c[k] <= 1:
            raise ValueError(f"{k} fora de [0,1]")
    if not (0 <= c["persistent_pp"] <= 3 and 0 <= c["anomaly"] and math.isfinite(c["anomaly"])
            and math.isfinite(c["edge"])):
        raise ValueError("Limiar ou erro persistente inválido")
    if not c["scenarios"] or len({s[0] for s in c["scenarios"]}) != len(c["scenarios"]):
        raise ValueError("Cenários vazios ou repetidos")
    for name, edge, bias in c["scenarios"]:
        if not name or not -0.1 <= edge <= 0.1 or not 0 <= bias <= 10:
            raise ValueError("Cenário fora do suporte do gerador")
