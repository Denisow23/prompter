import React, {useState} from 'react';
import {createRoot} from 'react-dom/client';
import {Radio, Brain, Database, Send} from 'lucide-react';
import './style.css';

function App(){
  const [session,setSession]=useState(null); const [items,setItems]=useState([]); const [tips,setTips]=useState([]); const [phrase,setPhrase]=useState('');
  async function start(){
    const s=await fetch('/api/sessions',{method:'POST'}).then(r=>r.json()); setSession(s);
    const ws=new WebSocket(`${location.protocol==='https:'?'wss':'ws'}://${location.host}/ws/${s.session_id}`);
    ws.onmessage=e=>{const msg=JSON.parse(e.data); if(msg.type==='transcript') setItems(v=>[...v,msg.item]); if(msg.type==='suggestion') setTips(v=>[msg,...v].slice(0,8)); if(msg.type==='state') setItems(msg.transcript||[])};
  }
  async function sendPhrase(){ if(!phrase.trim()||!session) return; await fetch(`/api/sessions/${session.session_id}/demo-phrase`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:phrase})}); setPhrase(''); }
  async function reloadKb(){ const r=await fetch('/api/knowledge/reload',{method:'POST'}).then(r=>r.json()); alert(`База переиндексирована: ${r.chunks} чанков`); }
  return <main>
    <header><div><h1>Realtime Operator Prompter</h1><p>RTMP/OBS → T-one WS STT → OpenAI-compatible LLM → подсказки оператору</p></div><button onClick={start} disabled={!!session}><Radio size={18}/> {session?'Слушаем':'Начать работу'}</button></header>
    <section className="grid">
      <div className="card"><h2>Диалог</h2><div className="feed">{items.map((x,i)=><p key={i}><b>{x.speaker}:</b> {x.text}</p>)}{!items.length&&<em>После старта здесь появится realtime расшифровка.</em>}</div><div className="demo"><input value={phrase} onChange={e=>setPhrase(e.target.value)} placeholder="Демо-фраза без OBS/T-one" onKeyDown={e=>e.key==='Enter'&&sendPhrase()}/><button onClick={sendPhrase}><Send size={16}/>Отправить</button></div></div>
      <div className="card accent"><h2><Brain size={20}/> Подсказки LLM</h2>{tips.map((t,i)=><article key={i}><pre>{t.text}</pre>{t.knowledge?.length>0&&<small>Источники: {t.knowledge.map(k=>k.source).join(', ')}</small>}</article>)}{!tips.length&&<em>LLM будет давать короткие гипотезы и следующие шаги.</em>}</div>
      <div className="card"><h2><Database size={20}/> База знаний</h2><p>Файлы из папки <code>knowledge/</code> используются как быстрый локальный контекст.</p><button onClick={reloadKb}>Переиндексировать базу</button></div>
    </section>
  </main>
}
createRoot(document.getElementById('root')).render(<App/>);
