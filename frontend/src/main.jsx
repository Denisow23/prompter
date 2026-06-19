import React, {useEffect, useMemo, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';

const DEFAULT_SCENARIOS = [
  {id: 'support', title: 'Техподдержка', focus: 'диагностика и следующий шаг'},
  {id: 'sales', title: 'Продажа', focus: 'потребность, ценность, возражения'},
  {id: 'complaint', title: 'Жалоба/возврат', focus: 'эмпатия, детали, компенсация'},
  {id: 'retention', title: 'Удержание', focus: 'риск ухода и альтернатива'},
  {id: 'lead', title: 'Квалификация лида', focus: 'бюджет, сроки, полномочия'},
  {id: 'onboarding', title: 'Онбординг', focus: 'пошаговое сопровождение'},
];

const NAV_ITEMS = ['Рабочее место', 'Активные звонки', 'База знаний', 'Отчёты', 'Настройки'];
const INITIAL_LIVE_STATE = {summary: 'Звонок ещё не начался.', intent: 'ожидание', emotion: 'нейтрально', risk: 'низкий'};

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {'Content-Type': 'application/json', ...(options.headers || {})},
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.detail || `HTTP ${response.status}`);
  }
  return payload;
}

function App() {
  const [session, setSession] = useState(null);
  const [items, setItems] = useState([]);
  const [tips, setTips] = useState([]);
  const [phrase, setPhrase] = useState('');
  const [scenario, setScenario] = useState('support');
  const [scenarios, setScenarios] = useState(DEFAULT_SCENARIOS);
  const [live, setLive] = useState(INITIAL_LIVE_STATE);
  const [copied, setCopied] = useState(false);
  const [health, setHealth] = useState(null);
  const [diagnostics, setDiagnostics] = useState(null);
  const [busyDiag, setBusyDiag] = useState(false);
  const [notice, setNotice] = useState(null);
  const wsRef = useRef(null);

  useEffect(() => {
    loadInitialState();
    return () => wsRef.current?.close();
  }, []);

  const latest = tips[0]?.suggestion;
  const activeScenario = useMemo(
    () => scenarios.find((item) => item.id === scenario) || scenarios[0],
    [scenario, scenarios],
  );
  const callStatus = session ? 'В работе' : 'Ожидание';
  const riskClass = (live.risk || 'низкий').toLowerCase();

  async function loadInitialState() {
    try {
      const [scenarioPayload] = await Promise.all([refreshScenarios(), refreshHealth()]);
      if (scenarioPayload?.scenarios?.length) {
        setScenarios(scenarioPayload.scenarios);
      }
    } catch (error) {
      showNotice(`Не удалось загрузить начальное состояние: ${error.message}`, 'error');
    }
  }

  async function refreshScenarios() {
    return api('/api/scenarios');
  }

  async function refreshHealth() {
    const payload = await api('/api/health');
    setHealth(payload);
    return payload;
  }

  function showNotice(message, type = 'info') {
    setNotice({message, type});
    window.setTimeout(() => setNotice(null), 3500);
  }

  function applySocketMessage(msg) {
    if (msg.type === 'transcript') {
      setItems((value) => [...value, msg.item]);
      return;
    }
    if (msg.type === 'suggestion') {
      setTips((value) => [msg, ...value].slice(0, 8));
      setLive({
        summary: msg.suggestion.summary,
        intent: msg.suggestion.intent,
        emotion: msg.suggestion.emotion,
        risk: msg.suggestion.risk,
      });
      return;
    }
    if (msg.type === 'state') {
      setItems(msg.transcript || []);
      setLive({summary: msg.summary, intent: msg.intent, emotion: msg.emotion, risk: msg.risk});
      return;
    }
    if (msg.type === 'session_stopped') {
      showNotice('Сессия остановлена', 'info');
    }
  }

  async function start() {
    try {
      const payload = await api('/api/sessions', {method: 'POST', body: JSON.stringify({scenario})});
      setSession(payload);
      await refreshHealth();
      wsRef.current?.close();
      const ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/${payload.session_id}`);
      wsRef.current = ws;
      ws.onmessage = (event) => applySocketMessage(JSON.parse(event.data));
      ws.onerror = () => showNotice('Ошибка WebSocket соединения', 'error');
      ws.onclose = () => refreshHealth().catch(() => null);
    } catch (error) {
      showNotice(`Не удалось начать работу: ${error.message}`, 'error');
    }
  }

  async function stop() {
    if (!session) return;
    try {
      await api(`/api/sessions/${session.session_id}/stop`, {method: 'POST'});
      wsRef.current?.close();
      setSession(null);
      await refreshHealth();
    } catch (error) {
      showNotice(`Не удалось остановить сессию: ${error.message}`, 'error');
    }
  }

  async function sendPhrase() {
    if (!phrase.trim() || !session) return;
    try {
      await api(`/api/sessions/${session.session_id}/demo-phrase`, {
        method: 'POST',
        body: JSON.stringify({text: phrase}),
      });
      setPhrase('');
    } catch (error) {
      showNotice(`Не удалось отправить фразу: ${error.message}`, 'error');
    }
  }

  async function reloadKb() {
    try {
      const payload = await api('/api/knowledge/reload', {method: 'POST'});
      showNotice(`База знаний переиндексирована: ${payload.chunks} чанков`, 'success');
    } catch (error) {
      showNotice(`Не удалось переиндексировать базу: ${error.message}`, 'error');
    }
  }

  async function copyPhrase(text) {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1200);
  }

  async function runDiagnostics() {
    setBusyDiag(true);
    try {
      const payload = await api('/api/diagnostics/rtmp');
      setDiagnostics(payload);
      await refreshHealth();
    } catch (error) {
      showNotice(`Диагностика не выполнена: ${error.message}`, 'error');
    } finally {
      setBusyDiag(false);
    }
  }

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark">AP</div><div><strong>Agent Prompter</strong><span>Operator ARM</span></div></div>
      <nav>{NAV_ITEMS.map((item, index) => <button key={item} className={index === 0 ? 'nav-active' : ''}>{item}</button>)}</nav>
      <div className="sidebar-card"><span>Смена</span><b>Демо-контур</b><small>VPS / RTMP / T-one</small></div>
    </aside>

    <main className="workspace">
      {notice && <div className={`notice ${notice.type}`}>{notice.message}</div>}
      <header className="topbar">
        <div><span className="eyebrow">АРМ оператора</span><h1>Сопровождение звонка</h1></div>
        <div className="topbar-actions">
          <span className={`status-pill ${session ? 'online' : 'idle'}`}>{callStatus}</span>
          <button className="primary" onClick={start} disabled={!!session}>Начать работу</button>
          {session && <button className="danger" onClick={stop}>Остановить</button>}
        </div>
      </header>

      <section className="control-strip">
        <label><span>Сценарий</span><select value={scenario} onChange={(event) => setScenario(event.target.value)} disabled={!!session}>{scenarios.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}</select></label>
        <div><span>Фокус LLM</span><b>{activeScenario?.focus}</b></div>
        <div><span>RTMP вход</span><code>{health?.rtmp_input_url || 'rtmp://nginx:1935/live/call'}</code></div>
        <div><span>Backend</span><b className={health?.ok ? 'ok' : 'warn'}>{health?.ok ? 'online' : 'нет связи'}</b></div>
      </section>

      <section className="metrics-row">
        <Metric title="Intent" value={live.intent} />
        <Metric title="Эмоция" value={live.emotion} />
        <Metric title="Риск" value={live.risk} tone={riskClass} />
        <Metric title="Реплик" value={items.length} />
      </section>

      <section className="operator-grid">
        <section className="panel customer-panel">
          <PanelTitle title="Карточка клиента" subtitle="Контекст звонка и CRM-заглушка" />
          <div className="customer-card">
            <div className="avatar">К</div>
            <div><b>Клиент демо-звонка</b><span>ID: AUTO-{session?.session_id?.slice(0, 8) || 'WAITING'}</span></div>
          </div>
          <dl className="facts">
            <div><dt>Канал</dt><dd>OBS / RTMP</dd></div>
            <div><dt>Сегмент</dt><dd>B2C / демо</dd></div>
            <div><dt>SLA</dt><dd>Подсказка ≤ 1.5 сек</dd></div>
          </dl>
          <div className="summary-box"><span>Live summary</span><p>{live.summary}</p></div>
          <button className="secondary full" onClick={reloadKb}>Переиндексировать базу знаний</button>
        </section>

        <section className="panel transcript-panel">
          <PanelTitle title="Диалог" subtitle="Realtime transcript" />
          <div className="feed enterprise-feed">
            {items.map((item, index) => <div className="message" key={`${item.ts}-${index}`}><span>{item.speaker}</span><p>{item.text}</p></div>)}
            {!items.length && <div className="empty-state">После старта здесь появится расшифровка разговора.</div>}
          </div>
          <div className="demo-input"><input value={phrase} onChange={(event) => setPhrase(event.target.value)} placeholder="Демо-фраза без OBS/T-one" onKeyDown={(event) => event.key === 'Enter' && sendPhrase()}/><button className="secondary" onClick={sendPhrase}>Отправить</button></div>
        </section>

        <section className="panel assist-panel">
          <PanelTitle title="AI-подсказка оператору" subtitle="Следующее лучшее действие" />
          {latest ? <div className="recommendation">
            <span className="tag">Next best question</span><h3>{latest.next_question}</h3>
            <span className="tag">Готовая фраза</span><p>{latest.operator_phrase}</p>
            <button className="primary" onClick={() => copyPhrase(latest.operator_phrase)}>{copied ? 'Скопировано' : 'Скопировать фразу'}</button>
          </div> : <div className="empty-state">AI-подсказки появятся после первой финальной фразы.</div>}
          <div className="tips-list">
            {tips.map((tip, index) => <article key={`${tip.ts}-${index}`}><b>Совет #{tips.length - index}</b><pre>{tip.suggestion.operator_tip}</pre><small>Summary: {tip.suggestion.summary}</small>{tip.knowledge?.length > 0 && <small>Источники: {tip.knowledge.map((item) => item.source).join(', ')}</small>}</article>)}
          </div>
        </section>
      </section>

      <section className="panel diagnostics-panel">
        <div><PanelTitle title="Техническая диагностика" subtitle="Для инженера на демо" /></div>
        <button className="secondary" onClick={runDiagnostics} disabled={busyDiag}>{busyDiag ? 'Проверяю RTMP' : 'Проверить RTMP'}</button>
        {diagnostics && <div className="diag-grid"><pre>{diagnostics.ffprobe?.stderr || diagnostics.ffprobe?.stdout || diagnostics.error}</pre><pre>{diagnostics.audio_read?.stderr || diagnostics.audio_read?.stdout}</pre></div>}
      </section>
    </main>
  </div>;
}

function Metric({title, value, tone = ''}) {
  return <div className={`metric ${tone}`}><span>{title}</span><b>{value}</b></div>;
}

function PanelTitle({title, subtitle}) {
  return <div className="panel-title"><div><h2>{title}</h2><span>{subtitle}</span></div></div>;
}

createRoot(document.getElementById('root')).render(<App />);
