import json
import logging

import pandas as pd
from sqlalchemy import text

from db_connection import engine


create_silver_observation_table = text("""
CREATE TABLE IF NOT EXISTS silver_observation (
    energy_plant_code TEXT NOT NULL,
    weather_station_code TEXT NOT NULL,
    observation_time_utc TEXT NOT NULL,
    temperature REAL NOT NULL,
    relative_humidity REAL NOT NULL,
    pressure REAL NOT NULL,
    condition TEXT,
    bronze_ingested_at TEXT NOT NULL,
    processed_at TEXT NOT NULL,
    PRIMARY KEY (energy_plant_code, weather_station_code, observation_time_utc)
)
""")

create_silver_obs_rejects_table = text("""
CREATE TABLE IF NOT EXISTS silver_observation_rejects (
    reject_id INTEGER PRIMARY KEY AUTOINCREMENT,
    energy_plant_code TEXT,
    weather_station_code TEXT,
    observation_time_utc TEXT,
    payload TEXT,
    bronze_ingested_at TEXT,
    silver_row TEXT,
    errors TEXT NOT NULL,
    rejected_at TEXT NOT NULL
)
""")


def _serialize_reject_value(value):
    if value is None:
        return None

    try:
        return pd.Timestamp(value).isoformat()
    except Exception:
        return str(value)


def read_unprocessed_bronze_observations():
    query = text("""
        SELECT
            b.energy_plant_code,
            b.weather_station_code,
            b.observation_time_utc,
            b.payload,
            b.ingested_at
        FROM bronze_observation b
        LEFT JOIN silver_observation s
          ON b.energy_plant_code = s.energy_plant_code
         AND b.weather_station_code = s.weather_station_code
         AND b.observation_time_utc = s.observation_time_utc
        WHERE s.observation_time_utc IS NULL
    """)

    with engine.connect() as conn:
        conn.execute(create_silver_observation_table)
        rows = conn.execute(query).mappings().all()

    return [dict(row) for row in rows]


def _build_silver_observation_row(bronze_row):
    payload = bronze_row["payload"]
    if isinstance(payload, str):
        payload = json.loads(payload)

    return {
        "energy_plant_code": bronze_row["energy_plant_code"],
        "weather_station_code": bronze_row["weather_station_code"],
        "observation_time_utc": bronze_row["observation_time_utc"],
        "temperature": payload.get("airTemperature"),
        "relative_humidity": payload.get("relativeHumidity"),
        "pressure": payload.get("seaLevelPressure"),
        "condition": payload.get("conditionCode"),
        "bronze_ingested_at": bronze_row["ingested_at"],
        "processed_at": pd.Timestamp.now().isoformat(timespec="seconds"),
    }


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_silver_observation_row(silver_row, bronze_row):
    errors = []

    if not silver_row.get("energy_plant_code"):
        errors.append("missing energy_plant_code")

    if not silver_row.get("weather_station_code"):
        errors.append("missing weather_station_code")

    if not silver_row.get("observation_time_utc"):
        errors.append("missing observation_time_utc")
    else:
        observation_time = pd.to_datetime(
            silver_row["observation_time_utc"],
            errors="coerce",
        )
        if pd.isna(observation_time):
            errors.append("observation_time_utc must be parseable as datetime")

    if not silver_row.get("bronze_ingested_at"):
        errors.append("missing bronze_ingested_at")

    if not _is_number(silver_row.get("temperature")):
        errors.append("temperature must be numeric")
    elif silver_row["temperature"] < -50 or silver_row["temperature"] > 60:
        errors.append("temperature outside expected range -50 to 60")

    if not _is_number(silver_row.get("relative_humidity")):
        errors.append("relative_humidity must be numeric")
    elif silver_row["relative_humidity"] < 0 or silver_row["relative_humidity"] > 100:
        errors.append("relative_humidity outside expected range 0 to 100")

    if not _is_number(silver_row.get("pressure")):
        errors.append("pressure must be numeric")
    elif silver_row["pressure"] < 850 or silver_row["pressure"] > 1100:
        errors.append("pressure outside expected range 850 to 1100")

    if silver_row.get("condition") is not None and not isinstance(silver_row["condition"], str):
        errors.append("condition must be string or null")

    try:
        payload = bronze_row["payload"]
        if isinstance(payload, str):
            payload = json.loads(payload)

        payload_observation_time = payload.get("observationTimeUtc")
        if payload_observation_time is None:
            errors.append("payload missing observationTimeUtc")
        else:
            payload_time = pd.to_datetime(payload_observation_time, errors="coerce")
            silver_time = pd.to_datetime(silver_row["observation_time_utc"], errors="coerce")
            if pd.isna(payload_time):
                errors.append("payload observationTimeUtc must be parseable as datetime")
            elif not pd.isna(silver_time) and payload_time != silver_time:
                errors.append("payload observationTimeUtc does not match bronze key")
    except Exception as e:
        errors.append(f"payload could not be validated: {e}")

    return errors


def _serialize_silver_observation_row(row):
    return {
        "energy_plant_code": row["energy_plant_code"],
        "weather_station_code": row["weather_station_code"],
        "observation_time_utc": pd.Timestamp(row["observation_time_utc"]).isoformat(),
        "temperature": row["temperature"],
        "relative_humidity": row["relative_humidity"],
        "pressure": row["pressure"],
        "condition": row["condition"],
        "bronze_ingested_at": pd.Timestamp(row["bronze_ingested_at"]).isoformat(timespec="seconds"),
        "processed_at": pd.Timestamp(row["processed_at"]).isoformat(timespec="seconds"),
    }


def insert_silver_observations(rows):
    if not rows:
        return

    insert_silver_sql = text("""
        INSERT OR IGNORE INTO silver_observation (
            energy_plant_code,
            weather_station_code,
            observation_time_utc,
            temperature,
            relative_humidity,
            pressure,
            condition,
            bronze_ingested_at,
            processed_at
        ) VALUES (
            :energy_plant_code,
            :weather_station_code,
            :observation_time_utc,
            :temperature,
            :relative_humidity,
            :pressure,
            :condition,
            :bronze_ingested_at,
            :processed_at
        )
    """)

    silver_rows = [_serialize_silver_observation_row(row) for row in rows]

    with engine.connect() as conn:
        conn.execute(create_silver_observation_table)
        conn.execute(insert_silver_sql, silver_rows)
        conn.commit()
    return


def _serialize_silver_observation_reject(bronze_row, silver_row, errors):
    payload = bronze_row.get("payload")
    if not isinstance(payload, str):
        payload = json.dumps(payload)

    return {
        "energy_plant_code": bronze_row.get("energy_plant_code"),
        "weather_station_code": bronze_row.get("weather_station_code"),
        "observation_time_utc": _serialize_reject_value(bronze_row.get("observation_time_utc")),
        "payload": payload,
        "bronze_ingested_at": _serialize_reject_value(bronze_row.get("ingested_at")),
        "silver_row": json.dumps(silver_row),
        "errors": json.dumps(errors),
        "rejected_at": pd.Timestamp.now().isoformat(timespec="seconds"),
    }


def insert_silver_observation_rejects(invalid_rows):
    if not invalid_rows:
        return

    insert_reject_sql = text("""
        INSERT INTO silver_observation_rejects (
            energy_plant_code,
            weather_station_code,
            observation_time_utc,
            payload,
            bronze_ingested_at,
            silver_row,
            errors,
            rejected_at
        ) VALUES (
            :energy_plant_code,
            :weather_station_code,
            :observation_time_utc,
            :payload,
            :bronze_ingested_at,
            :silver_row,
            :errors,
            :rejected_at
        )
    """)

    reject_rows = [
        _serialize_silver_observation_reject(bronze_row, silver_row, errors)
        for bronze_row, silver_row, errors in invalid_rows
    ]

    with engine.connect() as conn:
        conn.execute(create_silver_obs_rejects_table)
        conn.execute(insert_reject_sql, reject_rows)
        conn.commit()
    return


def process_bronze_observations_to_silver():
    bronze_rows = read_unprocessed_bronze_observations()
    valid_rows = []
    invalid_rows = []

    logging.info(f"Bronze observation rows to process for silver: {len(bronze_rows)}")

    for bronze_row in bronze_rows:
        try:
            silver_row = _build_silver_observation_row(bronze_row)
            errors = validate_silver_observation_row(silver_row, bronze_row)
        except Exception as e:
            silver_row = {}
            errors = [f"could not build silver observation row: {e}"]

        if errors:
            invalid_rows.append((bronze_row, silver_row, errors))
        else:
            valid_rows.append(silver_row)

    if invalid_rows:
        logging.warning(f"Inserting {len(invalid_rows)} invalid silver observations")
        insert_silver_observation_rejects(invalid_rows)

    if valid_rows:
        logging.info(f"Inserting {len(valid_rows)} silver observations")
        insert_silver_observations(valid_rows)

    logging.info(
        f"Silver observation processing complete. Valid: {len(valid_rows)}, invalid: {len(invalid_rows)}"
    )
    return
