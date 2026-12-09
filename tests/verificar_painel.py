"""Teste de interface opcional com Playwright e o Microsoft Edge instalado."""
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright

def verify(path):
    errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="msedge",headless=True)
        page=browser.new_page(viewport={"width":1280,"height":850})
        page.on("pageerror", lambda error:errors.append(str(error)))
        page.goto(Path(path).resolve().as_uri())
        assert page.locator("#kpis .card").count()==4
        page.select_option("#motor","B")
        page.click("#btnodds")
        page.fill("#busca","Norwich")
        assert page.locator("#radar tbody tr").count()>0
        page.fill("#busca","evento-inexistente")
        assert page.locator("#radar tbody tr").count()==0
        page.click("#btnrisco")
        page.select_option("#politica","Dinâmica")
        page.select_option("#mcFrac","2000")
        assert page.locator("#cenarios tbody tr").count()==6
        page.click("#btnmodelos")
        assert page.locator("#desempenho tbody tr").count()>=3
        page.click("#btnsistema")
        assert page.locator("#logs tbody tr").count()>0
        page.click("#btnmercados")
        assert page.locator("#multiJogo option").count()>=1
        champ=page.locator("#multiJogo option[value^='E1|']").first.get_attribute("value")
        page.select_option("#multiJogo",champ)
        page.select_option("#multiStat","escanteios")
        assert page.locator("#multiPrevisoes tbody tr").count()>0
        page.select_option("#multiVista","evidencia")
        page.fill("#multiBusca","escanteios / 1T")
        assert page.locator("#multiResultados tbody tr").count()>0
        page.select_option("#multiVista","atletas")
        assert page.locator("#multiEscalacao tbody tr").count()>0
        assert page.locator("#multiEuro tbody tr").count()>0
        assert page.locator("#multiCartoes tbody tr").count()==14
        page.select_option("#multiVista","banca")
        assert page.locator("#multiSaldo").inner_text()
        assert page.locator("#multiRisco tbody tr").count()==1
        page.select_option("#multiVista","fontes")
        assert page.locator("#multiRadar tbody tr").count()>0
        page.set_viewport_size({"width":390,"height":844})
        page.click("#btncarteira")
        assert page.locator("#carteira").is_visible()
        browser.close()
    assert not errors,errors
    print("Edge: seis abas, contratos, estatísticas por jogador, radar, carteiras e viewport móvel verificados.")

if __name__=="__main__":
    verify(sys.argv[1])
