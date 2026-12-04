"""Backend settings for the production host (192.168.100.69).

Edit the values here and restart `hcdmap-backend`. The production service sets no
environment variables. `start.py` (local development) and docker-compose override some
of them with `HCDMAP_*` environment variables (e.g. a local SQLite database).
"""

STORE_ID = "store-001"

# MariaDB on .69; the password is URL-encoded (%5B = "[", %29 = ")").
DB_URL = "mysql+pymysql://pma:fJ6Ha%5B61K0aP%2948w@127.0.0.1:3306/hcdmap"

# MQTT broker (Mosquitto on .69)
MQTT_HOST = "192.168.100.69"
MQTT_PORT = 1883
MQTT_USERNAME = "HC-A2"
MQTT_PASSWORD = "Hc80636855"

# HTTP API (nginx proxies /api here)
HTTP_HOST = "127.0.0.1"
HTTP_PORT = 8100
# Bearer token the fusion server and Pis use for /api/ingest; must equal the server's
# BACKEND_SERVICE_TOKEN.
SERVICE_TOKEN = "YFFhWxIuqSmjtjZQ7e4pbRCL8qg9W4hej-jNfBmwDlc"
# Comma-separated origins allowed to call the API from a browser.
CORS_ORIGINS = "http://192.168.100.69"

# Local storage (relative to the backend working directory)
FLOORPLAN_DIR = "data/floorplans"
CAMERA_SNAPSHOT_DIR = "data/camera-snapshots"

# System log
LOG_RETENTION_DAYS = 7
LOG_MQTT = True
