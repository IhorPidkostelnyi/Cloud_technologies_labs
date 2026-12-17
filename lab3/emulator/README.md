# Емулятор

Температура, вологість і освітленість надсилаються окремими HTTP-запитами з різними інтервалами. `sent` рахує відповіді 202 з ID повідомлення, `errors` — невдалі HTTP- або мережеві спроби, `retries` — повторні запити, `failed` — остаточно недоставлені вимірювання, `skipped` — пропущені періоди. Для тимчасових 429/503 і мережевих помилок надсилається той самий JSON до трьох разів. Захист від дублів у базах забезпечує ідемпотентність повтору. Якщо є недоставлені вимірювання або пропуски, код завершення дорівнює 1.

| Змінна | Типово | Призначення |
|---|---:|---|
| `API_BASE_URL` | Задається при запуску | Базова адреса API |
| `API_KEY` | Задається при запуску | Ключ доступу |
| `TEMP_INTERVAL_MS` | 80 | Температура, 20-100 мс |
| `HUMIDITY_INTERVAL_MS` | 85 | Вологість, 20-100 мс |
| `LIGHT_INTERVAL_MS` | 90 | Освітленість, 20-100 мс |
| `MAX_IN_FLIGHT_PER_SENSOR` | 3 | Одночасні HTTP-запити на датчик, 1-64 |

До початку відліку перевіряються HTTP-з'єднання запитом із порожнім JSON. Хмарний приймач повертає 400, тому ці запити не створюють вимірювань. Після підготовки з'єднання повторно використовуються для телеметрії.

## Запуск в AWS

З каталогу `lab3` виконайте підготовку та прогрів приймача з [інструкції](../docs/DEPLOYMENT.md#4-запуск-емулятора).

```powershell
$env:API_BASE_URL = terraform -chdir=terraform output -raw api_base_url
$env:API_KEY = terraform -chdir=terraform output -raw api_key
$env:MAX_IN_FLIGHT_PER_SENSOR = '8'
python -u .\emulator\emulator.py --duration 300 --sensor-prefix demo
```

Запуск у Docker:

```powershell
docker build -t cloudlab3-emulator:local .\emulator
docker run --rm -e API_BASE_URL -e API_KEY -e MAX_IN_FLIGHT_PER_SENSOR cloudlab3-emulator:local --duration 300 --sensor-prefix demo
```

Після 300 секунд перевірте підсумкові лічильники. Для дострокової зупинки натисніть Ctrl+C.

## Результат запуску

16 грудня 2026 року Docker-запуск із префіксом `run-f108bb11` працював 300 с з інтервалами 80/85/90 мс і `MAX_IN_FLIGHT_PER_SENSOR=8`. Після прогріву з інструкції підсумковий вивід був таким:

```text
final temperature sent=3751   errors=0    retries=0    failed=0    skipped=0     last_error=-
final humidity    sent=3530   errors=0    retries=0    failed=0    skipped=0     last_error=-
final light       sent=3334   errors=0    retries=0    failed=0    skipped=0     last_error=-
```

Код завершення Docker: 0. Загалом прийнято 10 615 вимірювань. Після спорожнення основної черги кількість записів перевірено запитом за ключем у DynamoDB і читанням усієї історії PostgreSQL сторінками по 100:

| Датчик | Надіслано | DynamoDB | PostgreSQL |
|---|---:|---:|---:|
| `run-f108bb11-temperature` | 3751 | 3751 | 3751 |
| `run-f108bb11-humidity` | 3530 | 3530 | 3530 |
| `run-f108bb11-light` | 3334 | 3334 | 3334 |

Основна черга мала 0 доступних повідомлень і 0 у роботі. Перед навантажувальним запуском прогрійте приймач. Під час запуску одразу після простою API тимчасово повертав `503`.

## Локальна перевірка

У першому вікні PowerShell з каталогу `lab3` введіть:

```powershell
python -c '
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from uuid import uuid4
class Receiver(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        body = json.dumps({"message_id": str(uuid4())}).encode()
        self.send_response(202)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *args):
        pass
ThreadingHTTPServer(("127.0.0.1", 8083), Receiver).serve_forever()
'
```

У другому вікні:

```powershell
$env:API_BASE_URL = 'http://127.0.0.1:8083'
$env:API_KEY = 'local-demo-key'
python -u .\emulator\emulator.py --duration 10 --sensor-prefix local
```

Цей локальний приймач потрібен лише для перевірки надсилання трьох датчиків; перевірка ключа, контракту та черги виконується на AWS-стенді. Після перевірки зупиніть приймач через Ctrl+C. `.env.example` показує назви змінних; для звичайного Python їх задають через `$env:...`.
