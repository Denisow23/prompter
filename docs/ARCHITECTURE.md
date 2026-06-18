# Архитектура суфлёра

## Поток данных

1. OBS отправляет эфир в RTMP endpoint `rtmp://host:1935/live/call`.
2. `nginx-rtmp` принимает поток.
3. Backend по кнопке "Начать работу" запускает сессию и `ffmpeg`, который читает RTMP, выделяет mono PCM 16 kHz audio и отправляет чанки в STT.
4. STT adapter отправляет аудио в T-one по WebSocket и нормализует ответы в события transcript.
5. Backend хранит контекст сессии в памяти, рассылает transcript во frontend по WebSocket и триггерит генерацию подсказки на финальных фразах.
6. Knowledge module быстро ищет релевантные куски файлов через TF-IDF.
7. LLM module обращается к OpenAI-compatible `/chat/completions` с изменяемым `OPENAI_BASE_URL`.
8. Frontend показывает диалог, сценарий звонка, intent/emotion/risk, live summary, следующий лучший вопрос, готовую фразу для оператора и источники базы знаний.

## Почему так для демо

- Минимум внешних зависимостей: PostgreSQL заменён in-memory состоянием, чтобы завтра быстро показать демо.
- База знаний локальная: TF-IDF не требует embedding API и обычно укладывается в целевые 1.5 секунды.
- STT заменяемый: `STT_PROVIDER=mock` позволяет показать интерфейс без OBS/T-one, `tone` включает реальный WebSocket.

## Что улучшить после демо

- Добавить PostgreSQL для истории звонков и аудита подсказок.
- Добавить speaker diarization, если T-one отдаёт роли или каналы.
- Сделать адаптер под точный протокол T-one из боевого SDK: handshake, формат init-message и поля partial/final.
- Добавить очередь и rate limiter для LLM, чтобы не генерировать подсказки чаще заданного интервала.

## Реализованные UX-фичи главы 1

- Выбор сценария звонка до старта сессии.
- Структурированный LLM-ответ: summary, next question, operator phrase, operator tip, intent, emotion, risk.
- Live summary и бейджи intent/emotion/risk в интерфейсе.
- Кнопка копирования готовой фразы оператора.
