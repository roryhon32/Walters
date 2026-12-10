# Progresso do laboratório

## Calculadora do escritório virtual · 09/12/2026

O painel em `escritorio/index.html` aceita um saldo fictício e exibe a meta de 60%, a mediana e a faixa central de 90% para o cenário escolhido. A projeção usa a escala proporcional da amostra sintética de R$ 50, com 60.000 trajetórias em cada cenário. A verificação confirmou HTTP 200, troca de cenário, atualização dos valores e rejeição de saldo zero.

## Configuração do saldo virtual pela CLI · 09/12/2026

O comando `simular` aceita saldo inicial e meta em reais com vírgula ou ponto decimal. O teste de ponta a ponta gerou os três cenários com R$ 50 iniciais e meta de R$ 80. Uma meta inferior ao saldo foi rejeitada antes de gerar o relatório. A suíte passou em 56 testes.

## Validação de fontes e eventos · 09/12/2026

A importação identifica CSVs sem as colunas de competição ou resultado esperadas. Cada resultado deve corresponder a um evento conhecido com origem e horário de início inequívocos. Múltiplas observações do mesmo evento continuam válidas quando esses dados coincidem.

Em Windows com Python 3.13.15, `python -m pytest tests -q` passou em 56 testes, incluindo uma regressão de identidade de eventos. `iniciar.ps1 -SemAbrir` gerou `estado/painel.html` offline. A verificação usou exclusivamente o material já arquivado no repositório.

## Publicação inicial no GitHub · 09/12/2026

A versão preparada para `roryhon32/Walters` inclui os dados públicos e os relatórios de reprodução offline. O primeiro ciclo gera o diretório local `estado/`. Na verificação antes do envio, `python -m pytest tests -q` passou nos 55 testes e `python -m pesquisa --help` listou os comandos do bot.

## Expansão multimercado · 08/12/2026

O estudo canônico está em `relatorios/mercados_futebol`. Foram adquiridos 18 CSVs de ligas, 102 partidas com eventos e escalações StatsBomb e as versões das fontes. O benchmark publicou 696 combinações fonte–contrato de equipe, dez séries individuais condicionais à participação, calibração, modelos, correlações e regras de liquidação. O teste 2025/26 e a Euro 2024 já foram utilizados.

O painel ganhou a aba Mercados de futebol. O ciclo mantém outra carteira em `estado/mercados.sqlite`; as previsões e as odds de abertura de uma posição são congeladas. A execução prospectiva inicial registrou 7.764 previsões em 38 jogos e 20 reservas de R$ 1. Na repetição da mesma fotografia, o ciclo inseriu zero previsões. A apuração usa as próximas publicações dos resultados.

Reprodução offline confirmou igualdade dos arquivos de comparação, calibração, validação, financeiro, parâmetros dos modelos, métricas individuais e Monte Carlo da banca. Há evidência de melhora probabilística para 65 combinações frente à média da liga. A política de gols O/U 2,5 e handicap asiático teve ROI conjunto negativo. Os demais preços históricos e as escalações pré-jogo com horário verificável permanecem limites de cobertura. [Métodos, resultados e fontes](docs/mercados_futebol.md)

## Plano de 08/12/2026

1. Auditar dados, contabilidade e 270 combinações legadas. Preservar os arquivos publicados.
2. Comparar modelos esportivos com dados disponíveis no instante das previsões. Congelar a seleção na validação.
3. Adicionar análise temporal ao radar e controle dinâmico de exposição. Verificar invariantes e sensibilidade.
4. Integrar coleta, conciliação e painel local com persistência e recuperação.
5. Executar o fluxo completo, testar regressões e publicar evidências e limites.

A suíte de entrada passou em 22 casos. A criação de pastas temporárias pelo pytest exigiu execução autorizada fora do sandbox do Windows.

## Resultado do ciclo

- **Concluído**. Reexecução das 270 células fixas com SHA-256 idêntico e execução de 270 células dinâmicas. Contabilidade, ICs, paradas e estresse de derrotas verificados.
- **Concluído**. Radar temporal, desvio robusto, quatro modelos esportivos, seleção por log loss e avaliação posterior em 91 jogos da Premier League e 120 da Championship. Ambos os testes finais da temporada 2024/25 já foram utilizados.
- **Concluído**. Ciclo público e offline, SQLite transacional, histórico de decisões, retorno após falha, controle de duplicidades, apuração e painel local em português. Instalador e inicializador executados. A suíte ampliada passou em 31 casos, além da navegação automatizada no Edge.
- **Em acompanhamento**. Às 14h46 de Brasília de 08/12/2026 havia 12 partidas com previsões esportivas congeladas, zero resultados da coleta confirmados e dez posições abertas na carteira AB de 5%. O próximo insumo é a publicação dos resultados. O monitor periódico roda enquanto o processo local está aberto.
- **Parcial**. O radar mede variações observadas em fotografias sucessivas e foi exercitado com mudança controlada de preço. A fonte é periódica. A amostra prospectiva ainda não permite estimar distribuição empírica de recusa, atraso ou vantagem financeira. Notícias, escalações e xG por finalização exigem fontes com data de disponibilidade.
- **Bloqueado**. Integração com 1Win sem permissão oficial verificável para o projeto. A pesquisa científica funciona com os arquivos públicos. Investigações e fontes em docs/riscos.md.

## Continuidade

Reiniciar pelo README e pelo último registro confirmado na aba Sistema. Após publicação de novos placares, o ciclo confere as liquidações, avalia probabilidades por modelo e registra os resultados na carteira corrente. Para o próximo estudo, congelar os critérios e usar uma temporada independente. Os relatórios detalhados estão em docs/auditoria.md e docs/desempenho.md.

## Graphify local

Em 08/12/2026, o Graphify 0.9.128 gerou `graphify-out/graph.json` e `graphify-out/graph.html` com 289 nós, 1.155 relações e 18 comunidades. A extração estrutural usa apenas código e a configuração local exclui dados, estado e relatórios gerados. O MCP local retornou estatísticas e uma consulta com referências a `pesquisa/mercados/estudo.py`. Em um segundo projeto temporário, a mesma sequência de atualização incorporou uma função nova e retirou a função substituída do grafo. As instruções globais do Codex orientam a criação sob demanda por projeto e a atualização ao fim de alterações relevantes.

Uma nova instância do Codex descobriu as 13 ferramentas do servidor `graphify-local-test`. O servidor respondeu com `Method not found` à listagem opcional de modelos de URI de recursos. As consultas e as estatísticas do grafo passaram nos testes.
