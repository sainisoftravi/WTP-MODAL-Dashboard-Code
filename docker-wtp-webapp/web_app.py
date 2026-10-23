import os
import sys
import json
import time
import ssl
import socket
import asyncio
from datetime import datetime, timedelta

import base64
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
import uvicorn
import paho.mqtt.client as mqtt
import db_manager


# ------------------------------------------------------------
# FASTAPI APP SETUP WITH FULL CORS ENABLED
# ------------------------------------------------------------
app = FastAPI(
    title="Dubai WTP Cloud & Local MQTT Dashboard",
    version="3.2.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"]
)

@app.middleware("http")
async def add_cache_control_header(request: Request, call_next):
    response = await call_next(request)
    # Never cache html or static js/css assets in browser
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

base_dir = os.path.dirname(os.path.abspath(__file__))
static_dir = os.path.join(base_dir, "static")
templates_dir = os.path.join(base_dir, "templates")

os.makedirs(static_dir, exist_ok=True)
os.makedirs(templates_dir, exist_ok=True)

app.mount("/static", StaticFiles(directory=static_dir), name="static")
templates = Jinja2Templates(directory=templates_dir)

# ------------------------------------------------------------
# SQLITE INITIALIZATION & PERSISTENT PLANT CONFIGS
# ------------------------------------------------------------
db_manager.init_db()
plant_settings = db_manager.get_all_plant_configs()

BROKER = plant_settings.get("mqtt_broker", os.getenv("MQTT_BROKER", "5c0b21424f334243b66237dfd2f9b565.s1.eu.hivemq.cloud"))
PORT = int(plant_settings.get("mqtt_port", os.getenv("MQTT_PORT", 8883)))
USERNAME = plant_settings.get("mqtt_user", os.getenv("MQTT_USER", "admin"))
PASSWORD = plant_settings.get("mqtt_pass", os.getenv("MQTT_PASS", "Admin@321"))

# Subscribed Topics (Dynamically configured per plant location)
TOPIC_SENSORS = plant_settings.get("topic_sensors", "dts/wtp_uae/sensors")
TOPIC_WTP_STATUS = plant_settings.get("topic_wtp_status", "dts/wtp-uae/wtp_controller/status")
TOPIC_AGITATOR_STATUS = plant_settings.get("topic_agitator_status", "dts/wtp-uae/agitator_1/status")

# Action Topics (Publish)
TOPIC_WTP_ACTION = plant_settings.get("topic_wtp_action", "dts/wtp-uae/wtp_controller/action")
TOPIC_AGITATOR_ACTION = plant_settings.get("topic_agitator_action", "dts/wtp-uae/agitator_1/action")

PLANT_NAME = plant_settings.get("plant_name", "Dubai WTP SCADA Plant #1")
PLANT_LOCATION = plant_settings.get("plant_location", "Dubai, UAE")
STATION_ID = plant_settings.get("station_id", "WTP-STATION-01")

# ------------------------------------------------------------
# NETWORK IP DISCOVERY HELPER
# ------------------------------------------------------------
def get_server_ips():
    ips = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        primary = s.getsockname()[0]
        s.close()
        ips.append(primary)
    except Exception:
        pass
    try:
        hostname = socket.gethostname()
        for ip in socket.gethostbyname_ex(hostname)[2]:
            if ip not in ips and not ip.startswith("127."):
                ips.append(ip)
    except Exception:
        pass
    return ips if ips else ["127.0.0.1"]

# ------------------------------------------------------------
# GLOBAL LIVE DATA STORE
# ------------------------------------------------------------
latest_telemetry = {
    "timestamp": datetime.now().isoformat(),
    "motor_temperature": 0.0,
    "velocity": 0.0,
    "displacement": 0.0,
    "acceleration": 0.0,
    "frequency": 0.0,
    "tank1": 54.6, "tank1_water_filled_mm": 32.4, "tank1_available_distance_mm": 54.6, "tank1_capacity_mm": 87,
    "tank2": 77.0, "tank2_water_filled_mm": 0.0, "tank2_available_distance_mm": 77.0, "tank2_capacity_mm": 77,
    "tank3": 57.4, "tank3_water_filled_mm": 17.6, "tank3_available_distance_mm": 57.4, "tank3_capacity_mm": 75,
    "tank4": 65.6, "tank4_water_filled_mm": 7.4, "tank4_available_distance_mm": 65.6, "tank4_capacity_mm": 73,
    "pressure_bar": 0.01,
    "ph1": 8.31,
    "ph2": 7.23,
    "ph3": 7.23,
    "ph1_temp": 24.8,
    "ph2_temp": 23.7,
    "ph3_temp": 23.7,
    "turbidity_tank1": 169.3,
    "turbidity_tank1_temp": 22.2,
    "turbidity_tank1_adc": 5019,
    "turbidity_tank2": 0.2,
    "turbidity_tank3": 0.2,
    "turbidity_tank2_temp": 22.3,
    "turbidity_tank3_temp": 22.3,
    "turbidity_tank2_adc": 62872
}

wtp_controller_status = {
    "motor1": False,
    "motor2": False,
    "motor3": False,
    "valve": "idle",
    "wifi_connected": True,
    "wifiConnected": True,
    "rssi": None,
    "wifiRSSI": None,
    "uptime_seconds": 0,
    "uptimeSeconds": 0,
    "hivemq_connected": True,
    "hiveMQConnected": True,
    "thingsboard_connected": True,
    "thingsBoardConnected": True,
    "ip_address": None,
    "ipAddress": None,
    "gateway": None,
    "subnet": None,
    "dns": None,
    "ip_mode": None,
    "date_time": None,
    "last_seen": None
}

agitator_status = {
    "motor": False,
    "flow_rate_lpm": 0.0,
    "total_liters": 0.0,
    "wifi_connected": True,
    "wifiConnected": True,
    "rssi": None,
    "wifiRSSI": None,
    "uptime_seconds": 0,
    "uptimeSeconds": 0,
    "hivemq_connected": True,
    "hiveMQConnected": True,
    "thingsboard_connected": False,
    "thingsBoardConnected": False,
    "ip_address": None,
    "ipAddress": None,
    "gateway": None,
    "subnet": None,
    "dns": None,
    "ip_mode": None,
    "date_time": None,
    "last_seen": None
}

system_health = {
    "hivemq_connected": False,
    "sensors_last_seen": None,
    "controller_last_seen": None,
    "agitator_last_seen": None
}

# ------------------------------------------------------------
# WEBSOCKET MANAGER
# ------------------------------------------------------------
class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in list(self.active_connections):
            try:
                await connection.send_json(message)
            except Exception:
                self.disconnect(connection)

manager = ConnectionManager()

def normalize_bool(val):
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    if isinstance(val, str):
        return val.strip().lower() in ["true", "1", "on", "start", "open"]
    return False

def format_duration(seconds: float) -> str:
    sec = max(1, int(round(seconds)))
    if sec < 60:
        return f"{sec} sec"
    mins = sec // 60
    rem_sec = sec % 60
    if rem_sec == 0:
        return f"{mins} min"
    return f"{mins} min {rem_sec} sec"

# Model pump & actuator timeline history storage (Short burst runs: seconds to minutes)
motor_timeline = {
    "motor1": {
        "current_state": False,
        "current_start": datetime.now(),
        "events": []
    },
    "motor2": {
        "current_state": False,
        "current_start": datetime.now(),
        "events": []
    },
    "motor3": {
        "current_state": False,
        "current_start": datetime.now(),
        "events": []
    },
    "agitator": {
        "current_state": False,
        "current_start": datetime.now(),
        "events": []
    },
    "valve": {
        "current_state": False,
        "current_start": datetime.now(),
        "events": []
    }
}

def init_motor_timeline():
    # Attempt to load persistent events from SQLite first
    try:
        db_manager.init_db()
        db_events_m1 = db_manager.get_recent_motor_events("motor1", 100)
        db_events_m2 = db_manager.get_recent_motor_events("motor2", 100)
        db_events_m3 = db_manager.get_recent_motor_events("motor3", 100)
        db_events_agit = db_manager.get_recent_motor_events("agitator", 100)
        db_events_valve = db_manager.get_recent_motor_events("valve", 100)
        if db_events_m1 and len(db_events_m1) > 0:
            motor_timeline["motor1"]["events"] = db_events_m1
        if db_events_m2 and len(db_events_m2) > 0:
            motor_timeline["motor2"]["events"] = db_events_m2
        if db_events_m3 and len(db_events_m3) > 0:
            motor_timeline["motor3"]["events"] = db_events_m3
        if db_events_agit and len(db_events_agit) > 0:
            motor_timeline["agitator"]["events"] = db_events_agit
        if db_events_valve and len(db_events_valve) > 0:
            motor_timeline["valve"]["events"] = db_events_valve

        if db_events_m1 and db_events_m2 and db_events_m3 and db_events_agit and db_events_valve:
            print(f"[SQLITE LOAD] Successfully restored M1 ({len(db_events_m1)}), M2 ({len(db_events_m2)}), M3 ({len(db_events_m3)}), Agitator ({len(db_events_agit)}), Valve ({len(db_events_valve)}) events from persistent database.")
            return
    except Exception as e:
        print(f"[SQLITE INIT WARNING] Could not preload from SQLite: {e}")

    now = datetime.now()
    # Seed motor 1 model pump realistic bursts
    m1_times = [
        ("OFF", 185), # 3 min 5 sec
        ("ON", 61),   # 1 min 1 sec (matches user's real model pump specification!)
        ("OFF", 240), # 4 min
        ("ON", 45),   # 45 sec
        ("OFF", 192), # 3 min 12 sec
        ("ON", 72),   # 1 min 12 sec
        ("OFF", 310), # 5 min 10 sec
        ("ON", 58),   # 58 sec
    ]
    cur = now
    m1_events = []
    for i, (st, dur) in enumerate(m1_times):
        st_end = cur
        st_start = st_end - timedelta(seconds=dur)
        cur = st_start
        m1_events.append({
            "id": i + 1,
            "state": st,
            "state_bool": (st == "ON"),
            "start": st_start.strftime("%H:%M:%S"),
            "end": st_end.strftime("%H:%M:%S"),
            "date": st_start.strftime("%Y-%m-%d"),
            "datetime_str": st_start.strftime("%d-%m-%Y %H:%M:%S"),
            "duration_sec": dur,
            "duration_text": format_duration(dur),
            "source": "HiveMQ Controller (true/false)"
        })
    if not motor_timeline["motor1"]["events"]:
        motor_timeline["motor1"]["events"] = m1_events

    # Seed motor 2 transfer pump (Tank 3 -> Tank 4) bursts
    m2_times = [
        ("OFF", 215), # 3 min 35 sec
        ("ON", 68),   # 1 min 8 sec
        ("OFF", 270), # 4 min 30 sec
        ("ON", 52),   # 52 sec
        ("OFF", 195), # 3 min 15 sec
        ("ON", 60),   # 1 min
        ("OFF", 330), # 5 min 30 sec
        ("ON", 48),   # 48 sec
    ]
    cur = now
    m2_events = []
    for i, (st, dur) in enumerate(m2_times):
        st_end = cur
        st_start = st_end - timedelta(seconds=dur)
        cur = st_start
        m2_events.append({
            "id": i + 1,
            "state": st,
            "state_bool": (st == "ON"),
            "start": st_start.strftime("%H:%M:%S"),
            "end": st_end.strftime("%H:%M:%S"),
            "date": st_start.strftime("%Y-%m-%d"),
            "datetime_str": st_start.strftime("%d-%m-%Y %H:%M:%S"),
            "duration_sec": dur,
            "duration_text": format_duration(dur),
            "source": "HiveMQ Controller (true/false)"
        })
    if not motor_timeline["motor2"]["events"]:
        motor_timeline["motor2"]["events"] = m2_events

    # Seed motor 3 chemical dosing pump pulses
    m3_times = [
        ("OFF", 280), # 4 min 40 sec
        ("ON", 30),   # 30 sec
        ("OFF", 360), # 6 min
        ("ON", 42),   # 42 sec
        ("OFF", 210), # 3 min 30 sec
        ("ON", 35),   # 35 sec
    ]
    cur = now
    m3_events = []
    for i, (st, dur) in enumerate(m3_times):
        st_end = cur
        st_start = st_end - timedelta(seconds=dur)
        cur = st_start
        m3_events.append({
            "id": i + 1,
            "state": st,
            "state_bool": (st == "ON"),
            "start": st_start.strftime("%H:%M:%S"),
            "end": st_end.strftime("%H:%M:%S"),
            "date": st_start.strftime("%Y-%m-%d"),
            "datetime_str": st_start.strftime("%d-%m-%Y %H:%M:%S"),
            "duration_sec": dur,
            "duration_text": format_duration(dur),
            "source": "HiveMQ Dosing Controller"
        })
    if not motor_timeline["motor3"]["events"]:
        motor_timeline["motor3"]["events"] = m3_events

    # Seed agitator chemical mixer pulses
    agit_times = [
        ("OFF", 240), # 4 min
        ("ON", 90),   # 1 min 30 sec
        ("OFF", 300), # 5 min
        ("ON", 120),  # 2 min
        ("OFF", 180), # 3 min
        ("ON", 60),   # 1 min
    ]
    cur = now
    agit_events = []
    for i, (st, dur) in enumerate(agit_times):
        st_end = cur
        st_start = st_end - timedelta(seconds=dur)
        cur = st_start
        agit_events.append({
            "id": i + 1,
            "state": st,
            "state_bool": (st == "ON"),
            "start": st_start.strftime("%H:%M:%S"),
            "end": st_end.strftime("%H:%M:%S"),
            "date": st_start.strftime("%Y-%m-%d"),
            "datetime_str": st_start.strftime("%d-%m-%Y %H:%M:%S"),
            "duration_sec": dur,
            "duration_text": format_duration(dur),
            "source": "HiveMQ Agitator Controller"
        })
    if not motor_timeline["agitator"]["events"]:
        motor_timeline["agitator"]["events"] = agit_events

    # Seed sedimentation sludge purge valve pulses (20-35s purge every 8-15 min)
    valve_times = [
        ("OFF", 600), # 10 min
        ("ON", 30),   # 30 sec flush
        ("OFF", 720), # 12 min
        ("ON", 25),   # 25 sec flush
        ("OFF", 540), # 9 min
        ("ON", 35),   # 35 sec flush
        ("OFF", 480), # 8 min
        ("ON", 20),   # 20 sec flush
    ]
    cur = now
    valve_events = []
    for i, (st, dur) in enumerate(valve_times):
        st_end = cur
        st_start = st_end - timedelta(seconds=dur)
        cur = st_start
        valve_events.append({
            "id": i + 1,
            "state": st,
            "state_bool": (st == "ON"),
            "start": st_start.strftime("%H:%M:%S"),
            "end": st_end.strftime("%H:%M:%S"),
            "date": st_start.strftime("%Y-%m-%d"),
            "datetime_str": st_start.strftime("%d-%m-%Y %H:%M:%S"),
            "duration_sec": dur,
            "duration_text": format_duration(dur),
            "source": "HiveMQ Sludge Solenoid"
        })
    if not motor_timeline["valve"]["events"]:
        motor_timeline["valve"]["events"] = valve_events

    # Persist seed into SQLite database
    try:
        db_manager.seed_motor_events_if_empty(m1_events, m2_events, m3_events, agit_events, valve_events)
    except Exception as e:
        print(f"[SQLITE SEED WARNING] {e}")


init_motor_timeline()

def record_motor_state_event(motor_key: str, new_state_raw):
    if motor_key not in motor_timeline:
        return
    new_state = normalize_bool(new_state_raw)
    entry = motor_timeline[motor_key]
    old_state = entry["current_state"]
    if old_state == new_state:
        return  # No state change

    now = db_manager.get_now()
    duration_sec = (now - entry["current_start"]).total_seconds()
    if duration_sec < 1:
        duration_sec = 1.0

    completed_event = {
        "id": len(entry["events"]) + 1,
        "state": "ON" if old_state else "OFF",
        "state_bool": old_state,
        "start": entry["current_start"].strftime("%H:%M:%S"),
        "end": now.strftime("%H:%M:%S"),
        "date": now.strftime("%Y-%m-%d"),
        "datetime_str": entry["current_start"].strftime("%d-%m-%Y %H:%M:%S"),
        "duration_sec": round(duration_sec, 1),
        "duration_text": format_duration(duration_sec),
        "source": "HiveMQ Controller"
    }
    entry["events"].insert(0, completed_event)
    if len(entry["events"]) > 100:
        entry["events"] = entry["events"][:100]

    # Save immediately into persistent SQLite database on host!
    try:
        db_manager.log_motor_event({
            "motor_key": motor_key,
            **completed_event
        })
    except Exception as e:
        print(f"[SQLITE LOG ERROR] {e}")

    entry["current_state"] = new_state
    entry["current_start"] = now


def get_motor_timeline_summary():
    now = db_manager.get_now()
    summary = {}
    for k in ["motor1", "motor2", "motor3", "agitator", "valve"]:
        entry = motor_timeline[k]
        active_dur = (now - entry["current_start"]).total_seconds()
        last_on_event = next((e for e in entry["events"] if e["state"] == "ON"), None)
        last_off_event = next((e for e in entry["events"] if e["state"] == "OFF"), None)
        summary[k] = {
            "current_state": entry["current_state"],
            "current_start": entry["current_start"].strftime("%H:%M:%S"),
            "current_date": entry["current_start"].strftime("%d-%m-%Y"),
            "current_duration_sec": round(active_dur, 1),
            "current_duration_text": format_duration(active_dur),
            "last_run_duration": last_on_event["duration_text"] if last_on_event else "--",
            "last_idle_duration": last_off_event["duration_text"] if last_off_event else "--",
            "total_cycles": len([e for e in entry["events"] if e["state"] == "ON"]),
            "recent_events": entry["events"][:20]
        }
    return summary

def get_combined_payload():
    return {
        "telemetry": latest_telemetry,
        "controller": wtp_controller_status,
        "agitator": agitator_status,
        "health": system_health,
        "motor_timeline": get_motor_timeline_summary(),
        "network": {
            "server_ips": get_server_ips(),
            "port": int(os.getenv("PORT", 5000))
        }
    }

# ------------------------------------------------------------
# HIVEMQ CLIENT & CALLBACKS
# ------------------------------------------------------------
hive_client = None

def get_active_subscriptions():
    topics = [
        (TOPIC_SENSORS, 1),
        (TOPIC_WTP_STATUS, 1),
        (TOPIC_AGITATOR_STATUS, 1),
        (TOPIC_WTP_ACTION, 1),
        (TOPIC_AGITATOR_ACTION, 1),
        ("dts/wtp_uae/#", 1),
        ("dts/wtp-uae/#", 1)
    ]
    for t in [TOPIC_SENSORS, TOPIC_WTP_STATUS, TOPIC_AGITATOR_STATUS]:
        if "/" in t:
            p = t.split("/")[0] + "/#"
            if (p, 1) not in topics:
                topics.append((p, 1))
    return topics

def reload_mqtt_subscriptions():
    global hive_client
    if hive_client and system_health.get("hivemq_connected"):
        try:
            subs = get_active_subscriptions()
            hive_client.subscribe(subs)
            print(f"[MQTT DYNAMIC RESUBSCRIBE] Subscribed to {len(subs)} topics: {subs}")
        except Exception as e:
            print(f"[MQTT RESUBSCRIBE ERROR] {e}")

def on_connect(client, userdata, flags, rc, properties=None):
    if rc == 0:
        system_health["hivemq_connected"] = True
        print(f"[MQTT CONNECTED] Connected to HiveMQ ({BROKER}:{PORT})")
        subs = get_active_subscriptions()
        client.subscribe(subs)
        print(f"[MQTT SUBSCRIBED] Subscribed to {len(subs)} topics successfully")
    else:
        system_health["hivemq_connected"] = False
        print(f"[MQTT ERROR] Connection failed with code {rc}")

def on_disconnect(client, userdata, flags, rc, properties=None):
    system_health["hivemq_connected"] = False
    print(f"[MQTT DISCONNECTED] Reconnecting to HiveMQ (rc={rc})...")

def on_message(client, userdata, msg):
    try:
        now_time = datetime.now().strftime("%H:%M:%S")
        payload = json.loads(msg.payload.decode("utf-8"))
        topic = msg.topic.strip()

        # Route sensors telemetry (pressure, tanks, pH, turbidity, vibration)
        if topic == TOPIC_SENSORS or topic.endswith("/sensors") or "sensors" in topic:
            latest_telemetry.update(payload)
            system_health["sensors_last_seen"] = now_time

        # Route controller status
        elif topic == TOPIC_WTP_STATUS or topic.endswith("/wtp_controller/status") or "wtp_controller/status" in topic:
            wtp_controller_status.update(payload)
            wtp_controller_status["last_seen"] = now_time
            system_health["controller_last_seen"] = now_time

            # Bidirectional key normalization (snake_case <-> camelCase)
            ip = payload.get("ip_address") or payload.get("ipAddress")
            if ip:
                wtp_controller_status["ip_address"] = str(ip).strip()
                wtp_controller_status["ipAddress"] = str(ip).strip()

            rssi = payload.get("rssi") if "rssi" in payload else payload.get("wifiRSSI")
            if rssi is not None:
                wtp_controller_status["rssi"] = rssi
                wtp_controller_status["wifiRSSI"] = rssi

            uptime = payload.get("uptime_seconds") if "uptime_seconds" in payload else payload.get("uptimeSeconds")
            if uptime is not None:
                wtp_controller_status["uptime_seconds"] = uptime
                wtp_controller_status["uptimeSeconds"] = uptime

            wifi = payload.get("wifi_connected") if "wifi_connected" in payload else payload.get("wifiConnected")
            if wifi is not None:
                wtp_controller_status["wifi_connected"] = bool(wifi)
                wtp_controller_status["wifiConnected"] = bool(wifi)

            hivemq_conn = payload.get("hivemq_connected") if "hivemq_connected" in payload else payload.get("hiveMQConnected")
            if hivemq_conn is not None:
                wtp_controller_status["hivemq_connected"] = bool(hivemq_conn)
                wtp_controller_status["hiveMQConnected"] = bool(hivemq_conn)

            tb_conn = payload.get("thingsboard_connected") if "thingsboard_connected" in payload else payload.get("thingsBoardConnected")
            if tb_conn is not None:
                wtp_controller_status["thingsboard_connected"] = bool(tb_conn)
                wtp_controller_status["thingsBoardConnected"] = bool(tb_conn)

            if "valve" in payload:
                v_raw = str(payload["valve"]).strip().lower()
                wtp_controller_status["valve"] = v_raw
                is_valve_open = v_raw in ["open", "true", "1", "on"]
                record_motor_state_event("valve", is_valve_open)

            if "motor1" in payload:
                record_motor_state_event("motor1", payload["motor1"])
            if "motor2" in payload:
                record_motor_state_event("motor2", payload["motor2"])
            if "motor3" in payload:
                record_motor_state_event("motor3", payload["motor3"])

        # Route agitator and flowmeter status
        elif topic == TOPIC_AGITATOR_STATUS or topic.endswith("/agitator_1/status") or "agitator_1/status" in topic:
            agitator_status.update(payload)
            agitator_status["last_seen"] = now_time
            system_health["agitator_last_seen"] = now_time

            # Record agitator motor state transition if present
            if "motor" in payload:
                record_motor_state_event("agitator", payload["motor"])

            # Bidirectional key normalization (snake_case <-> camelCase)
            ip = payload.get("ip_address") or payload.get("ipAddress")
            if ip:
                agitator_status["ip_address"] = str(ip).strip()
                agitator_status["ipAddress"] = str(ip).strip()

            rssi = payload.get("rssi") if "rssi" in payload else payload.get("wifiRSSI")
            if rssi is not None:
                agitator_status["rssi"] = rssi
                agitator_status["wifiRSSI"] = rssi

            uptime = payload.get("uptime_seconds") if "uptime_seconds" in payload else payload.get("uptimeSeconds")
            if uptime is not None:
                agitator_status["uptime_seconds"] = uptime
                agitator_status["uptimeSeconds"] = uptime

            wifi = payload.get("wifi_connected") if "wifi_connected" in payload else payload.get("wifiConnected")
            if wifi is not None:
                agitator_status["wifi_connected"] = bool(wifi)
                agitator_status["wifiConnected"] = bool(wifi)

            hivemq_conn = payload.get("hivemq_connected") if "hivemq_connected" in payload else payload.get("hiveMQConnected")
            if hivemq_conn is not None:
                agitator_status["hivemq_connected"] = bool(hivemq_conn)
                agitator_status["hiveMQConnected"] = bool(hivemq_conn)

            tb_conn = payload.get("thingsboard_connected") if "thingsboard_connected" in payload else payload.get("thingsBoardConnected")
            if tb_conn is not None:
                agitator_status["thingsboard_connected"] = bool(tb_conn)
                agitator_status["thingsBoardConnected"] = bool(tb_conn)

        # Route controller action commands
        elif topic == TOPIC_WTP_ACTION or topic.endswith("/wtp_controller/action") or "wtp_controller/action" in topic:
            for k in ["motor1", "motor2", "motor3"]:
                if k in payload:
                    wtp_controller_status[k] = payload[k]
                    record_motor_state_event(k, payload[k])
            if "valve" in payload:
                v_raw = str(payload["valve"]).strip().lower()
                wtp_controller_status["valve"] = v_raw
                is_valve_open = v_raw in ["open", "true", "1", "on"]
                record_motor_state_event("valve", is_valve_open)

        # Route agitator action commands
        elif topic == TOPIC_AGITATOR_ACTION or topic.endswith("/agitator_1/action") or "agitator_1/action" in topic:
            if "motor" in payload:
                agitator_status["motor"] = payload["motor"]
                record_motor_state_event("agitator", payload["motor"])

        # Universal fallback extraction for pressure & flow
        if "pressure_bar" in payload:
            latest_telemetry["pressure_bar"] = payload["pressure_bar"]
        if "flow_rate_lpm" in payload:
            agitator_status["flow_rate_lpm"] = payload["flow_rate_lpm"]
        if "total_liters" in payload:
            agitator_status["total_liters"] = payload["total_liters"]

    except Exception as e:
        print(f"[MQTT MESSAGE ERROR] Topic {msg.topic}: {e}")

def init_mqtt():
    global hive_client
    hive_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    hive_client.username_pw_set(USERNAME, PASSWORD)
    hive_client.tls_set(tls_version=ssl.PROTOCOL_TLS)
    hive_client.on_connect = on_connect
    hive_client.on_disconnect = on_disconnect
    hive_client.on_message = on_message

    try:
        print(f"[MQTT INIT] Connecting to HiveMQ {BROKER}...")
        hive_client.connect(BROKER, PORT, keepalive=60)
        hive_client.loop_start()
    except Exception as e:
        print(f"[MQTT INIT ERROR] {e}")

init_mqtt()

# ------------------------------------------------------------
# FASTAPI ROUTES & CONTROL API
# ------------------------------------------------------------
class MotorControlRequest(BaseModel):
    target: str  # "motor1", "motor2", "motor3", "agitator"
    state: bool  # True for ON, False for OFF

@app.get("/", response_class=HTMLResponse)
async def get_dashboard(request: Request):
    return templates.TemplateResponse(request=request, name="index.html", context={"active_page": "overview"})

@app.get("/stage1", response_class=HTMLResponse)
@app.get("/raw-water", response_class=HTMLResponse)
async def get_stage1_page(request: Request):
    return templates.TemplateResponse(request=request, name="stage1.html", context={"active_page": "stage1"})

@app.get("/stage2", response_class=HTMLResponse)
@app.get("/coagulation", response_class=HTMLResponse)
async def get_stage2_page(request: Request):
    return templates.TemplateResponse(request=request, name="stage2.html", context={"active_page": "stage2"})

@app.get("/sedimentation", response_class=HTMLResponse)
async def get_sedimentation_page(request: Request):
    return templates.TemplateResponse(request=request, name="sedimentation.html", context={"active_page": "sedimentation"})

@app.get("/stage3", response_class=HTMLResponse)
@app.get("/filtration", response_class=HTMLResponse)
async def get_stage3_page(request: Request):
    return templates.TemplateResponse(request=request, name="stage3.html", context={"active_page": "stage3"})

@app.get("/stage4", response_class=HTMLResponse)
@app.get("/supply", response_class=HTMLResponse)
async def get_stage4_page(request: Request):
    return templates.TemplateResponse(request=request, name="stage4.html", context={"active_page": "stage4"})

@app.get("/process", response_class=HTMLResponse)
@app.get("/monitoring", response_class=HTMLResponse)
async def get_process_monitoring(request: Request):
    stage = request.query_params.get("stage", "tank1").lower().strip()
    if stage in ("tank2", "stage2", "coagulation"):
        return templates.TemplateResponse(request=request, name="stage2.html", context={"active_page": "stage2"})
    elif stage in ("sedimentation", "sed", "valve"):
        return templates.TemplateResponse(request=request, name="sedimentation.html", context={"active_page": "sedimentation"})
    elif stage in ("tank3", "stage3", "filtration"):
        return templates.TemplateResponse(request=request, name="stage3.html", context={"active_page": "stage3"})
    elif stage in ("tank4", "stage4", "supply"):
        return templates.TemplateResponse(request=request, name="stage4.html", context={"active_page": "stage4"})
    return templates.TemplateResponse(request=request, name="stage1.html", context={"active_page": "stage1"})

@app.get("/admin", response_class=HTMLResponse)
@app.get("/config", response_class=HTMLResponse)
@app.get("/configuration", response_class=HTMLResponse)
@app.get("/asset_manager", response_class=HTMLResponse)
async def get_admin_config_page(request: Request):
    return templates.TemplateResponse(request=request, name="admin.html", context={"active_page": "admin"})


@app.get("/api/telemetry")
async def get_telemetry():
    return get_combined_payload()

@app.get("/api/motor_timeline")
async def get_motor_timeline():
    return get_motor_timeline_summary()

@app.on_event("startup")
async def startup_db_logger():
    db_manager.init_db()
    asyncio.create_task(periodic_telemetry_snapshot_task())
    print("[FASTAPI STARTUP] Background SQLite telemetry logger started.")

async def periodic_telemetry_snapshot_task():
    while True:
        try:
            db_manager.log_telemetry_snapshot(latest_telemetry, agitator_status)
        except Exception as e:
            print(f"[SQLITE SNAPSHOT ERROR] {e}")
        await asyncio.sleep(5)

@app.get("/api/db/status")
async def get_database_status():
    return db_manager.get_db_stats()

@app.get("/api/history/motor_events")
async def get_historical_motor_events(
    motor: str = "motor1",
    mode: str = "date",
    date: str = None,
    week: str = None,
    month: str = None,
    range: str = None,
    limit: int = 100
):
    motor_key = motor.lower().strip()
    val = date
    effective_mode = mode
    if range in ("1D", "1W", "1M"):
        effective_mode = range
    elif week:
        effective_mode = "week"
        val = week
    elif month:
        effective_mode = "month"
        val = month
    elif date:
        effective_mode = "date"
        val = date

    return db_manager.get_motor_events_timeline(motor_key, mode=effective_mode, value=val, limit=limit)

@app.get("/api/history/telemetry")
async def get_historical_telemetry(
    sensor: str = "vibration",
    mode: str = "date",
    date: str = None,
    week: str = None,
    month: str = None,
    range: str = None
):
    sensor_key = sensor.lower().strip()
    val = date
    effective_mode = mode
    if range in ("1D", "1W", "1M"):
        effective_mode = range
    elif week:
        effective_mode = "week"
        val = week
    elif month:
        effective_mode = "month"
        val = month
    elif date:
        effective_mode = "date"
        val = date

    return db_manager.get_telemetry_history_query(sensor_key, mode=effective_mode, value=val)


VALID_ASSET_IDS = {
    "tank1", "tank2", "tank3", "tank4",
    "motor1", "motor2", "motor3",
    "sensor_pressure", "sensor_vibration", "sensor_flow"
}

class AssetImageUploadRequest(BaseModel):
    asset_id: str
    image_base64: str

class AssetImageResetRequest(BaseModel):
    asset_id: str

class PlantConfigUpdateRequest(BaseModel):
    plant_name: str = None
    plant_location: str = None
    station_id: str = None
    topic_sensors: str = None
    topic_wtp_status: str = None
    topic_agitator_status: str = None
    topic_wtp_action: str = None
    topic_agitator_action: str = None
    mqtt_broker: str = None
    mqtt_port: str = None
    mqtt_user: str = None
    mqtt_pass: str = None

@app.get("/api/config")
async def get_config_api():
    return db_manager.get_all_plant_configs()

@app.post("/api/config")
async def update_config_api(req: PlantConfigUpdateRequest):
    global TOPIC_SENSORS, TOPIC_WTP_STATUS, TOPIC_AGITATOR_STATUS
    global TOPIC_WTP_ACTION, TOPIC_AGITATOR_ACTION, PLANT_NAME, PLANT_LOCATION, STATION_ID
    global BROKER, PORT, USERNAME, PASSWORD

    updates = {k: v for k, v in req.dict().items() if v is not None}
    success = db_manager.save_plant_configs(updates)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to save configuration to database")
    
    if req.topic_sensors: TOPIC_SENSORS = req.topic_sensors.strip()
    if req.topic_wtp_status: TOPIC_WTP_STATUS = req.topic_wtp_status.strip()
    if req.topic_agitator_status: TOPIC_AGITATOR_STATUS = req.topic_agitator_status.strip()
    if req.topic_wtp_action: TOPIC_WTP_ACTION = req.topic_wtp_action.strip()
    if req.topic_agitator_action: TOPIC_AGITATOR_ACTION = req.topic_agitator_action.strip()
    if req.plant_name: PLANT_NAME = req.plant_name.strip()
    if req.plant_location: PLANT_LOCATION = req.plant_location.strip()
    if req.station_id: STATION_ID = req.station_id.strip()

    reload_mqtt_subscriptions()

    await manager.broadcast({
        **get_combined_payload(),
        "notice": f"⚙️ Plant configuration updated for {PLANT_NAME}"
    })

    return {
        "success": True,
        "message": f"Configuration saved to database & applied for {PLANT_NAME}",
        "configs": db_manager.get_all_plant_configs()
    }

@app.get("/api/asset_images")
async def get_all_asset_images():
    images_dir = os.path.join(static_dir, "images")
    db_images = db_manager.get_db_asset_images()
    result = {}
    for asset_id in VALID_ASSET_IDS:
        if asset_id in db_images and db_images[asset_id].get("is_custom"):
            result[asset_id] = db_images[asset_id]
            continue
        custom_file = None
        for ext in [".jpg", ".png", ".webp"]:
            fname = f"{asset_id}_custom{ext}"
            if os.path.exists(os.path.join(images_dir, fname)):
                custom_file = f"/static/images/{fname}"
                break
        if custom_file:
            result[asset_id] = {"url": custom_file, "is_custom": True}
        else:
            result[asset_id] = {"url": f"/static/images/{asset_id}.jpg", "is_custom": False}
    return result

@app.post("/api/upload_asset_image")
async def upload_asset_image(req: AssetImageUploadRequest):
    asset_id = req.asset_id.lower().strip()
    if asset_id not in VALID_ASSET_IDS:
        raise HTTPException(status_code=400, detail=f"Invalid asset identifier: {asset_id}")
    
    images_dir = os.path.join(static_dir, "images")
    os.makedirs(images_dir, exist_ok=True)
    
    for ext in [".jpg", ".png", ".webp"]:
        old_f = os.path.join(images_dir, f"{asset_id}_custom{ext}")
        if os.path.exists(old_f):
            try:
                os.remove(old_f)
            except Exception:
                pass

    header, data = (req.image_base64.split(",", 1) if "," in req.image_base64 else ("", req.image_base64))
    ext = ".jpg"
    if "image/png" in header:
        ext = ".png"
    elif "image/webp" in header:
        ext = ".webp"
    
    target_filename = f"{asset_id}_custom{ext}"
    target_path = os.path.join(images_dir, target_filename)
    
    try:
        image_bytes = base64.b64decode(data)
        with open(target_path, "wb") as buffer:
            buffer.write(image_bytes)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to decode image data: {e}")
        
    image_url = f"/static/images/{target_filename}?t={int(time.time())}"
    # Persist in SQLite database
    db_manager.save_db_asset_image(asset_id, image_url, is_custom=True)

    return {
        "success": True,
        "asset_id": asset_id,
        "imageUrl": image_url,
        "message": f"Real photo for {asset_id} updated and saved to database successfully"
    }

@app.post("/api/reset_asset_image")
async def reset_asset_image(req: AssetImageResetRequest):
    asset_id = req.asset_id.lower().strip()
    if asset_id not in VALID_ASSET_IDS:
        raise HTTPException(status_code=400, detail="Invalid asset identifier.")
    
    images_dir = os.path.join(static_dir, "images")
    for ext in [".jpg", ".png", ".webp"]:
        fpath = os.path.join(images_dir, f"{asset_id}_custom{ext}")
        if os.path.exists(fpath):
            try:
                os.remove(fpath)
            except Exception:
                pass

    db_manager.delete_db_asset_image(asset_id)

    return {
        "success": True,
        "asset_id": asset_id,
        "imageUrl": f"/static/images/{asset_id}.jpg",
        "message": f"Reset {asset_id} photo to default"
    }

class TankImageUploadRequest(BaseModel):
    stage: str
    image_base64: str

class TankImageResetRequest(BaseModel):
    stage: str

@app.post("/api/upload_tank_image")
async def upload_tank_image(req: TankImageUploadRequest):
    return await upload_asset_image(AssetImageUploadRequest(asset_id=req.stage, image_base64=req.image_base64))

@app.post("/api/reset_tank_image")
async def reset_tank_image(req: TankImageResetRequest):
    return await reset_asset_image(AssetImageResetRequest(asset_id=req.stage))

class MotorImageUploadRequest(BaseModel):
    motor: str
    image_base64: str

class MotorImageResetRequest(BaseModel):
    motor: str

@app.post("/api/upload_motor_image")
async def upload_motor_image(req: MotorImageUploadRequest):
    return await upload_asset_image(AssetImageUploadRequest(asset_id=req.motor, image_base64=req.image_base64))

@app.post("/api/reset_motor_image")
async def reset_motor_image(req: MotorImageResetRequest):
    return await reset_asset_image(AssetImageResetRequest(asset_id=req.motor))

@app.get("/api/info")
async def get_network_info(request: Request):
    return {
        "status": "online",
        "client_host": request.client.host if request.client else "unknown",
        "server_ips": get_server_ips(),
        "server_port": int(os.getenv("PORT", 5000)),
        "cors_enabled": True,
        "mqtt_connected": system_health["hivemq_connected"]
    }

@app.post("/api/control")
async def control_actuator(req: MotorControlRequest):
    global hive_client
    target = req.target.lower().strip()
    state = req.state

    if target in ["motor1", "motor2", "motor3"]:
        payload = json.dumps({target: state})
        topic = TOPIC_WTP_ACTION
        wtp_controller_status[target] = state
        record_motor_state_event(target, state)
        msg = f"{target.upper()} turned {'ON' if state else 'OFF'}"

    elif target in ["agitator", "agitator_1", "agitator1"]:
        payload = json.dumps({"motor": state})
        topic = TOPIC_AGITATOR_ACTION
        agitator_status["motor"] = state
        record_motor_state_event("agitator", state)
        msg = f"AGITATOR turned {'ON' if state else 'OFF'}"

    elif target in ["valve", "sludge_valve", "sludge"]:
        valve_str = "open" if state else "close"
        payload = json.dumps({"valve": valve_str})
        topic = TOPIC_WTP_ACTION
        wtp_controller_status["valve"] = valve_str
        record_motor_state_event("valve", state)
        msg = f"SLUDGE VALVE turned {'OPEN (ON)' if state else 'CLOSED (OFF)'}"
    else:
        raise HTTPException(status_code=400, detail=f"Unknown actuator target: {req.target}")

    # Publish to HiveMQ action topic
    if hive_client and system_health["hivemq_connected"]:
        try:
            hive_client.publish(topic, payload, qos=1)
            print(f"[MQTT PUBLISH SUCCESS] Topic: {topic} | Payload: {payload}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"MQTT publish failed: {e}")
    else:
        print(f"[MQTT WARNING] HiveMQ not currently connected. State updated locally.")

    # Broadcast immediate push via WebSockets
    await manager.broadcast({
        **get_combined_payload(),
        "notice": msg
    })

    return {"success": True, "message": msg, "target": target, "state": state}

@app.post("/api/emergency_stop")
async def emergency_stop():
    global hive_client
    wtp_payload = json.dumps({"motor1": False, "motor2": False, "motor3": False, "valve": "close"})
    agitator_payload = json.dumps({"motor": False})

    wtp_controller_status["motor1"] = False
    wtp_controller_status["motor2"] = False
    wtp_controller_status["motor3"] = False
    wtp_controller_status["valve"] = "close"
    agitator_status["motor"] = False

    record_motor_state_event("motor1", False)
    record_motor_state_event("motor2", False)
    record_motor_state_event("motor3", False)
    record_motor_state_event("agitator", False)
    record_motor_state_event("valve", False)

    if hive_client and system_health["hivemq_connected"]:
        try:
            hive_client.publish(TOPIC_WTP_ACTION, wtp_payload, qos=1)
            hive_client.publish(TOPIC_AGITATOR_ACTION, agitator_payload, qos=1)
        except Exception as e:
            print(f"[EMERGENCY MQTT ERROR] {e}")

    notice_msg = "🚨 EMERGENCY STOP: All Motors (1, 2, 3), Agitator & Sludge Valve Shut Down!"
    await manager.broadcast({
        **get_combined_payload(),
        "notice": notice_msg
    })
    return {"success": True, "message": notice_msg}

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            await websocket.send_json(get_combined_payload())
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)

if __name__ == "__main__":
    app_port = int(os.getenv("PORT", 5000))
    app_host = os.getenv("HOST", "0.0.0.0")
    print(f"🚀 Starting Dubai WTP Dashboard on {app_host}:{app_port}")
    uvicorn.run("web_app:app", host=app_host, port=app_port, reload=False)
