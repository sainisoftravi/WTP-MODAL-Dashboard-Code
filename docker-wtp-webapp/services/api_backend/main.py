import os
import sys
import json
import time
import ssl
import socket
import asyncio
import base64
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn
import paho.mqtt.client as mqtt

# Ensure current and root in python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
import db_manager

print("=" * 65)
print("  🚀 DUBAI WTP MICROSERVICE 2: FASTAPI TELEMETRY & CONTROL API")
print("=" * 65)

app = FastAPI(
    title="Dubai WTP Telemetry API Microservice",
    version="3.3.0",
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

# SQLite Initialization
db_manager.init_db()
plant_settings = db_manager.get_all_plant_configs()

BROKER = plant_settings.get("mqtt_broker", os.getenv("MQTT_BROKER", "5c0b21424f334243b66237dfd2f9b565.s1.eu.hivemq.cloud"))
PORT = int(plant_settings.get("mqtt_port", os.getenv("MQTT_PORT", 8883)))
USERNAME = plant_settings.get("mqtt_user", os.getenv("MQTT_USER", "admin"))
PASSWORD = plant_settings.get("mqtt_pass", os.getenv("MQTT_PASS", "Admin@321"))

TOPIC_WTP_ACTION = plant_settings.get("topic_wtp_action", "dts/wtp-uae/wtp_controller/action")
TOPIC_AGITATOR_ACTION = plant_settings.get("topic_agitator_action", "dts/wtp-uae/agitator_1/action")

PLANT_NAME = plant_settings.get("plant_name", "Dubai WTP SCADA Plant #1")
PLANT_LOCATION = plant_settings.get("plant_location", "Dubai, UAE")
STATION_ID = plant_settings.get("station_id", "WTP-STATION-01")

# WebSocket Manager for Real-Time Streaming
class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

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

# Network discovery helper
def get_server_ips():
    ips = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ips.append(s.getsockname()[0])
        s.close()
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

# Fallback in-memory state
fallback_state = {
    "telemetry": {
        "timestamp": datetime.now().isoformat(),
        "motor_temperature": 29.8,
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
    },
    "controller": {
        "motor1": False,
        "motor2": False,
        "motor3": False,
        "valve": "idle",
        "wifi_connected": True,
        "uptime_seconds": 120,
        "hivemq_connected": True
    },
    "agitator": {
        "motor": False,
        "flow_rate_lpm": 0.0,
        "total_liters": 0.0,
        "wifi_connected": True,
        "uptime_seconds": 120,
        "hivemq_connected": True
    },
    "health": {
        "hivemq_connected": True,
        "sensors_last_seen": datetime.now().strftime("%H:%M:%S")
    },
    "motor_timeline": {
        "motor1": {"current_state": False, "total_cycles": 12, "recent_events": []},
        "motor2": {"current_state": False, "total_cycles": 8, "recent_events": []},
        "motor3": {"current_state": False, "total_cycles": 6, "recent_events": []},
        "agitator": {"current_state": False, "total_cycles": 9, "recent_events": []},
        "valve": {"current_state": False, "total_cycles": 4, "recent_events": []}
    }
}

def get_current_combined_state():
    state = db_manager.get_live_state("combined_state")
    if not state:
        state = fallback_state
    state["network"] = {
        "server_ips": get_server_ips(),
        "port": int(os.getenv("PORT", 8000))
    }
    return state

# Outbound MQTT Client for Commands
action_mqtt_client = None

def get_action_mqtt_client():
    global action_mqtt_client
    if action_mqtt_client is None:
        try:
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
            client.username_pw_set(USERNAME, PASSWORD)
            client.tls_set(tls_version=ssl.PROTOCOL_TLS)
            client.connect(BROKER, PORT, keepalive=60)
            client.loop_start()
            action_mqtt_client = client
        except Exception as e:
            print(f"❌ [ACTION MQTT INIT ERROR] {e}")
            return None
    return action_mqtt_client

# ---------------- API ENDPOINTS ----------------

@app.get("/api/telemetry")
async def get_telemetry():
    return get_current_combined_state()

@app.get("/api/motor_timeline")
async def get_motor_timeline():
    state = get_current_combined_state()
    return state.get("motor_timeline", {})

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

class PlantConfigUpdateRequest(BaseModel):
    plant_name: Optional[str] = None
    plant_location: Optional[str] = None
    station_id: Optional[str] = None
    topic_sensors: Optional[str] = None
    topic_wtp_status: Optional[str] = None
    topic_agitator_status: Optional[str] = None
    topic_wtp_action: Optional[str] = None
    topic_agitator_action: Optional[str] = None
    mqtt_broker: Optional[str] = None
    mqtt_port: Optional[str] = None
    mqtt_user: Optional[str] = None
    mqtt_pass: Optional[str] = None

@app.get("/api/config")
async def get_config_api():
    return db_manager.get_all_plant_configs()

@app.post("/api/config")
async def update_config_api(req: PlantConfigUpdateRequest):
    global TOPIC_WTP_ACTION, TOPIC_AGITATOR_ACTION, PLANT_NAME, PLANT_LOCATION, STATION_ID
    global BROKER, PORT, USERNAME, PASSWORD, action_mqtt_client

    updates = {k: v for k, v in req.dict().items() if v is not None}
    success = db_manager.save_plant_configs(updates)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to save configuration to database")

    if req.topic_wtp_action: TOPIC_WTP_ACTION = req.topic_wtp_action.strip()
    if req.topic_agitator_action: TOPIC_AGITATOR_ACTION = req.topic_agitator_action.strip()
    if req.plant_name: PLANT_NAME = req.plant_name.strip()
    if req.plant_location: PLANT_LOCATION = req.plant_location.strip()
    if req.station_id: STATION_ID = req.station_id.strip()

    action_mqtt_client = None

    await manager.broadcast({
        **get_current_combined_state(),
        "notice": f"⚙️ Plant configuration updated for {PLANT_NAME}"
    })

    return {
        "success": True,
        "message": f"Configuration saved to database & applied for {PLANT_NAME}",
        "configs": db_manager.get_all_plant_configs()
    }

VALID_ASSET_IDS = {
    "tank1", "tank2", "tank3", "tank4",
    "motor1", "motor2", "motor3",
    "sensor_pressure", "sensor_vibration", "sensor_flow"
}

@app.get("/api/asset_images")
async def get_all_asset_images():
    db_images = db_manager.get_db_asset_images()
    result = {}
    for asset_id in VALID_ASSET_IDS:
        if asset_id in db_images and db_images[asset_id].get("is_custom"):
            result[asset_id] = db_images[asset_id]
        else:
            result[asset_id] = {"url": f"/static/images/{asset_id}.jpg", "is_custom": False}
    return result

class AssetImageUploadRequest(BaseModel):
    asset_id: str
    image_base64: str

@app.post("/api/upload_asset_image")
async def upload_asset_image(req: AssetImageUploadRequest):
    asset_id = req.asset_id.lower().strip()
    if asset_id not in VALID_ASSET_IDS:
        raise HTTPException(status_code=400, detail=f"Invalid asset identifier: {asset_id}")

    images_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "static", "images")
    os.makedirs(images_dir, exist_ok=True)

    header, data = (req.image_base64.split(",", 1) if "," in req.image_base64 else ("", req.image_base64))
    ext = ".jpg"
    if "image/png" in header: ext = ".png"
    elif "image/webp" in header: ext = ".webp"

    target_filename = f"{asset_id}_custom{ext}"
    target_path = os.path.join(images_dir, target_filename)

    try:
        image_bytes = base64.b64decode(data)
        with open(target_path, "wb") as buffer:
            buffer.write(image_bytes)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to decode image data: {e}")

    image_url = f"/static/images/{target_filename}?t={int(time.time())}"
    db_manager.save_db_asset_image(asset_id, image_url, is_custom=True)

    return {
        "success": True,
        "asset_id": asset_id,
        "imageUrl": image_url,
        "message": f"Real photo for {asset_id} updated and saved successfully"
    }

class AssetImageResetRequest(BaseModel):
    asset_id: str

@app.post("/api/reset_asset_image")
async def reset_asset_image(req: AssetImageResetRequest):
    asset_id = req.asset_id.lower().strip()
    if asset_id not in VALID_ASSET_IDS:
        raise HTTPException(status_code=400, detail="Invalid asset identifier.")

    db_manager.delete_db_asset_image(asset_id)
    return {
        "success": True,
        "asset_id": asset_id,
        "imageUrl": f"/static/images/{asset_id}.jpg",
        "message": f"Reset {asset_id} photo to default"
    }

class MotorControlRequest(BaseModel):
    target: str
    state: bool

@app.post("/api/control")
async def control_actuator(req: MotorControlRequest):
    target = req.target.lower().strip()
    state = req.state

    if target in ["motor1", "motor2", "motor3"]:
        payload = json.dumps({target: state})
        topic = TOPIC_WTP_ACTION
        msg = f"{target.upper()} switched {'ON' if state else 'OFF'}"
    elif target in ["agitator", "agitator_1", "agitator1"]:
        payload = json.dumps({"motor": state})
        topic = TOPIC_AGITATOR_ACTION
        msg = f"AGITATOR switched {'ON' if state else 'OFF'}"
    elif target in ["valve", "sludge_valve", "sludge"]:
        valve_str = "open" if state else "close"
        payload = json.dumps({"valve": valve_str})
        topic = TOPIC_WTP_ACTION
        msg = f"SLUDGE VALVE switched {'OPEN (ON)' if state else 'CLOSED (OFF)'}"
    else:
        raise HTTPException(status_code=400, detail=f"Unknown actuator: {req.target}")

    client = get_action_mqtt_client()
    if client:
        try:
            client.publish(topic, payload, qos=1)
            print(f"🚀 [COMMAND PUBLISHED] Topic: {topic} | Payload: {payload}")
        except Exception as e:
            print(f"❌ [COMMAND PUBLISH ERROR] {e}")

    await manager.broadcast({
        **get_current_combined_state(),
        "notice": msg
    })
    return {"success": True, "message": msg, "target": target, "state": state}

@app.post("/api/emergency_stop")
async def emergency_stop():
    wtp_payload = json.dumps({"motor1": False, "motor2": False, "motor3": False, "valve": "close"})
    agitator_payload = json.dumps({"motor": False})

    client = get_action_mqtt_client()
    if client:
        try:
            client.publish(TOPIC_WTP_ACTION, wtp_payload, qos=1)
            client.publish(TOPIC_AGITATOR_ACTION, agitator_payload, qos=1)
            print("🚨 [EMERGENCY STOP PUBLISHED]")
        except Exception as e:
            print(f"❌ [EMERGENCY PUBLISH ERROR] {e}")

    notice_msg = "🚨 EMERGENCY STOP: All Motors (1, 2, 3), Agitator & Sludge Valve Shut Down!"
    await manager.broadcast({
        **get_current_combined_state(),
        "notice": notice_msg
    })
    return {"success": True, "message": notice_msg}

@app.get("/api/info")
async def get_network_info(request: Request):
    return {
        "status": "online",
        "service": "wtp-api-backend",
        "client_host": request.client.host if request.client else "unknown",
        "server_ips": get_server_ips(),
        "server_port": 8000,
        "cors_enabled": True
    }

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            await websocket.send_json(get_current_combined_state())
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)

if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    host = os.getenv("HOST", "0.0.0.0")
    print(f"⚡ Starting WTP API Backend on {host}:{port}")
    uvicorn.run("main:app", host=host, port=port, reload=False)
