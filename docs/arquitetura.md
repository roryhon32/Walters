# Arquitetura e recuperação

O sistema executa em um único computador Windows. O processo Python consulta duas fontes públicas por HTTPS e grava em SQLite. O navegador abre um arquivo HTML autônomo. A interface não solicita credenciais e a aplicação não contém cliente de apostas ou transferências.

| Componente | Responsabilidade |
|---|---|
| config, dados | Validação do escopo 1X2, UTC, relógios de disponibilidade, odds, identificadores e SHA-256. |
| esportivo, benchmark, forma, modelo | Poisson, ajuste de placares baixos, Elo e regressão logística, referência de mercado, congelamento cronológico e avaliação. |
| motores, replay | Comparações por seleção e contrato, movimentos temporais, integridade, valor esperado e deduplicação das posições virtuais. |
| banca, simulacao, experimento, auditoria | Reservas e liquidações em centavos, políticas fixa e dinâmica, simulação paralela, intervalos e invariantes. |
| fluxo | Coleta pública, importação inicial, previsões persistentes, conciliação, recuperação de falhas e materialização de relatórios. |
| painel, relatorios | Painel de leitura, tabelas CSV, gráficos, manifesto e logs de execução. |

## Percurso de uma cotação

1. O ciclo obtém o CSV sazonal de resultados e a fotografia de jogos futuros. Cada resposta tem data UTC, hash e cópia bruta em `estado/raw`. As tentativas transitórias têm limite de três por arquivo.
2. O banco registra cada mudança de conteúdo. Reconsultar conteúdo idêntico conserva o relógio da última versão distinta. Uma atualização somente de placares também pode motivar nova previsão antes da partida.
3. O modelo esportivo ajusta sua força de ataque e defesa com os resultados da competição disponíveis no arquivo observado. A seleção congelada define a família do modelo. Cada previsão tem as três probabilidades, os hashes da seleção e do treino e o instante em que ambos estavam disponíveis. As equipes sem histórico recebem as estimativas médias da liga.
4. O replay ordena as decisões, compara as fontes anteriores ao corte e aplica os limites de evento e carteira. Cada política tem R$ 100 iniciais próprios. O identificador de uso impede uma segunda reserva na mesma seleção de uma partida. Mudanças conflitantes de calendário do mesmo confronto na temporada ficam isoladas e geram aviso.
5. O primeiro resultado confirmado dá baixa nas entradas da partida. Resultados coletados no mesmo instante entram como um lote para calcular a parada e o pico do patrimônio. Um resultado divergente aborta o ciclo e conserva o último estado confirmado.
6. O painel lê somente o último ciclo publicado no SQLite. A escrita do HTML usa um arquivo temporário e substituição atômica. O painel também abre por duplo clique e funciona offline.

## Persistência e reinicialização

`estado/pesquisa.sqlite` contém as tabelas settings, snapshots, quotes, forecasts, results, runs e logs. Horário, nível e mensagem são consultáveis separadamente. A transação de escrita inicia antes da coleta e serializa os escritores. O replay reconstitui o livro de movimentos a partir de todas as decisões e placares persistidos. Posições anteriores mantêm a previsão usada na origem.

Cada ciclo escreve um diretório próprio em `estado/rodadas`. O banco publica a referência somente ao concluir o ciclo. Uma interrupção entre a criação de arquivos e o commit pode deixar um diretório bruto ou relatório sem referência. A reinicialização ignora esses diretórios. Para retomar, execute novamente `iniciar.ps1 -Atualizar`. Para regenerar apenas a interface, execute o subcomando `painel`.

O modo periódico exige que o processo e o computador permaneçam em execução. O horário da última rodada é a referência de atualização. Para copiar a pesquisa, encerre o monitor e copie a pasta de estado completa junto dos dados e do projeto. Para testar outra configuração de carteira, use `--estado` com outro diretório. O sistema rejeita mudanças retroativas de limites em uma carteira existente.

## Extensão

Os campos esporte, liga, seleção, período, linha e regras fazem parte do contrato. O adaptador Football-Data usa o calendário britânico. A resolução de adiamentos entre datas depende de reconciliação externa. Para implementar outro mercado é necessário definir suas seleções, compatibilidade das referências e regras de liquidação e verificar o replay com resultados conhecidos. O modelo não administra dinheiro real.
