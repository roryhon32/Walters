# Mercados de futebol · entrega de 8 de dezembro de 2026

**O estudo encontrou diferenças de qualidade preditiva. A política financeira pré-definida teve retorno negativo no conjunto de teste.** A carteira multimercado começa com R$ 100 virtuais e tem escrituração própria. Os experimentos e as posições 1X2 anteriores continuam disponíveis.

## Utilização

Abra o painel com `.\iniciar.ps1` e selecione **Mercados de futebol**. Em **Agenda e previsões**, escolha uma partida e uma estatística. O filtro de odd observada mostra as cotações B365 disponíveis. Cada seleção traz probabilidade de vitória integral, meia vitória, devolução e meia perda, odd justa, horário da decisão e tamanho da amostra histórica de calibração. A probabilidade de perda integral é o complemento das quatro parcelas.

**Validação por contrato** permite filtrar fonte, estatística, período e linha. **Jogadores e eventos** permite consultar as 102 partidas das duas Euros, os atletas que participaram, cartões sob sete convenções e as previsões do teste da Euro 2024. **Carteira e exposição** mostra posições, caixa, apuração e os extremos do resultado financeiro conjunto dos contratos de gols da mesma partida. **Fontes e diagnóstico** mostra versões observadas, falhas e discrepâncias entre a B365, a média publicada pelo agregador e o modelo.

```powershell
.\iniciar.ps1                       # abre a última posição
.\iniciar.ps1 -Atualizar            # consulta as fontes e atualiza ambas as carteiras
.\iniciar.ps1 -Monitorar            # repete o ciclo enquanto o processo estiver aberto
$py = '.\.venv\Scripts\python.exe'
& $py -m pesquisa fontes-mercados
& $py -m pesquisa estudar-mercados --out relatorios/novo_estudo
& $py -m pesquisa mercados           # reprocessa as últimas fotografias locais
& $py -m pytest tests -q
```

Em instalação nova, execute primeiro `.\instalar.ps1`. Os dados e o estudo de referência estão no projeto. O benchmark offline completo exige os arquivos de `dados/mercados`. O comando de aquisição obtém arquivos faltantes e verifica os hashes existentes. Um novo benchmark exige um destino novo. O painel usa o estudo identificado em `pesquisa/mercados/estudo.py`; gerar um experimento não troca a política da carteira automaticamente.

## Cobertura efetivamente usada

| Fonte | Material adquirido | Evidência de resultado | Evidência de preço |
|---|---|---|---|
| Football-Data | 18 CSVs de 2023/24, 2024/25 e 2025/26, total de 8.634 jogos nas divisões E0, E1, E2, EC, I2 e SP2 | Gols por tempo, escanteios, amarelos, vermelhos, total de cartões, chutes, chutes no alvo e faltas conforme as colunas da liga. A National League não oferece todas essas contagens. Árbitros somente quando presentes. | O estudo secundário usa os dois lados de O/U 2,5 e handicap asiático FT da B365. A carteira original mantém o 1X2. Na fotografia prospectiva, a média divulgada funciona como referência de preço. |
| StatsBomb Open Data | 102 arquivos de eventos e 102 de escalações das Euros masculinas 2020 e 2024; 3.096 participações de 789 atletas | Eventos por jogador e por tempo, passe de escanteio, impedimento, falta sofrida, chute, pênalti cobrado, defesa e cartões. Participantes vêm das posições e substituições. Árbitros vêm da ficha da partida quando disponíveis. | O arquivo aberto utilizado não contém odds. Essas famílias admitem precificação estimada e avaliação probabilística. |
| The Odds API | Documentação da API histórica consultada | Dados de mercado e metadados conforme o endpoint e a cobertura específica | O histórico de mercados adicionais requer plano pago. Não contratado. |
| Footiqo, Betfair e outras amostras | Investigados como alternativas para preços de escanteios, cartões e outros mercados | Cobertura específica por produto | O acesso à amostra Footiqo envolve cadastro e comunicação comercial. A Betfair documenta pacotes e amostras históricas. Cobertura suficiente, direitos de uso e correspondência de contratos para este estudo seguem sem verificação nessas alternativas. |

A revisão StatsBomb foi fixada em `4b73468fc5b0f1950f9f66fada70ad3a4f9327cb`. O download preserva os JSON em gzip, a revisão, os metadados de coleta, os hashes, a licença e a marca oficial. As definições variam por fornecedor. Resultados StatsBomb e Football-Data têm análises separadas. [Football-Data](https://football-data.co.uk/data) · [Dicionário das odds e estatísticas](https://football-data.co.uk/notes.txt) · [StatsBomb Open Data e termos](https://github.com/statsbomb/open-data) · [Documentação da API histórica](https://the-odds-api.com/liveapi/guides/v4/) · [Footiqo](https://footiqo.com/) · [Betfair Developer Program](https://support.developer.betfair.com/hc/en-us/articles/31953038006556-What-free-historical-data-packages-are-available)

![StatsBomb](../dados/mercados/sb/statsbomb.png)

## Liquidação e equivalência

- FT cobre os dois tempos regulamentares com acréscimos. 1T e 2T cobrem apenas o período indicado. Prorrogação e disputa por pênaltis ficam fora das contagens. Gols contra entram no placar a favor da equipe beneficiada. O pênalti estudado é uma cobrança registrada em evento de chute.
- Totais e totais de equipe comparam a contagem ao limite. Na linha inteira, igualdade devolve a unidade. Linhas de quarto dividem a exposição nas duas meias-linhas adjacentes. Acima de 2,25 em um 1–1 resulta em meia perda. Handicap asiático usa a linha na perspectiva do mandante para os dois lados. No handicap europeu a igualdade após o ajuste vence a seleção empate. Placar exato e ambas marcam são eventos categóricos.
- A graduação usa −1, −0,5, 0, +0,5 e +1. O crédito soma principal e retorno líquido e arredonda o valor final em centavos, meio centavo para cima. Para estimar preço justo, W é a vitória integral mais metade da meia vitória e L é a perda integral mais metade da meia perda. A odd justa é 1 + L/W. O retorno esperado líquido por unidade à odd O é W × (O − 1) − L. A margem observada de duas pontas e a normalização dos inversos estão no CSV de preços. Em linhas fracionadas, essa normalização representa pesos implícitos condicionais à parcela decidida.
- Cartões Football-Data seguem os totais oficiais da coluna para cada liga. Cartões StatsBomb seguem a ficha individual e distinguem amarelo, segundo amarelo e vermelho direto. A tabela suplementar recalcula as contagens com inclusão/exclusão do segundo amarelo, expulsão, vermelho direto, inclusão do banco e pontos 10/25 com teto de 35 por jogador. O limite se aplica à partida e o ponto incremental é atribuído ao tempo em que ocorreu. Cada convenção é identificada, sem presumir equivalência com uma casa. [Comparação das regras](../relatorios/mercados_futebol/complementos/cartoes.csv)
- O contrato individual tem critério explícito de participação ou titularidade. Ausência segundo o critério devolve a unidade. O teste de jogadores estima a probabilidade **condicional a participar**. Usa somente jogadores que já constavam no histórico anterior, com a posição histórica, inclusive para o grupo de goleiros. A escalação final serve para verificar elegibilidade após o jogo. Novos convocados sem histórico ficam fora do teste.
- Defesa usa os eventos de defesa de chute ou pênalti, incluindo defesa para a trave. Impedimento em passe é atribuído ao receptor identificado e o evento explícito de impedimento ao jogador do evento. Falta sofrida corresponde a Foul Won. O total de faltas cometidas pelo adversário pode ser diferente. A fonte e a convenção fazem parte da interpretação do preço justo.

## Desenho estatístico e limites

Para cada fonte, contagem e período são comparadas uma Poisson de referência por liga/mando, uma Poisson com *pooling* parcial de ataque e defesa e forma recente, binomial negativa com dispersão estimada, regressão Poisson regularizada e gradient boosting de árvores com camada de observação Poisson. O modelo hierárquico é um estimador suavizado de frequências, sem inferência bayesiana completa. Os últimos seis jogos alimentam a forma recente e o desempenho por mando recebe regularização equivalente a oito observações. Árvore e regressão não usam o resultado do jogo previsto como atributo.

Em Football-Data, a temporada 2023/24 serve ao treino, 2024/25 à escolha por log loss da contagem e 2025/26 ao teste. Há 2.878 partidas na amostra final de gols e 2.866 com pelo menos um par de odds utilizável. Na Euro, a fase inicial da edição 2020, disputada em 2021, forma o treino. Os jogos a partir de 23/06/2021 daquela edição formam a validação. A edição 2024 inteira é o teste. O histórico estatístico pode incorporar resultados anteriores do próprio teste com defasagem mínima de sete dias. Os coeficientes e a família escolhida permanecem congelados no teste. Os arquivos sazonais são retrospectivos e podem conter revisões posteriores; a defasagem não comprova o instante original de publicação.

A calibração usa a frequência de vitória integral em faixas de dez pontos percentuais. O Brier por contrato avalia as cinco categorias de liquidação. O intervalo da diferença para a referência usa erros agrupados por semana e distribuição t. Holm corrige os testes unilaterais sobre as 696 combinações fonte–contrato. Os contratos com menos de 100 testes ou menos de dez vitórias integrais ficam sinalizados por amostra pequena ou raridade. As dez séries de jogadores têm sua própria família exploratória de comparações. Os intervalos no painel para uma faixa de calibração descrevem a frequência histórica daquela faixa. Podem ser instáveis em grupos pequenos ou degenerar na ausência de variação observada.

O modelo de precificação combina as distribuições de cada lado sob independência condicional, hipótese que pode falhar, sobretudo em cartões ou placares baixos. Os modelos de árbitro, escalação e estilo não foram validados como fatores causais. A identidade do árbitro da súmula histórica é excluída dos preditores pré-jogo devido ao relógio desconhecido da nomeação. Onde o árbitro foi publicado na fotografia há um diagnóstico descritivo da sua média suavizada. Notícias, lesões e odds individuais sem fonte verificável permanecem indisponíveis.

A matriz de correlação usa contagens efetivamente observadas no mesmo evento. O risco financeiro conserva as entradas de uma partida juntas e reamostra semanas inteiras. A carteira prospectiva calcula extremos por placar coerente para contratos de gols, com limite de uma entrada por família por partida. A combinação de partidas em uma semana preserva dependências locais; mudanças de regime de temporada e dependência entre semanas continuam fontes de incerteza. [Correlações históricas](../relatorios/mercados_futebol/correlacoes.csv)

## Resultados e classificação

| Estado | Resultado |
|---|---|
| Melhora preditiva no teste usado | 65 combinações Football-Data superaram a referência após Holm: 27 de gols, 20 de escanteios, 6 de chutes, 6 de chutes no alvo e 6 de faltas. Os contratos são relacionados e não constituem 65 descobertas independentes. |
| Avaliado sem superioridade demonstrada | 172 combinações Football-Data. Outras seis foram classificadas como eventos raros. |
| Amostra pequena | As 453 combinações StatsBomb têm 51 partidas de teste por contrato. Os indicadores de jogador têm até 685 atleta-partidas elegíveis, concentradas em até 50 jogos. |
| Retorno histórico com odds observadas | Política pré-fixada de EV de pelo menos 3%, até uma seleção por família por evento e R$ 1 por entrada. O/U: 1.267 entradas, −R$ 96,89, ROI −7,65%. Handicap asiático: 1.956 entradas, −R$ 81,50, ROI −4,17%. Em conjunto: 3.223 entradas, −R$ 178,39 e ROI −5,53%, IC de 95% por semanas de −9,08% a −2,09%. Trata-se do resultado por unidade, sem restrição de capital acumulado. |
| Banca finita | R$ 100 iniciais e R$ 1 por entrada, reservas semanais limitadas ao menor de R$ 20 e 20% do saldo. No percurso cronológico houve 637 entradas e saldo final de R$ 72,94. Em 10.000 trajetórias de 44 semanas reamostradas, a mediana foi R$ 64,32, P5 R$ 30,86 e P95 R$ 105,39. Nenhuma trajetória atingiu R$ 2.000. O limite superior de Wilson de 95% foi 0,0384%, condicional a esse experimento. |
| Em acompanhamento | Na fotografia inicial, 38 partidas, 7.764 previsões de contrato congeladas, 34 partidas com odds secundárias B365 e 20 reservas virtuais de R$ 1. A ausência de preço nas demais seleções aparece como campo indisponível. A confirmação prospectiva de retorno depende dos resultados que ainda serão publicados. |

O estudo não demonstrou vantagem financeira sustentável. Os recortes posteriores devem ser avaliados em outra temporada ou em previsões prospectivas congeladas. O arquivo do teste já foi utilizado. [Relatório completo](../relatorios/mercados_futebol/index.html) · [Financeiro](../relatorios/mercados_futebol/financeiro.csv) · [Risco e liquidação](../relatorios/mercados_futebol/complementos/index.html)

## Persistência, recuperação e operação

O banco independente `estado/mercados.sqlite` contém agenda, probabilidades por contrato, horário da primeira decisão, preços observados, reservas, apurações e logs. As carteiras secundárias e 1X2 não compartilham saldo. Cada ciclo apura os resultados disponíveis antes de reservar capital para novos eventos. As reservas prospectivas usam o preço observado e admitem execução somente com fotografia de até seis horas, stake de R$ 1 e limite agregado de 20% do saldo, até R$ 20. Os preços mais recentes podem atualizar o radar preservando a odd da entrada. Uma correção conflitante de resultado aborta a transação. Uma indisponibilidade transitória de uma liga pode usar a última versão arquivada, com registro de aviso. Para partidas adiadas, a identidade ambígua requer conciliação.

O número de previsões pode exceder em muito o número de partidas independentes. Modelo e observação têm relógios distintos. Dados ausentes não viram zeros. A cópia imutável do catálogo de preços e os arquivos de previsões permitem revisão independente. O relatório em `mercados_v1` foi um piloto interno anterior à correção da atribuição de impedimento em passe; a referência publicada é `mercados_futebol`.
