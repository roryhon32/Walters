"""Monte Carlo condicional a um catálogo sintético finito de partidas 1X2."""
import numpy as np
from numba import njit, prange
from .banca import size, payout, risk_fraction
from .motores import signals

FIELDS = ("saldo_cent", "min_cent", "queda_max", "exposicao_max_cent", "observadas",
          "entradas", "recusas", "anulacoes", "liquidadas", "alteradas", "por_atraso",
          "motivo", "exposicao_evento_cent")
REASONS = ("meta", "piso", "inviavel", "horizonte", "limite_oportunidades")


def catalogue(cfg, edge, *, audit_bias=None):
    rng = np.random.default_rng([cfg["seed"], 813])
    n = cfg["book_size"]
    home = rng.uniform(.33, .56, n)
    draw = rng.uniform(.23, .31, n)
    p = np.column_stack([home, 1 - home - draw])
    noise = rng.uniform(-.095, .095, p.shape)
    odds = np.round((1 + edge + noise) / p, 3)
    ref = np.round((1 + edge + noise) / (p * rng.uniform(.92, 1.12, p.shape)), 3)
    disc, ev, mask = signals(odds, ref, p, cfg)
    severity = np.abs(disc)
    changed = rng.random(p.shape) < np.minimum(1, cfg["reprice_base"] + severity * .6)
    prices = np.where(changed, np.maximum(1.001, np.round(odds * .97, 3)), odds)
    _, _, after = signals(prices, ref, p, cfg)
    refused = rng.random(p.shape) < np.minimum(1, cfg["refuse_base"] + severity * .4)
    void = rng.random(p.shape) < np.minimum(1, cfg["void_base"] + severity * .18)
    delay = rng.random(n) < np.minimum(1, cfg["delay_base"] + severity.max(axis=1) * .35)
    if audit_bias is not None:
        import pandas as pd
        examples = []
        # Os índices do núcleo são locais à partida. Alternam-se os dois lados cotados.
        pairs = (("H","A","D"),("D","H","A"),("A","D","H"))
        for event in range(min(n,12)):
            labels = pairs[event % 3]
            for direction in (-1,1):
                error = (audit_bias + direction*cfg["persistent_pp"])/100
                model = [*p[event],1-p[event].sum()]
                assumed = [model[0]-error,model[1]-error,model[2]+2*error]
                for side,label in enumerate(labels):
                    examples.append(dict(evento_sintetico=event,selecao=label,erro_persistente_pp=direction*cfg["persistent_pp"],
                                         p_modelo=model[side],p_geradora=assumed[side],
                                         odd=odds[event,side] if side<2 else np.nan,
                                         referencia=ref[event,side] if side<2 else np.nan))
        return pd.DataFrame(examples)
    # Um desfecho categórico por visita ao evento. Índices locais 0/1 cotados, 2 restante.
    return p, np.rint(prices * 1000).astype(np.int64), mask, after, changed, refused, void, delay


@njit(cache=True)
def result_at(u, first, second):
    if u < first:
        return 0
    if u < first + second:
        return 1
    return 2


@njit(cache=True)
def one(seed, book, args, trace, dynamic=False):
    (initial, target, floor, minimum, frac, event_limit, total_limit, cost,
     engine, horizon, cap, bias, persistent) = args
    prob, prices, before, after, changed, refusal, void, delay = book
    np.random.seed(seed)
    error = (bias + persistent * (1 if np.random.random() < .5 else -1)) / 10000
    equity = low = peak = initial
    drawdown = 0.
    max_exp = seen = bets = refusals = voids = settled = repriced = missed = 0
    if len(trace):
        trace[0] = initial
    while True:
        if equity >= target:
            reason = 0
            break
        if equity <= floor:
            reason = 1
            break
        if settled >= horizon:
            reason = 3
            break
        fraction = risk_fraction(frac, equity, peak, dynamic)
        if size(equity, 0, 0, fraction, event_limit, total_limit) < minimum:
            reason = 2
            break
        if seen >= cap:
            reason = 4
            break
        j = np.random.randint(0, len(prob))
        outcome = result_at(np.random.random(), prob[j, 0] - error, prob[j, 1] - error)
        reserved = credit = opened = newly_settled = 0
        for side in range(2):
            if seen >= cap:
                break
            seen += 1
            if not before[j, side] & engine or settled + opened >= horizon:
                continue
            stake = size(equity, reserved, reserved, fraction, event_limit, total_limit)
            if stake < minimum:
                continue
            if changed[j, side]:
                repriced += 1
            if not after[j, side] & engine:
                continue
            if refusal[j, side]:
                refusals += 1
                continue
            reserved += stake
            bets += 1
            opened += 1
            credit += payout(stake, prices[j, side], outcome == side, void[j, side], cost)
            if void[j, side]:
                voids += 1
            else:
                newly_settled += 1
        if reserved and delay[j]:
            wait = min(2, cap - seen)
            seen += wait
            missed += wait
        max_exp = max(max_exp, reserved)
        equity += credit - reserved
        low = min(low, equity)
        peak = max(peak, equity)
        drawdown = max(drawdown, (peak - equity) / peak)
        settled += newly_settled
        if len(trace) and newly_settled:
            for k in range(settled - newly_settled + 1, settled + 1):
                trace[k] = equity
    return (equity, low, drawdown, max_exp, seen, bets, refusals, voids,
            settled, repriced, missed, reason, max_exp)


@njit(parallel=True, cache=True)
def many(seeds, book, args, dynamic=False):
    out = np.empty((len(seeds), 13))
    for i in prange(len(seeds)):
        row = one(seeds[i], book, args, np.empty(0, dtype=np.int64), dynamic)
        out[i, :] = np.array((float(row[0]), float(row[1]), row[2], float(row[3]),
                              float(row[4]), float(row[5]), float(row[6]), float(row[7]),
                              float(row[8]), float(row[9]), float(row[10]), float(row[11]), float(row[12])))
    return out
