# Оцінка вартості у Stockholm

Тарифи AWS Price List для `eu-north-1` перевірено 16 грудня 2026 року через `aws pricing get-products` (endpoint `us-east-1`, фільтр `regionCode=eu-north-1`). Суми в USD до податків, кредитів та безплатних квот. [AWS Price List](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/price-changes.html).

## Працюючий стенд без трафіку

| Ресурс | Розрахунок | USD/год |
|---|---:|---:|
| RDS PostgreSQL Single-AZ `db.t4g.micro` | $0,016 за годину інстанса | 0,0160 |
| RDS gp3 20 ГБ | 20 * $0,120 / 730 год | 0,0033 |
| RDS Proxy | 2 vCPU * $0,017 | 0,0340 |
| Secrets Manager | $0,40/секрет-місяць / 730 год | 0,00055 |
| NAT, публічні IPv4, ALB, інтерфейсні endpoint | Відсутні в конфігурації | 0 |
| **Разом** |  | **~0,05384** |

Це приблизно **$0,11 за дві години**, **$1,29 за добу**, **$39,30 за 730 годин**. За тривалого навантаження на burstable RDS можуть додатися CPU credits. API, Lambda, SQS, DynamoDB і CloudWatch оплачуються за споживання. Gateway endpoint DynamoDB має нульову погодинну плату. [RDS Pricing](https://aws.amazon.com/rds/postgresql/pricing/) | [RDS Proxy Pricing](https://aws.amazon.com/rds/proxy/pricing/) | [Gateway endpoints](https://docs.aws.amazon.com/vpc/latest/privatelink/gateway-endpoints.html).

## Мільйон звичайних показів

Припущення: кожен показ до 1 КіБ, один POST на показ, повні SQS партії по 10, приймач 192 МіБ і 100 мс, worker 256 МіБ і 300 мс на партію, одна спроба доставки, запис сирого показу до 1 WRU, без запитів історії. Тривалості є припущеннями для оцінки.

| Компонент | Кількість і ціна | USD |
|---|---|---:|
| HTTP API Gateway | 1 млн * $1,06/млн | 1,06 |
| SQS Standard | 1 млн Send + 100 тис. Receive + 100 тис. DeleteBatch, $0,40/млн | 0,48 |
| Lambda виклики | 1,1 млн * $0,20/млн | 0,22 |
| Lambda обчислення | 1 млн * 0,1875 ГіБ * 0,1 с + 100 тис. * 0,25 ГіБ * 0,3 с = 26 250 ГіБ-с * $0,0000166667 | 0,44 |
| DynamoDB запис | 1 млн WRU * $0,67/млн | 0,67 |
| **Разом** |  | **~2,87** |

Додайте час роботи стенда по $0,05384/год. Порожні опитування SQS, неповні партії, повтори, читання і зберігання DynamoDB, логи та мережевий трафік залежать від фактичного навантаження. Наприклад, 0,5 ГБ журналів за $0,54/ГБ додають приблизно $0,27 за приймання журналів. [API Gateway](https://aws.amazon.com/api-gateway/pricing/) | [Lambda](https://aws.amazon.com/lambda/pricing/) | [SQS](https://aws.amazon.com/sqs/pricing/) | [DynamoDB](https://aws.amazon.com/dynamodb/pricing/on-demand/) | [CloudWatch](https://aws.amazon.com/cloudwatch/pricing/).
