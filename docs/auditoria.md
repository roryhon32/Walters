# Auditoria técnica · 08/12/2026

Foram inspecionados o código da pesquisa, configurações, testes, documentação, arquivos brutos e relatórios existentes. O ciclo foi exercitado com as fotografias arquivadas, com as duas fontes públicas online e em bancos de teste descartáveis. Os diretórios da entrega anterior foram preservados.

| Verificação | Evidência obtida |
|---|---|
| Suíte original | 22 testes passaram antes das alterações. |
| Suíte ampliada | 31 testes passaram. A execução via instalador PowerShell também passou. |
| Reprodução do experimento | As 270 linhas e todas as colunas da política fixa coincidiram. O SHA-256 dos dois CSVs é idêntico. |
| Contabilidade e risco | Conferidas conservação de entradas, reservas, estornos, total de liquidações, paradas, limites de observações, monotonicidade dos percentis e ICs de Wilson das frequências. |
| Caso analítico | Uma entrada de retorno binário com chance conhecida de 25% atingiu a meta dentro da tolerância de 1,5 ponto percentual em 10.000 ensaios. Testes de probabilidades 0 e 1 verificaram os limites exatos. |
| Continuidade | Dois escritores concorrentes e uma repetição de fotografia produziram os mesmos movimentos. Corrupção de arquivo e conflito de resultado preservaram a última rodada confirmada. |
| Liquidação | O teste de integração publicou placar após a previsão, liquidou a carteira, repetiu a apuração e rejeitou correção contraditória. O acompanhamento real permanecia aberto na consulta desta entrega. |
| Interface | Edge em modo headless percorreu as cinco abas, trocou motor e política, filtrou a partida, conferiu o resultado vazio e verificou o painel a 390 px de largura. |
| Ingestão real | Duas leituras online confirmaram os arquivos públicos. Conteúdo repetido manteve as decisões anteriores. A carteira AB de 5% ficou com 10 reservas, total de R$ 40 e caixa de R$ 60. |
| Fontes legadas | Seis arquivos brutos conferiram com seus manifestos. O manifesto geral de fontes cresceu após a coleta inicial. Foi recuperada a cópia daquele instante, com o hash exato esperado. |

[Auditoria numérica](../relatorios/auditoria/index.html) · [Hashes das grades](../relatorios/auditoria/verificacao.csv) · [Manifesto de fontes recuperado](../relatorios/auditoria/fontes_da_coleta_inicial.json)

## Achados e correções

1. O benchmark condicional associava o placar apenas pelos nomes das equipes. Agora exige o identificador completo da partida, incluindo data. O ciclo também registra e isola um confronto cujo calendário diverge de uma decisão já persistida.
2. Uma apuração conjunta podia ultrapassar temporariamente a meta ao processar apenas parte de um lote de resultados simultâneos. Pico e parada agora são avaliados após o lote.
3. A primeira implementação do radar media apenas a diferença entre fontes. O relatório agora distingue o movimento temporal, a distância robusta entre referências e a probabilidade esportiva prevista.
4. O ciclo legado dependia de execução manual e do triplo B365. O novo ciclo grava decisões esportivas com versão e instante, reconcilia resultados e recompõe o saldo automaticamente. O relatório identifica separadamente a qualidade de cada modelo em partidas já apuradas.
5. O conjunto de fontes geral foi ampliado após o relatório inicial. Essa mudança de metadados foi rastreada, preservando os arquivos originais. Para novas rodadas, o SQLite registra o hash e o caminho de cada versão distinta.

Os dois conjuntos de teste final de 2024/25 foram utilizados após a seleção na validação. Qualquer nova seleção orientada por esses resultados precisa de outro período independente. Os detalhes estão no [relatório estatístico](desempenho.md).

## Reexecutar as verificações

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pytest tests -q
& $py -m pesquisa auditar --out relatorios/conferencia
.\iniciar.ps1 -SemAbrir
```

A auditoria numérica lê a grade legada e as duas grades completas desta entrega. Para repetir a verificação opcional de interface, use um ambiente com Playwright e Microsoft Edge instalados e execute `& $py tests/verificar_painel.py estado/painel.html`. O instalador foi exercitado no ambiente Windows existente. Uma instalação em computador limpo permanece sem ensaio independente.
