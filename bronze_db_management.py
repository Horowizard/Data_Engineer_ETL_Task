import json

import pandas as pd
from sqlalchemy import text

from db_connection import engine


create_raw_observation_table_sql = text("""
CREATE TABLE IF NOT EXISTS bronze_observation (
    energy_plant_code TEXT NOT NULL,
    weather_station_code TEXT NOT NULL,
    observation_time_utc TEXT NOT NULL,
    payload TEXT NOT NULL,
    ingested_at TEXT NOT NULL,
    PRIMARY KEY (energy_plant_code, weather_station_code, observation_time_utc)
)
""")

create_bronze_obs_rejects_table = text("""
CREATE TABLE IF NOT EXISTS bronze_observation_rejects (
    reject_id INTEGER PRIMARY KEY AUTOINCREMENT,
    energy_plant_code TEXT,
    weather_station_code TEXT,
    observation_time_utc TEXT,
    payload TEXT,
    ingested_at TEXT,
    errors TEXT NOT NULL,
    rejected_at TEXT NOT NULL
)
""")


def _serialize_bronze_observation_row(row):
    payload = row["payload"]
    if not isinstance(payload, str):
        payload = json.dumps(payload)

    observation_time_utc = pd.Timestamp(row["observation_time_utc"]).isoformat()
    ingested_at = pd.Timestamp(row["ingested_at"]).isoformat(timespec="seconds")

    return {
        "energy_plant_code": row["energy_plant_code"],
        "weather_station_code": row["weather_station_code"],
        "observation_time_utc": observation_time_utc,
        "payload": payload,
        "ingested_at": ingested_at,
    }


def insert_raw_obs(rows):
    if not rows:
        return

    insert_sql = text("""
        INSERT OR IGNORE INTO bronze_observation (
            energy_plant_code,
            weather_station_code,
            observation_time_utc,
            payload,
            ingested_at
        ) VALUES (
            :energy_plant_code,
            :weather_station_code,
            :observation_time_utc,
            :payload,
            :ingested_at
        )
        """)

    db_rows = [_serialize_bronze_observation_row(row) for row in rows]

    with engine.connect() as conn:
        conn.execute(create_raw_observation_table_sql)
        conn.execute(insert_sql, db_rows)
        conn.commit()
    return


def _serialize_reject_value(value):
    if value is None:
        return None

    try:
        return pd.Timestamp(value).isoformat()
    except Exception:
        return str(value)


def _serialize_bronze_observation_reject(row, errors):
    payload = row.get("payload")
    if not isinstance(payload, str):
        payload = json.dumps(payload)

    return {
        "energy_plant_code": row.get("energy_plant_code"),
        "weather_station_code": row.get("weather_station_code"),
        "observation_time_utc": _serialize_reject_value(row.get("observation_time_utc")),
        "payload": payload,
        "ingested_at": _serialize_reject_value(row.get("ingested_at")),
        "errors": json.dumps(errors),
        "rejected_at": pd.Timestamp.now().isoformat(timespec="seconds"),
    }


def insert_bronze_observation_rejects(invalid_rows):
    if not invalid_rows:
        return

    insert_reject_sql = text("""
        INSERT INTO bronze_observation_rejects (
            energy_plant_code,
            weather_station_code,
            observation_time_utc,
            payload,
            ingested_at,
            errors,
            rejected_at
        ) VALUES (
            :energy_plant_code,
            :weather_station_code,
            :observation_time_utc,
            :payload,
            :ingested_at,
            :errors,
            :rejected_at
        )
    """)

    reject_rows = [
        _serialize_bronze_observation_reject(row, errors)
        for row, errors in invalid_rows
    ]

    with engine.connect() as conn:
        conn.execute(create_bronze_obs_rejects_table)
        conn.execute(insert_reject_sql, reject_rows)
        conn.commit()
    return


def validate_bronze_observation_row(row):
    errors = []

    if not row.get("energy_plant_code"):
        errors.append("missing energy_plant_code")
    elif not isinstance(row["energy_plant_code"], str):
        errors.append("energy_plant_code must be a string")

    if not row.get("weather_station_code"):
        errors.append("missing weather_station_code")
    elif not isinstance(row["weather_station_code"], str):
        errors.append("weather_station_code must be a string")

    if not row.get("observation_time_utc"):
        errors.append("missing observation_time_utc")
    else:
        observation_time = pd.to_datetime(
            row["observation_time_utc"],
            errors="coerce",
        )
        if pd.isna(observation_time):
            errors.append("observation_time_utc must be parseable as datetime")

    if row.get("payload") is None:
        errors.append("missing payload")
    elif not isinstance(row["payload"], (dict, str)):
        errors.append("payload must be a dict or JSON string")
    elif isinstance(row["payload"], str):
        try:
            json.loads(row["payload"])
        except json.JSONDecodeError:
            errors.append("payload string must be valid JSON")

    if not row.get("ingested_at"):
        errors.append("missing ingested_at")
    else:
        ingested_at = pd.to_datetime(row["ingested_at"], errors="coerce")
        if pd.isna(ingested_at):
            errors.append("ingested_at must be parseable as datetime")

    return errors


ALLOWED_TABLES = {
    "bronze_observation": "bronze_observation",
    "silver_observation": "silver_observation",
    "bronze_forecast": "bronze_forecast",
}


def get_latest_observation_time(db_table, energy_plant_code):
    table_name = ALLOWED_TABLES.get(db_table)

    if table_name is None:
        raise ValueError(f"Unknown table: {db_table}")

    query = text(f"""
        SELECT MAX(observation_time_utc) AS latest_time
        FROM {table_name}
        WHERE energy_plant_code = :energy_plant_code
    """)

    with engine.connect() as conn:
        latest_time = conn.execute(
            query,
            {"energy_plant_code": energy_plant_code},
        ).scalar()

    if latest_time is None:
        return None

    return pd.to_datetime(latest_time)


def plant_is_in_table(db_table, energy_plant_code):
    table_name = ALLOWED_TABLES.get(db_table)

    if table_name is None:
        raise ValueError(f"Unknown table: {db_table}")

    query = text(f"""
        SELECT EXISTS (
            SELECT 1
            FROM {table_name}
            WHERE energy_plant_code = :energy_plant_code
        )
    """)

    with engine.connect() as conn:
        exists = conn.execute(
            query,
            {"energy_plant_code": energy_plant_code},
        ).scalar()

    return bool(exists)
