# Backlog суфлёра

## P0 — должно работать на демо

1. **RTMP/STT диагностика в UI** — оператор демо должен видеть, доступен ли backend, какой RTMP URL читает ffmpeg, что вернул ffprobe и может ли backend прочитать аудио.
2. **Управление сессией** — старт и стоп STT-задачи из интерфейса, чтобы не копить зависшие ffmpeg-процессы при отладке.
3. **Подробный ffmpeg pipeline** — `-nostdin`, `-rw_timeout`, low-latency flags, логирование полной команды и stderr.
4. **Устойчивость к разным форматам T-one** — поддерживать несколько возможных JSON-полей текста: `text`, `transcript`, `utterance`, `result.text`, `alternatives[].text`.

## P1 — качество подсказок

1. Структурированные подсказки: summary, next question, operator phrase, operator tip, intent, emotion, risk.
2. Live summary и бейджи состояния звонка.
3. База знаний с быстрым локальным поиском и источниками.
4. Сценарии звонка.

## P2 — production hardening

1. PostgreSQL для истории звонков.
2. Авторизация операторов и роли супервайзера.
3. Запись аудио и привязка к транскрипту.
4. Очередь LLM-запросов с отменой устаревших генераций.
5. Диаризация клиент/оператор.

## P3 — wow-фичи

1. Экран супервайзера по активным звонкам.
2. Quality score после звонка.
3. Автоматический follow-up для CRM.
4. Аналитика intents, рисков и latency.

## Выполнено в текущей итерации

- Добавлена RTMP диагностика backend API `/api/diagnostics/rtmp`.
- Добавлен health endpoint `/api/health` и список сессий `/api/sessions`.
- Добавлен stop endpoint для сессий.
- Добавлена панель диагностики во frontend.
- Улучшена ffmpeg-команда для low-latency чтения RTMP и детального stderr.
- Расширен парсер T-one сообщений.
