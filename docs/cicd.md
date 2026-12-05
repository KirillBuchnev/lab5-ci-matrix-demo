# Описание пайплайна CI/CD

## Обзор

GitHub Actions, файл `.github/workflows/ci.yml`. Триггеры: push в `main`,
pull_request в `main`, ручной `workflow_dispatch`. Блок `concurrency` отменяет
устаревший прогон при новом коммите в ту же ветку.

## Стадии

### lint
`ruff check services` и `ruff format --check services` — единый быстрый линтер
вместо flake8 + isort + pyupgrade. Проверяет все сервисы одним проходом.

### build-test (матрица)
Один шаблон job, три экземпляра `user_service`, `order_service`, `gateway`.
Для каждого: установка `requirements-dev.txt` с кэшем pip по хэшу файла,
`python -m compileall -q app` (проверка синтаксиса), `pytest` (в pyproject.toml
задан `--cov=app --cov-report=xml`). Артефакт `coverage-<service>` доступен в прогоне.
`fail-fast: false` — видно статус всех сервисов сразу.

### security
`pip-audit -r services/*/requirements.txt` — проверка зависимостей на CVE.
Блокирует пайплайн: вредоносная или уязвимая зависимость не должна попасть в образ.

### package (CD)
Только если событие не `pull_request`. Сборка образа из контекста сервиса,
push в `ghcr.io/<owner>/<repo>/<service>` через `GITHUB_TOKEN`. Кэш слоёв через
`type=gha` со своим `scope` на каждый сервис.

### deploy-staging (CD)
Только для `main`, после успешного `package`. Среда `staging` (можно включить
ручное одобрение). Ключ SSH пишется во временный файл с правами 600, хост-ключ
проверяется (`StrictHostKeyChecking=yes`). На сервере — `docker compose pull` и
`up -d`; затем smoke-тест `GET /healthz` с ретраями.

## Dockerfile

Multi-stage: на первом шаге создаётся venv из `requirements.txt`, на втором —
`python:3.12-slim` без компилятора, код копируется после venv (слой зависимостей
не инвалидируется изменениями кода). Запуск от непривилегированного `app`.

## Секреты

| Секрет | Источник | Использование |
|---|---|---|
| `GITHUB_TOKEN` | выдаётся платформой | `docker login` в GHCR |
| `STAGING_SSH_KEY` | Settings → Secrets | SSH к стенду |
| `STAGING_HOST` | Settings → Secrets | адрес стенда |
| `STAGING_USER` | Settings → Secrets | пользователь SSH |

## Пропуск против ошибки

На Pull Request `package` и `deploy-staging` получают статус skipped — это
ожидаемо. Если падает тест, `build-test` краснеет, а последующие стадии
пропускаются через `needs`: некорректный образ не собирается и не попадает в стенд.

## Локальный прогон

`scripts/local_pipeline.py` повторяет стадии `ci.yml` локально:

| Стадия CI | Что делает скрипт |
|---|---|
| `lint` | `ruff check services`, `ruff format --check services` |
| `build-test (•)` | `compileall app` + `pytest` в каждом сервисе, параллельно |
| `security` | `pip-audit -r services/<service>/requirements.txt` |
| `package (•)` | `docker build` трёх образов (push в GHCR — только в CI) |
| `deploy-staging` | `docker compose up -d --build` + smoke `/healthz` + `/api/users` |

Флаги: `--event {push,pull_request,workflow_dispatch}`, `--only <стадии>`, `--no-deploy`, `--keep`.
При `--event pull_request` стадии `package` и `deploy-staging` помечаются пропущенными — как `if` в workflow.
При недоступности базы уязвимостей `pip-audit` помечает шаг пропущенным, а не роняет прогон.

Альтернатива — `act` (запуск workflow в Docker), но он требует совместимой версии Docker
и скачивает образ раннера ~1 ГБ; на учебной машине может не работать, поэтому основной
сценарий — `scripts/local_pipeline.py`.

## Дальнейшие улучшения

- генерация OpenAPI и линт `openapi.json` в отдельном job;
- ночной скан образов Trivy;
- переход CD на GitOps (Argo CD) при переводе стенда на Kubernetes.
