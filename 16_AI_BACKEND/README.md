# Подготовка бэкенда к работе с AI

**Статус этапа — автономная разработка бэкенда.** Способ соединения систем пока открыт. Весь объём для команды и условия сдачи описаны в двух документах.

1. [Девять задач бэкенда](tasks/README.md) — владельцы, зависимости и критерии готовности.
2. [Автономная приёмка](ACCEPTANCE.md) — какие данные подготовить и что проверить.

## Что должно получиться

| Возможность | Основа в коде | Результат этапа |
|---|---|---|
| Инцидент и попытка | ingest, projects, incidents | Однозначный контекст, повторы без дублей, отмена и восстановление |
| Диагностика | integrations, projects | Связанные логи, метрики, трассы, история выкладок и чтение кода по SHA |
| Материалы расследования | content, incidents | Доступны разрешённые версии инструкций и проверенные решения инженеров |
| Пользовательские шаблоны | Версии документов в content, снимок попытки в incidents | Можно создать новое расследование на основе сохранённого шаблона |
| Итог и проверка | incidents, realtime | Бэкенд сохраняет тестовый отчёт, восстанавливает историю и учитывает Review |

Существующие клиенты и обработчики сохраняем. Для сдачи достаточно внутренних операций, пользовательских возможностей бэкенда и автономных тестов. Не требуется работающий AI, фронт или совместный стенд.

## Справка для будущего этапа

[Текущие сообщения](contracts/README.md) · [Примеры телеметрии](contracts/MCP.md) · [Поля инструкций, разборов и шаблонов](contracts/KNOWLEDGE.md)

Файлы contracts показывают существующие форматы и возможные варианты обмена. Они не предписывают выбирать транспорт, добавлять маршруты для AI, выдавать сервисные права или подключать внешние компоненты. Приоритет для текущего этапа имеют задачи и карта приёмки.

## На какой код опираемся

Проверены удалённые ветки dev. У перечисленных сервисов бэкенда на момент сверки main и dev совпадали. Ссылки ведут на конкретные версии.

- [AI 2c4726f](https://github.com/AI-Incident-Investigation-Platform/ai_agent/tree/2c4726f/src/ai_agent) — HTTP, воркер, MCP, RAG.
- [incidents 1f23337](https://github.com/AI-Incident-Investigation-Platform/incidents/tree/1f23337/src) — src/core/ai, src/worker/dispatch.py, src/api/investigations.
- [integrations 1655a69](https://github.com/AI-Incident-Investigation-Platform/integrations/tree/1655a69/src/api/telemetry) и [projects 185a87a](https://github.com/AI-Incident-Investigation-Platform/projects/tree/185a87a/src/api/investigation_context) — телеметрия, привязки и выкладки.
- [auth 7507f3b](https://github.com/AI-Incident-Investigation-Platform/auth/blob/7507f3b/service_clients.toml), [content 4e47f24](https://github.com/AI-Incident-Investigation-Platform/content/blob/4e47f24/src/core/db/models/content.py), [ingest 1d61119](https://github.com/AI-Incident-Investigation-Platform/ingest/tree/1d61119), [realtime a6c3b81](https://github.com/AI-Incident-Investigation-Platform/realtime/tree/a6c3b81), [infra 3c4ed2e](https://github.com/AI-Incident-Investigation-Platform/infra/tree/3c4ed2e).
- [Общая документация 86d507c](https://github.com/AI-Incident-Investigation-Platform/docs/tree/86d507c/contracts). Существующие спецификации сохранены. Здесь HTTP описывает фактическую реализацию, новые интерфейсы помечены как предложения. Это не утверждение новой версии API.
