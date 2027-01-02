# WebSocket /ws/v1/events — порядок, восстановление и ошибки

**Источник событий:** Main PostgreSQL, а не volatile очередь фронтенда. События AI публикуются лишь после commit; терминальное событие только после commit terminal result/RCA.

## Auth/handshake

После проверки сессии каждое подключение расходует один токен пользователя
(ёмкость 20, восстановление 2/с). При нехватке токенов сервер до upgrade
возвращает HTTP `429` с `Retry-After`, если транспорт поддерживает HTTP-отказ.
Аренда при этом не создаётся. Браузеру нужна нарастающая задержка повторов.

Frontend открывает `wss://<same-origin>/ws/v1/events`; браузер сам прикладывает HttpOnly-куку `access_token` (`Path=/`). При handshake сервер проверяет `Origin` по allowlist, подпись и срок JWT, живость сессии, а при каждой подписке — права в проекте. Отдельного WS-ticket нет. Истёк access — сервер закрывает соединение с кодом `4401`, клиент делает `POST /api/v1/auth/refresh` и переподключается с дочиткой по REST. Нет токенов в query string и нет прямых подключений браузера к AI. Подробно — [AUTH_BOUNDARY.md](AUTH_BOUNDARY.md#websocket).

Если для проверки нужен запрос JWKS и источник временно недоступен
(тайм-аут, сетевой сбой, ошибка удалённого протокола или HTTP 5xx),
сервер до upgrade возвращает HTTP `503` с пустым телом. Неверный токен
и запрет доступа сохраняют прежний отказ до upgrade (HTTP `403`).
Код `4401` клиент может получить только на открытом соединении.
Браузерный WebSocket API не раскрывает HTTP-статус отказа: по одной
ошибке подключения нельзя заключить, что сессия истекла.

После потери аренды сервер при следующем продлении закрывает соединение
с `4403`. Этот код возможен и при отзыве прав. При `4403` или неясном
отказе handshake проверьте `GET /api/v1/auth/me`. При `401` выполните
автоматический refresh по [договору сессии](AUTH_BOUNDARY.md).
После успешной проверки или `204` от refresh переподключитесь с задержкой,
восстановите разрешённые подписки и после `subscription.ack` дочитайте
данные по REST, даже если `resync_required` не приходил. Запрещённые
подписки повторять нельзя.

## Сообщения

- `{"action":"subscribe","topic":"investigation","subscription_id":"sub-001","investigation_id":"<uuid>","after_sequence":12}`
- `{"action":"subscribe","topic":"project","subscription_id":"project-001","project_id":"<uuid>"}`
- `{"action":"subscribe","topic":"inbox","subscription_id":"inbox-001"}` — только текущий пользователь.
- `{"action":"unsubscribe","subscription_id":"sub-001"}`
- `{"type":"subscription.ack","subscription_id":"sub-001","investigation_id":"<uuid>","last_sequence":12}`
- `{"type":"subscription.error","subscription_id":"sub-001","error":{"code":"forbidden","message":"..."}}`
- InvestigationEvent — валидируемый `schemas/ai-events.schema.json` (`sequence` внутри одного run).
- Project event — `incident.created`/`incident.updated`; глобальный sequence для проекта **не гарантируется**. Должен приводить к REST re-fetch списка.
- `heartbeat` с occurred_at поддерживает проверку живости соединения.
- `{"type":"resync_required","reason":"gap"}` — нужна повторная синхронизация. Другие причины: `broker_lost`, `overflow`.

### Project и Inbox

Сначала установить подписку. После каждого `subscription.ack` (включая reconnect)
запросить актуальное состояние открытых списков и карточек через REST. Для Inbox
это `GET /api/v1/inbox` и `GET /api/v1/inbox/unread-count`. `inbox.changed`,
изменения документов и инцидентов, `export.completed` и `export.failed` —
сигналы инвалидировать соответствующие данные. В Inbox карточки экспорта имеют
вид `export.ready` или `export.failed`, цель — `export` и идентификатор экспорта.

При `resync_required` перечитать все активные подписки. Пока идёт запрос,
объединять сигналы для одного ресурса: если пришёл хотя бы один, после ответа
повторить чтение. Не применять ответы предыдущего соединения. При 1012
переподключиться с задержкой, восстановить нужные подписки и после каждого
`subscription.ack` дочитать состояние по REST. Выполнение неподтверждённых
команд не гарантируется. Не ждать ручного обновления.
Потеря heartbeat требует восстановления соединения. Сервер сверяет маркеры
при продлении аренды. Разрыв между кадрами вызывает сигнал сразу, а пропуск
последнего кадра — после двух сверок без продвижения подписки. При штатном
интервале это около 5–10 с. Возможна лишняя сверка при перестановке, повторной
публикации или истечении маркера. Сигнал не подтверждает применение данных UI.

Все варианты и поля — в [WS JSON Schema](schemas/websocket.schema.json). Примеры — `examples/ws.*.json`.

## Replay/dedup

1. При загрузке всегда `GET /api/v1/investigations/{id}` и `GET /events?after_sequence=N` из Main.
2. Сортировать по `sequence`, пропускать уже применённые `(run,sequence)`/`event_id`; при gap `next > last + 1` буферизовать и повторить REST backfill, **не перескакивать gap**.
3. После replay подписаться на WS с `after_sequence=last_applied`; если WS и REST пересеклись — dedup по идентификатору.
4. Если соединение разорвано, UI показывает reconnecting и продолжает polling; Investigation **не становится failed**.
5. Нет exactly-once socket delivery. Для AI→Main callbacks есть durable retries, unique IDs и атомарное сохранение в Main DB.

## Security/limits

- На subscribe и publish сервер проверяет membership и RBAC.
- Подписка `project` требует `project.read`. В `incidents.live` с этим правом
  выдаются только `incident.created` и `incident.updated`; все остальные
  типы, включая Review и AI, дополнительно требуют `report.read`,
  даже если пришли на общий ключ проекта. Ключ расследования всегда требует
  `report.read`, независимо от типа сообщения.
- Подписка `investigation`, её live-доставка и REST replay требуют
  `report.read`. Право перепроверяется перед доставкой; после его отзыва
  project-подписка может получать обычные изменения инцидента, но не
  материалы отчёта. REST timeline соблюдает ту же границу:
  без `report.read` остаются только обезличенные технические вехи.
- `project_id` в websocket-пакете не даёт дополнительных прав.
- Входная FIFO вмещает 64 ожидающие команды на сокет, без учёта выполняемой.
  Если следующая команда не помещается, сервер закрывает соединение с `1012`.
  Отзыв доступа или сессии сохраняет приоритет.
- Bounded per-client queue; slow consumers disconnect, replay через REST.
- Unknown type/version → reject/diagnostic, не падение reducer.
