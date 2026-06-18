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
rtmp://<ваш-сервер>:1935/live/call
```

5. В интерфейсе нажмите **Начать работу**. Суфлёр начнёт слушать RTMP-поток, строить транскрипт и выдавать оператору подсказки.

## Demo/mock режим без T-one и OBS

Для утреннего демо можно включить моковый STT:

```env
STT_PROVIDER=mock
```

После запуска нажмите **Начать работу**, затем отправляйте фразы из формы "Демо-фраза" в интерфейсе.

## База знаний

Положите `.txt`, `.md`, `.pdf`, `.docx` файлы в папку `knowledge/` и перезапустите backend или нажмите кнопку "Переиндексировать базу". Для скорости демо используется локальный TF-IDF поиск без внешних embedding API.

## Основные переменные окружения

| Переменная | Назначение |
| --- | --- |
| `STT_PROVIDER` | `tone` или `mock` |
| `TONE_WS_URL` | WebSocket URL T-one STT |
| `TONE_AUTH_TOKEN` | токен для T-one, если нужен |
| `RTMP_INPUT_URL` | вход ffmpeg, по умолчанию `rtmp://nginx:1935/live/call` |
| `OPENAI_BASE_URL` | base URL OpenAI-compatible API |
| `OPENAI_API_KEY` | API key |
| `OPENAI_MODEL` | модель подсказок |
| `PROMPTER_TARGET_LATENCY_MS` | целевая задержка генерации, по умолчанию 1500 |

## Проверка

```bash
python -m pytest backend/tests
```
