# Dubai Water Treatment Plant (WTP) - Automatic Pump Control & Monitoring System

An automated IoT monitoring and pump control system for water treatment operations. The system reads telemetry from Modbus RS485 sensors (Ultrasonic level sensors, Vibration, Temperature, Frequency, pH, Turbidity, Pressure) and manages two dual-tank pumping systems via MQTT.

---

## 🏗️ System Architecture

```mermaid
graph TD
    subgraph Sensors["Modbus RS485 Sensors"]
        US1["Tank 1 Ultrasonic (ID: 4)"]
        US2["Tank 2 Ultrasonic (ID: 3)"]
        US3["Tank 3 Ultrasonic (ID: 6)"]
        US4["Tank 4 Ultrasonic (ID: 5)"]
        VIB["Motor Temp & Vibration (ID: 1)"]
        PH1["pH Sensor 1 (ID: 2)"]
        PH2["pH Sensor 2 (ID: 3)"]
        TURB1["Turbidity Sensor 1 (ID: 4)"]
        TURB2["Turbidity Sensor 2 (ID: 5)"]
        PRESS["Pressure Sensor (ID: 1)"]
    end

    subgraph Ports["Serial Communication"]
        COM3["/dev/ttyUSB0 (9600 Baud)"]
        COM4["/dev/ttyUSB1 (4800 Baud)"]
    end

    subgraph Controller["Python Control Engine"]
        SCRIPT["Cutoff_script.py / DubaiWTPscript_ultrasonic_updated.py"]
    end

    subgraph Brokers["Cloud MQTT Brokers"]
        HIVE["HiveMQ (port 8883 TLS)\ndts/wtp_uae/sensors"]
        TB["ThingsBoard (port 1883)\nv1/devices/me/telemetry"]
        CTRL["HiveMQ Action Topic\ndts/wtp-uae/wtp_controller/action"]
    end

    subgraph Motors["Physical Actuators"]
        ESP["ESP32 Relay Controller"]
        M1["Pump 1 (Tank 1 -> Tank 2)"]
        M2["Pump 2 (Tank 3 -> Tank 4)"]
    end

    US1 & US2 & US3 & US4 & PRESS --> COM3
    VIB & PH1 & PH2 & TURB1 & TURB2 --> COM4

    COM3 & COM4 --> SCRIPT
    SCRIPT --> HIVE
    SCRIPT --> TB
    SCRIPT -->|Publish Motor Commands| CTRL
    CTRL --> ESP
    ESP --> M1
    ESP --> M2
```

---

## ⚙️ Tank Specifications & Calibration Settings

| Parameter | Tank 1 | Tank 2 | Tank 3 | Tank 4 | Unit |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Modbus Slave ID** | `4` | `3` | `6` | `5` | - |
| **Tank Height (Capacity)** | `87` | `77` | `75` | `73` | mm |
| **Scale Multiplier** | `1.24` | `1.12` | `1.40` | `1.60` | ratio |
| **Zero Offset** | `0.0` | `0.0` | `0.0` | `0.0` | mm |
| **Blind Zone Threshold** | `15` | `15` | `15` | `15` | mm (raw) |

> [!NOTE]
> **Distance & Water Formula:**  
> $$\text{scaled\_raw} = (\text{raw} \times \text{scale}) + \text{offset}$$  
> $$\text{If } \text{raw} \le \text{blind\_zone} \implies \text{air} = 0.0\text{ mm} \quad (\text{100\% Full})$$  
> $$\text{Otherwise } \text{air} = \text{max}(0, \text{min}(\text{scaled\_raw}, \text{tank\_height}))$$  
> $$\text{Water Level (mm)} = \text{tank\_height} - \text{air}$$  

---

## 🔁 Automatic Pump Control Rules

### 💧 System 1: Pump 1 (Motor 1) — Transfer from Tank 1 to Tank 2

```mermaid
flowchart TD
    Start(["System 1 Loop"]) --> ReadT1T2["Read Tank 1 & Tank 2 Levels"]
    ReadT1T2 --> CheckCutoff{"Tank 2 Level >= 60%?"}
    
    CheckCutoff -- Yes --> StopFull["Send Motor 1 OFF<br/>{'motor1': false}"]
    CheckCutoff -- No --> CheckLow{"Tank 1 Level < 30%?"}
    
    CheckLow -- Yes --> StopLow["Send Motor 1 OFF<br/>(Dry-Run Protection)<br/>{'motor1': false}"]
    CheckLow -- No --> CheckStart{"Tank 1 Level >= 65%<br/>AND Tank 2 < 60%?"}
    
    CheckStart -- Yes --> StartM1["Send Motor 1 ON<br/>{'motor1': true}"]
    CheckStart -- No --> KeepState["Maintain Current Motor 1 State"]
    
    StopFull --> End(["Wait 2s"])
    StopLow --> End
    StartM1 --> End
    KeepState --> End
```

| Action | Condition | Trigger Level | MQTT Payload | Description |
| :--- | :--- | :---: | :---: | :--- |
| **AUTO START** | Tank 1 High Level | $\text{Tank 1} \ge 65\%$ | `{"motor1": true}` | Starts pumping water into Tank 2 |
| **AUTO CUTOFF** | Tank 2 Full Level | $\text{Tank 2} \ge 60\%$ | `{"motor1": false}` | Stops pump to prevent Tank 2 overflow |
| **DRY PROTECTION**| Tank 1 Low Level | $\text{Tank 1} < 30\%$ | `{"motor1": false}` | Stops pump to protect Tank 1 from running dry |

---

### 💧 System 2: Pump 2 (Motor 2) — Transfer from Tank 3 to Tank 4

> [!IMPORTANT]
> **ESP32 Active Low Relay Logic:**  
> The ESP32 controller uses reversed logic for Motor 2:  
> - **Physical MOTOR 2 ON** $\implies$ `{"motor2": false}`  
> - **Physical MOTOR 2 OFF** $\implies$ `{"motor2": true}`  

```mermaid
flowchart TD
    Start(["System 2 Loop"]) --> ReadT3T4["Read Tank 3 & Tank 4 Levels"]
    ReadT3T4 --> CheckCutoff{"Tank 4 Level >= 60%?"}
    
    CheckCutoff -- Yes --> StopFull["Send Motor 2 OFF<br/>{'motor2': true}"]
    CheckCutoff -- No --> CheckLow{"Tank 3 Level < 30%?"}
    
    CheckLow -- Yes --> StopLow["Send Motor 2 OFF<br/>(Dry-Run Protection)<br/>{'motor2': true}"]
    CheckLow -- No --> CheckStart{"Tank 3 Level >= 60%<br/>AND Tank 4 < 60%?"}
    
    CheckStart -- Yes --> StartM2["Send Motor 2 ON<br/>{'motor2': false}"]
    CheckStart -- No --> KeepState["Maintain Current Motor 2 State"]
    
    StopFull --> End(["Wait 2s"])
    StopLow --> End
    StartM2 --> End
    KeepState --> End
```

| Action | Condition | Trigger Level | MQTT Payload | Description |
| :--- | :--- | :---: | :---: | :--- |
| **AUTO START** | Tank 3 High Level | $\text{Tank 3} \ge 60\%$ | `{"motor2": false}` | Starts pumping water into Tank 4 |
| **AUTO CUTOFF** | Tank 4 Full Level | $\text{Tank 4} \ge 60\%$ | `{"motor2": true}` | Stops pump to prevent Tank 4 overflow |
| **DRY PROTECTION**| Tank 3 Low Level | $\text{Tank 3} < 30\%$ | `{"motor2": true}` | Stops pump to protect Tank 3 from running dry |

---

## 🚀 Execution Instructions

### Option 1: Docker 24/7 Container (Recommended)

Run the system in a background Docker container with the live Web Dashboard:

```bash
docker-compose up -d --build
```

Access the Web Dashboard in your browser:
```text
http://<mini-pc-ip>:5000
```

To view live container logs:
```bash
docker logs -f dubai_wtp_dashboard
```

To stop the container:
```bash
docker-compose down
```

---

### Option 2: Direct Execution with Web Dashboard

Install requirements:
```bash
pip install -r requirements.txt
```

Launch the Web Dashboard application:
```bash
python3 web_app.py
```

Open `http://localhost:5000` in your browser.

---

### Option 3: Terminal Script Execution

```bash
python3 DubaiWTPscript_ultrasonic_updated.py
```

---

## 📡 MQTT Telemetry Output Schema

The script automatically publishes telemetry JSON payloads every 2 seconds to `dts/wtp_uae/sensors`:

```json
{
  "timestamp": "2026-08-22T17:45:00.123456",
  "motor_temperature": 25.7,
  "velocity": 0.0,
  "displacement": 0.0,
  "acceleration": 0.0,
  "frequency": 0.0,
  "ph1": 6.88,
  "ph2": 6.99,
  "tank1": 21.0,
  "tank1_water_filled_mm": 66.0,
  "tank1_available_distance_mm": 21.0,
  "tank1_capacity_mm": 87,
  "tank2": 77.0,
  "tank2_water_filled_mm": 0.0,
  "tank2_available_distance_mm": 77.0,
  "tank2_capacity_mm": 77,
  "tank3": 68.6,
  "tank3_water_filled_mm": 6.4,
  "tank3_available_distance_mm": 68.6,
  "tank3_capacity_mm": 75,
  "tank4": 73.0,
  "tank4_water_filled_mm": 0.0,
  "tank4_available_distance_mm": 73.0,
  "tank4_capacity_mm": 73,
  "pressure_bar": 0.01,
  "turbidity_tank1": 204,
  "turbidity_tank2": 0
}
```
