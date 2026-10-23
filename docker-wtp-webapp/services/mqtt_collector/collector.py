import os
import sys
import json
import time
import ssl
import signal
from datetime import datetime, timedelta
import paho.mqtt.client as mqtt

# Ensure current and parent dir in python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
import db_manager

print("=" * 65)
print("  🚀 DUBAI WTP MICROSERVICE 1: DEDICATED MQTT INGESTOR DAEMON")
print("=" * 65)

# Initialize persistent SQLite WAL Database
db_manager.init_db()
plant_settings = db_manager.get_all_plant_configs()

BROKER = plant_settings.get("mqtt_broker", os.getenv("MQTT_BROKER", "5c0b21424f334243b66237dfd2f9b565.s1.eu.hivemq.cloud"))
PORT = int(plant_settings.get("mqtt_port", os.getenv("MQTT_PORT", 8883)))
USERNAME = plant_settings.get("mqtt_user", os.getenv("MQTT_USER", "admin"))
PASSWORD = plant_settings.get("mqtt_pass", os.getenv("MQTT_PASS", "Admin@321"))

TOPIC_SENSORS = plant_settings.get("topic_sensors", "dts/wtp_uae/sensors")
TOPIC_WTP_STATUS = plant_settings.get("topic_wtp_status", "dts/wtp-uae/wtp_controller/status")
TOPIC_AGITATOR_STATUS = plant_settings.get("topic_agitator_status", "dts/wtp-uae/agitator_1/status")
TOPIC_WTP_ACTION = plant_settings.get("topic_wtp_action", "dts/wtp-uae/wtp_controller/action")
TOPIC_AGITATOR_ACTION = plant_settings.get("topic_agitator_action", "dts/wtp-uae/agitator_1/action")

# In-Memory Real-time State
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

motor_timeline = {
    "motor1": {"current_state": False, "current_start": db_manager.get_now(), "events": []},
    "motor2": {"current_state": False, "current_start": db_manager.get_now(), "events": []},
    "motor3": {"current_state": False, "current_start": db_manager.get_now(), "events": []},
    "agitator": {"current_state": False, "current_start": db_manager.get_now(), "events": []},
    "valve": {"current_state": False, "current_start": db_manager.get_now(), "events": []}
}

def load_initial_motor_events():
    for k in ["motor1", "motor2", "motor3", "agitator", "valve"]:
        events = db_manager.get_recent_motor_events(k, 100)
        if events:
            motor_timeline[k]["events"] = events

load_initial_motor_events()

def record_motor_state_event(motor_key: str, new_state_raw):
    if motor_key not in motor_timeline:
        return
    new_state = normalize_bool(new_state_raw)
    entry = motor_timeline[motor_key]
    old_state = entry["current_state"]
    if old_state == new_state:
        return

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
        "source": "HiveMQ Ingestor"
    }
    entry["events"].insert(0, completed_event)
    if len(entry["events"]) > 100:
        entry["events"] = entry["events"][:100]

    try:
        db_manager.log_motor_event({"motor_key": motor_key, **completed_event})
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
        "motor_timeline": get_motor_timeline_summary()
    }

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

def on_connect(client, userdata, flags, rc, properties=None):
    if rc == 0:
        system_health["hivemq_connected"] = True
        print(f"✅ [MQTT INGESTOR] Connected to HiveMQ Broker ({BROKER}:{PORT})")
        subs = get_active_subscriptions()
        client.subscribe(subs)
        print(f"📡 [MQTT INGESTOR] Subscribed to {len(subs)} topics.")
    else:
        system_health["hivemq_connected"] = False
        print(f"❌ [MQTT INGESTOR] Connection failed (rc={rc})")

def on_disconnect(client, userdata, flags, rc, properties=None):
    system_health["hivemq_connected"] = False
    print(f"⚠️ [MQTT INGESTOR] Disconnected from HiveMQ (rc={rc}). Auto-reconnecting...")

def on_message(client, userdata, msg):
    try:
        now_time = datetime.now().strftime("%H:%M:%S")
        payload = json.loads(msg.payload.decode("utf-8"))
        topic = msg.topic.strip()

        if topic == TOPIC_SENSORS or topic.endswith("/sensors") or "sensors" in topic:
            latest_telemetry.update(payload)
            system_health["sensors_last_seen"] = now_time

        elif topic == TOPIC_WTP_STATUS or topic.endswith("/wtp_controller/status") or "wtp_controller/status" in topic:
            wtp_controller_status.update(payload)
            wtp_controller_status["last_seen"] = now_time
            system_health["controller_last_seen"] = now_time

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

        elif topic == TOPIC_AGITATOR_STATUS or topic.endswith("/agitator_1/status") or "agitator_1/status" in topic:
            agitator_status.update(payload)
            agitator_status["last_seen"] = now_time
            system_health["agitator_last_seen"] = now_time

            if "motor" in payload:
                record_motor_state_event("agitator", payload["motor"])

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

        elif topic == TOPIC_WTP_ACTION or topic.endswith("/wtp_controller/action"):
            for k in ["motor1", "motor2", "motor3"]:
                if k in payload:
                    wtp_controller_status[k] = payload[k]
                    record_motor_state_event(k, payload[k])
            if "valve" in payload:
                v_raw = str(payload["valve"]).strip().lower()
                wtp_controller_status["valve"] = v_raw
                record_motor_state_event("valve", v_raw in ["open", "true", "1", "on"])

        elif topic == TOPIC_AGITATOR_ACTION or topic.endswith("/agitator_1/action"):
            if "motor" in payload:
                agitator_status["motor"] = payload["motor"]
                record_motor_state_event("agitator", payload["motor"])

        if "pressure_bar" in payload:
            latest_telemetry["pressure_bar"] = payload["pressure_bar"]
        if "flow_rate_lpm" in payload:
            agitator_status["flow_rate_lpm"] = payload["flow_rate_lpm"]
        if "total_liters" in payload:
            agitator_status["total_liters"] = payload["total_liters"]

    except Exception as e:
        print(f"❌ [MQTT INGESTOR] Error parsing message on {msg.topic}: {e}")

def main():
    running = True
    def stop_signal_handler(sig, frame):
        nonlocal running
        print("\n🛑 [MQTT INGESTOR] Shutting down gracefully...")
        running = False
    signal.signal(signal.SIGINT, stop_signal_handler)
    signal.signal(signal.SIGTERM, stop_signal_handler)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set(USERNAME, PASSWORD)
    client.tls_set(tls_version=ssl.PROTOCOL_TLS)
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message

    try:
        print(f"🔌 [MQTT INGESTOR] Connecting to {BROKER}:{PORT}...")
        client.connect(BROKER, PORT, keepalive=60)
        client.loop_start()
    except Exception as e:
        print(f"❌ [MQTT INGESTOR] Connect exception: {e}")

    last_snapshot = time.time()
    last_config_check = time.time()

    print("⚡ [MQTT INGESTOR] Collector loop running...")
    while running:
        now = time.time()
        
        # Periodic 5s Telemetry Snapshot into SQLite WAL
        if now - last_snapshot >= 5.0:
            try:
                db_manager.log_telemetry_snapshot(latest_telemetry, agitator_status)
            except Exception as e:
                print(f"❌ [SNAPSHOT ERROR] {e}")
            last_snapshot = now

        # Periodic sync of latest state into SQLite live_state table
        try:
            db_manager.save_live_state("combined_state", get_combined_payload())
        except Exception:
            pass

        # Periodic check for updated plant configs (every 30 seconds)
        if now - last_config_check >= 30.0:
            try:
                fresh_configs = db_manager.get_all_plant_configs()
                if fresh_configs.get("topic_sensors") != TOPIC_SENSORS:
                    client.subscribe(get_active_subscriptions())
            except Exception:
                pass
            last_config_check = now

        time.sleep(1.0)

    client.loop_stop()
    client.disconnect()
    print("👋 [MQTT INGESTOR] Daemon exited cleanly.")

if __name__ == "__main__":
    main()
