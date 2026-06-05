# Weather Data Pipeline

## Introduction

This project was built as a practice exercise to implement a small weather data
pipeline end to end. The main pipeline code was 90% written by me without any 
help from AI to practice Python data
engineering concepts such as API ingestion, incremental loading, deduplication,
logging, analysis, and simple scheduling.

The scheduled runs were set up locally with Windows Task Scheduler. The same
kind of setup could also be done with cron jobs: the scheduler
would simply run the chosen Python entry point at a fixed interval, such as every
three hours.

The dashboard and its code were vibe-coded as an extra experiment, because I do
not have actual HTML experience. It was added mostly for fun, to make it easier
to see where the energy plants are located and to show how a possible dashboard
for this pipeline could look.

## Running the Project

Install the required Python packages:

```bash
pip install -r requirements.txt
```

Run the full data pipeline:

```bash
python main.py
```

Regenerate `dashboard.html` from the existing analyzed data files:

```bash
python update_dashboard.py
```

Run the full pipeline and then regenerate the dashboard:

```bash
python refresh_dashboard.py
```

Open `dashboard.html` in a browser to view the generated dashboard.

## Architecture and Design Decisions

The pipeline was designed to be modular and easy to debug. The observation data
flow and forecast data flow are handled separately because they use different API
endpoints, different timestamps, and slightly different output schemas. Keeping
them separate makes it easier to isolate problems and extend one part of the
pipeline without changing the other.

The codebase is split into focused modules. Weather station and forecast place
selection are handled separately from API calls, raw data storage, and analysis.
Shared helper logic, such as loading Excel files and appending new records, is
centralized in `utils.py` to avoid repeating the same logic across multiple
modules.

A key design decision was to avoid recalculating static mappings on every run.
Once the closest weather station and closest forecast place have been selected
for an energy plant, that mapping is saved and reused in later runs. This
reduces unnecessary API calls and keeps the pipeline behavior stable between
runs.

The pipeline supports repeated runs without deleting existing data. New
observations and forecasts are appended to the existing raw data files, and
duplicate rows are removed using stable key columns:

- Observations: `energy_plant_code`, `weather_station_code`,
  `observation_time_stamp`
- Forecasts: `energy_plant_code`, `place_code`, `forecast_created_at`,
  `forecast_target_time`

Separate Excel files are used for different stages of the pipeline. This keeps
schemas simple while still allowing the files to be connected through common
keys such as `energy_plant_code`. Excel was chosen because it is easy to inspect
manually and is suitable for the expected task size. In a production
environment, these files would likely be replaced by database tables.

Raw API responses are stored alongside the normalized fields. This makes it
possible to inspect the original response later and reuse the raw data for
future analyses without calling the API again.

The analysis step is separated from data collection. This makes it possible to
rerun the analysis for all historical rows if the calculation logic changes, for
example if the air density formula is updated. During normal runs, the analysis
can process only rows that have not been analyzed yet.

Each pipeline run writes to a timestamped log file. The logs capture API status,
row counts, missing values, and other execution details, which makes scheduled
runs easier to audit and debug.

The dashboard is treated as an output layer. It is generated from the analyzed
data files instead of directly from the API, so it reflects the persisted
pipeline results and can be regenerated without refetching all data.

## How the Pipeline Works

The pipeline starts from `input.xlsx`, which contains the energy plant IDs and
their coordinates. These coordinates are used to connect each energy plant to
the nearest relevant Meteo.lt weather data sources.

First, the pipeline checks whether each energy plant already has a saved weather
station mapping in `closest_weather_stations_and_places.xlsx`. If no mapping
exists, the pipeline calls the Meteo.lt stations endpoint, calculates the
distance from the plant to each weather station, and stores the closest three
weather stations. These saved station candidates are then reused in future runs.

The same approach is used for forecast places. For each energy plant, the
pipeline checks whether a closest forecast place has already been saved. If not,
it calls the Meteo.lt places endpoint, calculates the closest place, and stores
the result in `closest_weather_stations_and_places.xlsx`.

After the mappings are available, the pipeline fetches the latest observation
data for each energy plant using its selected weather station. The observation
data is normalized into fields such as timestamp, temperature, relative
humidity, pressure, and condition. The raw API response is also stored for future
reference. New rows are appended to `raw_data.xlsx`, and duplicates are removed
using the energy plant code, station code, and observation timestamp.

The submitted data files were produced across multiple scheduled runs, so they
contain records from at least four timestamps separated by more than three hours.

The pipeline also fetches long-term forecast data for each energy plant using
its selected forecast place. Each forecast timestamp is stored as a separate row
with the forecast creation time, forecast target time, temperature, relative
humidity, and pressure. These rows are appended to `raw_forecast_data.xlsx`, and
duplicates are removed using the energy plant code, place code, forecast
creation timestamp, and forecast target timestamp.

Once raw observation and forecast data have been stored, the analysis step
calculates air density from temperature, pressure, and relative humidity.
Observation analysis is written to `analyzed_data.xlsx`, and forecast analysis
is written to `analyzed_forecast_data.xlsx`.

During normal runs, only rows that have not already been analyzed are processed.
If the calculation logic changes, the analysis functions can also be run in a
full refresh mode to recalculate all rows from the raw data files.

Finally, the dashboard can be regenerated from the analyzed data files. The
dashboard shows the latest air density score for each energy plant and the
upcoming forecast score based on the forecast data.

The main entry points are:

- `main.py`: runs the full data pipeline
- `update_dashboard.py`: regenerates `dashboard.html` from existing analyzed
  data
- `refresh_dashboard.py`: runs the full pipeline and then updates the dashboard

## Airflow Orchestration

In a production setup, this pipeline could be orchestrated with Airflow. Each
major step of the current pipeline could become a separate Airflow task:

- Update weather station and forecast place mappings
- Fetch latest observation data
- Fetch latest forecast data
- Analyze observation data
- Analyze forecast data
- Regenerate the dashboard

These tasks could be connected in a DAG so that downstream steps only run after
the required upstream data has been updated. The DAG could be scheduled to run
every three hours, matching the expected update frequency of the weather data.

Airflow would also provide operational benefits such as retries for temporary API
failures, task-level logs, alerting, and visibility into which part of the
pipeline failed. For example, if fetching forecast data failed, the mapping and
observation tasks would not need to be rerun manually.

The current Python functions are already split in a way that would make this
migration straightforward. The functions in `main.py` could be called from
Airflow Python tasks, while the Excel files could later be replaced by database
tables or object storage for a more production-ready setup.

## Scaling the Solution

For the expected task size, Excel files are sufficient because they are easy to
inspect and simple to work with locally. If the number of energy plants,
forecast records, or historical observations grew significantly, the main
scaling change would be to replace the Excel files with a database or object
storage.

The current Excel files map naturally to database tables. For example,
`raw_data.xlsx`, `raw_forecast_data.xlsx`, `analyzed_data.xlsx`, and
`analyzed_forecast_data.xlsx` could become separate tables with indexes on the
same columns currently used for deduplication. This would make appends,
deduplication, and querying more reliable and efficient.

The API fetching step could also be scaled by processing energy plants in
parallel, while still respecting any API rate limits. Airflow could manage this
by running plant-level tasks dynamically or in batches.

For larger volumes, the analysis step could be made incremental by storing a
processed flag, watermark, or last processed timestamp. This would avoid scanning
the full raw dataset on every run and would make scheduled execution faster.

## Follow-Up Discussion Answers

### Where would this pipeline live in a typical data platform?

In a typical data platform, this pipeline would sit in the ingestion and
transformation layer. The API extraction steps would belong to the ingestion
layer, where external Meteo.lt data is collected and stored in a raw data area.
The analysis step, where air density is calculated and records are deduplicated,
would belong to a cleaned or derived data layer.

The data could then flow further into analytics tables, dashboards, forecasting
models, or operational monitoring tools. For example, the analyzed observation
and forecast datasets could be joined with power production data to study how
weather conditions affect output at each energy plant.

### What data modelling and historical design changes would be needed?

For long-term analytics, the Excel files should be replaced by database tables
or object storage with clearly defined schemas. The raw API responses should be
stored as immutable historical records, while cleaned and analyzed tables should
be versioned or rebuilt from the raw layer when logic changes.

The dataset would also need stronger time modelling. Observation timestamps,
forecast creation timestamps, and forecast target timestamps should be stored
consistently, ideally in UTC. Forecast data especially needs both creation time
and target time because forecasts change over time. This makes it possible to
analyze not only weather conditions, but also how forecasts evolved.

For historical analysis, the pipeline could also be extended to fetch all
available historical API data instead of only collecting new data from the time
the pipeline starts running. This would make it possible to look back in time and
build a more complete historical dataset for each energy plant, station, and
forecast place.

A future analysis step could compare forecasted values with the actual observed
weather values once the target time has passed. This would validate the forecast
data over time and make it possible to derive an expected error range for each
forecast horizon, location, or weather variable.

The station and place mappings should also be modelled historically. If a
plant's selected station or forecast place changes, the old mapping should
remain valid for the historical rows that used it. This could be handled with
effective start and end dates or a slowly changing dimension design.

### What is not production-ready in the current solution?

The current solution is suitable for a task or local prototype, but several
parts would need to change for production. Excel files are easy to inspect but
are not ideal for concurrent writes, large data volumes, access control, or
reliable long-term storage. A production version should use database tables or
object storage.

Error handling would also need to be more robust. The current pipeline logs
issues and fails clearly in some cases, but production would need retries,
timeouts, alerting, and clear failure handling for each task. API rate limits,
schema changes, and partial failures would also need to be handled explicitly.

Logging should also be expanded with more run-level statistics, such as number
of plants processed, number of API calls made, rows
deduplicated, rows skipped because of missing timestamps, and rows with missing
measurement values. This would make it easier to monitor data quality and spot
unexpected changes between runs.

The scheduling should also move from a local machine setup to an orchestrator
such as Airflow. This would provide retries, task-level monitoring, dependency
management, and a history of pipeline runs. Secrets, configuration, and paths
should also be managed outside the code instead of being local file assumptions.

### Which stakeholders would need to be aligned?

Several stakeholders would need to be involved before implementing this for
real. First the teams that will actually use this data should be talked with 
to understand their needs and expectations. This will have a big influence on 
what eventually will end up in the data warehouse, and on how frequently data 
should be updated. This should also be done first because this is usually 
more challenging to change afterwards than from the start. 
Then data engineers would need to agree on orchestration, storage, schemas, and
data quality checks. THis is also an opportunity to see which pipelines are 
already in place and which tools could potentially be reused for this project. 
Lastly, after the pipeline would be set up, it should be evaluated if everything is 
in place and what could be optimized in the future. 


