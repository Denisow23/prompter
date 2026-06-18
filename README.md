# Realtime Operator Prompter

Демо-суфлёр для оператора: принимает аудио из OBS/RTMP, отправляет поток в T-one STT по WebSocket, показывает расшифровку в браузере и генерирует быстрые подсказки через OpenAI-compatible LLM с учётом базы знаний.

## Быстрый запуск на VPS

1. Скопируйте `.env.example` в `.env` и заполните ключи:

```bash
cp .env.example .env
nano .env
```

2. Запустите сервисы:

```bash
docker compose up --build -d
```

3. Откройте интерфейс: `http://<ваш-сервер>:8080`.

4. В OBS настройте стрим на RTMP nginx:

```text
Сервис: Custom / Пользовательский
Сервер: rtmp://<ваш-сервер>:1935/live
Ключ потока: call
```

Если внешний RTMP-порт на VPS должен быть `2000`, задайте в `.env` `RTMP_HOST_PORT=2000`, перезапустите compose и в OBS укажите:

```text
Сервер: rtmp://<ваш-сервер>:2000/live
Ключ потока: call
```

`RTMP_INPUT_URL` для backend внутри Docker при этом оставьте `rtmp://nginx:1935/live/call`: наружный порт меняется, а внутренний порт контейнера nginx остаётся `1935`.

5. В интерфейсе нажмите **Начать работу**. Суфлёр начнёт слушать RTMP-поток, строить транскрипт и выдавать оператору подсказки.

## Demo/mock режим без T-one и OBS

Для утреннего демо можно включить моковый STT:

```env
STT_PROVIDER=mock
```

После запуска выберите сценарий звонка, нажмите **Начать работу**, затем отправляйте фразы из формы "Демо-фраза" в интерфейсе.

## Что показывает интерфейс

- выбор сценария звонка: техподдержка, продажа, жалоба/возврат, удержание, квалификация лида или онбординг;
- realtime transcript звонка;
- intent, эмоцию и уровень риска;
- live summary разговора;
- следующий лучший вопрос оператору;
- готовую фразу с кнопкой копирования;
- источники из базы знаний, которые использовала LLM.

## База знаний

Положите `.txt`, `.md`, `.pdf`, `.docx` файлы в папку `knowledge/` и перезапустите backend или нажмите кнопку "Переиндексировать базу". Для скорости демо используется локальный TF-IDF поиск без внешних embedding API.

## Основные переменные окружения

| Переменная | Назначение |
| --- | --- |
| `STT_PROVIDER` | `tone` или `mock` |
| `TONE_WS_URL` | WebSocket URL T-one STT |
| `TONE_AUTH_TOKEN` | токен для T-one, если нужен |
| `TONE_INIT_MESSAGE` | JSON-сообщение инициализации, которое надо отправить в T-one сразу после WebSocket connect, если это требуется примером интеграции |
| `RTMP_HOST_PORT` | внешний RTMP-порт VPS для OBS, по умолчанию `1935`; можно поставить `2000` |
| `RTMP_INPUT_URL` | внутренний вход ffmpeg в Docker, по умолчанию `rtmp://nginx:1935/live/call` |
| `OPENAI_BASE_URL` | base URL OpenAI-compatible API |
| `OPENAI_API_KEY` | API key |
| `OPENAI_MODEL` | модель подсказок |
| `PROMPTER_TARGET_LATENCY_MS` | целевая задержка генерации, по умолчанию 1500 |


## Отладка и логи

Backend пишет подробные логи по старту сессии, WebSocket UI, чтению RTMP через ffmpeg, подключению к T-one, отправке аудио-чанков, входящим STT-сообщениям, поиску по базе знаний и запросам к LLM.

Смотреть все логи backend:

```bash
docker compose logs -f backend
```

Смотреть RTMP/nginx логи:

```bash
docker compose logs -f nginx
```

Для максимально подробной отладки поставьте в `.env`:

```env
LOG_LEVEL=DEBUG
```

После изменения `.env` перезапустите сервисы:

```bash
docker compose down
docker compose up --build -d
```

Если OBS подключился, но текста нет, в логах backend должны появляться строки `ffmpeg started`, `tone stt websocket connected`, `tone stt first audio chunk read from ffmpeg`, затем периодические `tone stt audio sent` и входящие `tone stt message`. Если есть только `ffmpeg started`, но нет `tone stt first audio chunk read from ffmpeg`, значит backend не получает аудио из RTMP. Если T-one присылает только события без текста, backend логирует `tone stt message without text` с payload; если по примеру интеграции T-one требует стартовое JSON-сообщение после connect, положите его в `.env` как `TONE_INIT_MESSAGE={...}`.

## Проверка

```bash
python -m pytest backend/tests
```
