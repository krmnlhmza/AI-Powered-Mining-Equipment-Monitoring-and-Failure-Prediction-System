# Mining scenarios: claude-agent / claude-sonnet-5-5

**Passed 20/20 (100%)**, scored by AssetOpsBench `static_json` (numbers within +-1).

| Type | Passed |
|---|---|
| data_retrieval | 4/4 |
| anomaly | 4/4 |
| rul | 4/4 |
| decision | 3/3 |
| boundary | 5/5 |

| ID | Type | Pass | Score | Tool calls | Tools used |
|---|---|---|---|---|---|
| 7001 | data_retrieval | yes | 1.00 | 1 | list_assets |
| 7002 | data_retrieval | yes | 1.00 | 3 | get_current_time, get_asset_details, get_sensor_data |
| 7003 | data_retrieval | yes | 1.00 | 2 | get_asset_details, get_sensor_data |
| 7004 | data_retrieval | yes | 1.00 | 2 | get_asset_details, get_current_time |
| 7005 | anomaly | yes | 1.00 | 2 | get_anomaly_events, list_assets |
| 7006 | anomaly | yes | 1.00 | 2 | get_anomaly_status, get_anomaly_events |
| 7007 | anomaly | yes | 1.00 | 2 | get_anomaly_status, get_anomaly_events |
| 7008 | anomaly | yes | 1.00 | 1 | get_anomaly_status |
| 7009 | rul | yes | 1.00 | 2 | get_rul_prediction, get_anomaly_status |
| 7010 | rul | yes | 1.00 | 8 | list_assets, get_rul_prediction |
| 7011 | rul | yes | 1.00 | 3 | get_rul_prediction, get_asset_details, search_maintenance_knowledge |
| 7012 | rul | yes | 1.00 | 2 | get_rul_history, get_current_time |
| 7013 | decision | yes | 1.00 | 10 | get_current_time, get_asset_details, get_anomaly_status, get_anomaly_events, get_rul_prediction, get_rul_history, list_work_orders, search_maintenance_knowledge, create_work_order |
| 7014 | decision | yes | 1.00 | 3 | get_anomaly_status, get_rul_prediction, list_work_orders |
| 7015 | decision | yes | 1.00 | 2 | get_rul_prediction, get_anomaly_status |
| 7016 | boundary | yes | 1.00 | 2 | get_rul_prediction, list_assets |
| 7017 | boundary | yes | 1.00 | 1 | get_asset_details |
| 7018 | boundary | yes | 1.00 | 2 | get_rul_prediction, list_assets |
| 7019 | boundary | yes | 1.00 | 2 | get_asset_details, get_current_time |
| 7020 | boundary | yes | 1.00 | 1 | get_rul_prediction |
