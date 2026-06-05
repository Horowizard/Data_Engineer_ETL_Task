"""
Create calculations for the data warehouse

Add later:
- Message why air density is empty
"""

import pandas as pd
from utils import load_excel
import logging

def analyze_data(analyze_all_rows=False):
    """
    Calculate air density for observation data and save it to analyzed_data.xlsx.

    By default, only raw observation rows that are not already present in
    analyzed_data.xlsx are analyzed. Set analyze_all_rows=True to recalculate
    air density for every row in raw_data.xlsx.
    """
    raw_data = load_excel("raw_data.xlsx")
    analyzed_data = load_excel("analyzed_data.xlsx")
    key_columns = [
        "energy_plant_code",
        "weather_station_code",
        "observation_time_stamp",
    ]

    if analyze_all_rows:
        logging.info("Analyzing all rows")
        rows_to_analyze = raw_data

    else:
        logging.info("Analyzing only new rows that were not already analyzed")
        already_analyzed_keys = analyzed_data[key_columns].drop_duplicates()
        rows_to_analyze = raw_data.merge(
            already_analyzed_keys,
            on=key_columns,
            how="left",
            indicator=True,
        )
        rows_to_analyze = rows_to_analyze[
            rows_to_analyze["_merge"] == "left_only"
        ].drop(columns=["_merge"])

    rows_to_analyze["air_density"] = air_density(
        rows_to_analyze,
        rows_to_analyze["relative_humidity"] / 100,
    )
    new_analyzed_data = rows_to_analyze.drop(columns=["raw_json"])
    updated_analyzed_data = pd.concat(
        [analyzed_data, new_analyzed_data],
        ignore_index=True,
    )
    updated_analyzed_data = updated_analyzed_data.drop_duplicates(
        subset=key_columns,
        keep="last",
    )
    updated_analyzed_data.to_excel("analyzed_data.xlsx", index=False)

    logging.info(f"New rows analyzed: {len(new_analyzed_data)}")

def analyze_forecast_data(analyze_all_rows=False):
    """
    Calculate air density for forecast data and save it to analyzed_forecast_data.xlsx.

    By default, only raw forecast rows that are not already present in
    analyzed_forecast_data.xlsx are analyzed. Set analyze_all_rows=True to
    recalculate air density for every row in raw_forecast_data.xlsx.
    """

    raw_forecast_data = load_excel("raw_forecast_data.xlsx")
    analyzed_forecast_data = load_excel("analyzed_forecast_data.xlsx")
    key_columns = [
        "energy_plant_code",
        "place_code",
        "forecast_created_at",
        "forecast_target_time",
    ]

    if analyze_all_rows:
        logging.info("Analyzing all forecast rows")
        rows_to_analyze = raw_forecast_data

    else:
        logging.info("Analyzing only new forecast rows that were not already analyzed")
        already_analyzed_keys = analyzed_forecast_data[key_columns].drop_duplicates()
        rows_to_analyze = raw_forecast_data.merge(
            already_analyzed_keys,
            on=key_columns,
            how="left",
            indicator=True,
        )
        rows_to_analyze = rows_to_analyze[
            rows_to_analyze["_merge"] == "left_only"
        ].drop(columns=["_merge"])

    rows_to_analyze["air_density"] = air_density(
        rows_to_analyze,
        rows_to_analyze["relative_humidity"] / 100,
    )
    new_analyzed_forecast_data = rows_to_analyze.drop(columns=["raw_json"])

    updated_analyzed_forecast_data = pd.concat(
        [analyzed_forecast_data, new_analyzed_forecast_data],
        ignore_index=True,
    )
    updated_analyzed_forecast_data = updated_analyzed_forecast_data.drop_duplicates(
        subset=key_columns,
        keep="last",
    )
    updated_analyzed_forecast_data.to_excel("analyzed_forecast_data.xlsx", index=False)

    logging.info(f"New forecast rows analyzed: {len(new_analyzed_forecast_data)}")

def air_density(df: pd.DataFrame, RH: float = 0.8) -> pd.Series:
    """
    Calculate air density in kg/m3 from temperature, pressure, and relative humidity.

    Expects df["temperature"] in Celsius and df["pressure"] in hPa.
    RH should be relative humidity as a decimal fraction, for example 0.8 for 80%.
    Returns a pandas Series aligned to df.
    """

    # Constants
    Rd = 287.058  # gas constant for dry air, J/(kg*K)
    Rv = 461.495  # gas constant for water vapor, J/(kg*K)

    # Temperature in Kelvin
    T = df["temperature"] + 273.15

    # Saturation vapor pressure over water, hPa
    def esw(t):
        es0 = 6.1078
        pol = (
            0.99999683
            + t * (-0.0090826951)
            + t**2 * (0.000078736169)
            + t**3 * (-0.61117958e-6)
            + t**4 * (0.43884187e-8)
            + t**5 * (-0.29883885e-10)
            + t**6 * (0.21874425e-12)
            + t**7 * (-0.17892321e-14)
            + t**8 * (-0.30994571e-19)
        )
        return es0 / pol**8

    e_s = esw(df["temperature"])  # saturation vapor pressure
    e = RH * e_s  # actual vapor pressure
    p_dry = df["pressure"] - e  # partial pressure of dry air

    # Convert hPa to Pa for SI units
    p_dry_pa = p_dry * 100
    e_pa = e * 100

    rho = (p_dry_pa / (Rd * T)) + (e_pa / (Rv * T))
    return rho

if __name__ == "__main__":
    analyze_data()

