"""
Get closest 3 weather stations per coordinate
Use https://api.meteo.lt/v1/stations for a list of stations
"""

import requests
import geopy.distance
import pandas as pd
from utils import get_lat_and_long_from_plant_id, load_excel
import logging

def get_station_list():

    url = "https://api.meteo.lt/v1/stations"
    try:
        response = requests.get(url, timeout=30)
        status = response.status_code
        logging.info(f"Weather stations status: {status}")
        response.raise_for_status()
        logging.info("Weather stations available")
        weather_stations_list = response.json()
        return weather_stations_list
    except Exception as e:
        logging.info(f"Error fetching weather stations: {e}")
        return None

def get_closest_stations(lat, long):

    weather_stations_list = get_station_list()

    if weather_stations_list is None:
        logging.info("No weather stations found")
        return None

    energy_plant_coordinates = (lat, long)
    distances = []
    for station in weather_stations_list:
        weather_station_code = station["code"]
        weather_station_coordinates = (station["coordinates"]["latitude"], station["coordinates"]["longitude"])
        distance = geopy.distance.geodesic(weather_station_coordinates, energy_plant_coordinates).km
        distances.append([weather_station_code, distance])

    sorted_distances = sorted(distances, key=lambda x: x[1])
    top_3_closest_stations = sorted_distances[0:3]
    logging.info(f"Top 3 closest: {top_3_closest_stations}")

    # Check if the stations are closer than 100 km
    closest_stations = []
    for station in top_3_closest_stations:
        if station[1] < 100:
            closest_stations.append(station)

        else:
            continue

    logging.info(f"Final closest stations: {closest_stations}")

    return closest_stations

def get_place_list():

    url = "https://api.meteo.lt/v1/places"
    try:
        response = requests.get(url, timeout=30)
        status = response.status_code
        logging.info(f"Places status: {status}")
        response.raise_for_status()
        logging.info("Places available")
        places_list = response.json()
        return places_list
    except Exception as e:
        logging.info(f"Error fetching places: {e}")
        return None

def get_closest_place(lat, long):

    places_list = get_place_list()

    if places_list is None:
        logging.info("No places found")
        return None

    energy_plant_coordinates = (lat, long)
    distances = []
    for place in places_list:
        place_code = place["code"]
        place_name = place["name"]
        place_coordinates = (place["coordinates"]["latitude"], place["coordinates"]["longitude"])
        distance = geopy.distance.geodesic(place_coordinates, energy_plant_coordinates).km
        distances.append([place_code, place_name, distance])

    sorted_distances = sorted(distances, key=lambda x: x[2])
    closest_place = sorted_distances[0]
    logging.info(f"Closest place: {closest_place}")

    return closest_place

def energy_plant_has_station_mapping(energy_plant_code):

    closest_weather_stations_data = load_excel("closest_weather_stations_and_places.xlsx")

    if energy_plant_code in closest_weather_stations_data["energy_plant_code"].values:
        return True

    return False

def energy_plant_has_forecast_place_mapping(energy_plant_code):

    closest_weather_stations_data = load_excel("closest_weather_stations_and_places.xlsx")

    if "closest_place_code" not in closest_weather_stations_data.columns:
        return False

    if energy_plant_code not in closest_weather_stations_data["energy_plant_code"].values:
        return False

    energy_plant_row = closest_weather_stations_data[
        closest_weather_stations_data["energy_plant_code"] == energy_plant_code
    ]
    closest_place_code = energy_plant_row["closest_place_code"].iloc[0]

    if pd.isna(closest_place_code):
        return False

    return True

def add_forecast_place_to_energy_plant(energy_plant_code):

    closest_weather_stations_data = load_excel("closest_weather_stations_and_places.xlsx")

    if "closest_place_code" not in closest_weather_stations_data.columns:
        closest_weather_stations_data["closest_place_code"] = None

    if "closest_place_name" not in closest_weather_stations_data.columns:
        closest_weather_stations_data["closest_place_name"] = None

    if "closest_place_distance_km" not in closest_weather_stations_data.columns:
        closest_weather_stations_data["closest_place_distance_km"] = None

    closest_weather_stations_data["closest_place_code"] = closest_weather_stations_data["closest_place_code"].astype("object")
    closest_weather_stations_data["closest_place_name"] = closest_weather_stations_data["closest_place_name"].astype("object")

    lat, long = get_lat_and_long_from_plant_id(energy_plant_code)
    closest_place = get_closest_place(lat, long)

    if closest_place is None:
        logging.info("No closest place found")
        return

    closest_weather_stations_data.loc[
        closest_weather_stations_data["energy_plant_code"] == energy_plant_code,
        "closest_place_code",
    ] = closest_place[0]
    closest_weather_stations_data.loc[
        closest_weather_stations_data["energy_plant_code"] == energy_plant_code,
        "closest_place_name",
    ] = closest_place[1]
    closest_weather_stations_data.loc[
        closest_weather_stations_data["energy_plant_code"] == energy_plant_code,
        "closest_place_distance_km",
    ] = closest_place[2]

    try:
        closest_weather_stations_data.to_excel("closest_weather_stations_and_places.xlsx", index=False)
        logging.info(f"Forecast place saved for energy plant: {energy_plant_code}")
    except Exception as e:
        logging.info(f"Could not save forecast place. Error: {e}")

def add_new_energy_plant(energy_plant_code):

    closest_weather_stations_data = load_excel("closest_weather_stations_and_places.xlsx")

    lat, long = get_lat_and_long_from_plant_id(energy_plant_code)
    closest_stations = get_closest_stations(lat, long)

    stations = []
    distances = []
    for station in closest_stations:
        # print(station)
        weather_station_code = station[0]
        distance = station[1]
        stations.append(weather_station_code)
        distances.append(distance)

    # print(stations, distances)

    # print(type(closest_weather_stations_data))
    new_data = pd.DataFrame([[energy_plant_code, stations, distances]], columns=["energy_plant_code", "possible_weather_station_codes", "possible_weather_station_distance_km"])
    new_data.head()
    updated_data = pd.concat([closest_weather_stations_data, new_data], ignore_index=True)

    try:
        updated_data.to_excel("closest_weather_stations_and_places.xlsx", index=False)
        logging.info(f"New energy plant saved: {energy_plant_code}")
    except Exception as e:
        logging.info(f"Could not save new energy plant. Error: {e}")
