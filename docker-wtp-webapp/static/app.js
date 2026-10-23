document.addEventListener("DOMContentLoaded", () => {
    initClock();
    initEmergencyButton();
    fetchInitialTelemetry();
    connectWebSocket();
});

function fetchInitialTelemetry() {
    fetch("/api/telemetry")
        .then(r => r.json())
        .then(data => {
            if (data && data.telemetry) {
                updateDashboard(data.telemetry, data.controller, data.agitator, data.health);
            }
        })
        .catch(err => console.warn("[API TELEMETRY] Initial fetch:", err));
}

function initClock() {
    setInterval(() => {
        const now = new Date();
        const el = document.getElementById("live-clock");
        if (el) el.textContent = now.toLocaleTimeString();
    }, 1000);
}

function initEmergencyButton() {
    const btn = document.getElementById("btn-emergency-all");
    if (btn) {
        btn.addEventListener("click", () => {
            if (confirm("⚠️ Are you sure you want to trigger EMERGENCY STOP for ALL actuators?")) {
                triggerEmergencyStop();
            }
        });
    }
}

function connectWebSocket() {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/ws`;
    
    console.log(`[WS] Connecting to ${wsUrl}...`);
    const ws = new WebSocket(wsUrl);

    ws.onopen = () => {
        console.log("[WS] Connected successfully!");
        showToast("Connected to WTP Live Stream", "success");
    };

    ws.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            if (data.telemetry) {
                updateDashboard(data.telemetry, data.controller, data.agitator, data.health);
            }
            if (data.notice) {
                showToast(data.notice, "success");
            }
        } catch (e) {
            console.error("[WS ERROR] Failed to parse payload:", e);
        }
    };

    ws.onclose = () => {
        console.warn("[WS] Disconnected. Reconnecting in 2 seconds...");
        setTimeout(connectWebSocket, 2000);
    };

    ws.onerror = (err) => {
        console.error("[WS ERROR]", err);
        ws.close();
    };
}

function formatUptime(seconds) {
    if (!seconds || isNaN(seconds)) return "--";
    const hrs = Math.floor(seconds / 3600);
    const mins = Math.floor((seconds % 3600) / 60);
    const secs = seconds % 60;
    if (hrs > 0) return `${hrs}h ${mins}m`;
    if (mins > 0) return `${mins}m ${secs}s`;
    return `${secs}s`;
}

function updateDashboard(t, ctrl, agit, health) {
    // 1. Header & System Health Badges
    const isHiveConnected = health ? health.hivemq_connected : true;
    updateHealthBadge("hivemq", isHiveConnected, isHiveConnected ? "ONLINE" : "OFFLINE");

    // 1b. WTP Multi-Motor Controller Telemetry
    if (ctrl) {
        const ctrlIp = ctrl.ip_address || ctrl.ipAddress;
        setText("val-ctrl-ip", ctrlIp || "Searching...");

        const ctrlRssi = (ctrl.rssi !== undefined && ctrl.rssi !== null) ? ctrl.rssi : (ctrl.wifiRSSI !== undefined ? ctrl.wifiRSSI : null);
        setText("val-ctrl-rssi", ctrlRssi !== null ? `${ctrlRssi} dBm` : "-- dBm");

        const uptimeSec = (ctrl.uptime_seconds !== undefined && ctrl.uptime_seconds !== null) ? ctrl.uptime_seconds : ctrl.uptimeSeconds;
        setText("val-uptime", formatUptime(uptimeSec));

        const rawValve = (ctrl.valve || "idle").toString().trim().toUpperCase();
        setText("val-valve", rawValve);
        const valveBadge = document.getElementById("badge-valve");
        if (valveBadge) {
            if (rawValve === "OPEN") {
                valveBadge.className = "health-badge online";
            } else if (rawValve === "CLOSE" || rawValve === "CLOSED") {
                valveBadge.className = "health-badge warning";
            } else {
                valveBadge.className = "health-badge";
            }
        }

        const isCtrlOnline = (ctrl.wifi_connected !== undefined ? ctrl.wifi_connected : (ctrl.wifiConnected !== undefined ? ctrl.wifiConnected : (ctrlIp ? true : false)));
        updateHealthBadge("controller", isCtrlOnline);

        updateActuatorCard("motor1", ctrl.motor1);
        updateActuatorCard("motor2", ctrl.motor2);
        updateActuatorCard("motor3", ctrl.motor3);
        const m3Desc = document.getElementById("m3-state-desc");
        if (m3Desc) m3Desc.textContent = ctrl.motor3 ? "Actuated / Running" : "Standby / Idle";
        updateValveCard(ctrl.valve);
    }

    // 1c. Agitator & Pipeline Flow Controller Telemetry
    if (agit) {
        const agitIp = agit.ip_address || agit.ipAddress;
        setText("val-agit-ip", agitIp || "Searching...");

        const agitRssi = (agit.rssi !== undefined && agit.rssi !== null) ? agit.rssi : (agit.wifiRSSI !== undefined ? agit.wifiRSSI : null);
        setText("val-agit-rssi", agitRssi !== null ? `${agitRssi} dBm` : "-- dBm");

        const isAgitOnline = (agit.wifi_connected !== undefined ? agit.wifi_connected : (agit.wifiConnected !== undefined ? agit.wifiConnected : (agitIp ? true : false)));
        updateHealthBadge("agitator", isAgitOnline);

        updateActuatorCard("agitator", agit.motor);
        const agitDesc = document.getElementById("agitator-state-desc");
        if (agitDesc) agitDesc.textContent = agit.motor ? "Mixing / Running" : "Standby / Idle";
    }

    // 2b. Dedicated Pipeline Flow Meter Card
    const flowRate = (agit && agit.flow_rate_lpm !== undefined) ? agit.flow_rate_lpm : (t && t.flow_rate_lpm !== undefined ? t.flow_rate_lpm : 0.0);
    const totalLiters = (agit && agit.total_liters !== undefined) ? agit.total_liters : (t && t.total_liters !== undefined ? t.total_liters : 0.0);
    setText("card-flow-rate", Number(flowRate).toFixed(1));
    setText("card-flow-liters", Number(totalLiters).toFixed(2));
    setText("val-flow-rate", `${Number(flowRate).toFixed(1)} LPM`);
    setText("val-total-liters", `${Number(totalLiters).toFixed(2)} L`);

    // 2c. Dedicated Pipeline Line Pressure Card
    const pressBar = (t && t.pressure_bar !== undefined) ? t.pressure_bar : (agit && agit.pressure_bar !== undefined ? agit.pressure_bar : 0.0);
    const pressPsi = Number(pressBar) * 14.50377;
    setText("card-pressure-bar", Number(pressBar).toFixed(2));
    setText("card-pressure-psi", Number(pressPsi).toFixed(2));
    setText("val-press", `${Number(pressBar).toFixed(2)} bar`);

    // 2d. Dedicated Vibration Sensor Card
    const vibVel = (t && t.velocity !== undefined) ? t.velocity : 0.0;
    const vibAcc = (t && t.acceleration !== undefined) ? t.acceleration : 0.0;
    const vibDisp = (t && t.displacement !== undefined) ? t.displacement : 0.0;
    const vibFreq = (t && t.frequency !== undefined) ? t.frequency : 0.0;
    const motTemp = (t && t.motor_temperature !== undefined) ? t.motor_temperature : 0.0;

    setText("card-vib-vel", Number(vibVel).toFixed(1));
    setText("card-vib-acc", Number(vibAcc).toFixed(1));
    setText("card-vib-disp", Number(vibDisp).toFixed(1));
    setText("card-vib-freq", Number(vibFreq).toFixed(2));
    setText("card-vib-temp", `${Number(motTemp).toFixed(1)} °C`);

    // 3. Tank Progress Bars in Motor Cards
    if (t) {
        const t1_pct = Math.round(((t.tank1_water_filled_mm || 0) / (t.tank1_capacity_mm || 87)) * 100);
        const t2_pct = Math.round(((t.tank2_water_filled_mm || 0) / (t.tank2_capacity_mm || 77)) * 100);
        const t3_pct = Math.round(((t.tank3_water_filled_mm || 0) / (t.tank3_capacity_mm || 75)) * 100);
        const t4_pct = Math.round(((t.tank4_water_filled_mm || 0) / (t.tank4_capacity_mm || 73)) * 100);

        setText("m1-t1-pct", `${t1_pct}%`);
        setText("m1-t2-pct", `${t2_pct}%`);
        setBarWidth("bar-m1-t1", t1_pct);
        setBarWidth("bar-m1-t2", t2_pct);

        setText("m2-t3-pct", `${t3_pct}%`);
        setText("m2-t4-pct", `${t4_pct}%`);
        setBarWidth("bar-m2-t3", t3_pct);
        setBarWidth("bar-m2-t4", t4_pct);

        // 4. Water Storage Tanks Animation & Values
        updateTank("tank1", t.tank1_water_filled_mm, t.tank1_available_distance_mm, t.tank1_capacity_mm || 87);
        updateTank("tank2", t.tank2_water_filled_mm, t.tank2_available_distance_mm, t.tank2_capacity_mm || 77);
        updateTank("tank3", t.tank3_water_filled_mm, t.tank3_available_distance_mm, t.tank3_capacity_mm || 75);
        updateTank("tank4", t.tank4_water_filled_mm, t.tank4_available_distance_mm, t.tank4_capacity_mm || 73);

        // 5. Water Quality & Flow Metrics
        setText("val-ph1", (t.ph1 || 0).toFixed(2));
        setText("val-ph1-temp", `Temp: ${(t.ph1_temp || 0).toFixed(1)} °C`);
        setText("val-ph3", (t.ph3 || t.ph2 || 0).toFixed(2));
        setText("val-ph3-temp", `Temp: ${(t.ph3_temp || t.ph2_temp || 0).toFixed(1)} °C`);

        setText("val-turb1", `${(t.turbidity_tank1 || 0).toFixed(1)} NTU`);
        setText("val-turb1-sub", `Temp: ${(t.turbidity_tank1_temp || 0).toFixed(1)}°C | ADC: ${t.turbidity_tank1_adc || 0}`);

        setText("val-turb3", `${(t.turbidity_tank3 || t.turbidity_tank2 || 0).toFixed(1)} NTU`);
        setText("val-turb3-sub", `Temp: ${(t.turbidity_tank3_temp || t.turbidity_tank2_temp || 0).toFixed(1)}°C | ADC: ${t.turbidity_tank3_adc || 0}`);

        // 6. Motor Vibration & Operating Telemetry
        setText("val-temp", `${(t.motor_temperature || 0).toFixed(1)} °C`);
        setText("val-vel", `${(t.velocity || 0).toFixed(1)} mm/s`);
        setText("val-disp", `${(t.displacement || 0).toFixed(1)} μm`);
        setText("val-acc", `${(t.acceleration || 0).toFixed(1)} m/s²`);
        setText("val-freq", `${(t.frequency || 0).toFixed(2)} Hz`);
    }
}

function updateActuatorCard(target, isRunning) {
    const card = document.getElementById(`card-${target}`);
    const pill = document.getElementById(`pill-${target}`);
    const btnOn = document.getElementById(`btn-${target}-on`);
    const btnOff = document.getElementById(`btn-${target}-off`);

    if (isRunning) {
        if (pill) {
            pill.textContent = "RUNNING (ON)";
            pill.className = "status-pill active";
        }
        if (card) card.classList.add("active");
        if (btnOn) btnOn.classList.add("is-active");
        if (btnOff) btnOff.classList.remove("is-active");
    } else {
        if (pill) {
            pill.textContent = "OFF";
            pill.className = "status-pill";
        }
        if (card) card.classList.remove("active");
        if (btnOff) btnOff.classList.add("is-active");
        if (btnOn) btnOn.classList.remove("is-active");
    }
}

function updateValveCard(valveRaw) {
    const valve = (valveRaw || "idle").toString().trim().toLowerCase();
    const isOpen = (valve === "open" || valve === "true" || valve === "on");
    const isClose = (valve === "close" || valve === "closed" || valve === "false" || valve === "off");

    const pill = document.getElementById("pill-valve");
    const card = document.getElementById("card-valve");
    const btnOn = document.getElementById("btn-valve-on");
    const btnOff = document.getElementById("btn-valve-off");
    const desc = document.getElementById("valve-desc-status");

    if (pill) {
        pill.textContent = isOpen ? "OPEN (ON)" : (isClose ? "CLOSED (OFF)" : "IDLE");
        pill.className = isOpen ? "status-pill active" : "status-pill";
    }
    if (card) {
        if (isOpen) card.classList.add("active");
        else card.classList.remove("active");
    }
    if (btnOn) {
        if (isOpen) btnOn.classList.add("is-active");
        else btnOn.classList.remove("is-active");
    }
    if (btnOff) {
        if (isClose) btnOff.classList.add("is-active");
        else btnOff.classList.remove("is-active");
    }
    if (desc) {
        desc.textContent = isOpen ? "Purging Sludge / OPEN (ON)" : (isClose ? "Sealed / CLOSED (OFF)" : "Standby / Idle");
    }
}

function updateTank(tankId, waterMm, airMm, capMm) {
    const water = waterMm || 0.0;
    const cap = capMm || 1;
    const pct = Math.min(100, Math.max(0, Math.round((water / cap) * 100)));

    const liquid = document.getElementById(`liquid-${tankId}`);
    const pctText = document.getElementById(`pct-${tankId}`);
    const waterText = document.getElementById(`water-${tankId}`);

    if (liquid) liquid.style.height = `${pct}%`;
    if (pctText) pctText.textContent = `${pct}%`;
    if (waterText) waterText.textContent = `${water.toFixed(1)} mm`;
}

function updateHealthBadge(id, isOnline, text) {
    const badge = document.getElementById(`badge-${id}`);
    const val = document.getElementById(`val-${id}`);
    if (!badge || !val) return;

    if (isOnline) {
        badge.className = "health-badge online";
        val.textContent = text || "ONLINE";
    } else {
        badge.className = "health-badge offline";
        val.textContent = text || "OFFLINE";
    }
}

function setBarWidth(id, pct) {
    const el = document.getElementById(id);
    if (el) el.style.width = `${Math.min(100, Math.max(0, pct))}%`;
}

function setText(id, text) {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
}

// ------------------------------------------------------------
// ACTUATOR COMMAND API DISPATCH
// ------------------------------------------------------------
async function sendActuatorCmd(target, state) {
    try {
        console.log(`[ACTION] ${target} -> ${state ? 'ON' : 'OFF'}`);
        const response = await fetch("/api/control", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ target: target, state: state })
        });

        const result = await response.json();
        if (response.ok) {
            showToast(result.message || `${target.toUpperCase()} command sent`, "success");
        } else {
            showToast(result.detail || `Failed to dispatch command`, "error");
        }
    } catch (err) {
        console.error("[ACTION ERROR]", err);
        showToast(`Network error controlling ${target}`, "error");
    }
}

async function triggerEmergencyStop() {
    try {
        const response = await fetch("/api/emergency_stop", {
            method: "POST"
        });
        const result = await response.json();
        if (response.ok) {
            showToast("🚨 ALL MOTORS & AGITATOR SHUT DOWN!", "error");
        } else {
            showToast("Failed to execute emergency stop", "error");
        }
    } catch (err) {
        console.error("[EMERGENCY ERROR]", err);
        showToast("Network error executing emergency stop", "error");
    }
}

// ------------------------------------------------------------
// TOAST NOTIFICATION UTILITY
// ------------------------------------------------------------
function showToast(message, type = "success") {
    const container = document.getElementById("toast-container");
    if (!container) return;

    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    
    let icon = '<i class="fa-solid fa-circle-check" style="color: #10b981;"></i>';
    if (type === "error") icon = '<i class="fa-solid fa-triangle-exclamation" style="color: #ef4444;"></i>';
    if (type === "warning") icon = '<i class="fa-solid fa-circle-exclamation" style="color: #f59e0b;"></i>';

    toast.innerHTML = `${icon} <span>${message}</span>`;
    container.appendChild(toast);

    setTimeout(() => {
        toast.style.opacity = "0";
        toast.style.transform = "translateX(50px)";
        toast.style.transition = "all 0.3s ease";
        setTimeout(() => toast.remove(), 300);
    }, 3800);
}
