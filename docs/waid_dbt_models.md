# WAID Data Architecture & Models Documentation (SSOT)

> Single Source of Truth defining fixed operational structures, pre-match physical units and wind components, post-match domain naming conventions, and dbt transform models.

## Schema & Naming Conventions

1. **Units Until Pre-Match (`station_records`, `exsrc_records`, `stg_station`, `stg_exsrc`, `int_resample_station`, `int_resample_exsrc`):**
   - Retain explicit physical unit suffixes in column names (e.g., `_c`, `_pct`, `_hpa`, `_kpa`, `_m_s`, `_w_m2`, `_mm`, `_mm_hr`, `_deg`).
   - Include wind vector components (`u` and `v`) in m/s up to the pre-match layer for both station (`waid_02_2_sync_ecowitt.py` -> `stg_station`) and EXSRC (`waid_02_5_dbt_stg_om.py` -> `stg_exsrc`), using the same physical vector decomposition convention. Wind vector components do not enter `match_records`, `int_matches_bias`, or the baseline ML pipeline unless explicitly enabled later.
2. **Unitless Domain Naming From Match Onward (`match_records`, `int_matches_bias`, `inference_forecast`, `inference_quality`, `inference_stats`, `public_forecasts`):**
   - Strip unit suffixes from metric names (`temp`, `pres`, `rh`, `wind`, `solar`, `rain`) once entering the matching, bias evaluation, forecast reconciliation, and ML/analytics domain.

---

## Active Table Registry

> **Source Database:** `$WAID_SOURCE/data`

- `[DB-Raw]` `waid_state` *(Raw / Operational State — lazily initialized and updated via `check_waid_state` in `waid_common.py`)*
- `[DB-Raw]` `station_records` *(Raw / External Source — initialized by `waid_init`, populated by `waid_02_2_sync_ecowitt.py`)*
- `[DB-Raw]` `exsrc_records` *(Raw / External Source — initialized by `waid_init`, populated by `waid_02_3_sync_om.py`)*
- `[DB-Model]` `stg_station` *(Generated/Managed by dbt & `waid_02_2_sync_ecowitt.py` — pre-match staged station series with wind u/v components)*
- `[DB-Model]` `stg_exsrc` *(Generated/Managed by dbt & `waid_02_5_dbt_stg_om.py` — pre-match staged external/OM series with wind u/v components)*
- `[DB-Raw]` `int_resample_station` *(Resampled pre-match station series — produced by `03_1_resample_station`)*
- `[DB-Raw]` `int_resample_exsrc` *(Resampled pre-match external/OM series — produced by `03_2_resample_om`)*
- `[DB-Raw]` `match_records` *(Matched station and EXSRC records at hourly alignment — unitless domain entry)*
- `[DB-Model]` `int_matches_bias` *(Generated/Managed by dbt — operational bias between station and EXSRC)*
- `[DB-Raw]` `inference_forecast` *(Raw / ML Inference Output — multi-horizon forecasts, bias, and drift tracking)*
- `[DB-Model]` `inference_quality` *(Generated/Managed by dbt — reconciliation of forecasts against station actuals and EXSRC)*
- `[DB-Model]` `inference_stats` *(Generated/Managed by dbt — consensus and dispersion statistics per model version)*
- `[DB-Raw]` `ml_model_registry` *(Raw / Model Metadata — trained model artifacts, scalers, and active status)*
- `[DB-Model]` `station_metadata` *(Generated/Managed by dbt — station location, physical mounting metadata, and training parameters)*

---

## Fixed Raw Operational Tables (SSOT)

> Dedicated specifications for raw and intermediate tables in `$WAID_SOURCE/data`.

#### Table: `station_records`

Raw telemetry ingested from the weather station in explicit physical units.

| Column | Type | NotNull | Default | PK | Description |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | NO | - | NO | ISO-8601 observation timestamp in UTC |
| **epoch_timestamp** | `INTEGER` | NO | - | NO | Unix epoch timestamp in seconds (UTC) |
| **indoor_temperature_c** | `REAL` | NO | - | NO | Indoor air temperature in °C |
| **indoor_humidity_pct** | `REAL` | NO | - | NO | Indoor relative humidity in % |
| **outdoor_temperature_c** | `REAL` | NO | - | NO | Outdoor air temperature in °C |
| **outdoor_humidity_pct** | `REAL` | NO | - | NO | Outdoor relative humidity in % |
| **dew_point_c** | `REAL` | NO | - | NO | Outdoor dew point temperature in °C |
| **feels_like_c** | `REAL` | NO | - | NO | Apparent / feels-like outdoor temperature in °C |
| **vpd_kpa** | `REAL` | NO | - | NO | Vapor pressure deficit in kPa |
| **wind_m_s** | `REAL` | NO | - | NO | Sustained wind speed in m/s |
| **gust_m_s** | `REAL` | NO | - | NO | Peak wind gust speed in m/s |
| **wind_direction_deg** | `REAL` | NO | - | NO | Wind direction in meteorological degrees (0-360) |
| **abs_pressure_hpa** | `REAL` | NO | - | NO | Absolute barometric pressure in hPa |
| **rel_pressure_hpa** | `REAL` | NO | - | NO | Relative (sea-level adjusted) barometric pressure in hPa |
| **solar_rad_w_m2** | `REAL` | NO | - | NO | Incident solar irradiance in W/m² |
| **uv_index** | `REAL` | NO | - | NO | Ultraviolet radiation index |
| **rain_rate_mm_hr** | `REAL` | NO | - | NO | Instantaneous rain rate in mm/h |
| **hourly_rain_mm** | `REAL` | NO | - | NO | Accumulated rainfall over the current hour in mm |
| **event_rain_mm** | `REAL` | NO | - | NO | Accumulated rainfall for the active rain event in mm |
| **daily_rain_mm** | `REAL` | NO | - | NO | Accumulated daily rainfall in mm |
| **weekly_rain_mm** | `REAL` | NO | - | NO | Accumulated weekly rainfall in mm |
| **monthly_rain_mm** | `REAL` | NO | - | NO | Accumulated monthly rainfall in mm |
| **yearly_rain_mm** | `REAL` | NO | - | NO | Accumulated yearly rainfall in mm |
| **piezo_rate_mm_hr** | `REAL` | NO | - | NO | Piezoelectric rain gauge intensity in mm/h |
| **piezo_hourly_rain_mm** | `REAL` | NO | - | NO | Piezoelectric hourly accumulated rainfall in mm |
| **piezo_event_rain_mm** | `REAL` | NO | - | NO | Piezoelectric active event accumulated rainfall in mm |
| **piezo_daily_rain_mm** | `REAL` | NO | - | NO | Piezoelectric daily accumulated rainfall in mm |
| **piezo_weekly_rain_mm** | `REAL` | NO | - | NO | Piezoelectric weekly accumulated rainfall in mm |
| **piezo_monthly_rain_mm** | `REAL` | NO | - | NO | Piezoelectric monthly accumulated rainfall in mm |
| **piezo_yearly_rain_mm** | `REAL` | NO | - | NO | Piezoelectric yearly accumulated rainfall in mm |

#### Table: `exsrc_records`

Raw external meteorological forcing ingested from Open-Meteo (EXSRC) in explicit physical units.

| Column | Type | NotNull | Default | PK | Description |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | NO | - | YES | Hourly ISO-8601 observation timestamp in UTC |
| **epoch_timestamp** | `INTEGER` | NO | - | NO | Unix epoch timestamp in seconds (UTC) |
| **temperature_2m_c** | `REAL` | NO | - | NO | Air temperature at 2 m above ground in °C |
| **dewpoint_2m_c** | `REAL` | NO | - | NO | Dew point temperature at 2 m above ground in °C |
| **surface_pressure_hpa** | `REAL` | NO | - | NO | Surface atmospheric pressure in hPa |
| **msl_pressure_hpa** | `REAL` | NO | - | NO | Mean sea-level atmospheric pressure in hPa |
| **wind_u_10m_m_s** | `REAL` | NO | - | NO | Eastward wind vector component at 10 m in m/s |
| **wind_v_10m_m_s** | `REAL` | NO | - | NO | Northward wind vector component at 10 m in m/s |
| **solar_rad_w_m2** | `REAL` | NO | - | NO | Shortwave solar radiation in W/m² |
| **hourly_rain_mm** | `REAL` | NO | - | NO | Hourly total precipitation in mm |

#### Table: `int_resample_station`

Hourly resampled pre-match station series retaining explicit physical units, indoor microclimatic fields, and wind vector components.

| Column | Type | NotNull | Default | PK | Description |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | YES | - | YES | Hourly ISO-8601 timestamp in UTC |
| **indoor_temperature_c** | `REAL` | NO | - | NO | Resampled indoor air temperature in °C |
| **indoor_humidity_pct** | `REAL` | NO | - | NO | Resampled indoor relative humidity in % |
| **temperature_c** | `REAL` | NO | - | NO | Resampled outdoor air temperature in °C |
| **humidity_pct** | `REAL` | NO | - | NO | Resampled outdoor relative humidity in % |
| **pressure_hpa** | `REAL` | NO | - | NO | Resampled barometric pressure in hPa |
| **wind_speed_m_s** | `REAL` | NO | - | NO | Resampled wind speed in m/s |
| **wind_u_m_s** | `REAL` | NO | - | NO | Resampled eastward wind component in m/s |
| **wind_v_m_s** | `REAL` | NO | - | NO | Resampled northward wind component in m/s |
| **solar_radiation_w_m2** | `REAL` | NO | - | NO | Resampled solar irradiance in W/m² |
| **hourly_rain_mm** | `REAL` | NO | - | NO | Resampled hourly accumulated rainfall in mm |

#### Table: `int_resample_exsrc`

Hourly resampled pre-match EXSRC series retaining explicit physical units and wind vector components.

| Column | Type | NotNull | Default | PK | Description |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | YES | - | YES | Hourly ISO-8601 timestamp in UTC |
| **temperature_c** | `REAL` | NO | - | NO | Resampled 2 m air temperature in °C |
| **dewpoint_c** | `REAL` | NO | - | NO | Resampled 2 m dew point temperature in °C |
| **pressure_hpa** | `REAL` | NO | - | NO | Resampled atmospheric pressure in hPa |
| **wind_u_10m_m_s** | `REAL` | NO | - | NO | Resampled 10 m eastward wind component in m/s |
| **wind_v_10m_m_s** | `REAL` | NO | - | NO | Resampled 10 m northward wind component in m/s |
| **solar_radiation_w_m2** | `REAL` | NO | - | NO | Resampled solar radiation in W/m² |
| **hourly_rain_mm** | `REAL` | NO | - | NO | Resampled hourly precipitation in mm |

#### Table: `match_records`

Hourly aligned station and EXSRC observations entering the unitless comparison and ML domain (wind vector components excluded before match).

| Column | Type | NotNull | Default | PK | Description |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | NO | - | NO | Hourly ISO-8601 timestamp in UTC |
| **temp_exsrc** | `REAL` | NO | - | NO | Matched EXSRC air temperature (unitless domain; °C) |
| **pres_exsrc** | `REAL` | NO | - | NO | Matched EXSRC atmospheric pressure (unitless domain; hPa) |
| **rh_exsrc** | `REAL` | NO | - | NO | Matched EXSRC relative humidity (unitless domain; %) |
| **wind_exsrc** | `REAL` | NO | - | NO | Matched EXSRC wind speed magnitude (unitless domain; m/s) |
| **solar_exsrc** | `REAL` | NO | - | NO | Matched EXSRC solar radiation (unitless domain; W/m²) |
| **rain_exsrc** | `REAL` | NO | - | NO | Matched EXSRC hourly precipitation (unitless domain; mm) |
| **temp_stn** | `REAL` | NO | - | NO | Matched station air temperature (unitless domain; °C) |
| **pres_stn** | `REAL` | NO | - | NO | Matched station atmospheric pressure (unitless domain; hPa) |
| **rh_stn** | `REAL` | NO | - | NO | Matched station relative humidity (unitless domain; %) |
| **wind_stn** | `REAL` | NO | - | NO | Matched station wind speed magnitude (unitless domain; m/s) |
| **solar_stn** | `REAL` | NO | - | NO | Matched station solar radiation (unitless domain; W/m²) |
| **rain_stn** | `REAL` | NO | - | NO | Matched station hourly rainfall (unitless domain; mm) |

#### Table: `inference_forecast`

Model forecast outputs, historical bias baselines, actual observations, and drift metrics in unitless domain names.

| Column | Type | NotNull | Default | PK | Description |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | NO | - | YES | Forecast target ISO-8601 timestamp in UTC |
| **model_version** | `TEXT` | NO | - | YES | Identifier of the model version generating the forecast |
| **pred_temp** | `REAL` | NO | - | NO | Predicted temperature |
| **pred_rh** | `REAL` | NO | - | NO | Predicted relative humidity |
| **pred_pres** | `REAL` | NO | - | NO | Predicted atmospheric pressure |
| **pred_wind** | `REAL` | NO | - | NO | Predicted wind speed |
| **pred_rain** | `REAL` | NO | - | NO | Predicted hourly precipitation |
| **pred_solar** | `REAL` | NO | - | NO | Predicted solar radiation |
| **diff_temp** | `REAL` | NO | - | NO | Prediction error on temperature (`pred_temp - actual_temp`) |
| **diff_rh** | `REAL` | NO | - | NO | Prediction error on relative humidity (`pred_rh - actual_rh`) |
| **diff_pres** | `REAL` | NO | - | NO | Prediction error on pressure (`pred_pres - actual_pres`) |
| **diff_wind** | `REAL` | NO | - | NO | Prediction error on wind speed (`pred_wind - actual_wind`) |
| **diff_solar** | `REAL` | NO | - | NO | Prediction error on solar radiation (`pred_solar - actual_solar`) |
| **diff_rain** | `REAL` | NO | - | NO | Prediction error on precipitation (`pred_rain - actual_rain`) |
| **historical_bias_temp** | `REAL` | NO | - | NO | Historical reference bias for temperature |
| **historical_bias_rh** | `REAL` | NO | - | NO | Historical reference bias for relative humidity |
| **historical_bias_pres** | `REAL` | NO | - | NO | Historical reference bias for pressure |
| **historical_bias_wind** | `REAL` | NO | - | NO | Historical reference bias for wind speed |
| **historical_bias_solar** | `REAL` | NO | - | NO | Historical reference bias for solar radiation |
| **historical_bias_rain** | `REAL` | NO | - | NO | Historical reference bias for precipitation |
| **drift_vs_bias** | `REAL` | NO | - | NO | Aggregate forecast drift relative to historical bias baseline |
| **drift_vs_bias_temp** | `REAL` | NO | - | NO | Temperature forecast drift relative to historical bias |
| **drift_vs_bias_rh** | `REAL` | NO | - | NO | Relative humidity forecast drift relative to historical bias |
| **drift_vs_bias_pres** | `REAL` | NO | - | NO | Pressure forecast drift relative to historical bias |
| **drift_vs_bias_wind** | `REAL` | NO | - | NO | Wind speed forecast drift relative to historical bias |
| **drift_vs_bias_solar** | `REAL` | NO | - | NO | Solar radiation forecast drift relative to historical bias |
| **drift_vs_bias_rain** | `REAL` | NO | - | NO | Precipitation forecast drift relative to historical bias |
| **ts_window_start** | `TEXT` | NO | - | NO | Start timestamp (UTC) of the evaluation/forecast window |
| **ts_window_stop** | `TEXT` | NO | - | NO | End timestamp (UTC) of the evaluation/forecast window |
| **actual_temp** | `REAL` | NO | - | NO | Observed station temperature |
| **actual_rh** | `REAL` | NO | - | NO | Observed station relative humidity |
| **actual_pres** | `REAL` | NO | - | NO | Observed station pressure |
| **actual_wind** | `REAL` | NO | - | NO | Observed station wind speed |
| **actual_solar** | `REAL` | NO | - | NO | Observed station solar radiation |
| **actual_rain** | `REAL` | NO | - | NO | Observed station hourly rainfall |
| **created_at** | `TEXT` | NO | - | NO | Row creation timestamp in UTC |

#### Table: `ml_model_registry`

Registry of trained forecasting models, artifact paths, and training metadata.

| Column | Type | NotNull | Default | PK | Description |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **model_version** | `TEXT` | NO | - | YES | Unique model version identifier |
| **station_id** | `TEXT` | YES | - | NO | Target weather station identifier |
| **trained_at** | `TEXT` | YES | - | NO | Training completion timestamp in UTC |
| **last_station_timestamp** | `TEXT` | YES | - | NO | Latest station observation timestamp (UTC) included in training |
| **train_samples_count** | `INTEGER` | YES | - | NO | Number of samples used during training |
| **x_scaler_path** | `TEXT` | YES | - | NO | Filesystem path to the serialized input feature scaler |
| **y_scaler_path** | `TEXT` | YES | - | NO | Filesystem path to the serialized target scaler |
| **model_path** | `TEXT` | YES | - | NO | Filesystem path to the serialized model artifact |
| **metrics_mse** | `REAL` | NO | - | NO | Mean squared error metric recorded during validation/training |
| **is_active** | `INTEGER` | NO | 1 | NO | Flag indicating whether the model version is currently active (`1` or `0`) |

#### Table: `waid_state`

Operational runtime state flags and scenario triggers persisted in SQLite (`waid.db`) for cross-stage coordination (e.g., pending ML retraining after backfill).

| Column | Type | NotNull | Default | PK | Description |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **scenario_name** | `TEXT` | NO | - | YES | Unique scenario or operational flag identifier (e.g., `retrain_ml`, `vstat_in_stand`) |
| **is_active** | `INTEGER` | YES | `0` | NO | Boolean state flag (`1` = active, `0` = inactive; constrained via `CHECK (is_active IN (0, 1))`) |
| **reason** | `TEXT` | NO | - | NO | Human-readable context or trigger reason for the last state transition |
| **updated_at** | `TEXT` | YES | - | NO | Last state update ISO-8601 timestamp in UTC |

---

## dbt Transform Models Details

### Model: `stg_station`

**Schema:** `main`  
**Description:** Staged pre-match weather station model with explicit physical units, indoor microclimatic fields, and wind `u`/`v` vector components derived by `waid_02_2_sync_ecowitt.py`.

| Column | Data Type | Description |
| :--- | :--- | :--- |
| **timestamp** | `TEXT` | Hourly ISO-8601 observation timestamp in UTC |
| **indoor_temperature_c** | `REAL` | Indoor air temperature in °C |
| **indoor_humidity_pct** | `REAL` | Indoor relative humidity in % |
| **temperature_c** | `REAL` | Outdoor air temperature in °C |
| **humidity_pct** | `REAL` | Outdoor relative humidity in % |
| **pressure_hpa** | `REAL` | Barometric pressure in hPa |
| **wind_speed_m_s** | `REAL` | Wind speed magnitude in m/s |
| **wind_u_m_s** | `REAL` | Eastward wind component in m/s (computed in `waid_02_2_sync_ecowitt.py` using EXSRC vector convention) |
| **wind_v_m_s** | `REAL` | Northward wind component in m/s (computed in `waid_02_2_sync_ecowitt.py` using EXSRC vector convention) |
| **solar_radiation_w_m2** | `REAL` | Solar irradiance in W/m² |
| **hourly_rain_mm** | `REAL` | Hourly accumulated rainfall in mm |

---

### Model: `stg_exsrc`

**Schema:** `main`  
**Description:** Staged pre-match weather model derived from raw EXSRC records with explicit physical units and 10 m wind `u`/`v` components (`waid_02_5_dbt_stg_om.py`).

| Column | Data Type | Description |
| :--- | :--- | :--- |
| **timestamp** | `TEXT` | Hourly ISO-8601 observation timestamp in UTC |
| **temperature_c** | `REAL` | 2 m air temperature in °C |
| **dewpoint_c** | `REAL` | 2 m dew point temperature in °C |
| **pressure_hpa** | `REAL` | Surface atmospheric pressure in hPa |
| **wind_u_10m_m_s** | `REAL` | 10 m eastward wind component in m/s |
| **wind_v_10m_m_s** | `REAL` | 10 m northward wind component in m/s |
| **solar_radiation_w_m2** | `REAL` | Surface solar radiation in W/m² |
| **hourly_rain_mm** | `REAL` | Hourly precipitation in mm |

---

### Model: `int_matches_bias`

**Schema:** `main`  
**Description:** Calculated operational bias between weather station telemetry and EXSRC baseline across the 6 core scalar variables (unitless domain names).

| Column | Data Type | Description |
| :--- | :--- | :--- |
| **timestamp** | `TEXT` | Hourly ISO-8601 timestamp in UTC |
| **station_temp** | `REAL` | Station temperature value |
| **exsrc_temp** | `REAL` | EXSRC baseline temperature value |
| **bias_temp** | `REAL` | Temperature bias (`station_temp - exsrc_temp`) |
| **station_pres** | `REAL` | Station pressure value |
| **exsrc_pres** | `REAL` | EXSRC baseline pressure value |
| **bias_pres** | `REAL` | Pressure bias (`station_pres - exsrc_pres`) |
| **station_rh** | `REAL` | Station relative humidity value |
| **exsrc_rh** | `REAL` | EXSRC baseline relative humidity value |
| **bias_rh** | `REAL` | Relative humidity bias (`station_rh - exsrc_rh`) |
| **station_wind** | `REAL` | Station wind speed value |
| **exsrc_wind** | `REAL` | EXSRC baseline wind speed value |
| **bias_wind** | `REAL` | Wind speed bias (`station_wind - exsrc_wind`) |
| **station_solar** | `REAL` | Station solar radiation value |
| **exsrc_solar** | `REAL` | EXSRC baseline solar radiation value |
| **bias_solar** | `REAL` | Solar radiation bias (`station_solar - exsrc_solar`) |
| **station_rain** | `REAL` | Station hourly rainfall value |
| **exsrc_rain** | `REAL` | EXSRC baseline hourly precipitation value |
| **bias_rain** | `REAL` | Hourly precipitation bias (`station_rain - exsrc_rain`) |
| **bias_overflow_flag** | `INTEGER` | Flag indicating whether any variable bias exceeds configured thresholds |

---

### Model: `inference_stats`

**Schema:** `main`  
**Description:** Consensus values and uncertainty standard deviations per timestamp and model version in unitless domain names.

| Column | Data Type | Description |
| :--- | :--- | :--- |
| **model_version** | `TEXT` | Model version identifier |
| **timestamp** | `TEXT` | Target ISO-8601 timestamp in UTC |
| **n_votes** | `INTEGER` | Number of contributing forecast entries/votes |
| **consensus_temp** | `REAL` | Consensus temperature prediction |
| **std_temp** | `REAL` | Standard deviation of temperature predictions |
| **consensus_pres** | `REAL` | Consensus pressure prediction |
| **std_pres** | `REAL` | Standard deviation of pressure predictions |
| **consensus_rh** | `REAL` | Consensus relative humidity prediction |
| **std_rh** | `REAL` | Standard deviation of relative humidity predictions |
| **consensus_wind** | `REAL` | Consensus wind speed prediction |
| **std_wind** | `REAL` | Standard deviation of wind speed predictions |
| **consensus_solar** | `REAL` | Consensus solar radiation prediction |
| **std_solar** | `REAL` | Standard deviation of solar radiation predictions |
| **consensus_rain** | `REAL` | Consensus precipitation prediction |
| **std_rain** | `REAL` | Standard deviation of precipitation predictions |

---

### Model: `inference_quality`

**Schema:** `main`  
**Description:** Reconciliation model comparing model predictions against station actuals and EXSRC values in unitless domain names.

| Column | Data Type | Description |
| :--- | :--- | :--- |
| **timestamp** | `TEXT` | Target ISO-8601 timestamp in UTC |
| **model_version** | `TEXT` | Model version identifier |
| **pred_temp** | `REAL` | Predicted temperature |
| **pred_pres** | `REAL` | Predicted pressure |
| **pred_rh** | `REAL` | Predicted relative humidity |
| **pred_wind** | `REAL` | Predicted wind speed |
| **pred_solar** | `REAL` | Predicted solar radiation |
| **pred_rain** | `REAL` | Predicted precipitation |
| **actual_temp** | `REAL` | Observed station temperature |
| **actual_pres** | `REAL` | Observed station pressure |
| **actual_rh** | `REAL` | Observed station relative humidity |
| **actual_wind** | `REAL` | Observed station wind speed |
| **actual_solar** | `REAL` | Observed station solar radiation |
| **actual_rain** | `REAL` | Observed station precipitation |
| **temp_exsrc** | `REAL` | EXSRC reference temperature |
| **pres_exsrc** | `REAL` | EXSRC reference pressure |
| **rh_exsrc** | `REAL` | EXSRC reference relative humidity |
| **wind_exsrc** | `REAL` | EXSRC reference wind speed |
| **solar_exsrc** | `REAL` | EXSRC reference solar radiation |
| **rain_exsrc** | `REAL` | EXSRC reference precipitation |
| **delta_temp** | `REAL` | Signed difference between prediction and actual temperature |
| **delta_pres** | `REAL` | Signed difference between prediction and actual pressure |
| **delta_rh** | `REAL` | Signed difference between prediction and actual relative humidity |
| **delta_wind** | `REAL` | Signed difference between prediction and actual wind speed |
| **delta_solar** | `REAL` | Signed difference between prediction and actual solar radiation |
| **delta_rain** | `REAL` | Signed difference between prediction and actual precipitation |
| **abs_error_temp** | `REAL` | Absolute error on temperature |
| **abs_error_pres** | `REAL` | Absolute error on pressure |
| **abs_error_rh** | `REAL` | Absolute error on relative humidity |
| **abs_error_wind** | `REAL` | Absolute error on wind speed |
| **abs_error_solar** | `REAL` | Absolute error on solar radiation |
| **abs_error_rain** | `REAL` | Absolute error on precipitation |
| **perc_error_temp** | `REAL` | Percentage error on temperature |
| **perc_error_pres** | `REAL` | Percentage error on pressure |
| **perc_error_rh** | `REAL` | Percentage error on relative humidity |
| **perc_error_wind** | `REAL` | Percentage error on wind speed |
| **perc_error_solar** | `REAL` | Percentage error on solar radiation |
| **perc_error_rain** | `REAL` | Percentage error on precipitation |

---

### Model: `station_metadata`

**Schema:** `main`  
**Description:** Physical metadata and training configuration parameters for deployment weather stations.

| Column | Data Type | Description |
| :--- | :--- | :--- |
| **station_id** | `TEXT` | Unique station identifier |
| **station_name** | `TEXT` | Human-readable station name |
| **latitude** | `REAL` | Station latitude in decimal degrees |
| **longitude** | `REAL` | Station longitude in decimal degrees |
| **elevation_m** | `REAL` | Station elevation above sea level in meters |
| **min_training_days** | `INTEGER` | Minimum historical days required for model training |
| **retrain_window_days** | `INTEGER` | Rolling training window size in days |
| **updated_at** | `TEXT` | Last metadata update timestamp in UTC |
| **sensor_specs** | `TEXT` | Serialized sensor hardware specifications |

---

## Deploy Target Database (Isolated - Non-Versioned)

> Inspected from isolated deploy target database (`env.deploy_db_file`). Not part of core versioning.

### Deploy Database: `data/waid_deploy.db`

#### Table: `public_forecasts`

Published forecast table in unitless domain naming.

| Column | Type | NotNull | Default | PK | Description |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | NO | - | YES | Forecast target ISO-8601 timestamp in UTC |
| **created_at** | `TEXT` | NO | - | NO | Publication timestamp in UTC |
| **model_version** | `TEXT` | NO | - | YES | Model version identifier |
| **pred_temp** | `REAL` | NO | - | NO | Predicted temperature |
| **pred_rh** | `REAL` | NO | - | NO | Predicted relative humidity |
| **pred_pres** | `REAL` | NO | - | NO | Predicted pressure |
| **pred_wind** | `REAL` | NO | - | NO | Predicted wind speed |
| **pred_rain** | `REAL` | NO | - | NO | Predicted precipitation |
| **pred_solar** | `REAL` | NO | - | NO | Predicted solar radiation |
| **diff_temp** | `REAL` | NO | - | NO | Temperature prediction error |
| **diff_rh** | `REAL` | NO | - | NO | Relative humidity prediction error |
| **diff_pres** | `REAL` | NO | - | NO | Pressure prediction error |
| **diff_wind** | `REAL` | NO | - | NO | Wind speed prediction error |
| **diff_rain** | `REAL` | NO | - | NO | Precipitation prediction error |
| **diff_solar** | `REAL` | NO | - | NO | Solar radiation prediction error |
| **historical_bias_temp** | `REAL` | NO | - | NO | Historical temperature bias baseline |
| **historical_bias_rh** | `REAL` | NO | - | NO | Historical relative humidity bias baseline |
| **historical_bias_pres** | `REAL` | NO | - | NO | Historical pressure bias baseline |
| **historical_bias_wind** | `REAL` | NO | - | NO | Historical wind speed bias baseline |
| **historical_bias_rain** | `REAL` | NO | - | NO | Historical precipitation bias baseline |
| **historical_bias_solar** | `REAL` | NO | - | NO | Historical solar radiation bias baseline |
| **drift_vs_bias_temp** | `REAL` | NO | - | NO | Temperature drift vs historical bias |
| **drift_vs_bias_rh** | `REAL` | NO | - | NO | Relative humidity drift vs historical bias |
| **drift_vs_bias_pres** | `REAL` | NO | - | NO | Pressure drift vs historical bias |
| **drift_vs_bias_wind** | `REAL` | NO | - | NO | Wind speed drift vs historical bias |
| **drift_vs_bias_rain** | `REAL` | NO | - | NO | Precipitation drift vs historical bias |
| **drift_vs_bias_solar** | `REAL` | NO | - | NO | Solar radiation drift vs historical bias |
| **temp_exsrc** | `REAL` | NO | - | NO | EXSRC temperature baseline |
| **rh_exsrc** | `REAL` | NO | - | NO | EXSRC relative humidity baseline |
| **pres_exsrc** | `REAL` | NO | - | NO | EXSRC pressure baseline |
| **wind_exsrc** | `REAL` | NO | - | NO | EXSRC wind speed baseline |
| **rain_exsrc** | `REAL` | NO | - | NO | EXSRC precipitation baseline |
| **solar_exsrc** | `REAL` | NO | - | NO | EXSRC solar radiation baseline |
| **abs_error_temp** | `REAL` | NO | - | NO | Absolute error on temperature |
| **abs_error_rh** | `REAL` | NO | - | NO | Absolute error on relative humidity |
| **abs_error_pres** | `REAL` | NO | - | NO | Absolute error on pressure |
| **abs_error_wind** | `REAL` | NO | - | NO | Absolute error on wind speed |
| **abs_error_rain** | `REAL` | NO | - | NO | Absolute error on precipitation |
| **abs_error_solar** | `REAL` | NO | - | NO | Absolute error on solar radiation |