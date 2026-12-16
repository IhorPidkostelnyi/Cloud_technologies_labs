# Скриншоти лабораторної роботи №3

AWS, регіон `eu-north-1`. [Команди розгортання та перевірки](../DEPLOYMENT.md).

| Скриншот | Що видно | Де повторити |
|---|---|---|
| [dynamodb-table.png](dynamodb-table.png) | Таблиця `cloudlab3-raw`, partition key `sensor_id`, sort key `measured_at`, режим On-demand, статус Active | DynamoDB → Tables → `cloudlab3-raw` → Settings |
| [lambda-functions.png](lambda-functions.png) | Чотири функції: `cloudlab3-ingest`, `cloudlab3-worker`, `cloudlab3-history`, `cloudlab3-schema`; Python 3.12 | Lambda → Functions |
| [history-trigger.png](history-trigger.png) | API Gateway викликає `cloudlab3-history`; HTTP API, GET, `/sensors/*/history`, Stage `$default` | Lambda → `cloudlab3-history` → Configuration → Triggers → Details |
| [sqs-queues.png](sqs-queues.png) | Основна Standard-черга `cloudlab3-telemetry` та DLQ `cloudlab3-dead-letter` | SQS → Queues |
| [sqs-monitoring.png](sqs-monitoring.png) | Графіки надсилання, отримання та видалення повідомлень основної черги | SQS → `cloudlab3-telemetry` → Monitoring |
| [postgres-history.png](postgres-history.png) | Реальний GET з `source=postgres`, `from`, `to`, `limit=5`; відповідь `200 OK`, оброблені `30.0 C` | HTTP-клієнт VS Code → GET `/sensors/proof-d6598393-temp/history`; [команди API](../DEPLOYMENT.md#5-приймання-історія-та-повторна-доставка) |
| [dynamodb-history.png](dynamodb-history.png) | Той самий датчик і часовий діапазон, `source=dynamodb`; відповідь `200 OK`, первинні `86 F` | Той самий GET із `source=dynamodb`; [команди API](../DEPLOYMENT.md#5-приймання-історія-та-повторна-доставка) |
