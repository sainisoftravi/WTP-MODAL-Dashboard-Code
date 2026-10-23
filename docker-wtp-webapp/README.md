# Water Treatment Plant (WTP) - Microservices SCADA Architecture & Multi-Site Dashboard

A high-performance, decoupled, and containerized **Microservices SCADA System** engineered for municipal and industrial Water Treatment Plants. Built with **FastAPI**, **HiveMQ Cloud MQTT**, **SQLite in WAL (Write-Ahead Logging) mode**, **WebSockets**, and modular **HTML5/Vanilla CSS/JavaScript** with Jinja2 component isolation.

---

## 📑 Table of Contents
1. [Microservices Architecture Overview](#-microservices-architecture-overview)
2. [Why This Architecture? (Page Isolation & Reliability)](#-why-this-architecture-page-isolation--reliability)
3. [The 3 Microservices](#-the-3-microservices)
4. [Modular Page Routing & UI Components](#-modular-page-routing--ui-components)
5. [Persistent SQLite WAL Database & Shared Volumes](#-persistent-sqlite-wal-database--shared-volumes)
6. [Complete REST API & WebSocket Reference](#-complete-rest-api--websocket-reference)
7. [MQTT Topics & Telemetry Payloads](#-mqtt-topics--telemetry-payloads)
8. [Directory Structure](#-directory-structure)
9. [Deployment & Container Operations](#-deployment--container-operations)
10. [Developer Guide: Working on Page Designs Without Breaking Others](#-developer-guide-working-on-page-designs-without-breaking-others)

---

## 🏗️ Microservices Architecture Overview

The system is decoupled into **3 autonomous services** orchestrated via Docker Compose:

```text
                                      ┌────────────────────────────────────────┐
                                      │       HiveMQ Cloud MQTT Broker         │
                                      │  (Sensors, Controllers, Agitators)    │
                                      └──────────────────┬─────────────────────┘
                                                         │
                                    Subscribes & Ingests │ Publishes Controls
                                                         │
                         ┌───────────────────────────────┴───────────────────────────────┐
                         ▼                                                               ▼
   ┌───────────────────────────────────────────┐                   ┌───────────────────────────────────────────┐
   │    Microservice 1: wtp-mqtt-collector     │                   │     Microservice 2: wtp-api-backend       │
   │  (Dedicated Background Ingestion Daemon)  │                   │     (FastAPI REST & WebSocket Server)     │
   │  • 100% focused on HiveMQ stream          │                   │  • Port: 8000                             │
   │  • Zero web overhead, no packet loss      │                   │  • Low-latency /api endpoints             │
   │  • Writes telemetry & motor events        │                   │  • /ws high-speed WebSockets push         │
   └─────────────────────┬─────────────────────┘                   └─────────────────────┬─────────────────────┘
                         │                                                               │
                         │             Shared SQLite WAL Storage Volume                  │
                         └───────────────────────────────┬───────────────────────────────┘
                                                         │  /app/data/wtp_history.db
                                                         ▼
                                       ┌───────────────────────────────────┐
                                       │  Microservice 3: wtp-frontend-ui  │
                                       │    (Web Gateway & Presentation)   │
                                       │  • Port: 5000                     │
                                       │  • Live-mounted ./templates       │
                                       │  • Live-mounted ./static          │
                                       │  • Reverse-proxies /api and /ws   │
                                       └─────────────────┬─────────────────┘
                                                         │
                                                         ▼
                                              Browser Clients (Port 5000)
```

---

## 🛡️ Why This Architecture? (Page Isolation & Reliability)

### Problem in Monolithic Setups:
In traditional monolithic web apps, templates duplicate headers, navbars, and script logic. When a developer modifies CSS or HTML for one page (e.g. Stage 1), it frequently introduces regression bugs on other pages (e.g. Stage 2, Sedimentation, or Admin). Furthermore, restarting the web app to test a frontend layout change drops the MQTT connection, losing critical sensor telemetry and pump run-time history.

### How the New Architecture Solves This:
1. **Zero Data Loss**: The MQTT collector daemon runs continuously in its own container (`wtp_mqtt_collector`). You can edit, restart, or rebuild the frontend container 100 times, and the collector **never misses a single sensor packet or motor cycle**.
2. **Page Design Isolation**: Pages extend a master [`templates/base.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/base.html) layout and pull in the single source of truth [`templates/components/navbar.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/components/navbar.html). Page-specific styling and scripts live inside scoped blocks (`{% block content %}` and `{% block scripts %}`). **Editing `stage1.html` cannot alter or break `stage2.html`, `admin.html`, or any other view.**
3. **Hot-Reloaded Live Editing**: The `docker-compose.yml` mounts `./templates` and `./static` directly into the frontend container. Any changes made in your code editor appear immediately upon browser refresh without rebuilding images.

---

## 📦 The 3 Microservices

### 1. `wtp-mqtt-collector` (Dedicated Ingestor Daemon)
- **Directory**: [`services/mqtt_collector/`](file:///e:/WTP-UAE/docker-wtp-webapp/services/mqtt_collector/collector.py)
- **Role**: Pure data ingestion daemon.
- **Key Tasks**:
  - Maintains a TLS 1.3 connection to HiveMQ Cloud.
  - Subscribes to `dts/wtp_uae/sensors`, `dts/wtp-uae/wtp_controller/status`, and `dts/wtp-uae/agitator_1/status`.
  - Automatically detects motor & actuator state changes (ON/OFF), calculates exact burst durations, and writes records to the `motor_events` table in SQLite.
  - Logs periodic 5-second telemetry snapshots into `telemetry_history`.
  - Syncs real-time state into the `live_state` table for zero-latency inter-process retrieval.

### 2. `wtp-api-backend` (FastAPI REST API & WebSockets)
- **Directory**: [`services/api_backend/`](file:///e:/WTP-UAE/docker-wtp-webapp/services/api_backend/main.py)
- **Internal Port**: `8000`
- **Role**: Asynchronous REST API & WebSockets streaming hub.
- **Key Tasks**:
  - Serves high-speed JSON endpoints (`/api/telemetry`, `/api/motor_timeline`, `/api/history/*`, `/api/config`).
  - Streams live telemetry every 1 second via WebSocket `/ws`.
  - Publishes actuator control commands (START/STOP) and Emergency Shutdown commands to HiveMQ Cloud.
  - Queries historical telemetry and equipment run-time logs with date/week/month range filtering.

### 3. `wtp-frontend-ui` (Web Gateway & Presentation Server)
- **Directory**: [`services/web_frontend/`](file:///e:/WTP-UAE/docker-wtp-webapp/services/web_frontend/app.py)
- **Host Port**: `5000` (Exposed to browser at `http://localhost:5000`)
- **Role**: UI gateway and template rendering engine.
- **Key Tasks**:
  - Serves modular Jinja2 templates and static CSS/JS assets.
  - Reverse-proxies all `/api/*` and `/ws` requests directly to `wtp-api-backend:8000`.
  - Guarantees seamless browser experience: no CORS issues, no separate API ports required by client browsers.

---

## 🖥️ Modular Page Routing & UI Components

| Route | Template File | Dedicated Function & Scope |
| :--- | :--- | :--- |
| **`/`** | [`templates/index.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/index.html) | **Main SCADA Overview:** Complete interactive plant schematic, 4-tank visualizers, motor dynamic status, water quality gauges, and quick control buttons. |
| **`/stage1`** | [`templates/stage1.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/stage1.html) | **Stage 1 (Raw Water Intake & Screening):** Tank 1 level gauges, Motor 1 (Raw Water Pump) controls, cycle event logs, and 5-axis vibration analytics (acceleration, velocity, displacement). |
| **`/stage2`** | [`templates/stage2.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/stage2.html) | **Stage 2 (Coagulation & Agitation):** Tank 2 level visualizer, Motor 3 (Coagulant Dosing Pump), Agitator Mixer controls, and dosing run-time historian. |
| **`/sedimentation`** | [`templates/sedimentation.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/sedimentation.html) | **Sedimentation & Clarification:** Sludge Purge Solenoid Valve controls, Tank 1 vs Tank 2 turbidity comparison, and automated sludge purge pulse history. |
| **`/stage3`** | [`templates/stage3.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/stage3.html) | **Stage 3 (Dual Sand/Carbon Filtration):** Tank 3 level visualizer, Motor 2 (Transfer Pump) controls, transfer flow meter (LPM & total liters), and line pressure transducer (bar). |
| **`/stage4`** | [`templates/stage4.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/stage4.html) | **Stage 4 (Treated Potable Water Supply):** Tank 4 finished water reservoir, final distribution quality index, and multi-sensor water quality metrics. |
| **`/admin`** | [`templates/admin.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/admin.html) | **Admin & Supervisory Console:** System Operations Bar with diagnostic badges, ESP32 IP/WiFi health, dynamic MQTT topic remapping, and real equipment photo manager. |

---

## 💾 Persistent SQLite WAL Database & Shared Volumes

All microservices read and write concurrently to a single host-persisted SQLite database configured with **WAL (Write-Ahead Logging)** mode. Multiple processes can execute concurrent reads and writes simultaneously with microsecond latency.

- **Host Path**: `e:\WTP-UAE\docker-wtp-webapp\data\wtp_history.db`
- **Container Path**: `/app/data/wtp_history.db`

### Database Tables:
```sql
-- 1. Equipment Actuation Start/Stop Cycle Events
CREATE TABLE motor_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    motor_key TEXT NOT NULL,         -- 'motor1', 'motor2', 'motor3', 'agitator', 'valve'
    state TEXT NOT NULL,             -- 'ON', 'OFF'
    state_bool INTEGER NOT NULL,     -- 1 or 0
    start_time TEXT NOT NULL,        -- 'HH:MM:SS'
    end_time TEXT NOT NULL,          -- 'HH:MM:SS'
    date TEXT NOT NULL,              -- 'YYYY-MM-DD'
    datetime_str TEXT NOT NULL,      -- 'DD-MM-YYYY HH:MM:SS'
    duration_sec REAL NOT NULL,      -- Exact run or idle duration in seconds
    duration_text TEXT NOT NULL,     -- e.g. '1 min 12 sec'
    source TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Periodic Telemetry Snapshots (logged every 5s)
CREATE TABLE telemetry_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    date TEXT NOT NULL,
    time_str TEXT NOT NULL,
    motor_temperature REAL,
    velocity REAL,
    displacement REAL,
    acceleration REAL,
    frequency REAL,
    tank1 REAL, tank2 REAL, tank3 REAL, tank4 REAL,
    pressure_bar REAL,
    ph1 REAL, ph2 REAL, ph3 REAL,
    turbidity_tank1 REAL, turbidity_tank2 REAL, turbidity_tank3 REAL,
    flow_rate_lpm REAL,
    total_liters REAL
);

-- 3. Plant Configuration & Topic Remapping
CREATE TABLE plant_config (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 4. Custom Asset Photos
CREATE TABLE asset_images (
    asset_id TEXT PRIMARY KEY,
    image_url TEXT NOT NULL,
    is_custom INTEGER DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 5. Inter-Service Real-Time State Sync
CREATE TABLE live_state (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

---

## 🔌 Complete REST API & WebSocket Reference

All endpoints are accessible through port `5000` (or direct backend port `8000`):

### Telemetry & Control Endpoints:
- `GET /api/telemetry`: Returns combined real-time payload (sensors, controller IP/WiFi, agitator, motor timeline).
- `GET /api/motor_timeline`: Returns run durations, idle times, cycle counts, and recent start/stop events.
- `POST /api/control`: Sends action command to HiveMQ. Payload: `{"target": "motor1", "state": true}`.
- `POST /api/emergency_stop`: Instantly issues shutdown commands to all motors, agitator, and valve.
- `WebSocket /ws`: High-speed bi-directional push streaming live state every 1 second.

### Historical Analytics Endpoints:
- `GET /api/history/motor_events`: Returns actuation cycle table and timeline. Parameters: `motor`, `mode` (`1D`, `1W`, `1M`, `date`, `week`, `month`), `date`, `limit`.
- `GET /api/history/telemetry`: Returns historical telemetry trend points. Parameters: `sensor` (`vibration`, `flow`, `pressure`, `turbidity`), `mode`, `date`.

### Plant Config & Asset Photos:
- `GET /api/config`: Returns active plant metadata and MQTT topic mappings.
- `POST /api/config`: Updates topics and plant identity dynamically.
- `GET /api/asset_images`: Returns active photo URLs for all 10 assets.
- `POST /api/upload_asset_image`: Uploads custom real equipment photo (Base64).
- `POST /api/reset_asset_image`: Resets photo to default 3D graphic.

---

## 📡 MQTT Topics & Telemetry Payloads

| Channel | Default Topic | Purpose |
| :--- | :--- | :--- |
| **Sensors** | `dts/wtp_uae/sensors` | Vibration, tank levels, pressure, pH, turbidity |
| **Controller Status** | `dts/wtp-uae/wtp_controller/status` | ESP32 IP, RSSI, uptime, motor states (1-3), valve state |
| **Agitator Status** | `dts/wtp-uae/agitator_1/status` | Agitator motor state, flow rate LPM, total liters |
| **WTP Action** | `dts/wtp-uae/wtp_controller/action` | Actuator commands for Motors 1, 2, 3 and Sludge Valve |
| **Agitator Action** | `dts/wtp-uae/agitator_1/action` | Actuator commands for Chemical Mixer Agitator |

---

## 📁 Directory Structure

```text
docker-wtp-webapp/
├── docker-compose.yml              # 3-Microservice composition & volume mounts
├── db_manager.py                   # Shared SQLite WAL database manager
├── web_app.py                      # Monolithic fallback runner (for local python dev)
├── requirements.txt                # Unified requirements
│
├── services/                       # Decoupled Microservices
│   ├── mqtt_collector/             # Microservice 1: Ingestion Daemon
│   │   ├── collector.py            # Continuous HiveMQ subscriber & DB logger
│   │   ├── Dockerfile
│   │   └── requirements.txt
│   ├── api_backend/                # Microservice 2: FastAPI API & WebSockets
│   │   ├── main.py                 # REST endpoints, WebSocket hub, command dispatcher
│   │   ├── Dockerfile
│   │   └── requirements.txt
│   └── web_frontend/               # Microservice 3: UI & Gateway
│       ├── app.py                  # Jinja2 template server & reverse proxy
│       ├── Dockerfile
│       └── requirements.txt
│
├── data/                           # Host-persisted SQLite database directory
│   └── wtp_history.db              # SQLite database file (WAL mode)
│
├── templates/                      # Modular HTML Templates (Jinja2)
│   ├── base.html                   # Master layout (head, styles, scripts block)
│   ├── components/                 # Reusable isolated components
│   │   └── navbar.html             # Single source of truth navbar
│   ├── index.html                  # Overview SCADA Dashboard (/)
│   ├── stage1.html                 # Stage 1: Raw Water & Vibration (/stage1)
│   ├── stage2.html                 # Stage 2: Coagulation & Dosing (/stage2)
│   ├── sedimentation.html          # Sedimentation & Sludge Valve (/sedimentation)
│   ├── stage3.html                 # Stage 3: Filtration & Flow (/stage3)
│   ├── stage4.html                 # Stage 4: Treated Water Supply (/stage4)
│   └── admin.html                  # System Operations Bar, Config & Photos (/admin)
│
└── static/                         # Assets & Client Logic
    ├── style.css                   # Unified SCADA design system
    ├── process_app.js              # Dedicated stage telemetry & historian charts
    ├── app.js                      # Overview schematic animator
    └── images/                     # Equipment photos (Tanks 1-4, Motors 1-3, Sensors)
```

---

## 🚀 Deployment & Container Operations

### Starting All 3 Microservices
```bash
cd e:\WTP-UAE\docker-wtp-webapp
docker compose up -d
```

### Rebuilding Images After Dependency Changes
```bash
docker compose up -d --build
```

### Checking Microservices Status
```bash
docker compose ps
```
Output:
```text
NAME                  IMAGE                                  STATUS         PORTS
dubai_wtp_dashboard   docker-wtp-webapp-wtp-frontend-ui      Up (healthy)   0.0.0.0:5000->5000/tcp
wtp_api_backend       docker-wtp-webapp-wtp-api-backend      Up (healthy)   0.0.0.0:8000->8000/tcp
wtp_mqtt_collector    docker-wtp-webapp-wtp-mqtt-collector   Up (healthy)   
```

### Viewing Logs
- View live MQTT collector data ingestion:
  ```bash
  docker logs -f wtp_mqtt_collector
  ```
- View API backend requests & WebSocket connections:
  ```bash
  docker logs -f wtp_api_backend
  ```
- View web frontend requests:
  ```bash
  docker logs -f dubai_wtp_dashboard
  ```

### Stopping the Services
```bash
docker compose down
```

### Running Locally Without Docker (Fallback)
If you prefer running a single process directly on your host machine:
```bash
pip install -r requirements.txt
python web_app.py
```
Visit `http://localhost:5000`.

---

## 🛠️ Developer Guide: Working on Page Designs Without Breaking Others

### Rule 1: Edit ONLY the Target Page Template
- To redesign Stage 1, open [`templates/stage1.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/stage1.html).
- To redesign Stage 2, open [`templates/stage2.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/stage2.html).
- To redesign Sedimentation, open [`templates/sedimentation.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/sedimentation.html).
- To redesign Admin, open [`templates/admin.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/admin.html).

Because each template only provides content within `{% block content %}` and scripts within `{% block scripts %}`, any HTML structure or script adjustments in that file are **strictly isolated** to that specific route.

### Rule 2: Use Scoped CSS for Page-Specific Styles
If you need custom CSS for a specific page, add it within `{% block head %}` inside that page template:
```html
{% block head %}
<style>
    /* Scoped strictly to this page */
    .custom-stage-widget {
        background: #1e293b;
        border-radius: 12px;
    }
</style>
{% endblock %}
```
This guarantees the styles will never leak into other pages.

### Rule 3: Updating the Navbar Globally
If you want to add a new navigation tab or change the site title, open [`templates/components/navbar.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/components/navbar.html). It updates across all pages simultaneously without requiring edits to individual stage files.
