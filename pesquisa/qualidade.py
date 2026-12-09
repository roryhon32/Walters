"""Diagnóstico estatístico de odds: remoção de margem, anomalias e qualificação."""
import math
import numpy as np

INCORRECT_STATUSES = frozenset({
    "cotacao_vencida",
    "margem_corrompida",
    "incoerencia_cruzada",
    "erro_palpavel",
    "armadilha_modelo",
    "ev_negativo_discrepante",
})


def book_margin(odds):
    """Retorna o overround (soma dos inversos menos 1) de um vetor/matriz de odds."""
    arr = np.asarray(odds, dtype=float)
    squeeze = arr.ndim == 1
    mat = np.atleast_2d(arr)
    valid = np.isfinite(mat).all(axis=1) & (mat > 1.0).all(axis=1)
    out = np.full(len(mat), np.nan, dtype=float)
    if valid.any():
        out[valid] = np.sum(1.0 / mat[valid], axis=1) - 1.0
    return float(out[0]) if squeeze else out


def power_devig(odds):
    """Remove a margem pelo método de potência: sum((1/O_i)^k) = 1.

    Corrige o viés favorito-azarão (favorite-longshot bias) em que casas
    aplicam margem proporcionalmente maior nas seleções de menor probabilidade.
    """
    arr = np.asarray(odds, dtype=float)
    squeeze = arr.ndim == 1
    mat = np.atleast_2d(arr)
    out = np.full_like(mat, np.nan, dtype=float)
    valid = np.isfinite(mat).all(axis=1) & (mat > 1.0).all(axis=1)
    if not valid.any():
        return out[0] if squeeze else out
    inv = 1.0 / mat[valid]
    lo = np.full(inv.shape[0], 0.05, dtype=float)
    hi = np.full(inv.shape[0], 12.0, dtype=float)
    for _ in range(42):
        mid = 0.5 * (lo + hi)
        val = np.sum(inv ** mid[:, None], axis=1) - 1.0
        lo = np.where(val > 0.0, mid, lo)
        hi = np.where(val <= 0.0, mid, hi)
    k = 0.5 * (lo + hi)
    probs = inv ** k[:, None]
    probs /= probs.sum(axis=1, keepdims=True)
    out[valid] = probs
    return out[0] if squeeze else out


def cross_market_inconsistent(p_1x2, ah_line=None, p_ah_home=None, tol=0.055):
    """Verifica identidades e cotas exatas de não-arbitragem (Fréchet) entre 1X2 e Handicap Asiático.

    Relações exatas livres de modelo para probabilidades condicionais à parcela decidida:
    - AH -0.5 H == p_H
    - AH -0.25 H == p_H / (1 - 0.5 * p_D)
    - AH  0.0 H == p_H / (1 - p_D)
    - AH +0.25 H == (p_H + 0.5 * p_D) / (1 - 0.5 * p_D)
    - AH +0.5 H == p_H + p_D
    - AH < -0.5 H => P_AH(H) <= p_H
    - AH > +0.5 H => P_AH(H) >= p_H + p_D
    """
    if p_1x2 is None or ah_line is None or p_ah_home is None:
        return False
    p = np.asarray(p_1x2, dtype=float)
    if p.shape != (3,) or not np.isfinite(p).all() or not np.isfinite(ah_line) or not np.isfinite(p_ah_home):
        return False
    if (p <= 0).any() or not np.isclose(p.sum(), 1.0, atol=1e-3):
        return False
    ph, pd_draw, _ = float(p[0]), float(p[1]), float(p[2])
    line = round(float(ah_line) * 4) / 4.0
    pah = float(p_ah_home)
    if line == -0.5:
        return abs(pah - ph) > tol
    if line == -0.25:
        expected = ph / max(1e-9, 1.0 - 0.5 * pd_draw)
        return abs(pah - expected) > tol
    if line == 0.0:
        expected = ph / max(1e-9, 1.0 - pd_draw)
        return abs(pah - expected) > tol
    if line == 0.25:
        expected = (ph + 0.5 * pd_draw) / max(1e-9, 1.0 - 0.5 * pd_draw)
        return abs(pah - expected) > tol
    if line == 0.5:
        return abs(pah - (ph + pd_draw)) > tol
    if line < -0.5:
        return pah > ph + tol
    return pah < (ph + pd_draw) - tol


def evaluate_odd(price, win_sport, loss_sport, *, q_market=np.nan, source_margin=np.nan,
                 discrepancy=np.nan, robust_z=np.nan, active=True, cross_inconsistent=False,
                 is_three_way=False, edge_min=0.015, anomaly_min=0.04, cost_bp=0,
                 weight_market=0.75, n_eff=120, min_sample=25):
    """Classifica estatisticamente uma cotação e estima seu retorno esperado calibrado e conservador."""
    if price is None or not math.isfinite(price) or price <= 1.0:
        return dict(status="sem_cotacao", incorreta=False, qualificada=False,
                    q_calibrada=np.nan, odd_justa_calibrada=np.nan, sigma_q=np.nan,
                    ev_esportivo=np.nan, ev_mercado=np.nan, ev_calibrado=np.nan,
                    ev_conservador=np.nan)

    win_s = float(win_sport)
    loss_s = float(loss_sport)
    decided = win_s + loss_s
    if not math.isfinite(decided) or decided <= 1e-9:
        return dict(status="modelo_indisponivel", incorreta=False, qualificada=False,
                    q_calibrada=np.nan, odd_justa_calibrada=np.nan, sigma_q=np.nan,
                    ev_esportivo=np.nan, ev_mercado=np.nan, ev_calibrado=np.nan,
                    ev_conservador=np.nan)

    q_sport = np.clip(win_s / decided, 1e-6, 1.0 - 1e-6)
    net_gain = (float(price) - 1.0) * (1.0 - float(cost_bp) / 10000.0)
    ev_sport = decided * (q_sport * net_gain - (1.0 - q_sport))

    has_mkt = q_market is not None and math.isfinite(q_market) and 0.0 < float(q_market) < 1.0
    if has_mkt:
        qm = float(q_market)
        ev_mkt = decided * (qm * net_gain - (1.0 - qm))
        w = float(np.clip(weight_market, 0.0, 1.0))
        q_cal = float(np.clip(w * qm + (1.0 - w) * q_sport, 1e-6, 1.0 - 1e-6))
        diff_term = 0.25 * (q_sport - qm) ** 2
    else:
        qm = np.nan
        ev_mkt = np.nan
        q_cal = float(q_sport)
        diff_term = 0.0

    sample_n = max(float(n_eff) if n_eff is not None and math.isfinite(n_eff) else 25.0, 25.0)
    sigma_q = math.sqrt(q_cal * (1.0 - q_cal) / sample_n + diff_term)
    q_low = max(1e-6, q_cal - sigma_q)

    ev_cal = decided * (q_cal * net_gain - (1.0 - q_cal))
    ev_cons = decided * (q_low * net_gain - (1.0 - q_low))
    fair_cal = 1.0 + (1.0 - q_cal) / q_cal

    max_margin = (0.16 if is_three_way else 0.115) if has_mkt else 0.30
    has_margin = source_margin is not None and math.isfinite(source_margin)
    has_disc = discrepancy is not None and math.isfinite(discrepancy)
    has_rz = robust_z is not None and math.isfinite(robust_z)

    if not active:
        status = "cotacao_vencida"
    elif has_margin and (float(source_margin) < -0.005 or float(source_margin) > max_margin):
        status = "margem_corrompida"
    elif cross_inconsistent:
        status = "incoerencia_cruzada"
    elif (has_rz and float(robust_z) >= 3.5 and has_disc and float(discrepancy) > 0.20) or (
            has_mkt and ev_mkt > 0.25):
        status = "erro_palpavel"
    elif has_mkt and ev_sport >= edge_min and (q_sport - qm > 0.08) and ev_mkt < -0.02:
        status = "armadilha_modelo"
    elif has_disc and float(discrepancy) >= anomaly_min and ev_cal < 0.0:
        status = "ev_negativo_discrepante"
    elif (ev_cal >= edge_min and ev_cons > 0.0 and (not has_mkt or ev_mkt >= -0.005)
          and (n_eff is None or not math.isfinite(n_eff) or n_eff >= min_sample)):
        status = "estatistica_boa"
    else:
        status = "sem_vantagem"

    return dict(
        status=status,
        incorreta=status in INCORRECT_STATUSES,
        qualificada=status == "estatistica_boa",
        q_calibrada=q_cal,
        odd_justa_calibrada=fair_cal,
        sigma_q=sigma_q,
        ev_esportivo=ev_sport,
        ev_mercado=ev_mkt,
        ev_calibrado=ev_cal,
        ev_conservador=ev_cons,
    )


def kelly_fraction_bp(ev_conservador, price, cap_bp, *, cost_bp=0, scale=0.25):
    """Fração prudente de Kelly (padrão 1/4 de Kelly sobre o EV conservador), limitada por cap_bp."""
    if (ev_conservador is None or not math.isfinite(ev_conservador) or ev_conservador <= 0.0
            or price is None or not math.isfinite(price) or price <= 1.0 or cap_bp <= 0):
        return 0
    net_gain = (float(price) - 1.0) * (1.0 - float(cost_bp) / 10000.0)
    if net_gain <= 1e-6:
        return 0
    raw_bp = int(round(10000.0 * float(scale) * float(ev_conservador) / net_gain))
    return max(0, min(int(cap_bp), raw_bp))
