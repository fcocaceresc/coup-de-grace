from pathlib import Path

from coup_de_grace.config import Config
from coup_de_grace.schools.pipeline import run

PROJECT_ROOT = Path(__file__).resolve().parents[2]

SCHOOLS_DATA_PATH = (
    PROJECT_ROOT
    / "data/raw/schools/l_1161_v1_establecimientos_de_educacion_2026.shp"
)


def main() -> None:
    config = Config()
    run(SCHOOLS_DATA_PATH, config.MONGO_URI, config.MONGO_DATABASE)
