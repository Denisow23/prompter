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
- enterprise-интерфейс АРМ оператора: боковое меню, верхняя панель статуса, карточка клиента, рабочая область звонка;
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
| `FFMPEG_LOG_LEVEL` | уровень логов ffmpeg (`info` для отладки, `error` для тихого режима) |
| `FFMPEG_RW_TIMEOUT_MS` | таймаут чтения RTMP для ffmpeg/ffprobe в миллисекундах |
| `AUDIO_SAMPLE_RATE` | sample rate PCM, отправляемого в T-one, по умолчанию 16000 |
| `AUDIO_CHUNK_MS` | размер аудио-чанка для отправки в T-one |
| `CORS_ORIGINS` | список разрешённых origins через запятую; для демо можно оставить `*` |
| `MAX_SESSIONS` | ограничение количества активных in-memory сессий |
| `MAX_TRANSCRIPT_ITEMS` | ограничение длины transcript в памяти на сессию |
| `DIAGNOSTICS_TIMEOUT_SEC` | timeout команд RTMP-диагностики |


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

В интерфейсе есть блок **Диагностика** с кнопкой **Проверить RTMP**: он вызывает `/api/diagnostics/rtmp`, запускает внутри backend `ffprobe` и короткое чтение аудио через `ffmpeg`, после чего показывает stderr/stdout прямо в UI. Это самый быстрый способ понять, видит ли backend активный поток `rtmp://nginx:1935/live/call`.

Если OBS подключился, но текста нет, в логах backend должны появляться строки `ffmpeg started`, `tone stt websocket connected`, `tone stt first audio chunk read from ffmpeg`, затем периодические `tone stt audio sent` и входящие `tone stt message`. Если есть только `ffmpeg started`, но нет `tone stt first audio chunk read from ffmpeg`, значит backend не получает аудио из RTMP. Если T-one присылает только события без текста, backend логирует `tone stt message without text` с payload; если по примеру интеграции T-one требует стартовое JSON-сообщение после connect, положите его в `.env` как `TONE_INIT_MESSAGE={...}`.

## Проверка

```bash
python -m pytest backend/tests
```

## Backlog

Приоритетный roadmap хранится в [`docs/BACKLOG.md`](docs/BACKLOG.md).

## Production notes

- Frontend использует явный API helper, toast-уведомления вместо `alert` и закрывает WebSocket при размонтировании.
- Backend ограничивает количество активных сессий и transcript items, коалесцирует LLM-запросы и останавливает STT-задачи при shutdown.
- Для публичного деплоя замените `CORS_ORIGINS=*` на домен фронтенда.
