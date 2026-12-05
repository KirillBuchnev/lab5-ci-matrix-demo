# Лабораторная работа № 5 — CI/CD для микросервисной системы (Python)

![CI](https://github.com/<student>/lab5-python-microservices/actions/workflows/ci.yml/badge.svg)

Три сервиса на FastAPI + pytest + Docker, единый пайплайн GitHub Actions:
lint → build-test (матрица) → security → package (GHCR) → deploy-staging.

## Сервисы

| Сервис | Порт | Ответственность |
|---|---|---|
| `services/user_service` | 8081 | реестр пользователей, валидация e-mail |
| `services/order_service` | 8082 | заказы, сумма, статусы NEW→PAID→SHIPPED/CANCELLED |
| `services/gateway` | 8080 | публичный API, проксирование в user-service, `/healthz` |

## Что делает пайплайн

| Стадия | Действие | Условие |
|---|---|---|
| `lint` | `ruff check` + `ruff format --check` | всегда |
| `build-test (•)` | `compileall`, `pytest` с покрытием, артефакт `coverage.xml` | всегда, матрица из 3 сервисов |
| `security` | `pip-audit` по `requirements.txt` | всегда |
| `package (•)` | `docker build` + push в `ghcr.io` (теги `sha-xxxxxxx`, `latest`) | не на Pull Request |
| `deploy-staging` | SSH → `docker compose pull/up` + smoke `/healthz` | только `main`, после `package` |

## Локальная проверка

```bash
make venv      # виртуальное окружение .venv с dev-зависимостями
make lint      # ruff
make test      # pytest по трём сервисам
make audit     # pip-audit
make images    # docker build всех трёх образов
make up        # docker compose up -d --build
```

## Локальный прогон пайплайна

`scripts/local_pipeline.py` выполняет те же стадии в том же порядке, что и `.github/workflows/ci.yml`,
на этой машине — удобно для демонстрации без GitHub:

```bash
make venv                 # один раз
make pipeline             # событие push: lint → build-test → security → package → deploy-staging
make pipeline-pr          # событие pull_request: package и deploy пропускаются
make pipeline EVENT=workflow_dispatch

# то же напрямую, с выбором стадий
.venv/bin/python scripts/local_pipeline.py --only lint build-test
.venv/bin/python scripts/local_pipeline.py --no-deploy --keep
```

Скрипт возвращает код 0 при успехе и 1 при падении любого job'а, печатает итоговую таблицу
и останавливает цепочку на первой упавшей стадии — как `needs` в Actions.

Проверка API:

```bash
curl -X POST localhost:8081/users -H 'Content-Type: application/json' \
     -d '{"email":"ivan@example.com","name":"Ivan"}'
curl -X POST localhost:8082/orders -H 'Content-Type: application/json' \
     -d '{"user_id":1,"items":[{"sku":"A-1","quantity":2,"price":500}]}'
curl localhost:8080/api/users
```

## Секреты

В коде секретов нет. Для GHCR используется встроенный `GITHUB_TOKEN` (`packages: write`),
для стенда — `STAGING_SSH_KEY`, `STAGING_HOST`, `STAGING_USER` в Settings → Secrets.

Подробности: `docs/cicd.md`.
