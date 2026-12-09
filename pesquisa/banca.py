"""Dinheiro em centavos inteiros, odds em milésimos, taxas em pontos-base."""
from dataclasses import dataclass, field
from numba import njit


@njit(cache=True)
def risk_fraction(fraction, equity, peak, dynamic):
    if dynamic and equity * 5 <= peak * 4:
        return fraction // 2
    return fraction


@njit(cache=True)
def size(equity, reserved, event_reserved, fraction, event_limit, total_limit):
    return max(0, min((equity - reserved) * fraction // 10000,
                      equity * event_limit // 10000 - event_reserved,
                      equity * total_limit // 10000 - reserved, equity - reserved))


@njit(cache=True)
def payout(stake, price, won, void, cost):
    if void:
        return stake
    if not won:
        return 0
    # Comissão sobre lucro positivo. Um único arredondamento half-up.
    return stake + (stake * (price - 1000) * (10000 - cost) + 5000000) // 10000000


@dataclass
class Bank:
    initial: int
    fraction: int
    cfg: dict
    cash: int = field(init=False)
    open: dict = field(default_factory=dict)
    pnl: int = 0

    def __post_init__(self):
        self.cash = self.initial
        self.peak = self.initial

    @property
    def reserved(self):
        return sum(v[1] for v in self.open.values())

    @property
    def equity(self):
        return self.initial + self.pnl

    def stake(self, event):
        event_reserved = sum(v[1] for v in self.open.values() if v[0] == event)
        fraction = risk_fraction(self.fraction, self.equity, self.peak,
                                 self.cfg.get("stake_mode") == "drawdown")
        return size(self.equity, self.reserved, event_reserved, fraction,
                    self.cfg["event_limit_bp"], self.cfg["total_limit_bp"])

    def reserve(self, key, event, price):
        if key in self.open or (price is not None and not 1000 < price <= 1000000):
            raise ValueError("Entrada duplicada ou odd inválida")
        stake = self.stake(event)
        if stake < self.cfg["min_cents"]:
            return 0
        self.cash -= stake
        self.open[key] = (event, stake, price)
        return stake

    def settle(self, key, won=False, void=False):
        _, stake, price = self.open[key]
        if price is None and not void:
            raise ValueError("Liquidação exige preço confirmado")
        credit = stake if void else payout(stake, price, won, False, self.cfg["cost_bp"])
        del self.open[key]
        self.cash += credit
        self.pnl += credit - stake
        return credit
