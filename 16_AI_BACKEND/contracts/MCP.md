# Справка о данных, которые понимает текущий агент

[Задачи бэкенда](../tasks/README.md) · [Примеры](mcp.examples.json) · [Схемы](wire.schema.json)

> Форматы ниже описывают текущее поведение клиента AI. Выбор способа обмена и владельца адаптера отложен. Реализация MCP, преобразование в ToolResult и выдача токенов не входят в задачи бэкенда на этом этапе.

## Формат на стороне AI

Streamable HTTP, initialize, tools/list, tools/call. На старте воркер пересекает обнаруженные инструменты с собственными схемами. В inputSchema публиковать схему аргументов с именем инструмента из wire.schema.json. Результат — объект ToolResult в structuredContent. Также поддержан единственный текстовый блок с JSON. По умолчанию предел результата 262144 байта, таймаут вызова 30 с.

| Статус | Смысл |
|---|---|
| ok | Данные успешно получены |
| empty | Проверка прошла, совпадений нет. items и source_refs пустые |
| partial | Выборка неполная. При обрезке выставить truncated=true |
| error | Сбой источника, error содержит code и безопасное message. Пустая выборка не заменяет сбой |

source_refs указывает на реальный источник. Обязателен стабильный source_id для Evidence. URL при наличии — HTTPS без учётных данных и query. Все временные метки UTC внутри окна. Проект, окружение и сервисы проверять на сервере до запроса и после нормализации. Сырые секреты, заголовки авторизации и персональные данные не передавать.

### search_logs

В integrations сейчас id равен наносекундной метке, есть timestamp, service_id, level и message. При одинаковом времени возможна коллизия. Назначить стабильный ID с учётом потока и записи. Вернуть log_id и такой же source_refs[].source_id, source_type=loki. До удаления меток извлечь настоящий trace_id из структурированной записи или метки. Если его нет, оставить null. Добавить имя сервиса из проверенного каталога. Учитывать аргумент trace_id при фильтрации, если он задан.

query — подстрока. В integrations функция logql использует оператор |=. Выражения OR и диапазоны дат в строке не интерпретируются. Область и время передаются отдельными полями. В AI-35 сложные фильтры дали пустые результаты на учебном поиске. Тестировать отдельно регистр и поиск по реальному сообщению. Не добавлять фиктивное слово error.

### query_prometheus

Обе стороны поддерживают http_5xx_rate, http_p95_latency, http_request_rate, db_pool_checked_out, db_pool_timeouts, pod_restarts, service_up. Принимать только query_id. Максимум 20 сервисов, step_seconds 10–3600. Ограничить результат по max_series от 1 до 50.

Преобразовать series[].points из `[unix_seconds,"9"]` в объект `{"at":"2026-10-19T14:35:08Z","value":9}` с фактическим временем точки. Отбрасывать нечисловые и бесконечные значения с признаком неполноты. Сохранить labels.project_id, environment_id, service_id. Для пула передавать capacity, только если она измерена. Для первого прогона запрашивать один сервис и одну серию с одной ссылкой prometheus. Несколько неразличимых рядов не дают надёжной привязки Evidence. Не брать произвольный первый ряд.

### get_trace

Результат — элементы spans в items, source_type=tempo, source_id равен запрошенному trace_id. В integrations есть span_id, service_id, operation, started_at, duration_ms, status. Добавить проверенное service_name. Для ошибочного span сохранять реальный статус ERROR, числовой http.response.status_code и доступный идентификатор ошибки (error.code, exception.type либо error.type). Пустые атрибуты не достраивать из гипотезы. Не выдавать соседние сервисы вне области. Для произвольной ошибки несколько конкурирующих ошибочных spans могут оставить вывод открытым.

## Контекст, релизы и код

- get_incident_context принимает incident_id и investigation_id. Сверить пару с incidents, затем использовать GET /internal/v1/ai/incidents/{incident_id}/context. Преобразовать вложенный incident.id в items[].incident_id, источник manual. Передать только разрешённые поля.
- get_recent_deployments доступен при одном сервисе. projects уже отдаёт контекст через GET /internal/v1/projects/{project_id}/investigation-context с environment_id, повторяемым service_id, from, to. Нужны id, service_id, version, deployed_at, status, источник deployment. Статус failed нельзя выводить из одного совпадения по времени.
- projects отдаёт commit_sha, текущие ContextDeployment и ContextDeploymentDTO в incidents это поле не сохраняют. Для привязки к коду сохранить полное значение или null. Не подставлять HEAD или тег вместо доказанной версии.
- AI сейчас использует AI_AGENT_DEPLOYED_SOURCE для одного сервиса. В Start нет поля repository. Автоматический выбор привязки из бэкенда потребует отдельного изменения AI.
- github_search_code получает project_id, query, limit. Репозиторий и SHA определяются из доверенной привязки. Результат — repository, ref, path. github_get_file принимает project_id, repository, ref, path. Один полный файл в content_excerpt до 100000 байт, совпадающие repository/ref/path, truncated=false и одна ссылка github.
- Для github_compare_commits на проводе передаются project_id, repository, base, head, max_files=50. В ответе нужны repository, base, head, file_path, patch_excerpt. Агент сам ищет нужную строку в патче. Не передавать произвольные URL, ключи или исходное содержимое секретов. inspect_workspace выполняется локально в AI.
