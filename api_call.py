"""
Need temperature, pressure in hPa and relative humidity
GET /stations/{station-code}/observations/{date} is used for the observations: airTemperature, relativeHumidity 
and seaLevelPressure, also put conditionCode to show the status
Data gets updated every hour

CSV file output with energy plants, their closest station
First check csv to see if an energy plant already has a closest station, if yes, that is used, if not, the closest are taken
Add a fallback if a station's API call fails, so go to the next closest one
Then check if timestamp is already in the data, if yes, don't save anything, if no, save

To do:
- API error handling
"""

import requests
import pandas as pd
from weather_station_selection import get_closest_stations
from utils import get_lat_and_long_from_plant_id, get_station_from_energy_plant_code, insert_new_observations_to_db, get_forecast_place_from_energy_plant_code, add_new_forecasts_to_file
from weather_station_selection import add_new_energy_plant
from bronze_db_management import plant_is_in_table, get_latest_observation_time
from utils import load_excel
import logging

def check_if_energy_plant_has_closest_weather_station(energy_plant_code):
    data = load_excel("raw_data.xlsx")

    if energy_plant_code in data["energy_plant_code"]:
        logging.info(f"Energy plant {energy_plant_code} already has closest station(s), not recalculating closest station(s)")

    else:
        add_new_energy_plant(energy_plant_code)


    return False


def insert_latest_obs_data(energy_plant_code, db_table):
    logging.info(f"Checking latest API data for energy plant: {energy_plant_code}")
    # Check how many rows of data are new and which ones should be appended to the csv

    station_code = get_station_from_energy_plant_code(energy_plant_code)
    logging.info(f"Station code: {station_code}")
    observation = get_latest_observations(station_code)

    if observation is None:
        logging.info("No observations available")
        return
    # print(observation)

    # Check if energy plant code is already in the data file, if not, all observations will be appended

    if not plant_is_in_table(db_table, energy_plant_code):
        insert_new_observations_to_db(observation["observations"], None, energy_plant_code, station_code)
        return
    
    # Only left with energy plants that already have data
    # Get most recent date for observation

    latest_observation_in_db = get_latest_observation_time(db_table, energy_plant_code)    

    latest_observation_from_api = observation["observations"][-1]

    if latest_observation_from_api["observationTimeUtc"] is None:
        logging.info("No observation time available")
        return

    latest_observation_from_api_time = latest_observation_from_api["observationTimeUtc"]
    latest_observation_from_api_time = pd.to_datetime(latest_observation_from_api_time)

    # Check if latest obs in data is older than latest obs from the API

    logging.info(f"Latest obs API: {latest_observation_from_api_time}")
    logging.info(f"Latest obs in DB: {latest_observation_in_db}")

    if latest_observation_in_db == latest_observation_from_api_time:
        logging.info(f"Newest observation already in data file, skipping")
        return
    
    if latest_observation_in_db < latest_observation_from_api_time:
        logging.info(f"New data will be added")
        insert_new_observations_to_db(observation["observations"], latest_observation_in_db, energy_plant_code, station_code)

    if latest_observation_in_db > latest_observation_from_api_time:
        logging.info(f"DB data is newer than API data")
        return

    return True

def insert_latest_obs_data_excel(energy_plant_code):
    logging.info(f"Checking latest API data for energy plant: {energy_plant_code}")
    # Check how many rows of data are new and which ones should be appended to the csv

    station_code = get_station_from_energy_plant_code(energy_plant_code)
    logging.info(f"Station code: {station_code}")
    observation = get_latest_observations(station_code)

    if observation is None:
        logging.info("No observations available")
        return
    # print(observation)

    data = load_excel("raw_data.xlsx")

    # Check if energy plant code is already in the data file, if not, all observations will be appended

    if energy_plant_code not in data["energy_plant_code"].values:

        logging.info(f"Energy plant {energy_plant_code} not in data file, appending all observations")

        insert_new_observations_to_db(observation["observations"], None, energy_plant_code, station_code)

        return
    
    # Only left with energy plants that already have data
    # Filter for only data from the queried energy plant
    
    data_station_code = data[data["energy_plant_code"] == energy_plant_code].copy()
    data_station_code["observation_time_utc"] = pd.to_datetime(
        data_station_code["observation_time_utc"]
    )

    # Sort based on time

    data_station_code = data_station_code.sort_values(by=["observation_time_utc"], ascending=False, ignore_index=True)
    # print("Sorted: ", data_station_code)
    observation_last_in_file = data_station_code["observation_time_utc"][0]

    # Get most recent date for observation

    observation_latest = observation["observations"][-1]

    if observation_latest is None:
        logging.info("No observations available")
        return

    if observation_latest["observationTimeUtc"] is None:
        logging.info("No observation time available")
        return

    observation_latest_time = observation_latest["observationTimeUtc"]
    observation_latest_time = pd.to_datetime(observation_latest_time)

    # Check if latest obs in data is older than latest obs from the API

    logging.info(f"Latest obs API: {observation_latest_time}")
    logging.info(f"Latest obs in file: {observation_last_in_file}")

    if observation_latest_time == observation_last_in_file:
        logging.info(f"Newest observation already in data file, skipping")
        return
    
    if observation_latest_time > observation_last_in_file:
        logging.info(f"New data will be added")
        insert_new_observations_to_db(observation["observations"], observation_last_in_file, energy_plant_code, station_code)

    return True



def get_latest_observations(station_code):
    url = "https://api.meteo.lt/v1/stations/" + station_code + "/observations/latest"

    try:
        response = requests.get(url, timeout=30)
        status = response.status_code
        logging.info(f"Observation status: {status}")
        response.raise_for_status()
        observation = response.json()
    except Exception as e:
        logging.info(f"Error fetching observation: {e}")
        return None

    return observation

def get_long_term_forecast(place_code):
    url = "https://api.meteo.lt/v1/places/" + place_code + "/forecasts/long-term"

    try:
        response = requests.get(url, timeout=30)
        status = response.status_code
        logging.info(f"Forecast status: {status}")
        response.raise_for_status()
        forecast = response.json()
    except Exception as e:
        logging.info(f"Error fetching forecast: {e}")
        return None

    return forecast

def get_latest_forecast_data(energy_plant_code):

    place_code = get_forecast_place_from_energy_plant_code(energy_plant_code)
    logging.info(f"Place code: {place_code}")

    forecast = get_long_term_forecast(place_code)

    if forecast is None:
        logging.info("No forecasts available")
        return
    # print(forecast)

    add_new_forecasts_to_file(forecast, energy_plant_code, place_code)

if __name__ == "__main__":
    insert_latest_obs_data("kretinga_wf")