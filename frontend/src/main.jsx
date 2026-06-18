import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {Radio, Brain, Database, Send, Copy, ClipboardList, Activity} from 'lucide-react';
import './style.css';

const fallbackScenarios=[
  {id:'support',title:'Техподдержка',focus:'диагностика и следующий шаг'},
  {id:'sales',title:'Продажа',focus:'потребность, ценность, возражения'},
  {id:'complaint',title:'Жалоба/возврат',focus:'эмпатия, детали, компенсация'},
  {id:'retention',title:'Удержание',focus:'риск ухода и альтернатива'},
  {id:'lead',title:'Квалификация лида',focus:'бюджет, сроки, полномочия'},
  {id:'onboarding',title:'Онбординг',focus:'пошаговое сопровождение'},
];

function App(){
  const [session,setSession]=useState(null); const [items,setItems]=useState([]); const [tips,setTips]=useState([]); const [phrase,setPhrase]=useState('');
  const [scenario,setScenario]=useState('support'); const [scenarios,setScenarios]=useState(fallbackScenarios);
  const [live,setLive]=useState({summary:'Звонок ещё не начался.',intent:'ожидание',emotion:'нейтрально',risk:'низкий'}); const [copied,setCopied]=useState(false);
  useEffect(()=>{fetch('/api/scenarios').then(r=>r.json()).then(d=>setScenarios(d.scenarios||fallbackScenarios)).catch(()=>{})},[]);
  async function start(){
    const s=await fetch('/api/sessions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({scenario})}).then(r=>r.json()); setSession(s);
    const ws=new WebSocket(`${location.protocol==='https:'?'wss':'ws'}://${location.host}/ws/${s.session_id}`);
    ws.onmessage=e=>{const msg=JSON.parse(e.data); if(msg.type==='transcript') setItems(v=>[...v,msg.item]); if(msg.type==='suggestion'){setTips(v=>[msg,...v].slice(0,8)); setLive({summary:msg.suggestion.summary,intent:msg.suggestion.intent,emotion:msg.suggestion.emotion,risk:msg.suggestion.risk});} if(msg.type==='state'){setItems(msg.transcript||[]); setLive({summary:msg.summary,intent:msg.intent,emotion:msg.emotion,risk:msg.risk});}};
  }
  async function sendPhrase(){ if(!phrase.trim()||!session) return; await fetch(`/api/sessions/${session.session_id}/demo-phrase`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:phrase})}); setPhrase(''); }
  async function reloadKb(){ const r=await fetch('/api/knowledge/reload',{method:'POST'}).then(r=>r.json()); alert(`База переиндексирована: ${r.chunks} чанков`); }
  async function copyPhrase(text){ await navigator.clipboard.writeText(text); setCopied(true); setTimeout(()=>setCopied(false),1200); }
  const latest=tips[0]?.suggestion;
  return <main>
    <header><div><h1>Realtime Operator Prompter</h1><p>RTMP/OBS → T-one WS STT → OpenAI-compatible LLM → подсказки оператору</p></div><button onClick={start} disabled={!!session}><Radio size={18}/> {session?'Слушаем':'Начать работу'}</button></header>
    <section className="toolbar"><label>Сценарий звонка<select value={scenario} onChange={e=>setScenario(e.target.value)} disabled={!!session}>{scenarios.map(s=><option key={s.id} value={s.id}>{s.title}</option>)}</select></label><span>{scenarios.find(s=>s.id===scenario)?.focus}</span></section>
    <section className="kpis"><div><Activity size={18}/><b>Intent</b><span>{live.intent}</span></div><div><b>Эмоция</b><span>{live.emotion}</span></div><div><b>Риск</b><span className={`risk ${live.risk}`}>{live.risk}</span></div></section>
    <section className="grid">
      <div className="card"><h2>Диалог</h2><div className="feed">{items.map((x,i)=><p key={i}><b>{x.speaker}:</b> {x.text}</p>)}{!items.length&&<em>После старта здесь появится realtime расшифровка.</em>}</div><div className="demo"><input value={phrase} onChange={e=>setPhrase(e.target.value)} placeholder="Демо-фраза без OBS/T-one" onKeyDown={e=>e.key==='Enter'&&sendPhrase()}/><button onClick={sendPhrase}><Send size={16}/>Отправить</button></div></div>
      <div className="card accent"><h2><Brain size={20}/> Подсказки LLM</h2>{latest&&<div className="next"><h3>Что спросить дальше</h3><p>{latest.next_question}</p><h3>Готовая фраза</h3><p>{latest.operator_phrase}</p><button onClick={()=>copyPhrase(latest.operator_phrase)}><Copy size={16}/>{copied?'Скопировано':'Скопировать фразу'}</button></div>}{tips.map((t,i)=><article key={i}><b>Совет оператору</b><pre>{t.suggestion.operator_tip}</pre><small>Summary: {t.suggestion.summary}</small>{t.knowledge?.length>0&&<small>Источники: {t.knowledge.map(k=>k.source).join(', ')}</small>}</article>)}{!tips.length&&<em>LLM будет давать короткие гипотезы и следующие шаги.</em>}</div>
      <div className="card"><h2><ClipboardList size={20}/> Live summary</h2><p>{live.summary}</p><h2><Database size={20}/> База знаний</h2><p>Файлы из папки <code>knowledge/</code> используются как быстрый локальный контекст.</p><button onClick={reloadKb}>Переиндексировать базу</button></div>
    </section>
  </main>
}
createRoot(document.getElementById('root')).render(<App/>);
