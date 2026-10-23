import os
import sqlite3
import json
from datetime import datetime, timedelta

try:
    import zoneinfo
except ImportError:
    from backports import zoneinfo

# Configurable DB Path (Defaults to /app/data/wtp_history.db in Docker, or local ./data/wtp_history.db)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "data", "wtp_history.db")
DB_PATH = os.getenv("DB_PATH", DEFAULT_DB_PATH)

def get_configured_timezone():
    tz_env = os.getenv("TZ", "Asia/Kolkata")
    try:
        cfg = get_all_plant_configs()
        tz_name = cfg.get("timezone", tz_env)
        return zoneinfo.ZoneInfo(tz_name)
    except Exception:
        try:
            return zoneinfo.ZoneInfo(tz_env)
        except Exception:
            return None

def get_now():
    """Returns datetime with local plant timezone (defaults to Asia/Kolkata or Asia/Dubai)"""
    tz = get_configured_timezone()
    if tz:
        return datetime.now(tz)
    return datetime.now()

def get_db():
    db_dir = os.path.dirname(os.path.abspath(DB_PATH))
    os.makedirs(db_dir, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    # Enable Write-Ahead Logging (WAL) for high concurrency and resilience
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
    except Exception:
        pass
    return conn


def init_db():
    conn = get_db()
    with conn:
        # 1. Motor Actuation Start/Stop Events Table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS motor_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                motor_key TEXT NOT NULL,
                state TEXT NOT NULL,
                state_bool INTEGER NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                date TEXT NOT NULL,
                datetime_str TEXT NOT NULL,
                duration_sec REAL NOT NULL,
                duration_text TEXT NOT NULL,
                source TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_motor_date ON motor_events (motor_key, date);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_motor_key ON motor_events (motor_key);")

        # 2. Continuous Periodic Telemetry Snapshots Table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS telemetry_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                date TEXT NOT NULL,
                time_str TEXT NOT NULL,
                motor_temperature REAL,
                velocity REAL,
                displacement REAL,
                acceleration REAL,
                frequency REAL,
                tank1 REAL,
                tank2 REAL,
                tank3 REAL,
                tank4 REAL,
                pressure_bar REAL,
                ph1 REAL,
                ph2 REAL,
                ph3 REAL,
                turbidity_tank1 REAL,
                turbidity_tank2 REAL,
                turbidity_tank3 REAL,
                flow_rate_lpm REAL,
                total_liters REAL
            );
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_telem_date ON telemetry_history (date);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_telem_timestamp ON telemetry_history (timestamp);")

        # 3. Persistent Plant Configuration & MQTT Topics Table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS plant_config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # 4. Persistent Asset Equipment Images Table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS asset_images (
                asset_id TEXT PRIMARY KEY,
                image_url TEXT NOT NULL,
                is_custom INTEGER DEFAULT 0,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # 5. Persistent Live State Table (for Microservices Inter-Process Sync)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS live_state (
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
    conn.close()
    print(f"[SQLITE INIT] Initialized WTP SQLite database at: {DB_PATH}")
    fix_utc_timestamps_if_needed()

def fix_utc_timestamps_if_needed():
    """Adjusts historical records that were saved in UTC (+5h 30m offset) so that existing records match real local test time"""
    conn = get_db()
    try:
        with conn:
            cur = conn.cursor()
            today_str = get_now().strftime("%Y-%m-%d")
            cur.execute("""
                SELECT COUNT(*) FROM motor_events 
                WHERE date = ? AND start_time < '14:00:00' AND (source IS NULL OR source NOT LIKE '%(LocalTime)%');
            """, (today_str,))
            count = cur.fetchone()[0]
            if count > 0:
                print(f"[SQLITE TIMEZONE SYNC] Adjusting {count} UTC records on {today_str} to local timing (+5h 30m)...")
                conn.execute("""
                    UPDATE motor_events 
                    SET start_time = time(start_time, '+5 hours', '+30 minutes'),
                        end_time = time(end_time, '+5 hours', '+30 minutes'),
                        datetime_str = date || ' ' || time(start_time, '+5 hours', '+30 minutes'),
                        source = COALESCE(source, 'HiveMQ') || ' (LocalTime)'
                    WHERE date = ? AND start_time < '14:00:00' AND (source IS NULL OR source NOT LIKE '%(LocalTime)%');
                """, (today_str,))
    except Exception as e:
        print(f"[SQLITE TIMEZONE SYNC ERROR] {e}")
    finally:
        conn.close()


def log_motor_event(event_dict):
    conn = get_db()
    try:
        with conn:
            conn.execute("""
                INSERT INTO motor_events (
                    motor_key, state, state_bool, start_time, end_time,
                    date, datetime_str, duration_sec, duration_text, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                event_dict.get("motor_key", "motor1"),
                event_dict.get("state", "OFF"),
                1 if event_dict.get("state_bool") else 0,
                event_dict.get("start", ""),
                event_dict.get("end", ""),
                event_dict.get("date", datetime.now().strftime("%Y-%m-%d")),
                event_dict.get("datetime_str", ""),
                event_dict.get("duration_sec", 0.0),
                event_dict.get("duration_text", ""),
                event_dict.get("source", "HiveMQ Controller")
            ))
    except Exception as e:
        print(f"[SQLITE ERROR] Failed to log motor event: {e}")
    finally:
        conn.close()

def seed_motor_events_if_empty(seed_events_m1, seed_events_m2=None, seed_events_m3=None, seed_events_agit=None, seed_events_valve=None):
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM motor_events;")
        count = cur.fetchone()[0]
        if count == 0:
            print("[SQLITE SEED] motor_events table is empty. Inserting initial historical seed events...")
            with conn:
                for ev in (seed_events_m1 or []):
                    conn.execute("""
                        INSERT INTO motor_events (
                            motor_key, state, state_bool, start_time, end_time,
                            date, datetime_str, duration_sec, duration_text, source
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """, (
                        "motor1", ev["state"], 1 if ev["state_bool"] else 0,
                        ev["start"], ev["end"], ev["date"], ev["datetime_str"],
                        ev["duration_sec"], ev["duration_text"], ev["source"]
                    ))
                for ev in (seed_events_m2 or []):
                    conn.execute("""
                        INSERT INTO motor_events (
                            motor_key, state, state_bool, start_time, end_time,
                            date, datetime_str, duration_sec, duration_text, source
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """, (
                        "motor2", ev["state"], 1 if ev["state_bool"] else 0,
                        ev["start"], ev["end"], ev["date"], ev["datetime_str"],
                        ev["duration_sec"], ev["duration_text"], ev["source"]
                    ))
                for ev in (seed_events_m3 or []):
                    conn.execute("""
                        INSERT INTO motor_events (
                            motor_key, state, state_bool, start_time, end_time,
                            date, datetime_str, duration_sec, duration_text, source
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """, (
                        "motor3", ev["state"], 1 if ev["state_bool"] else 0,
                        ev["start"], ev["end"], ev["date"], ev["datetime_str"],
                        ev["duration_sec"], ev["duration_text"], ev["source"]
                    ))
                for ev in (seed_events_agit or []):
                    conn.execute("""
                        INSERT INTO motor_events (
                            motor_key, state, state_bool, start_time, end_time,
                            date, datetime_str, duration_sec, duration_text, source
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """, (
                        "agitator", ev["state"], 1 if ev["state_bool"] else 0,
                        ev["start"], ev["end"], ev["date"], ev["datetime_str"],
                        ev["duration_sec"], ev["duration_text"], ev["source"]
                    ))
                for ev in (seed_events_valve or []):
                    conn.execute("""
                        INSERT INTO motor_events (
                            motor_key, state, state_bool, start_time, end_time,
                            date, datetime_str, duration_sec, duration_text, source
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """, (
                        "valve", ev["state"], 1 if ev["state_bool"] else 0,
                        ev["start"], ev["end"], ev["date"], ev["datetime_str"],
                        ev["duration_sec"], ev["duration_text"], ev["source"]
                    ))
            print("[SQLITE SEED] Seeded motor_events successfully.")
        else:
            # Also ensure motor2, agitator and valve have events if seeded earlier
            cur.execute("SELECT COUNT(*) FROM motor_events WHERE motor_key = 'motor2';")
            m2_count = cur.fetchone()[0]
            if m2_count == 0 and seed_events_m2:
                print("[SQLITE SEED] motor2 is empty. Inserting motor2 seed events...")
                with conn:
                    for ev in seed_events_m2:
                        conn.execute("""
                            INSERT INTO motor_events (
                                motor_key, state, state_bool, start_time, end_time,
                                date, datetime_str, duration_sec, duration_text, source
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                        """, (
                            "motor2", ev["state"], 1 if ev["state_bool"] else 0,
                            ev["start"], ev["end"], ev["date"], ev["datetime_str"],
                            ev["duration_sec"], ev["duration_text"], ev["source"]
                        ))
                print("[SQLITE SEED] Seeded motor2 events successfully.")

            cur.execute("SELECT COUNT(*) FROM motor_events WHERE motor_key = 'agitator';")
            agit_count = cur.fetchone()[0]
            if agit_count == 0 and seed_events_agit:
                print("[SQLITE SEED] agitator is empty. Inserting agitator seed events...")
                with conn:
                    for ev in seed_events_agit:
                        conn.execute("""
                            INSERT INTO motor_events (
                                motor_key, state, state_bool, start_time, end_time,
                                date, datetime_str, duration_sec, duration_text, source
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                        """, (
                            "agitator", ev["state"], 1 if ev["state_bool"] else 0,
                            ev["start"], ev["end"], ev["date"], ev["datetime_str"],
                            ev["duration_sec"], ev["duration_text"], ev["source"]
                        ))
                print("[SQLITE SEED] Seeded agitator events successfully.")

            cur.execute("SELECT COUNT(*) FROM motor_events WHERE motor_key = 'valve';")
            valve_count = cur.fetchone()[0]
            if valve_count == 0 and seed_events_valve:
                print("[SQLITE SEED] valve is empty. Inserting valve seed events...")
                with conn:
                    for ev in seed_events_valve:
                        conn.execute("""
                            INSERT INTO motor_events (
                                motor_key, state, state_bool, start_time, end_time,
                                date, datetime_str, duration_sec, duration_text, source
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                        """, (
                            "valve", ev["state"], 1 if ev["state_bool"] else 0,
                            ev["start"], ev["end"], ev["date"], ev["datetime_str"],
                            ev["duration_sec"], ev["duration_text"], ev["source"]
                        ))
                print("[SQLITE SEED] Seeded valve events successfully.")

    except Exception as e:
        print(f"[SQLITE SEED ERROR] {e}")
    finally:
        conn.close()

def get_recent_motor_events(motor_key: str, limit: int = 100, target_date: str = None):
    conn = get_db()
    try:
        cur = conn.cursor()
        if target_date:
            cur.execute("""
                SELECT id, motor_key, state, state_bool, start_time as start, end_time as end,
                       date, datetime_str, duration_sec, duration_text, source
                FROM motor_events
                WHERE motor_key = ? AND date = ?
                ORDER BY id DESC
                LIMIT ?
            """, (motor_key, target_date, limit))
        else:
            cur.execute("""
                SELECT id, motor_key, state, state_bool, start_time as start, end_time as end,
                       date, datetime_str, duration_sec, duration_text, source
                FROM motor_events
                WHERE motor_key = ?
                ORDER BY id DESC
                LIMIT ?
            """, (motor_key, limit))
        rows = [dict(row) for row in cur.fetchall()]
        for r in rows:
            r["state_bool"] = bool(r["state_bool"])
        return rows
    except Exception as e:
        print(f"[SQLITE ERROR] Failed to fetch motor events for {motor_key}: {e}")
        return []
    finally:
        conn.close()

def is_date_in_future(date_str: str) -> bool:
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d").date()
        return dt > datetime.now().date()
    except Exception:
        return False

def get_motor_events_timeline(motor_key: str, mode: str = "date", value: str = None, limit: int = 100):
    motor_key = motor_key.lower().strip()
    conn = get_db()
    today_str = datetime.now().strftime("%Y-%m-%d")
    today_date = datetime.now().date()

    try:
        cur = conn.cursor()

        # 1. Mode: Specific Date or 1D
        if mode in ("date", "1D"):
            target_date = value if (mode == "date" and value) else today_str
            if is_date_in_future(target_date):
                return {
                    "motor": motor_key,
                    "mode": mode,
                    "target_date": target_date,
                    "is_future": True,
                    "count": 0,
                    "cyclesCount": 0,
                    "labels": [],
                    "states": [],
                    "durations": [],
                    "events": []
                }

            cur.execute("""
                SELECT id, motor_key, state, state_bool, start_time as start, end_time as end,
                       date, datetime_str, duration_sec, duration_text, source
                FROM motor_events
                WHERE motor_key = ? AND date = ?
                ORDER BY id ASC
            """, (motor_key, target_date))
            rows = [dict(r) for r in cur.fetchall()]
            for r in rows:
                r["state_bool"] = bool(r["state_bool"])

            labels = []
            states = []
            durations = []
            on_cycles = 0

            for r in rows:
                is_on = (r["state"] == "ON")
                if is_on:
                    on_cycles += 1
                start_label = r["start"]
                end_label = r["end"]
                dur_text = r["duration_text"]

                # Push start point
                labels.append(start_label)
                states.append(1 if is_on else 0)
                durations.append(f"Started at {start_label} • Ran for {dur_text}" if is_on else f"Switched OFF at {start_label} • Idle for {dur_text}")

                # Push end point
                labels.append(end_label)
                states.append(0 if is_on else 1)
                durations.append(f"Stopped at {end_label} • Duration: {dur_text}")

            table_events = list(reversed(rows))

            return {
                "motor": motor_key,
                "mode": mode,
                "target_date": target_date,
                "is_future": False,
                "count": len(table_events),
                "cyclesCount": on_cycles,
                "labels": labels,
                "states": states,
                "durations": durations,
                "events": table_events
            }

        # 2. Mode: 1W (Last 7 days) or 1M (Last 30 days)
        elif mode in ("1W", "1M"):
            num_days = 7 if mode == "1W" else 30
            start_date = today_date - timedelta(days=num_days - 1)
            start_date_str = start_date.strftime("%Y-%m-%d")

            cur.execute("""
                SELECT date, COUNT(*) as cnt
                FROM motor_events
                WHERE motor_key = ? AND state = 'ON' AND date BETWEEN ? AND ?
                GROUP BY date
            """, (motor_key, start_date_str, today_str))
            counts_map = {row["date"]: row["cnt"] for row in cur.fetchall()}

            labels = []
            counts = []
            day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

            for i in range(num_days):
                d = start_date + timedelta(days=i)
                d_str = d.strftime("%Y-%m-%d")
                day_num = d.strftime("%d/%m")
                lbl = f"{day_names[d.weekday()]} {day_num}" if num_days <= 7 else d.strftime("%d %b")
                labels.append(lbl)
                counts.append(counts_map.get(d_str, 0))

            cur.execute("""
                SELECT id, motor_key, state, state_bool, start_time as start, end_time as end,
                       date, datetime_str, duration_sec, duration_text, source
                FROM motor_events
                WHERE motor_key = ? AND date BETWEEN ? AND ?
                ORDER BY id DESC
                LIMIT 100
            """, (motor_key, start_date_str, today_str))
            events = [dict(r) for r in cur.fetchall()]
            for r in events:
                r["state_bool"] = bool(r["state_bool"])

            return {
                "motor": motor_key,
                "mode": mode,
                "range_days": num_days,
                "is_future": False,
                "count": len(events),
                "cyclesCount": sum(counts),
                "labels": labels,
                "counts": counts,
                "events": events
            }

        # 3. Mode: Particular Week (e.g. "2026-W43")
        elif mode == "week":
            week_str = value or datetime.now().strftime("%Y-W%W")
            parts = week_str.split("-W")
            year = int(parts[0])
            week_num = int(parts[1])

            first_day_of_year = datetime(year, 1, 4).date()
            start_monday = first_day_of_year + timedelta(days=(week_num - 1) * 7 - first_day_of_year.weekday())
            end_sunday = start_monday + timedelta(days=6)

            day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
            labels = [f"{day_names[i]} {(start_monday + timedelta(days=i)).strftime('%d/%m')}" for i in range(7)]

            if start_monday > today_date:
                return {
                    "motor": motor_key,
                    "mode": "week",
                    "week_str": week_str,
                    "is_future": True,
                    "count": 0,
                    "cyclesCount": 0,
                    "labels": labels,
                    "counts": [0] * 7,
                    "events": []
                }

            cur.execute("""
                SELECT date, COUNT(*) as cnt
                FROM motor_events
                WHERE motor_key = ? AND state = 'ON' AND date BETWEEN ? AND ?
                GROUP BY date
            """, (motor_key, start_monday.strftime("%Y-%m-%d"), end_sunday.strftime("%Y-%m-%d")))
            counts_map = {row["date"]: row["cnt"] for row in cur.fetchall()}

            counts = []
            for i in range(7):
                d = start_monday + timedelta(days=i)
                d_str = d.strftime("%Y-%m-%d")
                if d > today_date:
                    counts.append(0)
                else:
                    counts.append(counts_map.get(d_str, 0))

            cur.execute("""
                SELECT id, motor_key, state, state_bool, start_time as start, end_time as end,
                       date, datetime_str, duration_sec, duration_text, source
                FROM motor_events
                WHERE motor_key = ? AND date BETWEEN ? AND ?
                ORDER BY id DESC
                LIMIT 100
            """, (motor_key, start_monday.strftime("%Y-%m-%d"), end_sunday.strftime("%Y-%m-%d")))
            events = [dict(r) for r in cur.fetchall()]
            for r in events:
                r["state_bool"] = bool(r["state_bool"])

            return {
                "motor": motor_key,
                "mode": "week",
                "week_str": week_str,
                "is_future": False,
                "count": len(events),
                "cyclesCount": sum(counts),
                "labels": labels,
                "counts": counts,
                "events": events
            }

        # 4. Mode: Particular Month (e.g. "2026-10")
        elif mode == "month":
            month_str = value or datetime.now().strftime("%Y-%m")
            y_str, m_str = month_str.split("-")
            year = int(y_str)
            month = int(m_str)

            import calendar
            _, days_in_month = calendar.monthrange(year, month)
            start_month_date = datetime(year, month, 1).date()
            end_month_date = datetime(year, month, days_in_month).date()

            month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
            m_name = month_names[month - 1]
            labels = [f"{d:02d} {m_name}" for d in range(1, days_in_month + 1)]

            if start_month_date > today_date:
                return {
                    "motor": motor_key,
                    "mode": "month",
                    "month_str": month_str,
                    "is_future": True,
                    "count": 0,
                    "cyclesCount": 0,
                    "labels": labels,
                    "counts": [0] * days_in_month,
                    "events": []
                }

            cur.execute("""
                SELECT date, COUNT(*) as cnt
                FROM motor_events
                WHERE motor_key = ? AND state = 'ON' AND date BETWEEN ? AND ?
                GROUP BY date
            """, (motor_key, start_month_date.strftime("%Y-%m-%d"), end_month_date.strftime("%Y-%m-%d")))
            counts_map = {row["date"]: row["cnt"] for row in cur.fetchall()}

            counts = []
            for d_num in range(1, days_in_month + 1):
                d = datetime(year, month, d_num).date()
                d_str = d.strftime("%Y-%m-%d")
                if d > today_date:
                    counts.append(0)
                else:
                    counts.append(counts_map.get(d_str, 0))

            cur.execute("""
                SELECT id, motor_key, state, state_bool, start_time as start, end_time as end,
                       date, datetime_str, duration_sec, duration_text, source
                FROM motor_events
                WHERE motor_key = ? AND date BETWEEN ? AND ?
                ORDER BY id DESC
                LIMIT 100
            """, (motor_key, start_month_date.strftime("%Y-%m-%d"), end_month_date.strftime("%Y-%m-%d")))
            events = [dict(r) for r in cur.fetchall()]
            for r in events:
                r["state_bool"] = bool(r["state_bool"])

            return {
                "motor": motor_key,
                "mode": "month",
                "month_str": month_str,
                "is_future": False,
                "count": len(events),
                "cyclesCount": sum(counts),
                "labels": labels,
                "counts": counts,
                "events": events
            }

    except Exception as e:
        print(f"[SQLITE MOTOR TIMELINE ERROR] {e}")
        return {"motor": motor_key, "error": str(e), "events": [], "labels": [], "states": [], "durations": []}
    finally:
        conn.close()

def get_telemetry_history_query(sensor_type: str = "vibration", mode: str = "date", value: str = None):
    conn = get_db()
    today_str = datetime.now().strftime("%Y-%m-%d")
    today_date = datetime.now().date()

    try:
        cur = conn.cursor()

        # 1. Specific Date or 1D
        if mode in ("date", "1D"):
            target_date = value if (mode == "date" and value) else today_str
            if is_date_in_future(target_date):
                return {
                    "sensor": sensor_type,
                    "mode": mode,
                    "target_date": target_date,
                    "is_future": True,
                    "count": 0,
                    "labels": [],
                    "data": {}
                }

            cur.execute("""
                SELECT time_str, motor_temperature, velocity, displacement, acceleration,
                       flow_rate_lpm, pressure_bar, turbidity_tank1, turbidity_tank3, ph1, ph3
                FROM telemetry_history
                WHERE date = ?
                ORDER BY id ASC
            """, (target_date,))
            rows = [dict(r) for r in cur.fetchall()]

            if not rows:
                return {
                    "sensor": sensor_type,
                    "mode": mode,
                    "target_date": target_date,
                    "is_future": False,
                    "count": 0,
                    "labels": [],
                    "data": {}
                }

            step = max(1, len(rows) // 120)
            sampled = rows[::step]
            labels = [r["time_str"] for r in sampled]

            return {
                "sensor": sensor_type,
                "mode": mode,
                "target_date": target_date,
                "is_future": False,
                "count": len(sampled),
                "labels": labels,
                "data": {
                    "acc": [round(float(r["acceleration"] or 0.0), 3) for r in sampled],
                    "disp": [round(float(r["displacement"] or 0.0), 2) for r in sampled],
                    "vel": [round(float(r["velocity"] or 0.0), 3) for r in sampled],
                    "temp": [round(float(r["motor_temperature"] or 0.0), 1) for r in sampled],
                    "flow": [round(float(r["flow_rate_lpm"] or 0.0), 2) for r in sampled],
                    "pressure": [round(float(r["pressure_bar"] or 0.0), 3) for r in sampled],
                    "turbidity1": [round(float(r["turbidity_tank1"] or 0.0), 1) for r in sampled],
                    "ph1": [round(float(r["ph1"] or 0.0), 2) for r in sampled],
                }
            }

        # 2. Aggregated 1W or 1M
        elif mode in ("1W", "1M"):
            num_days = 7 if mode == "1W" else 30
            start_date = today_date - timedelta(days=num_days - 1)
            start_date_str = start_date.strftime("%Y-%m-%d")

            cur.execute("""
                SELECT date,
                       AVG(velocity) as avg_vel,
                       AVG(displacement) as avg_disp,
                       AVG(acceleration) as avg_acc,
                       AVG(motor_temperature) as avg_temp,
                       AVG(flow_rate_lpm) as avg_flow,
                       AVG(pressure_bar) as avg_press
                FROM telemetry_history
                WHERE date BETWEEN ? AND ?
                GROUP BY date
                ORDER BY date ASC
            """, (start_date_str, today_str))
            day_map = {row["date"]: dict(row) for row in cur.fetchall()}

            labels = []
            acc_list, disp_list, vel_list, temp_list, flow_list, press_list = [], [], [], [], [], []
            day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

            for i in range(num_days):
                d = start_date + timedelta(days=i)
                d_str = d.strftime("%Y-%m-%d")
                lbl = f"{day_names[d.weekday()]} {d.strftime('%d/%m')}" if num_days <= 7 else d.strftime("%d %b")
                labels.append(lbl)

                row = day_map.get(d_str)
                if row:
                    acc_list.append(round(float(row["avg_acc"] or 0.0), 3))
                    disp_list.append(round(float(row["avg_disp"] or 0.0), 2))
                    vel_list.append(round(float(row["avg_vel"] or 0.0), 3))
                    temp_list.append(round(float(row["avg_temp"] or 0.0), 1))
                    flow_list.append(round(float(row["avg_flow"] or 0.0), 2))
                    press_list.append(round(float(row["avg_press"] or 0.0), 3))
                else:
                    acc_list.append(0.0)
                    disp_list.append(0.0)
                    vel_list.append(0.0)
                    temp_list.append(0.0)
                    flow_list.append(0.0)
                    press_list.append(0.0)

            return {
                "sensor": sensor_type,
                "mode": mode,
                "is_future": False,
                "labels": labels,
                "data": {
                    "acc": acc_list,
                    "disp": disp_list,
                    "vel": vel_list,
                    "temp": temp_list,
                    "flow": flow_list,
                    "pressure": press_list
                }
            }

        # 3. Particular Week or Month for Sensors
        elif mode in ("week", "month"):
            if mode == "week":
                parts = (value or "").split("-W")
                year = int(parts[0]) if len(parts) == 2 else today_date.year
                week_num = int(parts[1]) if len(parts) == 2 else 43
                first_day_of_year = datetime(year, 1, 4).date()
                start_d = first_day_of_year + timedelta(days=(week_num - 1) * 7 - first_day_of_year.weekday())
                num_days = 7
            else:
                parts = (value or "").split("-")
                year = int(parts[0]) if len(parts) == 2 else today_date.year
                month = int(parts[1]) if len(parts) == 2 else today_date.month
                import calendar
                _, num_days = calendar.monthrange(year, month)
                start_d = datetime(year, month, 1).date()

            end_d = start_d + timedelta(days=num_days - 1)
            day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
            labels = []
            for i in range(num_days):
                d = start_d + timedelta(days=i)
                labels.append(f"{day_names[d.weekday()]} {d.strftime('%d/%m')}" if num_days == 7 else f"{i+1:02d}")

            if start_d > today_date:
                return {
                    "sensor": sensor_type,
                    "mode": mode,
                    "is_future": True,
                    "labels": labels,
                    "data": { "acc": [0]*num_days, "disp": [0]*num_days, "vel": [0]*num_days, "flow": [0]*num_days, "pressure": [0]*num_days }
                }

            cur.execute("""
                SELECT date,
                       AVG(velocity) as avg_vel,
                       AVG(displacement) as avg_disp,
                       AVG(acceleration) as avg_acc,
                       AVG(motor_temperature) as avg_temp,
                       AVG(flow_rate_lpm) as avg_flow,
                       AVG(pressure_bar) as avg_press
                FROM telemetry_history
                WHERE date BETWEEN ? AND ?
                GROUP BY date
                ORDER BY date ASC
            """, (start_d.strftime("%Y-%m-%d"), end_d.strftime("%Y-%m-%d")))
            day_map = {row["date"]: dict(row) for row in cur.fetchall()}

            acc_list, disp_list, vel_list, flow_list, press_list = [], [], [], [], []
            for i in range(num_days):
                d = start_d + timedelta(days=i)
                d_str = d.strftime("%Y-%m-%d")
                if d > today_date or d_str not in day_map:
                    acc_list.append(0.0)
                    disp_list.append(0.0)
                    vel_list.append(0.0)
                    flow_list.append(0.0)
                    press_list.append(0.0)
                else:
                    row = day_map[d_str]
                    acc_list.append(round(float(row["avg_acc"] or 0.0), 3))
                    disp_list.append(round(float(row["avg_disp"] or 0.0), 2))
                    vel_list.append(round(float(row["avg_vel"] or 0.0), 3))
                    flow_list.append(round(float(row["avg_flow"] or 0.0), 2))
                    press_list.append(round(float(row["avg_press"] or 0.0), 3))

            return {
                "sensor": sensor_type,
                "mode": mode,
                "is_future": False,
                "labels": labels,
                "data": {
                    "acc": acc_list,
                    "disp": disp_list,
                    "vel": vel_list,
                    "flow": flow_list,
                    "pressure": press_list
                }
            }

    except Exception as e:
        print(f"[SQLITE TELEMETRY HISTORY ERROR] {e}")
        return {"sensor": sensor_type, "error": str(e), "labels": [], "data": {}}
    finally:
        conn.close()

def log_telemetry_snapshot(telemetry: dict, agitator: dict = None):
    conn = get_db()
    now = datetime.now()
    try:
        with conn:
            conn.execute("""
                INSERT INTO telemetry_history (
                    date, time_str, motor_temperature, velocity, displacement,
                    acceleration, frequency, tank1, tank2, tank3, tank4,
                    pressure_bar, ph1, ph2, ph3, turbidity_tank1, turbidity_tank2,
                    turbidity_tank3, flow_rate_lpm, total_liters
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                now.strftime("%Y-%m-%d"),
                now.strftime("%H:%M:%S"),
                float(telemetry.get("motor_temperature", 0.0) or 0.0),
                float(telemetry.get("velocity", 0.0) or 0.0),
                float(telemetry.get("displacement", 0.0) or 0.0),
                float(telemetry.get("acceleration", 0.0) or 0.0),
                float(telemetry.get("frequency", 0.0) or 0.0),
                float(telemetry.get("tank1", 0.0) or 0.0),
                float(telemetry.get("tank2", 0.0) or 0.0),
                float(telemetry.get("tank3", 0.0) or 0.0),
                float(telemetry.get("tank4", 0.0) or 0.0),
                float(telemetry.get("pressure_bar", 0.0) or 0.0),
                float(telemetry.get("ph1", 0.0) or 0.0),
                float(telemetry.get("ph2", 0.0) or 0.0),
                float(telemetry.get("ph3", 0.0) or 0.0),
                float(telemetry.get("turbidity_tank1", 0.0) or 0.0),
                float(telemetry.get("turbidity_tank2", 0.0) or 0.0),
                float(telemetry.get("turbidity_tank3", 0.0) or 0.0),
                float(agitator.get("flow_rate_lpm", 0.0) or 0.0) if agitator else 0.0,
                float(agitator.get("total_liters", 0.0) or 0.0) if agitator else 0.0
            ))
    except Exception as e:
        print(f"[SQLITE ERROR] Failed to log telemetry snapshot: {e}")
    finally:
        conn.close()

def get_recent_telemetry_history(limit: int = 100, target_date: str = None):
    conn = get_db()
    try:
        cur = conn.cursor()
        if target_date:
            cur.execute("""
                SELECT * FROM telemetry_history
                WHERE date = ?
                ORDER BY id ASC
                LIMIT ?
            """, (target_date, limit))
        else:
            cur.execute("""
                SELECT * FROM telemetry_history
                ORDER BY id DESC
                LIMIT ?
            """, (limit,))
        rows = [dict(row) for row in cur.fetchall()]
        return rows
    except Exception as e:
        print(f"[SQLITE ERROR] Failed to fetch telemetry history: {e}")
        return []
    finally:
        conn.close()

def get_db_stats():
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM motor_events")
        motor_count = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM telemetry_history")
        telemetry_count = cur.fetchone()[0]
        size_bytes = os.path.getsize(DB_PATH) if os.path.exists(DB_PATH) else 0
        return {
            "status": "healthy",
            "db_path": DB_PATH,
            "exists": os.path.exists(DB_PATH),
            "size_kb": round(size_bytes / 1024, 2),
            "size_mb": round(size_bytes / (1024 * 1024), 3),
            "total_motor_events": motor_count,
            "total_telemetry_rows": telemetry_count,
            "wal_enabled": True
        }
    except Exception as e:
        return {"status": "error", "error": str(e), "db_path": DB_PATH}
    finally:
        conn.close()

# ------------------------------------------------------------
# PLANT CONFIGURATION & TOPICS PERSISTENCE
# ------------------------------------------------------------
DEFAULT_CONFIGS = {
    "plant_name": "Dubai WTP SCADA Plant #1",
    "plant_location": "Dubai, UAE",
    "station_id": "WTP-STATION-01",
    "topic_sensors": "dts/wtp_uae/sensors",
    "topic_wtp_status": "dts/wtp-uae/wtp_controller/status",
    "topic_agitator_status": "dts/wtp-uae/agitator_1/status",
    "topic_wtp_action": "dts/wtp-uae/wtp_controller/action",
    "topic_agitator_action": "dts/wtp-uae/agitator_1/action",
    "mqtt_broker": "5c0b21424f334243b66237dfd2f9b565.s1.eu.hivemq.cloud",
    "mqtt_port": "8883",
    "mqtt_user": "admin",
    "mqtt_pass": "Admin@321"
}

def get_all_plant_configs():
    conn = get_db()
    result = dict(DEFAULT_CONFIGS)
    try:
        cur = conn.cursor()
        cur.execute("SELECT key, value FROM plant_config")
        for row in cur.fetchall():
            result[row["key"]] = row["value"]
    except Exception as e:
        print(f"[SQLITE ERROR] Failed to fetch plant configs: {e}")
    finally:
        conn.close()
    return result

def save_plant_configs(config_dict: dict):
    conn = get_db()
    try:
        with conn:
            for k, v in config_dict.items():
                if v is not None:
                    conn.execute("""
                        INSERT INTO plant_config (key, value, updated_at)
                        VALUES (?, ?, CURRENT_TIMESTAMP)
                        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP;
                    """, (k, str(v)))
        return True
    except Exception as e:
        print(f"[SQLITE ERROR] Failed to save plant configs: {e}")
        return False
    finally:
        conn.close()

def get_db_asset_images():
    conn = get_db()
    results = {}
    try:
        cur = conn.cursor()
        cur.execute("SELECT asset_id, image_url, is_custom FROM asset_images")
        for row in cur.fetchall():
            results[row["asset_id"]] = {
                "url": row["image_url"],
                "is_custom": bool(row["is_custom"])
            }
    except Exception as e:
        print(f"[SQLITE ERROR] Failed to fetch asset images from db: {e}")
    finally:
        conn.close()
    return results

def save_db_asset_image(asset_id: str, image_url: str, is_custom: bool = True):
    conn = get_db()
    try:
        with conn:
            conn.execute("""
                INSERT INTO asset_images (asset_id, image_url, is_custom, updated_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(asset_id) DO UPDATE SET 
                    image_url = excluded.image_url, 
                    is_custom = excluded.is_custom, 
                    updated_at = CURRENT_TIMESTAMP;
            """, (asset_id, image_url, 1 if is_custom else 0))
        return True
    except Exception as e:
        print(f"[SQLITE ERROR] Failed to save asset image to db: {e}")
        return False
    finally:
        conn.close()

def delete_db_asset_image(asset_id: str):
    conn = get_db()
    try:
        with conn:
            conn.execute("DELETE FROM asset_images WHERE asset_id = ?", (asset_id,))
        return True
    except Exception as e:
        print(f"[SQLITE ERROR] Failed to delete asset image from db: {e}")
        return False
    finally:
        conn.close()

def save_live_state(key: str, data: dict):
    """Save or update real-time microservices state payload (telemetry, controller, agitator, health)"""
    conn = get_db()
    try:
        with conn:
            conn.execute("""
                INSERT INTO live_state (key, value_json, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(key) DO UPDATE SET
                    value_json = excluded.value_json,
                    updated_at = CURRENT_TIMESTAMP;
            """, (key, json.dumps(data)))
        return True
    except Exception as e:
        print(f"[SQLITE ERROR] Failed to save live state for {key}: {e}")
        return False
    finally:
        conn.close()

def get_live_state(key: str, default=None):
    """Retrieve real-time microservices state payload"""
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("SELECT value_json FROM live_state WHERE key = ?", (key,))
        row = cur.fetchone()
        if row and row[0]:
            return json.loads(row[0])
        return default
    except Exception as e:
        print(f"[SQLITE ERROR] Failed to read live state for {key}: {e}")
        return default
    finally:
        conn.close()

def get_all_live_states():
    """Retrieve all synchronized live states across microservices"""
    conn = get_db()
    states = {}
    try:
        cur = conn.cursor()
        cur.execute("SELECT key, value_json FROM live_state;")
        for row in cur.fetchall():
            try:
                states[row[0]] = json.loads(row[1])
            except Exception:
                pass
        return states
    except Exception as e:
        print(f"[SQLITE ERROR] Failed to get all live states: {e}")
        return {}
    finally:
        conn.close()


