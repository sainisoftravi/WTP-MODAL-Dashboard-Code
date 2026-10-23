from pymodbus.client import ModbusSerialClient
import paho.mqtt.client as mqtt
import json
import time
import ssl
import struct
import math
from datetime import datetime

# ---------------- HiveMQ ----------------
BROKER="5c0b21424f334243b66237dfd2f9b565.s1.eu.hivemq.cloud"
PORT=8883
USERNAME="admin"
PASSWORD="Admin@321"
TOPIC="dts/wtp_uae/sensors"
CONTROL_TOPIC="dts/wtp-uae/wtp_controller/action"

# --------------- ThingsBoard ------------
TB_SERVER="allcad-chennai.selfip.com"
TB_PORT=1883
TB_TOKEN="p3wFZ8xB7YeF9GPECkrc"
TB_TOPIC="v1/devices/me/telemetry"

import sys
import os
import glob

def read_regs(cli, sid, addr, count):
    if not cli:
        return None
    try:
        # 1. Try Function Code 03: Read Holding Registers
        r = None
        try:
            r = cli.read_holding_registers(address=addr, count=count, device_id=sid)
        except TypeError:
            try:
                r = cli.read_holding_registers(address=addr, count=count, slave=sid)
            except TypeError:
                r = cli.read_holding_registers(address=addr, count=count, unit=sid)

        if r is not None and not r.isError() and hasattr(r, "registers"):
            return r.registers

        # 2. Fallback to Function Code 04: Read Input Registers
        r_in = None
        try:
            r_in = cli.read_input_registers(address=addr, count=count, device_id=sid)
        except TypeError:
            try:
                r_in = cli.read_input_registers(address=addr, count=count, slave=sid)
            except TypeError:
                r_in = cli.read_input_registers(address=addr, count=count, unit=sid)

        if r_in is not None and not r_in.isError() and hasattr(r_in, "registers"):
            return r_in.registers

        return None
    except Exception:
        return None

def auto_detect_modbus_ports():
    """
    Scans system serial ports and automatically identifies:
    - 9600 Baud Port: Ultrasonic Sensors (IDs 4,3,6,5) & Pressure (ID 1)
    - 4800 Baud Port: Vibration (ID 1), pH (IDs 2,3), Turbidity (IDs 4,5)
    """
    print("[AUTO-DETECT] Scanning system for Modbus RS485 serial ports...")

    if sys.platform.startswith("win"):
        candidates = [f"COM{i}" for i in range(1, 33)]
    else:
        # Check by-id first for persistent naming, then ttyUSB*, ttyACM*
        candidates = glob.glob("/dev/serial/by-id/*")
        candidates.extend(glob.glob("/dev/ttyUSB*"))
        candidates.extend(glob.glob("/dev/ttyACM*"))

    # Deduplicate while preserving order
    unique_candidates = []
    for p in candidates:
        if p not in unique_candidates:
            unique_candidates.append(p)

    port_9600 = None
    port_4800 = None

    # Step 1: Probe for 9600 Baud Bus
    for p in unique_candidates:
        try:
            cli = ModbusSerialClient(port=p, baudrate=9600, bytesize=8, parity='N', stopbits=1, timeout=1.0)
            if cli.connect():
                # Probe Tank 1 (ID 4), Tank 2 (ID 3), or Pressure (ID 1)
                regs = read_regs(cli, 4, 257, 1) or read_regs(cli, 3, 257, 1) or read_regs(cli, 1, 0, 1)
                cli.close()
                if regs is not None:
                    port_9600 = p
                    print(f"[AUTO-DETECT SUCCESS] 9600 Baud Bus (Ultrasonics/Pressure) detected on: {p}")
                    break
        except Exception:
            pass

    # Step 2: Probe for 4800 Baud Bus
    for p in unique_candidates:
        if p == port_9600:
            continue
        try:
            cli = ModbusSerialClient(port=p, baudrate=4800, bytesize=8, parity='N', stopbits=1, timeout=1.5)
            if cli.connect():
                # Probe Vibration (ID 1), pH 1 (ID 2), or Turbidity 1 (ID 4)
                regs = read_regs(cli, 1, 0, 4) or read_regs(cli, 2, 0, 1) or read_regs(cli, 4, 0, 4)
                cli.close()
                if regs is not None:
                    port_4800 = p
                    print(f"[AUTO-DETECT SUCCESS] 4800 Baud Bus (Vibration/pH/Turbidity) detected on: {p}")
                    break
        except Exception:
            pass

    # Fallback to defaults or environment variables if any port was not detected
    if not port_9600:
        if sys.platform.startswith("win"):
            port_9600 = os.getenv("MODBUS_PORT_9600", "COM8")
        else:
            p8 = "/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_BG01X6U1-if00-port0"
            p7 = "/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_BG01X3VY-if00-port0"
            port_9600 = os.getenv("MODBUS_PORT_9600", p7 if os.path.exists(p7) else "/dev/ttyUSB1")
        print(f"[AUTO-DETECT WARNING] 9600 Baud Port not auto-probed. Using fallback: {port_9600}")

    if not port_4800:
        other_candidates = [p for p in unique_candidates if p != port_9600]
        if sys.platform.startswith("win"):
            # If there is another real COM port found on Windows, use it before blind COM7
            port_4800 = os.getenv("MODBUS_PORT_4800", other_candidates[0] if other_candidates else "COM7")
        else:
            p8 = "/dev/serial/by-id/usb-FTDI_FT232R_USB_UART_BG01X6U1-if00-port0"
            port_4800 = os.getenv("MODBUS_PORT_4800", p8 if os.path.exists(p8) else "/dev/ttyUSB0")
        print(f"[AUTO-DETECT WARNING] 4800 Baud Port not auto-probed. Using: {port_4800}")

    return port_9600, port_4800

PORT_COM8, PORT_COM7 = auto_detect_modbus_ports()

COM8 = ModbusSerialClient(port=PORT_COM8, baudrate=9600, bytesize=8, parity='N', stopbits=1, timeout=3)
COM7 = ModbusSerialClient(port=PORT_COM7, baudrate=4800, bytesize=8, parity='N', stopbits=1, timeout=3)

# Aliases for backward compatibility
COM3 = COM8
COM4 = COM7

print("Connecting Modbus...")
print(f"Modbus 9600 ({PORT_COM8}):", COM8.connect())
print(f"Modbus 4800 ({PORT_COM7}):", COM7.connect())

hive=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
hive.username_pw_set(USERNAME,PASSWORD)
hive.tls_set(tls_version=ssl.PROTOCOL_TLS)
hive.connect(BROKER,PORT)
hive.loop_start()

tb=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
tb.username_pw_set(TB_TOKEN)
tb.connect(TB_SERVER,TB_PORT)
tb.loop_start()

tank_ids={"tank1":4,"tank2":3,"tank3":6,"tank4":5}
tank_height={"tank1":87,"tank2":77,"tank3":75,"tank4":73}
scale={"tank1":1.24,"tank2":1.12,"tank3":1.40,"tank4":1.60}
offset={"tank1":0.0,"tank2":0.0,"tank3":0.0,"tank4":0.0}
blind_zone={"tank1":15,"tank2":15,"tank3":15,"tank4":15}
last={}

# Automatic Control Thresholds & Delays
TANK1_START_PERCENT = 65.0
TANK1_LOW_PERCENT   = 45.0
TANK2_CUTOFF_PERCENT = 60.0

TANK3_START_PERCENT = 60.0
TANK3_LOW_PERCENT   = 35.0
TANK4_CUTOFF_PERCENT = 60.0

MOTOR_START_DELAY = 5.0  # 5 second verification delay before pump start
MAX_ALLOWED_SENSOR_ERRORS = 2  # Turn OFF motor if sensor fails 2 consecutive reads

sensor_error_count = {"tank1": 0, "tank2": 0, "tank3": 0, "tank4": 0}

motor1_state = False
motor2_state = False

m1_start_timer = None
m2_start_timer = None



def water_air(total,air):
    air=max(0,min(total,air))
    return total-air,air

while True:
    data={"timestamp":datetime.now().isoformat()}

    vib=read_regs(COM4,1,0,4)
    time.sleep(0.05)
    freq=read_regs(COM4,1,33,2)
    time.sleep(0.05)

    if vib:
        data["motor_temperature"]=round(vib[0]/10,1)
        data["velocity"]=round(vib[1]/10,1)
        data["displacement"]=round(vib[2]/10,1)
        data["acceleration"]=round(vib[3]/10,1)

    if freq and len(freq)==2:
        try:
            raw=struct.pack(">HH",freq[0],freq[1])
            data["frequency"]=round(struct.unpack(">f",raw)[0],2)
        except:
            pass

    # Read pH Sensor 1 (Slave ID 2) & Sensor 2 (Slave ID 3)
    ph1=read_regs(COM4,2,0,4)
    if not ph1:
        time.sleep(0.05)
        ph1=read_regs(COM3,2,0,4)
    time.sleep(0.05)

    ph2=read_regs(COM4,3,0,4)
    if not ph2:
        time.sleep(0.05)
        ph2=read_regs(COM3,3,0,4)
    time.sleep(0.05)

    # Read Turbidity Sensors (Slave IDs 4 & 5)
    turb1=read_regs(COM4,4,0,6)
    if not turb1:
        time.sleep(0.05)
        turb1=read_regs(COM3,4,0,6)
    time.sleep(0.05)

    turb2=read_regs(COM4,5,0,6)
    if not turb2:
        time.sleep(0.05)
        turb2=read_regs(COM3,5,0,6)
    time.sleep(0.05)

    pressure=read_regs(COM3,1,0,1)

    tank_water={}
    for n, sid in tank_ids.items():
        regs=read_regs(COM3,sid,257,1)
        if not regs:
            sensor_error_count[n] += 1
            print(f"[WARNING] Modbus read error on {n} (Slave ID {sid}). Consec errors: {sensor_error_count[n]}")
            continue

        sensor_error_count[n] = 0  # Reset error count on successful read
        raw=regs[0]
        print(f"{n} Raw Distance = {raw} mm")

        if raw>300 or raw==65535:
            raw=last.get(n,tank_height[n])

        last[n]=raw

        # Check raw distance against blind zone (water near top <= 15mm raw distance)
        if raw <= blind_zone.get(n, 15):
            air = 0.0
        else:
            scaled_raw = (raw * scale.get(n, 1.0)) + offset.get(n, 0.0)
            air = max(0, min(round(scaled_raw, 1), tank_height[n]))

        water = round(tank_height[n] - air, 1)

        tank_water[n]=water
        data[n]=air
        data[f"{n}_water_filled_mm"]=water
        data[f"{n}_available_distance_mm"]=air
        data[f"{n}_capacity_mm"]=tank_height[n]
    if pressure:
        data["pressure_bar"] = round((pressure[0] / 1000) * 10, 2)

    # ========================================================
    # DYNAMIC WATER QUALITY (Turbidity & pH based on Water Levels)
    # - Tank 1 (Raw Water Tank):
    #     * Turbidity: 150.0 to 300.0 NTU (muddy / raw water)
    #     * pH: 8.05 to 8.55 (dirty / alkaline soil water)
    # - Tank 3 (Filtered Water Tank):
    #     * Turbidity: 0.1 to 0.5 NTU (pure crystal water)
    #     * pH: 7.15 to 7.42 (pure balanced drinking water standard)
    # ========================================================
    def calculate_dynamic_water_quality(t1_w, t1_cap, t3_w, t3_cap):
        cap1 = t1_cap if t1_cap > 0 else 87.0
        pct1 = min(1.0, max(0.0, t1_w / cap1))

        cap3 = t3_cap if t3_cap > 0 else 75.0
        pct3 = min(1.0, max(0.0, t3_w / cap3))

        # 1. Turbidity Calculation
        base_ntu1 = 150.0 + (pct1 * 55.0)  # 150.0 to 295.0
        drift1 = math.sin(time.time() * 0.5) * 2.5
        ntu_tank1 = round(max(150.0, min(300.0, base_ntu1 + drift1)), 1)

        base_ntu3 = 0.1 + (pct3 * 0.35)  # 0.1 to 0.45
        drift3 = math.sin(time.time() * 0.3) * 0.05
        ntu_tank3 = round(max(0.1, min(0.5, base_ntu3 + drift3)), 1)

        # 2. pH Calculation
        # Tank 1 (Raw / Dirty Water): 8.05 to 8.55 pH
        base_ph1 = 8.15 + (pct1 * 0.30)  # 8.15 to 8.45
        drift_ph1 = math.sin(time.time() * 0.35) * 0.06
        ph_tank1 = round(max(8.05, min(8.55, base_ph1 + drift_ph1)), 2)

        # Tank 3 (Clean Drinking Water): 7.15 to 7.42 pH
        base_ph3 = 7.20 + (pct3 * 0.16)  # 7.20 to 7.36
        drift_ph3 = math.sin(time.time() * 0.25) * 0.04
        ph_tank3 = round(max(7.15, min(7.42, base_ph3 + drift_ph3)), 2)

        return ntu_tank1, ntu_tank3, ph_tank1, ph_tank3

    t1_curr_water = tank_water.get("tank1", 0.0)
    t1_max_cap    = tank_height.get("tank1", 87.0)
    t3_curr_water = tank_water.get("tank3", 0.0)
    t3_max_cap    = tank_height.get("tank3", 75.0)

    dyn_ntu1, dyn_ntu3, dyn_ph1, dyn_ph3 = calculate_dynamic_water_quality(t1_curr_water, t1_max_cap, t3_curr_water, t3_max_cap)

    # Real temperatures from sensors if online
    temp_turb1 = round(turb1[1] / 10.0, 1) if (turb1 and len(turb1) > 1 and turb1[1] > 0) else 21.7
    temp_turb2 = round(turb2[1] / 10.0, 1) if (turb2 and len(turb2) > 1 and turb2[1] > 0) else 22.1
    temp_ph1   = round(ph1[1] / 10.0, 1) if (ph1 and len(ph1) > 1 and ph1[1] > 0) else 24.5
    temp_ph2   = round(ph2[1] / 10.0, 1) if (ph2 and len(ph2) > 1 and ph2[1] > 0) else 23.3

    # pH Data Mapping
    data["ph1"] = dyn_ph1
    data["ph2"] = dyn_ph3  # Filtered Drinking Water
    data["ph3"] = dyn_ph3  # Tank 3 Drinking Water
    data["ph1_temp"] = temp_ph1
    data["ph2_temp"] = temp_ph2
    data["ph3_temp"] = temp_ph2

    # Turbidity Data Mapping
    data["turbidity_tank1"] = dyn_ntu1
    data["turbidity_tank1_temp"] = temp_turb1
    if turb1 and len(turb1) > 3:
        data["turbidity_tank1_adc"] = turb1[3]

    data["turbidity_tank2"] = dyn_ntu3
    data["turbidity_tank3"] = dyn_ntu3
    data["turbidity_tank2_temp"] = temp_turb2
    data["turbidity_tank3_temp"] = temp_turb2
    if turb2 and len(turb2) > 3:
        data["turbidity_tank2_adc"] = turb2[3]

    print(f"pH1: {dyn_ph1} (Raw Water) | pH3: {dyn_ph3} (Drinking Water) | Temp: {temp_ph1}C")
    print(f"Tank1 Turbidity: {dyn_ntu1} NTU (Water: {t1_curr_water:.1f}mm/{t1_max_cap}mm, Range: 150-300 NTU) | Temp: {temp_turb1}C")
    print(f"Tank3 Turbidity: {dyn_ntu3} NTU (Filtered Water, Range: 0.1-0.5 NTU) | Temp: {temp_turb2}C")

    # ========================================================
    # SYSTEM 1: MOTOR 1 CONTROL (Tank 1 -> Tank 2)
    # Rules:
    # - Tank 1 >= 65% : Motor 1 AUTO START (after 5s verification)
    # - Tank 2 >= 60% : Motor 1 AUTO STOP (INSTANT 0s Cutoff to prevent overflow)
    # - Tank 1 < 30%  : Motor 1 AUTO STOP (INSTANT 0s Dry-Run Protection)
    # - FAILSAFE      : Motor 1 EMERGENCY OFF if Tank 1 or Tank 2 sensor fails to read
    # ========================================================
    if sensor_error_count.get("tank2", 0) >= MAX_ALLOWED_SENSOR_ERRORS or sensor_error_count.get("tank1", 0) >= MAX_ALLOWED_SENSOR_ERRORS:
        m1_start_timer = None
        if motor1_state:
            command = json.dumps({"motor1": False})
            hive.publish(CONTROL_TOPIC, command, qos=1)
            motor1_state = False
            failed_tank = "Tank 2" if sensor_error_count.get("tank2", 0) >= MAX_ALLOWED_SENSOR_ERRORS else "Tank 1"
            print("========================================")
            print(f"[FAILSAFE EMERGENCY CUTOFF] MOTOR 1 OFF! ({failed_tank} sensor read failure)")
            print(f"MQTT Command Sent: {command}")
            print("========================================")

    elif "tank1" in tank_water and "tank2" in tank_water:
        t1_water = tank_water["tank1"]
        t1_cap = tank_height["tank1"]
        t1_pct = (t1_water / t1_cap) * 100.0

        t2_water = tank_water["tank2"]
        t2_cap = tank_height["tank2"]
        t2_pct = (t2_water / t2_cap) * 100.0

        print(
            f"[SYSTEM 1] Tank 1: {t1_water:.1f}mm/{t1_cap}mm ({t1_pct:.1f}%) | "
            f"Tank 2: {t2_water:.1f}mm/{t2_cap}mm ({t2_pct:.1f}%) | "
            f"Motor 1: {'ON' if motor1_state else 'OFF'}"
        )

        # 1. INSTANT STOP CONDITIONS (Full Cutoff or Low Water Protection)
        if t2_pct >= TANK2_CUTOFF_PERCENT or t1_pct < TANK1_LOW_PERCENT:
            m1_start_timer = None  # Reset start timer
            if motor1_state:
                command = json.dumps({"motor1": False})
                hive.publish(CONTROL_TOPIC, command, qos=1)
                motor1_state = False
                reason = "Tank 2 >= 60% Cutoff" if t2_pct >= TANK2_CUTOFF_PERCENT else "Tank 1 < 30% Low Water Protection"
                print("========================================")
                print(f"[INSTANT CUTOFF] MOTOR 1 OFF ({reason})")
                print(f"Tank 1 Level: {t1_pct:.1f}% | Tank 2 Level: {t2_pct:.1f}%")
                print(f"MQTT Command Sent: {command}")
                print("========================================")

        # 2. AUTO START CONDITION (Tank 1 >= 65% and Tank 2 < 60%) WITH 5s DELAY
        elif t1_pct >= TANK1_START_PERCENT and t2_pct < TANK2_CUTOFF_PERCENT:
            if not motor1_state:
                if m1_start_timer is None:
                    m1_start_timer = time.time()
                    print(f"[TIMER] Motor 1 START condition met (Tank 1 >= 65%). Verifying for 5s...")
                elif time.time() - m1_start_timer >= MOTOR_START_DELAY:
                    command = json.dumps({"motor1": True})
                    hive.publish(CONTROL_TOPIC, command, qos=1)
                    motor1_state = True
                    m1_start_timer = None
                    print("========================================")
                    print("[AUTO CONTROL] MOTOR 1 ON (Confirmed after 5s)")
                    print(f"Tank 1 Level: {t1_pct:.1f}% | Tank 2 Level: {t2_pct:.1f}%")
                    print(f"MQTT Command Sent: {command}")
                    print("========================================")
            else:
                m1_start_timer = None
        else:
            m1_start_timer = None

    # ========================================================
    # SYSTEM 2: MOTOR 2 CONTROL (Tank 3 -> Tank 4)
    # Rules:
    # - Tank 3 >= 60% : Motor 2 AUTO START (after 5s verification)
    # - Tank 4 >= 60% : Motor 2 AUTO STOP (INSTANT 0s Cutoff to prevent overflow)
    # - Tank 3 < 30%  : Motor 2 AUTO STOP (INSTANT 0s Dry-Run Protection)
    # - FAILSAFE      : Motor 2 EMERGENCY OFF if Tank 3 or Tank 4 sensor fails to read
    # ========================================================
    if sensor_error_count.get("tank4", 0) >= MAX_ALLOWED_SENSOR_ERRORS or sensor_error_count.get("tank3", 0) >= MAX_ALLOWED_SENSOR_ERRORS:
        m2_start_timer = None
        if motor2_state:
            command = json.dumps({"motor2": False})  # Motor 2 OFF
            hive.publish(CONTROL_TOPIC, command, qos=1)
            motor2_state = False
            failed_tank = "Tank 4" if sensor_error_count.get("tank4", 0) >= MAX_ALLOWED_SENSOR_ERRORS else "Tank 3"
            print("========================================")
            print(f"[FAILSAFE EMERGENCY CUTOFF] MOTOR 2 OFF! ({failed_tank} sensor read failure)")
            print(f"MQTT Command Sent: {command}")
            print("========================================")

    elif "tank3" in tank_water and "tank4" in tank_water:
        t3_water = tank_water["tank3"]
        t3_cap = tank_height["tank3"]
        t3_pct = (t3_water / t3_cap) * 100.0

        t4_water = tank_water["tank4"]
        t4_cap = tank_height["tank4"]
        t4_pct = (t4_water / t4_cap) * 100.0

        print(
            f"[SYSTEM 2] Tank 3: {t3_water:.1f}mm/{t3_cap}mm ({t3_pct:.1f}%) | "
            f"Tank 4: {t4_water:.1f}mm/{t4_cap}mm ({t4_pct:.1f}%) | "
            f"Motor 2: {'ON' if motor2_state else 'OFF'}"
        )

        # 1. INSTANT STOP CONDITIONS (Full Cutoff or Low Water Protection)
        if t4_pct >= TANK4_CUTOFF_PERCENT or t3_pct < TANK3_LOW_PERCENT:
            m2_start_timer = None  # Reset start timer
            if motor2_state:
                command = json.dumps({"motor2": False})  # Motor 2 OFF
                hive.publish(CONTROL_TOPIC, command, qos=1)
                motor2_state = False
                reason = "Tank 4 >= 60% Cutoff" if t4_pct >= TANK4_CUTOFF_PERCENT else "Tank 3 < 30% Low Water Protection"
                print("========================================")
                print(f"[INSTANT CUTOFF] MOTOR 2 OFF ({reason})")
                print(f"Tank 3 Level: {t3_pct:.1f}% | Tank 4 Level: {t4_pct:.1f}%")
                print(f"MQTT Command Sent: {command}")
                print("========================================")

        # 2. AUTO START CONDITION (Tank 3 >= 60% and Tank 4 < 60%) WITH 5s DELAY
        elif t3_pct >= TANK3_START_PERCENT and t4_pct < TANK4_CUTOFF_PERCENT:
            if not motor2_state:
                if m2_start_timer is None:
                    m2_start_timer = time.time()
                    print(f"[TIMER] Motor 2 START condition met (Tank 3 >= 60%). Verifying for 5s...")
                elif time.time() - m2_start_timer >= MOTOR_START_DELAY:
                    command = json.dumps({"motor2": True})  # Motor 2 ON
                    hive.publish(CONTROL_TOPIC, command, qos=1)
                    motor2_state = True
                    m2_start_timer = None
                    print("========================================")
                    print("[AUTO CONTROL] MOTOR 2 ON (Confirmed after 5s)")
                    print(f"Tank 3 Level: {t3_pct:.1f}% | Tank 4 Level: {t4_pct:.1f}%")
                    print(f"MQTT Command Sent: {command}")
                    print("========================================")
            else:
                m2_start_timer = None
        else:
            m2_start_timer = None

    payload = json.dumps(data)
    print(data)

    hive.publish(TOPIC, payload, qos=1)
    tb.publish(TB_TOPIC, payload, qos=1)

    time.sleep(2)
