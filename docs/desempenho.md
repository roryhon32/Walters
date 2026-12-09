# Desempenho estatístico em 08/12/2026

**A amostra não demonstrou vantagem financeira.** A comparação abaixo usa a temporada 2024/25. A seleção ocorreu entre quatro modelos esportivos na validação. O arquivo de seleção foi gravado antes de avaliar o teste. A referência de mercado usa o triplo pré-jogo B365 sem margem.

| Liga | Jogos de treino com placar arquivado | Validação | Teste | Log loss Poisson no teste | Log loss mercado | Diferença e IC de 95% |
|---|---:|---:|---:|---:|---:|---:|
| Premier League | 213 | 60 | 91 | 1,0273 | 0,9566 | +0,0707 [0,0291 a 0,1045] |
| Championship | 322 | 109 | 120 | 1,0633 | 1,0555 | +0,0078 [−0,0403 a 0,0532] |

Log loss menor indica previsões melhores. A diferença por partida foi reamostrada de forma pareada em 3.000 réplicas, por semanas inteiras, com a semente da configuração. A Premier League teve oito semanas de teste e a Championship sete. A incerteza entre temporadas e correlações entre semanas sucessivas ficam fora desse intervalo. O Brier do Poisson no teste foi 0,6184 e 0,6388 respectivamente. Os arquivos incluem previsões individuais e calibração por seleção com contagem por faixa. [Premier League](../relatorios/modelos_E0/index.html) · [Championship](../relatorios/modelos_E1/index.html)

O modelo Poisson estima gols a partir de mando, ataque e defesa, com suavização equivalente a seis jogos e meia-vida de 120 dias. A alternativa Dixon–Coles usa uma correção nos quatro placares baixos estimada no treino. Ela compartilha os mesmos estimadores de intensidade do Poisson. Elo usa atualização sequencial e um componente de empate. A regressão logística multiclasse usa força relativa e as intensidades de gols como variáveis, regularização L2 e dados anteriores a cada linha de treino. As probabilidades vêm dos modelos. O conjunto esportivo de entrada contém placares. As intensidades estimadas não são xG medido por finalização. [Dixon e Coles, 1997](https://doi.org/10.1111/1467-9876.00065)

Com banca de R$ 100, a política de ordens condicionais de 1% no teste da Premier League liquidou 10 entradas e terminou com R$ 97,27. Na Championship liquidou 18 entradas e terminou com R$ 106,74. A execução supõe preenchimento à cotação histórica pré-jogo se ela atingir o preço implícito no retorno mínimo. O horário exato de cada odd é desconhecido. O acerto de um modelo no backtest pode decorrer de poucas partidas. [Ordens E0](../relatorios/modelos_E0/ordens_teste.csv) · [Ordens E1](../relatorios/modelos_E1/ordens_teste.csv)

## Risco simulado

Para ambos os motores, cenário neutro antes dos filtros e horizonte de 500 liquidações, os resultados abaixo usam 100.000 trajetórias por célula. A política dinâmica reduz pela metade a fração-base sempre que o saldo liquidado fica pelo menos 20% abaixo do pico. As frações continuam sujeitas ao mínimo e às exposições.

| Fração-base | Política | Atingiu R$ 2.000 | Caiu abaixo de R$ 50 | Parou por inviabilidade | Saldo mediano |
|---|---|---:|---:|---:|---:|
| 5% | Fixa | 2,129% | 65,120% | 15,167% | R$ 69,29 |
| 5% | Dinâmica | 0,670% | 38,650% | 3,666% | R$ 88,59 |
| 20% | Fixa | 8,183% | 95,686% | 87,940% | R$ 2,31 |
| 20% | Dinâmica | 8,103% | 92,292% | 57,734% | R$ 4,94 |

O mínimo virtual também muda o efeito da redução. Na fração-base de 1%, a política dinâmica alcançou inviabilidade em 55,180% das trajetórias desse recorte. A redução pós-queda exige saldo maior para sustentar o mínimo. Cada probabilidade depende das hipóteses do gerador, da execução e da política. [Comparação completa](../relatorios/auditoria/politicas.csv) · [Experimento dinâmico e intervalos](../relatorios/risco_dinamico/index.html)
