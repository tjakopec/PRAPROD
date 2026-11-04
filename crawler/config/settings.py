# =========================================================================
# KONFIGURACIJA CRAWLER-A
# =========================================================================

DB_CONFIG = "postgresql://user:pass@localhost:5432/baza"

SAVE_RESOURCES_LOCALLY = True  # True = sprema na disk, False = samo telemetrija
RESOURCE_STORAGE_DIR = "/home/ffos/praprod_data/resources"  # Lokalna mapa za pohranu resursa (ako je SAVE_RESOURCES_LOCALLY=True)
MAX_FILE_SIZE_BYTES = 100 * 1024 * 1024  # 100 MB limit