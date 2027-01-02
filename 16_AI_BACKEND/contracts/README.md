# Справка о текущих HTTP-форматах incidents и AI

> Вне текущего этапа. Это описание существующего кода и примеры для тестов. Решение о будущем обмене открыто. Маршруты proposed и дополнительные сервисные права сейчас не вводим.

[Назад](../README.md) · [OpenAPI 3.1](investigations.openapi.yaml) · [Примеры тел запросов и ответов](http.examples.json) · [JSON Schema](wire.schema.json) · [Выгрузки и навыки](KNOWLEDGE.md)

В OpenAPI указаны поставщик операции и статус реализации. Две выгрузки RAG помечены proposed. Файл использует соседний wire.schema.json. Адрес подставляется отдельно для каждого поставщика.

Каждый ключ в файле примеров обозначает отдельное сообщение. Например, передавайте объект из поля `Start` без внешнего ключа. В схеме ему соответствует `#/$defs/Start`. Примеры независимы, это не журнал одной попытки. Внутренние запросы используют JSON и `Authorization: Bearer <service JWT>`.

## 1. Как запустить расследование

Пользователь вызывает `POST /api/v1/incidents/{incident_id}/investigations` в incidents. Этот сервис проверяет права, создаёт попытку и сохраняет `snapshot.start_request`. Фоновый DispatchWorker обращается к AI. База путей ниже — `/internal/v1/investigations`.

| Метод и суффикс | Тело | Успех | Scope для audience ai-backend |
|---|---|---|---|
| POST без суффикса | Start | 202 Accepted | ai.investigations.start |
| POST /with-skill | StartWithSkill | 202 Accepted | ai.investigations.start |
| GET /{id} | — | 200 Status | ai.investigations.readback |
| POST /{id}/cancel | — | 202 Cancel | ai.investigations.cancel |
| GET /{id}/result | — | 200 Result | ai.investigations.readback |

Оба Start требуют `Idempotency-Key` длиной 1–200 символов. HttpAiClient передаёт UUID попытки. В Start и Cancel ответ содержит `investigation_id`, в Status — `id`. Статус принятия означает pending или running. Для повторного Start фактический финал всегда читать через GET. Время в UTC. В окне incidents по умолчанию от −30 до +5 минут относительно detected_at. Бюджет ограничен 20 шагами, 40 вызовами и 1200 секундами. Одна активная попытка на текущий реестр AI.

| Ситуация | Поведение клиента |
|---|---|
| Ответ потерян или получен 5xx | Сначала GET по старому UUID. При 404 после неопределённого Start повторить сохранённое тело с тем же ключом. Не создавать новую попытку |
| 429 | Отложить отправку по Retry-After, сейчас 5 секунд. Не занимать поток ожидания |
| 409 на Start | Конфликт UUID, ключа или содержимого, включая версию навыка. Сравнить сохранённую попытку, не подменять тело |
| 409 на GET result | Результат ещё не записан. Проверить позже. 404 означает неизвестный UUID |
| 401 / 403 / 422 | Проверить токен, права или тело. Различать постоянные ошибки и временную недоступность |
| Cancel принят | Отмена кооперативная. Смотреть cancel_requested и финал. При гонке возможен уже завершённый результат |
| Пользователь выбрал Retry | Новые investigation_id и ключ, attempt увеличен, parent_investigation_id указывает на предыдущую попытку |

В отличие от старого описания `/internal/v1/health`, у текущего AI есть `GET /health` и `GET /ready`. Второй проверяет хранилище и таблицы. Доступность модели, MCP и работа воркера проверяются отдельным запуском.

## 2. Как принять прогресс и результат

AI → incidents, audience `main-ai-sink`. Права по одному на операцию.

| Метод и путь | Тело → ответ | Scope |
|---|---|---|
| POST /internal/v1/ai/events | Event → 202 Ack | incidents.ai.events |
| POST /internal/v1/ai/results | Result → 202 Ack | incidents.ai.results |
| GET /internal/v1/ai/incidents/{incident_id}/context | incident, services, deployments, window | incidents.ai.context |

Контекст уже доступен в incidents. Это отдельное чтение для интеграции, AI не вызывает его автоматически при Start. Ссылка на расследование в MCP должна проверяться отдельно.

- Для Event есть 13 типов. Схема выбирает структуру data по type. Номер sequence начинается с 1 внутри попытки. Дедупликация по event_id, контроль уникальности пары (investigation_id, sequence). Сохранять до подтверждения. Не считать каждый tool.completed новой причиной.
- AI ставит в outbox терминальное событие, затем Result. При completed и inconclusive поле data.result_event_id ссылается на event_id результата. У Result нет sequence. После сбоя GET result может опередить событие. Обе доставки должны вести в один обработчик.
- AI подтверждает доставку при HTTP 202 и хотя бы одном истинном поле accepted или deduplicated. Пример дубля — `{"accepted":false,"deduplicated":true}`. Сеть, 408, 429 и 5xx вызывают повтор. Остальные ответы требуют разбора.
- Завершать расследование по сохранённому Result. Для completed и inconclusive обязателен report с совпадающим outcome. Для completed нужны непустая причина и Evidence. Проверять уникальность ID и все ссылки hypotheses ↔ evidence, timeline и report внутри попытки. Для failed, canceled и timed_out допустимы частичные данные и report=null. Оставлять ключ report в JSON.
- incidents переводит инцидент в awaiting_review для completed и inconclusive, иначе в open. realtime доставляет публичные события. После переподключения история берётся из incidents.

## 3. Служебные токены

`POST /internal/v1/oauth/token` на auth, HTTP Basic с клиентом и его секретом, форма grant_type=client_credentials, audience, scope. Для вызова AI клиент incidents. Обратно клиент ai-backend. Проверка AI по JWKS `/.well-known/jwks.json`, RS256, iss=auth, token_use=service, sub=incidents, aud=ai-backend, обязательны iat, exp, jti. Пользовательский sid запрещён. Матрица этих прав уже есть в auth. Вариант с будущими HTTP-выгрузками потребовал бы дополнительных разрешений.

## 4. Как проверить изменение

Из директории contracts с Python и установленным jsonschema 4.x выполнить `python check.py`. Проверка охватывает структуру сообщений и отрицательные примеры. Для интеграционного теста использовать DTO обеих сторон и [сценарии приёмки](../ACCEPTANCE.md). JSON Schema сама не проверяет совпадение ID между сообщениями, границы окна, права на сервис или достоверность RCA.
