# Pesquisa de mercados de futebol e banca virtual

Aplicação local em Python para estudar mercados pré-jogo de futebol. O painel reúne 1X2, gols, handicaps, escanteios, disciplina, finalizações e mercados por atleta e período. As carteiras são virtuais. No 1X2, H, D e A representam mandante, empate e visitante.

**Comece por `.\iniciar.ps1` e abra a aba “Mercados de futebol”.** O novo estudo distingue melhora de previsão, disponibilidade de odds e retorno apurado. No teste secundário com odds publicadas, a política conjunta fez 3.223 entradas unitárias e teve ROI de −5,53%. [Manual multimercado, cobertura e regras](docs/mercados_futebol.md) · [Validação por contrato](relatorios/mercados_futebol/index.html) · [Banca e cartões](relatorios/mercados_futebol/complementos/index.html)

**[Abrir o painel local](estado/painel.html)** · [Arquitetura e recuperação](docs/arquitetura.md) · [Auditoria](docs/auditoria.md) · [Desempenho](docs/desempenho.md) · [Riscos e integração](docs/riscos.md) · [Progresso](PROGRESS.md)

## Início rápido no Windows

Na pasta do projeto, execute `.\iniciar.ps1` para abrir a última posição no navegador. Em uma instalação nova com Python 3.13 e pip, execute antes `.\instalar.ps1`. O painel é um HTML local com filtros, sem servidor web ou login.

| Comando PowerShell | Resultado |
|---|---|
| `.\iniciar.ps1 -Atualizar` | Consulta os dois CSVs públicos, atualiza a carteira e abre o painel. |
| `.\iniciar.ps1 -Monitorar -IntervaloMin 180` | Continua consultando a cada três horas enquanto o processo estiver aberto. Ctrl+C encerra. Atualize a página no navegador para ver o novo ciclo. |
| `.\iniciar.ps1 -SemAbrir` | Gera o painel em disco, inclusive para uso offline. |
| `.\.venv\Scripts\python -m pesquisa --help` | Exibe os comandos de pesquisa e coleta. |

A carteira padrão utiliza a Championship. O ciclo importa as decisões iniciais arquivadas e mantém a versão da probabilidade efetivamente utilizada em cada decisão. O filtro do painel permite comparar as carteiras A, B e AB. A aba **Sistema** informa o horário do último ciclo confirmado, as fontes, a configuração da carteira e falhas registradas.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pesquisa --config config/championship.json ciclo --estado estado_experimento --offline
& $py -m pesquisa --config config/championship.json modelos dados/E1_2425.csv --out relatorios/novo_benchmark
& $py -m pesquisa --config config/risco_dinamico.json simular --out relatorios/nova_dinamica
& $py -m pesquisa auditar --out relatorios/minha_auditoria
```

Use um diretório novo em cada experimento. Para uma seleção de modelos diferente, passe `--selecao relatorios/novo_benchmark/selecao.json` ao ciclo. A execução final do benchmark já utilizou o teste 2024/25. Uma nova rodada de desenvolvimento deve avaliar a generalização em outro período.

| Entrega | Relatório | Dados para análise |
|---|---|---|
| Experimentos sintéticos | [Monte Carlo](relatorios/monte_carlo/index.html) | [270 combinações](relatorios/monte_carlo/cenarios.csv) |
| Validação histórica da Premier League | [Histórico E0](relatorios/historico_E0/index.html) | [Previsões avaliadas](relatorios/historico_E0/previsoes.csv) |
| Validação histórica da Championship | [Histórico E1](relatorios/historico_E1/index.html) | [Ordens condicionais](relatorios/historico_E1/ordens.csv) |
| Acompanhamento iniciado em 08/12/2026 | [Bancas da Championship](relatorios/coleta_E1_20261208/index.html) | [Auditoria das cotações](relatorios/coleta_E1_20261208/radar.csv) |

## Executar no PowerShell

Para simular um saldo fictício de R$ 50 com meta de R$ 80, execute
`./.venv/Scripts/python.exe -m pesquisa simular --saldo-inicial 50 --meta 80 --paths 100 --out relatorios/novo_teste_50`.
Use uma pasta nova para cada execução. O CSV registra a fração de trajetórias que atingiu a meta em cada cenário.

Na pasta deste projeto, o ambiente `.venv` já está preparado. O experimento completo roda offline com os arquivos incluídos. Somente a obtenção de novas fotografias precisa de internet.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m pesquisa simular --out relatorios/minha_simulacao
& $py -m pesquisa --config config/championship.json historico dados/E1_2425.csv --out relatorios/minha_validacao
& $py -m pytest -q
```

Para uma verificação rápida, acrescente `--paths 100` a `simular`. Em outro computador com Python 3.13, crie o ambiente com `python -m venv .venv` e execute `.\.venv\Scripts\python -m pip install -r requirements.txt pytest`. Cada manifesto registra as versões de execução, o SHA-256 do código e dos dados e a configuração efetiva. A semente padrão é 271828. A primeira execução compila o núcleo numérico com Numba.

## Acompanhar e liquidar partidas

A coleta preserva o CSV público em um diretório novo com horário UTC e hash. O comando `observar` congela o instante real da previsão e exige um novo diretório. Escolha uma competição presente no CSV e com partidas ainda futuras.

```powershell
$foto = & $py -m pesquisa coletar --out dados/coletas
& $py -m pesquisa --config config/championship.json observar "$foto/fixtures.csv" --out relatorios/nova_coleta
```

Para conciliar os placares, use o link do CSV da temporada publicado pela fonte. O exemplo usa as previsões já incluídas na entrega. A apuração considera somente partidas com resultado publicado. Partidas sem confirmação continuam abertas.

```powershell
$temporada = & $py -m pesquisa coletar --resultados-url https://football-data.co.uk/mmz4281/2627/E1.csv --out dados/apuracoes
$cotacoes = 'relatorios/coleta_E1_20261208/cotacoes.csv'
& $py -m pesquisa --config config/championship.json apurar "$temporada/resultados.csv" $cotacoes --out relatorios/nova_apuracao
& $py -m pesquisa --config config/championship.json replay $cotacoes --resultados relatorios/nova_apuracao/resultados.csv --out relatorios/banca_atualizada
```

A reprodução offline da posição inicial usa `replay` com o arquivo incluído em `relatorios/apuracao_E1_20261208/resultados.csv`. Para reconstituir uma carteira durante várias rodadas, passe os arquivos de cotações juntos e as apurações em ordem livre após `--resultados`. O primeiro horário de coleta confirmado controla cada liquidação. Resultados contraditórios exigem conciliação. Use `--ate 2026-12-08T17:00:00Z` para um corte temporal explícito.

## Dados próprios e motores

O formato canônico de cotações é o de [cotacoes.csv](relatorios/coleta_E1_20261208/cotacoes.csv). Cada linha contém as três odds decimais, uma fonte, o evento, seus participantes, o contrato, os horários e a origem. O formato de resultados é `origin,event_id,outcome,source,available_at,collected_at`. Use H, D, A ou V (anulação). Horários exigem fuso. Uma execução usa uma única origem entre `sintetico`, `historico_observado` e `acompanhamento_virtual`.

- O radar compara cada seleção com a mediana das demais fontes elegíveis. Seleciona a última observação conhecida por fonte e exige evento, mercado, período, linha e regra idênticos. Uma odd 10% acima da mediana tem discrepância +0,10. A auditoria conserva discrepâncias negativas, extremas, referências individuais, idade e causa desconhecida. O limiar padrão de sinal positivo é 4%.
- No ciclo integrado, o analista usa o modelo esportivo selecionado para a competição e os placares disponíveis antes da decisão. O replay legado e a ausência de modelo esportivo utilizam as três odds pré-jogo B365 normalizadas quando disponíveis. Cada linha informa a origem da previsão. O sinal exige retorno esperado líquido de pelo menos 1,5%.
- O radar também registra variação desde a última cotação distinta da mesma fonte e contrato, e escore robusto de discrepância com pelo menos três referências e dispersão positiva. Esses diagnósticos complementam o sinal direcional.
- A união AB admite uma entrada por evento, contrato e seleção. Escolhe a melhor odd sinalizada entre as fontes elegíveis, desempata por nome da fonte e aplica os mesmos limites à carteira conjunta. Observações posteriores podem registrar um novo sinal. Uma seleção já atendida permanece identificada.
- Para decisões no mesmo instante, o replay ordena por identificador de evento e seleção. Recusadas ou anuladas são categorias diferentes. No replay padrão supõe-se aceitação à odd publicada. No Monte Carlo os riscos de execução são explícitos.
- Os limites numéricos aceitos pelo importador são odds entre 1,001 e 1.000 com até três casas decimais. Datas contraditórias, odds inválidas, duplicidade e mistura de origens geram erro. Informações coletadas depois da decisão ficam fora do cálculo.

A página pública informa a coleta periódica de odds. O relógio individual de cada casa permanece desconhecido. O adaptador usa o instante de leitura do CSV como observação da fotografia e grava essa base de tempo em cada linha. A janela de seis horas mede idade da fotografia. O recorte FT corresponde ao resultado publicado ao fim do tempo regulamentar, incluindo acréscimos. As regras de execução e anulação são convenções virtuais. [Fonte das partidas](https://football-data.co.uk/matches.php) · [Dicionário dos campos](https://football-data.co.uk/notes.txt)

## Contabilidade e condições de parada

A banca liquidada é a banca inicial mais o lucro ou prejuízo realizado. O disponível é a banca liquidada menos o reservado. Uma reserva desloca capital para entradas abertas. Vitória credita o principal e o lucro líquido, derrota credita zero e anulação devolve o principal. Os arquivos de movimentações permitem conferir a identidade após cada lançamento.

A fração da política incide sobre o **disponível** antes de cada nova reserva. A exposição máxima por partida é 30% da banca liquidada e a total é 40%. O valor da entrada é o menor entre o tamanho pela fração, os limites restantes e o caixa disponível, truncado em centavos. O mínimo virtual é R$ 0,50. Uma entrada abaixo do mínimo é pulada. Em uma banca sem posições abertas, um tamanho permanentemente inferior ao mínimo encerra a trajetória por inviabilidade.

Odds são representadas em milésimos. O crédito usa arredondamento de meio centavo para cima, uma vez após a comissão sobre o lucro positivo. O custo padrão é zero. Meta e piso de R$ 1 usam o saldo liquidado. No replay, as posições existentes aguardam a apuração depois de uma parada. No Monte Carlo, cada partida é liquidada em conjunto. A prioridade em coincidências é meta, piso, horizonte, inviabilidade e limite de oportunidades. As frequências de cruzar 50%, 20% e 5% usam desigualdade estrita e podem se sobrepor.

## Monte Carlo

A configuração padrão compara 100.000 trajetórias por célula, três motores, cinco frações, três horizontes e seis cenários. As frações são parâmetros experimentais. A contagem do horizonte exclui anulações e recusas. O limite de observações é oito vezes o horizonte. A coluna `horizonte` identifica o número de liquidações pretendido e `parada_horizonte` é a frequência que chegou lá sem atingir uma condição anterior.

O gerador usa um catálogo fixo de 32.768 tipos de partida. Cada partida oferece duas das três seleções, por ordem rotativa, e ambas compartilham um sorteio categórico. O catálogo contém probabilidades, cotações e condições de execução. Cada trajetória sorteia tipos com reposição e produz novos resultados. Os primeiros 12 tipos de cada cenário estão em `premissas_amostra.csv`, com as três probabilidades do modelo e as três usadas para gerar resultados.

A odd inicial de cada seleção é `(1 + retorno_do_cenário + ruído) / p_modelo`, arredondada a três casas. O ruído uniforme vai de −9,5 a +9,5 pontos percentuais. Os cenários negativo, neutro e positivo têm centro de −4%, 0% e +4% antes da seleção e dos atritos. O filtro de oportunidades modifica o retorno da amostra aceita. Nos cenários de estresse, a probabilidade geradora de cada lado cotado cai 2, 5 ou 10 pontos percentuais, transferidos à terceira seleção. Cada trajetória também sorteia um desvio persistente de +1 ou −1 ponto percentual sobre os dois lados. O mesmo desvio dura toda a trajetória.

Os parâmetros de recusa, anulação, reprecificação e atraso são hipóteses experimentais. À taxa base da configuração, soma-se a magnitude absoluta da discrepância multiplicada respectivamente por 0,4, 0,18, 0,6 e 0,35, com teto de 100%. Uma reprecificação reduz a odd em 3% e exige nova avaliação do sinal. Um atraso mantém o capital comprometido durante até duas observações adicionais. O simulador opera um evento aberto por vez. O replay histórico/prospectivo admite partidas simultâneas e reservas independentes por evento.

O CSV inclui frequências e ICs de Wilson de 95%, percentis dos saldos e das quedas máximas relativas ao pico, apostas até a meta condicionadas ao sucesso, exposição máxima, contagens e diferenças para o cenário neutro. Uma célula vazia nos percentis até a meta indica ausência de trajetórias bem-sucedidas. As políticas compartilham sementes para comparação. Os ICs representam o erro de amostragem das trajetórias sob o catálogo e as premissas fixados. A figura mostra trajetórias reais da execução nos quantis mínimo, 25%, mediano, 95% e máximo da política ilustrada.

## Validação histórica e backtesting

As semanas UTC completas formam treino, validação e teste final em ordem cronológica, aproximadamente 60/20/20 por número de semanas. Eventos simultâneos e registros da mesma partida ficam juntos. A validação padrão mantém o teste final reservado. Para avaliação posterior com política congelada, `historico --teste-final` permite uma execução separada. O comando `replay --divisao validacao` aceita cotações históricas próprias com carimbos verificáveis e reproduz a carteira em ordem temporal.

A referência simples é a média das três probabilidades pré-jogo sem margem no **treino**. O modelo principal normaliza o triplo da B365 de cada partida. O concorrente usa as frequências de H/D/A por mandante em casa e visitante fora, suavizadas com o equivalente a seis partidas pela distribuição da liga. As duas distribuições têm peso igual. O treino deste concorrente usa somente placares já presentes no commit de 18/01/2025 e identificados no período de treino. O relatório compara Brier multiclasse (soma dos três erros quadráticos), log loss natural e calibração por seleção. O modelo mais complexo não superou as odds normalizadas nas duas ligas. [Arquivo de temporadas](https://football-data.co.uk/englandm.php) · [Revisão dos placares](https://github.com/openfootball/football.json/commit/97a50f4d2ba526666bbbe1d0a2e14315f22a53ee)

O CSV sazonal identifica odds pré-jogo, mas omite horários individuais de cotação e de liquidação. A avaliação probabilística preserva a precisão temporal disponível. O backtest financeiro desse arquivo é uma experiência de **ordens condicionais pré-definidas**, restrita a uma fonte. Com o modelo de mando e o calendário arquivado, reserva-se antecipadamente capital na seleção de maior probabilidade por jogo, em ordem de data e nomes. A ordem entra somente se a odd pré-jogo publicada satisfizer o retorno mínimo. O lote é apurado em conjunto na coleta dos resultados, sem reutilização de ganhos entre partidas. As ordens expiradas liberam a reserva. `financeiro.csv` e `ordens.csv` mostram o resultado dessa política específica. A execução entre casas depende de fotografias com horário, como as usadas pelo replay.

## Configuração e limites desta entrega

[base.json](config/base.json) contém os parâmetros. Um JSON parcial, como [championship.json](config/championship.json), substitui somente as chaves indicadas. A CLI canônica filtra esporte, competição, período, mercado, linha e regras. O adaptador público implementa futebol 1X2 no tempo regulamentar e interpreta a hora do arquivo no fuso do Reino Unido. Novos mercados exigem contratos e liquidação próprios. A conciliação do adaptador usa competição, data e equipes. Uma partida adiada para outra data requer confirmação da identidade antes de liquidar o registro anterior.

Escalações, desfalques e notícias com horário verificável podem motivar modelos futuros. Nenhuma entrada depende de IA de texto. A coleta pública registra preços divulgados e os resultados financeiros são virtuais. Os dados e o código instalados permitem reproduzir as tabelas e conferir diretamente cada etapa.
