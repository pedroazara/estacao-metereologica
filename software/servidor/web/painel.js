'use strict';
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const number = (n, digits = 0) => Number.isFinite(n) ? n.toLocaleString('pt-BR', {minimumFractionDigits:digits, maximumFractionDigits:digits}) : '—';
const finite = v => typeof v === 'number' && Number.isFinite(v);
const copy = v => JSON.parse(JSON.stringify(v));
const SOURCES = {ambienteRs485:'Ambiente · RS485',ens160Aht21:'Qualidade do ar · ENS160 + AHT21',ambienteAht21:'Ambiente · AHT21',qualidadeArEns160:'Qualidade do ar · ENS160',temperaturaKy028:'Temperatura · KY-028',luminosidadeGy302:'Luz · GY-302',somCelular:'Som · Celular',gpsCelular:'Localização · Celular',temperaturaKy013:'Temperatura · KY-013 (legado)',ruidoKy038:'Som · KY-038 (legado)'};
const RAMPS = {temperature:['#122B5C','#5C82C4','#F7C948'],humidity:['#bbdfd4','#429a9b','#2a617b'],light:['#f5e6a8','#b6a341','#697c32'],sound:['#d9c5eb','#a47bb7','#684e8d'],gps:['#C9D6EE','#5C82C4','#122B5C'],air:['#C9D6EE','#2E4E8C','#F7C948']};
const state = {sigma:8,view:'sessoes',sessions:[],plans:[],selected:null,planId:null,plan:null,data:null,layers:[],focus:null,active:new Set(),coverage:null,mode:'points',edit:false,editingId:null,strokes:[],history:[],tool:'paint',request:0,loading:false,lastList:'',saving:false};
let map, pointsGroup, routeLine, areaGroup, coverageGroup, surfaceGroup, cursor, pointRenderer, areaRenderer;
let coverageRequest = 0;
let lastBounds = null, toastTimer, polling = false, dragging = false, currentStroke = null, lastDrawPoint = null;

async function api(path, body) {
  const response = await fetch(path, {cache:'no-store', ...(body === undefined ? {} : {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)})});
  const data = await response.json();
  if (!response.ok || data?.ok === false) throw new Error(data?.erro || `A base respondeu com erro (${response.status}).`);
  return data;
}
function toast(message, error=false) {
  clearTimeout(toastTimer); $('#toast').textContent=message; $('#toast').classList.toggle('error',error); $('#toast').hidden=false;
  toastTimer=setTimeout(()=>$('#toast').hidden=true,6000);
}
function online(ok) {
  $('#status-dot').className='status-dot '+(ok?'online':'offline');
  $('#status-text').textContent=ok?'Base conectada':'Base indisponível';
  $('#status-sub').textContent=ok?'Raspberry Pi · rede local':'Tentando reconectar…';
  $('#notice').hidden=ok;
  if(!ok) $('#notice').textContent='Não foi possível atualizar a base. Confira a rede; os dados exibidos são da última atualização.';
  if(ok) $('#last-update').textContent='Atualizado às '+new Date().toLocaleTimeString('pt-BR',{hour:'2-digit',minute:'2-digit'});
}
function dateValue(item) {
  if(finite(item.inicio)) return new Date(item.inicio*1000);
  const m=(item.sessao||'').match(/(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})/);
  if(m) return new Date(`${m[1]}-${m[2]}-${m[3]}T${m[4]}:${m[5]}:${m[6]}`);
  return new Date(item.criado_em||item.processada_em||'');
}
function dateText(item,long=false) {
  const d=dateValue(item); if(Number.isNaN(d.getTime())) return item.sessao?.replace('.jsonl','') || 'Sem data';
  return d.toLocaleDateString('pt-BR',{day:'2-digit',month:long?'long':'short',year:'numeric'});
}
function timeText(item) { const d=dateValue(item); return Number.isNaN(d.getTime())?'':d.toLocaleTimeString('pt-BR',{hour:'2-digit',minute:'2-digit'}); }
function sessionTitle(item) { return dateText(item,true)+' · '+timeText(item); }
function ramp(layer) {
  const id=layer?.id||'';
  return RAMPS[/temp/.test(id)?'temperature':/umid/.test(id)?'humidity':/lux/.test(id)?'light':/db/.test(id)?'sound':/^gps/.test(id)?'gps':'air'];
}
function rgbOf(layer,value) {
  const colors=ramp(layer); let t=layer.max>layer.min?(value-layer.min)/(layer.max-layer.min):.5; t=Math.max(0,Math.min(1,t));
  const x=t*2, i=Math.min(1,Math.floor(x)), k=x-i;
  const rgb=h=>[1,3,5].map(n=>parseInt(h.slice(n,n+2),16)); const a=rgb(colors[i]),b=rgb(colors[i+1]);
  return a.map((v,j)=>Math.round(v+(b[j]-v)*k));
}
function color(layer,value) { return `rgb(${rgbOf(layer,value).join(',')})`; }
// Superfície por kernel gaussiano (média ponderada por exp(-d²/2σ²)).
// As leituras são antes agrupadas em blocos de σ/2: parado num lugar, o GPS
// acumula dezenas de pontos que, sem isso, dominariam a vizinhança. Uma célula
// só recebe valor se houver bloco medido a até 1,5σ; longe das medições fica
// vazia em vez de inventar dado. Coordenadas locais em metros, norte para cima.
function gaussSurface(samples,sigma,maxCells=300){
  if(!samples.length||!(sigma>0))return null;
  const lat0=samples.reduce((s,p)=>s+p.lat,0)/samples.length, lon0=samples.reduce((s,p)=>s+p.lon,0)/samples.length;
  const kx=111320*Math.cos(lat0*Math.PI/180), ky=110540, bin=Math.max(1,sigma/2), groups=new Map();
  for(const p of samples){
    const x=(p.lon-lon0)*kx, y=(p.lat-lat0)*ky, key=Math.floor(x/bin)+','+Math.floor(y/bin);
    const g=groups.get(key)||{x:0,y:0,v:0,n:0};g.x+=x;g.y+=y;g.v+=p.v;g.n++;groups.set(key,g);
  }
  const blocks=[...groups.values()].map(g=>({x:g.x/g.n,y:g.y/g.n,v:g.v/g.n}));
  const reach=1.5*sigma, cut=3*sigma, buckets=new Map();
  for(const b of blocks){const key=Math.floor(b.x/cut)+','+Math.floor(b.y/cut);(buckets.get(key)||buckets.set(key,[]).get(key)).push(b);}
  const xs=blocks.map(b=>b.x), ys=blocks.map(b=>b.y);
  const minX=Math.min(...xs)-reach, maxX=Math.max(...xs)+reach, minY=Math.min(...ys)-reach, maxY=Math.max(...ys)+reach;
  const cell=Math.max(1,Math.ceil(Math.max(maxX-minX,maxY-minY)/maxCells));
  const W=Math.max(1,Math.ceil((maxX-minX)/cell)), H=Math.max(1,Math.ceil((maxY-minY)/cell));
  const values=new Float32Array(W*H).fill(NaN), near=new Float32Array(W*H).fill(Infinity), inv=1/(2*sigma*sigma), reach2=reach*reach, cut2=cut*cut;
  let min=Infinity, max=-Infinity;
  for(let j=0;j<H;j++){const y=maxY-(j+.5)*cell, by=Math.floor(y/cut);
    for(let i=0;i<W;i++){const x=minX+(i+.5)*cell, bx=Math.floor(x/cut);let sw=0,sv=0,d2min=Infinity;
      for(let dx=-1;dx<=1;dx++)for(let dy=-1;dy<=1;dy++)for(const b of buckets.get((bx+dx)+','+(by+dy))||[]){
        const d2=(b.x-x)**2+(b.y-y)**2;if(d2>cut2)continue;if(d2<d2min)d2min=d2;const w=Math.exp(-d2*inv);sw+=w;sv+=w*b.v;}
      if(d2min<=reach2&&sw>0){const v=sv/sw;values[j*W+i]=v;near[j*W+i]=Math.sqrt(d2min);if(v<min)min=v;if(v>max)max=v;}
    }
  }
  return {W,H,cell,values,near,min,max,blocks:blocks.length,reach,
    bounds:[[lat0+(maxY-H*cell)/ky,lon0+minX/kx],[lat0+maxY/ky,lon0+(minX+W*cell)/kx]]};
}
function shortLabel(layer) { return (layer?.rotulo||'').split(' · ')[0]; }
function points() { return (state.data?.pontos||[]).filter(p=>finite(p.lat)&&finite(p.lon)); }
function focused() { return state.layers.find(l=>l.id===state.focus); }
function pointValue(p,id=state.focus) { return p.valores?.[id]; }

function overview() { $('#nav-count').textContent=state.sessions.length; }

function renderList() {
  const plans=state.view==='planos', query=$('#search').value.toLocaleLowerCase('pt-BR');
  const all=plans?state.plans:state.sessions;
  const list=all.filter(s=>[s.nome,s.sessao,s.dev,dateText(s)].join(' ').toLocaleLowerCase('pt-BR').includes(query));
  $('#collection-count').textContent=all.length;
  if(!list.length) {
    $('#collection-list').innerHTML=`<p class="empty-list">${query?'Nenhum resultado para esta busca.':plans?'Crie sua primeira área e marque onde deseja medir.':'Nenhuma coleta recebida. Envie uma sessão pelo aplicativo para começar.'}</p>`;
    return;
  }
  $('#collection-list').innerHTML=list.map(s=>{
    const chosen=plans?s.id===state.planId:state.selected===s.sessao;
    return `<button class="collection-item ${chosen?'selected':''}" data-id="${esc(plans?s.id:s.sessao)}" aria-pressed="${chosen}" title="${esc(plans?s.nome:s.sessao)}"><span class="collection-item-top"><strong>${esc(plans?s.nome:dateText(s))}</strong><svg class="item-icon"><use href="#${plans?'i-map':'i-arrow'}"/></svg></span><small>${esc(s.dev||'Estação')} ${plans?'':'· '+esc(timeText(s))}</small><span class="collection-item-bottom"><span>${plans?esc(dateText(s)):number(s.n_derivado||0)+' pontos'}</span><em class="${s.ativo?'active':''}">${plans?(s.ativo?'Ativa':'Planejada'):s.n_derivado?'Sincronizada':'Sem GPS'}</em></span></button>`;
  }).join('');
  $$('#collection-list .collection-item').forEach(el=>el.onclick=async()=>{if(!await allowLeave())return; plans?selectPlan(Number(el.dataset.id)):selectSession(el.dataset.id);});
}
async function refresh({manual=false}={}) {
  if(polling)return; polling=true;
  try {
    const [s,p]=await Promise.all([api('/sessoes'),api('/planos')]);
    const oldSessions=JSON.stringify(state.sessions), oldSelected=JSON.stringify(state.sessions.find(x=>x.sessao===state.selected));
    state.sessions=(s.sessoes||[]).sort((a,b)=>dateValue(b).getTime()-dateValue(a).getTime()); state.plans=p||[];
    const changedSession=oldSelected!==JSON.stringify(state.sessions.find(x=>x.sessao===state.selected));
    const changedData=oldSessions!==JSON.stringify(state.sessions);
    const key=JSON.stringify([state.sessions,state.plans,state.view]);
    if(key!==state.lastList){state.lastList=key;renderList();}
    overview(); online(true);
    if(!state.selected && state.view==='sessoes' && state.sessions.length) await selectSession(state.sessions[0].sessao);
    if(!manual&&!state.edit&&!state.loading){
      if(state.view==='sessoes'&&state.selected&&changedSession)await selectSession(state.selected,false);
      else if(state.view==='planos'&&state.planId&&changedData)await selectPlan(state.planId,false);
    }
    if(manual){
      if(!state.edit && state.view==='sessoes' && state.selected)await selectSession(state.selected,false);
      if(!state.edit && state.view==='planos' && state.planId)await selectPlan(state.planId,false);
      toast('Dados atualizados.');
    }
  } catch(e){online(false);if(manual)toast(e.message,true);} finally{polling=false;}
}
async function switchView(view) {
  if(view===state.view)return;
  if(!await allowLeave())return;
  state.request++;setLoading(false); state.view=view; state.mode='points'; state.coverage=null; state.data=null; state.layers=[]; state.lastList='';
  $$('.nav-item').forEach(b=>{b.classList.toggle('active',b.dataset.view===view);b.dataset.view===view?b.setAttribute('aria-current','page'):b.removeAttribute('aria-current');});
  const plans=view==='planos';
  $('#breadcrumb-view').textContent=plans?'Planejamento':'Sessões';
  $('#heading-action').hidden=!plans;
  $('#collection-title').textContent=plans?'Suas áreas':'Suas sessões';
  $('#search').value='';$('#search').placeholder=plans?'Buscar área...':'Buscar sessão...';
  $('#collection-caption').textContent=plans?'ÁREAS PLANEJADAS':'MAIS RECENTES';
  $('#map-eyebrow').textContent=plans?'PLANEJAMENTO DE CAMPO':'EXPLORAR SESSÃO';
  $('#session-tools').hidden=plans;$('#plan-mode-label').hidden=!plans;$('#route-control').hidden=plans;
  $('#plan-inspector').hidden=!plans;$('#plan-details').hidden=true;$('#plan-form').hidden=true;
  $('#layers-inspector').hidden=false;
  if(plans)$('#layers-inspector').before($('#plan-inspector'));else $('#plan-inspector').before($('#layers-inspector'));
  resetMap(); renderList();renderLayers();overview();
  if(plans && state.planId)await selectPlan(state.planId);
  else if(plans && state.plans.length)await selectPlan(state.plans[0].id);
  else if(!plans && state.selected)await selectSession(state.selected);
  else emptyState(plans?'Nenhuma área selecionada':'Nenhuma sessão selecionada',plans?'Crie uma área e pinte no mapa os lugares onde deseja coletar.':'Envie uma coleta pelo aplicativo para começar.');
}
function emptyState(title,description) {
  $('#map-empty').hidden=false;$('#map-empty h3').textContent=title;$('#map-empty p').textContent=description;
  $('#selection-title').textContent=state.view==='planos'?'Planeje uma área':'Nenhuma sessão selecionada';
  $('#selection-subtitle').textContent='';$('#export').disabled=true;
}
function resetMap(){if(pointsGroup)pointsGroup.clearLayers();if(surfaceGroup)surfaceGroup.clearLayers();if(areaGroup)areaGroup.clearLayers();if(coverageGroup)coverageGroup.clearLayers();if(routeLine)routeLine.setLatLngs([]);$('#map-legends').innerHTML='';$('#map-message').hidden=true;lastBounds=null;$('#point-count').textContent='Nenhuma medição selecionada';$('#export').disabled=true;}
function setLoading(value){
  state.loading=value;
  for(const id of ['export','edit-plan','activate-plan','delete-plan','mode-coverage'])$('#'+id).disabled=value;
  if(!value)$('#export').disabled=!points().length;
  $('#workspace').setAttribute('aria-busy',String(value));
}
async function selectSession(name,fit=true){
  const token=++state.request;setLoading(true);
  $('#map-message').hidden=false;$('#map-message').textContent='Carregando sessão…';
  try{
    const data=await api('/sessao?nome='+encodeURIComponent(name));if(token!==state.request)return;
    state.selected=name;state.mode=keepSurface();state.coverage=null;state.data=data;state.layers=data.camadas||[];renderList();
    const item=state.sessions.find(s=>s.sessao===name)||{sessao:name};
    $('#selection-title').textContent=sessionTitle(item);$('#selection-subtitle').textContent=(item.dev||'Estação')+' · '+number(data.resumo?.duracao_s/60,1)+' min de coleta';
    $('#plan-inspector').hidden=true;$('#layers-inspector').hidden=false;
    resetMap();setLayerDefaults();renderLayers();renderMap(fit);overview();updateMode();online(true);
  }catch(e){if(token!==state.request)return;$('#map-message').textContent='Não foi possível carregar esta sessão.';toast(e.message,true);}finally{if(token===state.request)setLoading(false);}
}
function setLayerDefaults(){
  const ids=new Set(state.layers.map(l=>l.id));
  state.active=new Set([...state.active].filter(id=>ids.has(id)));
  if(!ids.has(state.focus))state.focus=(state.layers.find(l=>l.n>0&&!l.id.startsWith('gps_'))||state.layers.find(l=>l.n>0)||state.layers[0])?.id||null;
  if(state.focus)state.active.add(state.focus);
}
function renderLayers(){
  $('#layer-count').textContent=state.layers.length;$('#layer-focus').disabled=!state.layers.length;
  const groups=new Map(); for(const l of state.layers){if(!groups.has(l.sensor))groups.set(l.sensor,[]);groups.get(l.sensor).push(l);}
  $('#layer-focus').innerHTML=state.layers.length?[...groups].map(([s,ls])=>`<optgroup label="${esc(SOURCES[s]||s)}">${ls.map(l=>`<option value="${esc(l.id)}" ${l.id===state.focus?'selected':''}>${esc(shortLabel(l))} (${esc(l.unidade)})${l.n?'':' · sem pontos'}</option>`).join('')}</optgroup>`).join(''):'<option>Nenhuma camada disponível</option>';
  $('#layer-list').innerHTML=[...groups].map(([s,ls])=>`<div class="layer-group-heading">${esc(SOURCES[s]||s)}</div>${ls.map(l=>`<div class="layer-row ${l.id===state.focus?'focus':''}"><input id="layer-${esc(l.id)}" type="checkbox" data-layer="${esc(l.id)}" ${state.active.has(l.id)?'checked':''}><span class="layer-dot" style="background:${ramp(l)[1]}"></span><label for="layer-${esc(l.id)}">${esc(shortLabel(l))}</label><span class="layer-number">${l.n?number(l.n):'sem pontos'}</span><button class="focus-layer" data-focus="${esc(l.id)}" title="Focar ${esc(l.rotulo)}" aria-label="Focar ${esc(l.rotulo)}"><svg><use href="#i-fit"/></svg></button></div>`).join('')}`).join('');
  if(!state.layers.length)$('#layer-list').innerHTML='<p class="empty-list">As camadas aparecerão quando houver medições nesta seleção.</p>';
  $$('#layer-list input').forEach(el=>el.onchange=()=>{
    el.checked?state.active.add(el.dataset.layer):state.active.delete(el.dataset.layer);
    if(el.checked && !state.active.has(state.focus))state.focus=el.dataset.layer;
    if(!el.checked && state.focus===el.dataset.layer)state.focus=[...state.active][0]||null;
    coverageRequest++;state.mode=keepSurface();renderLayers();renderMap();updateMode();
  });
  $$('#layer-list [data-focus]').forEach(b=>b.onclick=()=>setFocus(b.dataset.focus));
  $('#overlay-explainer').hidden=state.active.size<2;
  $('#layers-intro').textContent=state.view==='planos'?'Medições dentro desta área, separadas por sensor.':'As medidas registradas nesta coleta, separadas por sensor.';
  const recorded=state.data?.selecao_registrada;
  $('#sensor-note').textContent=state.view==='planos'?'A área reúne as sessões desta estação. Cada escala é calculada apenas com os pontos da camada.':state.data?(recorded?'A lista respeita os sensores escolhidos na coleta. Leituras ausentes não viram pontos no mapa.':'Sessão antiga: camadas identificadas pelas leituras disponíveis. Não há seleção de sensores registrada.') : '';
  renderSummary();
}
function setFocus(id){coverageRequest++;state.focus=id;state.active.add(id);coverageRequest++;state.mode=keepSurface();renderLayers();renderMap();updateMode();}
function renderSummary(){
  const l=focused();$('#focus-summary').hidden=!l;if(!l)return;
  const raw=!l.n&&l.estatisticas_amostras?.n>0;const stats=raw?l.estatisticas_amostras:l;
  $('#focus-source').textContent=SOURCES[l.sensor]||l.sensor;$('#focus-name').textContent=shortLabel(l);
  $('#focus-mean').textContent=number(stats.media,l.casas);$('#focus-unit').textContent=l.unidade;
  $('#focus-min').textContent=number(stats.min,l.casas)+' '+l.unidade;$('#focus-max').textContent=number(stats.max,l.casas)+' '+l.unidade;
  const values=points().map(p=>pointValue(p,l.id));const vals=values.filter(finite);
  const toY=v=>45-(l.max>l.min?(v-l.min)/(l.max-l.min):.5)*35;
  let path='';let connected=false;values.forEach((v,i)=>{if(!finite(v)){connected=false;return;}path+=(connected?'L':'M')+(5+i/Math.max(1,values.length-1)*230).toFixed(1)+','+toY(v).toFixed(1)+' ';connected=true;});
  $('#sparkline').innerHTML=vals.length?`<path d="M5 46H235" stroke="#C9D6EE"/><path d="${path}" stroke="${ramp(l)[1]}" stroke-width="2" fill="none"/>`:'';
  $('#sparkline').hidden=!vals.length;
  $('#focus-samples').textContent=raw?`${number(stats.n)} leituras sem posição associada. Estatísticas da coleta; não há pontos para esta camada.`:l.n?`${number(l.n)} pontos com leitura válida${finite(l.n_amostras)?' · '+number(l.n_amostras)+' leituras registradas':''}. A média representa os pontos exibidos.`:'Sensor selecionado, sem leituras válidas associadas a uma posição.';
  if(l.id==='celular_dbfs')$('#focus-samples').textContent+=' dBFS mede o nível digital, não a pressão sonora.';
  if(l.id==='celular_db_spl')$('#focus-samples').textContent+=' Estimativa baseada na calibração do celular; média dos níveis, não Leq.';
  if(points().some(p=>p.metadados?.[l.id]?.saturado))$('#focus-samples').textContent+=' Há leituras com saturação do microfone.';
  if(l.id==='gps_rumo')$('#focus-samples').textContent+=' Média aritmética; direções próximas de 0°/360° exigem atenção.';
}

function ensureMap(){
  if(map)return true;
  if(!window.L){$('#map-empty').hidden=false;$('#map-empty h3').textContent='O mapa não carregou';$('#map-empty p').textContent='Confira a conexão com a internet e atualize a página. Seus dados continuam disponíveis na base.';return false;}
  map=L.map('map',{preferCanvas:true,zoomControl:false,maxZoom:22}).setView([-21.2257,-44.9774],16);
  L.control.zoom({position:'topright'}).addTo(map);
  L.control.scale({imperial:false,position:'bottomright',maxWidth:90}).addTo(map);
  const tiles=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxNativeZoom:19,maxZoom:22,attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'}).addTo(map);
  tiles.on('tileerror',()=>{if(!state.edit){$('#map-message').textContent='Mapa de fundo indisponível. As medições continuam visíveis.';$('#map-message').hidden=false;}});
  map.createPane('areaPane');map.getPane('areaPane').style.zIndex=350;map.getPane('areaPane').style.opacity=.32;map.getPane('areaPane').style.pointerEvents='none';
  pointRenderer=L.canvas({padding:.5});areaRenderer=L.canvas({pane:'areaPane',padding:.5});
  map.createPane('surfacePane');map.getPane('surfacePane').style.zIndex=380;map.getPane('surfacePane').style.pointerEvents='none';
  areaGroup=L.layerGroup().addTo(map);surfaceGroup=L.layerGroup().addTo(map);pointsGroup=L.layerGroup().addTo(map);coverageGroup=L.layerGroup().addTo(map);
  routeLine=L.polyline([],{color:'#2E4E8C',weight:2,opacity:.35,dashArray:'4,5',interactive:false}).addTo(map);
  setupDrawing();map.on('zoomend',()=>{if(state.edit)renderArea(state.strokes);else if(state.view==='planos'&&state.plan)renderArea(state.plan.tracos||[]);else if(state.mode==='coverage'&&state.coverage)renderArea(state.coverage.tracos||[]);});
  return true;
}
function popup(p){
  const time=finite(p.ts)?new Date(p.ts*1000).toLocaleTimeString('pt-BR'):'';
  const rows=state.layers.filter(l=>finite(pointValue(p,l.id))).map(l=>`<div class="popup-row ${l.id===state.focus?'focus':''}"><span>${esc(l.rotulo)}</span><strong>${number(pointValue(p,l.id),l.casas)} ${esc(l.unidade)}</strong></div>`).join('');
  const meta=p.metadados?.[state.focus]||{};
  return `<div class="popup-heading">LEITURAS NESTA POSIÇÃO ${esc(time)}</div>${rows||'Sem leitura válida.'}<div class="popup-meta">${number(p.lat,6)}, ${number(p.lon,6)}${finite(meta.idade_s)?' · leitura há '+number(meta.idade_s,1)+' s':''}${meta.saturado?' · microfone saturado':''}</div>`;
}
function renderMap(fit=false){
  if(!state.data || state.edit)return;
  const ps=points();$('#export').disabled=!ps.length;
  $('#map-message').hidden=true;
  if(!ensureMap())return;
  pointsGroup.clearLayers();coverageGroup.clearLayers();surfaceGroup.clearLayers();
  if(state.view==='sessoes')areaGroup.clearLayers();
  routeLine.setLatLngs(state.view==='sessoes'&&$('#show-route').checked?ps.map(p=>[p.lat,p.lon]):[]);
  $('#map-empty').hidden=true;
  if(!ps.length && state.view==='sessoes'){
    $('#map-empty').hidden=false;$('#map-empty h3').textContent='Uma coleta sem localização';$('#map-empty p').textContent='Esta sessão não registrou pontos de GPS. Confira as leituras disponíveis nas camadas ao lado.';
  }
  if(state.mode==='coverage'&&state.coverage){renderCoverage();return;}
  if(state.mode==='surface'&&state.view==='sessoes'){renderSurface(ps,fit);return;}
  const active=state.layers.filter(l=>state.active.has(l.id));
  const ordered=[...active.filter(l=>l.id!==state.focus),...active.filter(l=>l.id===state.focus)];
  ordered.forEach((l,index)=>{
    const isFocus=l.id===state.focus;const radius=isFocus?5.2:8+(ordered.length-index-2)*2.8;
    for(const p of ps){const v=pointValue(p,l.id);if(!finite(v))continue;
      const marker=L.circleMarker([p.lat,p.lon],{renderer:pointRenderer,radius,weight:isFocus?1.2:2.2,color:isFocus?'#ffffff':color(l,v),fillColor:color(l,v),fillOpacity:isFocus?.95:0,opacity:isFocus?.9:.75}).addTo(pointsGroup);
      marker.bindPopup(()=>popup(p),{maxWidth:360});
    }
  });
  renderLegends(active);
  const visible=ps.filter(p=>active.some(l=>finite(pointValue(p,l.id)))).length;
  $('#point-count').textContent=`${number(visible)} de ${number(ps.length)} pontos · ${active.length} camada${active.length===1?'':'s'}`;
  $('#map-footer-note').textContent=state.view==='planos'?'Medições dentro da área':'Coordenadas do GPS do celular';
  if(ps.length&&!visible){$('#map-message').hidden=false;$('#map-message').textContent=active.length?'As camadas ativas não têm leituras válidas nesta seleção.':'Ative uma camada para mostrar suas medições.';}
  if(!ps.length&&state.view==='planos'){$('#map-message').hidden=false;$('#map-message').textContent='Nenhuma medição desta estação dentro da área ainda.';}
  if(fit&&ps.length)lastBounds=L.latLngBounds(ps.map(p=>[p.lat,p.lon]));
  map.invalidateSize();if(fit)fitMap();
}
function renderLegends(active){
  $('#map-legends').innerHTML=active.map(l=>`<div class="map-legend"><div class="legend-name"><span>${esc(l.rotulo)}</span><small>${esc(l.unidade)}</small></div>${l.n?`<div class="gradient" style="background:linear-gradient(90deg,${ramp(l).join(',')})"></div><div class="legend-range"><span>${number(l.min,l.casas)}</span><span>${number(l.max,l.casas)}</span></div>`:'<div class="legend-empty">Sem pontos válidos</div>'}</div>`).join('');
}
function fitMap(){if(map&&lastBounds?.isValid())map.fitBounds(lastBounds,{padding:[35,50],maxZoom:19});}
function keepSurface(){return state.mode==='surface'?'surface':'points';}
function updateMode(){$('#mode-points').classList.toggle('selected',state.mode==='points');$('#mode-surface').classList.toggle('selected',state.mode==='surface');$('#sigma-control').hidden=state.mode!=='surface';$('#mode-coverage').classList.toggle('selected',state.mode==='coverage');$('#route-control').hidden=state.view==='planos'||state.mode==='coverage';}
async function showCoverage(){
  if(!state.selected||state.view!=='sessoes'||state.loading)return;
  const name=state.selected,token=state.request,cToken=++coverageRequest;
  try{
    const c=await api('/sessao/cobertura?nome='+encodeURIComponent(name));if(token!==state.request||cToken!==coverageRequest)return;
    if(!c.plano_nome){toast('Esta estação ainda não tem uma área ativa. Ative uma área no planejamento.');return;}
    state.coverage=c;state.mode='coverage';updateMode();renderMap();
  }catch(e){toast(e.message,true);}
}
function renderCoverage(){
  const c=state.coverage;if(!map||!c)return;pointsGroup.clearLayers();coverageGroup.clearLayers();routeLine.setLatLngs([]);renderArea(c.tracos||[]);
  const ps=c.pontos||[];for(const p of ps)L.circleMarker([p.lat,p.lon],{renderer:pointRenderer,radius:5,weight:1,color:'#fff',fillColor:p.dentro?'#2E4E8C':'#9ba99b',fillOpacity:.9}).bindPopup(`${p.dentro?'Dentro':'Fora'} da área <b>${esc(c.plano_nome)}</b>`).addTo(coverageGroup);
  const count=ps.filter(p=>p.dentro).length;
  $('#map-legends').innerHTML=`<div class="map-legend"><div class="legend-name">${esc(c.plano_nome)}</div><div class="coverage-info">${number(count)} / ${number(ps.length)} pontos dentro<br>Azul: dentro · cinza: fora</div></div>`;
  $('#point-count').textContent=number(count)+' pontos dentro da área';$('#map-footer-note').textContent='Cobertura da sessão selecionada';
}

function renderSurface(ps,fit){
  const layer=focused();routeLine.setLatLngs($('#show-route').checked?ps.map(p=>[p.lat,p.lon]):[]);
  const samples=layer?ps.map(p=>({lat:p.lat,lon:p.lon,v:pointValue(p,layer.id),p})).filter(s=>finite(s.v)):[];
  const surface=gaussSurface(samples,state.sigma);
  if(!surface||!(surface.max>=surface.min)){$('#map-legends').innerHTML='';$('#map-message').hidden=false;$('#map-message').textContent='A camada em foco não tem leituras com posição para interpolar.';$('#point-count').textContent='Sem superfície';return;}
  const canvas=document.createElement('canvas');canvas.width=surface.W;canvas.height=surface.H;
  const ctx=canvas.getContext('2d'),img=ctx.createImageData(surface.W,surface.H),scale={...layer,min:surface.min,max:surface.max};
  surface.values.forEach((v,k)=>{if(Number.isNaN(v))return;const c=rgbOf(scale,v),fade=Math.min(1,(surface.reach-surface.near[k])/(.3*surface.reach));img.data.set([c[0],c[1],c[2],Math.round(255*fade)],k*4);});
  ctx.putImageData(img,0,0);
  L.imageOverlay(canvas.toDataURL(),surface.bounds,{pane:'surfacePane',opacity:.8,interactive:false}).addTo(surfaceGroup);
  for(const s of samples)L.circleMarker([s.lat,s.lon],{renderer:pointRenderer,radius:2.2,weight:0,fillColor:'#1f2a3b',fillOpacity:.5}).bindPopup(()=>popup(s.p),{maxWidth:360}).addTo(pointsGroup);
  renderLegends([scale]);
  $('#map-legends .map-legend').insertAdjacentHTML('beforeend',`<div class="coverage-info">Kernel gaussiano σ ${number(state.sigma)} m · vazio a mais de ${number(surface.reach)} m de uma medição</div>`);
  $('#point-count').textContent=`${number(samples.length)} leituras · ${number(surface.blocks)} blocos · ${shortLabel(layer)}`;
  $('#map-footer-note').textContent='Superfície estimada; não é medição em cada ponto';
  if(fit&&ps.length)lastBounds=L.latLngBounds(ps.map(p=>[p.lat,p.lon]));
  map.invalidateSize();if(fit)fitMap();
}
function metersToPixels(radius,lat){return radius/(40075016.686*Math.cos(lat*Math.PI/180)/Math.pow(2,map.getZoom()+8));}
function renderArea(strokes){
  if(!areaGroup)return;areaGroup.clearLayers();
  for(const t of strokes){
    if(!t.pontos?.length)continue;
    if(t.pontos.length>1)L.polyline(t.pontos,{renderer:areaRenderer,pane:'areaPane',color:'#5C82C4',opacity:1,weight:metersToPixels(t.raio_m,t.pontos[0][0])*2,lineCap:'round',lineJoin:'round',interactive:false}).addTo(areaGroup);
    for(const p of t.pontos)L.circle(p,{renderer:areaRenderer,pane:'areaPane',radius:t.raio_m,stroke:false,fillColor:'#5C82C4',fillOpacity:1,interactive:false}).addTo(areaGroup);
  }
}
function areaBounds(strokes){const bounds=L.latLngBounds([]);for(const t of strokes)for(const p of t.pontos||[])bounds.extend(L.latLng(p).toBounds(t.raio_m*2));return bounds;}
async function selectPlan(id,fit=true){
  if(!await allowLeave())return;
  const token=++state.request;setLoading(true);
  try{
    const [plan,ps,layers]=await Promise.all([api('/plano?id='+id),api('/plano/pontos?id='+id),api('/plano/camadas?id='+id)]);if(token!==state.request)return;
    if(!plan.tracos)throw new Error('Esta área não foi encontrada.');
    state.planId=id;state.mode='points';state.plan=plan;renderList();state.data={pontos:Array.isArray(ps)?ps:ps.pontos||[]};state.layers=Array.isArray(layers)?layers:layers.camadas||[];
    $('#selection-title').textContent=plan.nome;$('#selection-subtitle').textContent=plan.dev+' · criada em '+dateText(plan);
    $('#plan-inspector').hidden=false;$('#plan-details').hidden=false;$('#plan-form').hidden=true;$('#layers-inspector').hidden=false;
    $('#plan-state').textContent=plan.ativo?'ATIVA':'PLANEJADA';
    $('#plan-description').textContent=plan.ativo?'Esta é a área disponível para esta estação no aplicativo.':'Ative esta área para disponibilizá-la à estação no aplicativo.';
    $('#activate-plan').innerHTML=plan.ativo?'Desativar para coleta':'Ativar para coleta <svg><use href="#i-arrow"/></svg>';
    $('#activate-plan').classList.toggle('primary',!plan.ativo);
    resetMap();if(ensureMap()){renderArea(plan.tracos);lastBounds=areaBounds(plan.tracos);}
    setLayerDefaults();renderLayers();renderMap();if(fit)fitMap();overview();
  }catch(e){if(token!==state.request)return;toast(e.message,true);}finally{if(token===state.request)setLoading(false);}
}
async function confirmAction(title,text,accept='Confirmar'){
  $('#confirm-title').textContent=title;$('#confirm-text').textContent=text;$('#confirm-accept').textContent=accept;
  const d=$('#confirm-dialog');d.showModal();
  return new Promise(resolve=>{let done=false;const finish=v=>{if(done)return;done=true;d.close();resolve(v);};$('#confirm-cancel').onclick=()=>finish(false);$('#confirm-accept').onclick=()=>finish(true);d.oncancel=e=>{e.preventDefault();finish(false);};});
}
async function allowLeave(){
  if(!state.edit)return true;
  if(state.saving){toast('Aguarde o salvamento da área.');return false;}
  if((state.history.length||$('#plan-name').value.trim())&&!await confirmAction('Descartar esta edição?','As alterações ainda não salvas serão descartadas. A área salva anteriormente permanece disponível.','Descartar'))return false;
  endEdit();return true;
}
async function startEdit(existing=false){
  if(state.loading||state.saving)return;
  if(state.view!=='planos')await switchView('planos');
  if(state.edit && !await allowLeave())return;
  state.request++;state.edit=true;state.editingId=existing?state.planId:null;state.history=[];state.strokes=existing?copy(state.plan.tracos):[];state.data=null;state.layers=[];
  if(!existing)state.planId=null;
  $('#plan-inspector').hidden=false;$('#plan-form').hidden=false;$('#plan-details').hidden=true;$('#layers-inspector').hidden=true;
  $('#plan-state').textContent=existing?'EDIÇÃO':'RASCUNHO';$('#plan-name').value=existing?state.plan.nome:'';$('#plan-device').value=existing?state.plan.dev:(state.sessions.find(s=>s.sessao===state.selected)?.dev||'esp32-01');
  $('#plan-name').disabled=existing;$('#plan-device').disabled=existing;
  $('#selection-title').textContent=existing?'Editar · '+state.plan.nome:'Nova área de coleta';$('#selection-subtitle').textContent='Pinte no mapa a área da coleta.';
  resetMap();$('#map-empty').hidden=true;
  if(!ensureMap()){endEdit();return;}
  renderArea(state.strokes);setTool('paint');updateDrawing();renderList();overview();$('#drawing-hint').hidden=false;
  map.invalidateSize();$('#plan-name').focus();
}
function endEdit(){
  finishStroke();state.edit=false;state.editingId=null;state.history=[];dragging=false;
  $('#plan-form').hidden=true;$('#drawing-hint').hidden=true;$('#map').classList.remove('drawing-active');
  if(map){map.dragging.enable();map.doubleClickZoom.enable();map.touchZoom.enable();if(cursor){map.removeLayer(cursor);cursor=null;}}
}
function setTool(tool){
  finishStroke();state.tool=tool;$$('[data-tool]').forEach(b=>{b.classList.toggle('selected',b.dataset.tool===tool);b.setAttribute('aria-pressed',String(b.dataset.tool===tool));});
  if(map){const move=tool==='move';move?map.dragging.enable():map.dragging.disable();move?map.touchZoom.enable():map.touchZoom.disable();map.doubleClickZoom.disable();if(cursor){map.removeLayer(cursor);cursor=null;}}
  $('#map').classList.toggle('drawing-active',tool!=='move');
  $('#drawing-hint').textContent=tool==='move'?'Arraste para mover o mapa. Volte ao pincel para desenhar.':tool==='erase'?'Arraste para apagar. Desfazer também recupera a borracha.':'Clique ou arraste no mapa para pintar sua área.';
}
function updateDrawing(){
  $('#drawing-count').textContent=state.strokes.length?number(state.strokes.length)+' pincelada'+(state.strokes.length===1?'':'s')+' · alterações ainda não salvas':'Nenhuma pincelada';
  $('#undo').disabled=!state.history.length||state.saving;$('#save-plan').disabled=!state.strokes.length||state.saving;
}
function saveHistory(){state.history.push(copy(state.strokes));if(state.history.length>60)state.history.shift();}
function setupDrawing(){
  const el=$('#map');
  el.addEventListener('pointerdown',e=>{
    if(!state.edit||state.saving||state.tool==='move'||e.button!==0||e.target.closest('.leaflet-control'))return;
    e.preventDefault();e.stopPropagation();dragging=true;lastDrawPoint=null;saveHistory();
    if(state.tool==='paint'){currentStroke={raio_m:Number($('#brush-radius').value),pontos:[]};state.strokes.push(currentStroke);}
    el.setPointerCapture(e.pointerId);applyBrush(map.mouseEventToLatLng(e));
  },true);
  el.addEventListener('pointermove',e=>{
    if(!state.edit||state.tool==='move')return;
    const ll=map.mouseEventToLatLng(e),radius=Number($('#brush-radius').value);
    if(!cursor)cursor=L.circle(ll,{radius,weight:1.5,dashArray:'4,4',color:state.tool==='erase'?'#ba7055':'#2E4E8C',fill:false,interactive:false}).addTo(map);
    else cursor.setLatLng(ll).setRadius(radius);
    if(dragging){e.preventDefault();e.stopPropagation();applyBrush(ll);}
  },true);
  for(const event of ['pointerup','pointercancel','lostpointercapture'])el.addEventListener(event,finishStroke,true);
  el.addEventListener('pointerleave',()=>{if(cursor){map.removeLayer(cursor);cursor=null;}});
}
function eraseStrokes(strokes,ll,radius,distance){
  const split=[];
  for(const t of strokes){
    // Interpolate long segments so the eraser also works on legacy/sparse strokes.
    const dense=[];
    for(let i=0;i<t.pontos.length;i++){
      const a=t.pontos[i];if(i){const b=t.pontos[i-1],n=Math.max(1,Math.ceil(distance(b,a)/Math.max(.5,Math.min(radius,t.raio_m)*.35)));
        for(let j=1;j<n;j++)dense.push([b[0]+(a[0]-b[0])*j/n,b[1]+(a[1]-b[1])*j/n]);}
      dense.push(a);
    }
    let run=[];
    for(const p of dense){if(distance(ll,p)>radius+t.raio_m){run.push(p);}else if(run.length){split.push({raio_m:t.raio_m,pontos:run});run=[];}}
    if(run.length)split.push({raio_m:t.raio_m,pontos:run});
  }
  return split;
}
function applyBrush(ll){
  const radius=Number($('#brush-radius').value);if(lastDrawPoint&&map.distance(lastDrawPoint,ll)<radius*.2)return;lastDrawPoint=ll;
  if(state.tool==='paint'&&currentStroke)currentStroke.pontos.push([ll.lat,ll.lng]);
  else if(state.tool==='erase'){
    // Split erased runs: reconnecting survivors would silently paint the hole again.
    state.strokes=eraseStrokes(state.strokes,[ll.lat,ll.lng],radius,(a,b)=>map.distance(a,b));
  }
  renderArea(state.strokes);updateDrawing();
}
function finishStroke(){if(!dragging)return;dragging=false;currentStroke=null;lastDrawPoint=null;state.strokes=state.strokes.filter(t=>t.pontos.length);updateDrawing();}
async function savePlan(){
  finishStroke();if(!state.strokes.length||state.saving)return;
  const name=$('#plan-name').value.trim(),dev=$('#plan-device').value.trim();
  if(!name||!dev){toast('Informe o nome da área e a estação.',true);(!name?$('#plan-name'):$('#plan-device')).focus();return;}
  state.saving=true;updateDrawing();$('#save-plan').textContent='Salvando…';
  try{
    const result=await api(state.editingId?'/plano/atualizar':'/plano',state.editingId?{id:state.editingId,tracos:state.strokes}:{nome:name,dev,tracos:state.strokes});
    const id=state.editingId||result.id, token=state.request;endEdit();state.saving=false;await refresh();if(state.request===token&&state.view==='planos')await selectPlan(id);toast('Área salva. Ative-a quando estiver pronta para a coleta.');
  }catch(e){toast('Não foi possível salvar: '+e.message,true);}finally{state.saving=false;$('#save-plan').innerHTML='Salvar área <svg><use href="#i-check"/></svg>';updateDrawing();}
}
async function deletePlan(){
  if(!state.planId||state.edit||state.loading)return;
  const id=state.planId,token=state.request,name=state.plan.nome;
  if(!await confirmAction('Excluir esta área?',`“${name}” será excluída. As sessões e medições coletadas serão preservadas.`,'Excluir área'))return;
  try{
    await api('/plano/apagar',{id});
    if(state.request===token&&state.view==='planos'){
      state.planId=null;state.plan=null;state.data=null;state.layers=[];resetMap();renderLayers();$('#plan-details').hidden=true;
      emptyState('Nenhuma área selecionada','Crie uma nova área ou selecione uma das áreas salvas.');
    }
    await refresh();toast('Área excluída.');
  }catch(e){toast(e.message,true);}
}
async function activatePlan(){
  if(!state.planId||state.edit||state.loading)return;
  const id=state.planId,token=state.request,active=state.plan.ativo,b=$('#activate-plan');b.disabled=true;
  try{
    await api(active?'/plano/desativar':'/plano/ativar',{id});await refresh();
    if(state.request===token&&state.view==='planos'&&state.planId===id)await selectPlan(id,false);
    toast(active?'Área desativada.':'Área disponível para esta estação no aplicativo.');
  }catch(e){toast(e.message,true);}finally{if(!state.loading)b.disabled=false;}
}
function exportCSV(){
  const ps=points();if(!ps.length||state.loading)return;
  const cell=v=>'"'+String(v??'').replace(/"/g,'""')+'"';
  const headers=['data_hora','latitude','longitude',...state.layers.map(l=>l.rotulo+' ['+l.unidade+']')];
  const rows=ps.map(p=>[finite(p.ts)?new Date(p.ts*1000).toISOString():'',p.lat,p.lon,...state.layers.map(l=>pointValue(p,l.id)??'')]);
  const blob=new Blob(['\ufeff'+[headers,...rows].map(r=>r.map(cell).join(';')).join('\r\n')],{type:'text/csv;charset=utf-8'});
  const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=(state.view==='sessoes'?state.selected?.replace('.jsonl',''):('area-'+state.planId))+'-camadas.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);toast('Exportação das camadas preparada.');
}

$$('.nav-item').forEach(b=>b.onclick=()=>switchView(b.dataset.view));
$('#heading-action').onclick=async()=>{if(state.view==='planos')await startEdit();else await switchView('planos');};
$('#refresh').onclick=()=>refresh({manual:true});$('#search').oninput=renderList;
$('#layer-focus').onchange=e=>setFocus(e.target.value);$('#fit').onclick=fitMap;
$('#show-route').onchange=()=>renderMap();$('#mode-points').onclick=()=>{coverageRequest++;state.mode='points';renderMap();updateMode();};$('#mode-coverage').onclick=showCoverage;$('#mode-surface').onclick=()=>{coverageRequest++;state.mode='surface';renderMap();updateMode();};
$('#sigma').oninput=e=>{state.sigma=Number(e.target.value);$('#sigma-value').textContent=state.sigma+' m';if(state.mode==='surface')renderMap();};
$('#export').onclick=exportCSV;$('#edit-plan').onclick=()=>startEdit(true);$('#activate-plan').onclick=activatePlan;$('#delete-plan').onclick=deletePlan;
$$('[data-tool]').forEach(b=>b.onclick=()=>setTool(b.dataset.tool));
$('#brush-radius').oninput=e=>{$('#brush-value').textContent=e.target.value+' m';if(cursor)cursor.setRadius(Number(e.target.value));};
$('#undo').onclick=()=>{if(state.history.length){state.strokes=state.history.pop();renderArea(state.strokes);updateDrawing();}};
$('#clear-drawing').onclick=()=>{if(state.strokes.length){saveHistory();state.strokes=[];renderArea([]);updateDrawing();}};
$('#save-plan').onclick=savePlan;$('#cancel-edit').onclick=async()=>{const id=state.planId;if(!await allowLeave())return;$('#layers-inspector').hidden=false;if(id)await selectPlan(id);else{resetMap();state.layers=[];renderLayers();emptyState('Nenhuma área selecionada','Crie uma área e pinte no mapa os lugares onde deseja coletar.');}};
window.addEventListener('beforeunload',e=>{if(state.edit&&state.history.length){e.preventDefault();e.returnValue='';}});
window.addEventListener('keydown',e=>{if(state.edit&&(e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'&&!['INPUT','TEXTAREA'].includes(document.activeElement.tagName)){e.preventDefault();$('#undo').click();}});
new ResizeObserver(()=>{if(map)map.invalidateSize();}).observe($('#map'));
function clock(){$('#clock').textContent=new Date().toLocaleTimeString('pt-BR',{hour:'2-digit',minute:'2-digit'});}clock();setInterval(clock,30000);
refresh();setInterval(()=>{if(!document.hidden&&!state.edit)refresh();},10000);
