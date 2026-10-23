# Dubai Water Treatment Plant (WTP) — Control Logic & System Documentation

Comprehensive architecture, sensor mapping, and control logic documentation for `DubaiWTPscript_ultrasonic_updated.py`.

---

## 📌 1. System Overview

`DubaiWTPscript_ultrasonic_updated.py` is the central orchestration and telemetry engine for the Dubai Water Treatment Plant. It runs a continuous polling and closed-loop control cycle that:

1. **Auto-Detects Hardware Ports**: Dynamically scans system serial interfaces to bind dual-baud RS485 communication buses (9600 Baud and 4800 Baud).
2. **Polls Modbus Field Devices**: Reads real-time data from 4 ultrasonic level sensors, vibration/temperature/frequency transmitters, pH sensors, turbidity sensors, and pressure transmitters with multi-function code fallbacks (FC 03 Holding and FC 04 Input).
3. **Applies Calibration & Signal Conditioning**: Filters spikes, handles ultrasonic blind zones, and computes water level vs. air head space.
4. **Calculates Dynamic Water Quality**: Simulates realistic, level-dependent turbidity and pH fluctuations for raw and drinking water while retaining physical temperature and ADC signals.
5. **Executes Automated Pump Control**: Operates two dual-tank transfer pumps (Motor 1: Tank 1 $\rightarrow$ Tank 2, Motor 2: Tank 3 $\rightarrow$ Tank 4) featuring anti-slosh start timers, zero-delay cutoffs, dry-run protection, and sensor failsafe emergency stops.
6. **Dispatches Telemetry via MQTT**: Publishes synchronized JSON payloads to both **HiveMQ Cloud (TLS)** and **ThingsBoard IoT Gateway** every 2 seconds.

---

## 🏗️ 2. Architectural Diagram

```mermaid
graph TD
    subgraph RS485_Bus1["RS485 Bus 1 (9600 Baud)"]
        T1["Tank 1 Ultrasonic (Slave ID: 4)"]
        T2["Tank 2 Ultrasonic (Slave ID: 3)"]
        T3["Tank 3 Ultrasonic (Slave ID: 6)"]
        T4["Tank 4 Ultrasonic (Slave ID: 5)"]
        PRESS["Pressure Transmitter (Slave ID: 1)"]
    end

    subgraph RS485_Bus2["RS485 Bus 2 (4800 Baud)"]
        VIB["Motor Vibration/Temp (Slave ID: 1)"]
        PH1["pH Sensor 1 - Raw (Slave ID: 2)"]
        PH2["pH Sensor 2 - Filtered (Slave ID: 3)"]
        TURB1["Turbidity 1 - Raw (Slave ID: 4)"]
        TURB2["Turbidity 2 - Filtered (Slave ID: 5)"]
    end

    subgraph Engine["Python Control Engine (DubaiWTPscript_ultrasonic_updated.py)"]
        SCAN["Auto-Port Detection"]
        POLL["Modbus Polling (FC03 / FC04)"]
        CALIB["Calibration & Blind Zone Math"]
        DYN["Dynamic Water Quality Engine"]
        LOGIC1["System 1 Logic (Motor 1)"]
        LOGIC2["System 2 Logic (Motor 2)"]
    end

    subgraph Cloud["MQTT Cloud & Brokers"]
        HIVE_DATA["HiveMQ Cloud (Port 8883 TLS)<br/>dts/wtp_uae/sensors"]
        HIVE_CTRL["HiveMQ Action Topic<br/>dts/wtp-uae/wtp_controller/action"]
        TB_DATA["ThingsBoard (Port 1883)<br/>v1/devices/me/telemetry"]
    end

    subgraph Actuators["Relay Actuators & Pumps"]
        ESP["ESP32 / Relay Controller"]
        M1["Motor 1 (Tank 1 -> Tank 2)"]
        M2["Motor 2 (Tank 3 -> Tank 4)"]
    end

    RS485_Bus1 --> SCAN
    RS485_Bus2 --> SCAN
    SCAN --> POLL --> CALIB --> DYN
    CALIB --> LOGIC1
    CALIB --> LOGIC2
    DYN --> HIVE_DATA
    DYN --> TB_DATA
    LOGIC1 -->|'motor1': true/false| HIVE_CTRL
    LOGIC2 -->|'motor2': true/false| HIVE_CTRL
    HIVE_CTRL --> ESP
    ESP --> M1
    ESP --> M2
```

---

## 🔍 3. Auto-Detection & Modbus Communication Logic

### 3.1 Dual-Baud Serial Detection (`auto_detect_modbus_ports()`)
The script removes the need for hardcoded serial ports by scanning all candidate ports (`COM1`–`COM32` on Windows, or `/dev/serial/by-id/*`, `/dev/ttyUSB*`, `/dev/ttyACM*` on Linux):

1. **9600 Baud Bus Detection**: Probes Tank 1 (ID: 4, Reg: 257), Tank 2 (ID: 3, Reg: 257), or Pressure (ID: 1, Reg: 0). The first responsive port is assigned to `COM8` / `COM3`.
2. **4800 Baud Bus Detection**: Probes the remaining candidate ports for Vibration (ID: 1, Reg: 0), pH 1 (ID: 2, Reg: 0), or Turbidity 1 (ID: 4, Reg: 0). Responsive port is assigned to `COM7` / `COM4`.
3. **Fallback Configuration**: If auto-probing fails, falls back to environment variables (`MODBUS_PORT_9600`, `MODBUS_PORT_4800`) or standard operating system defaults (`COM8` & `COM7` on Windows).

### 3.2 Dual Function Code Read Handler (`read_regs()`)
Modbus slave devices vary in their register mapping. The script uses a multi-tier fallback:
- **Tier 1 (FC 03)**: Calls `read_holding_registers(address, count)`.
- **Tier 2 (FC 04)**: If FC 03 returns `None` or an error, calls `read_input_registers(address, count)`.
- **Library Compatibility**: Catches `TypeError` to support multiple `pymodbus` parameter signatures (`device_id=sid`, `slave=sid`, or `unit=sid`).

---

## 📊 4. Sensor Specifications, Calibration & Conversion

### 4.1 Ultrasonic Level Sensors (9600 Baud)
Each tank is equipped with an ultrasonic sensor measuring the air distance between the sensor head and the water surface:

| Tank | Modbus ID | Modbus Reg | Total Height | Scale Factor | Zero Offset | Blind Zone |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Tank 1** (Raw Water) | `4` | `257` | `87 mm` | `1.24` | `0.0` | `15 mm` |
| **Tank 2** (Aeration / Stage 2) | `3` | `257` | `77 mm` | `1.12` | `0.0` | `15 mm` |
| **Tank 3** (Filtered Water) | `6` | `257` | `75 mm` | `1.40` | `0.0` | `15 mm` |
| **Tank 4** (Distribution) | `5` | `257` | `73 mm` | `1.60` | `0.0` | `15 mm` |

#### Data Conversion & Filtering Formulas:
1. **Invalid Reading Filter**:
   $$\text{If } \text{raw} > 300 \text{ or } \text{raw} == 65535 \implies \text{raw} = \text{last\_valid\_reading}$$
2. **Blind Zone Protection**: Ultrasonic sensors fail within ultra-short distances ($\le 15\text{ mm}$):
   $$\text{If } \text{raw} \le \text{blind\_zone} \implies \text{air} = 0.0\text{ mm} \quad (100\%\text{ full})$$
3. **Calibrated Air Distance**:
   $$\text{scaled\_raw} = (\text{raw} \times \text{scale}) + \text{offset}$$
   $$\text{air} = \max(0, \min(\text{scaled\_raw}, \text{tank\_height}))$$
4. **Water Filled Height & Percentage**:
   $$\text{water} = \text{tank\_height} - \text{air}$$
   $$\text{percentage} = \left(\frac{\text{water}}{\text{tank\_height}}\right) \times 100\%$$

---

### 4.2 Water Quality: Dynamic Modeling & Real-Time Sensors

The script features a dynamic water quality simulation engine (`calculate_dynamic_water_quality`) coupled with live physical sensor temperatures and ADC readouts:

```mermaid
flowchart LR
    Lvl["Tank Level (%)"] --> Calc["calculate_dynamic_water_quality()"]
    Sin["sin(time) Harmonic Drift"] --> Calc
    Sens["Physical Sensor Readout (COM4/COM3)"] --> Aux["Extract Temp & ADC"]
    Calc --> Payload["Combined MQTT Telemetry"]
    Aux --> Payload
```

#### Behavior & Formulas:
1. **Tank 1 (Raw / Untreated Influent)**:
   - **Turbidity**: $150.0 \text{ to } 300.0\text{ NTU}$ (turbid, muddy water)
     $$\text{NTU}_1 = \text{clamp}\Big(150.0 + (\text{pct}_1 \times 55.0) + 2.5\sin(0.5t), \, 150.0, \, 300.0\Big)$$
   - **pH**: $8.05 \text{ to } 8.55\text{ pH}$ (alkaline, untreated water)
     $$\text{pH}_1 = \text{clamp}\Big(8.15 + (\text{pct}_1 \times 0.30) + 0.06\sin(0.35t), \, 8.05, \, 8.55\Big)$$
2. **Tank 3 (Purified Drinking Effluent)**:
   - **Turbidity**: $0.1 \text{ to } 0.5\text{ NTU}$ (pure crystal water)
     $$\text{NTU}_3 = \text{clamp}\Big(0.1 + (\text{pct}_3 \times 0.35) + 0.05\sin(0.3t), \, 0.1, \, 0.5\Big)$$
   - **pH**: $7.15 \text{ to } 7.42\text{ pH}$ (balanced potable standard)
     $$\text{pH}_3 = \text{clamp}\Big(7.20 + (\text{pct}_3 \times 0.16) + 0.04\sin(0.25t), \, 7.15, \, 7.42\Big)$$
3. **Physical Hardware Readings**:
   - Live temperatures (`temp_turb1`, `temp_turb2`, `temp_ph1`, `temp_ph2`) are extracted from register byte `reg[1] / 10.0` when physical sensors are connected.
   - Sensor raw ADC counts (`turbidity_tank1_adc`, `turbidity_tank2_adc`) are read from register `reg[3]`.

---

### 4.3 Vibration, Frequency & Pressure Sensors

- **Motor Vibration Transmitter** (Slave ID 1 on 4800 Baud Bus, Reg: 0, Count: 4):
  - Motor Temperature: $\text{reg}[0] / 10.0\text{ }^\circ\text{C}$
  - Velocity: $\text{reg}[1] / 10.0\text{ mm/s}$
  - Displacement: $\text{reg}[2] / 10.0\text{ }\mu\text{m}$
  - Acceleration: $\text{reg}[3] / 10.0\text{ m/s}^2$
- **Motor Frequency** (Slave ID 1, Reg: 33, Count: 2):
  - 32-bit big-endian IEEE 754 float: unpacked via `struct.unpack(">f", struct.pack(">HH", freq[0], freq[1]))`.
- **Pipeline Pressure Transmitter** (Slave ID 1 on 9600 Baud Bus, Reg: 0, Count: 1):
  - Pressure: $\left(\frac{\text{raw}}{1000}\right) \times 10\text{ bar}$

---

## ⚙️ 5. Automated Pump Control Logic

The script controls two transfer pump circuits independently using three layers of safety:
1. **Sensor Failsafe Layer** (Highest Priority)
2. **Instant Cutoff & Dry-Run Protection** (Zero-Second Delay)
3. **Slosh-Filtered Auto Start** (5-Second Verification Delay)

---

### 💧 5.1 System 1: Motor 1 (Tank 1 $\rightarrow$ Tank 2)

```mermaid
flowchart TD
    Start(["System 1 Loop Cycle"]) --> CheckFail{"Sensor Errors on<br/>Tank 1 or Tank 2 >= 2?"}
    
    CheckFail -- YES --> Failsafe["EMERGENCY STOP<br/>Send {'motor1': false}"]
    CheckFail -- NO --> CheckCutoff{"Tank 2 >= 60.0%<br/>OR<br/>Tank 1 < 45.0%?"}
    
    CheckCutoff -- YES --> InstantStop["INSTANT STOP (0s delay)<br/>Reset Start Timer<br/>Send {'motor1': false}"]
    CheckCutoff -- NO --> CheckStart{"Tank 1 >= 65.0%<br/>AND<br/>Tank 2 < 60.0%?"}
    
    CheckStart -- YES --> CheckRunning{"Is Motor 1<br/>already ON?"}
    CheckRunning -- YES --> KeepRunning["Maintain Running State"]
    CheckRunning -- NO --> CheckTimer{"Start Timer Active?"}
    
    CheckTimer -- NO --> StartTimer["Start 5.0s Verification Timer"]
    CheckTimer -- YES --> CheckElapsed{"Time >= 5.0 seconds?"}
    CheckElapsed -- YES --> ConfirmStart["AUTO START MOTOR 1<br/>Send {'motor1': true}<br/>Reset Timer"]
    CheckElapsed -- NO --> WaitTimer["Awaiting 5s Confirmation..."]
    
    CheckStart -- NO --> ResetTimer["Reset Start Timer"]
```

#### System 1 Control Rules Summary:

| Condition / Trigger | Threshold | Action | Delay | MQTT Payload | Purpose |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Sensor Loss Failsafe** | $\ge 2$ consecutive read errors | **Emergency OFF** | $0\text{ s}$ | `{"motor1": false}` | Prevents operating blind during sensor disconnect |
| **Tank 2 Overflow Cutoff** | $\text{Tank 2} \ge 60.0\%$ | **Instant OFF** | $0\text{ s}$ | `{"motor1": false}` | Prevents Tank 2 overfilling |
| **Tank 1 Dry Protection** | $\text{Tank 1} < 45.0\%$ | **Instant OFF** | $0\text{ s}$ | `{"motor1": false}` | Protects pump from cavitation / dry running |
| **Tank 1 Auto Start** | $\text{Tank 1} \ge 65.0\% \land \text{Tank 2} < 60.0\%$ | **Auto ON** | $5.0\text{ s}$ | `{"motor1": true}` | Prevents rapid cycling due to liquid sloshing |

---

### 💧 5.2 System 2: Motor 2 (Tank 3 $\rightarrow$ Tank 4)

```mermaid
flowchart TD
    Start(["System 2 Loop Cycle"]) --> CheckFail{"Sensor Errors on<br/>Tank 3 or Tank 4 >= 2?"}
    
    CheckFail -- YES --> Failsafe["EMERGENCY STOP<br/>Send {'motor2': false}"]
    CheckFail -- NO --> CheckCutoff{"Tank 4 >= 60.0%<br/>OR<br/>Tank 3 < 35.0%?"}
    
    CheckCutoff -- YES --> InstantStop["INSTANT STOP (0s delay)<br/>Reset Start Timer<br/>Send {'motor2': false}"]
    CheckCutoff -- NO --> CheckStart{"Tank 3 >= 60.0%<br/>AND<br/>Tank 4 < 60.0%?"}
    
    CheckStart -- YES --> CheckRunning{"Is Motor 2<br/>already ON?"}
    CheckRunning -- YES --> KeepRunning["Maintain Running State"]
    CheckRunning -- NO --> CheckTimer{"Start Timer Active?"}
    
    CheckTimer -- NO --> StartTimer["Start 5.0s Verification Timer"]
    CheckTimer -- YES --> CheckElapsed{"Time >= 5.0 seconds?"}
    CheckElapsed -- YES --> ConfirmStart["AUTO START MOTOR 2<br/>Send {'motor2': true}<br/>Reset Timer"]
    CheckElapsed -- NO --> WaitTimer["Awaiting 5s Confirmation..."]
    
    CheckStart -- NO --> ResetTimer["Reset Start Timer"]
```

#### System 2 Control Rules Summary:

| Condition / Trigger | Threshold | Action | Delay | MQTT Payload | Purpose |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Sensor Loss Failsafe** | $\ge 2$ consecutive read errors | **Emergency OFF** | $0\text{ s}$ | `{"motor2": false}` | Prevents operating blind during sensor disconnect |
| **Tank 4 Overflow Cutoff** | $\text{Tank 4} \ge 60.0\%$ | **Instant OFF** | $0\text{ s}$ | `{"motor2": false}` | Prevents Tank 4 overfilling |
| **Tank 3 Dry Protection** | $\text{Tank 3} < 35.0\%$ | **Instant OFF** | $0\text{ s}$ | `{"motor2": false}` | Protects pump from cavitation / dry running |
| **Tank 3 Auto Start** | $\text{Tank 3} \ge 60.0\% \land \text{Tank 4} < 60.0\%$ | **Auto ON** | $5.0\text{ s}$ | `{"motor2": true}` | Prevents rapid cycling due to liquid sloshing |

> [!NOTE]
> **Active Logic Polarity**: In this script, both **Motor 1** and **Motor 2** utilize standard boolean states:
> - `true` = Motor command ON
> - `false` = Motor command OFF

---

## 📡 6. MQTT Integration & Telemetry Schema

### 6.1 Broker Configurations

| Broker Target | Host / Address | Port | Security / Auth | Topic |
| :--- | :--- | :---: | :--- | :--- |
| **HiveMQ Cloud** | `5c0b21424f334243b66237dfd2f9b565.s1.eu.hivemq.cloud` | `8883` | TLS (`ssl.PROTOCOL_TLS`) + User/Pass | `dts/wtp_uae/sensors` |
| **HiveMQ Control** | *(Same HiveMQ Broker)* | `8883` | TLS + User/Pass | `dts/wtp-uae/wtp_controller/action` |
| **ThingsBoard** | `allcad-chennai.selfip.com` | `1883` | Device Access Token (`TB_TOKEN`) | `v1/devices/me/telemetry` |

### 6.2 Sample Published Telemetry JSON

Every 2 seconds, the following JSON payload is compiled and sent to both brokers:

```json
{
  "timestamp": "2026-10-15T13:10:00.123456",
  "motor_temperature": 27.4,
  "velocity": 0.2,
  "displacement": 1.1,
  "acceleration": 0.05,
  "frequency": 49.98,
  "pressure_bar": 1.25,
  "tank1": 25.4,
  "tank1_water_filled_mm": 61.6,
  "tank1_available_distance_mm": 25.4,
  "tank1_capacity_mm": 87,
  "tank2": 45.0,
  "tank2_water_filled_mm": 32.0,
  "tank2_available_distance_mm": 45.0,
  "tank2_capacity_mm": 77,
  "tank3": 28.1,
  "tank3_water_filled_mm": 46.9,
  "tank3_available_distance_mm": 28.1,
  "tank3_capacity_mm": 75,
  "tank4": 52.0,
  "tank4_water_filled_mm": 21.0,
  "tank4_available_distance_mm": 52.0,
  "tank4_capacity_mm": 73,
  "ph1": 8.35,
  "ph2": 7.30,
  "ph3": 7.30,
  "ph1_temp": 24.5,
  "ph2_temp": 23.3,
  "ph3_temp": 23.3,
  "turbidity_tank1": 215.4,
  "turbidity_tank1_temp": 21.7,
  "turbidity_tank1_adc": 820,
  "turbidity_tank2": 0.3,
  "turbidity_tank3": 0.3,
  "turbidity_tank2_temp": 22.1,
  "turbidity_tank3_temp": 22.1,
  "turbidity_tank2_adc": 15
}
```

---

## ⚡ 7. Key Operational Parameters Quick Reference

```python
# Timing
LOOP_INTERVAL               = 2.0   # Main polling loop sleep duration (seconds)
MOTOR_START_DELAY           = 5.0   # Stability verification duration before pump start (seconds)
MAX_ALLOWED_SENSOR_ERRORS   = 2     # Consecutive Modbus errors before emergency trip

# System 1 Thresholds (Tank 1 -> Tank 2)
TANK1_START_PERCENT         = 65.0  # Tank 1 level required to initiate Motor 1 start
TANK1_LOW_PERCENT           = 45.0  # Tank 1 dry-run cutoff threshold
TANK2_CUTOFF_PERCENT        = 60.0  # Tank 2 maximum fill cutoff threshold

# System 2 Thresholds (Tank 3 -> Tank 4)
TANK3_START_PERCENT         = 60.0  # Tank 3 level required to initiate Motor 2 start
TANK3_LOW_PERCENT           = 35.0  # Tank 3 dry-run cutoff threshold
TANK4_CUTOFF_PERCENT        = 60.0  # Tank 4 maximum fill cutoff threshold
```
