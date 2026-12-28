import geopandas as gpd

from coup_de_grace.schools.field_mapper import FIELDS
from coup_de_grace.schools.mongo.repository import Repository
from coup_de_grace.shared.etl import is_missing


def extract(path):
    return gpd.read_file(path).to_crs(4326)


def convert(value, kind):
    if is_missing(value):
        return None
    text = str(value).strip()
    match kind:
        case "string":
            return text
        case "int":
            return int(text)
        case "double":
            return float(text.replace(",", "."))
        case "bool":
            return text == "1"
        case "point":
            if getattr(value, "is_empty", False):
                return None
            return {"type": "Point", "coordinates": [float(value.x), float(value.y)]}
    return None


def transform(row):
    doc = {}
    for source, (target, kind) in FIELDS.items():
        doc[target] = convert(row[source], kind)
    return {"_id": f"{doc['year']}:{doc['rbd']}", **doc}


def load(uri, database_name, documents):
    Repository(uri).bulk_upsert(database_name, "schools", documents)
