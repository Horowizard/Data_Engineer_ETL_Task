"""
To do:
- restructure add_new_observations_to_file
"""

import pandas as pd
import ast
from pathlib import Path
import logging

def load_excel(path):
    """
    Read an Excel file into a pandas DataFrame.

    This is a thin wrapper around pd.read_excel. Missing, locked, or invalid
    files are allowed to raise errors so the pipeline fails clearly.
    """
    path = Path(path)
    return pd.read_excel(path)

def get_lat_and_long_from_plant_id(energy_plant_code):
    input_data = load_excel("input.xlsx")

    for index, row in input_data.iterrows():
        logging.info(f"Plant ID: {row['plant_id']}")
        plant_id = row["plant_id"]
        if plant_id == energy_plant_code:
            lat = row["latitude"]
            long = row["longitude"]
            logging.info(f"Plant ID: {energy_plant_code}")
            logging.info(f"Latitude: {lat}, Longitude: {long}")
            return lat,long

def get_station_from_energy_plant_code(enery_plant_code):

    closest_weather_stations = load_excel("closest_weather_stations_and_places.xlsx")

    for index, row in closest_weather_stations.iterrows():
        if row["energy_plant_code"] == enery_plant_code:
            closest_stations = row["possible_weather_station_codes"]
            closest_station_list = ast.literal_eval(closest_stations)
            closest_station = closest_station_list[0]
            return closest_station

def get_forecast_place_from_energy_plant_code(energy_plant_code):

    closest_weather_stations = load_excel("closest_weather_stations_and_places.xlsx")

    for index, row in closest_weather_stations.iterrows():
        if row["energy_plant_code"] == energy_plant_code:
            closest_place_code = row["closest_place_code"]
            return closest_place_code

def add_new_observations_to_file(observations, observation_last_in_file, energy_plant_code, station_code):
    """
    Append new observation records to raw_data.xlsx.

    If observation_last_in_file is provided, only observations newer than that
    timestamp are appended. If it is None, all provided observations are appended.
    Missing measurement values are logged but the row is still saved; observations
    without a timestamp are skipped because they cannot be deduplicated reliably.
    """

    # Only checks newer data, doesn't backfill

    rows = []

    if observation_last_in_file != None:

        for observation in observations:

            if observation["observationTimeUtc"] is None:
                logging.info(f"No observation time available for observation {observation['observationTimeUtc']}")
                continue

            observation_time = pd.to_datetime(observation["observationTimeUtc"])

            logging.info(f"Observation time from API: {observation_time}")

            if observation_time > observation_last_in_file:

                logging.info("Observation is newer than file")

                # Validate data 
                if observation["airTemperature"] is None:
                    logging.info(f"No air temperature available for observation {observation['observationTimeUtc']}")
                if observation["relativeHumidity"] is None:
                    logging.info(f"No relative humidity available for observation {observation['observationTimeUtc']}")
                if observation["seaLevelPressure"] is None:
                    logging.info(f"No sea level pressure available for observation {observation['observationTimeUtc']}")

                rows.append({
                    "energy_plant_code": energy_plant_code,
                    "weather_station_code": station_code,
                    "raw_json": observation,
                    "observation_time_stamp": observation_time,
                    "temperature": observation["airTemperature"],
                    "relative_humidity": observation["relativeHumidity"],
                    "pressure": observation["seaLevelPressure"],
                    "condition": observation["conditionCode"]
                })

    else:

        for observation in observations:

            observation_time = pd.to_datetime(observation["observationTimeUtc"])

            # Validate data 
            if observation["airTemperature"] is None:
                logging.info(f"No air temperature available for observation {observation['observationTimeUtc']}")
            if observation["relativeHumidity"] is None:
                logging.info(f"No relative humidity available for observation {observation['observationTimeUtc']}")
            if observation["seaLevelPressure"] is None:
                logging.info(f"No sea level pressure available for observation {observation['observationTimeUtc']}")

            logging.info(f"Observation time from API: {observation_time}")  

            logging.info("No data for this plant was available yet, appending all latest data")

            rows.append({
                "energy_plant_code": energy_plant_code,
                "weather_station_code": station_code,
                "raw_json": observation,
                "observation_time_stamp": observation_time,
                "temperature": observation["airTemperature"],
                "relative_humidity": observation["relativeHumidity"],
                "pressure": observation["seaLevelPressure"],
                "condition": observation["conditionCode"]
            })

    new_data = pd.DataFrame(rows)
    logging.info(f"Number of observations from API: {len(new_data)}")

    data = load_excel("raw_data.xlsx")

    logging.info(f"Number of observations in file: {len(data)}")

    updated_data = pd.concat([data, new_data], ignore_index=True)
    # Remove duplicates
    updated_data = updated_data.drop_duplicates(
        subset=["energy_plant_code", "weather_station_code", "observation_time_stamp"],
        keep="last",
    )

    logging.info(f"Number of new observations after deduplication: {len(updated_data) - len(data)}")

    try:
        updated_data.to_excel("raw_data.xlsx", index=False)
    except Exception as e:
        logging.info(f"Could not save new energy plant. Error: {e}")






def add_new_forecasts_to_file(forecast, energy_plant_code, place_code):
    """
    Append forecast timestamp records to raw_forecast_data.xlsx.

    Each forecast timestamp is saved as one row. Missing measurement values are
    logged but the row is still saved. Forecasts without a creation timestamp, or
    individual forecast timestamps without a target time, are skipped because those
    timestamps are part of the deduplication key.
    """

    rows = []


    if forecast["forecastCreationTimeUtc"] is None:
        logging.info("No forecast creation time available")
        return

    forecast_created_at = pd.to_datetime(forecast["forecastCreationTimeUtc"])

    if forecast["forecastType"] is None:
        logging.info("No forecast type available")
    
    forecast_type = forecast["forecastType"]

    for forecast_timestamp in forecast["forecastTimestamps"]:

        forecast_target_time = pd.to_datetime(forecast_timestamp["forecastTimeUtc"])

        if forecast_target_time is None:
            logging.info("No forecast target time available")
            continue
        if forecast_timestamp["airTemperature"] is None:
            logging.info(f"No air temperature available for forecast target time {forecast_target_time}")
        if forecast_timestamp["relativeHumidity"] is None:
            logging.info(f"No relative humidity available for forecast target time {forecast_target_time}")
        if forecast_timestamp["seaLevelPressure"] is None:
            logging.info(f"No sea level pressure available for forecast target time {forecast_target_time}")

        rows.append({
            "energy_plant_code": energy_plant_code,
            "place_code": place_code,
            "raw_json": forecast_timestamp,
            "forecast_type": forecast_type,
            "forecast_created_at": forecast_created_at,
            "forecast_target_time": forecast_target_time,
            "temperature": forecast_timestamp["airTemperature"],
            "relative_humidity": forecast_timestamp["relativeHumidity"],
            "pressure": forecast_timestamp["seaLevelPressure"]
        })

    new_data = pd.DataFrame(rows)

    logging.info(f"Number of forecasts from API: {len(new_data)}")
    data = load_excel("raw_forecast_data.xlsx")

    updated_data = pd.concat([data, new_data], ignore_index=True)
    updated_data = updated_data.drop_duplicates(
        subset=["energy_plant_code", "place_code", "forecast_created_at", "forecast_target_time"],
        keep="last",
    )

    logging.info(f"Number of new forecasts after deduplication: {len(updated_data) - len(data)}")

    try:
        updated_data.to_excel("raw_forecast_data.xlsx", index=False)
    except Exception as e:
        logging.info(f"Could not save new forecasts. Error: {e}")


if __name__ == "__main__":
    get_station_from_energy_plant_code("mažeikiai_wf")
