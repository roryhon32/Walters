import numpy as np


def signals(price, reference, probability, cfg):
    discrepancy = price / reference - 1
    edge = probability * (price - 1) * (1 - cfg["cost_bp"] / 10000) - (1 - probability)
    return discrepancy, edge, (discrepancy >= cfg["anomaly"]) * 1 + (edge >= cfg["edge"]) * 2


def market_prob(prices):
    inverse = 1 / np.asarray(prices, dtype=float)
    return inverse / inverse.sum(axis=-1, keepdims=True)
