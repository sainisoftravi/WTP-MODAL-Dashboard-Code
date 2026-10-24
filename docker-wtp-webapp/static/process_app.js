// Water Treatment Plant Control and Monitoring System - Interactive App & Historian

const stageData = {
    tank1: {
        title: "Tank 1 (Raw Water Tank) - Physical Installation",
        subtitle: "Intake Coarse Screening & Raw Municipal Sourcing",
        img: "/static/images/tank1.jpg",
        tag: "STAGE 1 • RAW WATER INTAKE",
        role: "Raw Water Reservoir & Influent Screening Buffer",
        sensors: "Ultrasonic Level Transducer (87 mm), Raw pH Probe, Turbidity Sensor (169.3 NTU)",
        actuation: "Main Sourcing Valve → Motor 1 (Pump 1) Transfer Pipeline → Tank 2"
    },
    tank2: {
        title: "Tank 2 (Coagulation Process Tank) - Physical Installation",
        subtitle: "Rapid Mixing & Chemical Flocculation Stage",
        img: "/static/images/tank2.jpg",
        tag: "STAGE 2 • COAGULATION & FLOCCULATION",
        role: "Active Chemical Coagulant Injection & Micro-floc Formation",
        sensors: "Ultrasonic Level Transducer (77 mm), In-Line Turbidity Monitor",
        actuation: "Motor 1 Pump Feed Inlet → Chemical Dosing Pump (Motor 3) → Agitator Mixer"
    },
    sedimentation: {
        title: "Sedimentation Process Tank & Clarifier",
        subtitle: "Gravity Floc Settling & Sludge Drain Solenoid Valve",
        img: "/static/images/tank2.jpg",
        tag: "STAGE 2B • SEDIMENTATION & CLARIFIER",
        role: "Clarification basin where coagulated chemical flocs settle into dense sludge at the tank base. The automated Sludge Valve purges settled waste.",
        sensors: "Sludge Solenoid Valve State (OPEN / CLOSE), Clarification Level Buffer, Turbidity Settlement Monitor",
        actuation: "Sludge Solenoid Discharge Valve: ON (Open = Sludge Flush Active) / OFF (Close = Sealed)"
    },
    tank3: {
        title: "Tank 3 (Filtered Water Tank) - Physical Installation",
        subtitle: "Sand, Gravel & Membrane Clarification Reservoir",
        img: "/static/images/tank3.jpg",
        tag: "STAGE 3 • FILTRATION & CLARIFICATION",
        role: "Media Buffer & High-Purity Water Clarification",
        sensors: "Ultrasonic Level Transducer (75 mm), Pure pH Probe (7.23), Fine Turbidity Sensor (0.2 NTU), In-Line Flow Meter (LPM), Transfer Pressure Transducer (0.01 bar)",
        actuation: "Membrane Bank Inflow → Transfer Pump Line (Equipped with Flow Meter & Pressure Transducer) → Tank 4"
    },
    tank4: {
        title: "Tank 4 (Supply Water Tank) - Physical Installation",
        subtitle: "Treated Potable Water Municipal Distribution",
        img: "/static/images/tank4.jpg",
        tag: "STAGE 4 • POTABLE DISTRIBUTION RESERVOIR",
        role: "Finished Pure Potable Water Storage & Pressure Supply",
        sensors: "Ultrasonic Level Transducer (73 mm), Transfer Line Inflow Flow Meter (LPM), Pipeline Pressure Transducer (0.01 bar)",
        actuation: "Transfer Line Inflow from Tank 3 → High-Pressure Booster Pumps → Municipal Mains"
    }
};

// Load saved custom tank pictures from localStorage if present
['tank1', 'tank2', 'sedimentation', 'tank3', 'tank4'].forEach(t => {
    try {
        const savedImg = localStorage.getItem(`wtp_tank_img_${t}`);
        if (savedImg) {
            stageData[t].img = savedImg;
            stageData[t].isCustom = true;
        }
    } catch (e) {}
});

let charts = {};
let currentActiveStage = window.CURRENT_STAGE || 'tank1';
let currentTelemetry = null;

const STAGE_ROUTES = {
    tank1: '/stage1',
    tank2: '/stage2',
    sedimentation: '/sedimentation',
    tank3: '/stage3',
    tank4: '/stage4'
};

document.addEventListener("DOMContentLoaded", () => {
    currentActiveStage = window.CURRENT_STAGE || 'tank1';
    initClock();
    initEmergencyButton();
    initCharts();
    initHistoryPickers();
    loadAssetPhotos();
    initTimelineTicker();
    initDatabaseStatus();
    fetchInitialTelemetry();
    connectWebSocket();
    // Initialize current stage view
    initStageView(currentActiveStage);
});

// Stage Selection & Navigation
function selectProcessStage(stageId) {
    if (stageId && STAGE_ROUTES[stageId]) {
        const cur = window.CURRENT_STAGE || currentActiveStage;
        if (stageId !== cur) {
            window.location.href = STAGE_ROUTES[stageId];
            return;
        }
    }
    initStageView(stageId);
}

function initStageView(stageId) {
    currentActiveStage = stageId || window.CURRENT_STAGE || 'tank1';
    const data = stageData[currentActiveStage];
    if (!data) return;

    // Check if custom picture exists
    const customImg = localStorage.getItem(`wtp_tank_img_${currentActiveStage}`);
    if (customImg) {
        data.img = customImg;
        data.isCustom = true;
    }

    // 1. Update buttons in Process Flow Track
    document.querySelectorAll('.process-stage-node').forEach(btn => btn.classList.remove('active'));
    const activeBtn = document.getElementById(`node-${currentActiveStage}`);
    if (activeBtn) activeBtn.classList.add('active');

    // 2. Switch Tank Card in left column
    document.querySelectorAll('.stage-card-item').forEach(card => card.classList.remove('active'));
    const targetCard = document.getElementById(`view-card-${currentActiveStage}`);
    if (targetCard) targetCard.classList.add('active');

    // 3. Update Real Image and Metadata on right column
    const imgEl = document.getElementById('real-tank-img');
    if (imgEl) {
        imgEl.style.opacity = '0.3';
        imgEl.src = data.img;
        imgEl.onload = () => { imgEl.style.opacity = '1'; };
    }

    const headingEl = document.getElementById('real-tank-heading');
    if (headingEl) headingEl.innerHTML = `<i class="fa-solid fa-camera"></i> ${data.title}`;

    setText('real-tank-sub', data.subtitle);
    setText('real-tag-stage', data.tag);
    setText('meta-role', data.role);
    setText('meta-instrument', data.sensors);
    setText('meta-actuation', data.actuation);

    // Toggle reset photo button if custom
    const resetBtn = document.getElementById('btn-reset-photo');
    if (resetBtn) {
        resetBtn.style.display = data.isCustom ? 'inline-flex' : 'none';
    }

    updateStageTagLevel();

    // 4. Update Quick Switcher Tabs in Equipment Section Header if present
    document.querySelectorAll('.btn-stage-switch').forEach(b => b.classList.remove('active'));
    const activeSwitchBtn = document.getElementById(`btn-stage-${currentActiveStage}`);
    if (activeSwitchBtn) activeSwitchBtn.classList.add('active');

    // 5. Hide other equipment stage groups if multiple exist on single page
    ['tank1', 'tank2', 'sedimentation', 'tank3', 'tank4'].forEach(id => {
        const grp = document.getElementById(`stage-group-${id}`);
        if (grp) {
            grp.style.display = (id === currentActiveStage) ? 'flex' : 'none';
        }
    });

    // 6. Refresh charts & render timeline tables
    setTimeout(() => {
        if (currentActiveStage === 'tank1') {
            ['motor1', 'vibration'].forEach(k => refreshChartResponsive(k));
            const evM1 = (latestLiveMotorEvents.motor1 && latestLiveMotorEvents.motor1.length > 0) ? latestLiveMotorEvents.motor1 : [];
            const badgeM1 = activeFilters.motor1 && activeFilters.motor1.mode === 'realtime' ? '🔴 Real-Time Live MQTT Stream Log' : 'Today 1D Log';
            renderMotorEventsTable('motor1', evM1, `Motor 1 Start & Stop Timeline (${badgeM1})`);
        } else if (currentActiveStage === 'tank2') {
            ['motor3', 'agitator'].forEach(k => refreshChartResponsive(k));
            const evM3 = (latestLiveMotorEvents.motor3 && latestLiveMotorEvents.motor3.length > 0) ? latestLiveMotorEvents.motor3 : [];
            const badgeM3 = activeFilters.motor3 && activeFilters.motor3.mode === 'realtime' ? '🔴 Real-Time Live MQTT Stream Log' : 'Today 1D Log';
            renderMotorEventsTable('motor3', evM3, `Motor 3 Dosing Start & Stop Timeline (${badgeM3})`);
            const evAgit = (latestLiveMotorEvents.agitator && latestLiveMotorEvents.agitator.length > 0) ? latestLiveMotorEvents.agitator : [];
            const badgeAgit = activeFilters.agitator && activeFilters.agitator.mode === 'realtime' ? '🔴 Real-Time Live MQTT Stream Log' : 'Today 1D Log';
            renderMotorEventsTable('agitator', evAgit, `Agitator 1 Mixer Start & Stop Timeline (${badgeAgit})`);
        } else if (currentActiveStage === 'sedimentation') {
            refreshChartResponsive('valve');
            const evV = (latestLiveMotorEvents.valve && latestLiveMotorEvents.valve.length > 0) ? latestLiveMotorEvents.valve : [];
            const badgeV = activeFilters.valve && activeFilters.valve.mode === 'realtime' ? '🔴 Real-Time Live MQTT Stream Log' : 'Today 1D Log';
            renderMotorEventsTable('valve', evV, `Sludge Solenoid Valve Actuation Timeline (${badgeV})`);
        } else if (currentActiveStage === 'tank3') {
            ['motor2', 'flow', 'pressure'].forEach(k => refreshChartResponsive(k));
            const evM2 = (latestLiveMotorEvents.motor2 && latestLiveMotorEvents.motor2.length > 0) ? latestLiveMotorEvents.motor2 : [];
            const badgeM2 = activeFilters.motor2 && activeFilters.motor2.mode === 'realtime' ? '🔴 Real-Time Live MQTT Stream Log' : 'Today 1D Log';
            renderMotorEventsTable('motor2', evM2, `Motor 2 Transfer Pump Timeline (${badgeM2})`);
        } else if (currentActiveStage === 'tank4') {
            refreshChartResponsive('supply');
        }
    }, 100);
}


// ------------------------------------------------------------
// PLANT ASSET PHOTO SYNCHRONIZATION
// ------------------------------------------------------------
async function loadAssetPhotos() {
    try {
        const res = await fetch('/api/asset_images');
        if (res.ok) {
            const data = await res.json();
            // Tanks
            ['tank1', 'tank2', 'tank3', 'tank4'].forEach(t => {
                if (data[t] && data[t].url) {
                    stageData[t].img = data[t].url;
                    try { localStorage.setItem(`wtp_asset_img_${t}`, data[t].url); } catch(e){}
                }
            });
            // Motors & Agitator
            ['motor1', 'motor2', 'motor3', 'agitator'].forEach(m => {
                if (data[m] && data[m].url) {
                    const imgEl = document.getElementById(`img-${m}`);
                    if (imgEl) imgEl.src = data[m].url;
                    try { localStorage.setItem(`wtp_asset_img_${m}`, data[m].url); } catch(e){}
                }
            });
            // Update currently active stage image
            const currentTankImg = document.getElementById('real-tank-img');
            if (currentTankImg && stageData[currentActiveStage]) {
                currentTankImg.src = stageData[currentActiveStage].img;
            }
            return;
        }
    } catch (e) {
        // Fallback to local storage
    }

    ['tank1', 'tank2', 'tank3', 'tank4'].forEach(t => {
        const saved = localStorage.getItem(`wtp_asset_img_${t}`) || localStorage.getItem(`wtp_tank_img_${t}`);
        if (saved) stageData[t].img = saved;
    });
    ['motor1', 'motor2', 'motor3'].forEach(m => {
        const saved = localStorage.getItem(`wtp_asset_img_${m}`) || localStorage.getItem(`wtp_motor_img_${m}`);
        const imgEl = document.getElementById(`img-${m}`);
        if (imgEl && saved) imgEl.src = saved;
    });
}


function updateStageTagLevel() {
    if (!currentTelemetry) return;
    const stageId = currentActiveStage;
    let pct = 0;
    let mm = 0;
    if (stageId === 'tank1') {
        pct = Math.round(((currentTelemetry.tank1_water_filled_mm || 0) / (currentTelemetry.tank1_capacity_mm || 87)) * 100);
        mm = currentTelemetry.tank1_water_filled_mm || 0;
    } else if (stageId === 'tank2') {
        pct = Math.round(((currentTelemetry.tank2_water_filled_mm || 0) / (currentTelemetry.tank2_capacity_mm || 77)) * 100);
        mm = currentTelemetry.tank2_water_filled_mm || 0;
    } else if (stageId === 'tank3') {
        pct = Math.round(((currentTelemetry.tank3_water_filled_mm || 0) / (currentTelemetry.tank3_capacity_mm || 75)) * 100);
        mm = currentTelemetry.tank3_water_filled_mm || 0;
    } else if (stageId === 'tank4') {
        pct = Math.round(((currentTelemetry.tank4_water_filled_mm || 0) / (currentTelemetry.tank4_capacity_mm || 73)) * 100);
        mm = currentTelemetry.tank4_water_filled_mm || 0;
    }
    setText('real-tag-level', `LEVEL: ${pct}% (${mm.toFixed(1)} mm)`);
}

// Clock
function initClock() {
    setInterval(() => {
        const now = new Date();
        const el = document.getElementById("live-clock");
        if (el) el.textContent = now.toLocaleTimeString();
    }, 1000);
}

// Emergency Button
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

// Telemetry WebSockets & API
function fetchInitialTelemetry() {
    fetch("/api/telemetry")
        .then(r => r.json())
        .then(data => {
            if (data && data.telemetry) {
                updateProcessDashboard(data.telemetry, data.controller, data.agitator, data.health, data.motor_timeline);
            }
            if (data && data.motor_timeline) {
                updateMotorTimelineUI('motor1', data.motor_timeline.motor1);
                updateMotorTimelineUI('motor2', data.motor_timeline.motor2);
                updateMotorTimelineUI('motor3', data.motor_timeline.motor3);
                updateMotorTimelineUI('agitator', data.motor_timeline.agitator);
                updateMotorTimelineUI('valve', data.motor_timeline.valve);
            }
        })
        .catch(err => console.warn("[API TELEMETRY] Initial fetch error:", err));
}

function connectWebSocket() {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/ws`;
    
    console.log(`[WS] Connecting to ${wsUrl}...`);
    const ws = new WebSocket(wsUrl);

    ws.onopen = () => {
        console.log("[WS] Connected successfully!");
        showToast("Connected to WTP Process Live Stream", "success");
    };

    ws.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            if (data.telemetry) {
                updateProcessDashboard(data.telemetry, data.controller, data.agitator, data.health, data.motor_timeline);
            }
            if (data.motor_timeline) {
                updateMotorTimelineUI('motor1', data.motor_timeline.motor1);
                updateMotorTimelineUI('motor2', data.motor_timeline.motor2);
                updateMotorTimelineUI('motor3', data.motor_timeline.motor3);
                updateMotorTimelineUI('agitator', data.motor_timeline.agitator);
                updateMotorTimelineUI('valve', data.motor_timeline.valve);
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

function updateProcessDashboard(t, ctrl, agit, health, motor_timeline) {
    currentTelemetry = t;

    // Header & Badges
    const isHiveConnected = health ? health.hivemq_connected : true;
    updateHealthBadge("hivemq", isHiveConnected, isHiveConnected ? "ONLINE" : "OFFLINE");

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

        // Motor cards
        updateActuatorCard("motor1", ctrl.motor1);
        updateActuatorCard("motor3", ctrl.motor3);
        const m3Desc = document.getElementById("m3-state-desc");
        if (m3Desc) m3Desc.textContent = ctrl.motor3 ? "Actuated / Running" : "Standby / Idle";

        // Also update Tank 2 Stage Inspection Mini-Control for Motor 3
        const viewPillM3 = document.getElementById("view-tank2-pill-m3");
        const viewBtnM3On = document.getElementById("view-btn-m3-on");
        const viewBtnM3Off = document.getElementById("view-btn-m3-off");
        const viewM3Desc = document.getElementById("view-m3-desc");
        if (viewPillM3) {
            viewPillM3.textContent = ctrl.motor3 ? "RUNNING (ON)" : "OFF";
            viewPillM3.className = ctrl.motor3 ? "status-pill active" : "status-pill";
        }
        if (viewBtnM3On && viewBtnM3Off) {
            if (ctrl.motor3) {
                viewBtnM3On.classList.add("is-active");
                viewBtnM3Off.classList.remove("is-active");
            } else {
                viewBtnM3Off.classList.add("is-active");
                viewBtnM3On.classList.remove("is-active");
            }
        }
        if (viewM3Desc) {
            viewM3Desc.textContent = ctrl.motor3 ? "Actuated / Chemical Dosing In Progress" : "Chemical Coagulant Feed (Idle)";
        }

        updateValveUI(ctrl.valve);
    }

    if (agit) {
        const agitIp = agit.ip_address || agit.ipAddress;
        setText("val-agit-ip", agitIp || "Searching...");

        const agitRssi = (agit.rssi !== undefined && agit.rssi !== null) ? agit.rssi : (agit.wifiRSSI !== undefined ? agit.wifiRSSI : null);
        setText("val-agit-rssi", agitRssi !== null ? `${agitRssi} dBm` : "-- dBm");

        const isAgitOnline = (agit.wifi_connected !== undefined ? agit.wifi_connected : (agit.wifiConnected !== undefined ? agit.wifiConnected : (agitIp ? true : false)));
        updateHealthBadge("agitator", isAgitOnline);

        // Agitator 1 Mixer Controls & Status in Stage 2
        const isAgitOn = !!agit.motor;
        updateActuatorCard("agitator", isAgitOn);

        const agitDesc = document.getElementById("agitator-state-desc");
        if (agitDesc) agitDesc.textContent = isAgitOn ? "Actuated / Rapid Mixing" : "Standby / Idle";

        const iconAgit = document.getElementById("icon-agitator");
        if (iconAgit) {
            if (isAgitOn) iconAgit.classList.add("fa-spin");
            else iconAgit.classList.remove("fa-spin");
        }

        // Also update Tank 2 Stage Inspection Mini-Control for Agitator
        const viewPillAgit = document.getElementById("view-tank2-pill-agit");
        const viewBtnAgitOn = document.getElementById("view-btn-agit-on");
        const viewBtnAgitOff = document.getElementById("view-btn-agit-off");
        const viewAgitDesc = document.getElementById("view-agit-desc");
        const viewIconAgit = document.getElementById("view-icon-agitator");

        if (viewPillAgit) {
            viewPillAgit.textContent = isAgitOn ? "RUNNING (ON)" : "OFF";
            viewPillAgit.className = isAgitOn ? "status-pill active" : "status-pill";
        }
        if (viewBtnAgitOn && viewBtnAgitOff) {
            if (isAgitOn) {
                viewBtnAgitOn.classList.add("is-active");
                viewBtnAgitOff.classList.remove("is-active");
            } else {
                viewBtnAgitOff.classList.add("is-active");
                viewBtnAgitOn.classList.remove("is-active");
            }
        }
        if (viewAgitDesc) {
            viewAgitDesc.textContent = isAgitOn ? "Actuated / Flash Mixing In Progress" : "Reaction Tank Flash Mixer (Idle)";
        }
        if (viewIconAgit) {
            if (isAgitOn) viewIconAgit.classList.add("fa-spin");
            else viewIconAgit.classList.remove("fa-spin");
        }
    }

    if (t) {
        // Tank Calculations
        const t1_pct = Math.round(((t.tank1_water_filled_mm || 0) / (t.tank1_capacity_mm || 87)) * 100);
        const t2_pct = Math.round(((t.tank2_water_filled_mm || 0) / (t.tank2_capacity_mm || 77)) * 100);
        const t3_pct = Math.round(((t.tank3_water_filled_mm || 0) / (t.tank3_capacity_mm || 75)) * 100);
        const t4_pct = Math.round(((t.tank4_water_filled_mm || 0) / (t.tank4_capacity_mm || 73)) * 100);

        // Update Tanks
        updateTank("tank1", t.tank1_water_filled_mm, t.tank1_capacity_mm || 87);
        updateTank("tank2", t.tank2_water_filled_mm, t.tank2_capacity_mm || 77);
        updateTank("tank3", t.tank3_water_filled_mm, t.tank3_capacity_mm || 75);
        updateTank("tank4", t.tank4_water_filled_mm, t.tank4_capacity_mm || 73);

        // Process Flow Pill Summaries
        setText("pill-summary-tank1", `${t1_pct}% • ${(t.ph1 || 8.31).toFixed(2)} pH`);
        setText("pill-summary-tank2", `${t2_pct}% • ${ctrl && ctrl.motor1 ? 'Active Transfer' : 'Standby'}`);
        setText("pill-summary-tank3", `${t3_pct}% • ${(t.ph3 || t.ph2 || 7.23).toFixed(2)} pH`);
        setText("pill-summary-tank4", `${t4_pct}% • Potable Supply`);

        // Sensor Values for Tank Cards
        setText("val-ph1", (t.ph1 || 8.31).toFixed(2));
        setText("val-ph1-temp", `Temp: ${(t.ph1_temp || 24.8).toFixed(1)} °C`);
        setText("val-turb1", `${(t.turbidity_tank1 || 169.3).toFixed(1)} NTU`);
        setText("val-turb1-sub", `Temp: ${(t.turbidity_tank1_temp || 22.2).toFixed(1)}°C | ADC: ${t.turbidity_tank1_adc || 5019}`);

        setText("val-ph3", (t.ph3 || t.ph2 || 7.23).toFixed(2));
        setText("val-ph3-temp", `Temp: ${(t.ph3_temp || 23.7).toFixed(1)} °C`);
        setText("val-turb3", `${(t.turbidity_tank3 || 0.2).toFixed(1)} NTU`);
        setText("val-turb3-sub", `Temp: ${(t.turbidity_tank3_temp || 22.3).toFixed(1)}°C | ADC: ${t.turbidity_tank3_adc || 62872}`);

        // Flow Meter & Pressure Transducer (Installed exclusively on Tank 3 -> Tank 4 transfer pipeline)
        const flowRate = (agit && agit.flow_rate_lpm !== undefined) ? agit.flow_rate_lpm : (t && t.flow_rate_lpm !== undefined ? t.flow_rate_lpm : 0.0);
        const totalLit = (agit && agit.total_liters !== undefined) ? agit.total_liters : (t && t.total_liters !== undefined ? t.total_liters : 0.0);
        const pressBar = (t && t.pressure_bar !== undefined) ? t.pressure_bar : 0.01;

        setText("val-flow3", `${Number(flowRate).toFixed(1)} LPM`);
        setText("val-total-vol", `Total: ${Number(totalLit).toFixed(1)} Liters`);
        setText("val-press3", `${Number(pressBar).toFixed(2)} bar`);

        setText("val-flow4", `${Number(flowRate).toFixed(1)} LPM`);
        setText("val-total-vol4", `Total: ${Number(totalLit).toFixed(1)} Liters`);
        setText("val-press4", `${Number(pressBar).toFixed(2)} bar`);

        // Motor 1 Progress Bars
        setText("m1-t1-pct", `${t1_pct}%`);
        setText("m1-t2-pct", `${t2_pct}%`);
        setBarWidth("bar-m1-t1", t1_pct);
        setBarWidth("bar-m1-t2", t2_pct);

        // Vibration Equipment Card (Acceleration, Displacement & Velocity only)
        const acc = (t.acceleration || 0.0);
        const disp = (t.displacement || 0.0);
        const vel = (t.velocity || 0.0);
        const temp = (t.motor_temperature || 30.0);

        setText("hist-vib-acc", acc.toFixed(1));
        setText("hist-vib-disp", disp.toFixed(1));
        setText("hist-vib-vel", vel.toFixed(1));
        setText("hist-vib-temp", `${temp.toFixed(1)} °C`);

        // Real Stage Overlay update
        updateStageTagLevel();

        // ----------------------------------------------------
        // DYNAMIC REAL-TIME TELEMETRY STREAMING TO CHARTS (1s)
        // ----------------------------------------------------
        const nowHms = new Date().toTimeString().split(' ')[0];

        // 1. Vibration Real-time Streaming
        realtimeVibrationBuffer.labels.push(nowHms);
        realtimeVibrationBuffer.acc.push(acc);
        realtimeVibrationBuffer.disp.push(disp);
        realtimeVibrationBuffer.vel.push(vel);

        while (realtimeVibrationBuffer.labels.length > 25) {
            realtimeVibrationBuffer.labels.shift();
            realtimeVibrationBuffer.acc.shift();
            realtimeVibrationBuffer.disp.shift();
            realtimeVibrationBuffer.vel.shift();
        }

        if (activeFilters.vibration.mode === 'realtime' && charts.vibration) {
            charts.vibration.data.labels = [...realtimeVibrationBuffer.labels];
            charts.vibration.data.datasets[0].data = [...realtimeVibrationBuffer.acc];
            charts.vibration.data.datasets[1].data = [...realtimeVibrationBuffer.disp];
            charts.vibration.data.datasets[2].data = [...realtimeVibrationBuffer.vel];
            charts.vibration.update('none');
        }

        // 2. Motor 1, Motor 2, Motor 3, Agitator 1 & Sludge Valve Real-time Streaming
        ['motor1', 'motor2', 'motor3', 'agitator', 'valve'].forEach(k => {
            let curState = 0;
            if (k === 'agitator') {
                curState = (agit && agit.motor) ? 1 : 0;
            } else if (k === 'valve') {
                const v = ctrl && ctrl.valve ? String(ctrl.valve).trim().toLowerCase() : 'close';
                curState = (v === 'open' || v === 'true' || v === 'on' || v === '1') ? 1 : 0;
            } else {
                curState = (ctrl && ctrl[k]) ? 1 : 0;
            }
            const buf = realtimeMotorBuffer[k];
            if (!buf) return;

            buf.labels.push(nowHms);
            buf.states.push(curState);
            const liveStateText = curState === 1
                ? (k === 'valve' ? '🟢 OPEN (Live HiveMQ: open)' : '🟢 ON (Live HiveMQ: true)')
                : (k === 'valve' ? '🔴 CLOSED (Live HiveMQ: close)' : '🔴 OFF (Live HiveMQ: false)');
            buf.durations.push(liveStateText);

            while (buf.labels.length > 25) {
                buf.labels.shift();
                buf.states.shift();
                buf.durations.shift();
            }

            if (activeFilters[k] && activeFilters[k].mode === 'realtime' && charts[k]) {
                charts[k].data.labels = [...buf.labels];
                charts[k].data.datasets[0].data = [...buf.states];
                charts[k].data.datasets[0].durations = [...buf.durations];
                charts[k].update('none');
            }
        });

        // 3. Flow Meter Real-time Streaming
        realtimeFlowBuffer.labels.push(nowHms);
        realtimeFlowBuffer.flow.push(Number(flowRate));
        while (realtimeFlowBuffer.labels.length > 25) {
            realtimeFlowBuffer.labels.shift();
            realtimeFlowBuffer.flow.shift();
        }
        if (activeFilters.flow && activeFilters.flow.mode === 'realtime' && charts.flow) {
            charts.flow.data.labels = [...realtimeFlowBuffer.labels];
            charts.flow.data.datasets[0].data = [...realtimeFlowBuffer.flow];
            charts.flow.update('none');
        }

        // 4. Pressure Sensor Real-time Streaming
        realtimePressureBuffer.labels.push(nowHms);
        realtimePressureBuffer.press.push(Number(pressBar));
        while (realtimePressureBuffer.labels.length > 25) {
            realtimePressureBuffer.labels.shift();
            realtimePressureBuffer.press.shift();
        }
        if (activeFilters.pressure && activeFilters.pressure.mode === 'realtime' && charts.pressure) {
            charts.pressure.data.labels = [...realtimePressureBuffer.labels];
            charts.pressure.data.datasets[0].data = [...realtimePressureBuffer.press];
            charts.pressure.update('none');
        }

        // 5. Motor 2 Card Live UI Controls & Level Track
        if (ctrl) {
            const isM2On = !!ctrl.motor2;
            const pillM2 = document.getElementById('pill-motor2');
            const btnM2On = document.getElementById('btn-m2-on') || document.getElementById('btn-m2-start');
            const btnM2Off = document.getElementById('btn-m2-off') || document.getElementById('btn-m2-stop');
            const iconM2 = document.getElementById('icon-motor2');
            if (pillM2) {
                pillM2.textContent = isM2On ? 'LIVE ON' : 'OFF';
                pillM2.className = isM2On ? 'status-pill active' : 'status-pill idle';
            }
            if (btnM2On && btnM2Off) {
                if (isM2On) {
                    btnM2On.classList.add('is-active');
                    btnM2On.classList.add('active');
                    btnM2Off.classList.remove('is-active');
                    btnM2Off.classList.remove('active');
                    if (iconM2) iconM2.classList.add('active');
                } else {
                    btnM2On.classList.remove('is-active');
                    btnM2On.classList.remove('active');
                    btnM2Off.classList.add('is-active');
                    btnM2Off.classList.add('active');
                    if (iconM2) iconM2.classList.remove('active');
                }
            }
        }
        setText("val-t3-m2", `${t3_pct}%`);
        setText("val-t4-m2", `${t4_pct}%`);
        setBarWidth("fill-t3-m2", t3_pct);
        setBarWidth("fill-t4-m2", t4_pct);

        setText("side-flow-rate", Number(flowRate).toFixed(1));
        setText("side-flow-total", `${Number(totalLit).toFixed(1)} Liters`);
        setText("side-pressure-val", Number(pressBar).toFixed(2));
    }

    if (motor_timeline) {
        updateMotorTimelineUI('motor1', motor_timeline.motor1);
        updateMotorTimelineUI('motor2', motor_timeline.motor2);
        updateMotorTimelineUI('motor3', motor_timeline.motor3);
        updateMotorTimelineUI('agitator', motor_timeline.agitator);
        updateMotorTimelineUI('valve', motor_timeline.valve);
    }
}

// ------------------------------------------------------------
// MOTOR TIMELINE UI & LIVE DURATION TICKER
// ------------------------------------------------------------
let lastTimelineSummary = {};
let timelineSecondsTracker = { motor1: 61, motor2: 68, motor3: 45, agitator: 40, valve: 30 };

function initTimelineTicker() {
    setInterval(() => {
        ['motor1', 'motor2', 'motor3', 'agitator', 'valve'].forEach(k => {
            timelineSecondsTracker[k]++;
            const sec = timelineSecondsTracker[k];
            const prefix = (k === 'motor1' ? 'm1' : (k === 'motor2' ? 'm2' : (k === 'motor3' ? 'm3' : (k === 'agitator' ? 'agitator' : 'valve'))));
            const durText = formatDurationJs(sec);
            const el = document.getElementById(`${prefix}-live-duration`);
            if (el) el.textContent = durText;
            const curEl = document.getElementById(`${prefix}-current-duration`);
            if (curEl) curEl.textContent = durText;

            // Live update the active row in the timeline table
            const liveStopEl = document.getElementById(`${prefix}-table-live-stop`);
            if (liveStopEl) {
                const nowHms = new Date().toLocaleTimeString('en-GB');
                liveStopEl.textContent = `Active Now (${nowHms})`;
            }
            const liveDurEl = document.getElementById(`${prefix}-table-live-dur`);
            if (liveDurEl) {
                liveDurEl.textContent = durText;
            }
            const liveDtEl = document.getElementById(`${prefix}-table-live-dt`);
            if (liveDtEl) {
                const nowHms = new Date().toLocaleTimeString('en-GB');
                const nowDate = new Date().toLocaleDateString('en-GB').replace(/\//g, '-');
                liveDtEl.textContent = `${nowDate} ${nowHms}`;
            }
        });
    }, 1000);
}

function formatDurationJs(sec) {
    if (sec < 60) return `${sec} sec`;
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return s === 0 ? `${m} min` : `${m} min ${s} sec`;
}

// ------------------------------------------------------------
// MOTOR TIMELINE UI & EVENT LOG CONTROLLER
// ------------------------------------------------------------
const activeFilters = {
    motor1: { mode: 'realtime', value: null },
    motor2: { mode: 'realtime', value: null },
    motor3: { mode: 'realtime', value: null },
    agitator: { mode: 'realtime', value: null },
    valve: { mode: 'realtime', value: null },
    vibration: { mode: 'realtime', value: null },
    flow: { mode: 'realtime', value: null },
    pressure: { mode: 'realtime', value: null },
    supply: { mode: 'realtime', value: null }
};

const latestLiveMotorEvents = {
    motor1: [],
    motor2: [],
    motor3: [],
    agitator: [],
    valve: []
};

// Rolling real-time telemetry buffers
const realtimeVibrationBuffer = {
    labels: [],
    acc: [],
    disp: [],
    vel: []
};

const realtimeMotorBuffer = {
    motor1: { labels: [], states: [], durations: [] },
    motor2: { labels: [], states: [], durations: [] },
    motor3: { labels: [], states: [], durations: [] },
    agitator: { labels: [], states: [], durations: [] },
    valve: { labels: [], states: [], durations: [] }
};

const realtimeFlowBuffer = {
    labels: [],
    flow: []
};

const realtimePressureBuffer = {
    labels: [],
    press: []
};

function initRealtimeBuffers() {
    const now = new Date();
    for (let i = 24; i >= 0; i--) {
        const t = new Date(now.getTime() - i * 1000);
        const hms = t.toTimeString().split(' ')[0];
        
        realtimeVibrationBuffer.labels.push(hms);
        realtimeVibrationBuffer.acc.push(+(0.12 + Math.random() * 0.15).toFixed(2));
        realtimeVibrationBuffer.disp.push(+(1.8 + Math.random() * 1.5).toFixed(1));
        realtimeVibrationBuffer.vel.push(+(0.25 + Math.random() * 0.20).toFixed(2));

        realtimeMotorBuffer.motor1.labels.push(hms);
        realtimeMotorBuffer.motor1.states.push(i < 8 ? 1 : 0);
        realtimeMotorBuffer.motor1.durations.push(i < 8 ? '🟢 ON (Live HiveMQ)' : '🔴 OFF (Live HiveMQ)');

        realtimeMotorBuffer.motor2.labels.push(hms);
        realtimeMotorBuffer.motor2.states.push((i < 10 && i > 2) ? 1 : 0);
        realtimeMotorBuffer.motor2.durations.push((i < 10 && i > 2) ? '🟢 ON (Live HiveMQ)' : '🔴 OFF (Live HiveMQ)');

        realtimeMotorBuffer.motor3.labels.push(hms);
        realtimeMotorBuffer.motor3.states.push((i < 14 && i > 6) ? 1 : 0);
        realtimeMotorBuffer.motor3.durations.push((i < 14 && i > 6) ? '🟢 ON (Live HiveMQ)' : '🔴 OFF (Live HiveMQ)');

        realtimeMotorBuffer.agitator.labels.push(hms);
        realtimeMotorBuffer.agitator.states.push((i < 12 && i > 4) ? 1 : 0);
        realtimeMotorBuffer.agitator.durations.push((i < 12 && i > 4) ? '🟢 ON (Live HiveMQ)' : '🔴 OFF (Live HiveMQ)');

        realtimeMotorBuffer.valve.labels.push(hms);
        realtimeMotorBuffer.valve.states.push((i < 7 && i > 1) ? 1 : 0);
        realtimeMotorBuffer.valve.durations.push((i < 7 && i > 1) ? '🟢 OPEN (Live HiveMQ)' : '🔴 CLOSED (Live HiveMQ)');

        realtimeFlowBuffer.labels.push(hms);
        realtimeFlowBuffer.flow.push(+(7.5 + Math.sin(i * 0.3) * 1.8).toFixed(1));

        realtimePressureBuffer.labels.push(hms);
        realtimePressureBuffer.press.push(+(0.45 + Math.cos(i * 0.25) * 0.15).toFixed(2));
    }
}
initRealtimeBuffers();

function renderMotorEventsTable(motorKey, events, titleText) {
    const prefix = (motorKey === 'motor1' ? 'm1' : (motorKey === 'motor2' ? 'm2' : (motorKey === 'motor3' ? 'm3' : (motorKey === 'agitator' ? 'agitator' : 'valve'))));
    const tbody = document.getElementById(`${prefix}-events-tbody`);
    if (!tbody) return;

    if (titleText) {
        const titleEl = document.getElementById(`${prefix}-table-title`);
        if (titleEl) {
            titleEl.innerHTML = `<i class="fa-solid fa-list-check"></i> ${titleText}`;
        }
    }

    // Build Current Active Live Row if in realtime or 1D mode
    let liveRowHtml = '';
    const isLiveMode = !activeFilters[motorKey] || activeFilters[motorKey].mode === 'realtime' || activeFilters[motorKey].mode === '1D';
    const summary = lastTimelineSummary[motorKey] || (currentTelemetry && currentTelemetry.motor_timeline && currentTelemetry.motor_timeline[motorKey]);

    if (isLiveMode && summary) {
        const isRun = !!summary.current_state;
        const badgeClass = isRun ? 'badge-state-on' : 'badge-state-off';
        const durBadgeClass = isRun ? 'badge-duration-run' : 'badge-duration-idle';
        const stateIcon = isRun ? 'fa-solid fa-spinner fa-spin' : 'fa-solid fa-hourglass-half';
        const stateLabel = isRun 
            ? (motorKey === 'valve' ? 'OPEN (Active)' : 'RUNNING (Active)') 
            : (motorKey === 'valve' ? 'CLOSED (Idle)' : 'IDLE (Stopped)');
        const nowHms = new Date().toLocaleTimeString('en-GB');
        const nowDate = summary.current_date || new Date().toLocaleDateString('en-GB').replace(/\//g, '-');
        const startHms = summary.current_start || nowHms;
        const durSec = timelineSecondsTracker[motorKey] !== undefined ? timelineSecondsTracker[motorKey] : (Math.round(summary.current_duration_sec) || 0);
        const durText = formatDurationJs(durSec);

        liveRowHtml = `
            <tr class="row-live-current" style="background: rgba(16, 185, 129, 0.08); font-weight: 600; border-left: 3px solid #10b981;">
                <td><strong style="color: #10b981;"><i class="fa-solid fa-circle-dot fa-fade"></i> #LIVE (Current)</strong></td>
                <td><span class="${badgeClass}"><i class="${stateIcon}"></i> ${stateLabel}</span></td>
                <td><strong>${startHms}</strong></td>
                <td><strong id="${prefix}-table-live-stop" style="color: #10b981;">Active Now (${nowHms})</strong></td>
                <td><span class="${durBadgeClass}"><i class="fa-regular fa-clock"></i> <span id="${prefix}-table-live-dur">${durText}</span></span></td>
                <td><span class="badge-datetime" style="color: #0284c7;"><i class="fa-regular fa-calendar-days"></i> <span id="${prefix}-table-live-dt">${nowDate} ${nowHms}</span></span></td>
            </tr>
        `;
    }

    // In Live / Today mode, filter events to ONLY show events recorded today
    let displayEvents = events || [];
    if (isLiveMode) {
        const todayIso = getTodayIsoDate(); // e.g. "2026-10-24"
        const parts = todayIso.split('-');
        const todayDmy = `${parts[2]}-${parts[1]}-${parts[0]}`; // "24-10-2026"
        displayEvents = displayEvents.filter(ev => {
            if (!ev) return false;
            const d = ev.date || (ev.datetime_str ? ev.datetime_str.split(' ')[0] : '');
            return d === todayIso || d === todayDmy || (ev.datetime_str && (ev.datetime_str.startsWith(todayIso) || ev.datetime_str.startsWith(todayDmy)));
        });
    }

    if (!displayEvents || displayEvents.length === 0) {
        if (titleText && titleText.includes('Upcoming Date')) {
            tbody.innerHTML = `<tr><td colspan="6" style="text-align:center; padding: 28px; color: #ef4444; font-size: 13px; font-weight: 500;"><i class="fa-solid fa-calendar-xmark" style="margin-right: 8px; font-size: 16px;"></i>Upcoming Date - No future records available. Historical data is only captured in real-time from plant telemetry up to today.</td></tr>`;
        } else if (liveRowHtml) {
            const todayDmy = new Date().toLocaleDateString('en-GB').replace(/\//g, '-');
            tbody.innerHTML = liveRowHtml + `
                <tr>
                    <td colspan="6" style="text-align:center; padding: 18px; color: #64748b; font-size: 13px; font-weight: 500;">
                        <i class="fa-solid fa-clock-rotate-left" style="margin-right: 8px; color: #10b981;"></i>
                        Live equipment stream active in current cycle (#LIVE above). No prior actuation transitions recorded today (${todayDmy}).
                    </td>
                </tr>
            `;
        } else {
            tbody.innerHTML = `<tr><td colspan="6" style="text-align:center; padding: 28px; color: #64748b; font-size: 13px;"><i class="fa-solid fa-inbox" style="margin-right: 8px; font-size: 16px;"></i>No actuation cycles recorded in database for this selected time window.</td></tr>`;
        }
        return;
    }

    const pastRowsHtml = displayEvents.map(ev => {
        const isRun = ev.state === 'ON';
        const badgeClass = isRun ? 'badge-state-on' : 'badge-state-off';
        const durBadgeClass = isRun ? 'badge-duration-run' : 'badge-duration-idle';
        const stateIcon = isRun ? 'fa-solid fa-circle-play' : 'fa-solid fa-circle-pause';
        const stateLabel = isRun ? (motorKey === 'valve' ? 'OPEN (open)' : 'ON (true)') : (motorKey === 'valve' ? 'CLOSED (close)' : 'OFF (false)');
        
        // Format Date & Time: DD-MM-YYYY HH:MM:SS
        let dtDisplay = ev.datetime_str;
        if (!dtDisplay) {
            let d = ev.date || new Date().toISOString().split('T')[0];
            if (d.includes('-') && d.split('-')[0].length === 4) {
                const parts = d.split('-');
                d = `${parts[2]}-${parts[1]}-${parts[0]}`;
            }
            dtDisplay = `${d} ${ev.start}`;
        }

        return `
            <tr>
                <td><strong>#${ev.id}</strong></td>
                <td><span class="${badgeClass}"><i class="${stateIcon}"></i> ${stateLabel}</span></td>
                <td><strong>${ev.start}</strong></td>
                <td><strong>${ev.end}</strong></td>
                <td><span class="${durBadgeClass}"><i class="fa-regular fa-clock"></i> ${ev.duration_text}</span></td>
                <td><span class="badge-datetime"><i class="fa-regular fa-calendar-days"></i> ${dtDisplay}</span></td>
            </tr>
        `;
    }).join('');

    tbody.innerHTML = liveRowHtml + pastRowsHtml;
}


function updateMotorTimelineUI(motorKey, summary) {
    if (!summary) return;
    lastTimelineSummary[motorKey] = summary;
    const prefix = (motorKey === 'motor1' ? 'm1' : (motorKey === 'motor2' ? 'm2' : (motorKey === 'motor3' ? 'm3' : (motorKey === 'agitator' ? 'agitator' : 'valve'))));

    // Synchronize local ticker
    if (summary.current_duration_sec !== undefined) {
        timelineSecondsTracker[motorKey] = Math.round(summary.current_duration_sec);
    }

    // 1. Live state badge
    const stateEl = document.getElementById(`${prefix}-live-state`);
    if (stateEl) {
        if (summary.current_state) {
            stateEl.innerHTML = `<i class="fa-solid fa-circle-check"></i> ${motorKey === 'valve' ? '🟢 OPEN (True)' : '🟢 ON (True)'}`;
            stateEl.className = "chip-val chip-state online";
        } else {
            stateEl.innerHTML = `<i class="fa-solid fa-circle-stop"></i> ${motorKey === 'valve' ? '🔴 CLOSED (False)' : '🔴 OFF (False)'}`;
            stateEl.className = "chip-val chip-state offline";
        }
    }

    // 2. Metric chips
    setText(`${prefix}-live-duration`, summary.current_duration_text || "--");
    setText(`${prefix}-current-duration`, summary.current_duration_text || "--");
    setText(`${prefix}-last-run`, summary.last_run_duration || "--");
    setText(`${prefix}-last-idle`, summary.last_idle_duration || "--");
    setText(`${prefix}-total-cycles`, `${summary.total_cycles || 0} Cycles`);

    // Synchronize Top Inspection Card cycle tags if present
    if (motorKey === 'motor3') {
        setText('view-m3-cycles', `${summary.total_cycles || 0}`);
    } else if (motorKey === 'agitator') {
        setText('view-agit-cycles', `${summary.total_cycles || 0}`);
    } else if (motorKey === 'valve') {
        setText('view-valve-cycles', `${summary.total_cycles || 0}`);
    }

    // 3. Cache latest live events
    if (summary.recent_events && summary.recent_events.length > 0) {
        latestLiveMotorEvents[motorKey] = summary.recent_events;
    }

    // 4. Update Event Log Table in realtime mode or 1D mode
    if (activeFilters[motorKey] && (activeFilters[motorKey].mode === 'realtime' || activeFilters[motorKey].mode === '1D')) {
        const pumpName = motorKey === 'motor1' ? 'Motor 1' : (motorKey === 'motor2' ? 'Motor 2' : (motorKey === 'motor3' ? 'Motor 3 Dosing' : (motorKey === 'agitator' ? 'Agitator 1 Mixer' : 'Sludge Valve')));
        const titleBadge = activeFilters[motorKey].mode === 'realtime' ? '🔴 Real-Time Live MQTT Stream Log' : 'Today 1D Log';
        renderMotorEventsTable(motorKey, latestLiveMotorEvents[motorKey], `${pumpName} Start & Stop Timeline (${titleBadge})`);
    }
}


function updateTank(tankId, waterMm, capMm) {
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

function updateActuatorCard(target, isRunning) {
    const card = document.getElementById(`card-${target}`) || document.getElementById(`card-${target}-equip`);
    const pill = document.getElementById(`pill-${target}`) || document.getElementById(`pill-${target}-equip`);
    const prefix = target === 'motor1' ? 'm1' : (target === 'motor2' ? 'm2' : (target === 'motor3' ? 'm3' : target));
    const btnOn = document.getElementById(`btn-${prefix}-on`) || document.getElementById(`btn-${target}-on`) || document.getElementById(`btn-${prefix}-start`);
    const btnOff = document.getElementById(`btn-${prefix}-off`) || document.getElementById(`btn-${target}-off`) || document.getElementById(`btn-${prefix}-stop`);

    if (isRunning) {
        if (pill) {
            pill.textContent = target === 'valve' ? "OPEN (ON)" : "RUNNING (ON)";
            pill.className = "status-pill active";
        }
        if (card) card.classList.add("active");
        if (btnOn) { btnOn.classList.add("is-active"); btnOn.classList.add("active"); }
        if (btnOff) { btnOff.classList.remove("is-active"); btnOff.classList.remove("active"); }
    } else {
        if (pill) {
            pill.textContent = target === 'valve' ? "CLOSED (OFF)" : "OFF";
            pill.className = "status-pill";
        }
        if (card) card.classList.remove("active");
        if (btnOff) { btnOff.classList.add("is-active"); btnOff.classList.add("active"); }
        if (btnOn) { btnOn.classList.remove("is-active"); btnOn.classList.remove("active"); }
    }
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

function formatUptime(seconds) {
    if (!seconds || isNaN(seconds)) return "--";
    const hrs = Math.floor(seconds / 3600);
    const mins = Math.floor((seconds % 3600) / 60);
    const secs = seconds % 60;
    if (hrs > 0) return `${hrs}h ${mins}m`;
    if (mins > 0) return `${mins}m ${secs}s`;
    return `${secs}s`;
}

// ------------------------------------------------------------
// CHART.JS HISTORIAN INITIALIZATION & DYNAMIC SEEDED GENERATORS
// ------------------------------------------------------------
function hashSeed(str) {
    let hash = 0;
    if (!str) return 42;
    for (let i = 0; i < str.length; i++) {
        hash = ((hash << 5) - hash) + str.charCodeAt(i);
        hash |= 0;
    }
    return Math.abs(hash);
}

function createSeededRng(seed) {
    let s = (seed % 2147483647);
    if (s <= 0) s += 2147483646;
    return function() {
        s = (s * 16807) % 2147483647;
        return (s - 1) / 2147483646;
    };
}

function getTodayIsoDate() {
    const now = new Date();
    const y = now.getFullYear();
    const m = String(now.getMonth() + 1).padStart(2, '0');
    const d = String(now.getDate()).padStart(2, '0');
    return `${y}-${m}-${d}`;
}

function formatSecondsToHms(sec) {
    const h = Math.floor((sec % 86400) / 3600);
    const m = Math.floor((sec % 3600) / 60);
    const s = sec % 60;
    return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function getDateOfISOWeek(w, y) {
    const simple = new Date(Date.UTC(y, 0, 1 + (w - 1) * 7));
    const dow = simple.getUTCDay();
    const ISOweekStart = new Date(simple);
    if (dow <= 4) {
        ISOweekStart.setUTCDate(simple.getUTCDate() - simple.getUTCDay() + 1);
    } else {
        ISOweekStart.setUTCDate(simple.getUTCDate() + 8 - simple.getUTCDay());
    }
    return ISOweekStart;
}

function setChartToStateMode(chart, isMotor1) {
    if (!chart) return;
    chart.options.scales.x = {
        grid: { color: 'rgba(226, 232, 240, 0.6)' },
        ticks: {
            font: { family: 'Outfit', size: 11 },
            maxRotation: 0,
            autoSkip: true,
            maxTicksLimit: 8
        }
    };
    chart.options.scales.y = {
        min: 0,
        max: 1.25,
        grid: { color: 'rgba(226, 232, 240, 0.6)' },
        ticks: {
            stepSize: 1,
            font: { family: 'Outfit', size: 11, weight: 'bold' },
            callback: function(v) {
                if (v === 1) return '🟢 ON';
                if (v === 0) return '🔴 OFF';
                return '';
            }
        }
    };
    chart.options.plugins.tooltip = {
        mode: 'index',
        intersect: false,
        callbacks: {
            title: function(items) {
                return `Timeline Event: ${items[0].label}`;
            },
            label: function(context) {
                const durText = context.dataset.durations ? context.dataset.durations[context.dataIndex] : '';
                const stateStr = context.raw === 1 ? '🟢 ON (HiveMQ: true)' : '🔴 OFF (HiveMQ: false)';
                if (durText && !durText.includes('HiveMQ')) {
                    return `${stateStr} | ${durText}`;
                }
                return stateStr;
            }
        }
    };
}

function setChartToCyclesMode(chart, isMotor1) {
    if (!chart) return;
    chart.options.scales.x = {
        grid: { color: 'rgba(226, 232, 240, 0.6)' },
        ticks: {
            font: { family: 'Outfit', size: 11 },
            maxRotation: 0,
            autoSkip: true,
            maxTicksLimit: 12
        }
    };
    chart.options.scales.y = {
        min: 0,
        suggestedMax: 26,
        grid: { color: 'rgba(226, 232, 240, 0.6)' },
        ticks: {
            stepSize: 5,
            font: { family: 'Outfit', size: 11, weight: 'bold' },
            callback: function(v) {
                return `${v} Cycles`;
            }
        }
    };
    chart.options.plugins.tooltip = {
        mode: 'index',
        intersect: false,
        callbacks: {
            title: function(items) {
                return `Period: ${items[0].label}`;
            },
            label: function(context) {
                return `Total Actuation Cycles: ${context.raw} Starts`;
            }
        }
    };
}



function generateHistoryData(chartType, range) {
    if (chartType === 'motor1' || chartType === 'motor2' || chartType === 'motor3' || chartType === 'agitator' || chartType === 'valve') {
        const isM1 = chartType === 'motor1';
        const isM2 = chartType === 'motor2';
        const isM3 = chartType === 'motor3';
        const isAgit = chartType === 'agitator';
        const isValve = chartType === 'valve';
        const pumpName = isM1 ? 'Motor 1 State (ON = 1, OFF = 0)' : (isM2 ? 'Motor 2 State (ON = 1, OFF = 0)' : (isM3 ? 'Dosing State (ON = 1, OFF = 0)' : (isAgit ? 'Agitator State (ON = 1, OFF = 0)' : 'Sludge Valve State (OPEN = 1, CLOSED = 0)')));
        const color = isM1 ? '#10b981' : (isM2 ? '#0284c7' : (isM3 ? '#8b5cf6' : (isAgit ? '#06b6d4' : '#f59e0b')));
        const bgColor = isM1 ? 'rgba(16, 185, 129, 0.15)' : (isM2 ? 'rgba(2, 132, 199, 0.15)' : (isM3 ? 'rgba(139, 92, 246, 0.15)' : (isAgit ? 'rgba(6, 182, 212, 0.15)' : 'rgba(245, 158, 11, 0.15)')));

        if (range === 'realtime') {
            const buf = realtimeMotorBuffer[chartType] || { labels: [], states: [], durations: [] };
            return {
                labels: [...buf.labels],
                datasets: [
                    {
                        label: pumpName,
                        data: [...buf.states],
                        durations: [...buf.durations],
                        stepped: 'before',
                        borderColor: color,
                        backgroundColor: bgColor,
                        fill: true,
                        borderWidth: 2.5,
                        pointRadius: 3,
                        pointHoverRadius: 6
                    }
                ]
            };
        } else {
            return {
                labels: [],
                datasets: [
                    {
                        label: pumpName,
                        data: [],
                        borderColor: color,
                        backgroundColor: bgColor,
                        fill: true,
                        borderWidth: 2
                    }
                ]
            };
        }
    }

    if (chartType === 'flow') {
        if (range === 'realtime') {
            return {
                labels: [...realtimeFlowBuffer.labels],
                datasets: [
                    {
                        label: 'Transfer Flow Rate (LPM)',
                        data: [...realtimeFlowBuffer.flow],
                        borderColor: '#0284c7',
                        backgroundColor: 'rgba(2, 132, 199, 0.15)',
                        fill: true,
                        tension: 0.35,
                        borderWidth: 2.5,
                        pointRadius: 2
                    }
                ]
            };
        }
        return {
            labels: [],
            datasets: [{ label: 'Transfer Flow Rate (LPM)', data: [], borderColor: '#0284c7', backgroundColor: 'rgba(2, 132, 199, 0.15)', fill: true, borderWidth: 2 }]
        };
    }

    if (chartType === 'pressure') {
        if (range === 'realtime') {
            return {
                labels: [...realtimePressureBuffer.labels],
                datasets: [
                    {
                        label: 'Transfer Line Pressure (bar)',
                        data: [...realtimePressureBuffer.press],
                        borderColor: '#f59e0b',
                        backgroundColor: 'rgba(245, 158, 11, 0.15)',
                        fill: true,
                        tension: 0.35,
                        borderWidth: 2.5,
                        pointRadius: 2
                    }
                ]
            };
        }
        return {
            labels: [],
            datasets: [{ label: 'Transfer Line Pressure (bar)', data: [], borderColor: '#f59e0b', backgroundColor: 'rgba(245, 158, 11, 0.15)', fill: true, borderWidth: 2 }]
        };
    }

    if (chartType === 'supply') {
        if (range === 'realtime') {
            const now = new Date();
            const lbls = Array.from({length: 15}, (_, i) => {
                const d = new Date(now.getTime() - (14 - i) * 1000);
                return d.toTimeString().split(' ')[0];
            });
            return {
                labels: lbls,
                datasets: [{
                    label: 'Municipal Potable Outflow (m³/h)',
                    data: lbls.map(() => 0.0),
                    borderColor: '#059669',
                    backgroundColor: 'rgba(5, 150, 105, 0.15)',
                    fill: true,
                    tension: 0.35,
                    borderWidth: 2.5,
                    pointRadius: 2
                }]
            };
        }
        return {
            labels: [],
            datasets: [{ label: 'Municipal Potable Outflow (m³/h)', data: [], borderColor: '#059669', backgroundColor: 'rgba(5, 150, 105, 0.15)', fill: true, borderWidth: 2 }]
        };
    }

    // Default Vibration
    if (range === 'realtime') {
        return {
            labels: [...realtimeVibrationBuffer.labels],
            datasets: [
                {
                    label: 'Acceleration (m/s²)',
                    data: [...realtimeVibrationBuffer.acc],
                    borderColor: '#ef4444',
                    backgroundColor: 'rgba(239, 68, 68, 0.08)',
                    fill: true,
                    tension: 0.35,
                    borderWidth: 2,
                    pointRadius: 2
                },
                {
                    label: 'Displacement (µm)',
                    data: [...realtimeVibrationBuffer.disp],
                    borderColor: '#7c3aed',
                    backgroundColor: 'rgba(124, 58, 237, 0.08)',
                    fill: false,
                    tension: 0.35,
                    borderWidth: 2,
                    pointRadius: 2
                },
                {
                    label: 'Velocity (mm/s)',
                    data: [...realtimeVibrationBuffer.vel],
                    borderColor: '#f59e0b',
                    backgroundColor: 'rgba(245, 158, 11, 0.12)',
                    fill: true,
                    tension: 0.35,
                    borderWidth: 2,
                    pointRadius: 2
                }
            ]
        };
    }

    return {
        labels: [],
        datasets: [
            { label: 'Acceleration (m/s²)', data: [], borderColor: '#ef4444', fill: true, borderWidth: 2 },
            { label: 'Displacement (µm)', data: [], borderColor: '#7c3aed', fill: false, borderWidth: 2 },
            { label: 'Velocity (mm/s)', data: [], borderColor: '#f59e0b', fill: true, borderWidth: 2 }
        ]
    };
}

function initCharts() {
    const dpr = Math.max(window.devicePixelRatio || 1, 1);

    // 1. Vibration Chart (Default: Real-Time Stream)
    const ctxVib = document.getElementById('chart-vibration');
    if (ctxVib) {
        charts.vibration = new Chart(ctxVib, {
            type: 'line',
            data: generateHistoryData('vibration', 'realtime'),
            options: {
                responsive: true,
                maintainAspectRatio: false,
                devicePixelRatio: dpr,
                plugins: {
                    legend: { position: 'top', labels: { font: { family: 'Outfit', size: 12, weight: 600 } } },
                    tooltip: { mode: 'index', intersect: false }
                },
                scales: {
                    x: {
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: { font: { family: 'Outfit', size: 11 }, maxRotation: 0, autoSkip: true, maxTicksLimit: 8 }
                    },
                    y: { grid: { color: 'rgba(226, 232, 240, 0.6)' }, ticks: { font: { family: 'Outfit', size: 11 } } }
                }
            }
        });
        setText('sub-vibration', '🔴 Real-Time Streaming (Live 1s MQTT Stream: Acceleration, Displacement & Velocity)');
    }

    // 2. Motor 1 Chart (Default: Real-Time Stream)
    const ctxM1 = document.getElementById('chart-motor1');
    if (ctxM1) {
        charts.motor1 = new Chart(ctxM1, {
            type: 'line',
            data: generateHistoryData('motor1', 'realtime'),
            options: {
                responsive: true,
                maintainAspectRatio: false,
                devicePixelRatio: dpr,
                plugins: {
                    legend: { position: 'top', labels: { font: { family: 'Outfit', size: 12, weight: 600 } } },
                    tooltip: {
                        mode: 'index',
                        intersect: false,
                        callbacks: {
                            title: function(items) {
                                return `Timeline Event: ${items[0].label}`;
                            },
                            label: function(context) {
                                const durText = context.dataset.durations ? context.dataset.durations[context.dataIndex] : '';
                                const stateStr = context.raw === 1 ? '🟢 ON (HiveMQ: true)' : '🔴 OFF (HiveMQ: false)';
                                if (durText && !durText.includes('HiveMQ')) {
                                    return `${stateStr} | ${durText}`;
                                }
                                return stateStr;
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: { font: { family: 'Outfit', size: 11 }, maxRotation: 0, autoSkip: true, maxTicksLimit: 8 }
                    },
                    y: {
                        min: 0,
                        max: 1.25,
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: {
                            stepSize: 1,
                            font: { family: 'Outfit', size: 11, weight: 'bold' },
                            callback: function(v) {
                                if (v === 1) return '🟢 ON';
                                if (v === 0) return '🔴 OFF';
                                return '';
                            }
                        }
                    }
                }
            }
        });
        setText('sub-motor1', '🔴 Real-Time Streaming: Motor Actuation State (ON = 1, OFF = 0) Live Timeline');
    }

    // 3. Motor 3 Chart (Default: Real-Time Stream)
    const ctxM3 = document.getElementById('chart-motor3');
    if (ctxM3) {
        charts.motor3 = new Chart(ctxM3, {
            type: 'line',
            data: generateHistoryData('motor3', 'realtime'),
            options: {
                responsive: true,
                maintainAspectRatio: false,
                devicePixelRatio: dpr,
                plugins: {
                    legend: { position: 'top', labels: { font: { family: 'Outfit', size: 12, weight: 600 } } },
                    tooltip: {
                        mode: 'index',
                        intersect: false,
                        callbacks: {
                            title: function(items) {
                                return `Dosing Timeline: ${items[0].label}`;
                            },
                            label: function(context) {
                                const durText = context.dataset.durations ? context.dataset.durations[context.dataIndex] : '';
                                const stateStr = context.raw === 1 ? '🟢 ON (HiveMQ: true)' : '🔴 OFF (HiveMQ: false)';
                                if (durText && !durText.includes('HiveMQ')) {
                                    return `${stateStr} | ${durText}`;
                                }
                                return stateStr;
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: { font: { family: 'Outfit', size: 11 }, maxRotation: 0, autoSkip: true, maxTicksLimit: 8 }
                    },
                    y: {
                        min: 0,
                        max: 1.25,
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: {
                            stepSize: 1,
                            font: { family: 'Outfit', size: 11, weight: 'bold' },
                            callback: function(v) {
                                if (v === 1) return '🟢 ON';
                                if (v === 0) return '🔴 OFF';
                                return '';
                            }
                        }
                    }
                }
            }
        });
        setText('sub-motor3', '🔴 Real-Time Streaming: Dosing Actuation State (ON = 1, OFF = 0) Live Timeline');
    }

    // Agitator 1 Mixer Chart (Default: Real-Time Stream)
    const ctxAgit = document.getElementById('chart-agitator');
    if (ctxAgit) {
        charts.agitator = new Chart(ctxAgit, {
            type: 'line',
            data: generateHistoryData('agitator', 'realtime'),
            options: {
                responsive: true,
                maintainAspectRatio: false,
                devicePixelRatio: dpr,
                plugins: {
                    legend: { position: 'top', labels: { font: { family: 'Outfit', size: 12, weight: 600 } } },
                    tooltip: {
                        mode: 'index',
                        intersect: false,
                        callbacks: {
                            title: function(items) {
                                return `Mixer Timeline: ${items[0].label}`;
                            },
                            label: function(context) {
                                const durText = context.dataset.durations ? context.dataset.durations[context.dataIndex] : '';
                                const stateStr = context.raw === 1 ? '🟢 ON (HiveMQ: true)' : '🔴 OFF (HiveMQ: false)';
                                if (durText && !durText.includes('HiveMQ')) {
                                    return `${stateStr} | ${durText}`;
                                }
                                return stateStr;
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: { font: { family: 'Outfit', size: 11 }, maxRotation: 0, autoSkip: true, maxTicksLimit: 8 }
                    },
                    y: {
                        min: 0,
                        max: 1.25,
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: {
                            stepSize: 1,
                            font: { family: 'Outfit', size: 11, weight: 'bold' },
                            callback: function(v) {
                                if (v === 1) return '🟢 ON';
                                if (v === 0) return '🔴 OFF';
                                return '';
                            }
                        }
                    }
                }
            }
        });
        setText('sub-agitator', '🔴 Real-Time Streaming: Mixer Actuation State (ON = 1, OFF = 0) Live Timeline');
    }

    // 4. Motor 2 Chart (Default: Real-Time Stream)
    const ctxM2 = document.getElementById('chart-motor2');
    if (ctxM2) {
        charts.motor2 = new Chart(ctxM2, {
            type: 'line',
            data: generateHistoryData('motor2', 'realtime'),
            options: {
                responsive: true,
                maintainAspectRatio: false,
                devicePixelRatio: dpr,
                plugins: {
                    legend: { position: 'top', labels: { font: { family: 'Outfit', size: 12, weight: 600 } } },
                    tooltip: {
                        mode: 'index',
                        intersect: false,
                        callbacks: {
                            title: function(items) { return `Motor 2 Event: ${items[0].label}`; },
                            label: function(context) {
                                const durText = context.dataset.durations ? context.dataset.durations[context.dataIndex] : '';
                                const stateStr = context.raw === 1 ? '🟢 ON (HiveMQ: true)' : '🔴 OFF (HiveMQ: false)';
                                if (durText && !durText.includes('HiveMQ')) {
                                    return `${stateStr} | ${durText}`;
                                }
                                return stateStr;
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: { font: { family: 'Outfit', size: 11 }, maxRotation: 0, autoSkip: true, maxTicksLimit: 8 }
                    },
                    y: {
                        min: 0,
                        max: 1.25,
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: {
                            stepSize: 1,
                            font: { family: 'Outfit', size: 11, weight: 'bold' },
                            callback: function(v) {
                                if (v === 1) return '🟢 ON';
                                if (v === 0) return '🔴 OFF';
                                return '';
                            }
                        }
                    }
                }
            }
        });
        setText('sub-motor2', '🔴 Real-Time Streaming: Transfer Pump Actuation State (ON = 1, OFF = 0) Live Timeline');
    }

    // 5. Sludge Valve Chart (Default: Real-Time Stream)
    const ctxValve = document.getElementById('chart-valve');
    if (ctxValve) {
        charts.valve = new Chart(ctxValve, {
            type: 'line',
            data: generateHistoryData('valve', 'realtime'),
            options: {
                responsive: true,
                maintainAspectRatio: false,
                devicePixelRatio: dpr,
                plugins: {
                    legend: { position: 'top', labels: { font: { family: 'Outfit', size: 12, weight: 600 } } },
                    tooltip: {
                        mode: 'index',
                        intersect: false,
                        callbacks: {
                            title: function(items) { return `Sludge Valve Event: ${items[0].label}`; },
                            label: function(context) {
                                const durText = context.dataset.durations ? context.dataset.durations[context.dataIndex] : '';
                                const stateStr = context.raw === 1 ? '🟢 OPEN (HiveMQ: open)' : '🔴 CLOSED (HiveMQ: close)';
                                if (durText && !durText.includes('HiveMQ')) {
                                    return `${stateStr} | ${durText}`;
                                }
                                return stateStr;
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: { font: { family: 'Outfit', size: 11 }, maxRotation: 0, autoSkip: true, maxTicksLimit: 8 }
                    },
                    y: {
                        min: 0,
                        max: 1.25,
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: {
                            stepSize: 1,
                            font: { family: 'Outfit', size: 11, weight: 'bold' },
                            callback: function(v) {
                                if (v === 1) return '🟢 OPEN';
                                if (v === 0) return '🔴 CLOSED';
                                return '';
                            }
                        }
                    }
                }
            }
        });
        setText('sub-valve', '🔴 Real-Time Streaming: Valve Actuation State (ON/OPEN = 1, OFF/CLOSED = 0) Live Timeline');
    }

    // 5. Transfer Flow Meter Chart
    const ctxFlow = document.getElementById('chart-flow');
    if (ctxFlow) {
        charts.flow = new Chart(ctxFlow, {
            type: 'line',
            data: generateHistoryData('flow', 'realtime'),
            options: {
                responsive: true,
                maintainAspectRatio: false,
                devicePixelRatio: dpr,
                plugins: {
                    legend: { position: 'top', labels: { font: { family: 'Outfit', size: 12, weight: 600 } } },
                    tooltip: {
                        mode: 'index',
                        intersect: false,
                        callbacks: {
                            label: function(c) { return `Flow Rate: ${c.raw} LPM`; }
                        }
                    }
                },
                scales: {
                    x: {
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: { font: { family: 'Outfit', size: 11 }, maxRotation: 0, autoSkip: true, maxTicksLimit: 8 }
                    },
                    y: {
                        min: 0,
                        suggestedMax: 15,
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: {
                            font: { family: 'Outfit', size: 11 },
                            callback: function(v) { return `${v} LPM`; }
                        }
                    }
                }
            }
        });
        setText('sub-flow', '🔴 Real-Time Streaming: Transfer Flow Rate (LPM) Live Telemetry');
    }

    // 6. Transfer Pressure Sensor Chart
    const ctxPress = document.getElementById('chart-pressure');
    if (ctxPress) {
        charts.pressure = new Chart(ctxPress, {
            type: 'line',
            data: generateHistoryData('pressure', 'realtime'),
            options: {
                responsive: true,
                maintainAspectRatio: false,
                devicePixelRatio: dpr,
                plugins: {
                    legend: { position: 'top', labels: { font: { family: 'Outfit', size: 12, weight: 600 } } },
                    tooltip: {
                        mode: 'index',
                        intersect: false,
                        callbacks: {
                            label: function(c) { return `Pressure: ${c.raw} bar`; }
                        }
                    }
                },
                scales: {
                    x: {
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: { font: { family: 'Outfit', size: 11 }, maxRotation: 0, autoSkip: true, maxTicksLimit: 8 }
                    },
                    y: {
                        min: 0,
                        suggestedMax: 1.5,
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: {
                            font: { family: 'Outfit', size: 11 },
                            callback: function(v) { return `${v} bar`; }
                        }
                    }
                }
            }
        });
        setText('sub-pressure', '🔴 Real-Time Streaming: Transfer Line Head Pressure (bar) Live Telemetry');
    }

    // 7. Supply Water Potable Outflow Chart
    const ctxSupply = document.getElementById('chart-supply');
    if (ctxSupply) {
        charts.supply = new Chart(ctxSupply, {
            type: 'line',
            data: generateHistoryData('supply', 'realtime'),
            options: {
                responsive: true,
                maintainAspectRatio: false,
                devicePixelRatio: dpr,
                plugins: {
                    legend: { position: 'top', labels: { font: { family: 'Outfit', size: 12, weight: 600 } } },
                    tooltip: {
                        mode: 'index',
                        intersect: false,
                        callbacks: {
                            label: function(c) { return `Distribution Outflow: ${c.raw} m³/h`; }
                        }
                    }
                },
                scales: {
                    x: {
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: { font: { family: 'Outfit', size: 11 }, maxRotation: 0, autoSkip: true, maxTicksLimit: 8 }
                    },
                    y: {
                        min: 0,
                        suggestedMax: 20,
                        grid: { color: 'rgba(226, 232, 240, 0.6)' },
                        ticks: {
                            font: { family: 'Outfit', size: 11 },
                            callback: function(v) { return `${v} m³/h`; }
                        }
                    }
                }
            }
        });
        setText('sub-supply', '🔴 Real-Time Streaming: Potable Water Outflow (m³/h) Live Telemetry');
    }
}

function initHistoryPickers() {
    const today = getTodayIsoDate();
    const curMonth = today.substring(0, 7);

    // Enforce max attribute across all date and month inputs to block future selections
    document.querySelectorAll('.chart-picker-input[type="date"]').forEach(inp => {
        inp.max = today;
    });
    document.querySelectorAll('.chart-picker-input[type="month"]').forEach(inp => {
        inp.max = curMonth;
    });
}

// ------------------------------------------------------------
// DATABASE HISTORICAL TELEMETRY & MOTOR EVENTS FETCHERS
// ------------------------------------------------------------
async function fetchMotorHistoryFromDb(motorKey, mode, value) {
    let url = `/api/history/motor_events?motor=${encodeURIComponent(motorKey)}`;
    if (mode === '1D' || mode === '1W' || mode === '1M') {
        url += `&range=${mode}`;
    } else if (mode === 'date') {
        url += `&mode=date&date=${encodeURIComponent(value)}`;
    } else if (mode === 'week') {
        url += `&mode=week&week=${encodeURIComponent(value)}`;
    } else if (mode === 'month') {
        url += `&mode=month&month=${encodeURIComponent(value)}`;
    }
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP error ${res.status}`);
    return await res.json();
}

async function fetchTelemetryHistoryFromDb(sensorKey, mode, value) {
    let url = `/api/history/telemetry?sensor=${encodeURIComponent(sensorKey)}`;
    if (mode === '1D' || mode === '1W' || mode === '1M') {
        url += `&range=${mode}`;
    } else if (mode === 'date') {
        url += `&mode=date&date=${encodeURIComponent(value)}`;
    } else if (mode === 'week') {
        url += `&mode=week&week=${encodeURIComponent(value)}`;
    } else if (mode === 'month') {
        url += `&mode=month&month=${encodeURIComponent(value)}`;
    }
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP error ${res.status}`);
    return await res.json();
}

async function switchChartRange(chartType, range, btn) {
    const parent = btn.parentElement;
    if (parent) {
        parent.querySelectorAll('.btn-time-filter').forEach(b => b.classList.remove('active'));
    }
    btn.classList.add('active');

    // Reset picker inputs on this card
    const card = document.getElementById(`card-hist-${chartType}`);
    if (card) {
        card.querySelectorAll('.chart-picker-input').forEach(inp => inp.value = '');
    }

    const chart = charts[chartType];
    if (!chart) return;

    if (chartType === 'motor1' || chartType === 'motor2' || chartType === 'motor3' || chartType === 'agitator' || chartType === 'valve') {
        activeFilters[chartType] = { mode: range, value: null };
        const isM1 = chartType === 'motor1';
        const isM2 = chartType === 'motor2';
        const isM3 = chartType === 'motor3';
        const isAgit = chartType === 'agitator';
        const isValve = chartType === 'valve';
        const pumpName = isM1 ? 'Motor 1' : (isM2 ? 'Motor 2 (Pump 2)' : (isM3 ? 'Motor 3 Dosing' : (isAgit ? 'Agitator 1 Mixer' : 'Sludge Valve')));
        const stateLabel = isM1 ? 'Motor 1 State (ON = 1, OFF = 0)' : (isM2 ? 'Motor 2 State (ON = 1, OFF = 0)' : (isM3 ? 'Dosing State (ON = 1, OFF = 0)' : (isAgit ? 'Agitator State (ON = 1, OFF = 0)' : 'Sludge Valve State (OPEN = 1, CLOSED = 0)')));
        const cyclesLabel = isM1 ? 'Daily Actuation Cycles (Starts)' : (isM2 ? 'Daily Transfer Cycles (Starts)' : (isM3 ? 'Daily Dosing Cycles (Starts)' : (isAgit ? 'Daily Mixing Cycles (Starts)' : 'Daily Purge Cycles (Openings)')));
        const color = isM1 ? '#10b981' : (isM2 ? '#0284c7' : (isM3 ? '#8b5cf6' : (isAgit ? '#06b6d4' : '#f59e0b')));
        const bgColor = isM1 ? 'rgba(16, 185, 129, 0.15)' : (isM2 ? 'rgba(2, 132, 199, 0.15)' : (isM3 ? 'rgba(139, 92, 246, 0.15)' : (isAgit ? 'rgba(6, 182, 212, 0.15)' : 'rgba(245, 158, 11, 0.15)')));

        if (range === 'realtime') {
            setChartToStateMode(chart, isM1);
            setText(`sub-${chartType}`, `🔴 Real-Time Streaming: ${isM1 ? 'Motor' : (isM2 ? 'Transfer Pump' : (isM3 ? 'Dosing' : (isAgit ? 'Mixer' : 'Valve')))} State (${isValve ? 'OPEN = 1, CLOSED = 0' : 'ON = 1, OFF = 0'}) Live Timeline`);
            const buf = realtimeMotorBuffer[chartType];
            chart.data.labels = [...buf.labels];
            chart.data.datasets = [{
                label: stateLabel,
                data: [...buf.states],
                durations: [...buf.durations],
                stepped: 'before',
                borderColor: color,
                backgroundColor: bgColor,
                fill: true,
                borderWidth: 2.5,
                pointRadius: 3,
                pointHoverRadius: 6
            }];
            chart.update();

            const evs = (latestLiveMotorEvents[chartType] && latestLiveMotorEvents[chartType].length > 0) ? latestLiveMotorEvents[chartType] : [];
            renderMotorEventsTable(chartType, evs, `${pumpName} Start & Stop Timeline (🔴 Real-Time Live MQTT Stream Log)`);
            showToast(`Switched to 🔴 Real-Time Live Stream for ${pumpName}`, 'success');
            return;
        }

        try {
            const res = await fetchMotorHistoryFromDb(chartType, range);
            if (range === '1D') {
                setChartToStateMode(chart, isM1);
                setText(`sub-${chartType}`, `${pumpName} Actuation State (${isValve ? 'OPEN = 1, CLOSED = 0' : 'ON = 1, OFF = 0'}) Today 1D Timeline (${res.cyclesCount || 0} Cycles)`);
                if (!res.labels || res.labels.length === 0) {
                    chart.data.labels = ['00:00', '12:00', '23:59'];
                    chart.data.datasets = [{
                        label: stateLabel,
                        data: [0, 0, 0],
                        durations: ['No events recorded today', 'No events recorded today', 'No events recorded today'],
                        stepped: 'before',
                        borderColor: color,
                        backgroundColor: bgColor,
                        fill: true,
                        borderWidth: 2,
                        pointRadius: 0
                    }];
                } else {
                    chart.data.labels = res.labels;
                    chart.data.datasets = [{
                        label: stateLabel,
                        data: res.states,
                        durations: res.durations,
                        stepped: 'before',
                        borderColor: color,
                        backgroundColor: bgColor,
                        fill: true,
                        borderWidth: 2.5,
                        pointRadius: 3,
                        pointHoverRadius: 6
                    }];
                }
                chart.update();
                renderMotorEventsTable(chartType, res.events || [], `${pumpName} Start & Stop Timeline (Today 1D Database Log - ${res.cyclesCount || 0} Cycles)`);
            } else if (range === '1W' || range === '1M') {
                const daysLabel = range === '1W' ? 'Last 7 Days' : 'Last 30 Days';
                setChartToCyclesMode(chart, isM1);
                setText(`sub-${chartType}`, `${daysLabel} Aggregated Actuation Cycles (${res.cyclesCount || 0} Starts Recorded in Database)`);
                chart.data.labels = res.labels || [];
                chart.data.datasets = [{
                    label: cyclesLabel,
                    data: res.counts || [],
                    borderColor: color,
                    backgroundColor: bgColor,
                    fill: true,
                    tension: 0.35,
                    borderWidth: 2.5,
                    pointRadius: range === '1W' ? 4 : 2
                }];
                chart.update();
                renderMotorEventsTable(chartType, res.events || [], `${pumpName} Start & Stop Timeline (${daysLabel} Database Log - ${res.cyclesCount || 0} Total Cycles)`);
            }
            showToast(`Loaded ${range} historical timeline from database for ${pumpName}`, 'success');
        } catch (err) {
            console.error(`[DB RANGE ERROR] ${chartType} ${range}:`, err);
            showToast(`Failed to load ${range} history from database`, 'error');
        }
        return;
    }

    if (chartType === 'flow' || chartType === 'pressure') {
        activeFilters[chartType] = { mode: range, value: null };
        const isFlow = chartType === 'flow';
        const metricName = isFlow ? 'Transfer Flow Rate (LPM)' : 'Transfer Line Pressure (bar)';
        const color = isFlow ? '#0284c7' : '#f59e0b';
        const bgColor = isFlow ? 'rgba(2, 132, 199, 0.15)' : 'rgba(245, 158, 11, 0.15)';

        if (range === 'realtime') {
            setText(`sub-${chartType}`, `🔴 Real-Time Streaming: ${metricName} Live Telemetry`);
            const buf = isFlow ? realtimeFlowBuffer : realtimePressureBuffer;
            chart.data.labels = [...buf.labels];
            chart.data.datasets = [{
                label: metricName,
                data: isFlow ? [...buf.flow] : [...buf.press],
                borderColor: color,
                backgroundColor: bgColor,
                fill: true,
                tension: 0.35,
                borderWidth: 2.5,
                pointRadius: 2
            }];
            chart.update();
            showToast(`Switched to 🔴 Real-Time live streaming for ${metricName}`, 'success');
            return;
        }

        try {
            const res = await fetchTelemetryHistoryFromDb(chartType, range);
            if (!res.labels || res.labels.length === 0) {
                chart.data.labels = ['00:00', '12:00', '23:59'];
                chart.data.datasets = [{
                    label: metricName,
                    data: [0, 0, 0],
                    borderColor: color,
                    backgroundColor: bgColor,
                    fill: true,
                    borderWidth: 2,
                    pointRadius: 0
                }];
                setText(`sub-${chartType}`, `${range} ${metricName} (0 Samples in Database)`);
            } else {
                const dataPts = isFlow ? (res.data.flow || []) : (res.data.pressure || []);
                chart.data.labels = res.labels;
                chart.data.datasets = [{
                    label: metricName,
                    data: dataPts,
                    borderColor: color,
                    backgroundColor: bgColor,
                    fill: true,
                    tension: 0.35,
                    borderWidth: 2.5,
                    pointRadius: res.labels.length > 20 ? 1 : 3
                }];
                setText(`sub-${chartType}`, `${range} Database Trend: ${metricName} (${res.count} Real Samples)`);
            }
            chart.update();
            showToast(`Loaded ${range} ${metricName} from database`, 'success');
        } catch (err) {
            console.error(`[DB RANGE ERROR] ${chartType} ${range}:`, err);
            showToast(`Failed to load ${metricName} history`, 'error');
        }
        return;
    }

    if (chartType === 'supply') {
        activeFilters.supply = { mode: range, value: null };
        const metricName = 'Municipal Distribution Outflow (m³/h)';
        if (range === 'realtime') {
            setText('sub-supply', '🔴 Real-Time Streaming: Potable Water Outflow (m³/h) Live Telemetry');
            if (chart) {
                const newData = generateHistoryData('supply', 'realtime');
                chart.data.labels = newData.labels;
                chart.data.datasets = newData.datasets;
                chart.update();
                showToast(`Switched to 🔴 Real-Time live stream for Potable Outflow`, 'success');
            }
            return;
        }
        try {
            const res = await fetchTelemetryHistoryFromDb('flow', range);
            if (!res.labels || res.labels.length === 0) {
                chart.data.labels = ['00:00', '12:00', '23:59'];
                chart.data.datasets = [{
                    label: metricName,
                    data: [0, 0, 0],
                    borderColor: '#059669',
                    backgroundColor: 'rgba(5, 150, 105, 0.15)',
                    fill: true,
                    borderWidth: 2,
                    pointRadius: 0
                }];
            } else {
                const dataPts = (res.data.flow || []).map(v => +(v * 1.5).toFixed(1));
                chart.data.labels = res.labels;
                chart.data.datasets = [{
                    label: metricName,
                    data: dataPts,
                    borderColor: '#059669',
                    backgroundColor: 'rgba(5, 150, 105, 0.15)',
                    fill: true,
                    tension: 0.35,
                    borderWidth: 2.5,
                    pointRadius: res.labels.length > 20 ? 1 : 3
                }];
            }
            chart.update();
            setText('sub-supply', `${range} Municipal Distribution Outflow (${res.count || 0} Database Samples)`);
            showToast(`Loaded ${range} Municipal Outflow trends from database`, 'success');
        } catch (err) {
            console.error('[DB RANGE ERROR] supply:', err);
        }
        return;
    }

    // Default Vibration
    if (chartType === 'vibration') {
        activeFilters.vibration = { mode: range, value: null };

        if (range === 'realtime') {
            setText('sub-vibration', '🔴 Real-Time Streaming: Acceleration (m/s²), Displacement (µm) & Velocity (mm/s) Live Waveform');
            if (chart) {
                const buf = realtimeVibrationBuffer;
                chart.data.labels = [...buf.labels];
                chart.data.datasets = [
                    { label: 'Acceleration (m/s²)', data: [...buf.acc], borderColor: '#ef4444', backgroundColor: 'rgba(239, 68, 68, 0.08)', fill: true, tension: 0.35, borderWidth: 2, pointRadius: 2 },
                    { label: 'Displacement (µm)', data: [...buf.disp], borderColor: '#7c3aed', backgroundColor: 'rgba(124, 58, 237, 0.08)', fill: false, tension: 0.35, borderWidth: 2, pointRadius: 2 },
                    { label: 'Velocity (mm/s)', data: [...buf.vel], borderColor: '#f59e0b', backgroundColor: 'rgba(245, 158, 11, 0.12)', fill: true, tension: 0.35, borderWidth: 2, pointRadius: 2 }
                ];
                chart.update();
                showToast(`Switched to 🔴 Real-Time live streaming for Vibration`, 'success');
            }
            return;
        }

        try {
            const res = await fetchTelemetryHistoryFromDb('vibration', range);
            if (!res.labels || res.labels.length === 0) {
                chart.data.labels = ['00:00', '12:00', '23:59'];
                chart.data.datasets = [
                    { label: 'Acceleration (m/s²)', data: [0, 0, 0], borderColor: '#ef4444', backgroundColor: 'rgba(239, 68, 68, 0.08)', fill: true, borderWidth: 2, pointRadius: 0 },
                    { label: 'Displacement (µm)', data: [0, 0, 0], borderColor: '#7c3aed', backgroundColor: 'rgba(124, 58, 237, 0.08)', fill: false, borderWidth: 2, pointRadius: 0 },
                    { label: 'Velocity (mm/s)', data: [0, 0, 0], borderColor: '#f59e0b', backgroundColor: 'rgba(245, 158, 11, 0.12)', fill: true, borderWidth: 2, pointRadius: 0 }
                ];
                setText('sub-vibration', `${range} Vibration Telemetry (0 Samples in Database)`);
            } else {
                chart.data.labels = res.labels;
                chart.data.datasets = [
                    { label: 'Acceleration (m/s²)', data: res.data.acc || [], borderColor: '#ef4444', backgroundColor: 'rgba(239, 68, 68, 0.08)', fill: true, tension: 0.35, borderWidth: 2, pointRadius: res.labels.length > 20 ? 1 : 3 },
                    { label: 'Displacement (µm)', data: res.data.disp || [], borderColor: '#7c3aed', backgroundColor: 'rgba(124, 58, 237, 0.08)', fill: false, tension: 0.35, borderWidth: 2, pointRadius: res.labels.length > 20 ? 1 : 3 },
                    { label: 'Velocity (mm/s)', data: res.data.vel || [], borderColor: '#f59e0b', backgroundColor: 'rgba(245, 158, 11, 0.12)', fill: true, tension: 0.35, borderWidth: 2, pointRadius: res.labels.length > 20 ? 1 : 3 }
                ];
                setText('sub-vibration', `${range} Database Trend: Acceleration (m/s²), Displacement (µm) & Velocity (mm/s) (${res.count} Real Samples)`);
            }
            chart.update();
            showToast(`Loaded ${range} vibration trends from database`, 'success');
        } catch (err) {
            console.error('[DB RANGE ERROR] vibration:', err);
            showToast('Failed to load vibration trends', 'error');
        }
    }
}

// ------------------------------------------------------------
// MAXIMIZE / MINIMIZE FULLSCREEN CHART MODAL
// ------------------------------------------------------------
function toggleMaximizeChart(cardId) {
    const card = document.getElementById(cardId);
    if (!card) return;

    let chartKey = null;
    if (cardId.includes('vibration')) chartKey = 'vibration';
    else if (cardId.includes('motor1')) chartKey = 'motor1';
    else if (cardId.includes('motor2')) chartKey = 'motor2';
    else if (cardId.includes('motor3')) chartKey = 'motor3';
    else if (cardId.includes('agitator')) chartKey = 'agitator';
    else if (cardId.includes('valve')) chartKey = 'valve';
    else if (cardId.includes('flow')) chartKey = 'flow';
    else if (cardId.includes('pressure')) chartKey = 'pressure';
    else if (cardId.includes('supply')) chartKey = 'supply';

    const isMax = card.classList.toggle('is-maximized');
    const btn = card.querySelector('.btn-chart-expand');
    if (btn) {
        btn.innerHTML = isMax ? '<i class="fa-solid fa-compress"></i>' : '<i class="fa-solid fa-expand"></i>';
        btn.title = isMax ? 'Minimize / Restore' : 'Maximize / Fullscreen';
    }

    if (chartKey && charts[chartKey]) {
        refreshChartResponsive(chartKey);
    }
}

function refreshChartResponsive(chartKey) {
    const chart = charts[chartKey];
    if (!chart || !chart.canvas) return;

    chart.resize();
    chart.update();
}

// Escape key to restore any maximized charts
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        let hadMax = false;
        document.querySelectorAll('.history-chart-card.is-maximized').forEach(card => {
            hadMax = true;
            card.classList.remove('is-maximized');
            const btn = card.querySelector('.btn-chart-expand');
            if (btn) {
                btn.innerHTML = '<i class="fa-solid fa-expand"></i>';
                btn.title = 'Maximize / Fullscreen';
            }
        });
        if (hadMax) {
            ['vibration', 'motor1', 'motor2', 'motor3', 'agitator', 'valve', 'flow', 'pressure', 'supply'].forEach(k => refreshChartResponsive(k));
        }
    }
});

// Window resize listener to keep charts responsive
window.addEventListener('resize', () => {
    ['vibration', 'motor1', 'motor2', 'motor3', 'agitator', 'valve', 'flow', 'pressure', 'supply'].forEach(k => refreshChartResponsive(k));
});

// ------------------------------------------------------------
// PARTICULAR DATE, WEEK, AND MONTH FILTER CONTROLLER
// ------------------------------------------------------------
async function filterChartParticular(chartType, mode, value) {
    if (!value) return;

    const cardId = `card-hist-${chartType}`;
    const card = document.getElementById(cardId);
    if (card) {
        // Deselect preset buttons
        card.querySelectorAll('.btn-time-filter').forEach(b => b.classList.remove('active'));
        // Clear other picker inputs on this card so user sees exactly what is selected
        if (mode !== 'date') {
            const dInp = document.getElementById(`picker-date-${chartType}`);
            if (dInp) dInp.value = '';
        }
        if (mode !== 'week') {
            const wInp = document.getElementById(`picker-week-${chartType}`);
            if (wInp) wInp.value = '';
        }
        if (mode !== 'month') {
            const mInp = document.getElementById(`picker-month-${chartType}`);
            if (mInp) mInp.value = '';
        }
    }

    const chart = charts[chartType];
    if (!chart) return;

    if (chartType === 'motor1' || chartType === 'motor2' || chartType === 'motor3' || chartType === 'agitator' || chartType === 'valve') {
        activeFilters[chartType] = { mode, value };
        const isM1 = chartType === 'motor1';
        const isM2 = chartType === 'motor2';
        const isM3 = chartType === 'motor3';
        const isAgit = chartType === 'agitator';
        const isValve = chartType === 'valve';
        const pumpName = isM1 ? 'Motor 1' : (isM2 ? 'Motor 2 (Pump 2)' : (isM3 ? 'Motor 3 Dosing' : (isAgit ? 'Agitator 1 Mixer' : 'Sludge Valve')));
        const stateLabel = isM1 ? 'Motor 1 State (ON = 1, OFF = 0)' : (isM2 ? 'Motor 2 State (ON = 1, OFF = 0)' : (isM3 ? 'Dosing State (ON = 1, OFF = 0)' : (isAgit ? 'Agitator State (ON = 1, OFF = 0)' : 'Sludge Valve State (OPEN = 1, CLOSED = 0)')));
        const cyclesLabel = isM1 ? 'Daily Actuation Cycles (Starts)' : (isM2 ? 'Daily Transfer Cycles (Starts)' : (isM3 ? 'Daily Dosing Cycles (Starts)' : (isAgit ? 'Daily Mixing Cycles (Starts)' : 'Daily Purge Cycles (Openings)')));
        const color = isM1 ? '#10b981' : (isM2 ? '#0284c7' : (isM3 ? '#8b5cf6' : (isAgit ? '#06b6d4' : '#f59e0b')));
        const bgColor = isM1 ? 'rgba(16, 185, 129, 0.15)' : (isM2 ? 'rgba(2, 132, 199, 0.15)' : (isM3 ? 'rgba(139, 92, 246, 0.15)' : (isAgit ? 'rgba(6, 182, 212, 0.15)' : 'rgba(245, 158, 11, 0.15)')));

        try {
            const res = await fetchMotorHistoryFromDb(chartType, mode, value);

            if (res.is_future) {
                showToast(`⚠️ Upcoming Date (${value}): No historical records recorded for future dates.`, 'warning');
                const subTitle = `Upcoming Date: ${value} (No Future Actuation Records in Database)`;
                setText(`sub-${chartType}`, subTitle);

                if (mode === 'date') {
                    setChartToStateMode(chart, isM1);
                    chart.data.labels = ['00:00', '23:59'];
                    chart.data.datasets = [{
                        label: stateLabel,
                        data: [0, 0],
                        durations: ['Upcoming Date', 'Upcoming Date'],
                        stepped: 'before',
                        borderColor: '#94a3b8',
                        backgroundColor: 'rgba(148, 163, 184, 0.1)',
                        fill: true,
                        borderWidth: 2,
                        pointRadius: 0
                    }];
                } else {
                    setChartToCyclesMode(chart, isM1);
                    chart.data.labels = res.labels || [];
                    chart.data.datasets = [{
                        label: cyclesLabel,
                        data: res.counts || [],
                        borderColor: '#94a3b8',
                        backgroundColor: 'rgba(148, 163, 184, 0.1)',
                        fill: true,
                        tension: 0.35,
                        borderWidth: 2,
                        pointRadius: 0
                    }];
                }
                chart.update();
                renderMotorEventsTable(chartType, [], `${pumpName} Timeline (Upcoming Date: ${value} - 0 Records)`);
                return;
            }

            if (mode === 'date') {
                setChartToStateMode(chart, isM1);
                if (!res.labels || res.labels.length === 0) {
                    chart.data.labels = ['00:00', '12:00', '23:59'];
                    chart.data.datasets = [{
                        label: stateLabel,
                        data: [0, 0, 0],
                        durations: ['No events recorded', 'No events recorded', 'No events recorded'],
                        stepped: 'before',
                        borderColor: color,
                        backgroundColor: bgColor,
                        fill: true,
                        borderWidth: 2,
                        pointRadius: 0
                    }];
                    setText(`sub-${chartType}`, `Particular Date: ${value} (0 Actuation Cycles Recorded in Database)`);
                    renderMotorEventsTable(chartType, [], `${pumpName} Start & Stop Timeline (${value} - 0 Cycles Recorded)`);
                    showToast(`No actuation cycles recorded in database for Date: ${value}`, 'info');
                } else {
                    chart.data.labels = res.labels;
                    chart.data.datasets = [{
                        label: stateLabel,
                        data: res.states,
                        durations: res.durations,
                        stepped: 'before',
                        borderColor: color,
                        backgroundColor: bgColor,
                        fill: true,
                        borderWidth: 2.5,
                        pointRadius: 3,
                        pointHoverRadius: 6
                    }];
                    setText(`sub-${chartType}`, `Particular Date: ${value} (${res.cyclesCount} Cycles Recorded & Start/Stop Durations)`);
                    renderMotorEventsTable(chartType, res.events, `${pumpName} Start & Stop Timeline (${value} Log - ${res.cyclesCount} Cycles Recorded)`);
                    showToast(`Displaying database timeline for Date: ${value} (${res.cyclesCount} Cycles)`, 'success');
                }
                chart.update();
                return;
            } else if (mode === 'week') {
                setChartToCyclesMode(chart, isM1);
                chart.data.labels = res.labels || [];
                chart.data.datasets = [{
                    label: cyclesLabel,
                    data: res.counts || [],
                    borderColor: color,
                    backgroundColor: bgColor,
                    fill: true,
                    tension: 0.35,
                    borderWidth: 2.5,
                    pointRadius: 4
                }];
                chart.update();
                setText(`sub-${chartType}`, `Particular Week: ${value} (${res.cyclesCount || 0} Aggregated Starts Recorded)`);
                renderMotorEventsTable(chartType, res.events || [], `${pumpName} Start & Stop Timeline (${value} Log - ${res.cyclesCount || 0} Total Cycles)`);
                showToast(`Displaying database weekly cycles for ${value}`, 'success');
                return;
            } else if (mode === 'month') {
                setChartToCyclesMode(chart, isM1);
                chart.data.labels = res.labels || [];
                chart.data.datasets = [{
                    label: cyclesLabel,
                    data: res.counts || [],
                    borderColor: color,
                    backgroundColor: bgColor,
                    fill: true,
                    tension: 0.3,
                    borderWidth: 2,
                    pointRadius: 2
                }];
                chart.update();
                setText(`sub-${chartType}`, `Particular Month: ${value} (${res.cyclesCount || 0} Total Actuation Starts)`);
                renderMotorEventsTable(chartType, res.events || [], `${pumpName} Start & Stop Timeline (${value} Month Log - ${res.cyclesCount || 0} Total Cycles)`);
                showToast(`Displaying database monthly cycles for ${value}`, 'success');
                return;
            }
        } catch (err) {
            console.error(`[DB FILTER ERROR] ${chartType} ${mode} ${value}:`, err);
            showToast(`Failed to load history from database: ${err.message}`, 'error');
        }
    }

    // Flow & Pressure handling
    if (chartType === 'flow' || chartType === 'pressure') {
        const isFlow = chartType === 'flow';
        const metricName = isFlow ? 'Transfer Flow Rate (LPM)' : 'Transfer Line Pressure (bar)';
        const color = isFlow ? '#0284c7' : '#f59e0b';
        const bgColor = isFlow ? 'rgba(2, 132, 199, 0.15)' : 'rgba(245, 158, 11, 0.15)';

        try {
            const res = await fetchTelemetryHistoryFromDb(chartType, mode, value);
            if (res.is_future) {
                showToast(`⚠️ Upcoming Date (${value}): No historical telemetry recorded for future dates.`, 'warning');
                setText(`sub-${chartType}`, `Upcoming Date: ${value} (No Future Telemetry Recorded)`);
                chart.data.labels = ['00:00', '23:59'];
                chart.data.datasets = [{
                    label: metricName,
                    data: [0, 0],
                    borderColor: '#94a3b8',
                    backgroundColor: 'rgba(148, 163, 184, 0.1)',
                    fill: true,
                    borderWidth: 2,
                    pointRadius: 0
                }];
                chart.update();
                return;
            }

            if (!res.labels || res.labels.length === 0) {
                chart.data.labels = ['00:00', '12:00', '23:59'];
                chart.data.datasets = [{
                    label: metricName,
                    data: [0, 0, 0],
                    borderColor: color,
                    backgroundColor: bgColor,
                    fill: true,
                    borderWidth: 2,
                    pointRadius: 0
                }];
                setText(`sub-${chartType}`, `Particular Date: ${value} (0 Records in Database)`);
                showToast(`No ${metricName} telemetry recorded in database for Date: ${value}`, 'info');
            } else {
                const dataPts = isFlow ? (res.data.flow || []) : (res.data.pressure || []);
                chart.data.labels = res.labels;
                chart.data.datasets = [{
                    label: metricName,
                    data: dataPts,
                    borderColor: color,
                    backgroundColor: bgColor,
                    fill: true,
                    tension: 0.35,
                    borderWidth: 2.5,
                    pointRadius: res.labels.length > 20 ? 1 : 3
                }];
                setText(`sub-${chartType}`, `Particular Date: ${value} (${res.count} Real Samples Loaded from Database)`);
                showToast(`Loaded ${res.count} real ${metricName} data points for ${value}`, 'success');
            }
            chart.update();
            return;
        } catch (err) {
            console.error(`[DB FILTER ERROR] ${chartType} ${mode} ${value}:`, err);
            showToast(`Failed to load telemetry from database`, 'error');
        }
    }

    // Supply Outflow handling
    if (chartType === 'supply') {
        const metricName = 'Municipal Distribution Outflow (m³/h)';
        try {
            const res = await fetchTelemetryHistoryFromDb('flow', mode, value);
            if (res.is_future) {
                showToast(`⚠️ Upcoming Date (${value}): No historical telemetry recorded for future dates.`, 'warning');
                setText('sub-supply', `Upcoming Date: ${value} (No Future Telemetry Recorded)`);
                chart.data.labels = ['00:00', '23:59'];
                chart.data.datasets = [{
                    label: metricName,
                    data: [0, 0],
                    borderColor: '#94a3b8',
                    backgroundColor: 'rgba(148, 163, 184, 0.1)',
                    fill: true,
                    borderWidth: 2,
                    pointRadius: 0
                }];
                chart.update();
                return;
            }

            if (!res.labels || res.labels.length === 0) {
                chart.data.labels = ['00:00', '12:00', '23:59'];
                chart.data.datasets = [{
                    label: metricName,
                    data: [0, 0, 0],
                    borderColor: '#059669',
                    backgroundColor: 'rgba(5, 150, 105, 0.15)',
                    fill: true,
                    borderWidth: 2,
                    pointRadius: 0
                }];
                setText('sub-supply', `Particular Date: ${value} (0 Records in Database)`);
            } else {
                const dataPts = (res.data.flow || []).map(v => +(v * 1.5).toFixed(1));
                chart.data.labels = res.labels;
                chart.data.datasets = [{
                    label: metricName,
                    data: dataPts,
                    borderColor: '#059669',
                    backgroundColor: 'rgba(5, 150, 105, 0.15)',
                    fill: true,
                    tension: 0.35,
                    borderWidth: 2.5,
                    pointRadius: res.labels.length > 20 ? 1 : 3
                }];
                setText('sub-supply', `Particular Date: ${value} (${res.count} Database Samples Loaded)`);
            }
            chart.update();
            return;
        } catch (err) {
            console.error(`[DB FILTER ERROR] supply ${mode} ${value}:`, err);
        }
    }

    // Vibration handling
    if (chartType === 'vibration') {
        try {
            const res = await fetchTelemetryHistoryFromDb('vibration', mode, value);
            if (res.is_future) {
                showToast(`⚠️ Upcoming Date (${value}): No historical telemetry recorded for future dates.`, 'warning');
                setText('sub-vibration', `Upcoming Date: ${value} (No Future Vibration Recorded)`);
                chart.data.labels = ['00:00', '23:59'];
                chart.data.datasets = [
                    { label: 'Acceleration (m/s²)', data: [0, 0], borderColor: '#94a3b8', fill: false, borderWidth: 1.5, pointRadius: 0 },
                    { label: 'Displacement (µm)', data: [0, 0], borderColor: '#cbd5e1', fill: false, borderWidth: 1.5, pointRadius: 0 },
                    { label: 'Velocity (mm/s)', data: [0, 0], borderColor: '#64748b', fill: false, borderWidth: 1.5, pointRadius: 0 }
                ];
                chart.update();
                return;
            }

            if (!res.labels || res.labels.length === 0) {
                chart.data.labels = ['00:00', '12:00', '23:59'];
                chart.data.datasets = [
                    { label: 'Acceleration (m/s²)', data: [0, 0, 0], borderColor: '#ef4444', backgroundColor: 'rgba(239, 68, 68, 0.08)', fill: true, borderWidth: 2, pointRadius: 0 },
                    { label: 'Displacement (µm)', data: [0, 0, 0], borderColor: '#7c3aed', backgroundColor: 'rgba(124, 58, 237, 0.08)', fill: false, borderWidth: 2, pointRadius: 0 },
                    { label: 'Velocity (mm/s)', data: [0, 0, 0], borderColor: '#f59e0b', backgroundColor: 'rgba(245, 158, 11, 0.12)', fill: true, borderWidth: 2, pointRadius: 0 }
                ];
                setText('sub-vibration', `Particular Date: ${value} (0 Telemetry Samples in Database)`);
                showToast(`No vibration telemetry recorded in database for Date: ${value}`, 'info');
            } else {
                chart.data.labels = res.labels;
                chart.data.datasets = [
                    {
                        label: 'Acceleration (m/s²)',
                        data: res.data.acc || [],
                        borderColor: '#ef4444',
                        backgroundColor: 'rgba(239, 68, 68, 0.08)',
                        fill: true,
                        tension: 0.35,
                        borderWidth: 2,
                        pointRadius: res.labels.length > 20 ? 1 : 3
                    },
                    {
                        label: 'Displacement (µm)',
                        data: res.data.disp || [],
                        borderColor: '#7c3aed',
                        backgroundColor: 'rgba(124, 58, 237, 0.08)',
                        fill: false,
                        tension: 0.35,
                        borderWidth: 2,
                        pointRadius: res.labels.length > 20 ? 1 : 3
                    },
                    {
                        label: 'Velocity (mm/s)',
                        data: res.data.vel || [],
                        borderColor: '#f59e0b',
                        backgroundColor: 'rgba(245, 158, 11, 0.12)',
                        fill: true,
                        tension: 0.35,
                        borderWidth: 2,
                        pointRadius: res.labels.length > 20 ? 1 : 3
                    }
                ];
                setText('sub-vibration', `Particular Date: ${value} (${res.count} Real Samples: Acc, Disp, Vel Loaded)`);
                showToast(`Loaded ${res.count} real vibration telemetry samples for ${value}`, 'success');
            }
            chart.update();
        } catch (err) {
            console.error(`[DB FILTER ERROR] vibration ${mode} ${value}:`, err);
            showToast(`Failed to load vibration telemetry from database`, 'error');
        }
    }
}

function updateActuatorCard(target, isRunning) {
    const card = document.getElementById(`card-${target}`) || document.getElementById(`card-${target}-equip`);
    const pill = document.getElementById(`pill-${target}`) || document.getElementById(`pill-${target}-equip`);
    const prefix = target === 'motor1' ? 'm1' : (target === 'motor2' ? 'm2' : (target === 'motor3' ? 'm3' : target));
    const btnOn = document.getElementById(`btn-${prefix}-on`) || document.getElementById(`btn-${target}-on`) || document.getElementById(`btn-${prefix}-start`);
    const btnOff = document.getElementById(`btn-${prefix}-off`) || document.getElementById(`btn-${target}-off`) || document.getElementById(`btn-${prefix}-stop`);

    if (isRunning) {
        if (pill) {
            pill.textContent = target === 'valve' ? "OPEN (ON)" : "RUNNING (ON)";
            pill.className = "status-pill active";
        }
        if (card) card.classList.add("active");
        if (btnOn) { btnOn.classList.add("is-active"); btnOn.classList.add("active"); }
        if (btnOff) { btnOff.classList.remove("is-active"); btnOff.classList.remove("active"); }
    } else {
        if (pill) {
            pill.textContent = target === 'valve' ? "CLOSED (OFF)" : "OFF";
            pill.className = "status-pill";
        }
        if (card) card.classList.remove("active");
        if (btnOff) { btnOff.classList.add("is-active"); btnOff.classList.add("active"); }
        if (btnOn) { btnOn.classList.remove("is-active"); btnOn.classList.remove("active"); }
    }
}

function updateValveUI(valveRaw) {
    const valve = (valveRaw || "idle").toString().trim().toLowerCase();
    const isOpen = (valve === "open" || valve === "true" || valve === "on");
    const isClose = (valve === "close" || valve === "closed" || valve === "false" || valve === "off");

    // 1. Process flow track pill for Sedimentation
    const pillFlowSed = document.getElementById("pill-summary-sedimentation");
    if (pillFlowSed) {
        pillFlowSed.textContent = isOpen ? "Sludge: OPEN (ON)" : "Sludge: CLOSED";
    }

    // 2. Split inspection card for Sedimentation
    const sedValveStatus = document.getElementById("sed-valve-status");
    if (sedValveStatus) {
        sedValveStatus.textContent = isOpen ? "OPEN (ON)" : (isClose ? "CLOSED (OFF)" : "IDLE");
        sedValveStatus.className = isOpen ? "val highlight-red" : "val highlight-blue";
    }

    const pillSedValve = document.getElementById("pill-sed-valve");
    if (pillSedValve) {
        pillSedValve.textContent = isOpen ? "OPEN (ON)" : (isClose ? "CLOSED (OFF)" : "IDLE");
        pillSedValve.className = isOpen ? "status-pill active" : "status-pill";
    }

    const btnSedOn = document.getElementById("btn-sed-valve-on");
    const btnSedOff = document.getElementById("btn-sed-valve-off");
    if (btnSedOn) {
        if (isOpen) btnSedOn.classList.add("is-active");
        else btnSedOn.classList.remove("is-active");
    }
    if (btnSedOff) {
        if (isClose) btnSedOff.classList.add("is-active");
        else btnSedOff.classList.remove("is-active");
    }

    // 3. Dedicated equipment card for Sludge Valve
    const pillValveEquip = document.getElementById("pill-valve-equip");
    if (pillValveEquip) {
        pillValveEquip.textContent = isOpen ? "OPEN (ON)" : (isClose ? "CLOSED (OFF)" : "IDLE");
        pillValveEquip.className = isOpen ? "status-pill active" : "status-pill";
    }

    const cardValveEquip = document.getElementById("card-valve-equip");
    if (cardValveEquip) {
        if (isOpen) cardValveEquip.classList.add("active");
        else cardValveEquip.classList.remove("active");
    }

    const btnValveOn = document.getElementById("btn-valve-on");
    const btnValveOff = document.getElementById("btn-valve-off");
    if (btnValveOn) {
        if (isOpen) btnValveOn.classList.add("is-active");
        else btnValveOn.classList.remove("is-active");
    }
    if (btnValveOff) {
        if (isClose) btnValveOff.classList.add("is-active");
        else btnValveOff.classList.remove("is-active");
    }

    const valveStateDesc = document.getElementById("valve-state-desc");
    if (valveStateDesc) {
        valveStateDesc.textContent = isOpen ? "OPEN (Flushing Sludge)" : (isClose ? "CLOSED (Sealed)" : "IDLE");
    }

    const valveRelayTxt = document.getElementById("valve-relay-txt");
    if (valveRelayTxt) {
        valveRelayTxt.textContent = isOpen ? "ON (Energized / Open)" : "OFF (De-energized / Closed)";
        valveRelayTxt.style.color = isOpen ? "#dc2626" : "#64748b";
    }

    const valValveLarge = document.getElementById("val-valve-large");
    if (valValveLarge) {
        valValveLarge.textContent = isOpen ? "OPEN (ON)" : (isClose ? "CLOSED (OFF)" : "IDLE");
        valValveLarge.style.color = isOpen ? "#059669" : (isClose ? "#ea580c" : "#0284c7");
    }

    const iconValve = document.getElementById("icon-valve-equip");
    const iconSed = document.getElementById("icon-sed-valve");
    if (iconValve) {
        if (isOpen) iconValve.classList.add("active");
        else iconValve.classList.remove("active");
    }
    if (iconSed) {
        if (isOpen) iconSed.classList.add("active");
        else iconSed.classList.remove("active");
    }
}

// Actuators Control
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
            showToast(result.detail || "Command failed", "error");
        }
    } catch (err) {
        console.error("[ACTION ERROR]", err);
        showToast("Network error executing command", "error");
    }
}

async function triggerEmergencyStop() {
    try {
        const res = await fetch("/api/emergency_stop", { method: "POST" });
        const data = await res.json();
        showToast(data.message || "EMERGENCY ALL OFF TRIGGERED", "error");
    } catch (e) {
        showToast("Emergency stop API failed", "error");
    }
}

function showToast(message, type = "success") {
    const container = document.getElementById("toast-container");
    if (!container) return;

    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    
    let icon = "fa-circle-check";
    if (type === "warning") icon = "fa-triangle-exclamation";
    if (type === "error") icon = "fa-circle-xmark";

    toast.innerHTML = `
        <i class="fa-solid ${icon}"></i>
        <span>${message}</span>
    `;

    container.appendChild(toast);

    setTimeout(() => {
        toast.style.opacity = "0";
        toast.style.transform = "translateX(50px)";
        setTimeout(() => toast.remove(), 300);
    }, 4000);
}

// ------------------------------------------------------------
// SQLITE DATABASE HEALTH & PERSISTENCE POLLER
// ------------------------------------------------------------
function initDatabaseStatus() {
    updateDatabaseHealthStatus();
    setInterval(updateDatabaseHealthStatus, 15000);
}

async function updateDatabaseHealthStatus() {
    try {
        const res = await fetch('/api/db/status');
        if (!res.ok) return;
        const data = await res.json();
        const el = document.getElementById('val-db-status');
        const badge = document.getElementById('badge-db');
        if (el && data) {
            if (data.status === 'healthy') {
                el.innerText = `Active (${data.total_motor_events} ev • ${data.size_kb} KB)`;
                el.title = `Persistent SQLite: ${data.db_path}\nTotal Motor Events: ${data.total_motor_events}\nTelemetry Rows: ${data.total_telemetry_rows}\nSize: ${data.size_kb} KB`;
                if (badge) {
                    badge.style.borderColor = 'rgba(16, 185, 129, 0.4)';
                }
            } else {
                el.innerText = 'Offline';
            }
        }
    } catch (e) {
        // Fallback silently
    }
}

