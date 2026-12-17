# Розгортання та перевірка через консоль

Команди виконуються в PowerShell 7 з каталогу `lab3`. Потрібні Python з pip, Terraform, AWS CLI v2 та Docker Desktop у режимі Linux.

## 1. Підготовка

```powershell
python --version
terraform version
aws --version
docker version
$env:AWS_PROFILE = 'cloud-lab-admin'
$env:AWS_DEFAULT_REGION = 'eu-north-1'
$env:TF_VAR_aws_profile = $env:AWS_PROFILE
$env:TF_VAR_aws_account_id = aws sts get-caller-identity --query Account --output text
$local = Join-Path ([IO.Path]::GetTempPath()) 'cloudlab3'
New-Item -ItemType Directory -Force -Path $local | Out-Null
```

Якщо профіль ще не налаштований, виконайте `aws configure --profile cloud-lab-admin`. Для SSO використовуйте `aws configure sso` та `aws sso login --profile cloud-lab-admin`. Перевірте, що AWS CLI використовує потрібний акаунт, а в AWS Budgets налаштовано бюджет зі сповіщеннями. [Вартість ресурсів](PRICE.md).

## 2. Збирання пакета Lambda

```powershell
$packageName = 'package-' + (Get-Date -Format yyyyMMddHHmmss)
$package = Join-Path $local $packageName
New-Item -ItemType Directory -Path $package | Out-Null
python -m pip install --platform manylinux2014_x86_64 --python-version 3.12 --implementation cp --abi cp312 --only-binary=:all: --no-compile --target $package -r .\functions\requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
Copy-Item -Path .\functions\*.py,.\functions\schema.sql -Destination $package
Compress-Archive -Path "$package\*" -DestinationPath .\terraform\lambda.zip -Force
python -m zipfile -t .\terraform\lambda.zip
Get-FileHash .\terraform\lambda.zip -Algorithm SHA256
docker run --rm --mount "type=bind,source=$($PWD.Path),target=/lab,readonly" python:3.12-slim python -c "import zipfile,sys; zipfile.ZipFile('/lab/terraform/lambda.zip').extractall('/tmp/lambda'); sys.path.insert(0,'/tmp/lambda'); import ingest,worker,history,database; print('Lambda modules: OK')"
```

Залежності завантажуються для Linux x86_64 та Python 3.12, зокрема Linux-версія `psycopg-binary`. Новий каталог пакета для кожного збирання не містить файлів від попередніх версій. ZIP має містити модулі й залежності без додаткової батьківської папки. Після зміни `functions/` повторіть збирання.

## 3. Terraform і таблиця PostgreSQL

```powershell
terraform -chdir=terraform init
terraform -chdir=terraform fmt -check
terraform -chdir=terraform validate
terraform -chdir=terraform plan -out "$local/deploy.tfplan"
```

Перегляньте план, потім застосуйте його:

```powershell
terraform -chdir=terraform apply "$local/deploy.tfplan"
$schema = terraform -chdir=terraform output -raw schema_function
aws lambda invoke --function-name $schema --cli-binary-format raw-in-base64-out --payload '{}' "$local/schema-response.json"
Get-Content "$local/schema-response.json"
```

Для виклику очікується `StatusCode: 200` без `FunctionError`, а у файлі — `{"schema":"ready"}`. Якщо Proxy щойно створений і ще не готовий, повторіть виклик через кілька секунд. `CREATE TABLE IF NOT EXISTS` не видаляє наявні дані.

Terraform state зберігається локально в `terraform/terraform.tfstate`. Він містить API-ключ і потрібен для подальшого оновлення та видалення стенда. State, `.tfvars` і `lambda.zip` виключені з Git. Плани та проміжні файли зберігаються поза репозиторієм у `$local`.

## 4. Запуск емулятора

```powershell
$env:API_BASE_URL = terraform -chdir=terraform output -raw api_base_url
$env:API_KEY = terraform -chdir=terraform output -raw api_key
$headers = @{ 'x-api-key' = $env:API_KEY }
aws lambda get-account-settings --query AccountLimit.ConcurrentExecutions --output text
```

Команда `aws lambda get-account-settings` показує квоту одночасних виконань Lambda для поточного акаунта. Під час перевірки стенда квота становила 10. Перед навантаженням прогрійте приймач чотирма запитами.

```powershell
$preflight = 'preflight-' + [Guid]::NewGuid().ToString('N').Substring(0,8)
$baseUrl = $env:API_BASE_URL
1..4 | ForEach-Object -Parallel {
    $body = @{ sensor_id=($using:preflight + '-' + $_); sensor_type='temperature'; value=25; unit='C'; location=@{lat=50.4501;lon=30.5234}; measured_at=[DateTime]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ss.ffffff'Z'") } | ConvertTo-Json -Depth 4 -Compress
    Invoke-RestMethod -Method Post -Uri ($using:baseUrl + '/measurements') -Headers $using:headers -ContentType 'application/json' -Body $body
} -ThrottleLimit 4
Start-Sleep -Seconds 20
```

Запустіть три датчики на 300 секунд:

```powershell
docker build -t cloudlab3-emulator:local .\emulator
$prefix = 'demo-' + [Guid]::NewGuid().ToString('N').Substring(0,8)
$env:MAX_IN_FLIGHT_PER_SENSOR = '8'
docker run --rm -e API_BASE_URL -e API_KEY -e MAX_IN_FLIGHT_PER_SENSOR cloudlab3-emulator:local --duration 300 --sensor-prefix $prefix
if ($LASTEXITCODE -ne 0) { throw 'Emulator reported failed or skipped measurements' }
$LASTEXITCODE
```

У підсумку перевірте `failed=0`, `skipped=0` і код завершення 0. Вісім запитів на датчик дозволяють перекривати затримку HTTP без зміни інтервалів 80/85/90 мс. Це ліміт клієнта, а не кількість Lambda. `errors` та `retries` показують тимчасові невдалі спроби та повтори; вони не означають втрату вимірювання, якщо `failed=0`. Звичайний запуск без Docker: [emulator/README.md](../emulator/README.md). Для нового API оновіть публічну адресу приймача в README.

```powershell
aws logs tail /aws/lambda/cloudlab3-worker --since 10m --format short
$queue = terraform -chdir=terraform output -raw queue_url
aws sqs get-queue-attributes --queue-url $queue --attribute-names ApproximateNumberOfMessages ApproximateNumberOfMessagesNotVisible
```

Після спорожнення черги перевірте історію для кожного датчика через `GET /sensors/$prefix-temperature/history` (або аналогічно для `humidity` та `light`) з `source=postgres` і `source=dynamodb`.

## 5. Приймання, історія та повторна доставка

Обробка асинхронна. Якщо GET повернув порожній масив, повторіть запит через 20 секунд і продовжуйте перевірку після появи запису в історії.

```powershell
$sensor = 'check-' + [Guid]::NewGuid().ToString('N').Substring(0,8)
$at = [DateTime]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ss.ffffff'Z'")
$reading = @{ sensor_id=$sensor; sensor_type='temperature'; value=86; unit='F'; location=@{lat=50.4501;lon=30.5234}; measured_at=$at }
$body = $reading | ConvertTo-Json -Depth 4 -Compress
Invoke-WebRequest -Method Post -Uri "$env:API_BASE_URL/measurements" -Headers $headers -ContentType 'application/json' -Body $body | Select-Object StatusCode,Content
Invoke-WebRequest -Method Post -Uri "$env:API_BASE_URL/measurements" -Headers $headers -ContentType 'application/json' -Body $body | Select-Object StatusCode,Content
Start-Sleep -Seconds 20
Invoke-RestMethod -Uri "$env:API_BASE_URL/sensors/$sensor/history?source=postgres&limit=10" -Headers $headers | ConvertTo-Json -Depth 6
Start-Sleep -Milliseconds 400
Invoke-RestMethod -Uri "$env:API_BASE_URL/sensors/$sensor/history?source=dynamodb&limit=10" -Headers $headers | ConvertTo-Json -Depth 6
```

Обидва POST повертають 202 з різними SQS ID. Історія має один рядок: 30 °C у PostgreSQL та первинні 86 °F у DynamoDB. У журналі worker є `inserted` і `duplicate`.

```powershell
$reading.value = 95
$reading.measured_at = [DateTime]::UtcNow.AddSeconds(1).ToString("yyyy-MM-ddTHH:mm:ss.ffffff'Z'")
$newBody = $reading | ConvertTo-Json -Depth 4 -Compress
Invoke-RestMethod -Method Post -Uri "$env:API_BASE_URL/measurements" -Headers $headers -ContentType 'application/json' -Body $newBody
Start-Sleep -Seconds 20
Invoke-RestMethod -Uri "$env:API_BASE_URL/sensors/$sensor/history?limit=2" -Headers $headers | ConvertTo-Json -Depth 6
Start-Sleep -Milliseconds 400
Invoke-RestMethod -Uri "$env:API_BASE_URL/sensors/$sensor/history?from=$at&to=$at&limit=1" -Headers $headers | ConvertTo-Json -Depth 6
Start-Sleep -Milliseconds 400
Invoke-WebRequest -Uri "$env:API_BASE_URL/sensors/$sensor/history?limit=0" -Headers $headers -SkipHttpErrorCheck | Select-Object StatusCode,Content
Invoke-WebRequest -Method Post -Uri "$env:API_BASE_URL/measurements" -Headers $headers -ContentType 'application/json' -Body '{}' -SkipHttpErrorCheck | Select-Object StatusCode,Content
Invoke-WebRequest -Method Post -Uri "$env:API_BASE_URL/measurements" -ContentType 'application/json' -Body $body -SkipHttpErrorCheck | Select-Object StatusCode,Content
```

Повна історія повертає 35 °C перед 30 °C. Фільтр точного часу повертає один початковий рядок. Неправильний ліміт і порожній JSON дають 400, відсутній ключ — 403. Між запитами історії витримуйте щонайменше 400 мс: маршрут обмежений трьома запитами за секунду.

## 6. Черга недоставлених повідомлень

```powershell
$humidity = 'dlq-' + [Guid]::NewGuid().ToString('N').Substring(0,8)
$dlqStarted = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
$bad = @{ sensor_id=$humidity; sensor_type='humidity'; value=125; unit='%'; location=@{lat=50.4501;lon=30.5234}; measured_at=[DateTime]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ss.ffffff'Z'") }
$badBody = $bad | ConvertTo-Json -Depth 4 -Compress
$badId = (Invoke-RestMethod -Method Post -Uri "$env:API_BASE_URL/measurements" -Headers $headers -ContentType 'application/json' -Body $badBody).message_id
$good = $bad.Clone()
$good.value = 52
$good.measured_at = [DateTime]::UtcNow.AddSeconds(1).ToString("yyyy-MM-ddTHH:mm:ss.ffffff'Z'")
Invoke-RestMethod -Method Post -Uri "$env:API_BASE_URL/measurements" -Headers $headers -ContentType 'application/json' -Body ($good | ConvertTo-Json -Depth 4 -Compress)
Start-Sleep -Seconds 20
Invoke-RestMethod -Uri "$env:API_BASE_URL/sensors/$humidity/history?source=postgres" -Headers $headers | ConvertTo-Json -Depth 6
Start-Sleep -Milliseconds 400
Invoke-RestMethod -Uri "$env:API_BASE_URL/sensors/$humidity/history?source=dynamodb" -Headers $headers | ConvertTo-Json -Depth 6
```

У PostgreSQL має бути 52%, у сирій історії — 52% і 125%. Якщо історія ще порожня, повторіть читання через 20 с. Перехід у DLQ зазвичай займає кілька хвилин після першого отримання; backlog і затримки опитування можуть збільшити загальний час. Перевірте три спроби та повідомлення в DLQ:

```powershell
aws logs filter-log-events --log-group-name /aws/lambda/cloudlab3-worker --start-time $dlqStarted --filter-pattern ('"' + $badId + '"') --query 'events[].message'
$dlq = terraform -chdir=terraform output -raw dead_letter_url
$found = $null
for ($poll = 0; $poll -lt 12 -and $null -eq $found; $poll++) {
    $page = aws sqs receive-message --queue-url $dlq --max-number-of-messages 10 --visibility-timeout 30 --wait-time-seconds 5 --output json
    if ($LASTEXITCODE -ne 0) { throw 'DLQ read failed' }
    if ($page) {
        $messages = ($page | ConvertFrom-Json).Messages
        $found = $messages | Where-Object MessageId -eq $badId | Select-Object -First 1
    }
}
if ($null -eq $found) { throw 'Message not found yet; check worker logs and repeat polling' }
$found | Select-Object MessageId,Body | ConvertTo-Json -Depth 6
```

Очікуються `attempt=1`, `attempt=2`, `attempt=3` та тіло з 125%. Одне читання може повернути менше 10 повідомлень і не містити потрібного ID, тому команда повторює опитування. Читання не видаляє повідомлення, а тимчасово приховує його на 30 с. За потреби повторіть опитування пізніше. [Зафіксований результат перевірки](DLQ.md#результат-перевірки).

## 7. Видалення ресурсів

```powershell
terraform -chdir=terraform plan -destroy
terraform -chdir=terraform destroy
terraform -chdir=terraform state list
```

Після перегляду плану підтвердіть видалення. База також видаляється; фінальний snapshot RDS вимкнений.
