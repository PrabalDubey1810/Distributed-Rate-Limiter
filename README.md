# Distributed Rate Limiter

A distributed, Redis-backed rate-limiting service built in **Python** and **FastAPI**. It controls client request rates across multiple application server instances by sharing centralized state.

---

## ⚡ Key Features

1. **4 Rate-Limiting Algorithms** (dynamically selectable per tier/endpoint):
   - **Fixed Window Counter**: Extremely low memory, simple.
   - **Sliding Window Log**: Fully accurate, enforces strict limits.
   - **Sliding Window Counter**: Weighted average approximation, low memory footprint.
   - **Token Bucket**: Allows controlled burst capacity and smooths average rates.
2. **Tiered Policies & Overrides**: Out-of-the-box support for `free`, `paid`, and `admin` tiers, with per-endpoint policy overrides.
3. **Distributed Lock-Free Atomicity**: Leverages Redis Lua scripting for atomic read-check-increment cycles, preventing race conditions under high concurrent load.
4. **Resilient Failover**: Configurable `FAIL_OPEN` behavior. If Redis goes down, traffic continues to flow (or blocks if `FAIL_CLOSED` is preferred).
5. **Interactive Dashboard**: A premium, dark-mode real-time dashboard served at `/dashboard` displaying charts of success/block rates, active clients, and a rolling request log.
6. **Dynamic Policy Updates**: Modify rate limit rules on the fly via `/admin/policy/{tier}` endpoints without restarting the servers.

---

## 🏗️ Architecture

```
                 Client Requests
                       │
                       ▼
                 [ Load Balancer ]
                 (Nginx on port 8000)
                       │
        ┌──────────────┼──────────────┐
        ▼              ▼              ▼
  [ App Server 1 ] [ App Server 2 ] [ App Server 3 ]
   (Port 8001)      (Port 8002)      (Port 8003)
        │              │              │
        └──────────────┼──────────────┘
                       ▼
                 [ Redis Database ]
             (Shared Counter / Token State)
```

- **Load Balancer (Nginx)**: Distributes incoming requests round-robin across backend instances while correctly preserving client IP (`X-Real-IP`) and custom headers.
- **FastAPI Middleware**: A pluggable ASGI middleware that intercepts requests, resolves client identity and policy tiers, and performs atomic limit checks.
- **Shared Redis Engine**: Maintains rate limit state, telemetry counters, and dynamic policy overrides.

---

## 📊 Algorithm Comparison & Trade-offs

| Algorithm | Redis Key Schema | Pros | Cons | Ideal Use Case |
|---|---|---|---|---|
| **Fixed Window Counter** | `rl:fixed:{client}:{route}:{window_start}` | Extremely fast; minimal memory. | Allows burst at window boundaries (up to 2x limit). | General APIs where minor boundary bursts are acceptable. |
| **Sliding Window Log** | `rl:sliding_log:{client}:{route}` (ZSET) | 100% accurate; eliminates boundary bursts. | Memory consumption scales with request frequency. | High-security, sensitive, or expensive API endpoints. |
| **Sliding Window Counter** | `rl:sliding_counter:{client}:{route}:{window}` | Excellent memory efficiency; smooths boundaries. | Slight approximation inaccuracy at window borders (~0.05%). | High-scale systems needing accurate sliding window limits. |
| **Token Bucket** | `rl:token_bucket:{client}:{route}` (HASH) | Supports bursts; smooths average request rate over time. | Requires time calculations on each request. | General-purpose APIs, webhooks, and rate-limiting outgoing integrations. |

---

## 🔒 Distributed Concurrency & Lua Scripts

In a distributed environment, simple read-then-write operations (e.g., fetching a counter, checking if it is under limit, then incrementing it) suffer from **race conditions**. If two app instances check the same counter at the same time, both might see it as below the limit and allow the request, leading to over-limit violations.

This rate limiter solves concurrency issues using **Redis Lua Scripts**:
- **Single-Threaded Execution**: Redis runs Lua scripts sequentially on its main thread, guaranteeing that the entire check-and-increment process happens **atomically**.
- **Minimized Network Latency**: Instead of multiple round-trips (GET, check, INCR/EXPIRE), the app server issues a single command, passing parameters directly to the Lua script.
- **Precise Header Metadata**: The Lua scripts return a tuple containing authorization status, remaining token counts, and the precise TTL (seconds to reset), which are converted directly into headers.

---

## 🛠️ Getting Started

### Prerequisites
- Python 3.11+
- Docker & Docker Compose (optional, for multi-instance deployment)

### Option 1: Running with Docker Compose (Recommended)
This spins up the entire cluster: 3 FastAPI app servers, Nginx load balancer, and Redis.

1. Start the cluster:
   ```bash
   docker-compose up --build -d
   ```
2. Open the **Admin Dashboard** in your browser:
   [http://localhost:8000/dashboard](http://localhost:8000/dashboard)
3. Hit the protected API resource through the load balancer:
   ```bash
   curl -H "X-Tier: free" http://localhost:8000/api/resource
   ```

### Option 2: Running Locally (Development Mode)
If Docker is not running, you can run a single app server instance locally:

1. Create a virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. Set environment variables (pointing to your local Redis instance):
   ```bash
   set REDIS_URL=redis://localhost:6379/0
   set FAIL_OPEN=true
   ```
3. Run the FastAPI application:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```
4. Run integration tests:
   ```bash
   pytest tests/
   ```

---

## 📡 API Design

### 1. Protected Resource
* **Endpoint**: `GET /api/resource`
* **Headers** (Optional):
  - `X-API-Key` / `X-User-ID`: Identifies client.
  - `X-Tier`: Explicit tier override (`free`, `paid`, `admin`).
* **Responses**:
  - `200 OK`: Request allowed.
  - `429 Too Many Requests`: Limit exceeded. Includes `Retry-After` header.

### 2. Policy View
* **Endpoint**: `GET /api/policy/{tier}`
* **Returns**: Policy details (algorithms, limits, window sizes) for `free`, `paid`, or `admin`.

### 3. Dynamic Policy Administrator
* **Endpoint**: `POST /admin/policy/{tier}`
* **Payload**:
  ```json
  {
    "default": {
      "algorithm": "token_bucket",
      "limit": 50,
      "window": 60
    },
    "endpoints": {
      "/api/resource": {
        "algorithm": "token_bucket",
        "limit": 100,
        "window": 60
      }
    }
  }
  ```

---

## 📈 Performance & Scaling Considerations

### 1. Redis Unavailability (Fail-Open vs. Fail-Closed)
- **Fail-Open (`FAIL_OPEN=true`)**: If Redis crashes, the middleware catches the exception, logs a warning, and allows the request. This prioritizes **system availability** over strict rate enforcing. Response headers are returned with dummy metrics (`X-RateLimit-Limit: -1`).
- **Fail-Closed (`FAIL_OPEN=false`)**: If Redis is down, the server blocks all incoming requests and returns `503 Service Unavailable`. This prioritizes **resource protection** and billing safeguards.

### 2. Clock Skew
Since timestamps are used for Sliding Logs, Sliding Counters, and Token Buckets, clock drift between app servers could lead to inconsistent rate limiting. We solve this by **using Redis as the single source of truth for time** or using high-resolution monotonic clocks. In our Lua scripts, we pass time measured on the application servers, which are assumed to be synchronized via NTP.

### 3. Scaling Redis Beyond a Single Node
If Redis becomes the throughput bottleneck:
1. **Redis Cluster (Consistent Hashing)**: Shard rate limit keys across multiple Redis nodes by hashing the client ID (`rl:算法:client_id:route`). This guarantees that all requests for a single client map to the same Redis shard, keeping Lua transactions local to that node.
2. **Local Counter Buffering**: For very high volumes, implement local batching where app servers aggregate hits in-memory for 100ms before sending a single atomic `INCRBY` batch to Redis.
