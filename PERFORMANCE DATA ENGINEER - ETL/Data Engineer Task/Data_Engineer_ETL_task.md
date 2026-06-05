# Data Engineering Task — Weather Data Ingestion Pipeline

## Context

You are joining a renewable energy operations team where multiple external data sources must be periodically collected, validated, and stored for further analytics.

Data analysts identified a gap: **publicly available weather data is not being collected**, yet it is important for:

1. Understanding historical weather conditions near renewable energy plants (key metrics are: windspeed, temperature and pressure, the later two are used to calculate air density)
2. Collecting weather forecasts and **tracking how forecasts change over time** helps improve future prediction models

The analysts **do not know which weather stations should be monitored**. They only provide a list of plant locations:

|plant_id| latitude| longitude|
|--|--|--|
|mažeikiai_wf|56.4142606|22.1420786|
|jurbarkas_wf|56.4055646|22.1243683|
|kretinga_wf|55.9087246|21.1745461|

Your job is to design and implement a **small, production-minded data ingestion pipeline** that solves this problem using the Lithuanian Hydrometeorological Service API. 

**Attention**: The final table should contain the air density as KPI, which is important for analysts to predict energy production.  They expect this in the final data table. See annex for formula.

**Data source:** https://api.meteo.lt/

---

## Goal

Create a Python project that:

1. Determines which weather stations should be used for each plant
2. Periodically fetches **weather observations** and **weather forecasts**
3. Validates and cleans the data if necessary
4. Stores **raw** data
5. Produces **cleaned / structured** datasets suitable for analytics incl. air density calculation
6. Includes logging, error handling, and clear project structure
7. Is designed as if it would later be orchestrated by Airflow and feed a Data Warehouse
8. Answer follow-up discussion questions.

---

## Functional Requirements

Your solution must:

- Read a provided list of plants with coordinates
- Discover available weather stations via the API
- Select **up to three nearest stations within 100 km** for each plant (prefer closer stations)
- Fetch both:
  - Historical observations
  - Forecast data
- Work correctly when executed multiple times over time
- Be executable from a single entry point (e.g. `main.py`) and suitable for scheduling via cron
- Handle API and network failures gracefully
- Validate important fields (timestamps, temperature, wind speed, etc.)
- Demonstrate data collected across **at least 4 different timestamps** separated by no less than 3 hours

---

## Additional Requirements (important clarifications)

### 📍 Station Mapping Persistence

Station selection must **not** be recomputed on every run.

Once the nearest stations are selected for a plant, this mapping must be **persisted** and reused in subsequent executions.  
If a new plant appears in the input list, only then should station selection logic run for that plant.

This ensures historical consistency of collected data.

---

### 🧾 Clean Data Schema

Cleaned / validated data must be stored in a **structured tabular format** with a clearly defined schema suitable for analytical use.

The schema design is part of the task and should reflect good data modelling practices.

This includes the calculation of air density for each weather station.

---

### ♻️ Idempotency Requirement

Running the pipeline multiple times for overlapping time windows must **not** create duplicate cleaned records. However keep in mind analysts requirements.

Your solution should demonstrate how repeated executions are handled safely.

---

## Non-Functional Requirements

Your project **must** demonstrate:

- Proper project structure (modules, not a single script)
- Clear separation of concerns:
  - ingestion
  - validation / cleaning
  - storage
- Logging
- Error handling
- Portability — runnable on another machine with minimal setup

---

## Expected Deliverables

A Git repository containing:

- Python source code
- README explaining:
  - Architecture and design decisions
  - How the pipeline works
  - How this could be orchestrated by Airflow
  - How the solution could scale
  - Follow-up discussion answers
- Instructions on how to run the project

---

## Notes

This task is intentionally open in certain areas.  
Make reasonable engineering decisions and document them in the README.
If the task exceeds 4 hours, reduce the scope and document the choice and arguments for scope reduction.


## Annex 

Python code for air-density calculation:

def air_density(df: pd.DataFrame, RH: float = 0.8) -> pd.Series:
    """
    Calculate air density (kg/m³) given temperature and pressure.
    
    Inputs:
    - df['env_temp']: temperature in °C
    - df['env_press']: pressure in hPa
    - RH: relative humidity (default 0.8)
    
    Returns:
    - Air density in kg/m³
    """

    # Constants
    Rd = 287.058  # gas constant for dry air, J/(kg·K)
    Rv = 461.495  # gas constant for water vapor, J/(kg·K)
    
    # Temperature in Kelvin
    T = df['env_temp'] + 273.15

    # Saturation vapor pressure over water (hPa)
    def esw(t):
        es0 = 6.1078
        pol = (0.99999683 
               + t*(-0.0090826951 
               + t*(0.000078736169 
               + t*(-0.61117958e-6 
               + t*(0.43884187e-8 
               + t*(-0.29883885e-10 
               + t*(0.21874425e-12 
               + t*(-0.17892321e-14 
               + t*(-0.30994571e-19))))))))))
        return es0 / pol**8

    e_s = esw(df['env_temp'])           # saturation vapor pressure
    e = RH * e_s                        # actual vapor pressure
    p_dry = df['env_press'] - e         # partial pressure of dry air

    # Convert hPa to Pa for SI units
    p_dry_pa = p_dry * 100
    e_pa = e * 100

    # Air density formula
    rho = (p_dry_pa / (Rd * T)) + (e_pa / (Rv * T))
    return rho


## Follow-up discussion

Assume your solution must become a real, long-running data source for a company Data Warehouse used by analysts and data scientists.

Reflect specifically on your own implementation and discuss:

1. Where in a typical data platform this pipeline would live and how the data would flow further.

2. What data modelling and historical design changes would be required so this dataset can be reliably used for analytics over years.

3. What parts of your current solution would not be acceptable in production and what would be required to make it production-ready.

4. Which stakeholders inside a company you would need to align with before implementing this for real, and what decisions would depend on them.

Be concrete and refer to your own design choices rather than answering in general terms. Diagrams are welcome. Be clearn and concise in your answers.