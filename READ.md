# Walters — guia de uso

O Walters é um laboratório local de dados de futebol e simulação com saldo fictício. O ZIP inclui o projeto completo, os dados e relatórios já publicados e o painel do escritório virtual.

## Abrir o escritório no Windows

1. Extraia o ZIP e abra a pasta `Walters` no terminal.
2. Para abrir a calculadora diretamente, abra `escritorio/index.html` no navegador. Para servir a mesma página localmente com Python, execute:

```powershell
python -m http.server 8765 --bind 127.0.0.1 --directory escritorio
```

3. Abra [o escritório local](http://127.0.0.1:8765/). Digite o saldo fictício e clique num bonequinho para escolher um cenário. A calculadora mostra a meta de +60%, a mediana e a faixa central de 90% dos resultados.
4. Use Ctrl+C no terminal para encerrar o servidor.

A calculadora escala os resultados da amostra original de R$ 50. Para gerar novas trajetórias com o valor digitado, use o comando de simulação abaixo.

## Rodar o projeto e gerar uma simulação

Use Python 3.13 para instalar as versões de dependências registradas no projeto. Na pasta `Walters`, execute:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pytest
.\iniciar.ps1 -SemAbrir
```

O último comando gera `estado/painel.html` usando o material arquivado. Para rodar o exemplo de R$ 50 com alvo de R$ 80, execute:

```powershell
.\.venv\Scripts\python.exe -m pesquisa --config config/escritorio_virtual.json simular --saldo-inicial 50 --meta 80 --paths 60000 --out relatorios/minha_simulacao
```

Escolha um diretório de saída novo em cada rodada. Abra o `index.html` gerado ou consulte `cenarios.csv`. Para rodar os testes, use `.\.venv\Scripts\python.exe -m pytest tests -q`. Os demais comandos estão no [README original do projeto](README.md).

## O que foi feito

- A importação identifica colunas obrigatórias ausentes e rejeita resultados de eventos desconhecidos ou com dados conflitantes.
- O comando `simular` aceita saldo inicial e meta em reais, com vírgula ou ponto decimal. A configuração é validada antes de gerar o relatório.
- O escritório virtual permite trocar de cenário pelos bonequinhos e consultar projeções com um valor fictício digitado.

## Ganhos e perdas observados na simulação

Saldo inicial de R$ 50 fictícios e meta de R$ 80, com 60.000 trajetórias sintéticas por cenário. Cada trajetória pode encerrar ao atingir a meta e tem limite de 100 entradas liquidadas.

| Cenário | Saldo final mediano | Variação mediana em relação a R$ 50 | Trajetórias que atingiram R$ 80 | Passaram abaixo de R$ 25 |
| --- | ---: | ---: | ---: | ---: |
| Negativo | R$ 38,51 | −R$ 11,49 | 25,34% | 36,69% |
| Neutro | R$ 49,32 | −R$ 0,68 | 35,20% | 24,51% |
| Positivo | R$ 62,60 | +R$ 12,60 | 44,43% | 16,13% |

Esses valores descrevem os cenários sintéticos e o motor atual. No cenário positivo, a mediana ficou abaixo da meta mesmo sob a premissa mais favorável do gerador. O pacote inclui a [tabela completa da rodada](escritorio/cenarios.csv).
