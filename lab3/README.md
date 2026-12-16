# Лабораторна № 3. Serverless-телеметрія датчиків

Три датчики надсилають покази окремими HTTP-запитами. Lambda-приймач перевіряє ключ і формат, SQS буферизує події, а Lambda-обробник записує оброблені покази в PostgreSQL і сирі в DynamoDB. Lambda історії читає вибране джерело даних.

**Публічна адреса приймача** — `https://y8tjh45gpb.execute-api.eu-north-1.amazonaws.com/measurements`. Метод POST, заголовок `x-api-key`. У Terraform її показує `terraform -chdir=terraform output -raw ingest_url`.

```mermaid
flowchart LR
    E["Емулятор: 3 датчики"]
    C["Клієнт"]
    A["API Gateway (HTTP API)"]
    I["Lambda: ingest"]
    Q[("SQS: telemetry")]
    W["Lambda: worker"]
    D[("SQS: DLQ")]
    H["Lambda: history"]
    Y[("DynamoDB: raw")]
    P["RDS Proxy (IAM + TLS)"]
    R[("RDS PostgreSQL")]

    E -->|"POST /measurements"| A
    C -->|"GET /sensors/{id}/history"| A
    A --> I --> Q -->|"батч до 10"| W
    Q -->|"після 3 спроб"| D
    W --> P --> R
    W --> Y
    A --> H
    H -->|"source=postgres"| P
    H -->|"source=dynamodb"| Y
```

| Пункт | Реалізація | Пояснення |
|---|---|---|
| 1. Емулятор (3 б.) | [emulator.py](emulator/emulator.py), [Dockerfile](emulator/Dockerfile) | [Запуск](emulator/README.md) |
| 2. Приймання (2 б.) | [ingest.py](functions/ingest.py), [contract.py](functions/contract.py), [api.tf](terraform/api.tf) | [INGEST.md](docs/INGEST.md) |
| 3. Обробка (3 б.) | [worker.py](functions/worker.py), [functions.tf](terraform/functions.tf) | [PROCESSING.md](docs/PROCESSING.md) |
| 4. PostgreSQL та історія (2 б.) | [schema.sql](functions/schema.sql), [database.py](functions/database.py), [history.py](functions/history.py), [database.tf](terraform/database.tf) | [DATA.md](docs/DATA.md) |
| 5. DLQ (1 б.) | [storage.tf](terraform/storage.tf), [functions.tf](terraform/functions.tf) | [DLQ.md](docs/DLQ.md) |
| 6. DynamoDB (2 б.) | [raw_store.py](functions/raw_store.py), [storage.tf](terraform/storage.tf) | [NOSQL.md](docs/NOSQL.md) |

`emulator/` містить клієнт і Dockerfile. `functions/` містить код Lambda та схему PostgreSQL. `terraform/` керує ресурсами й станом Lab 3. `docs/` містить документацію та [докази](docs/public/README.md).

## Розгортання та запуск

Команди PowerShell для збирання Lambda, розгортання Terraform, створення таблиці, запуску емулятора та перевірки всіх завдань: **[DEPLOYMENT.md](docs/DEPLOYMENT.md)**.

[Запуск емулятора](emulator/README.md) | [Вартість стенда](docs/PRICE.md).

- [Архітектура](docs/ARCHITECTURE.md)
- [Умова курсу](https://github.com/ovovchak/cloud_labs_2026/blob/main/lab3.md)
