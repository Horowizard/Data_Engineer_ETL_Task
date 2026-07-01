"""
Compatibility imports for the split database management modules.

New code should import from:
- bronze_db_management.py
- silver_db_management.py
- gold_db_management.py
"""

from bronze_db_management import (
    get_latest_observation_time,
    insert_bronze_observation_rejects,
    insert_raw_obs,
    plant_is_in_table,
    validate_bronze_observation_row,
)
from gold_db_management import refresh_gold_latest_observation_scores
from silver_db_management import process_bronze_observations_to_silver
