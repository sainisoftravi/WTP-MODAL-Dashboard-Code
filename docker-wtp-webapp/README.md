# Water Treatment Plant (WTP) - SCADA Web Dashboard & Multi-Site Configuration

A high-performance, modular, and containerized **SCADA Web Application** built with **FastAPI**, **HiveMQ Cloud MQTT**, **SQLite (WAL mode)**, **WebSockets**, and modern **Vanilla HTML/CSS/JS** with glassmorphism design.

Designed for multi-site deployments (e.g. Dubai, Abu Dhabi, etc.), the dashboard eliminates direct serial port conflicts by communicating purely over Cloud MQTT. It supports dynamic MQTT topic remapping, real-time telemetry streaming, interactive historian analytics, equipment run-time logging, and persistent asset management.

---

## 📑 Table of Contents
1. [Core Features Overview](#-core-features-overview)
2. [Application Pages & Modules](#-application-pages--modules)
3. [Multi-Plant Dynamic Topic Configuration](#-multi-plant-dynamic-topic-configuration)
4. [Persistent SQLite Database & Docker Volume](#-persistent-sqlite-database--docker-volume)
5. [Complete REST API & WebSocket Reference](#-complete-rest-api--websocket-reference)
6. [MQTT Topic & Payload Reference](#-mqtt-topic--payload-reference)
7. [Directory Structure](#-directory-structure)
8. [Deployment & Container Operations](#-deployment--container-operations)
9. [Developer Guide: How to Add New Features](#-developer-guide-how-to-add-new-features)

---

## 🌟 Core Features Overview

- **Cloud MQTT Integration**: Connects via TLS to HiveMQ Cloud. No direct Modbus serial port polling conflicts.
- **Dynamic Topic Remapping**: Change MQTT topics and plant identities on the fly via the `/config` UI without restarting the Docker container.
- **Multi-Site Architecture**: Deploy the same codebase to multiple physical plants; configure plant name, site location, and station ID per instance.
- **Persistent SQLite Historian**: Embedded database running in **WAL (Write-Ahead Logging)** mode for high concurrency. Preserves plant topics, custom images, motor events, and sensor telemetry across Docker container restarts and failures.
- **Real-Time WebSockets**: 1-second bi-directional synchronization between the MQTT message bus, SQLite database, and browser clients.
- **Microservice-Style Process Stages**: Dedicated viewports for 4 treatment stages (Raw Water, Coagulation, Filtration, Potable Supply).
- **Equipment Run-Time Historian**: Automatic cycle counting, duration tracking, and event logs for Motor 1, Motor 2, and Motor 3.
- **Advanced Interactive Analytics**: Chart.js analytics supporting Real-Time streaming, preset filters (1D, 1W, 1M), and specific Date, Week, and Month pickers with full-screen expansion.
- **Clean Industrial Aesthetic**: Zero clutter on operational dashboards (upload widgets and configuration options are strictly isolated to the `/config` page).

---

## 🖥️ Application Pages & Modules

### 1. SCADA Overview (`/` → `templates/index.html`)
- **System Health Bar**: Live indicators for HiveMQ Cloud status, ESP32 controller IP & WiFi RSSI, valve state, and hardware uptime.
- **Tanks 1–4 Visualizers**: Real-time water percentage, mm filled, available distance, and capacity bars.
- **Water Quality Panel**: pH 1–3, turbidity readings (NTU), and water temperatures.
- **Motor Vibration & Shaft Dynamics**: Acceleration ($m/s^2$), velocity ($mm/s$), displacement ($\mu m$), frequency ($Hz$), and motor temperature ($^\circ C$).
- **Direct Actuation Controls**: START (ON) and STOP (OFF) switches for Motor 1 (Feed Pump), Motor 2 (Transfer Pump), Motor 3 (Chemical Dosing), and Agitator 1.
- **Emergency Stop Button**: Instant one-click safety shutdown sending all-off commands across all action topics.

### 2. Process Control & Monitoring (`/monitoring` → `templates/process_monitoring.html`)
- **Stage Navigation Track**: Quick-switcher between the 4 main stages:
  - **Stage 1**: Raw Water Intake (Tank 1)
  - **Stage 2**: Coagulation & Chemical Dosing (Tank 2)
  - **Stage 3**: Filtration & Clarification (Tank 3)
  - **Stage 4**: Potable Water Distribution (Tank 4)
- **High-Resolution Physical Asset Viewports**: Displays actual plant photography associated with the active stage.
- **Stage 1 View**: Motor 1 (Pump 1) controls and Motor 1 Vibration & Dynamics History Dashboard.
- **Stage 2 View**: Motor 3 (Chemical Dosing Pump) controls and Dosing Actuation Cycle Event Table & Chart.
- **Stage 3 View**:
  - Motor 2 (Pump 2) Transfer Controls & Actuation Log Table.
  - Transfer Flow Meter: Instantaneous LPM and cumulative delivered liters.
  - Transfer Line Pressure Transducer: Real-time line pressure (bar) and pressure trend chart.
- **Stage 4 View**: Finished Potable Water Reservoir telemetry and distribution analytics.

### 3. Plant & Telemetry Configuration (`/config` → `templates/config.html`)
- **Plant Identity**: Configure Plant Name, Location, and Station ID.
- **MQTT Telemetry Topics**: Adjust Inflow Sensors, WTP Controller Status, and Agitator Status topics.
- **MQTT Action Topics**: Adjust WTP Controller Action and Agitator Action topics.
- **Physical Asset Image Uploader**: Centralized hub to upload, preview, and reset custom photos for all 10 assets:
  - Tanks 1 to 4
  - Motors 1 to 3
  - Line Pressure Sensor, Motor 1 Vibration Sensor, Transfer Flow Meter
- **SQLite Database Health Inspector**: Real-time display of DB path, file size (KB), and total record counts.

---

## ⚙️ Multi-Plant Dynamic Topic Configuration

When deploying to different physical sites using different MQTT topic naming conventions, topics can be configured directly in the `/config` UI or via API:

| Configuration Key | Default Value | Description |
| :--- | :--- | :--- |
| `plant_name` | `Dubai WTP SCADA Plant #1` | Facility identifier shown on dashboards |
| `plant_location` | `Dubai, UAE` | Geographic plant site |
| `station_id` | `WTP-STATION-01` | SCADA hardware terminal identifier |
| `topic_sensors` | `dts/wtp_uae/sensors` | Inbound sensor telemetry stream |
| `topic_wtp_status` | `dts/wtp-uae/wtp_controller/status` | ESP32 controller state & motors 1-3 |
| `topic_agitator_status` | `dts/wtp-uae/agitator_1/status` | Agitator mixer & flow meter status |
| `topic_wtp_action` | `dts/wtp-uae/wtp_controller/action` | Actuator command topic (Motors 1–3) |
| `topic_agitator_action` | `dts/wtp-uae/agitator_1/action` | Actuator command topic (Agitator 1) |
| `mqtt_broker` | `5c0b21424f334243b66237dfd2f9b565.s1.eu.hivemq.cloud` | HiveMQ TLS Broker Host |
| `mqtt_port` | `8883` | HiveMQ TLS Port |

**Dynamic Resubscription**: Updating topics via `POST /api/config` automatically invokes `reload_mqtt_subscriptions()` in Python, dynamically updating active MQTT subscriptions without dropping the connection.

---

## 💾 Persistent SQLite Database & Docker Volume

History and configuration persist in a serverless SQLite database located at:
```text
Host Path:      e:\WTP-UAE\docker-wtp-webapp\data\wtp_history.db
Container Path: /app/data/wtp_history.db
```

### Database Tables Schema

```sql
-- 1. Motor Actuation Start/Stop Events
CREATE TABLE motor_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    motor_key TEXT NOT NULL,         -- 'motor1', 'motor2', 'motor3'
    state TEXT NOT NULL,             -- 'ON', 'OFF'
    state_bool INTEGER NOT NULL,     -- 1 or 0
    start_time TEXT NOT NULL,        -- 'HH:MM:SS'
    end_time TEXT NOT NULL,          -- 'HH:MM:SS'
    date TEXT NOT NULL,              -- 'YYYY-MM-DD'
    datetime_str TEXT NOT NULL,      -- Full ISO/human timestamp
    duration_sec REAL NOT NULL,      -- Exact run or idle duration in seconds
    duration_text TEXT NOT NULL,     -- e.g. '12m 45s'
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

-- 4. Custom Asset Equipment Photos
CREATE TABLE asset_images (
    asset_id TEXT PRIMARY KEY,
    image_url TEXT NOT NULL,
    is_custom INTEGER DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### Docker Host Volume Mapping (`docker-compose.yml`)
```yaml
services:
  wtp-webapp:
    volumes:
      - ./data:/app/data
      - ./static/images:/app/static/images
```
Even if the Docker container is deleted, updated, or rebuilt, all data in `./data` and `./static/images` remains on the host and is reconnected upon container startup.

---

## 🔌 Complete REST API & WebSocket Reference

### Configuration & Health Endpoints
- `GET /api/config`
  - Returns current plant configuration and active MQTT topics.
- `POST /api/config`
  - Updates plant metadata, MQTT topics, and credentials. Dynamically triggers resubscription.
- `GET /api/db/status`
  - Returns database path, file size in KB, and total record counts.
- `GET /api/info`
  - Returns server IPs, port, connection status, and CORS flags.

### Asset Image Management Endpoints
- `GET /api/asset_images`
  - Returns current image URLs and `is_custom` flags for all 10 assets.
- `POST /api/upload_asset_image`
  - Payload: `{"asset_id": "motor1", "image_base64": "data:image/jpeg;base64,..."}`
  - Saves file to `/app/static/images/` and stores reference in `asset_images` table.
- `POST /api/reset_asset_image`
  - Payload: `{"asset_id": "motor1"}`
  - Removes custom file and restores default image in database.

### Telemetry & Historical Analytics Endpoints
- `GET /api/telemetry`
  - Returns the latest live JSON snapshot of all telemetry, controller states, health, and network info.
- `GET /api/motor_timeline`
  - Returns active run-durations, cycle counts, and recent start/stop events for Motors 1, 2, and 3.
- `GET /api/history/motor_events`
  - Query params: `motor` (`motor1`\|`motor2`\|`motor3`), `date` (`YYYY-MM-DD`), `limit` (default 100).
- `GET /api/history/telemetry`
  - Query params: `date` (`YYYY-MM-DD`), `limit` (default 150).

### Actuation & Control Endpoints
- `POST /api/control`
  - Payload: `{"target": "motor1", "state": true}`
  - Supported targets: `motor1`, `motor2`, `motor3`, `agitator`.
  - Publishes command to MQTT action topic and broadcasts state to all WebSocket clients.
- `POST /api/emergency_stop`
  - Shuts down all motors and agitator immediately.

### Real-Time WebSocket
- `ws://<host>:<port>/ws`
  - Pushes full system telemetry and actuator states every 1 second or immediately upon actuator trigger.

---

## 📡 MQTT Topic & Payload Reference

### 1. Sensors Telemetry (`topic_sensors`)
Published by plant sensor gateway:
```json
{
  "motor_temperature": 42.5,
  "velocity": 1.25,
  "displacement": 35.8,
  "acceleration": 0.45,
  "frequency": 50.1,
  "tank1": 54.6, "tank1_water_filled_mm": 32.4, "tank1_available_distance_mm": 54.6, "tank1_capacity_mm": 87,
  "tank2": 77.0, "tank2_water_filled_mm": 0.0,  "tank2_available_distance_mm": 77.0, "tank2_capacity_mm": 77,
  "tank3": 57.4, "tank3_water_filled_mm": 17.6, "tank3_available_distance_mm": 57.4, "tank3_capacity_mm": 75,
  "tank4": 65.6, "tank4_water_filled_mm": 7.4,  "tank4_available_distance_mm": 65.6, "tank4_capacity_mm": 73,
  "pressure_bar": 0.01,
  "ph1": 8.31, "ph2": 7.23, "ph3": 7.23,
  "turbidity_tank1": 169.3, "turbidity_tank2": 0.0, "turbidity_tank3": 0.2
}
```

### 2. Controller Status (`topic_wtp_status`)
Published by ESP32 Controller:
```json
{
  "motor1": false,
  "motor2": false,
  "motor3": false,
  "valve": "close",
  "wifiConnected": true,
  "wifiRSSI": -60,
  "uptimeSeconds": 12450,
  "ipAddress": "10.10.12.143"
}
```

### 3. Agitator Status (`topic_agitator_status`)
Published by Agitator Subsystem:
```json
{
  "motor": false,
  "flow_rate_lpm": 18.5,
  "total_liters": 1420.0
}
```

---

## 📁 Directory Structure

```text
docker-wtp-webapp/
├── docker-compose.yml          # Container configuration with host volume mappings
├── Dockerfile                  # Python 3.11 slim image definition
├── requirements.txt            # FastAPI, Uvicorn, Paho-MQTT, Pydantic
├── README.md                   # Complete system documentation
├── web_app.py                  # FastAPI core, MQTT client, WebSocket hub
├── db_manager.py               # SQLite WAL manager and CRUD methods
├── data/                       # Host-persisted database directory
│   └── wtp_history.db          # SQLite persistent database file
├── static/
│   ├── style.css               # SCADA glassmorphism design system
│   ├── app.js                  # Overview page WebSocket & UI updater
│   ├── process_app.js          # Monitoring page, charts & timeline historian
│   └── images/                 # Default & user-uploaded asset photos
│       ├── tank1.jpg ... tank4.jpg
│       ├── motor1.jpg ... motor3.jpg
│       └── sensor_pressure.jpg, sensor_vibration.jpg, sensor_flow.jpg
└── templates/
    ├── index.html              # Main SCADA Overview Page (/)
    ├── process_monitoring.html # Modular Process Monitoring Page (/monitoring)
    └── config.html             # Multi-Plant & Asset Config Page (/config)
```

---

## 🚀 Deployment & Container Operations

### Starting the Application
```bash
cd e:\WTP-UAE\docker-wtp-webapp
docker-compose up -d --build
```

### Updating Code in Running Container Without Rebuilding
You can copy updated files directly into the running container:
```powershell
docker cp db_manager.py dubai_wtp_dashboard:/app/db_manager.py
docker cp web_app.py dubai_wtp_dashboard:/app/web_app.py
docker cp templates/config.html dubai_wtp_dashboard:/app/templates/config.html
docker cp templates/process_monitoring.html dubai_wtp_dashboard:/app/templates/process_monitoring.html
docker cp templates/index.html dubai_wtp_dashboard:/app/templates/index.html
docker cp static/style.css dubai_wtp_dashboard:/app/static/style.css
docker cp static/process_app.js dubai_wtp_dashboard:/app/static/process_app.js
docker restart dubai_wtp_dashboard
```

### Viewing Logs
```bash
docker logs -f dubai_wtp_dashboard
```

---

## 🛠️ Developer Guide: How to Add New Features

### 1. Adding a New Sensor Metric
1. **MQTT Telemetry (`web_app.py`)**:
   - In `latest_telemetry` dictionary (approx. line 101), add your new field with a default value (e.g. `"chlorine_ppm": 0.0`).
   - In `on_message()` callback, extract the new key from incoming JSON:
     ```python
     latest_telemetry["chlorine_ppm"] = float(p.get("chlorine_ppm", latest_telemetry["chlorine_ppm"]))
     ```
2. **Database Logging (`db_manager.py`)**:
   - In `telemetry_history` table definition in `init_db()`, add the column `chlorine_ppm REAL`.
   - In `log_telemetry_snapshot()`, add `telem.get("chlorine_ppm", 0.0)` to the `INSERT` query.
3. **Frontend Display**:
   - Add an HTML element with an ID (e.g. `<strong id="val-chlorine">0.0</strong>`) in [`index.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/index.html) or [`process_monitoring.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/process_monitoring.html).
   - In `app.js` or `process_app.js`, update the element from incoming WebSocket payloads:
     ```javascript
     setText('val-chlorine', `${telemetry.chlorine_ppm.toFixed(2)} PPM`);
     ```

### 2. Adding a New Actuator / Controllable Device
1. **Backend Handling (`web_app.py`)**:
   - In `@app.post("/api/control")`, add your new target identifier (e.g. `"valve2"`):
     ```python
     elif target == "valve2":
         payload = json.dumps({"valve2": state})
         topic = TOPIC_WTP_ACTION
     ```
2. **Frontend Buttons**:
   - Add action buttons in your template calling `sendActuatorCmd('valve2', true)` and `sendActuatorCmd('valve2', false)`.

### 3. Adding a New Chart / Trend Line
1. In [`process_monitoring.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/process_monitoring.html), add a `<canvas id="chart-mykey"></canvas>` wrapped inside a `.history-chart-card`.
2. In `static/process_app.js`, add an entry to `initCharts()` using Chart.js, configure line colors, and attach `switchChartRange()` handlers.

### 4. Adding a New Physical Asset Photo Card
1. Add the new asset key to `VALID_ASSET_IDS` in [`web_app.py`](file:///e:/WTP-UAE/docker-wtp-webapp/web_app.py) (e.g. `"pump_booster"`).
2. Place a fallback image in `static/images/pump_booster.jpg`.
3. In [`templates/config.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/config.html), add an asset card in the Physical Asset Section with thumbnail ID `thumb-pump_booster` and drop zone `drop-pump_booster`.
4. In [`templates/process_monitoring.html`](file:///e:/WTP-UAE/docker-wtp-webapp/templates/process_monitoring.html), reference `<img id="img-pump_booster" ...>` in the equipment view.
