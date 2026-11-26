# Benchmark & Observability Report — Day 14

> Mọi con số dưới đây được lấy trực tiếp từ các file JSON trong `reports/`, CSV trong `benchmark-results/` và ảnh chụp thật trong `screenshots/`.

**Họ tên:** Nguyen Manh Quan (MSSV: 2A202603776)
**Ngày chạy:** 2026-11-26
**Môi trường:** Windows + WSL2 Ubuntu 26.04.1 LTS (Python 3.11.18, `os.name = posix`), Docker Desktop 29.8.1 / Docker Compose v5.5.1

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | < 500 ms | Đảm bảo 95% người dùng nhận câu trả lời trong nửa giây, kiểm soát tail latency thay vì bị che giấu bởi trung bình (average). |
| Error rate `/ask` | < 2.0 % | Cho phép error budget 2% để chịu lỗi upstream LLM ngẫu nhiên (~1%) mà không gây gián đoạn trải nghiệm diện rộng. |
| Accuracy trên golden dataset | ≥ 85 % (mục tiêu sau sửa KB: 100%) | Đảm bảo chất lượng câu trả lời không suy giảm khi cập nhật prompt/model/retrieval và chặn mọi regression qua quality gate trong CI. |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2, 300 requests/mức, `MOCK_SLOW_RATE=0.03`)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 3.85 | 191.8 | 223.3 | 1705.2 | 0.67% | PASS |
| 10 | 31.51 | 191.5 | 1661.7 | 1712.8 | 0.67% | FAIL |
| 50 | 161.87 | 194.9 | 225.1 | 243.6 | 0.67% | PASS |
| 100 | 73.78 | 278.5 | 2146.2 | 2393.9 | 0.67% | FAIL |

*(Khớp tuyệt đối với `reports/load_v2_c1.json`, `load_v2_c10.json`, `load_v2_c50.json`, `load_v2_c100.json`.)*

**Nhận xét:** RPS **không tăng tuyến tính** theo concurrency. Từ concurrency 1 → 10 → 50, vì `mock_llm.generate` là async I/O-bound (`asyncio.sleep`), event loop xử lý song song tốt nên RPS tăng mạnh từ `3.85` → `31.51` → `161.87 req/s`. Tuy nhiên khi tăng lên concurrency `100`, 1 process uvicorn đơn lẻ và hàng đợi kết nối bắt đầu bão hòa (saturation), đồng thời các request rơi vào nhóm chậm (~1.7s) giữ slot lâu và tạo hiệu ứng hàng đợi, khiến RPS giảm mạnh xuống `73.78 req/s`, p50 tăng lên `278.5 ms` và p95/p99 vọt lên `2146.2 ms / 2393.9 ms` (vi phạm SLO). *(Ở mức `c=10`, do ngẫu nhiên có >5% số mẫu trong 300 request rơi vào nhánh slow ~1.7s nên p95 nhảy lên `1661.7 ms`, trong khi p50 vẫn chỉ `191.5 ms`.)*

### 2.2 Tail latency (agent v2, 300 requests, `concurrency=20`)

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 189.1 | 216.0 | 224.1 |
| 0.03 (mặc định) | 233.7 | 221.6 | 1678.8 |
| 0.1 | 360.8 | 1697.1 | 1713.3 |

*(Khớp tuyệt đối với `reports/load_v2_slow_0.json`, `load_v2_slow_0.03.json`, `load_v2_slow_0.1.json`.)*

**Nhận xét:** **p99** (và tiếp theo là **p95**) là chỉ số nhạy nhất với request chậm bất thường:
- Khi `MOCK_SLOW_RATE` tăng từ `0` lên `0.03` (3% request chậm), `avg` chỉ tăng nhẹ từ `189.1 ms` lên `233.7 ms` (+44.6 ms) nhưng `p99` nhảy vọt hơn **7 lần** từ `224.1 ms` lên `1678.8 ms`.
- Khi `MOCK_SLOW_RATE = 0.1` (10% > 5%), cả `p95` (`1697.1 ms`) lẫn `p99` (`1713.3 ms`) đều vọt gần 1.7 giây (vi phạm SLO 500 ms), trong khi `avg` chỉ là `360.8 ms` (vẫn trông có vẻ "dưới 500 ms").
- Vì vậy **SLO bắt buộc đặt theo percentile (p95/p99)** thay vì average, vì average che giấu trải nghiệm rất tệ của nhóm người dùng ở đuôi phân phối (tail latency).

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | 100.0% (23/23) |
| Avg tokens / câu | 56.4 | 109.0 | 113.8 |
| Tổng cost (USD) | 0.000394 | 0.000760 | 0.000792 |
| Cost / câu đúng (USD) | 0.00039435 | 0.00003619 | 0.00003443 |
| Quality gate | FAIL | PASS | PASS |

*(Khớp tuyệt đối với `reports/eval_v1.json`, `reports/eval_v2.json`, `reports/eval_v2_fixed.json`.)*

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm entry kích hoạt bởi `["jwt"]` vào `KNOWLEDGE_BASE` trong `develop/utils/mock_llm.py` (và đồng bộ sang `production/utils/mock_llm.py`) giải thích sự khác nhau giữa API key và JWT (token có chữ ký số, chứa thông tin user và thời điểm hết hạn). |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm entry kích hoạt bởi `["hpa", "kubernetes", "autoscal"]` vào `KNOWLEDGE_BASE` giải thích Kubernetes HPA tự động scale pod dựa trên CPU, memory hoặc custom metrics (RPS, độ dài hàng đợi). |

- Sau khi khởi động lại agent v2 và chạy `python eval/run_eval.py --url http://localhost:8002 --min-accuracy 1.0 --baseline reports/eval_v2.json --out reports/eval_v2_fixed.json`: đạt **23/23 (100.0%)**, **+2 câu cải thiện**, **0 regression**, **`Quality gate: ✅ PASS`**.

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**
- Agent v2 thêm bước retrieval (RAG) và đưa tài liệu vào prompt nên **tốn gần gấp đôi token/câu** (`109.0`–`113.8` vs `56.4`), **tổng chi phí tăng gần gấp đôi** (`$0.000792` vs `$0.000394`), và **latency p95 tăng thêm ~23–32 ms** (`211.3`–`220.2 ms` vs `188.5 ms`).
- Tuy nhiên độ chính xác tăng vượt trội từ **4.3% → 91.3% → 100%**. Nếu xét chỉ số **`cost / câu đúng`**, agent v2 sau sửa KB chỉ tốn **`$0.00003443/câu đúng`**, tức là **rẻ hơn ~11.5 lần** so với v1 (`$0.00039435/câu đúng`). Đây là sự đánh đổi hoàn toàn xứng đáng.

**Quality gate trong CI/CD (Exercise 7.3):**
- Đã kiểm chứng chạy `python eval/run_eval.py --url http://localhost:8001 --baseline reports/eval_v2.json` trả về **`exit code = 1`** (do accuracy thấp hơn ngưỡng và có regression so với baseline).
- Đã tạo GitHub Actions workflow [`.github/workflows/eval.yml`](.github/workflows/eval.yml) chạy tự động trên mỗi `pull_request` vào `main`: khởi động agent v2 và chạy `python eval/run_eval.py --url http://localhost:8000 --min-accuracy 0.85`. Khi `run_eval.py` trả exit code `1`, CI job sẽ fail và branch protection rule chặn không cho merge PR bị suy giảm chất lượng.

---

## 4. Observability stack (production)

### 4.1 Screenshot & Quan sát Dashboard (Exercise 7.4)

- [x] Dashboard Grafana khi đang có tải (`screenshots/grafana-dashboard.png`)
- [x] Một trace chậm trong Jaeger (`screenshots/jaeger-slow-trace.png`)
- [x] Một trace lỗi trong Jaeger (`screenshots/jaeger-error-trace.png`)
- [x] Trang Alerts của Prometheus với **4/4 alert đang `FIRING`** (`screenshots/prometheus-alert-firing.png`)

**Trả lời câu hỏi Exercise 7.4 (số liệu đo thực tế từ Grafana & Prometheus trong cửa sổ 5 phút có tải):**
1. **p95 và avg đang là bao nhiêu? Khoảng cách giữa chúng nói lên điều gì?**
   - Trên Grafana (`screenshots/grafana-dashboard.png`) và Prometheus: **`p95 = 292.50 ms`** (`292.79 ms` trên cửa sổ 5m) trong khi **`avg = 231.09 ms`**, còn **`p99 ≈ 1700–1800 ms`** (đường xanh trên đồ thị *Latency /ask — p50 / p95 / p99* vượt hẳn vạch đỏ 1s). Khoảng cách giữa `avg`/`p50` (~190–231 ms) và `p99` (~1.7 s) thể hiện rõ **tail latency**: đa số người dùng nhận phản hồi nhanh, nhưng ~3% request bị chậm gần 2 giây.
2. **Panel "Requests/s theo instance": Nginx có chia đều traffic cho 3 instance không?**
   - **Có.** Trên đồ thị *Requests/s theo instance*, ba đường `172.19.0.4:8000`, `172.19.0.8:8000` và `172.19.0.9:8000` chồng khít nhau (cùng đạt ~`20 req/s` mỗi instance trong đợt 100 users và ~`6.5 req/s` mỗi instance trong đợt 30 users), chứng minh Nginx phân tải round-robin rất đều nhờ Docker DNS service discovery.
3. **Vì sao `input tokens/s` lớn hơn `output tokens/s`?**
   - Prometheus đo được **`input = 2879.74 tokens/s`** so với **`output = 1508.27 tokens/s`** (gần gấp đôi). Nguyên nhân là agent `v2` (RAG) luôn ghép **system prompt + đoạn tài liệu retrieve được + câu hỏi người dùng** vào prompt đầu vào, trong khi câu trả lời đầu ra ngắn gọn hơn.
4. **`curl -i http://localhost:8080/metrics` trả về gì? Vì sao?**
   - Trả về **`HTTP/1.1 404 Not Found`** (từ Nginx `nginx/1.28.3`). Lý do: Nginx chủ động chặn `/metrics` từ bên ngoài internet vì endpoint này chỉ dành cho Prometheus scrape trong mạng nội bộ (`obs_net`), tránh để lộ thông tin nội bộ (version, lưu lượng, chi phí, lỗi) hoặc bị lạm dụng DoS vào endpoint scrape.

### 4.2 Thí nghiệm "phá hệ thống" & Alert rules (Exercise 7.6)

- Đã chạy unit test alert rules: `promtool test rules /p/alert_rules_test.yml` → **`SUCCESS`**.
- Kết quả thực nghiệm đo thời gian thực từ lúc áp dụng lỗi đến lúc alert chuyển **`FIRING`** (xem ảnh `screenshots/prometheus-alert-firing.png` ghi nhận cả 4 alert cùng `FIRING`):

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` (`for: 1m`, > 5%) | **84 giây** (~1 phút 24 giây) | *Error rate* (chuyển đỏ ~20%), *Requests/s theo status code* (`503` tăng mạnh) |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` (`for: 2m`, > 1s) | **144 giây** (~2 phút 24 giây) | *Latency p95* (chuyển đỏ ~1.9–2.0 s), *Latency /ask — p50/p95/p99* |
| C | `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` (`for: 2m`, > $2/giờ) | **~184 giây** (~3 phút 04 giây; `pending` ở `+64s` + `for: 2m`) | *Cost burn rate (USD/giờ)* vượt mạnh ngưỡng đỏ $2/giờ, *LLM cost (1h)* |
| D | `docker pause k5-day14-observability-agent-3` | `AgentInstanceDown` (`for: 30s`, `up == 0`) | **40 giây** | *Instances up* giảm từ 3 → 2; Locust ghi nhận **14 lỗi `504 Gateway Time-out`** từ Nginx nhưng panel *Error rate* của agent không đếm các lỗi 504 này |
| E | `AGENT_VERSION=v1` | **Không có alert nào firing** | Không firing | *Retrieval hit ratio* tụt về 0%, *Tokens/s* giảm, bảng *Phiên bản đang chạy* đổi sang `v1` |

**Phân tích thí nghiệm D & E:**
- **Vì sao lỗi `504 Gateway Time-out` (14 request ở thí nghiệm D) không hiện trên metric Error rate của agent?** Vì container bị `pause` (treo, vẫn còn trong DNS nên Nginx vẫn đẩy request tới và Prometheus thấy `up == 0`). Request bị timeout ngay tại Nginx (`proxy_read_timeout`) trước khi agent kịp xử lý xong và ghi nhận `http_requests_total`. Do đó trong production cần kết hợp giám sát cả ở tầng **Load Balancer / Nginx** và **synthetic probes** từ bên ngoài, không chỉ dựa vào metric nội bộ của service.
- **Thí nghiệm E (`AGENT_VERSION=v1`) không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**
  - Observability hạ tầng (4 Golden Signals) chỉ đo tốc độ, lưu lượng, lỗi HTTP và tài nguyên — khi chuyển sang `v1`, latency thậm chí nhanh hơn và error rate vẫn xanh dù chất lượng câu trả lời tụt từ 100% xuống 4.3%.
  - Để phát hiện sự cố chất lượng trong production cần kết hợp:
    1. **Offline Eval Quality Gate trong CI/CD** (như `.github/workflows/eval.yml` chạy `run_eval.py` trên golden dataset, chặn merge/deploy khi accuracy giảm hoặc có regression).
    2. **Giám sát metric chất lượng đặc thù RAG/LLM** (ví dụ đặt alert khi `retrieval_hit_ratio` giảm bất thường hoặc phân bố độ dài câu trả lời thay đổi đột ngột).
    3. **Online Evaluation / Sampling LLM-as-a-Judge** chấm điểm định kỳ một tỉ lệ traffic thật (vd 5–10%) và theo dõi **tín hiệu phản hồi người dùng** (thumbs up/down, tỷ lệ hỏi lại/retry).

### 4.3 Debug bằng trace (Exercise 7.5)

Chọn trace chậm nhất tìm được trong Jaeger (`screenshots/jaeger-slow-trace.png`):

- `trace_id`: `daa50dd7b561930eaebc7e3385c08daa`
- Tổng thời gian (`POST /ask`): **1717.4 ms** (~1.7 s)
- Span chiếm nhiều thời gian nhất: **`chat mock-llm-small`** (**1698.6 ms**, chiếm **98.9%** tổng thời gian; `agent.retrieve_context` chỉ mất **16.7 ms** ≈ 1.0%) → nút thắt nằm ở lời gọi LLM upstream, không phải code FastAPI hay retrieval.
- Dòng log JSON tương ứng (`docker compose -p k5-day14-observability logs --no-log-prefix agent | grep daa50dd7b561930eaebc7e3385c08daa`):

```json
{"ts": "2026-11-26T09:11:52.974956+00:00", "level": "INFO", "service": "observable-agent", "instance": "da69fa361d67", "event": "llm_call", "trace_id": "daa50dd7b561930eaebc7e3385c08daa", "span_id": "37d9b55c867b84f7", "request_id": "6d97be273163", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 95, "output_tokens": 55, "cost_usd": 4.7e-05, "llm_ms": 1698.6}
{"ts": "2026-11-26T09:11:52.975249+00:00", "level": "INFO", "service": "observable-agent", "instance": "da69fa361d67", "event": "http_request", "trace_id": "daa50dd7b561930eaebc7e3385c08daa", "span_id": "37d9b55c867b84f7", "request_id": "6d97be273163", "method": "POST", "route": "/ask", "status": 200, "ms": 1717.4}
```

Trace lỗi (`screenshots/jaeger-error-trace.png`):
- `trace_id`: `f621fbbf6567362135e31688215f300a` (`span_id`: `c97f910d8c9dba85`, HTTP `503`, tổng `106 ms`), log tương ứng:

```json
{"ts": "2026-11-26T09:03:08.673848+00:00", "level": "INFO", "service": "observable-agent", "instance": "da69fa361d67", "event": "llm_error", "trace_id": "f621fbbf6567362135e31688215f300a", "span_id": "c97f910d8c9dba85", "request_id": "ede8c557ccde", "error": "Upstream LLM error: 503 Service Unavailable (mock)"}
```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

Số liệu trích nguyên bản từ `benchmark-results/scale_1_stats.csv` và `benchmark-results/scale_3_stats.csv` (dòng `POST /ask` và `Aggregated`):

| Số instance | Endpoint | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|---|
| **1** | `POST /ask` | 59.96 | 190 | 220 | 1700 | 76 / 7173 (1.06%) |
| **1** | `Aggregated` | 66.16 | 190 | 220 | 1700 | 76 / 7915 (0.96%) |
| **3** | `POST /ask` | 60.67 | 190 | 220 | 1700 | 74 / 7257 (1.02%) |
| **3** | `Aggregated` | 66.55 | 190 | 220 | 1700 | 74 / 7960 (0.93%) |

**Giải thích kết quả:** Scale từ 1 lên 3 instance gần như **không làm thay đổi p95 (`220 ms`) hay p99 (`1700 ms`) của `/ask`** và RPS chỉ nhích nhẹ (`66.16 → 66.55 req/s`). Nguyên nhân:
1. **Nút thắt nằm ở LLM upstream I/O latency** (mock LLM tốn ~150–200 ms cho request thường và ~1700 ms cho nhánh tail latency, chạy async không khóa CPU của FastAPI) và **giới hạn think-time (`wait_time`) của 100 Locust user**, nên 1 instance FastAPI async chưa hề bị nghẽn CPU ở mức ~60 req/s.
2. Tuy nhiên scale lên 3 instance vẫn mang lại lợi ích rõ rệt về **độ sẵn sàng (High Availability)** và giảm hàng đợi nội bộ: p99 của `GET /health` giảm gần một nửa từ **`24 ms` (max `117.7 ms`) xuống `13 ms` (max `43.9 ms`)**, và khi 1 instance gặp sự cố thì 2 instance còn lại vẫn tiếp tục phục vụ traffic.

---

## 6. Kết luận

- **3 điều học được về benchmark & observability:**
  1. **Không bao giờ đánh giá hiệu năng chỉ bằng latency trung bình:** average che giấu tail latency; SLO phải đặt theo `p95`/`p99` và kiểm chứng bằng load test ở nhiều mức concurrency.
  2. **Observability hạ tầng không thay thế được Eval chất lượng:** dashboard có thể xanh hoàn toàn khi agent trả lời sai (`AGENT_VERSION=v1`); cần kết hợp cả 3 trụ cột (Metrics + Traces + Structured Logs có `trace_id`) với Eval Quality Gate trong CI/CD.
  3. **Kiểm soát cardinality và giám sát đúng tầng:** không dùng label có cardinality cao (`user_id`, URL thô) trong Prometheus; alert cần có khoảng `for` hợp lý và unit test (`promtool`), đồng thời phải giám sát cả ở tầng Load Balancer/Nginx để không bỏ sót lỗi `504`.
- **Nếu đưa agent này lên production thật, sẽ thêm metric / alert:**
  - **Metrics:** Nginx/LB `5xx` & `504` rate; Redis latency & error rate (`rate_limit_hits_total`, `budget_exceeded_total`); `llm_ttft_seconds` (Time To First Token khi streaming); online eval score & user thumbs-down rate.
  - **Alerts:** `RetrievalHitRatioDrop` (khi tỷ lệ tìm thấy tài liệu RAG tụt dưới ngưỡng), `NginxHigh5xxRate` (bắt 502/504 ở edge), `RedisDown` (kết hợp readiness), và tích hợp **Alertmanager** gửi cảnh báo qua Slack/PagerDuty theo mức độ `warning`/`critical`.
