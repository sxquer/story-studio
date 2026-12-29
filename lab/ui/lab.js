"use strict";
const $=id=>document.getElementById(id), {models,tracks}=JSON.parse($('data').textContent);
const E=t=>String(t??"").replace(/[&<>"']/g,k=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[k]));
const icons={back:'M14 5l-7 7 7 7',next:'M9 5l7 7-7 7',help:'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20M9 9a3 3 0 1 1 4 2.8c-.9.3-1 1-1 2M12 17h.01',down:'M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4',mic:'M8 6a4 4 0 1 1 8 0v6a4 4 0 1 1-8 0ZM5 11v1a7 7 0 0 0 14 0v-1M12 19v3',pen:'M4 16l12-12 4 4L8 20l-5 1zM14 6l4 4'};
const icon=n=>`<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[n]}"/></svg>`;
const txt=(a,b,c='')=>`<button class="link" data-action="${a}" ${c}>${b}</button>`;
const key=(c,t,dash=true)=>`<span class="caption"><i class="key ${dash?'dash':''}" style="--c:${c}"></i>${t}</span>`;
const rgb=['#6952d9','#118c81','#cf7327','#427ccf','#af5587','#728e32'], coral='#dd6047',purple='#6751d4',teal='#0b8a81';
const pretty=t=>t==null?'':Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0');
const pad=x=>String(x).padStart(2,'0');
const signed=x=>x>0?'+'+x:String(x);
const plur=(x,forms)=>x+' '+forms[(x%100>10&&x%100<20)?2:x%10===1?0:x%10>1&&x%10<5?1:2];
const word=n=>plur(n,['слово','слова','слов']), rep=n=>plur(n,['реплика','реплики','реплик']), sceneN=n=>plur(n,['сцена','сцены','сцен']);
const ids=Object.keys(models), sc=(model,r)=>model.scenes.find(b=>b.id===r.scene_id);
let v=ids[0],m=models[v],selected,focus=0,tab='score',axis='words',other=ids[1],W=860, compareMode='tension',currentTime=0;
const sound=$('sound'), modal=$('modal'), tip=$('tip');
const line=(id,model=m)=>model.lines.find(x=>x.id===id);
const ratePeak=(x,k)=>x.scenes.reduce((a,b)=>a.rating[k]>b.rating[k]?a:b);
const gapPeak=x=>x.loops.reduce((a,b)=>a.gap.words>=b.gap.words?a:b);
const evidence=b=>line(b.rating.evidence);
const point=(r,x=m,mode=axis)=>mode==='time'&&x.audio?r.start_s/x.audio.duration_s:mode==='scenes'?(x.scenes.indexOf(sc(x,r))+sc(x,r).rows.indexOf(r.id)/sc(x,r).rows.length)/x.scenes.length:r.offset/x.summary.words;
const end=(r,x=m,mode=axis)=>r.pos+1<x.lines.length?point(x.lines[r.pos+1],x,mode):1;
const span=(b,x=m,mode=axis)=>[point(line(b.rows[0],x),x,mode),end(line(b.rows.at(-1),x),x,mode)];
const center=(b,x=m,mode=axis)=>span(b,x,mode).reduce((a,b)=>(a+b)*.5);
const pct=f=>f*100+'%';
const pos=r=>point(r)*W;
const atFraction=f=>m.lines.reduce((prev,r)=>point(r)<=f?r:prev,m.lines[0]);
function change(id){
  sound.pause(); sound.removeAttribute('src');sound.load();
  v=id;m=models[v];focus=0;axis=m.audio?'time':'words';
  if(v===other)other=ids.find(i=>i!==v);
  selected=evidence(ratePeak(m,'tension'));currentTime=0;
  if(m.audio){sound.src='data:audio/mpeg;base64,'+tracks[v];selected=m.lines[0]}
  render();
}
function render(){
  $('title').textContent=m.title;$('version').value=v;
  const s=m.summary;
  $('subtitle').textContent=[m.draft?'Черновик':m.audio?'Запись '+pretty(m.audio.duration_s):'Сценарий',sceneN(s.scenes),rep(s.lines),word(s.words)].join('  ·  ');
  $('sig').textContent=v+'  /  '+m.revision;
  $('player').hidden=!m.audio||tab!=='score';
  document.querySelectorAll('[data-tab]').forEach(b=>{b.classList.toggle('on',b.dataset.tab===tab);b.hidden=b.dataset.tab==='compare'&&ids.length<2});
  $('body').innerHTML='';
  if(tab==='score'){
    $('body').innerHTML=`<div class="grid"><div><section class="card board"><div class="toolbar"><div class="row"><h2>Карта истории</h2>${txt('guide','Как управлять')}</div>
    <div class="seg" aria-label="Ширина сцен">${[['words','По словам'],['scenes','По сценам'],...(m.audio?[['time','По времени']]:[])].map(([k,n])=>`<button data-axis="${k}" class="${k===axis?'on':''}">${n}</button>`).join('')}</div></div>
    <button id="mobileline" data-action="inspect"></button><div id="timeline" tabindex="0" aria-label="Партитура, стрелки для перехода по репликам"></div>
    <div class="loop-footer" id="summary"></div></section><div class="card overview" id="detail"></div></div>
    <aside class="card" id="inspector"></aside></div>`;
    draw();inspect();reveal();
  }else if(tab==='compare')compare();else if(tab==='text')reader();else review();
}
function svg(inner,h,w=W){return `<svg role="presentation" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">${inner}</svg>`}
function path(d,c,width=2,extra=''){return `<path d="${d}" fill="none" stroke="${c}" stroke-width="${width}" stroke-linejoin="round" stroke-linecap="round" ${extra}/>`}
function dot(x,y,c,r=4,fill='white',w=2){return `<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}" stroke="${c}" stroke-width="${w}"/>`}
function curve(points){return points.map(([x,y],i)=>{if(!i)return 'M'+x+' '+y;let [a,b]=points[i-1],h=(x-a)*.42;return `C${a+h} ${b} ${x-h} ${y} ${x} ${y}`}).join(' ')}
function emotionChart(){
  let h=157,out='';
  for(let n=1;n<=5;n++)out+=path('M0 '+(131-23*n)+'H'+W,'#e8ebf3',1,n%2===0?'stroke-dasharray="3 5"':'');
  out+=path('M0 134H'+W,'#d7dde9',1);
  for(const b of m.scenes){
    let [l,r]=span(b),val=b.rating.valence;
    out+=`<rect x="${l*W+2}" width="${Math.max(1,(r-l)*W-4)}" y="${134-Math.max(1,val*8)}" height="${Math.max(2,Math.abs(val*8))}" rx="3" fill="${val<0?'#e99281':val>0?'#53b4a6':'#bdc6d6'}"/>`;
  }
  for(let [k,c] of [['tension',coral],['arousal',purple]]){
    let pts=m.scenes.map(b=>[center(b)*W,131-b.rating[k]*23]);
    let d=curve([[0,pts[0][1]],...pts,[W,pts.at(-1)[1]]]);
    if(k==='tension')out+=`<defs><linearGradient id="fade" x1="0" x2="0" y1="0" y2="1"><stop stop-color="${c}" stop-opacity=".12"/><stop offset="1" stop-color="${c}" stop-opacity=".01"/></linearGradient></defs><path d="${d}L${W} 112H0Z" fill="url(#fade)"/>`;
    out+=path(d,c,k==='arousal'?2.5:2.8,k==='arousal'?'stroke-dasharray="6 4"':'');
    for(const [i,[x,y]] of pts.entries()){
      const both=m.scenes[i].rating.tension===m.scenes[i].rating.arousal;
      const r=sc(m,selected)===m.scenes[i]?5:3.3;
      out+=dot(x,y,c,both&&k==='tension'?r+1.4:r,both&&k==='arousal'?coral:'white',2);
    }
  }
  return svg(out,h);
}
function stairs(){
  const peak=Math.max(m.summary.peak,1),bottom=74;
  const y=n=>bottom-n/peak*56;
  let d='M0 '+bottom,events='';
  for(const r of m.lines){
    let x=pos(r);
    d+='H'+x+'V'+y(r.count);
    if(r.opened.length||r.closed.length)events+=dot(x,y(r.count),teal,3.1,'white',2);
  }
  return svg(`<path d="${d}H${W}V${bottom}H0Z" fill="${teal}" opacity=".11"/>`+path(d+'H'+W,teal,2.4)+events,86);
}
function threads(){
  const H=m.threads.length*29+16;
  const base=t=>22.5+29*m.threads.indexOf(t);
  const y=(b,t)=>{let join=b.joins.find(j=>j.lines.includes(t));return join?join.lines.map(base).reduce((a,b)=>a+b,0)/join.lines.length:base(t)};
  let out='',nodes='',joints='';
  for(const [idx,t] of m.threads.entries()){
    const c=rgb[idx%rgb.length];let prev=null;
    for(const b of m.scenes){
      if(!b.lines.includes(t))continue;
      const p=[center(b)*W,y(b,t)];
      if(prev){
        const absent=m.scenes.indexOf(b)-prev.index>1;
        out+=path(curve([prev.p,p]),c,absent?1.8:3,absent?'opacity=".52" stroke-dasharray="4 5"':'');
      }
      if(b.joins.some(j=>j.lines.includes(t)))joints+=dot(...p,'#24304d',5.3,'white',2.5);
      else nodes+=dot(...p,'white',4.2,c,1.2);
      prev={p,index:m.scenes.indexOf(b)};
    }
  }
  return svg(out+nodes+joints,H);
}
function loopSvg(){
  let out='';
  for(const [i,q] of m.loops.entries()){
    let y=15+i*30,pts=q.path.map(id=>pos(line(id))),x=pts[0],z=pts.at(-1);
    const c=q.status==='lost'?coral:q.status==='open'?'#be7620':purple;
    let on=selected.active.includes(q.index),bright=focus===q.index;
    out+=path('M0 '+y+'H'+W,'#eef0f6',1);
    out+=`<g opacity="${focus&&!bright?.3:on||bright?.98:.69}">`;
    out+=path(`M${x} ${y}H${z}`,c,bright?4:2.5,q.implicit?'stroke-dasharray="5 3"':'');
    if(q.status!=='closed')out+=path(`M${z} ${y}H${W}`,c,1.5,'stroke-dasharray="2 5"');
    out+=dot(x,y,c,4.1);
    for(let p of pts.slice(1,-1))out+=`<path d="M${p} ${y-5}l5 5-5 5-5-5z" fill="${c}" stroke="white" stroke-width="1"/>`;
    out+=q.status==='closed'?dot(z,y,'white',4.9,c,1.3):path(`M${z-4} ${y-5}l5 5-5 5`,c,2.5);
    out+='</g>';
  }
  return svg(out,m.loops.length*30);
}
function draw(){
  const el=$('timeline'),left=el.scrollLeft,b=sc(m,selected),a=b.rating;
  const mw=Math.max(732,m.scenes.length*38+188);
  el.innerHTML=`<div class="timeline" id="tl" style="min-width:${mw}px"><div class="track"><div class="rail"></div><div id="width"></div></div></div>`;
  W=$('width').getBoundingClientRect().width;
  const [lo,hi]=span(b);
  let guides=m.scenes.map(z=>`<i class="tick" style="left:${pct(span(z)[0])}"></i>`).join('')+`<i class="tick" style="left:100%"></i><i class="halo" style="left:${pct(lo)};width:${pct(hi-lo)}"></i>`;
  const marker=`<i class="playhead" style="left:${pct(point(selected))}"></i>`;
  const band=(label,chart,h,k,extra='')=>`<div class="track"><div class="rail ${extra}">${label}</div><div class="plot" data-chart="${k}" style="height:${h}px">${guides}${chart}${marker}</div></div>`;
  const names=m.scenes.map((s,i)=>{const [l,r]=span(s);return `<button class="scene-btn ${s===b?'on':''}" style="left:${pct(l)};width:${pct(r-l)}" data-scene="${i}" title="${E(s.rating.title)}">${pad(i+1)}</button>`}).join('');
  const cap=(name,val,c)=>key(c,E(name)+`<strong>${val}</strong>`);
  $('tl').innerHTML=band('<div class="tiny">Сцена</div>',names,36,'axis')+
    band(`<b>Эмоции</b><div class="tiny">Оценка ИИ</div>${cap('Ожидание',a.tension,coral)}${cap('Волнение',a.arousal,purple)}${cap('Тон',signed(a.valence),a.valence<0?'#e99281':a.valence>0?'#53b4a6':'#bdc6d6')}`,emotionChart(),157,'emotion')+
    band(`<b>Открытые петли</b><div class="row"><span class="stat" style="color:${teal}">${selected.count}</span><span class="small">пик ${m.summary.peak}</span></div>`,stairs(),86,'count')+
    band(m.threads.map((t,i)=>`<span class="caption" style="height:29px"> <i class="key" style="--c:${rgb[i%rgb.length]}"></i>${E(t)}</span>`).join(''),threads(),m.threads.length*29+16,'threads','rails')+
    `<div class="section lhead"><b>Петли сюжета</b><div class="legend"><span><i>○</i> Завязка</span><span><i>◆</i> Возврат</span><span><i>●</i> Ответ</span><span><i style="color:#b76a19">›</i> Открытый финал</span></div></div>`+
    band(m.loops.map(q=>`<button data-loop="${q.index}" class="loop-button ${focus===q.index?'on':''} ${selected.active.includes(q.index)?'active':''}" title="${E(q.question)}"><i>${pad(q.index)}</i><span>${E(q.label)}</span></button>`).join(''),loopSvg(),m.loops.length*30,'loops','rails');
  el.scrollLeft=left;
  $('summary').textContent=`Всего петель — ${m.loops.length}. Закрыто — ${m.summary.closed}, оставлено открытыми — ${m.summary.open}. ${m.summary.lost?'Потеряно '+m.summary.lost+'. ':''}Пунктир между отметками выделяет скрытую подготовку. В переплетении линий пунктир обозначает перерыв.`;
}
function reveal(){
  const el=$('timeline'),el2=$('tl');if(!el||!el2||el.scrollWidth<=el.clientWidth)return;
  let left=pos(selected),visible=el.clientWidth-parseFloat(getComputedStyle(el2).getPropertyValue('--rail'))-18;
  if(left<el.scrollLeft||left>el.scrollLeft+visible)el.scrollLeft=Math.max(0,left-visible*.55);
}
const tkn=(id,x=m)=>`<button class="tok ${line(id,x)===selected?'on':''}" data-go="${E(id)}" data-v="${E(ids.find(k=>models[k]===x))}">${E(id)}</button>`;
const resultName=q=>q.status==='closed'?'Ответ':q.status==='open'?'Остаётся открытой':'Потеряна';
const markerLabel=(q,i)=>i===0?(q.implicit?'Скрытая завязка':'Завязка'):i===q.path.length-1?resultName(q):'Возврат';
function stateOf(r,q){
  return r.closed.includes(q.index)?'Ответ':r.opened.includes(q.index)?'Завязка':r.returned.includes(q.index)?'Возврат':r.left_open.includes(q.index)?'Без ответа':r.pos>=line(q.path.at(-1)).pos?'Оставлена':'Открыта';
}
const meter=(t,val,c,neg=false)=>`<div class="rating">${t}<span class="meter">${Array.from({length:5},(_,i)=>`<i style="${(neg?i===val+2:i<val)?'background:'+c:''}"></i>`).join('')}</span><b>${neg?signed(val):val+'/5'}</b></div>`;
const noteKey=()=>storageKey(m);
function storageKey(x){return 'story-lab/v1/'+x.revision+'/'+x.structure}
let unsaved={};
function local(x=m){
  const k=storageKey(x);try{return unsaved[k]||JSON.parse(localStorage.getItem(k)||'[]')}catch{return unsaved[k]||[]}
}
function noteBlock(n){return `<div class="note">${tkn(n.line_id)} <span class="small">${E(n.agent)} · ${E({check:'Проверить',proposal:'Правка',observation:'Наблюдение',listener:'Слушатель'}[n.kind])}</span><p>${E(n.text)}</p></div>`}
function facts(ids){
  return ids.map(id=>{
    const f=m.facts.find(f=>f.id===id);
    return `<details><summary>${E(id)} · ${E({verified:'Подтверждено',attributed:'Свидетельство',uncertain:'Гипотеза'}[f.status])}</summary><p>${E(f.claim)}</p>${f.note?`<p class="small">${E(f.note)}</p>`:''}${f.sources.map(s=>{const z=m.sources.find(q=>q.id===s);return `<p class="small">${/^https?:\/\//i.test(z.url)?`<a target="_blank" rel="noopener noreferrer" href="${E(z.url)}">${E(z.title)}</a>`:E(z.title)}<br>${E(z.locator)}</p>`}).join('')}</details>`;
  }).join('');
}
function inspect(){
  const r=selected,b=sc(m,r),i=m.scenes.indexOf(b),a=b.rating;
  const buttons=`<div class="row"><button class="mini" data-step="-1" aria-label="Предыдущая реплика" ${r.pos===0?'disabled':''}>${icon('back')}</button><button class="mini" data-step="1" aria-label="Следующая реплика" ${r.pos===m.lines.length-1?'disabled':''}>${icon('next')}</button></div>`;
  const active=m.loops.filter(q=>r.active.includes(q.index)||r.closed.includes(q.index));
  $('playerinfo').textContent=`${b.rating.title} · ${r.id} · ${pretty(r.start_s)}`;
  const inspector=$('inspector');
  inspector.innerHTML=`<div class="intro"><div class="section"><span class="tiny">Сцена ${pad(i+1)} / ${pad(m.scenes.length)}</span>${buttons}</div><h2>${E(a.title)}</h2>
    <div class="small">${word(b.words)} · ${rep(b.rows.length)}${m.audio?' · '+pretty(b.start_s)+' – '+pretty(b.next_s):''}</div></div>
    <div class="inside"><div class="tokens">${b.rows.map(id=>tkn(id)).join('')}</div><blockquote class="quote">${E(r.text)}</blockquote>
    <div class="rem">${icon('mic')}<span>${E(r.direction)}</span></div>${r.facts.length?`<div style="margin-top:10px">${facts(r.facts)}</div>`:''}
    <div class="section" style="margin-top:14px"><span class="tiny">Реплика ${r.pos+1} / ${m.lines.length}</span><button class="mini" data-action="note">${icon('pen')} Заметка</button></div>${[...m.notes,...local()].filter(n=>n.line_id===r.id).map(noteBlock).join('')}</div>
    <div class="inside"><div class="section"><h3>${E(a.emotion.charAt(0).toUpperCase()+a.emotion.slice(1))}</h3><span class="tiny">Оценка ИИ</span></div>
    ${meter('Ожидание',a.tension,coral)}${meter('Волнение',a.arousal,purple)}${meter('Тон',a.valence,a.valence<0?coral:teal,true)}
    <p>${E(a.reason)} ${tkn(a.evidence)}</p></div>
    <div class="inside"><div class="section"><h3>После реплики</h3><span class="mono" style="color:${teal}">${r.before} → ${r.count}</span></div>
    ${active.map(q=>`<button class="litem" data-loop="${q.index}"><span>${E(q.label)}</span><small>${stateOf(r,q)} ›</small></button>`).join('')||'<p>Пока нет открытых вопросов.</p>'}</div>
    <div class="inside"><h3>Задача сцены</h3><p>${E(b.turn)}</p><p class="small">${E(b.emotion)}</p>${b.joins.map(j=>`<details><summary>Схождение линий</summary><p>${E(j.effect)}</p></details>`).join('')}<details><summary>Переход</summary><p>${E(b.next)}</p></details>
    <details><summary>Опоры развязки</summary>${m.setups.filter(s=>[s.first,s.payoff].includes(b.id)).map(s=>`<p><b>${E(s.who)}</b> · ${E(s.first)} → ${E(s.payoff)}<br>${E(s.work)}</p>`).join('')||'<p>В этой сцене нет отдельных отметок.</p>'}</details></div>`;
  inspector.scrollTop=0;
  $('mobileline').innerHTML='<span class="mono">'+E(r.id)+'</span><span>'+E(r.text)+'</span><b>↓</b>';
  let g=gapPeak(m);
  $('detail').innerHTML=`<div class="section"><h3>Самый длинный промежуток между отметками</h3><span class="badge">${word(g.gap.words)}</span></div><p>${E(g.question)} Между ${tkn(g.gap.first)} и ${tkn(g.gap.last)} проходит ${rep(g.gap.lines)}. ${g.gap.seconds!=null?'Между началами реплик '+pretty(g.gap.seconds)+'. ':''}Вспоминается ли вопрос при возвращении к нему?</p>${txt('gap','Проследить петлю →')}`;
}
function openDialog(title,html){
  tip.hidden=true;$('dt').textContent=title;$('dc').innerHTML=html;
  if(!modal.open)modal.showModal();modal.scrollTop=0;
}
function showLoop(id){
  sound.pause();focus=id;draw();
  const q=m.loops.find(q=>q.index===id);
  openDialog('Петля '+pad(id)+' · '+q.label,`<h3>${E(q.question)}</h3><p>${E(q.result)}</p>
  <p class="small">Самый длинный промежуток между отметками — ${word(q.gap.words)}. ${q.implicit?'Скрытая завязка означает, что мотив уже подготовлен, хотя вопрос ещё может не возникнуть у слушателя.':''}</p>
  ${q.path.map((rid,i)=>`<div class="phase">${tkn(rid)}<div><span>${markerLabel(q,i)} · ${E(line(rid).scene_id)} ${m.audio?'· '+pretty(line(rid).start_s):''}</span><br>${E(line(rid).text)}</div></div>`).join('')}`);
}
function go(r,sync=true){
  if(!r)return;
  if(modal.open)modal.close();selected=r;
  if(sync&&m.audio)sound.currentTime=r.start_s;
  if(tab!=='score'){tab='score';render();window.scrollTo(0,0)}else{draw();inspect();reveal()}
}
function chartMini(x){
  const pts=x.scenes.map(b=>[center(b,x,'words')*560,137-(b.rating[compareMode]+(compareMode==='valence'?3:0))*23]);
  const c=compareMode==='tension'?coral:compareMode==='arousal'?purple:teal;
  let d=curve(pts),p=pts.map(([x,y])=>dot(x,y,c,4)).join('');
  return svg([1,2,3,4,5].map(t=>path(`M0 ${137-t*23}H560`,'#e1e6f0',1)).join('')+path(d,c,2.8)+p+
    '<g fill="#596780" font-size="12"><text y="141">0%</text><text x="270" y="141">50%</text><text x="527" y="141">100%</text></g>',145,560);
}
function compare(){
  const y=models[other],fields=[['words','Слов'],['scenes','Сцен'],['opened','Петель'],['implicit','Скрытых завязок'],['peak','Пик открытых'],['returns','Возвратов'],['returns_per_100_words','Возвратов на 100 слов'],['gap_words','Слов в самом длинном промежутке'],['closed','Закрыто'],['open','Открытый финал'],['joins','Схождений'],['facts','Фактов и свидетельств']];
  const modes=[['tension','Ожидание'],['arousal','Волнение'],['valence','Тон']];
  $('body').innerHTML=`<section class="card compare"><div class="section"><div class="row"><h2>${E(v)} в сравнении с</h2><select aria-label="Сравнить с" id="other">${ids.filter(k=>k!==v).map(k=>`<option ${k===other?'selected':''}>${E(k)}</option>`).join('')}</select></div><div class="seg">${modes.map(([k,n])=>`<button class="${k===compareMode?'on':''}" data-mode="${k}">${n}</button>`).join('')}</div></div>
  <div class="duo">${[m,y].map((x,i)=>{const b=ratePeak(x,compareMode);return `<section><div class="section"><span class="badge">${E(i?other:v)}</span><span class="small">${word(x.summary.words)} · ${sceneN(x.scenes.length)}</span></div><div class="chart">${chartMini(x)}</div>
  <h3>${compareMode==='valence'?'Самая светлая сцена':'Максимум'} · ${E(b.rating.title)} ${tkn(b.rating.evidence,x)}</h3><p>${E(b.rating.reason)}</p>
  <div class="tiny">Финальная идея</div><p>${E(x.layers.emotion.final_idea)}</p><blockquote class="quote">${E(x.lines.at(-1).text)}</blockquote></section>`}).join('')}</div>
  <p class="small">По горизонтали — доля текста в словах. Точки соответствуют сценам. При равенстве указан последний максимум. Для ожидания и волнения шкала от 1 до 5, для тона от −2 до +2. В разных редакциях менялись и история, и подробность разметки. Число петель само по себе не говорит о качестве.</p></section>
  <div class="card overview tablebox"><table><thead><tr><th>Показатель</th><th>${E(v)}</th><th>${E(other)}</th><th>Разница</th></tr></thead><tbody>${fields.map(([k,n])=>`<tr><td>${n}</td><td>${m.summary[k]}</td><td>${y.summary[k]}</td><td>${signed(+(m.summary[k]-y.summary[k]).toFixed(2))}</td></tr>`).join('')}</tbody></table></div>`;
}
function review(){
  let ns=[...m.notes,...local()],end=m.ending;
  const events=[['Открыто','opened'],['Возвраты','returned'],['Ответы','closed'],['Осталось','after'],['Новых фактов','new_facts']];
  $('body').innerHTML=`<section class="card review"><div class="section"><h2>Динамика по сценам</h2>${txt('export','Скачать таблицу')}</div>
  <p class="small">«Осталось» — число открытых петель на выходе. Новые факты учтены один раз при первом упоминании. Подсветка наибольшего значения помогает выбрать место для проверки.</p>
  <div class="tablebox"><table><thead><tr><th>Сцена</th><th>Слов</th>${m.audio?'<th>Интервал</th><th>Слов/мин</th>':''}${events.map(([t])=>'<th>'+t+'</th>').join('')}<th>Линии</th><th>Переживание</th></tr></thead><tbody>
  ${m.scenes.map((b,i)=>`<tr><td><button class="link" data-scene="${i}">${pad(i+1)}　${E(b.rating.title)}</button></td><td>${b.words}</td>${m.audio?`<td>${pretty(b.start_s)} – ${pretty(b.next_s)}</td><td>${b.words_per_minute}</td>`:''}${events.map(([,k])=>{let n=b[k]?.length??b[k];return `<td class="num" style="${n&&n===Math.max(...m.scenes.map(z=>z[k]?.length??z[k]))?'color:#593cc2;font-weight:bold':''}">${n}</td>`}).join('')}<td>${E(b.lines.join(' · '))}</td><td>${E(b.rating.emotion)}</td></tr>`).join('')}</tbody></table></div>
  <h3>Схождение линий · ${m.summary.joins}</h3>${m.scenes.flatMap((b,i)=>b.joins.map(j=>`<details class="note"><summary>${pad(i+1)}　${E(j.lines.join(' + '))}</summary><p>${E(j.effect)}</p><p class="small">${E(b.next)}</p>${tkn(b.rating.evidence)}</details>`)).join('')}</section>
  <div class="duo"><article class="card"><h2>Что осталось в финале</h2><p>${E(m.layers.emotion.final_idea)}</p>${m.loops.filter(q=>q.status!=='closed').map(q=>`<p>${tkn(q.path.at(-1))} <b>${E(q.question)}</b><br>${E(q.result)}</p>`).join('')}
  ${end?`<h3>Работа последних реплик</h3>${end.lines.map(z=>`<p>${tkn(z.id)} ${E(z.job)}</p>`).join('')}<p class="small">${E(end.stop)}</p>`:''}
  <h3>История и факты</h3><p>${E(m.layers.logic.answer)}</p>${facts(m.facts.map(f=>f.id))}</article>
  <article class="card"><div class="section"><h2>Заметки · ${ns.length}</h2>${txt('note','+ К '+E(selected.id))}</div><p class="small">Наблюдения привязаны к реплике и редакции. Отзывы людей учитываются отдельно. ${ns.some(n=>n.kind==='listener')?'':'Отзывов слушателей пока нет.'}</p>
  ${ns.map(noteBlock).join('')}<button class="wide" data-action="export">Экспорт заметок</button>
  <h3>Подача</h3><p>${E(m.layers.delivery)}</p>
  <h3>Вопросы на стыке сцен</h3><p>Где и когда происходит действие? Кто сейчас главный? Что привело его сюда и чего он хочет? Какая деталь позволяет перейти к следующей сцене?</p>
  <p class="small">${E(m.author)}. Время указано лишь при наличии размеченной записи. Данных об удержании аудитории здесь нет.</p></article></div>`;
}
function download(k){
  let content,ext='json';
  if(k==='csv'){
    ext='csv';
    const safe=v=>{const s=String(v??'');return '"'+(typeof v==='string'&&/^[\s]*[=+@-]/.test(s)?"'":"")+s.replaceAll('"','""')+'"'};
    content='\ufeff'+[['Сцена','Название','Слов','Начало, с','До, с','Слов/мин','Ожидание','Волнение','Тон','Открыто','Возвраты','Закрыто','Осталось','Новые факты','Опорная реплика','Причина','Версия','Разметка'],...m.scenes.map(b=>[b.id,b.rating.title,b.words,b.start_s,b.next_s,b.words_per_minute,b.rating.tension,b.rating.arousal,b.rating.valence,b.opened,b.returned,b.closed,b.after,b.new_facts.length,b.rating.evidence,b.rating.reason,m.revision,m.annotation_id])].map(a=>a.map(safe).join(';')).join('\r\n');
  }else content=JSON.stringify(k==='notes'?local():{...m,notes:[...m.notes,...local()]},null,2);
  const obj=URL.createObjectURL(new Blob([content],{type:k==='csv'?'text/csv;charset=utf-8':'application/json'}));
  const a=document.createElement('a');a.href=obj;a.download=`story-${v}-${k==='csv'?'scenes':k}.${ext}`;a.click();setTimeout(()=>URL.revokeObjectURL(obj),5000);modal.close();
}
const actions={
  inspect:()=>$('inspector').scrollIntoView({block:'start'}),
  close:()=>modal.close(),gap:()=>showLoop(gapPeak(m).index),
  guide:()=>openDialog('Как управлять партитурой',`<p>Выберите номер сцены, чтобы увидеть её ключевую реплику. Нажмите в любой точке графика, чтобы перейти к соответствующим словам. Стрелки ← и → перемещают по репликам, клавиши ↑ и ↓ по сценам.</p><p>Нажмите на название петли или её маркер, чтобы прочитать завязку, возвраты и итог. Пунктир в линиях героев обозначает временное отсутствие, а в петлях — скрытую подготовку.</p><p>Ширина сцены зависит от числа слов. «По сценам» делает все участки одинаковыми. На записи можно двигаться по времени и слушать с выбранной реплики.</p>${txt('method','Как считаются метрики →')}`),
  method:()=>openDialog('Что измеряет лаборатория',`<h3>Какие вопросы остаются открытыми</h3><p>На каждой реплике прибавляем завязки и вычитаем ответы. Возвраты не меняют счёт. Открытый финал остаётся в счёте. Последняя отметка такой петли показывает, где история оставила выбор или неопределённость. Потерянное обещание отмечается отдельно.</p>
  <p>Сейчас учтено скрытых завязок — ${m.summary.implicit}. Это введённые мотивы. Слушатель ещё может не осознавать их как вопросы. Зелёная ступенька показывает состояние после событий реплики.</p>
  <h3>Эмоциональная динамика</h3><p><b>Ожидание</b> от 1 до 5. Насколько срочно в этой сцене нужен ответ? <b>Волнение</b> от 1 до 5. Насколько сильную внутреннюю реакцию предполагает сцена? <b>Тон</b> от −2 до +2. Тяжёлое переживание, смешанное или светлое.</p><p>Это разметка сцен, выполненная ИИ. Точки обозначают оценки, линии помогают читать их последовательность. Сильная печаль может совпадать с отсутствием ожидания. Реакцию людей нужно собирать отдельно.</p>
  <h3>Линии и факты</h3><p>Тёмный узел — отмеченное драматургом схождение. Присутствие героя в соседних сценах само по себе не создаёт узла. Факты считаются по уникальным идентификаторам. Откройте у реплики источники и оговорки.</p><p>Темп записи считается в словах за минуту с паузами, от начала сцены до следующей отметки. Словом при расчёте объёма считается группа знаков между пробелами, включая отдельное тире. Время между метками записи включает паузу. На графиках сценария секунд нет.</p>
  <h3>Основания метода</h3><p><a target="_blank" rel="noreferrer" href="https://pmc.ncbi.nlm.nih.gov/articles/PMC2367156/">Тон и активация</a> · <a target="_blank" rel="noreferrer" href="https://www.frontiersin.org/journals/psychology/articles/10.3389/fpsyg.2015.00079/full">Напряжение и ожидание</a> · <a target="_blank" rel="noreferrer" href="https://journals.sagepub.com/doi/10.1111/j.1467-9280.1995.tb00513.x">Переходы между событиями</a>.</p><p class="small">Шкалы, названия и подсчёт петель разработаны внутри проекта. Норматива «идеального» числа петель и прогноза удержания нет.</p>`),
  export:()=>openDialog('Экспорт · '+v,`<p class="small">Файлы сохранятся на вашем устройстве.</p><button class="block" data-dl="csv">Динамика сцен · CSV<small>Объём, оценки, открытия и закрытия, источники оценок</small></button><button class="block" data-dl="model">Полный разбор · JSON<small>Реплики, сцены, петли, факты и замечания для агентов</small></button><button class="block" data-dl="notes">Мои заметки · JSON<small>${local().length} · только добавленные здесь</small></button>`),
  note:()=>{sound.pause();openDialog('Заметка · '+selected.id,`<p>${E(selected.text)}</p><form id="memo"><label for="kind">Тип заметки</label><select id="kind"><option value="observation">Наблюдение</option><option value="check">Проверить</option><option value="proposal">Предложение правки</option><option value="listener">Отзыв живого слушателя</option></select>
    <label for="memoText">Что здесь произошло?</label><textarea required rows="4" maxlength="2500" id="memoText" placeholder="Запишите, на каком слове изменилось восприятие"></textarea><p class="small">Сохраняется в этом браузере. Чтобы передать заметку агенту, экспортируйте JSON.</p><button class="solid wide">Сохранить</button></form>`);
    $('memo').onsubmit=e=>{e.preventDefault();let t=$('memoText').value.trim();if(!t)return;
      const entries=local().concat({revision:m.revision,structure:m.structure,agent:'Редактор',line_id:selected.id,kind:$('kind').value,text:t});
      unsaved[noteKey()]=entries;let memory=false;
      try{localStorage.setItem(noteKey(),JSON.stringify(entries))}catch{memory=true}
      modal.close();if(tab==='score')inspect();else render();
      if(memory)openDialog('Заметка в памяти окна','<p>Хранилище браузера недоступно. Экспортируйте заметки до закрытия страницы.</p>'+txt('export','Экспорт'));
    }}
};
function chartAt(el,e){
  const rect=el.getBoundingClientRect(),f=Math.max(0,Math.min(1,(e.clientX-rect.left)/rect.width));
  return [atFraction(f),el.dataset.chart==='loops'?m.loops[Math.floor((e.clientY-rect.top)/30)]:null,f];
}
document.addEventListener('click',e=>{
  let b=e.target.closest('button'),el=e.target.closest('.plot');
  tip.hidden=true;
  if(b){
    const d=b.dataset;
    if(d.action){if(d.action!=='close')sound.pause();actions[d.action]();return}
    if(d.tab){sound.pause();tab=d.tab;render();return}
    if(d.mode){compareMode=d.mode;compare();return}
    if(d.axis){axis=d.axis;render();return}
    if(d.step){go(m.lines[selected.pos+Number(d.step)]);return}
    if(d.dl){download(d.dl);return}
    if(d.loop){showLoop(+d.loop);return}
    if(d.scene){go(evidence(m.scenes[+d.scene]));return}
    if(d.go){if(d.v!==v)change(d.v);go(line(d.go));if(innerWidth<981)$('mobileline')?.scrollIntoView({block:'nearest'});return}
  }else if(el){
    const [r,q,f]=chartAt(el,e);
    if(q){showLoop(q.index);return}
    go(r);
    if(m.audio&&axis==='time')sound.currentTime=f*m.audio.duration_s;
  }
});
document.addEventListener('change',e=>{
  if(e.target.id==='version'){change(e.target.value)}
  if(e.target.id==='only')document.querySelectorAll('.readerrow').forEach(z=>z.hidden=e.target.checked&&z.dataset.event==='0');
  if(e.target.id==='other'){other=e.target.value;compare()}
});
document.addEventListener('pointermove',e=>{
  let el=e.target.closest('.plot');
  if(!el||modal.open||e.pointerType==='touch'){tip.hidden=true;return}
  const [r,q]=chartAt(el,e),b=sc(m,r),a=b.rating;
  const first=q?E(q.question):E(b.rating.title);
  tip.innerHTML=`<strong>${first}</strong><br>${q?E(q.path.map((id,i)=>markerLabel(q,i)+' '+id).join(' · ')):`${E(b.id)} · ${E(r.id)} ${m.audio?'· '+pretty(r.start_s):''} · ${r.count} откр.<br>Ожидание ${a.tension}　Волнение ${a.arousal}　Тон ${signed(a.valence)}`}`;
  tip.hidden=false;
  tip.style.left=Math.max(6,Math.min(innerWidth-tip.offsetWidth-10,e.clientX+14))+'px';
  tip.style.top=(e.clientY+tip.offsetHeight+24<innerHeight?e.clientY+14:e.clientY-tip.offsetHeight-12)+'px';
});
document.addEventListener('keydown',e=>{
  if(modal.open||tab!=='score'||['SELECT','TEXTAREA','INPUT','AUDIO'].includes(e.target.tagName)||e.metaKey||e.ctrlKey||e.altKey)return;
  const n={ArrowLeft:-1,ArrowRight:1,ArrowUp:-1,ArrowDown:1}[e.key];if(!n)return;
  e.preventDefault();const i=m.scenes.indexOf(sc(m,selected));
  if(['ArrowRight','ArrowLeft'].includes(e.key))go(m.lines[selected.pos+n]);else if(m.scenes[i+n])go(evidence(m.scenes[i+n]));
});
window.addEventListener('scroll',()=>tip.hidden=true,{passive:true});
window.addEventListener('resize',()=>{if(tab==='score'){draw();reveal()}});
modal.addEventListener('close',()=>{if(focus){focus=0;if(tab==='score')draw()}});
sound.addEventListener('timeupdate',()=>{
  if(!m.audio||tab!=='score')return;
  currentTime=sound.currentTime;
  const r=m.lines.reduce((p,r)=>r.start_s<=currentTime?r:p,m.lines[0]);
  if(selected!==r)go(r,false);
  if(axis==='time')document.querySelectorAll('.playhead').forEach(el=>el.style.left=pct(currentTime/m.audio.duration_s));
});
$('help').insertAdjacentHTML('afterbegin',icon('help'));$('export').insertAdjacentHTML('afterbegin',icon('down'));
$('version').innerHTML=ids.map(id=>`<option value="${E(id)}">${/^v\d+(-\d+)?$/.test(id)?'Версия '+id.slice(1).replace(/^0+/,'').replace('-','.'):E(id)}${models[id].audio?' · Аудио':''}</option>`).join('');
change(v);

function reader(){
  const eventWords={opened:'Завязка',returned:'Возврат',closed:'Ответ',left_open:'Оставлено',lost:'Потеряно'};
  const html=m.scenes.map((s,i)=>`<section><div class="chapter"><b>${pad(i+1)}　${E(s.rating.title)}</b><small>${word(s.words)}　·　${E(s.rating.emotion)}　·　${s.before} → ${s.after}</small></div>
    ${s.rows.map(id=>{const r=line(id),list=Object.entries(eventWords).flatMap(([k,label])=>r[k].map(idx=>`<span class="tag ${k}">${label} ${pad(idx)}</span>`));
      return `<div class="readerrow" data-event="${list.length}">${tkn(r.id)}<div><p>${E(r.text)}</p><span class="small">${E(r.direction)}</span></div><div class="tokens">${list.join('')}</div><strong class="mono" title="Открыто после реплики">${r.count}</strong></div>`;
    }).join('')}</section>`).join('');
  $('body').innerHTML=`<div class="card read"><div class="toolbar"><h2>По репликам</h2><label class="row"><input type="checkbox" id="only">Только события петель</label></div>
    <div class="readerhint">Нажмите на номер реплики для перехода к графику. Справа — количество открытых петель после реплики.</div>${html}</div>`;
}
