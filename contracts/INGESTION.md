# Ingestion (alerts/deployments) — Main Backend

## Входные маршруты

- `POST /api/v1/ingest/alerts` — нормализованный alert, схема `schemas/alert-ingest.schema.json`.
- `POST /api/v1/ingest/alertmanager` — webhook Alertmanager, `schemas/alertmanager-webhook.schema.json`.
- `POST /api/v1/ingest/deployments` — факт deployment, `schemas/deployment-ingest.schema.json`.

Достоверный `project_id`, `environment_id`, `service_ids` **не** берутся напрямую из недоверенного body. Они определяются по server-side привязке ingest key/route/labels, с allowlist. Endpoint закрыт ingest identity (ключ/HMAC proxy), не браузерным Bearer; запрещено логировать ключи. Если применяется HMAC — подпись должна включать timestamp и body hash, ограниченное окно времени, replay detection; нельзя проверять подпись после парсинга и пересериализации JSON.

Каждый новый `X-Ingest-Key` привязан к одному окружению. Для Alertmanager
окружение берётся из ключа; для алертов и выкаток AIIP окружение в теле
должно совпасть с окружением ключа. Старый ключ без привязки остаётся
в списке, но для приёма нужно выпустить новый с выбранным окружением.

## Ingest/dedup

- Факт имеет `source` + `source_event_id`; unique по (ingest identity, source, source_event_id), одинаковый replay отдаёт тот же результат.
- Нормализация severity, RFC3339 timestamps и mapping service. Отсутствующая/чужая привязка → reject/controlled quarantine.
- Alertmanager grouping fingerprint не означает всегда один Incident: группировка в рамках проекта/среды/сервисов + policy time window; повторный webhook не должен создавать второй инцидент.
- `firing` и `resolved` из Alertmanager не закрывают Incident автоматически: human resolution workflow независим от alert source status.
- Deployment запись доступна AI только через read-only MCP/контекст, а не как неподтверждённое утверждение модели.

## Ответы и ошибки

- Приём асинхронный. `202` с `receipt_id` (`IngestAck`) или `receipt_ids` (`AlertmanagerAck`, по одной на алерт пачки) отдаётся после подтверждения брокера (publisher confirm), а не после создания инцидента. Без подтверждения `202` нет.
- Alertmanager: публикации внутри группы идут параллельно. Квитанции возвращаются в порядке входа. При `429` или `503` брокер мог принять часть пачки, включая алерты после отклонённого. Повторите всю исходную пачку с тем же ключом: идентификаторы квитанций сохраняются.
- Дедупликация, несовместимый дубль и создание инцидента — после приёма; их итог виден в квитанции `GET /api/v1/ingest/receipts/{receipt_id}`, а не в ответе приёма.
- `401` ключ неверен, отозван или истёк; `403` у ключа нет scope; `413` тело больше 256 KiB; `422` схема или проект и окружение не совпадают с привязкой ключа; `429` + `Retry-After` лимит проекта или очередь полна; `503` брокер не подтвердил или недоступна зависимость.
- В `error.details` только безопасная информация, никакого stack trace/credentials.

Эти поля и форматы следует генерировать из [Public OpenAPI](openapi/main-public.openapi.yaml) + точных JSON Schema; живые consumer/provider тесты обязаны проверить, что реально используемый Alertmanager payload соответствует принятому mapping.
