# Deployment Information — Day 14

## Public URL
https://day14-agent-nmquan.onrender.com

## Platform
Render (Docker Web Service + Render Key Value / Redis, gói Free, region Oregon)

## Test Commands

Đặt biến môi trường tạm trên terminal trước khi chạy (không commit key thật vào repo):

```bash
export BASE="https://day14-agent-nmquan.onrender.com"
export AGENT_API_KEY="<YOUR_AGENT_API_KEY>"
```

### 4 lệnh tự kiểm chuẩn CP6 (chỉ in mã HTTP, không lộ key)

```bash
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"
# Expected: 200

curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"
# Expected: 200

curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' \
  -d '{"question":"Hello"}'
# Expected: 401

curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H 'Content-Type: application/json' \
  -H "X-API-Key: $AGENT_API_KEY" \
  -d '{"question":"Hello"}'
# Expected: 200
```

### Health & Readiness Check (xem JSON)

```bash
curl -sS "$BASE/health"
# {"status":"ok","environment":"production","uptime_seconds":...}

curl -sS "$BASE/ready"
# {"ready":true,"redis":"ok"}
```

### API Test (có API Key)

```bash
curl -sS -X POST "$BASE/ask" \
  -H "X-API-Key: $AGENT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test", "question": "What is deployment?"}'
```

## Environment Variables Set (trên Render Dashboard — không ghi trong code)
- `PORT` *(Render tự inject: `10000`)*
- `ENVIRONMENT` (`production`)
- `REDIS_URL` *(Internal Key Value URL của Render Redis)*
- `AGENT_API_KEY` *(secret sinh ngẫu nhiên trên Render Dashboard)*
- `RATE_LIMIT_PER_MINUTE` (`10`)
- `DAILY_BUDGET_USD` (`1.0`)

## Screenshots
- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)
