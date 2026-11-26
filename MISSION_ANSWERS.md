# Day 14 Lab — Mission Answers

## Part 1: Localhost vs Production

### Exercise 1.1: Phát hiện Anti-patterns trong `01-localhost-vs-production/develop/app.py`

Đọc `01-localhost-vs-production/develop/app.py` và đối chiếu với `01-localhost-vs-production/production/app.py` + `config.py`, phát hiện **7 anti-pattern** chính:

1. **Hardcode secrets trực tiếp trong source code (`develop/app.py:17-18`):**
   - `OPENAI_API_KEY = "sk-hardcoded-fake-key-never-do-this"` và `DATABASE_URL = "postgresql://admin:password123@localhost:5432/mydb"`.
   - *Cách `production` đã sửa:* Đọc từ biến môi trường qua `os.getenv(...)` trong `production/config.py:27,32`, chỉ commit `.env.example` và bỏ `.env` trong `.gitignore`.
2. **Dùng `print()` thay vì structured logging và in trực tiếp API key ra log (`develop/app.py:33-34,38`):**
   - Dòng 34 ghi `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")` làm lộ secret trong log hệ thống.
   - *Cách `production` đã sửa:* Cấu hình `logging` định dạng JSON (`production/app.py:28-32`) và chỉ log metadata như `question_length`, `client_ip`, `response_length` (`production/app.py:111-122`), tuyệt đối không log secret.
3. **Không có config management tập trung, bật cứng debug & auto-reload (`develop/app.py:21-22,53`):**
   - `DEBUG = True`, `MAX_TOKENS = 500`, `reload=True`.
   - *Cách `production` đã sửa:* Gom toàn bộ cấu hình vào `@dataclass class Settings` kèm hàm `validate()` kiểm tra fail-fast (`production/config.py:14-50`), và chỉ bật reload khi `DEBUG=true` (`production/app.py:198`).
4. **Không có Health Check (`/health`) và Readiness Check (`/ready`) (`develop/app.py` không có route này, trả `404`):**
   - Platform/orchestrator không biết container còn sống hay đã sẵn sàng nhận traffic chưa.
   - *Cách `production` đã sửa:* Bổ sung `GET /health` (liveness probe — `production/app.py:135-149`) và `GET /ready` (readiness probe trả `503` khi `is_ready=False` — `production/app.py:152-161`).
5. **Bind cứng `host="localhost"` và `port=8000` (`develop/app.py:51-52`):**
   - `host="localhost"` chỉ lắng nghe loopback bên trong máy/container nên container/cloud không thể nhận traffic từ ngoài; `port=8000` cứng không khớp với biến `PORT` do Railway/Render inject.
   - *Cách `production` đã sửa:* Mặc định `HOST=0.0.0.0` và đọc `PORT` từ env (`production/config.py:17-18`, `production/app.py:196-197`).
6. **Không xử lý Graceful Shutdown & vòng đời ứng dụng (`develop/app.py` tắt đột ngột):**
   - Khi orchestrator gửi `SIGTERM` lúc rolling deploy hoặc scale down, request đang xử lý có thể bị cắt ngang, gây lỗi 5xx cho người dùng.
   - *Cách `production` đã sửa:* Dùng `lifespan` (`production/app.py:39-67`) để bật/tắt cờ `is_ready` và hoàn tất in-flight requests, kết hợp đăng ký handler `SIGTERM` (`production/app.py:180-189`).
7. **Nhận input qua query string thay vì JSON body, thiếu kiểm tra input và thiếu cấu hình CORS (`develop/app.py:30-31`):**
   - Query param dễ lộ dữ liệu nhạy cảm trong access log/URL và không phù hợp với payload dài.
   - *Cách `production` đã sửa:* Nhận JSON body với validation trả `422` khi thiếu `question` (`production/app.py:102-108`) và cấu hình `CORSMiddleware` theo `ALLOWED_ORIGINS` (`production/app.py:77-82`).

---

### Exercise 1.2: Kết quả chạy phiên bản `develop`

Chạy trong WSL2 Ubuntu (`~/day14-venv`, Python 3.11.18, `os.name = posix`):

```bash
cd 01-localhost-vs-production/develop
python app.py
```

Kết quả gọi API thực tế:

```text
$ curl -s -i http://localhost:8000/
HTTP/1.1 200 OK
content-type: application/json

{"message":"Hello! Agent is running on my machine :)"}

$ curl -s -i -X POST "http://localhost:8000/ask?question=Hello"
HTTP/1.1 200 OK
content-type: application/json

{"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}

$ curl -s -i http://localhost:8000/health
HTTP/1.1 404 Not Found
content-type: application/json

{"detail":"Not Found"}
```

Log console thực tế của bản `develop` (cho thấy secret bị in thẳng ra stdout):

```text
[DEBUG] Got question: Hello
[DEBUG] Using key: sk-hardcoded-fake-key-never-do-this
[DEBUG] Response: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận.
INFO:     127.0.0.1:53738 - "POST /ask?question=Hello HTTP/1.1" 200 OK
INFO:     127.0.0.1:53754 - "GET /health HTTP/1.1" 404 Not Found
```

---

### Exercise 1.3: Chạy phiên bản `production` và bảng so sánh

Kết quả gọi API bản `production`:

```text
$ curl -s -i http://localhost:8000/health
HTTP/1.1 200 OK
{"status":"ok","uptime_seconds":1.7,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T07:57:23.626708+00:00"}

$ curl -s -i http://localhost:8000/ready
HTTP/1.1 200 OK
{"ready":true}

$ curl -s -i -X POST http://localhost:8000/ask -H "Content-Type: application/json" -d '{"question": "Hello"}'
HTTP/1.1 200 OK
{"question":"Hello","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.","model":"gpt-4o-mini"}
```

#### Bảng so sánh `Develop` vs `Production`

| Feature | Develop (Basic) | Production (Advanced) | Tại sao quan trọng? |
|---|---|---|---|
| **Config & Secrets** | Hardcode `OPENAI_API_KEY`, `DATABASE_URL`, `DEBUG=True` trong `app.py` | Đọc toàn bộ qua `os.getenv()` trong `config.py` (`Settings` + `validate()`), dùng `.env.example` | Không để lộ secret lên GitHub (bot quét lộ key trong vài giây gây mất tiền/bảo mật); dễ đổi cấu hình giữa dev/staging/prod mà không phải sửa hay rebuild code; fail-fast khi thiếu biến bắt buộc ở production. |
| **Host & Port Binding** | Cứng `host="localhost"`, `port=8000`, `reload=True` | `HOST=0.0.0.0`, `PORT` từ env, `reload=settings.debug` | Container và cloud (Railway/Render/Cloud Run) cần lắng nghe trên `0.0.0.0` và cổng do platform cấp qua biến `PORT`. Tắt `reload` ở production để tránh tốn tài nguyên và khởi động lại ngoài ý muốn. |
| **Health & Readiness Checks** | Không có (`/health` trả `404`) | Có `GET /health` (liveness) và `GET /ready` (readiness, trả `503` nếu chưa sẵn sàng) | Platform dựa vào `/health` để biết process bị treo/crash mà tự restart; load balancer dựa vào `/ready` để chỉ đẩy traffic vào instance đã khởi tạo xong và ngừng đẩy traffic khi instance sắp tắt. |
| **Logging** | Dùng `print()` dạng văn bản tự do, in cả API key ra stdout | Structured JSON logging qua `logging`, không log secret | Log JSON dễ được hệ thống tập trung (Loki, Datadog, Cloud Logging) parse, lọc, tìm kiếm và tạo alert; không in secret giúp tránh rò rỉ thông tin nhạy cảm vào log. |
| **Shutdown** | Tắt đột ngột, không có lifecycle | `lifespan` hạ `is_ready = False`, hoàn thành in-flight requests + bắt `SIGTERM` | Khi deploy bản mới hoặc scale down, container nhận `SIGTERM`; graceful shutdown đảm bảo request đang xử lý của người dùng hoàn tất trả `200` thay vì bị cắt kết nối gây lỗi và mất dữ liệu. |
| **Input & CORS** | Nhận `question` qua query param, không giới hạn CORS | Nhận JSON body có validation (`422`), cấu hình `CORSMiddleware` theo `ALLOWED_ORIGINS` | Bảo vệ dữ liệu đầu vào khỏi bị ghi lại trong URL log, trả mã lỗi chuẩn cho client, và ngăn các domain lạ gọi trái phép API từ trình duyệt. |

---

## Part 2: Docker

### Exercise 2.1: Trả lời 4 câu hỏi về `02-docker/develop/Dockerfile`

1. **Base image là gì?**
   - `python:3.11` (dòng 8: `FROM python:3.11`) — bản Python đầy đủ dựa trên Debian full (~1 GB), chứa sẵn nhiều công cụ hệ thống và trình biên dịch không cần thiết ở runtime.
2. **Working directory là gì?**
   - `/app` (dòng 11: `WORKDIR /app`) — mọi lệnh `COPY`, `RUN`, `CMD` phía sau đều chạy tương đối trong thư mục `/app` bên trong container.
3. **Tại sao `COPY requirements.txt` phải đứng trước `COPY` source code?**
   - Để tận dụng **Docker layer cache**. Docker cache theo từng layer từ trên xuống dưới; khi một layer thay đổi, mọi layer sau nó bị vô hiệu hóa cache (invalidate) và phải build lại. `requirements.txt` ít thay đổi hơn code (`app.py`), nên khi copy và `pip install` trước, mỗi lần sửa code Docker chỉ chạy lại bước `COPY app.py` mà không phải tải và cài lại toàn bộ thư viện.
4. **`CMD` vs `ENTRYPOINT` khác nhau thế nào?**
   - `CMD` định nghĩa lệnh (hoặc tham số) **mặc định** khi container khởi chạy, và có thể bị **ghi đè** dễ dàng bằng tham số truyền ở cuối lệnh `docker run <image> <command>`.
   - `ENTRYPOINT` định nghĩa tiến trình thực thi **cố định** của container (mọi tham số truyền thêm ở `docker run` sẽ được nối vào làm đối số cho `ENTRYPOINT`, chỉ ghi đè được khi dùng cờ `--entrypoint`). Khi dùng chung, `ENTRYPOINT` là lệnh chính còn `CMD` cung cấp đối số mặc định.

---

### Exercise 2.2: Build và chạy container `my-agent:develop`

Build từ thư mục gốc repo (do Dockerfile `COPY` đường dẫn tính từ gốc):

```bash
docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
docker run -d --name cp2-dev -p 8000:8000 my-agent:develop
```

Kết quả test thực tế (bản develop nhận `question` qua query string):

```text
$ curl -s -i http://localhost:8000/health
HTTP/1.1 200 OK
content-type: application/json

{"status":"ok","uptime_seconds":2.8,"container":true}

$ curl -s -i -X POST "http://localhost:8000/ask?question=What%20is%20Docker%3F"
HTTP/1.1 200 OK
content-type: application/json

{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

---

### Exercise 2.3: Multi-stage build và so sánh dung lượng image

Phân tích `02-docker/production/Dockerfile`:
- **Stage 1 (`builder` — `FROM python:3.11-slim AS builder`):** Cài build tools (`gcc`, `libpq-dev`) và cài toàn bộ Python packages vào `/root/.local` (`pip install --no-cache-dir --user -r requirements.txt`). Stage này không dùng để deploy.
- **Stage 2 (`runtime` — `FROM python:3.11-slim AS runtime`):** Bắt đầu từ image `slim` sạch, tạo non-root user `appuser`, chỉ `COPY --from=builder /root/.local /home/appuser/.local` cùng source code (`main.py`, `utils/mock_llm.py`), thêm `HEALTHCHECK` và chạy `uvicorn` với 2 worker dưới quyền `appuser`.
- **Tại sao image nhỏ hơn?** Thứ nhất, dùng base `python:3.11-slim` thay vì `python:3.11` đầy đủ. Thứ hai, toàn bộ compiler (`gcc`), thư viện header (`libpq-dev`), cache apt và công cụ build ở Stage 1 bị loại bỏ hoàn toàn khỏi image cuối cùng → vừa giảm dung lượng mạnh, vừa giảm bề mặt tấn công bảo mật.

**Kết quả đo thực tế bằng `docker images my-agent` và `docker image inspect`:**

```text
IMAGE               ID             DISK USAGE   CONTENT SIZE
my-agent:advanced   d0173598492a        240MB         57.4MB
my-agent:develop    3d45184d8b07       1.67GB          426MB
```

- **Develop (`my-agent:develop`):** `1.67 GB` (`1,667,788,323` bytes ≈ `1667.8 MB`)
- **Production (`my-agent:advanced`):** `240 MB` (`239,815,441` bytes ≈ `239.8 MB`)
- **Chênh lệch:** Giảm **85.6%** (`~1.43 GB`, nhỏ hơn ~7 lần; đạt sâu dưới ngưỡng `< 500 MB`).

---

### Exercise 2.4: Docker Compose Stack

#### Sơ đồ kiến trúc (`02-docker/production/docker-compose.yml`)

```text
Client (Host)
   │  HTTP :80 (HTTPS :443)
   ▼
┌──────────────────────────────────────────────────────────┐
│  Nginx (nginx:alpine) — Reverse Proxy & Rate Limit 10r/s │
│  Security headers: X-Frame-Options, nosniff, XSS         │
└───────────────────────────┬──────────────────────────────┘
                            │  bridge network: internal
                            │  proxy_pass http://agent:8000
                            ▼
┌──────────────────────────────────────────────────────────┐
│  Agent (FastAPI + uvicorn --workers 2, port 8000 nội bộ) │
│  depends_on: redis (healthy), qdrant (healthy)           │
└──────────────┬───────────────────────────┬───────────────┘
               │ redis://redis:6379/0      │ http://qdrant:6333
               ▼                           ▼
┌───────────────────────────┐  ┌───────────────────────────┐
│  Redis (redis:7-alpine)   │  │ Qdrant (qdrant:v1.9.0)    │
│  maxmemory 256mb (LRU)    │  │ Vector DB (RAG)           │
│  Volume: redis_data       │  │ Volume: qdrant_data       │
└───────────────────────────┘  └───────────────────────────┘
```

- **Các service được khởi động:** `nginx`, `agent`, `redis`, `qdrant` (4 service).
- **Cách giao tiếp:** Cả 4 service cùng nằm trong bridge network `internal` và gọi nhau bằng tên service qua Docker DNS (`agent:8000`, `redis:6379`, `qdrant:6333`). Chỉ `nginx` publish cổng `80`/`443` ra máy host; `agent`, `redis`, `qdrant` không mở cổng trực tiếp ra ngoài để đảm bảo cô lập bảo mật.

#### Kết quả chạy và test qua Nginx

Tạo `.env.local` trống và bật stack bằng `docker compose -p k5-day14-docker up -d --build`:

```text
$ docker compose -p k5-day14-docker ps
NAME                       IMAGE                   SERVICE   STATUS                            PORTS
k5-day14-docker-agent-1    k5-day14-docker-agent   agent     Up 2 seconds (health: starting)   8000/tcp
k5-day14-docker-nginx-1    nginx:alpine            nginx     Up 2 seconds                      0.0.0.0:80->80/tcp, 0.0.0.0:443->443/tcp
k5-day14-docker-qdrant-1   qdrant/qdrant:v1.9.0    qdrant    Up 12 seconds (healthy)           6333-6334/tcp
k5-day14-docker-redis-1    redis:7-alpine          redis     Up 12 seconds (healthy)           6379/tcp

$ curl -s -i http://localhost/health
HTTP/1.1 200 OK
Server: nginx
Content-Type: application/json
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
X-XSS-Protection: 1; mode=block

{"status":"ok","uptime_seconds":1.5,"version":"2.0.0","timestamp":"2026-11-26T08:09:17.449800"}

$ curl -s -i -X POST http://localhost/ask -H "Content-Type: application/json" -d '{"question": "Explain microservices"}'
HTTP/1.1 200 OK
Server: nginx
Content-Type: application/json
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
X-XSS-Protection: 1; mode=block

{"answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

Sau khi test xong đã dọn stack bằng `docker compose -p k5-day14-docker down -v`.

---

## Part 3: Cloud Deployment

### Exercise 3.1 / 3.2: Deploy Agent Part 6 lên Render

- **Platform chính:** Render (Docker Web Service từ `06-lab-complete/Dockerfile` + Render Key Value / Redis, gói Free)
- **Public URL:** https://day14-agent-nmquan.onrender.com
- **Kết quả tự kiểm CP6 (live trên Render):**
  - `GET /health` → `200` (`{"status":"ok","environment":"production","uptime_seconds":238.2}`)
  - `GET /ready` → `200` (`{"ready":true,"redis":"ok"}`)
  - `POST /ask` (không có `X-API-Key`) → `401` (`{"detail":"Invalid or missing API key. Provide header: X-API-Key"}`)
  - `POST /ask` (có `X-API-Key`) → `200` (minh chứng trong `screenshots/test.png`)
- **Screenshots:** `screenshots/dashboard.png`, `screenshots/running.png`, `screenshots/test.png` (chi tiết lệnh test và biến môi trường trong `DEPLOYMENT.md`).

### So sánh `railway.toml` vs `render.yaml` (Exercise 3.2)

| Tiêu chí | `railway.toml` (Railway) | `render.yaml` (Render Blueprint) |
|---|---|---|
| **Định dạng & phạm vi** | File **TOML**, cấu hình cho **1 service** riêng lẻ (`[build]`, `[deploy]`). | File **YAML** dạng **Infrastructure as Code (IaC)**, khai báo được **cả stack nhiều service** (`web`, `keyvalue`/Redis, `postgres`, `worker`) trong cùng một file. |
| **Cách build** | `[build]` với `builder = "DOCKERFILE"` và `dockerfilePath = "Dockerfile"`. | Trong `services[]` khai báo `type: web`, `runtime: docker`, `dockerfilePath: ./Dockerfile`, chọn rõ `plan: free`. |
| **Health check & Restart** | `healthcheckPath = "/health"`, `healthcheckTimeout`, `restartPolicyType = "ON_FAILURE"`, `restartPolicyMaxRetries`. | `healthCheckPath: /health` (Render tự quản lý restart và zero-downtime deploy theo health check). |
| **Quản lý biến môi trường & Secret** | Không khai báo env var trong `railway.toml`; đặt trực tiếp trên Dashboard hoặc qua CLI `railway variables set`. | Khai báo trực tiếp `envVars:` trong `render.yaml`; hỗ trợ `generateValue: true` (Render tự sinh secret ngẫu nhiên) và `sync: false` (nhập tay trên dashboard, không bao giờ hardcode secret vào Git). |
| **Vì sao khác nhau?** | Railway ưu tiên trải nghiệm nhanh cho từng service (`railway up` từ CLI hoặc auto-detect từ Git), cấu hình tối giản. Render định hướng Blueprint IaC để đồng bộ toàn bộ hạ tầng + danh sách env vars từ Git một cách tái lập (reproducible). |

### Exercise 3.3: Mô tả CI/CD Pipeline trên GCP Cloud Run

Dựa trên `03-cloud-deployment/production-cloud-run/cloudbuild.yaml` và `service.yaml`, pipeline CI/CD tự động chạy khi push code lên nhánh `main` đi qua 4 bước tuần tự (`waitFor`):
1. **Test (`test`):** Dùng image `python:3.11-slim`, cài `requirements.txt` + `pytest` và chạy `pytest tests/` — nếu fail thì dừng pipeline ngay, không build/deploy.
2. **Build (`build`):** Dùng `docker` build image gắn 2 tag (`$COMMIT_SHA` và `latest`), tận dụng `--cache-from=...:latest` để tăng tốc layer cache.
3. **Push (`push`):** Đẩy toàn bộ các tag của image vừa build lên Google Container Registry (`gcr.io/$PROJECT_ID/ai-agent`).
4. **Deploy (`deploy`):** Gọi `gcloud run deploy ai-agent` triển khai đúng image theo `$COMMIT_SHA` lên Cloud Run region `asia-southeast1` (512Mi RAM, 1 CPU, `min-instances=1` tránh cold start, `max-instances=10`, concurrency 80 trong `service.yaml`, nạp `OPENAI_API_KEY`/`AGENT_API_KEY` từ **Secret Manager**, kèm `livenessProbe` `/health` và `startupProbe` `/ready`).

---

## Part 4: API Security

### Exercise 4.1: API Key Authentication (`04-api-gateway/develop/app.py`)

**Trả lời câu hỏi:**
1. **API key được kiểm tra ở đâu?**
   - Kiểm tra trong dependency `verify_api_key(api_key: str = Security(api_key_header))` (`develop/app.py:39-54`), đọc header `X-API-Key` bằng `APIKeyHeader(name="X-API-Key", auto_error=False)` và so khớp với biến môi trường `AGENT_API_KEY`. Dependency này được gắn vào endpoint `/ask` thông qua `_key: str = Depends(verify_api_key)` (`develop/app.py:70`). Các endpoint `/`, `/health` vẫn để public để platform kiểm tra trạng thái.
2. **Điều gì xảy ra nếu thiếu hoặc sai key?**
   - Thiếu header `X-API-Key` → trả **`401 Unauthorized`** (`Missing API key...`).
   - Sai giá trị key → trả **`403 Forbidden`** (`Invalid API key.`). *(Lưu ý: ở Part 6 theo hợp đồng script chấm, cả thiếu lẫn sai key đều trả `401`).*
3. **Làm sao rotate (xoay vòng) API key mà không gây downtime?**
   - Hỗ trợ chấp nhận **nhiều key đồng thời** (ví dụ `AGENT_API_KEYS=old_key,new_key` trong env/Secret Manager): tạo `new_key`, cập nhật lên server chấp nhận cả hai key, chuyển lần lượt client sang `new_key`, kiểm tra log xác nhận không còn request dùng `old_key`, rồi gỡ `old_key` khỏi env và restart/reload.

**Kết quả test thực tế (`AGENT_API_KEY=secret-key-123 python app.py`):**

```text
# 1. Không có key → 401
$ curl -s -i -X POST http://localhost:8000/ask -H "Content-Type: application/json" -d '{"question": "Hello"}'
HTTP/1.1 401 Unauthorized
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}

# 2. Sai key → 403
$ curl -s -i -X POST http://localhost:8000/ask -H "X-API-Key: wrong-key" -H "Content-Type: application/json" -d '{"question": "Hello"}'
HTTP/1.1 403 Forbidden
content-type: application/json

{"detail":"Invalid API key."}

# 3. Đúng key → 200
$ curl -s -i -X POST http://localhost:8000/ask -H "X-API-Key: secret-key-123" -H "Content-Type: application/json" -d '{"question": "Hello"}'
HTTP/1.1 200 OK
content-type: application/json

{"question":"Hello","answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

---

### Exercise 4.2: JWT Authentication (`04-api-gateway/production/auth.py`)

**JWT Flow:**
1. Client gửi `username`/`password` tới `POST /auth/token` → `authenticate_user()` xác thực và `create_token()` ký JWT bằng `HS256` (`SECRET_KEY` từ env `JWT_SECRET`), chứa payload `sub` (username), `role`, `iat`, `exp` (hết hạn sau 60 phút).
2. Các request tiếp theo gửi header `Authorization: Bearer <token>`.
3. `verify_token()` dùng `jwt.decode()` xác minh chữ ký và hạn dùng (stateless, không cần truy vấn DB mỗi request): thiếu token hoặc hết hạn → `401`, token không hợp lệ → `403`, hợp lệ → trả về `{"username", "role"}`.

**Kết quả test thực tế (`student` / `demo123`, đã che token):**

```text
# Không có JWT → 401
$ curl -s -i -X POST http://localhost:8000/ask -H "Content-Type: application/json" -d '{"question": "Explain JWT"}'
HTTP/1.1 401 Unauthorized
www-authenticate: Bearer
x-content-type-options: nosniff
x-frame-options: DENY
x-xss-protection: 1; mode=block

{"detail":"Authentication required. Include: Authorization: Bearer <token>"}

# Lấy token từ POST /auth/token (student/demo123):
Token received: eyJhbGciOiJI...<REDACTED>

# Gọi /ask với Bearer token → 200
$ curl -s -i -X POST http://localhost:8000/ask -H "Authorization: Bearer eyJhbGciOiJI...<REDACTED>" \
    -H "Content-Type: application/json" -d '{"question": "Explain JWT"}'
HTTP/1.1 200 OK
x-content-type-options: nosniff
x-frame-options: DENY

{"question":"Explain JWT","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé.","usage":{"requests_remaining":9,"budget_remaining_usd":1.6e-05}}
```

---

### Exercise 4.3: Rate Limiting (`04-api-gateway/production/rate_limiter.py`)

**Trả lời câu hỏi:**
1. **Algorithm nào được dùng?**
   - **Sliding Window** (cửa sổ trượt 60 giây): lưu timestamp của các request gần nhất trong một `deque` theo từng `user_id` (`self._windows[user_id]`). Mỗi lần check sẽ loại bỏ các timestamp cũ hơn `now - 60` từ đầu hàng đợi (`popleft()`), rồi đếm `len(window)`.
2. **Limit là bao nhiêu requests/phút?**
   - `user` (như `student`): **10 requests/phút** (`rate_limiter_user`).
   - `admin` (như `teacher`): **100 requests/phút** (`rate_limiter_admin`).
3. **Làm sao bypass hoặc phân tầng limit cho admin?**
   - Trong `production/app.py:141`, server kiểm tra `role` giải mã từ JWT: `limiter = rate_limiter_admin if role == "admin" else rate_limiter_user` (hoặc nếu muốn bypass hoàn toàn cho admin thì bỏ qua bước `limiter.check()` khi `role == "admin"`).

**Kết quả test thực tế (sau 1 request ở 4.2, gửi tiếp 12 request bằng token `student`):**

```text
Request 1 -> HTTP 200
Request 2 -> HTTP 200
Request 3 -> HTTP 200
Request 4 -> HTTP 200
Request 5 -> HTTP 200
Request 6 -> HTTP 200
Request 7 -> HTTP 200
Request 8 -> HTTP 200
Request 9 -> HTTP 200
Request 10 -> HTTP 429
Request 11 -> HTTP 429
Request 12 -> HTTP 429

# Chi tiết curl -i khi chạm giới hạn (429):
HTTP/1.1 429 Too Many Requests
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
x-ratelimit-reset: 1795680799
retry-after: 59
content-type: application/json

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

---

### Exercise 4.4: Cost Guard (`04-api-gateway/production/cost_guard.py`)

- **Cơ chế trong `cost_guard.py`:** Tính chi phí USD theo số `input_tokens` và `output_tokens` (`PRICE_PER_1K_INPUT_TOKENS = 0.00015`, `PRICE_PER_1K_OUTPUT_TOKENS = 0.0006`). Trước mỗi lần gọi LLM, `check_budget(username)` kiểm tra cả ngân sách tổng (`$10/ngày` → vượt trả `503`) lẫn ngân sách theo user (`$1/ngày` → vượt trả `402 Payment Required`), đồng thời cảnh báo ở mức `80%`. Sau khi gọi LLM, `record_usage()` cộng dồn token và chi phí.
  - Kết quả kiểm tra `/me/usage` sau 10 request: `{"user_id":"student","date":"2026-11-26","requests":10,"input_tokens":40,"output_tokens":292,"cost_usd":0.000181,"budget_usd":1.0,"budget_remaining_usd":0.999819}`.
- **Cách triển khai cho production (stateless với Redis):**
  - Không lưu trong `dict` RAM (mất khi restart và sai lệch khi chạy nhiều worker/instance).
  - Lưu vào Redis theo key `budget:{user_id}:{YYYY-MM}` (hoặc theo ngày `YYYY-MM-DD`): trước khi gọi LLM đọc `float(r.get(key) or 0)` so với ngưỡng (`$10/tháng` hoặc `DAILY_BUDGET_USD`), nếu vượt thì raise `402`; sau khi gọi LLM cập nhật atomic bằng `r.incrbyfloat(key, cost)` và đặt TTL bằng `r.expire(key, 32 * 24 * 3600)` để tự động reset sang chu kỳ mới.
- **Tại sao cần cả Rate Limit lẫn Cost Guard?**
  - **Rate limit bảo vệ tốc độ/hạ tầng** (chống spam/DDoS làm nghẽn server trong ngắn hạn, trả `429`), nhưng không ngăn được việc user gửi request đều đặn với prompt rất dài hoặc dùng model đắt tiền trong nhiều giờ.
  - **Cost guard bảo vệ tiền/ngân sách** (chặn bill LLM phình to ngoài kiểm soát theo ngày/tháng, trả `402`), nhưng nếu không có rate limit thì kẻ tấn công vẫn có thể xả hàng nghìn request đồng thời làm sập server trước khi cost vượt ngưỡng. Vì vậy production bắt buộc cần cả hai lớp bảo vệ.

---

## Part 5: Scaling & Reliability

### Exercise 5.1: Health Check (`/health`) vs Readiness Check (`/ready`)

- **`GET /health` (Liveness probe):** Kiểm tra *process còn sống không?* Platform (Railway, Render, Kubernetes) gọi định kỳ; nếu trả non-200 hoặc timeout thì tự **restart container**. Vì vậy `/health` chỉ nên kiểm tra tình trạng sống của bản thân process (không nên fail theo dependency ngoài như Redis, tránh vòng lặp restart vô ích khi Redis đang bảo trì).
- **`GET /ready` (Readiness probe):** Kiểm tra *instance đã sẵn sàng nhận traffic chưa?* Load balancer gọi định kỳ; nếu trả `503 Service Unavailable` (khi đang khởi động load model, đang shutdown `_is_ready = False`, hoặc mất kết nối Redis/DB) thì load balancer **ngừng chuyển request mới** vào instance đó mà không kill container.

**Kết quả test thực tế (`05-scaling-reliability/develop/app.py`):**

```text
$ curl -s -i http://localhost:8000/health
HTTP/1.1 200 OK
{"status":"ok","uptime_seconds":1.7,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T08:14:37.937177+00:00","checks":{"memory":{"status":"ok","used_percent":15.3}}}

$ curl -s -i http://localhost:8000/ready
HTTP/1.1 200 OK
{"ready":true,"in_flight_requests":1}
```

---

### Exercise 5.2: Graceful Shutdown (`SIGTERM`)

**Cơ chế trong `05-scaling-reliability/develop/app.py`:**
- Middleware `track_requests` đếm `_in_flight_requests`.
- Khi orchestrator gửi `SIGTERM` (lúc rolling deploy hoặc scale down), `uvicorn` (cấu hình `timeout_graceful_shutdown=30`) ngừng nhận kết nối mới và gọi phần shutdown của `lifespan`: đặt `_is_ready = False` (để `/ready` trả `503`), chờ các request đang xử lý hoàn tất rồi mới thoát sạch với exit code `0`.

**Kết quả test thực tế (gửi 2 request song song vào `/ask` có delay ~3s, sau 0.5s gửi `kill -SIGTERM`):**

```text
Request 1 result: {"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."} [HTTP 200]
Request 2 result: {"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."} [HTTP 200]

# Log server:
INFO:     Shutting down
INFO:     127.0.0.1:38740 - "POST /ask?question=hello1 HTTP/1.1" 200 OK
INFO:     127.0.0.1:38738 - "POST /ask?question=hello2 HTTP/1.1" 200 OK
INFO:     Waiting for application shutdown.
2026-11-26 15:14:44,100 INFO 🔄 Graceful shutdown initiated...
2026-11-26 15:14:44,100 INFO ✅ Shutdown complete
INFO:     Application shutdown complete.
INFO:     Finished server process [2310]
2026-11-26 15:14:44,100 INFO Received signal 15 — uvicorn will handle graceful shutdown
```

→ Cả 2 request đang chạy đều hoàn thành trả về `200 OK`, không bị cắt kết nối giữa chừng.

---

### Exercise 5.3: Stateless Design

- **Vì sao lưu state trong RAM bị hỏng khi scale ngang nhiều instance?**
  - Mỗi container/instance có vùng nhớ RAM riêng biệt. Khi Nginx load balancer phân tán round-robin, request 1 của user vào `Instance 1` (lưu lịch sử chat trong RAM của `Instance 1`), request 2 lại vào `Instance 2` → `Instance 2` không thấy lịch sử cũ, gây mất ngữ cảnh hoặc lỗi phiên. Ngoài ra khi instance restart/deploy mới, toàn bộ state trong RAM bị mất sạch.
- **Giải pháp trong `05-scaling-reliability/production/app.py`:**
  - Chuyển toàn bộ session & conversation history sang **Redis** dùng chung (`session:{session_id}` với `setex` TTL 3600 giây, giữ tối đa 20 messages). Nhờ đó mọi instance đều đọc/ghi được cùng một state và có thể scale lên/xuống hoặc thay thế tự do.

---

### Exercise 5.4 & 5.5: Load Balancing (`--scale agent=3`) & Test Stateless

Chạy stack trong `05-scaling-reliability/production/` (tạo `.env.local`, cổng `8080`, endpoint `POST /chat`):

```bash
docker compose -p k5-day14-scaling up -d --build --scale agent=3
docker compose -p k5-day14-scaling ps
python test_stateless.py
docker compose -p k5-day14-scaling down -v
```

**Trạng thái 5 container đang chạy (`3 agent + 1 redis + 1 nginx`):**

```text
NAME                       IMAGE                    SERVICE   STATUS                            PORTS
k5-day14-scaling-agent-1   k5-day14-scaling-agent   agent     Up 2 seconds (health: starting)   8000/tcp
k5-day14-scaling-agent-2   k5-day14-scaling-agent   agent     Up 2 seconds (health: starting)   8000/tcp
k5-day14-scaling-agent-3   k5-day14-scaling-agent   agent     Up 2 seconds (health: starting)   8000/tcp
k5-day14-scaling-nginx-1   nginx:alpine             nginx     Up 2 seconds                      0.0.0.0:8080->80/tcp
k5-day14-scaling-redis-1   redis:7-alpine           redis     Up 13 seconds (healthy)           6379/tcp
```

**Kết quả thực tế chạy `python test_stateless.py`:**

```text
============================================================
Stateless Scaling Demo
============================================================

Session ID: 8f15bbe4-680f-4a57-a48d-a641182377ac

Request 1: [instance-41ca90]  Q: What is Docker?
Request 2: [instance-bba9ef]  Q: Why do we need containers?
Request 3: [instance-02063a]  Q: What is Kubernetes?
Request 4: [instance-41ca90]  Q: How does load balancing work?
Request 5: [instance-bba9ef]  Q: What is Redis used for?

------------------------------------------------------------
Total requests: 5
Instances used: {'instance-bba9ef', 'instance-02063a', 'instance-41ca90'}
✅ All requests served despite different instances!

--- Conversation History ---
Total messages: 10
✅ Session history preserved across all instances via Redis!
```

**Giải thích kết quả:** 5 request thuộc cùng một `session_id` được Nginx chia đều round-robin sang cả **3 instance khác nhau** (`instance-41ca90`, `instance-bba9ef`, `instance-02063a`), nhưng khi gọi `GET /chat/{session_id}/history`, toàn bộ **10 messages (5 user + 5 assistant)** vẫn còn nguyên vẹn vì toàn bộ lịch sử được lưu tập trung trong Redis. Đã dọn stack sạch bằng `docker compose -p k5-day14-scaling down -v`.

---

## Part 6: Final Project — Kết quả `check_production_ready.py`

Chạy chế độ đầy đủ (có Redis + Docker build/run/stop) trong WSL2 Ubuntu (`os.name == posix`, Python 3.11.18):

```text
================================================================
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

Một số chỉ số đo thực tế từ script chấm:
- Docker image multi-stage (`python:3.11-slim`, non-root `appuser`, `HEALTHCHECK`): **238 MB** (build 23s).
- Graceful shutdown: `SIGTERM` khi đang có request vẫn trả `200`, `docker stop` thoát với **exit code 0 trong 0.7s**.
- Rate limit: `429` sau đúng 5 request (`RATE_LIMIT_PER_MINUTE=5`), giữ nguyên trạng thái `429` sau khi restart agent nhờ lưu sorted set trong Redis.
- Readiness: `/health` luôn `200`, `/ready` trả `503` khi Redis mất kết nối.
- Structured logging: **17 dòng JSON hợp lệ**, 0 dòng lỗi định dạng.

---

## AI Log

| Phần | Nội dung đã hỏi AI | Nhận được gì | Tự kiểm tra & xác minh |
|---|---|---|---|
| Setup (CP0) | Kiểm tra môi trường Windows/WSL2/Docker và tạo môi trường Python 3.11 tách biệt bằng `uv` trong WSL2 | Phát hiện Docker Desktop chưa bật WSL Integration cho Ubuntu và `VIN_env` trên Windows có `os.name=nt`; hướng dẫn bật WSL Integration và cài `~/day14-venv` (Python 3.11.18) | Tự bật WSL Integration trong Docker Desktop, xác minh `os.name == posix`, `docker run --rm hello-world` và import thành công các thư viện |
| Part 1 (CP1) | Đọc đối chiếu `develop/app.py` với `production/app.py` + `config.py`, chạy thử cả hai bản trên WSL2 và tổng hợp bảng so sánh | Danh sách 7 anti-pattern kèm số dòng code và bảng so sánh theo 12-Factor App | Chạy thực tế cả `develop` và `production` trong WSL2, tự gọi `curl` kiểm tra `/`, `/ask`, `/health`, `/ready` và đối chiếu log thực tế |
| Part 2 (CP2) | Giải thích 4 câu hỏi Dockerfile, multi-stage build và vẽ sơ đồ kiến trúc Docker Compose | Phần giải thích khái niệm layer cache, CMD/ENTRYPOINT, multi-stage và sơ đồ 4 service | Tự build `my-agent:develop` (`1.67 GB`) và `my-agent:advanced` (`240 MB`, giảm `85.6%`), chạy stack `k5-day14-docker`, test `curl` qua Nginx và dọn container sạch |
| Part 4 (CP3) | Đọc đối chiếu `04-api-gateway/develop` và `production`, chạy test API key, JWT, rate limit và tóm tắt thiết kế Cost Guard Redis | Giải thích JWT flow, Sliding Window rate limit, Redis Cost Guard và lý do cần cả hai lớp bảo vệ | Tự chạy cả 2 server trên WSL2, xác minh mã HTTP thực tế `401`, `403`, `200`, `429` (sau 10 req/phút) và `/me/usage` (đã che JWT token) |
| Part 5 (CP4) | Phân tích liveness/readiness, graceful shutdown, thiết kế stateless và chạy demo `scale=3` với `test_stateless.py` | Giải thích `/health` vs `/ready`, cơ chế `SIGTERM`, lý do cần Redis cho multi-instance | Tự chạy test gửi 2 request song song + `kill -SIGTERM` (cả 2 trả `200 OK`), chạy `docker compose -p k5-day14-scaling up --scale agent=3` và `test_stateless.py` xác nhận 3 instance dùng chung 10 messages trong Redis |
| Part 6 (CP5) | Hoàn thiện toàn bộ 12 tiêu chí TODO trong `06-lab-complete/` (`config.py`, `redis_client.py`, `auth.py`, `rate_limiter.py`, `cost_guard.py`, `main.py`, `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.env.example`, `railway.toml`, `render.yaml`) | Code hoàn chỉnh chuẩn 12-Factor, Redis sliding window, Cost guard, JSON logging, multi-stage Dockerfile non-root, deploy config | Chạy `python check_production_ready.py` chế độ đầy đủ (có Docker) trong WSL2 đạt **`PASS 12/12` (43/43 checks passed, image 238 MB, `docker stop` 0.7s)**; không sửa `check_production_ready.py` |
| Part 3 (CP6) | Hướng dẫn cấu hình deploy `06-lab-complete/` lên Render Free (Docker Web Service + Key Value Redis), so sánh `railway.toml` vs `render.yaml` và phân tích pipeline Cloud Run | Cấu hình Render, bảng so sánh IaC, mô tả 4 bước `cloudbuild.yaml`/`service.yaml`, tạo `DEPLOYMENT.md` | Tự tạo Redis + Web Service trên Render (`https://day14-agent-nmquan.onrender.com`), tự kiểm `/health` (`200`), `/ready` (`200`, `redis: ok`), `/ask` không key (`401`) và có key (`200`) |
| Part 7 Bước 1 (CP7) | Thêm metric `agent_question_length_chars`, sửa `KNOWLEDGE_BASE` trong `mock_llm.py`, viết `.github/workflows/eval.yml` và tổng hợp báo cáo | Hướng dẫn sửa 2 câu fail (`security-02`, `scaling-03`), CI quality gate, giải thích percentile/tail latency | Tự chạy đủ 7 load test + 3 eval trên WSL2 (`eval_v2_fixed.json` đạt `23/23 = 100%`, 0 regression, `PASS`), đối chiếu 100% số liệu giữa JSON và `BENCHMARK_REPORT.md` |
| Part 7 Bước 2 (CP8) | Sửa lỗi thiếu `PYTHONUSERBASE` trong `production/Dockerfile`, chạy stack Observability, Locust `scale=1` vs `scale=3`, thí nghiệm phá hệ thống và hoàn thiện `BENCHMARK_REPORT.md` | Giải thích PromQL, nguyên nhân lỗi 504 không hiện trên metric agent, phân tích scale 1 vs 3 và thiết kế alert | Tự chạy `promtool test rules` (`SUCCESS`), Locust `scale=1` & `scale=3`, đo thời gian 4/4 alert `FIRING` (`40s`/`84s`/`144s`/`~184s`), tự chụp đủ 7 ảnh vào `screenshots/` và đối chiếu khớp 100% CSV/JSON |
