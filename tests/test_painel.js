// Run with: node --test tests/test_painel.js
// Exercises real panel functions without dependencies, browser or network.
'use strict';
const assert = require('node:assert/strict');
const {test} = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function deferred() {
  let resolve, reject;
  const promise = new Promise((ok, fail) => { resolve = ok; reject = fail; });
  return {promise, resolve, reject};
}
function panel() {
  const elements = new Map();
  const get = selector => {
    if (!elements.has(selector)) elements.set(selector, {
      value:'', disabled:false, hidden:false, textContent:'', innerHTML:'',
      classList:{toggle(){}, add(){}, remove(){}}, setAttribute(){}, focus(){},
    });
    return elements.get(selector);
  };
  const context = vm.createContext({
    document:{querySelector:get, querySelectorAll:()=>[]}, window:{}, console,
    setTimeout:()=>0, clearTimeout(){},
  });
  const source = fs.readFileSync(path.join(__dirname,'../src/web/painel.js'),'utf8');
  const code = source.slice(0, source.indexOf("\n$$('.nav-item').forEach(b=>b.onclick"));
  assert.ok(code.length > 1000, 'find initialization boundary');
  vm.runInContext(code, context);
  vm.runInContext(`
    renderList=()=>{};renderLayers=()=>{};renderMap=()=>{};overview=()=>{};
    resetMap=()=>{};fitMap=()=>{};ensureMap=()=>false;toast=()=>{};
    globalThis.panelState=state;
  `, context);
  return {context, state:context.panelState, get};
}
function planned(id) {
  return {nome:'Área '+id, dev:'esp32-01', tracos:[], ativo:false, criado_em:'2026-10-14T12:00:00'};
}

test('plan remains associated with its own data during a slow selection', async () => {
  const {context:c,state,get} = panel();
  state.view='planos';state.planId=1;state.plan=planned(1);state.data={pontos:[]};
  const calls=[], requests=new Map();
  c.api = url => {calls.push(url);const d=deferred();requests.set(url,d);return d.promise;};
  const loading = c.selectPlan(2, false);
  await Promise.resolve();
  assert.equal(state.planId,1);
  assert.equal(state.plan.nome,'Área 1');
  assert.equal(state.loading,true);
  assert.equal(get('#delete-plan').disabled,true);
  await c.deletePlan();
  assert.equal(calls.some(url=>url==='/plano/apagar'),false);
  requests.get('/plano?id=2').resolve(planned(2));
  requests.get('/plano/pontos?id=2').resolve([]);
  requests.get('/plano/camadas?id=2').resolve([]);
  await loading;
  assert.equal(state.planId,2);
  assert.equal(state.plan.nome,'Área 2');
  assert.equal(state.loading,false);
});

test('late response cannot replace the more recently chosen plan', async () => {
  const {context:c,state} = panel();
  state.view='planos';state.planId=1;state.plan=planned(1);
  const requests = new Map();
  c.api = url => {const d=deferred();requests.set(url,d);return d.promise;};
  const second=c.selectPlan(2,false);await Promise.resolve();
  const third=c.selectPlan(3,false);await Promise.resolve();
  for(const id of [3,2]) {
    requests.get('/plano?id='+id).resolve(planned(id));
    requests.get('/plano/pontos?id='+id).resolve([{lat:id,lon:id,valores:{}}]);
    requests.get('/plano/camadas?id='+id).resolve([]);
    await (id===3?third:second);
  }
  assert.equal(state.planId,3);
  assert.equal(state.plan.nome,'Área 3');
  assert.equal(state.data.pontos[0].lat,3);
});

test('failed selection keeps old title, identity and points consistent', async () => {
  const {context:c,state} = panel();
  state.view='planos';state.planId=1;state.plan=planned(1);state.data={pontos:[{lat:1,lon:2}]};
  c.api=async()=>{throw new Error('offline');};
  await c.selectPlan(2,false);
  assert.equal(state.planId,1);
  assert.equal(state.plan.nome,'Área 1');
  assert.equal(state.data.pontos[0].lat,1);
  assert.equal(state.loading,false);
});

test('eraser cuts the middle of a sparse legacy segment without reconnecting it', () => {
  const {context:c} = panel();
  const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
  const source=[{raio_m:3,pontos:[[0,0],[100,0]]}];
  const result=c.eraseStrokes(source,[50,0],10,distance);
  assert.equal(result.length,2);
  assert.ok(result[0].pontos.at(-1)[0]<37);
  assert.ok(result[1].pontos[0][0]>63);
  assert.equal(source[0].pontos.length,2,'must not mutate saved plan while editing');
});

test('eraser also reaches the visible edge of a thick stroke', () => {
  const {context:c} = panel();
  const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
  const result=c.eraseStrokes([{raio_m:15,pontos:[[0,0]]}],[0,14],3,distance);
  assert.equal(result.length,0);
});

const nextTurn=()=>new Promise(resolve=>setImmediate(resolve));

test('saving cannot reopen a plan after navigation during the list refresh', async () => {
  const {context:c,state,get}=panel();
  state.view='planos';state.edit=true;state.editingId=1;state.planId=1;state.plan=planned(1);
  state.strokes=[{raio_m:10,pontos:[[0,0]]}];
  get('#plan-name').value='Área 1';get('#plan-device').value='esp32-01';
  const refreshing=deferred(), opened=[];
  c.api=async()=>({ok:true});c.refresh=()=>refreshing.promise;c.selectPlan=async id=>opened.push(id);
  const saving=c.savePlan();await nextTurn();
  assert.equal(state.edit,false);
  state.view='sessoes';state.request++;state.selected='atual.jsonl';state.data={pontos:[{lat:3,lon:4}]};
  refreshing.resolve();await saving;
  assert.deepEqual(opened,[]);
  assert.equal(state.view,'sessoes');
  assert.equal(state.selected,'atual.jsonl');
  assert.equal(state.data.pontos[0].lat,3);
});

test('deleting an old selection preserves a plan selected while the request runs', async () => {
  const {context:c,state}=panel();
  state.view='planos';state.planId=1;state.plan=planned(1);
  const request=deferred(),sent=[];
  c.confirmAction=async()=>true;c.refresh=async()=>{};
  c.api=(url,body)=>{sent.push({url,id:body.id});return request.promise;};
  const deleting=c.deletePlan();await nextTurn();
  state.request++;state.planId=2;state.plan=planned(2);state.data={pontos:[{lat:2,lon:3}]};
  request.resolve({ok:true});await deleting;
  assert.deepEqual(sent,[{url:'/plano/apagar',id:1}]);
  assert.equal(state.planId,2);
  assert.equal(state.plan.nome,'Área 2');
  assert.equal(state.data.pontos[0].lat,2);
});

test('activation targets its original area and does not reopen another context', async () => {
  const {context:c,state}=panel();
  state.view='planos';state.planId=1;state.plan=planned(1);
  const request=deferred(),sent=[],opened=[];
  c.refresh=async()=>{};c.selectPlan=async id=>opened.push(id);
  c.api=(url,body)=>{sent.push({url,id:body.id});return request.promise;};
  const activating=c.activatePlan();await nextTurn();
  state.request++;state.view='sessoes';state.selected='atual.jsonl';
  request.resolve({ok:true});await activating;
  assert.deepEqual(sent,[{url:'/plano/ativar',id:1}]);
  assert.deepEqual(opened,[]);
  assert.equal(state.view,'sessoes');
});

test('a late coverage response cannot override the newly focused sensor layer', async () => {
  const {context:c,state}=panel();
  state.view='sessoes';state.selected='atual.jsonl';state.mode='points';
  const request=deferred();c.api=()=>request.promise;
  const coverage=c.showCoverage();
  c.setFocus('rs485_temp');
  request.resolve({plano_nome:'Área 1',pontos:[],tracos:[]});await coverage;
  assert.equal(state.mode,'points');
  assert.equal(state.focus,'rs485_temp');
  assert.equal(state.coverage,null);
});

test('polling reloads an open session when its hash changes without new GPS points', async () => {
  const {context:c,state}=panel();
  state.view='sessoes';state.selected='atual.jsonl';
  state.sessions=[{sessao:'atual.jsonl',n_derivado:10,revisao:'a'}];
  const opened=[];
  c.selectSession=async(name,fit)=>opened.push({name,fit});
  c.api=async url=>url==='/sessoes'?{sessoes:[{sessao:'atual.jsonl',n_derivado:10,revisao:'b'}]}:[];
  await c.refresh();
  assert.deepEqual(opened,[{name:'atual.jsonl',fit:false}]);
  await c.refresh();
  assert.equal(opened.length,1,'unchanged polling must not reload again');
});

test('polling reloads an open area after a newly synchronized session', async () => {
  const {context:c,state}=panel();
  state.view='planos';state.planId=1;state.plan=planned(1);state.sessions=[];
  const opened=[];c.selectPlan=async(id,fit)=>opened.push({id,fit});
  c.api=async url=>url==='/sessoes'?{sessoes:[{sessao:'nova.jsonl',n_derivado:10,revisao:'a'}]}:[planned(1)];
  await c.refresh();
  assert.deepEqual(opened,[{id:1,fit:false}]);
});

test('gaussian surface keeps a constant field constant and orients north up', () => {
  const gauss = vm.runInContext('gaussSurface', panel().context);
  const samples = [];
  for (let k = 0; k < 40; k++) samples.push({lat:-15.78 + k * 1e-5, lon:-47.93 + (k % 5) * 1e-5, v:25});
  const s = gauss(samples, 8);
  const filled = [...s.values].filter(v => !Number.isNaN(v));
  assert.ok(filled.length > 0);
  for (const v of filled) assert.ok(Math.abs(v - 25) < 1e-9);
  assert.ok(s.bounds[1][0] > s.bounds[0][0] && s.bounds[1][1] > s.bounds[0][1]);
});

test('gaussian surface leaves cells far from every reading empty', () => {
  const gauss = vm.runInContext('gaussSurface', panel().context);
  // Duas leituras a ~200 m: o meio fica a ~100 m de ambas, muito além de 1,5σ.
  const s = gauss([{lat:0, lon:0, v:10}, {lat:0, lon:0.0018, v:20}], 8);
  const mid = Math.floor(s.H / 2) * s.W + Math.floor(s.W / 2);
  assert.ok(Number.isNaN(s.values[mid]));
  assert.ok([...s.values].some(v => !Number.isNaN(v)));
});

test('many readings while standing still do not outweigh a single nearby reading', () => {
  const gauss = vm.runInContext('gaussSurface', panel().context);
  const still = Array.from({length:50}, () => ({lat:0, lon:0, v:10}));
  // Outra leitura 16 m a leste; o ponto do meio deve ficar perto da média (15).
  const s = gauss([...still, {lat:0, lon:16 / 111320, v:20}], 8, 2000);
  const x = 8, mid = Math.floor(s.H / 2) * s.W + Math.floor((x - (-12)) / s.cell);
  assert.ok(Math.abs(s.values[mid] - 15) < 1.5, `meio = ${s.values[mid]}`);
});
