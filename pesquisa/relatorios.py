from pathlib import Path
import hashlib
import html
import json
import platform
import sys
from importlib.metadata import version
import numpy as np
import pandas as pd
from .config import ROOT


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def manifest(out, cfg, kind, files=(), **extra):
    package=ROOT/"pesquisa"
    code={p.relative_to(package).as_posix():digest(p) for p in sorted(package.rglob("*.py"))}
    data = {str(p): digest(p) for p in files}
    record = dict(origem=kind, config=cfg, dados_sha256=data, codigo_sha256=code,
                  python=sys.version, sistema=platform.platform(),
                  pacotes={p: version(p) for p in ["numpy","pandas","numba","matplotlib"]}, **extra)
    (out / "manifesto.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")


def page(out, title, note, tables, images=()):
    body = ["<!doctype html><html lang='pt-BR'><meta charset='utf-8'><title>",
            html.escape(title), "</title><style>body{font:16px system-ui;margin:3vw;color:#142a31}",
            "section{overflow:auto}table{border-collapse:collapse;font-size:14px}th,td{padding:.45em;border-bottom:1px solid #ccd}",
            "th{background:#e1f1ed}img{max-width:100%}</style><h1>", html.escape(title),
            "</h1><p>", html.escape(note), "</p>"]
    for name in images:
        body.append(f'<img src="{html.escape(name)}" alt="{html.escape(name)}">')
    for label, df, csv in tables:
        df.to_csv(out / csv, index=False)
        body.extend(["<h2>", html.escape(label), "</h2><a href='", html.escape(csv),
                     "'>Baixar CSV completo</a><section>", df.head(300).to_html(index=False,
                     float_format=lambda x: f"{x:.5g}"), "</section>"])
    (out / "index.html").write_text("".join(body) + "</html>", encoding="utf-8")


def wilson(k, n):
    z = 1.95996398454
    p = k / n
    den = 1 + z*z/n
    center = (p + z*z/(2*n)) / den
    half = z * np.sqrt(p*(1-p)/n + z*z/(4*n*n)) / den
    return (0. if k == 0 else center-half, 1. if k == n else center+half)


def chart(out, curves, xlabel, ylabel, name, baseline=None):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 4.6), layout="constrained")
    for label, x, y in curves:
        ax.plot(x, y, label=label)
    if baseline is not None:
        ax.axhline(baseline, color="gray", linestyle=":")
    ax.set(xlabel=xlabel, ylabel=ylabel)
    ax.grid(alpha=.2)
    if curves:
        ax.legend(fontsize=8)
    fig.savefig(out / name, dpi=130)
    plt.close(fig)
