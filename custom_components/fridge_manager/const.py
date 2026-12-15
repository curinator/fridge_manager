"""Constantes Fridge Manager."""

DOMAIN = "fridge_manager"
STORAGE_KEY = f"{DOMAIN}.inventory"
STORAGE_VERSION = 1
SIGNAL_UPDATED = f"{DOMAIN}_updated"
CONF_THRESHOLD_DAYS = "threshold_days"
DEFAULT_THRESHOLD_DAYS = 7
VERSION = "0.1.0"  # doit égaler manifest.json (vérifié par tests/test_inventory.py) ; sert au cache-busting du panneau
PANEL_URL_PATH = "fridge-manager"
STATIC_URL = "/fridge_manager_static"
OFF_DB_FILE = "fridge_manager_off.db"  # dans /config (inclus dans les sauvegardes HA : ~300 Mo)
OFF_MAX_AGE_DAYS = 7
