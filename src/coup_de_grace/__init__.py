from pathlib import Path

from coup_de_grace.config import Config
from coup_de_grace.schools import pipeline as schools
from coup_de_grace.simce import pipeline as simce

PROJECT_ROOT = Path(__file__).resolve().parents[2]

SCHOOLS_DATA_PATH = (
    PROJECT_ROOT
    / "data/raw/schools/l_1161_v1_establecimientos_de_educacion_2026.shp"
)
SIMCE_DATA_PATH = PROJECT_ROOT / "data/raw/simce"
SIMCE_FILES_PATHS = [
    SIMCE_DATA_PATH / f"simce{grade}2025_rbd_final.csv"
    for grade in ("4b", "8b", "2m")
]


def main() -> None:
    config = Config()
    schools.run(
        SCHOOLS_DATA_PATH,
        config.MONGO_URI,
        config.MONGO_DATABASE,
    )
    simce.run(
        SIMCE_FILES_PATHS,
        config.NEO4J_URI,
        config.NEO4J_DATABASE,
    )
