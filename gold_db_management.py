import logging

import pandas as pd
from sqlalchemy import text

from analysis import air_density
from db_connection import engine


create_gold_latest_observation_score_table = text("""
CREATE TABLE IF NOT EXISTS gold_latest_observation_score (
    energy_plant_code TEXT NOT NULL,
    weather_station_code TEXT NOT NULL,
    observation_time_utc TEXT NOT NULL,
    temperature REAL NOT NULL,
    relative_humidity REAL NOT NULL,
    pressure REAL NOT NULL,
    condition TEXT,
    air_density REAL NOT NULL,
    refreshed_at TEXT NOT NULL,
    PRIMARY KEY (energy_plant_code)
)
""")


def read_latest_silver_observations():
    query = text("""
        SELECT
            s.energy_plant_code,
            s.weather_station_code,
            s.observation_time_utc,
            s.temperature,
            s.relative_humidity,
            s.pressure,
            s.condition
        FROM silver_observation s
        JOIN (
            SELECT
                energy_plant_code,
                MAX(observation_time_utc) AS latest_time
            FROM silver_observation
            GROUP BY energy_plant_code
        ) latest
          ON s.energy_plant_code = latest.energy_plant_code
         AND s.observation_time_utc = latest.latest_time
    """)

    with engine.connect() as conn:
        conn.execute(create_gold_latest_observation_score_table)
        rows = conn.execute(query).mappings().all()

    return [dict(row) for row in rows]


def _build_gold_latest_observation_rows(silver_rows):
    if not silver_rows:
        return []

    df = pd.DataFrame(silver_rows)
    df["air_density"] = air_density(
        df,
        df["relative_humidity"] / 100,
    )
    df["refreshed_at"] = pd.Timestamp.now().isoformat(timespec="seconds")

    return df.to_dict(orient="records")


def _serialize_gold_latest_observation_score_row(row):
    return {
        "energy_plant_code": row["energy_plant_code"],
        "weather_station_code": row["weather_station_code"],
        "observation_time_utc": pd.Timestamp(row["observation_time_utc"]).isoformat(),
        "temperature": row["temperature"],
        "relative_humidity": row["relative_humidity"],
        "pressure": row["pressure"],
        "condition": row["condition"],
        "air_density": row["air_density"],
        "refreshed_at": pd.Timestamp(row["refreshed_at"]).isoformat(timespec="seconds"),
    }


def upsert_gold_latest_observation_scores(rows):
    if not rows:
        return

    upsert_gold_sql = text("""
        INSERT OR REPLACE INTO gold_latest_observation_score (
            energy_plant_code,
            weather_station_code,
            observation_time_utc,
            temperature,
            relative_humidity,
            pressure,
            condition,
            air_density,
            refreshed_at
        ) VALUES (
            :energy_plant_code,
            :weather_station_code,
            :observation_time_utc,
            :temperature,
            :relative_humidity,
            :pressure,
            :condition,
            :air_density,
            :refreshed_at
        )
    """)

    gold_rows = [_serialize_gold_latest_observation_score_row(row) for row in rows]

    with engine.connect() as conn:
        conn.execute(create_gold_latest_observation_score_table)
        conn.execute(upsert_gold_sql, gold_rows)
        conn.commit()
    return


def refresh_gold_latest_observation_scores():
    silver_rows = read_latest_silver_observations()
    gold_rows = _build_gold_latest_observation_rows(silver_rows)

    logging.info(f"Gold latest observation rows to refresh: {len(gold_rows)}")

    if gold_rows:
        upsert_gold_latest_observation_scores(gold_rows)

    logging.info("Gold latest observation score refresh complete")
    return
