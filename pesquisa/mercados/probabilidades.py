import numpy as np
from scipy.stats import nbinom, poisson
from .contratos import Contract

GRADES = np.array([-1., -.5, 0., .5, 1.])


class PairLaw:
    """Distribuições de liquidação, condicionadas a intensidades e dependência em placares baixos."""
    def __init__(self, means, alpha, rho=0.0):
        mu = np.asarray(means, float).reshape(-1, 2)
        if not np.isfinite(mu).all() or (mu <= 0).any() or alpha < 0 or not np.isfinite(rho):
            raise ValueError("Parâmetros inválidos")
        maximum = mu.max()
        if alpha > 1e-6:
            k = max(1, int(nbinom.ppf(1 - 1e-9, 1 / alpha, 1 / (1 + maximum * alpha))))
            axis = np.arange(k + 1)
            mass = nbinom.pmf(axis, 1 / alpha, 1 / (1 + mu[:, :, None] * alpha))
        else:
            k = max(1, int(poisson.ppf(1 - 1e-9, maximum)))
            axis = np.arange(k + 1)
            mass = poisson.pmf(axis, mu[:, :, None])
        mass /= mass.sum(axis=2, keepdims=True)
        h0, a0 = mass[:, 0, :].copy(), mass[:, 1, :].copy()
        n = len(mu)
        total = np.zeros((n, 2 * k + 1))
        diff = np.zeros_like(total)
        for i in axis:
            cross = h0[:, i, None] * a0
            total[:, i:i + k + 1] += cross
            diff[:, i:i + k + 1] += cross[:, ::-1]

        self.corners = None
        if abs(rho) > 1e-9:
            lh, la = mu[:, 0], mu[:, 1]
            lo = -0.95 / np.maximum(np.maximum(lh, la), 1e-6)
            hi = 0.95 / np.maximum(lh * la, 1e-6)
            r = np.clip(rho, lo, hi)
            d00 = -r * lh * la * h0[:, 0] * a0[:, 0]
            d10 = r * la * h0[:, 1] * a0[:, 0]
            d01 = r * lh * h0[:, 0] * a0[:, 1]
            d11 = -r * h0[:, 1] * a0[:, 1]
            z = np.maximum(1e-12, 1.0 + d00 + d10 + d01 + d11)
            c00 = np.maximum(0.0, h0[:, 0] * a0[:, 0] + d00) / z
            c10 = np.maximum(0.0, h0[:, 1] * a0[:, 0] + d10) / z
            c01 = np.maximum(0.0, h0[:, 0] * a0[:, 1] + d01) / z
            c11 = np.maximum(0.0, h0[:, 1] * a0[:, 1] + d11) / z
            self.corners = {(0, 0): c00, (1, 0): c10, (0, 1): c01, (1, 1): c11}
            self.z = z
            self.h_ind, self.a_ind = h0, a0

            h = h0.copy()
            a = a0.copy()
            h[:, 0] += d00 + d01
            h[:, 1] += d10 + d11
            a[:, 0] += d00 + d10
            a[:, 1] += d01 + d11
            self.h = np.maximum(0.0, h) / z[:, None]
            self.a = np.maximum(0.0, a) / z[:, None]
            self.h /= self.h.sum(axis=1, keepdims=True)
            self.a /= self.a.sum(axis=1, keepdims=True)

            total[:, 0] += d00
            total[:, 1] += d10 + d01
            if total.shape[1] > 2:
                total[:, 2] += d11
            total = np.maximum(0.0, total) / z[:, None]
            total /= total.sum(axis=1, keepdims=True)

            diff[:, k] += d00 + d11
            diff[:, k + 1] += d10
            diff[:, k - 1] += d01
            diff = np.maximum(0.0, diff) / z[:, None]
            diff /= diff.sum(axis=1, keepdims=True)
        else:
            self.h, self.a = h0, a0
            self.h_ind, self.a_ind = h0, a0
            self.z = np.ones(n)

        self.laws = {
            "total": (np.arange(2 * k + 1), total),
            "casa": (axis, self.h),
            "fora": (axis, self.a),
            "diff": (np.arange(-k, k + 1), diff),
        }
        self.cache = {}

    def probabilities(self, c):
        cached = self.cache.get(c.key)
        if cached is not None:
            return cached
        if c.kind in ("ambas", "placar"):
            if c.kind == "ambas":
                p00 = self.corners[(0, 0)] if self.corners is not None else self.h[:, 0] * self.a[:, 0]
                prob = np.clip(1.0 - self.h[:, 0] - self.a[:, 0] + p00, 0.0, 1.0)
                if c.pick == "nao":
                    prob = 1.0 - prob
            else:
                i, j = c.score
                if max(i, j) >= self.h.shape[1]:
                    prob = np.zeros(len(self.h))
                elif self.corners is not None and (i, j) in self.corners:
                    prob = self.corners[(i, j)]
                else:
                    prob = (self.h_ind[:, i] * self.a_ind[:, j]) / self.z
            res = np.stack([1 - prob, prob * 0, prob * 0, prob * 0, prob], axis=1)
            self.cache[c.key] = res
            return res
        dist = c.kind if c.kind in ("total", "casa", "fora") else "diff"
        axis, p = self.laws[dist]
        grades = c.grade(0, axis) if c.kind == "fora" else c.grade(axis, 0)
        res = np.stack([p[:, grades == g].sum(axis=1) for g in GRADES], axis=1)
        self.cache[c.key] = res
        return res


def shares(p):
    win = p[..., 4] + p[..., 3] / 2
    loss = p[..., 0] + p[..., 1] / 2
    fair = 1 + np.divide(loss, win, out=np.full_like(win, np.nan), where=win > 1e-12)
    return win, loss, fair
