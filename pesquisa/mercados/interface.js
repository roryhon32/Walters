function futebol(){
 const m=d.multi;
 if(!m){document.getElementById('mercados').textContent='Estudo multimercado ainda não disponível.';return}
 el('multiLink').href=m.link;el('sbMarca').src=m.logo;
 const teams=new Map(m.events.map(r=>[r[0],r]));
 const options=(id,items)=>{for(const [value,label] of items){const op=document.createElement('option');op.value=value;op.textContent=label;el(id).append(op)}};
 const stamp=v=>v?new Date(v.replace(' ','T')).toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo'}):'—';
 options('multiJogo',m.events.map(r=>[r[0],r[1]+' · '+r[2]+' × '+r[3]+' · '+stamp(r[4])]));
 function chooseGame(){const old=el('multiStat').value;el('multiStat').replaceChildren();const stats=new Set(m.forecast.filter(r=>r[0]===el('multiJogo').value).map(r=>r[1].split(' / ')[0]));options('multiStat',[['','Todas'],...Array.from(stats).sort().map(s=>[s,s])]);if(stats.has(old))el('multiStat').value=old;agenda()}
 options('multiFonte',[['','Todas'],['Football-Data','Football-Data'],['StatsBomb','StatsBomb']]);
 options('multiArquivo',m.archive.slice().sort((a,b)=>b.date.localeCompare(a.date)).map(v=>[v.event,v.date.slice(0,10)+' · '+v.home+' × '+v.away]));
 function agenda(){
  const id=el('multiJogo').value,team=teams.get(id),stat=el('multiStat').value;
  const list=m.forecast.filter(r=>r[0]===id&&(!stat||r[1].split(' / ')[0]===stat)&&(!el('multiPreco').checked||r[5]!=null));
  el('multiHora').textContent=team?'Início '+stamp(team[4])+' · fotografia '+stamp(team[5])+' · Brasília · '+list.length+' contratos':'Sem partidas coletadas';
  table('multiPrevisoes',['Contrato','Modelo','Vitória integral','Meia vitória','Devolução','Meia perda','Odd justa','Odd B365','Retorno esperado','IC histórico da faixa¹','Amostra da faixa','Hora da odd','Hora da previsão','Idade da foto na decisão (min)','Treino observado em','Média por lado com o árbitro'],list.map(r=>[r[1],r[2],pct(r[3]),pct(r[14]),pct(r[13]),pct(r[12]),num(r[4]),num(r[5]),pct(r[6]),r[7]==null||r[8]==null?'—':pct(r[7])+' a '+pct(r[8]),r[15],r[5]==null?'—':stamp(r[9]),stamp(r[10]),num(r[17]),stamp(r[16]),num(r[18])]));
  if(list.length)el('multiHora').textContent+=' · ¹ IC de 95% da frequência histórica de vitória integral na faixa prevista.';
 }
 function validation(){const term=el('multiBusca').value.toLowerCase(),src=el('multiFonte').value;const rows=m.metrics.filter(r=>(!src||r.fonte===src)&&r.contrato.toLowerCase().includes(term));table('multiResultados',['Fonte','Contrato','Modelo','Jogos','Brier','Δ vs. liga','IC 95% da diferença','p Holm','Situação'],rows.map(r=>[r.fonte,r.contrato,r.modelo,r.n,num(r.brier),num(r.delta_brier),num(r.ic_inf)+' a '+num(r.ic_sup),num(r.p_holm),r.status]));
 const selected=new Set(rows.map(r=>[r.fonte,r.estatistica,r.periodo].join('|')));
 table('multiModelos',['Fonte','Estatística','Período','Divisão','Modelo','Partidas','Log loss da contagem'],m.models.filter(r=>selected.has([r.fonte,r.estatistica,r.periodo].join('|'))).map(r=>[r.fonte,r.estatistica,r.periodo,r.divisao,r.modelo,r.n_partidas,num(r.nll)]))}
 function athletes(){
  const id=el('multiArquivo').value,n=el('multiNome').value.toLocaleLowerCase();
  const game=m.archive.find(r=>r.event===id);
  if(game)table('multiEquipes',['Contagem',game.home,game.away],Object.keys(game).filter(k=>k.endsWith('_H')).map(k=>[k.slice(0,-2),game[k],game[k.slice(0,-1)+'A']]));
  table('multiCartoes',['Equipe','Convenção','1º tempo','2º tempo','Partida'],m.cards.filter(r=>r.event===id).map(r=>[r.equipe,r.regra,r.primeiro,r.segundo,r.total]));
  table('multiEuro',['Contrato','Modelo','Vitória','Meia vitória','Devolução','Meia perda','Odd justa','Liquidação'],m.euroForecasts.filter(r=>r[0]===id).map(r=>[r[1],r[2],pct(r[3]),pct(r[4]),pct(r[5]),pct(r[6]),num(r[7]),num(r[8])]));
  table('multiEscalacao',['Equipe','Atleta','Titular','Chutes','No alvo','Gols','Amarelos','Vermelhos','Defesas'],m.observedPlayers.filter(r=>r.event===id&&r.name.toLocaleLowerCase().includes(n)).map(r=>[r.team,r.name,r.starter?'Sim':'Não',r.chutes,r.no_alvo,r.gols,r.amarelos,r.vermelhos,r.defesas]));
  table('multiPlayerRows',['Jogador','Mercado','Linha acima de','Probabilidade se jogar','Participou','Contagem'],m.playerHistory.filter(r=>r.event===id&&r.nome.toLocaleLowerCase().includes(n)).map(r=>[r.nome,r.mercado,r.linha,pct(r.p),r.participou?'Sim':'Não',r.contagem]))}
 function view(){const views={agenda:'multiAgenda',evidencia:'multiEvidencia',atletas:'multiAtletas',banca:'multiBanca',fontes:'multiFontes'};for(const [k,v] of Object.entries(views))el(v).hidden=el('multiVista').value!==k}
 el('multiVista').onchange=view;el('multiBusca').oninput=validation;el('multiFonte').onchange=validation;el('multiArquivo').onchange=athletes;el('multiNome').oninput=athletes;
 el('multiJogo').onchange=chooseGame;for(const id of ['multiStat','multiPreco'])el(id).onchange=agenda;
 table('multiFinanceiro',['Família','Entradas unitárias','Resultado','ROI','IC 95% por semanas'],m.finance.map(r=>[r.familia,r.entradas,reais(r.lucro_reais*100),pct(r.roi),pct(r.ic_inf)+' a '+pct(r.ic_sup)]));
 table('multiJogadores',['Mercado','Atleta-partidas','Partidas','Sem participação elegível','Brier','Situação'],m.players.map(r=>[r.mercado,r.n,r.partidas,r.devolvidas,num(r.brier),r.status]));
 table('multiCorr',['Fonte','Liga','Contagem','Outra contagem','Partidas','Correlação'],m.corr.map(r=>[r.fonte,r.liga,r.mercado,r.outro,r.n,num(r.correlacao)]));
 table('multiApostas',['Evento','Contrato','Reserva inicial','Odd','Crédito na liquidação'],m.positions.map(r=>[r[0],r[1],reais(r[2]),num(r[3]),r[4]==null?'Em aberto':reais(r[4])]));
 table('multiExposicao',['Evento','Entradas','Exposição','Pior resultado líquido','Melhor resultado líquido'],m.exposure.map(r=>[r[0],r[1],reais(r[2]),reais(r[3]),reais(r[4])]));
 table('multiLiquidado',['Contrato','Partidas','Brier prospectivo'],m.live.map(r=>[r[0],r[1],num(r[2])]));
 table('multiRisco',['Trajetórias','Semanas','Meta de R$ 2 mil','Saldo mediano','P5 a P95','Saldo cronológico'],m.bankStudy.map(r=>[r.replicas,r.semanas,pct(r.meta),reais(r.saldo_mediano*100),reais(r.saldo_p5*100)+' a '+reais(r.saldo_p95*100),reais(r.saldo_cronologico*100)]));
 el('multiSaldo').textContent=m.bank?'Saldo liquidado '+reais(m.bank.saldo)+' · caixa '+reais(m.bank.disponivel)+' · reservado '+reais(m.bank.reservado)+' · resultado '+reais(m.bank.lucro):'Aguardando ciclo';
 table('multiVersoes',['Fonte / liga','Coleta UTC','SHA-256'],m.sources);table('multiLogs',['Instante UTC','Nível','Mensagem'],m.logs);
 table('multiRadar',['Evento','Contrato','Hora da cotação','B365','Média publicada','Desvio','Odd justa','Retorno esperado'],(m.radar||[]).sort((a,b)=>Math.abs(b[5]||0)-Math.abs(a[5]||0)).map(r=>[r[0],r[1],stamp(r[2]),num(r[3]),num(r[4]),pct(r[5]),num(r[6]),pct(r[7])]));
 chooseGame();validation();athletes();view();
}
futebol();
