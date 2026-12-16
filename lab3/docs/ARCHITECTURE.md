# Архітектура

```mermaid
flowchart LR
    E["Емулятор: 3 датчики"] -->|"POST /measurements"| G["API Gateway (HTTP API)"]
    C["Клієнт"] -->|"GET /sensors/{id}/history"| G
    G --> I["Lambda: ingest"]
    I -->|"SendMessage"| Q[("SQS: telemetry")]
    Q -->|"після 3 спроб"| D[("SQS: DLQ")]

    subgraph vpc["Приватна VPC (2 підмережі)"]
        W["Lambda: worker"]
        H["Lambda: history"]
        P["RDS Proxy (IAM + TLS)"]
        R[("RDS PostgreSQL")]
        W --> P --> R
        H -->|"source=postgres"| P
    end

    Q -->|"батч до 10"| W
    G --> H
    W -->|"Gateway endpoint"| Y[("DynamoDB: raw")]
    H -->|"source=dynamodb"| Y
```

| Компонент | Сервіс AWS | Призначення |
|---|---|---|
| Приймач | API Gateway (HTTP API) + Lambda `ingest` | Перевіряє `x-api-key`, валідує JSON і кладе повідомлення в чергу (202/400/403) |
| Черга та DLQ | SQS Standard (`telemetry`, `dead-letter`) | Буферизує потік подій і відкладає проблемні повідомлення після 3 невдалих спроб |
| Обробник | Lambda `worker` (у приватній VPC) | Обробляє партії до 10 записів, архівує сирий JSON і зберігає результат у БД |
| Сире сховище | DynamoDB (`cloudlab3-raw`, on-demand) | Зберігає первинні вимірювання за ключами `sensor_id` і `measured_at` |
| Реляційна БД | RDS Proxy + RDS PostgreSQL (`db.t4g.micro`) | Пулінг з'єднань з IAM + TLS і збереження оброблених показів без дублів |
| Історія | Lambda `history` (у приватній VPC) | Повертає історію `GET /sensors/{sensor_id}/history` із PostgreSQL або DynamoDB |

1. `POST /measurements` перевіряє заголовок і структуру JSON. Приймач викликає `SendMessage` та повертає 202 після відповіді SQS.
2. SQS Standard утримує події під час піка і дає повторні доставки. Event source mapping викликає `worker.handler` з партіями до 10 записів.
3. Worker спершу архівує сирий JSON у DynamoDB, потім обробляє перший запис для ключа й фіксує один рядок у PostgreSQL. Фізично некоректні покази залишаються в сирому архіві. Після трьох невдалих отримань повідомлення переходить у DLQ.
4. API Gateway передає `GET /sensors/{sensor_id}/history` окремій Lambda. Типово вона читає PostgreSQL через RDS Proxy. `source=dynamodb` вибирає запит за ключами DynamoDB.

Приймач працює поза VPC. Worker, історія й Lambda ініціалізації використовують дві приватні підмережі. Security groups пропускають PostgreSQL лише між Lambda, RDS Proxy та RDS. Gateway endpoint потрібен для DynamoDB. У VPC достатньо локальних маршрутів і безплатного gateway endpoint до DynamoDB.

У `terraform/functions.tf` кожна Lambda має роль з дозволами на конкретні ресурси. RDS генерує пароль у Secrets Manager, а IAM-токен Lambda використовується через TLS-з'єднання з RDS Proxy. API-ключ створює Terraform. Доступ до Terraform state і до перегляду змінних Lambda дає доступ до ключа. CloudWatch зберігає журнали три дні, фіксуючи статуси без заголовків або тіла запиту.
