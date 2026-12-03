# WAID Data Architecture & Models Documentation (SSOT)

> Single Source of Truth defining fixed raw operational structures and dbt transform models.

## Active Table Registry

> **Source Database:** `$WAID_SOURCE/data`

- `[DB-Raw]` `station_records` *(Raw / External Source)*
- `[DB-Raw]` `inference_forecast` *(Raw / External Source)*
- `[DB-Model]` `inference_quality` *(Generated/Managed by dbt)*
- `[DB-Model]` `inference_stats` *(Generated/Managed by dbt)*
- `[DB-Model]` `int_matches_bias` *(Generated/Managed by dbt)*
- `[DB-Raw]` `match_records` *(Raw / External Source)*
- `[DB-Raw]` `ml_model_registry` *(Raw / External Source)*
- `[DB-Model]` `station_metadata` *(Generated/Managed by dbt)*
- `[DB-Model]` `stg_station` *(Generated/Managed by dbt)*
- `[DB-Raw]` `exsrc_records` *(Raw / External Source)*
- `[DB-Model]` `stg_exsrc` *(Generated/Managed by dbt)*

---

## Fixed Raw Operational Tables (SSOT)

> Dedicated specifications for raw operational tables initialized by waid_init.

#### Table: `station_records`

| Column | Type | NotNull | Default | PK |
| :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | NO | - | NO |
| **epoch_timestamp** | `INTEGER` | NO | - | NO |
| **indoor_temperature_c** | `REAL` | NO | - | NO |
| **indoor_humidity** | `REAL` | NO | - | NO |
| **outdoor_temperature_c** | `REAL` | NO | - | NO |
| **outdoor_humidity** | `REAL` | NO | - | NO |
| **dew_point_c** | `REAL` | NO | - | NO |
| **feels_like_c** | `REAL` | NO | - | NO |
| **vpd_kpa** | `REAL` | NO | - | NO |
| **wind_m_s** | `REAL` | NO | - | NO |
| **gust_m_s** | `REAL` | NO | - | NO |
| **wind_direction_deg** | `REAL` | NO | - | NO |
| **abs_pressure_hpa** | `REAL` | NO | - | NO |
| **rel_pressure_hpa** | `REAL` | NO | - | NO |
| **solar_rad_w_m2** | `REAL` | NO | - | NO |
| **uv_index** | `REAL` | NO | - | NO |
| **rain_rate_mm_hr** | `REAL` | NO | - | NO |
| **hourly_rain_mm** | `REAL` | NO | - | NO |
| **event_rain_mm** | `REAL` | NO | - | NO |
| **daily_rain_mm** | `REAL` | NO | - | NO |
| **weekly_rain_mm** | `REAL` | NO | - | NO |
| **monthly_rain_mm** | `REAL` | NO | - | NO |
| **yearly_rain_mm** | `REAL` | NO | - | NO |
| **piezo_rate_mm_hr** | `REAL` | NO | - | NO |
| **piezo_hourly_rain_mm** | `REAL` | NO | - | NO |
| **piezo_event_rain_mm** | `REAL` | NO | - | NO |
| **piezo_daily_rain_mm** | `REAL` | NO | - | NO |
| **piezo_weekly_rain_mm** | `REAL` | NO | - | NO |
| **piezo_monthly_rain_mm** | `REAL` | NO | - | NO |
| **piezo_yearly_rain_mm** | `REAL` | NO | - | NO |

#### Table: `exsrc_records`

| Column | Type | NotNull | Default | PK |
| :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | NO | - | YES |
| **epoch_timestamp** | `INTEGER` | NO | - | NO |
| **temperature_2m_c** | `REAL` | NO | - | NO |
| **dewpoint_2m_c** | `REAL` | NO | - | NO |
| **surface_pressure_hpa** | `REAL` | NO | - | NO |
| **msl_pressure_hpa** | `REAL` | NO | - | NO |
| **wind_u_10m_m_s** | `REAL` | NO | - | NO |
| **wind_v_10m_m_s** | `REAL` | NO | - | NO |
| **solar_rad_w_m2** | `REAL` | NO | - | NO |
| **total_precip_mm** | `REAL` | NO | - | NO |

#### Table: `inference_forecast`

| Column | Type | NotNull | Default | PK |
| :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | NO | - | YES |
| **model_version** | `TEXT` | NO | - | YES |
| **pred_temp** | `REAL` | NO | - | NO |
| **pred_rh** | `REAL` | NO | - | NO |
| **pred_pres** | `REAL` | NO | - | NO |
| **pred_wind** | `REAL` | NO | - | NO |
| **pred_rain** | `REAL` | NO | - | NO |
| **pred_solar** | `REAL` | NO | - | NO |
| **diff_temp** | `REAL` | NO | - | NO |
| **diff_rh** | `REAL` | NO | - | NO |
| **historical_bias_temp** | `REAL` | NO | - | NO |
| **drift_vs_bias** | `REAL` | NO | - | NO |
| **created_at** | `TEXT` | NO | - | NO |
| **diff_pres** | `REAL` | NO | - | NO |
| **diff_wind** | `REAL` | NO | - | NO |
| **diff_solar** | `REAL` | NO | - | NO |
| **diff_rain** | `REAL` | NO | - | NO |
| **historical_bias_rh** | `REAL` | NO | - | NO |
| **historical_bias_pres** | `REAL` | NO | - | NO |
| **historical_bias_wind** | `REAL` | NO | - | NO |
| **historical_bias_solar** | `REAL` | NO | - | NO |
| **historical_bias_rain** | `REAL` | NO | - | NO |
| **drift_vs_bias_temp** | `REAL` | NO | - | NO |
| **drift_vs_bias_rh** | `REAL` | NO | - | NO |
| **drift_vs_bias_pres** | `REAL` | NO | - | NO |
| **drift_vs_bias_wind** | `REAL` | NO | - | NO |
| **drift_vs_bias_solar** | `REAL` | NO | - | NO |
| **drift_vs_bias_rain** | `REAL` | NO | - | NO |
| **ts_window_start** | `TEXT` | NO | - | NO |
| **ts_window_stop** | `TEXT` | NO | - | NO |
| **actual_temp** | `REAL` | NO | - | NO |
| **actual_rh** | `REAL` | NO | - | NO |
| **actual_pres** | `REAL` | NO | - | NO |
| **actual_wind** | `REAL` | NO | - | NO |
| **actual_solar** | `REAL` | NO | - | NO |
| **actual_rain** | `REAL` | NO | - | NO |

#### Table: `match_records`

| Column | Type | NotNull | Default | PK |
| :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | NO | - | NO |
| **temp_exsrc** | `REAL` | NO | - | NO |
| **pres_exsrc** | `REAL` | NO | - | NO |
| **rh_exsrc** | `REAL` | NO | - | NO |
| **wind_exsrc** | `REAL` | NO | - | NO |
| **solar_exsrc** | `REAL` | NO | - | NO |
| **rain_exsrc** | `REAL` | NO | - | NO |
| **temp_stn** | `REAL` | NO | - | NO |
| **pres_stn** | `REAL` | NO | - | NO |
| **rh_stn** | `REAL` | NO | - | NO |
| **wind_stn** | `REAL` | NO | - | NO |
| **solar_stn** | `REAL` | NO | - | NO |
| **rain_stn** | `REAL` | NO | - | NO |

#### Table: `ml_model_registry`

| Column | Type | NotNull | Default | PK |
| :--- | :--- | :--- | :--- | :--- |
| **model_version** | `TEXT` | NO | - | YES |
| **station_id** | `TEXT` | YES | - | NO |
| **trained_at** | `TEXT` | YES | - | NO |
| **last_station_timestamp** | `TEXT` | YES | - | NO |
| **train_samples_count** | `INTEGER` | YES | - | NO |
| **x_scaler_path** | `TEXT` | YES | - | NO |
| **y_scaler_path** | `TEXT` | YES | - | NO |
| **model_path** | `TEXT` | YES | - | NO |
| **metrics_mse** | `REAL` | NO | - | NO |
| **is_active** | `INTEGER` | NO | 1 | NO |


---

## dbt Transform Models Details

### Model: `stg_station`

**Schema:** `main`  
**Description:** 

| Column | Data Type | Description |
| :--- | :--- | :--- |
| **timestamp** | `None` |  |
| **temperature** | `None` |  |
| **pressure_hpa** | `None` |  |
| **humidity** | `None` |  |
| **wind_speed** | `None` |  |
| **solar_radiation** | `None` |  |
| **hourly_rain** | `None` |  |

---

### Model: `int_matches_bias`

**Schema:** `main`  
**Description:** Calculated operational bias between a Weather Station telemetry and EXSRC baseline.

| Column | Data Type | Description |
| :--- | :--- | :--- |
| **timestamp** | `TEXT` | Hourly ISO timestamp (UTC) |
| **station_temp** | `UNKNOWN` |  |
| **exsrc_temp** | `UNKNOWN` |  |
| **bias_temp** | `UNKNOWN` | Temperature bias (Station - EXSRC) in °C |
| **station_pres** | `UNKNOWN` |  |
| **exsrc_pres** | `UNKNOWN` |  |
| **bias_pres** | `UNKNOWN` | Pressure bias (Station - EXSRC) in hPa |
| **station_rh** | `UNKNOWN` |  |
| **exsrc_rh** | `UNKNOWN` |  |
| **bias_rh** | `UNKNOWN` |  |
| **station_wind** | `UNKNOWN` |  |
| **exsrc_wind** | `UNKNOWN` |  |
| **bias_wind** | `UNKNOWN` |  |
| **station_solar** | `UNKNOWN` |  |
| **exsrc_solar** | `UNKNOWN` |  |
| **bias_solar** | `UNKNOWN` |  |
| **station_rain** | `UNKNOWN` |  |
| **exsrc_rain** | `UNKNOWN` |  |
| **bias_rain** | `UNKNOWN` |  |
| **bias_overflow_flag** | `UNKNOWN` |  |

---

### Model: `inference_stats`

**Schema:** `main`  
**Description:** Consensus statistics and uncertainty standard deviations per model version.

| Column | Data Type | Description |
| :--- | :--- | :--- |
| **model_version** | `TEXT` |  |
| **model_version_tag** | `TEXT` |  |
| **avg_temp** | `REAL` |  |
| **std_temp** | `REAL` |  |
| **avg_pres** | `REAL` |  |
| **std_pres** | `REAL` |  |
| **avg_rh** | `REAL` |  |
| **std_rh** | `REAL` |  |
| **avg_wind** | `REAL` |  |
| **std_wind** | `REAL` |  |
| **avg_solar** | `REAL` |  |
| **std_solar** | `REAL` |  |
| **avg_rain** | `REAL` |  |
| **std_rain** | `REAL` |  |

---

### Model: `inference_quality`

**Schema:** `main`  
**Description:** Reconciliation model comparing predictions against actuals and EXSRC reanalysis.

| Column | Data Type | Description |
| :--- | :--- | :--- |
| **timestamp** | `TIMESTAMP` |  |
| **model_version** | `TEXT` |  |
| **pred_temp** | `REAL` |  |
| **pred_pres** | `REAL` |  |
| **pred_rh** | `REAL` |  |
| **pred_wind** | `REAL` |  |
| **pred_solar** | `REAL` |  |
| **pred_rain** | `REAL` |  |
| **actual_temp** | `REAL` |  |
| **actual_pres** | `REAL` |  |
| **actual_rh** | `REAL` |  |
| **actual_wind** | `REAL` |  |
| **actual_solar** | `REAL` |  |
| **actual_rain** | `REAL` |  |
| **temp_exsrc** | `REAL` |  |
| **pres_exsrc** | `REAL` |  |
| **rh_exsrc** | `REAL` |  |
| **wind_exsrc** | `REAL` |  |
| **solar_exsrc** | `REAL` |  |
| **rain_exsrc** | `REAL` |  |
| **delta_temp** | `REAL` |  |
| **delta_pres** | `REAL` |  |
| **delta_rh** | `REAL` |  |
| **delta_wind** | `REAL` |  |
| **delta_solar** | `REAL` |  |
| **delta_rain** | `REAL` |  |
| **abs_error_temp** | `REAL` |  |
| **abs_error_pres** | `REAL` |  |
| **abs_error_rh** | `REAL` |  |
| **abs_error_wind** | `REAL` |  |
| **abs_error_solar** | `REAL` |  |
| **abs_error_rain** | `REAL` |  |
| **perc_error_temp** | `REAL` |  |
| **perc_error_pres** | `REAL` |  |
| **perc_error_rh** | `REAL` |  |
| **perc_error_wind** | `REAL` |  |
| **perc_error_solar** | `REAL` |  |
| **perc_error_rain** | `REAL` |  |

---

### Model: `station_metadata`

**Schema:** `main`  
**Description:** Physical metadata and training parameters for deployment stations.

| Column | Data Type | Description |
| :--- | :--- | :--- |
| **station_id** | `TEXT` |  |
| **station_name** | `TEXT` |  |
| **latitude** | `REAL` |  |
| **longitude** | `REAL` |  |
| **elevation_m** | `REAL` |  |
| **height_above_ground_m** | `REAL` |  |
| **min_training_days** | `INT` |  |
| **retrain_window_days** | `INT` |  |
| **updated_at** | `TIMESTAMP` |  |
| **sensor_specs** | `TEXT` |  |

---

## Physical SQLite Databases & Tables

> Inspected directly from local operational SQLite database files.

---

### Database File: `$WAID_SOURCE/data`

#### Table: `station_records`

| Column | Type | NotNull | Default | PK |
| :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | NO | - | NO |
| **epoch_timestamp** | `INTEGER` | NO | - | NO |
| **indoor_temperature_c** | `REAL` | NO | - | NO |
| **indoor_humidity** | `REAL` | NO | - | NO |
| **outdoor_temperature_c** | `REAL` | NO | - | NO |
| **outdoor_humidity** | `REAL` | NO | - | NO |
| **dew_point_c** | `REAL` | NO | - | NO |
| **feels_like_c** | `REAL` | NO | - | NO |
| **vpd_kpa** | `REAL` | NO | - | NO |
| **wind_m_s** | `REAL` | NO | - | NO |
| **gust_m_s** | `REAL` | NO | - | NO |
| **wind_direction_deg** | `REAL` | NO | - | NO |
| **abs_pressure_hpa** | `REAL` | NO | - | NO |
| **rel_pressure_hpa** | `REAL` | NO | - | NO |
| **solar_rad_w_m2** | `REAL` | NO | - | NO |
| **uv_index** | `REAL` | NO | - | NO |
| **rain_rate_mm_hr** | `REAL` | NO | - | NO |
| **hourly_rain_mm** | `REAL` | NO | - | NO |
| **event_rain_mm** | `REAL` | NO | - | NO |
| **daily_rain_mm** | `REAL` | NO | - | NO |
| **weekly_rain_mm** | `REAL` | NO | - | NO |
| **monthly_rain_mm** | `REAL` | NO | - | NO |
| **yearly_rain_mm** | `REAL` | NO | - | NO |
| **piezo_rate_mm_hr** | `REAL` | NO | - | NO |
| **piezo_hourly_rain_mm** | `REAL` | NO | - | NO |
| **piezo_event_rain_mm** | `REAL` | NO | - | NO |
| **piezo_daily_rain_mm** | `REAL` | NO | - | NO |
| **piezo_weekly_rain_mm** | `REAL` | NO | - | NO |
| **piezo_monthly_rain_mm** | `REAL` | NO | - | NO |
| **piezo_yearly_rain_mm** | `REAL` | NO | - | NO |

#### Table: `inference_forecast`

| Column | Type | NotNull | Default | PK |
| :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | NO | - | YES |
| **model_version** | `TEXT` | NO | - | YES |
| **pred_temp** | `REAL` | NO | - | NO |
| **pred_rh** | `REAL` | NO | - | NO |
| **pred_pres** | `REAL` | NO | - | NO |
| **pred_wind** | `REAL` | NO | - | NO |
| **pred_rain** | `REAL` | NO | - | NO |
| **pred_solar** | `REAL` | NO | - | NO |
| **diff_temp** | `REAL` | NO | - | NO |
| **diff_rh** | `REAL` | NO | - | NO |
| **historical_bias_temp** | `REAL` | NO | - | NO |
| **drift_vs_bias** | `REAL` | NO | - | NO |
| **created_at** | `TEXT` | NO | - | NO |
| **diff_pres** | `REAL` | NO | - | NO |
| **diff_wind** | `REAL` | NO | - | NO |
| **diff_solar** | `REAL` | NO | - | NO |
| **diff_rain** | `REAL` | NO | - | NO |
| **historical_bias_rh** | `REAL` | NO | - | NO |
| **historical_bias_pres** | `REAL` | NO | - | NO |
| **historical_bias_wind** | `REAL` | NO | - | NO |
| **historical_bias_solar** | `REAL` | NO | - | NO |
| **historical_bias_rain** | `REAL` | NO | - | NO |
| **drift_vs_bias_temp** | `REAL` | NO | - | NO |
| **drift_vs_bias_rh** | `REAL` | NO | - | NO |
| **drift_vs_bias_pres** | `REAL` | NO | - | NO |
| **drift_vs_bias_wind** | `REAL` | NO | - | NO |
| **drift_vs_bias_solar** | `REAL` | NO | - | NO |
| **drift_vs_bias_rain** | `REAL` | NO | - | NO |
| **ts_window_start** | `TEXT` | NO | - | NO |
| **ts_window_stop** | `TEXT` | NO | - | NO |
| **actual_temp** | `REAL` | NO | - | NO |
| **actual_rh** | `REAL` | NO | - | NO |
| **actual_pres** | `REAL` | NO | - | NO |
| **actual_wind** | `REAL` | NO | - | NO |
| **actual_solar** | `REAL` | NO | - | NO |
| **actual_rain** | `REAL` | NO | - | NO |

#### Table: `inference_quality`

| Column | Type | NotNull | Default | PK |
| :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | NO | - | NO |
| **model_version** | `TEXT` | NO | - | NO |
| **pred_temp** | `REAL` | NO | - | NO |
| **pred_pres** | `REAL` | NO | - | NO |
| **pred_rh** | `REAL` | NO | - | NO |
| **pred_wind** | `REAL` | NO | - | NO |
| **pred_solar** | `ANY` | NO | - | NO |
| **pred_rain** | `ANY` | NO | - | NO |
| **actual_temp** | `REAL` | NO | - | NO |
| **actual_pres** | `REAL` | NO | - | NO |
| **actual_rh** | `REAL` | NO | - | NO |
| **actual_wind** | `REAL` | NO | - | NO |
| **actual_solar** | `REAL` | NO | - | NO |
| **actual_rain** | `REAL` | NO | - | NO |
| **temp_exsrc** | `ANY` | NO | - | NO |
| **pres_exsrc** | `ANY` | NO | - | NO |
| **rh_exsrc** | `ANY` | NO | - | NO |
| **wind_exsrc** | `ANY` | NO | - | NO |
| **solar_exsrc** | `ANY` | NO | - | NO |
| **rain_exsrc** | `ANY` | NO | - | NO |
| **delta_temp** | `ANY` | NO | - | NO |
| **delta_pres** | `ANY` | NO | - | NO |
| **delta_rh** | `ANY` | NO | - | NO |
| **delta_wind** | `ANY` | NO | - | NO |
| **delta_solar** | `ANY` | NO | - | NO |
| **delta_rain** | `ANY` | NO | - | NO |
| **abs_error_temp** | `ANY` | NO | - | NO |
| **abs_error_pres** | `ANY` | NO | - | NO |
| **abs_error_rh** | `ANY` | NO | - | NO |
| **abs_error_wind** | `ANY` | NO | - | NO |
| **abs_error_solar** | `ANY` | NO | - | NO |
| **abs_error_rain** | `ANY` | NO | - | NO |
| **perc_error_temp** | `ANY` | NO | - | NO |
| **perc_error_pres** | `ANY` | NO | - | NO |
| **perc_error_rh** | `ANY` | NO | - | NO |
| **perc_error_wind** | `ANY` | NO | - | NO |
| **perc_error_solar** | `ANY` | NO | - | NO |
| **perc_error_rain** | `ANY` | NO | - | NO |

#### Table: `inference_stats`

| Column | Type | NotNull | Default | PK |
| :--- | :--- | :--- | :--- | :--- |
| **model_version** | `TEXT` | NO | - | NO |
| **timestamp** | `TEXT` | NO | - | NO |
| **n_votes** | `ANY` | NO | - | NO |
| **consensus_temp** | `ANY` | NO | - | NO |
| **std_temp** | `ANY` | NO | - | NO |
| **consensus_pres** | `ANY` | NO | - | NO |
| **std_pres** | `ANY` | NO | - | NO |
| **consensus_rh** | `ANY` | NO | - | NO |
| **std_rh** | `ANY` | NO | - | NO |
| **consensus_wind** | `ANY` | NO | - | NO |
| **std_wind** | `ANY` | NO | - | NO |
| **consensus_solar** | `ANY` | NO | - | NO |
| **std_solar** | `ANY` | NO | - | NO |
| **consensus_rain** | `ANY` | NO | - | NO |
| **std_rain** | `ANY` | NO | - | NO |

#### Table: `int_matches_bias`

| Column | Type | NotNull | Default | PK |
| :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | NO | - | NO |
| **station_temp** | `ANY` | NO | - | NO |
| **exsrc_temp** | `ANY` | NO | - | NO |
| **bias_temp** | `ANY` | NO | - | NO |
| **station_pres** | `ANY` | NO | - | NO |
| **exsrc_pres** | `ANY` | NO | - | NO |
| **bias_pres** | `ANY` | NO | - | NO |
| **station_rh** | `ANY` | NO | - | NO |
| **exsrc_rh** | `ANY` | NO | - | NO |
| **bias_rh** | `ANY` | NO | - | NO |
| **station_wind** | `ANY` | NO | - | NO |
| **exsrc_wind** | `ANY` | NO | - | NO |
| **bias_wind** | `ANY` | NO | - | NO |
| **station_solar** | `ANY` | NO | - | NO |
| **exsrc_solar** | `ANY` | NO | - | NO |
| **bias_solar** | `ANY` | NO | - | NO |
| **station_rain** | `ANY` | NO | - | NO |
| **exsrc_rain** | `ANY` | NO | - | NO |
| **bias_rain** | `ANY` | NO | - | NO |
| **bias_overflow_flag** | `ANY` | NO | - | NO |

#### Table: `match_records`

| Column | Type | NotNull | Default | PK |
| :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | NO | - | NO |
| **temp_exsrc** | `REAL` | NO | - | NO |
| **pres_exsrc** | `REAL` | NO | - | NO |
| **rh_exsrc** | `REAL` | NO | - | NO |
| **wind_exsrc** | `REAL` | NO | - | NO |
| **solar_exsrc** | `REAL` | NO | - | NO |
| **rain_exsrc** | `REAL` | NO | - | NO |
| **temp_stn** | `REAL` | NO | - | NO |
| **pres_stn** | `REAL` | NO | - | NO |
| **rh_stn** | `REAL` | NO | - | NO |
| **wind_stn** | `REAL` | NO | - | NO |
| **solar_stn** | `REAL` | NO | - | NO |
| **rain_stn** | `REAL` | NO | - | NO |

#### Table: `ml_model_registry`

| Column | Type | NotNull | Default | PK |
| :--- | :--- | :--- | :--- | :--- |
| **model_version** | `TEXT` | NO | - | YES |
| **station_id** | `TEXT` | YES | - | NO |
| **trained_at** | `TEXT` | YES | - | NO |
| **last_station_timestamp** | `TEXT` | YES | - | NO |
| **train_samples_count** | `INTEGER` | YES | - | NO |
| **x_scaler_path** | `TEXT` | YES | - | NO |
| **y_scaler_path** | `TEXT` | YES | - | NO |
| **model_path** | `TEXT` | YES | - | NO |
| **metrics_mse** | `REAL` | NO | - | NO |
| **is_active** | `INTEGER` | NO | 1 | NO |

#### Table: `station_metadata`

| Column | Type | NotNull | Default | PK |
| :--- | :--- | :--- | :--- | :--- |
| **station_id** | `ANY` | NO | - | NO |
| **station_name** | `ANY` | NO | - | NO |
| **latitude** | `REAL` | NO | - | NO |
| **longitude** | `REAL` | NO | - | NO |
| **elevation_m** | `ANY` | NO | - | NO |
| **height_above_ground_m** | `ANY` | NO | - | NO |
| **min_training_days** | `INT` | NO | - | NO |
| **retrain_window_days** | `INT` | NO | - | NO |
| **updated_at** | `ANY` | NO | - | NO |
| **sensor_specs** | `TEXT` | NO | - | NO |

#### Table: `stg_station`

| Column | Type | NotNull | Default | PK |
| :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | NO | - | NO |
| **temperature** | `REAL` | NO | - | NO |
| **humidity** | `REAL` | NO | - | NO |
| **pressure_hpa** | `REAL` | NO | - | NO |
| **wind_speed** | `REAL` | NO | - | NO |
| **solar_radiation** | `REAL` | NO | - | NO |
| **hourly_rain** | `REAL` | NO | - | NO |

### Model: `stg_exsrc`

**Schema:** `main`  
**Description:** Staged and type-cast weather model derived from raw EXSRC records.

| Column | Data Type | Description |
| :--- | :--- | :--- |
| **timestamp** | `TEXT` | Hourly ISO timestamp (UTC) |
| **temperature** | `REAL` | 2m air temperature in °C |
| **dewpoint_c** | `REAL` | 2m dewpoint temperature in °C |
| **pressure_hpa** | `REAL` | Surface pressure in hPa |
| **wind_u_10m** | `REAL` | 10m eastward wind component in m/s |
| **wind_v_10m** | `REAL` | 10m northward wind component in m/s |
| **solar_radiation** | `REAL` | Surface solar radiation in W/m² |
| **hourly_rain** | `REAL` | Hourly precipitation in mm |

---

## Deploy Target Database (Isolated - Non-Versioned)

> Inspected from isolated deploy target database (`env.deploy_db_file`). Not part of core versioning.

---

### Deploy Database: `data/waid_deploy.db`

#### Table: `public_forecasts`

| Column | Type | NotNull | Default | PK |
| :--- | :--- | :--- | :--- | :--- |
| **timestamp** | `TEXT` | NO | - | YES |
| **created_at** | `TEXT` | NO | - | NO |
| **model_version** | `TEXT` | NO | - | YES |
| **pred_temp** | `REAL` | NO | - | NO |
| **pred_rh** | `REAL` | NO | - | NO |
| **pred_pres** | `REAL` | NO | - | NO |
| **pred_wind** | `REAL` | NO | - | NO |
| **pred_rain** | `REAL` | NO | - | NO |
| **pred_solar** | `REAL` | NO | - | NO |
| **diff_temp** | `REAL` | NO | - | NO |
| **diff_rh** | `REAL` | NO | - | NO |
| **diff_pres** | `REAL` | NO | - | NO |
| **diff_wind** | `REAL` | NO | - | NO |
| **diff_rain** | `REAL` | NO | - | NO |
| **diff_solar** | `REAL` | NO | - | NO |
| **historical_bias_temp** | `REAL` | NO | - | NO |
| **historical_bias_rh** | `REAL` | NO | - | NO |
| **historical_bias_pres** | `REAL` | NO | - | NO |
| **historical_bias_wind** | `REAL` | NO | - | NO |
| **historical_bias_rain** | `REAL` | NO | - | NO |
| **historical_bias_solar** | `REAL` | NO | - | NO |
| **drift_vs_bias_temp** | `REAL` | NO | - | NO |
| **drift_vs_bias_rh** | `REAL` | NO | - | NO |
| **drift_vs_bias_pres** | `REAL` | NO | - | NO |
| **drift_vs_bias_wind** | `REAL` | NO | - | NO |
| **drift_vs_bias_rain** | `REAL` | NO | - | NO |
| **drift_vs_bias_solar** | `REAL` | NO | - | NO |
| **temp_exsrc** | `REAL` | NO | - | NO |
| **rh_exsrc** | `REAL` | NO | - | NO |
| **pres_exsrc** | `REAL` | NO | - | NO |
| **wind_exsrc** | `REAL` | NO | - | NO |
| **rain_exsrc** | `REAL` | NO | - | NO |
| **solar_exsrc** | `REAL` | NO | - | NO |
| **abs_error_temp** | `REAL` | NO | - | NO |
| **abs_error_rh** | `REAL` | NO | - | NO |
| **abs_error_pres** | `REAL` | NO | - | NO |
| **abs_error_wind** | `REAL` | NO | - | NO |
| **abs_error_rain** | `REAL` | NO | - | NO |
| **abs_error_solar** | `REAL` | NO | - | NO |

---

