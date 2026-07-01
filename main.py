import pandas as pd

from analysis import analyze_data, analyze_forecast_data
from api_call import insert_latest_obs_data, get_latest_forecast_data
from gold_db_management import refresh_gold_latest_observation_scores
from silver_db_management import process_bronze_observations_to_silver
from weather_station_selection import (
    add_forecast_place_to_energy_plant,
    add_new_energy_plant,
    energy_plant_has_forecast_place_mapping,
    energy_plant_has_station_mapping,
)
from utils import load_excel
from pathlib import Path
from datetime import datetime
import logging

def setup_logging():
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    run_timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_file = log_dir / f"run_{run_timestamp}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(),  # still show messages in terminal
        ],
    )
    logging.info("Logging started")


def get_energy_plant_codes():
    input_data = load_excel("input.xlsx")
    # Remove duplicates
    energy_plant_codes = input_data["plant_id"].drop_duplicates().tolist()
    logging.info(f"Energy plant codes: {energy_plant_codes}")
    return energy_plant_codes


def update_station_mappings():
    energy_plant_codes = get_energy_plant_codes()

    for energy_plant_code in energy_plant_codes:
        logging.info(f"Checking station mapping for energy plant: {energy_plant_code}")

        if energy_plant_has_station_mapping(energy_plant_code):
            logging.info(f"Energy plant {energy_plant_code} already has station mapping")
        else:
            logging.info(f"Adding new energy plant {energy_plant_code} to station mappings")
            add_new_energy_plant(energy_plant_code)


def update_forecast_place_mappings():
    energy_plant_codes = get_energy_plant_codes()

    for energy_plant_code in energy_plant_codes:
        logging.info(f"Checking forecast place mapping for energy plant: {energy_plant_code}")

        if energy_plant_has_forecast_place_mapping(energy_plant_code):
            logging.info(f"Energy plant {energy_plant_code} already has forecast place mapping")
        else:
            logging.info(f"Adding new energy plant {energy_plant_code} to forecast place mappings")
            add_forecast_place_to_energy_plant(energy_plant_code)


def fetch_observations():
    energy_plant_codes = get_energy_plant_codes()

    for energy_plant_code in energy_plant_codes:
        logging.info(f"Fetching observations for energy plant: {energy_plant_code}")
        insert_latest_obs_data(energy_plant_code, "bronze_observation")


def transform_observations_to_silver():
    process_bronze_observations_to_silver()


def refresh_gold_observation_scores():
    refresh_gold_latest_observation_scores()


def fetch_forecasts():
    energy_plant_codes = get_energy_plant_codes()

    for energy_plant_code in energy_plant_codes:
        logging.info(f"Fetching forecasts for energy plant: {energy_plant_code}")
        get_latest_forecast_data(energy_plant_code)


def analyze_observations():
    analyze_data()


def analyze_forecasts():
    analyze_forecast_data()


def main():
    setup_logging()
    logging.info("Starting pipeline")
    logging.info("Updating station mappings")
    update_station_mappings()
    logging.info("Updating forecast place mappings")
    update_forecast_place_mappings()
    logging.info("Fetching observations")
    fetch_observations()
    logging.info("Transforming bronze observations to silver")
    transform_observations_to_silver()
    logging.info("Refreshing gold observation scores")
    refresh_gold_observation_scores()
    # logging.info("Fetching forecasts")
    # fetch_forecasts()
    # logging.info("Analyzing observations")
    # analyze_observations()
    # logging.info("Analyzing forecasts")
    # analyze_forecasts()

if __name__ == "__main__":
    main()
