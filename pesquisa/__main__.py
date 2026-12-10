import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import sqlite3
import time
from urllib.request import urlopen
import pandas as pd
from .config import BASE, ROOT, check, load
from .dados import RESULT, fixtures, published_results
from .experimento import run
from .historico import evaluate
from .replay import analyze


def clock(value):
    ts = pd.Timestamp(value)
    if ts.tzinfo is None:
        raise ValueError("O horário de corte exige fuso explícito")
    return ts


def reais_em_centavos(value):
    if not re.fullmatch(r"[0-9]{1,7}(?:[.,][0-9]{1,2})?", value):
        raise argparse.ArgumentTypeError("Informe reais com até duas casas decimais, como 50,00.")
    whole, _, fraction = value.replace(",", ".").partition(".")
    return 100 * int(whole) + int(fraction.ljust(2, "0"))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Pesquisa esportiva local com banca virtual.")
    parser.add_argument("--config",type=Path,default=BASE,help="JSON com parâmetros ou substituições")
    sub = parser.add_subparsers(dest="cmd",required=True)
    def command(name,help):
        p = sub.add_parser(name,help=help)
        p.add_argument("--out",type=Path,required=True)
        return p
    mc = command("simular","Comparar cenários de Monte Carlo sintéticos")
    mc.add_argument("--paths",type=int,help="Substitui o número de trajetórias")
    mc.add_argument("--saldo-inicial", type=reais_em_centavos, metavar="REAIS",
                    help="Saldo fictício inicial em reais")
    mc.add_argument("--meta", type=reais_em_centavos, metavar="REAIS",
                    help="Saldo fictício que encerra uma trajetória ao ser atingido")
    hist = command("historico","Avaliar as probabilidades no arquivo histórico público")
    hist.add_argument("arquivo",type=Path)
    hist.add_argument("--teste-final",action="store_true")
    capture = command("coletar","Arquivar o CSV público de partidas com carimbo UTC")
    capture.add_argument("--resultados-url",help="URL do CSV de resultados no arquivo de ligas Football-Data")
    settle = command("apurar","Conciliar resultados publicados com os eventos da coleta")
    settle.add_argument("arquivo",type=Path)
    settle.add_argument("cotacoes",type=Path,nargs="+")
    live = command("observar","Congelar previsões pré-jogo a partir de fotografia pública")
    live.add_argument("arquivo",type=Path)
    rep = command("replay","Reconstituir a banca com fotografias e resultados locais")
    rep.add_argument("cotacoes",type=Path,nargs="+")
    rep.add_argument("--resultados",type=Path,nargs="+")
    rep.add_argument("--ate",type=clock)
    rep.add_argument("--divisao",choices=["validacao","teste"])
    bench = command("modelos","Comparar modelos esportivos e avaliar a seleção congelada")
    bench.add_argument("arquivo",type=Path)
    service = sub.add_parser("ciclo",help="Coletar, prever, liquidar e atualizar o painel")
    service.add_argument("--estado",type=Path,default=ROOT/"estado")
    service.add_argument("--offline",action="store_true")
    service.add_argument("--temporada",default="2627")
    service.add_argument("--selecao",type=Path,help="selecao.json do benchmark esportivo da competição")
    service.add_argument("--intervalo-min",type=int,default=0,help="Zero executa um único ciclo")
    panel = sub.add_parser("painel",help="Gerar painel local com o último ciclo confirmado")
    panel.add_argument("--estado",type=Path,default=ROOT/"estado")
    command("auditar","Verificar grades arquivadas e comparar riscos de banca")
    command("estudar-mercados","Executar o benchmark temporal dos mercados de futebol")
    sub.add_parser("fontes-mercados",help="Obter ou verificar temporadas, eventos e escalações públicas")
    multi = sub.add_parser("mercados",help="Atualizar carteira e painel multimercado a partir da última fotografia")
    multi.add_argument("--estado",type=Path,default=ROOT/"estado")
    multi.add_argument("--temporada",default="2627")
    multi.add_argument("--online",action="store_true")
    a = parser.parse_args(argv)
    cfg = load(a.config)
    if a.cmd == "fontes-mercados":
        from .mercados.fontes import acquire
        print(acquire())
    elif a.cmd == "estudar-mercados":
        from .mercados.estudo import study
        print(study(a.out))
    elif a.cmd == "mercados":
        from .mercados.acompanhamento import sync
        from .painel import render
        print(sync(a.estado,a.temporada,a.online),"novas previsões")
        print(render(a.estado))
    elif a.cmd == "auditar":
        from .auditoria import audit
        print(audit(cfg,a.out).to_string(index=False))
    elif a.cmd == "modelos":
        from .benchmark import benchmark
        print(benchmark(a.arquivo,cfg,a.out))
    elif a.cmd == "painel":
        from .painel import render
        print(render(a.estado))
    elif a.cmd == "ciclo":
        from .fluxo import cycle
        from .painel import render
        if a.intervalo_min<0:
            raise ValueError("Intervalo negativo")
        while True:
            try:
                cycle(cfg,a.estado,a.temporada,a.offline,model_file=a.selecao)
                from .mercados.estudo import REPORT
                if (REPORT/"modelos.json").is_file():
                    from .mercados.acompanhamento import sync
                    sync(a.estado,a.temporada,not a.offline)
            except (OSError,ValueError,KeyError,sqlite3.Error) as exc:
                if not a.intervalo_min:
                    render(a.estado)
                    raise
                print(f"Falha no ciclo: {exc}",file=sys.stderr,flush=True)
            print(render(a.estado),flush=True)
            if not a.intervalo_min:
                break
            time.sleep(a.intervalo_min*60)
    elif a.cmd == "simular":
        overrides = {"paths": a.paths, "initial_cents": a.saldo_inicial, "target_cents": a.meta}
        cfg.update({key: value for key, value in overrides.items() if value is not None})
        try:
            check(cfg)
        except ValueError as exc:
            parser.error(str(exc))
        run(cfg,a.out)
    elif a.cmd == "historico":
        print(pd.DataFrame(evaluate(a.arquivo,cfg,a.out,a.teste_final)).to_string(index=False))
    elif a.cmd == "coletar":
        url = a.resultados_url or "https://football-data.co.uk/fixtures.csv"
        if a.resultados_url and not re.fullmatch(r"https://(?:www\.)?football-data\.co\.uk/mmz4281/[0-9]{4}/[A-Z0-9]+\.csv",url):
            raise ValueError("Use o link HTTPS de um CSV de temporada do Football-Data")
        with urlopen(url,timeout=30) as response:
            blob = response.read()
        ts = pd.Timestamp.now(tz="UTC")
        if not blob.decode("utf-8-sig").startswith("Div,Date,Time,"):
            raise ValueError("Resposta fora do formato esperado")
        dst = a.out / ts.strftime("%Y%m%dT%H%M%S%fZ")
        dst.mkdir(parents=True,exist_ok=False)
        name = "resultados.csv" if a.resultados_url else "fixtures.csv"
        kind = "historico_observado" if a.resultados_url else "acompanhamento_virtual"
        (dst/name).write_bytes(blob)
        meta = {name:dict(url=url,collected_at=ts.isoformat(),origin=kind,
                                    sha256=hashlib.sha256(blob).hexdigest())}
        (dst/"fontes.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
        print(dst)
    elif a.cmd == "apurar":
        q = pd.concat([pd.read_csv(p,keep_default_na=False) for p in a.cotacoes],ignore_index=True)
        results = published_results(a.arquivo,q,cfg)
        a.out.mkdir(parents=True,exist_ok=False)
        results.to_csv(a.out/"resultados.csv",index=False)
        from .relatorios import manifest
        manifest(a.out,cfg,"acompanhamento_virtual",[a.arquivo,a.arquivo.parent/"fontes.json",*a.cotacoes])
        print(f"{len(results)} resultados disponíveis")
    elif a.cmd == "observar":
        ts = pd.Timestamp.now(tz="UTC")
        q = fixtures(a.arquivo,cfg,ts)
        a.out.mkdir(parents=True,exist_ok=False)
        p = a.out/"cotacoes.csv"
        q.to_csv(p,index=False)
        result = analyze(q,pd.DataFrame(columns=RESULT),cfg,a.out,[a.arquivo,a.arquivo.parent/"fontes.json",p],ts)
        print(result.to_string(index=False))
    else:
        files = a.cotacoes.copy()
        q = pd.concat([pd.read_csv(f,keep_default_na=False) for f in files],ignore_index=True)
        r = pd.DataFrame(columns=RESULT)
        if a.resultados:
            from .dados import validate_quotes, validate_results
            events = validate_quotes(q)
            snapshots = [validate_results(pd.read_csv(p,keep_default_na=False),events) for p in a.resultados]
            r = pd.concat(snapshots,ignore_index=True)
            if r.groupby("event_id").outcome.nunique().gt(1).any():
                raise ValueError("Resultados conflitantes entre as apurações")
            r = r.sort_values(["collected_at","available_at"]).drop_duplicates("event_id")
            files.extend(a.resultados)
        if set(q.origin) == {"historico_observado"} and not a.divisao:
            raise ValueError("No histórico, selecione validação ou teste explicitamente")
        print(analyze(q,r,cfg,a.out,files,a.ate,a.divisao).to_string(index=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as exc:
        sys.exit(f"Erro: {exc}")
