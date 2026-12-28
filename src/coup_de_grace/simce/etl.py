from datetime import datetime
from pathlib import Path

import pandas as pd

from coup_de_grace.shared.etl import is_missing
from coup_de_grace.simce.field_mapper import (
    CANONICAL_NAME_FIELDS,
    SCHOOL_FIELDS,
    CYCLE_FIELDS,
    VERSION_FIELDS,
    GRADE_SUBJECTS,
    SUBJECTS,
    subject_fields,
    RESULT_CLASSIFICATION_FIELDS,
    GROUP_FIELDS,
    STATUS_FIELDS,
    RURALITY_FIELDS,
    REGION_FIELDS,
    PROVINCE_FIELDS,
    COMMUNE_FIELDS,
    DEPARTMENT_FIELDS,
    DEPENDENCY_FIELDS, DEPENDENCY_GROUP_FIELDS,
)
from coup_de_grace.simce.neo4j.repository import Repository


def extract(paths):
    frames = []
    for path in paths:
        path = Path(path)
        frame = pd.read_csv(
            path, sep=";", encoding="latin1", dtype=str,
            keep_default_na=False,
        )
        frame = frame.apply(lambda column: column.str.strip())
        frame["source_filename"] = path.name
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def canonicalize_names(frame):
    canonicalized_frame = frame.copy()
    for code, name in CANONICAL_NAME_FIELDS:
        names = canonicalized_frame.groupby(code)[name].agg(
            lambda values: max(values, key=lambda value: (len(value), value)),
        )
        canonicalized_frame[name] = canonicalized_frame[code].map(names)
    return canonicalized_frame


def convert(value, kind):
    if is_missing(value):
        return None
    match kind:
        case "string":
            return value
        case "int":
            return int(value)
        case "double":
            return float(value.replace(",", "."))
        case "date":
            return datetime.strptime(value, "%Y%m%d").date()
    return None


def map_fields(row, fields):
    properties = {}
    for source, (target, kind) in fields.items():
        value = convert(row[source], kind)
        if value is not None:
            properties[target] = value
    return properties


def transform(row):
    school = map_fields(row, SCHOOL_FIELDS)
    cycle = map_fields(row, CYCLE_FIELDS)
    cycle["id"] = f"{cycle['year']}:{cycle['grade']}"
    record_id = f"{cycle['year']}:{school['rbd']}:{cycle['grade']}"
    version = map_fields(row, VERSION_FIELDS)
    version["id"] = f"{cycle['id']}:{version['code']}:{version['date'].isoformat()}"
    version["source_filename"] = row["source_filename"]
    subjects = []
    for abbreviation in GRADE_SUBJECTS[cycle["grade"]]:
        subject = SUBJECTS[abbreviation].copy()
        result = map_fields(row, subject_fields(abbreviation, cycle["grade"]))
        classifications = {
            target: result.pop(target, None)
            for target, _ in RESULT_CLASSIFICATION_FIELDS.values()
        }
        if result or any(value is not None for value in classifications.values()):
            result["id"] = f"{record_id}:{subject['code']}"
        subjects.append({
            "subject": subject,
            "result": result or None,
            "classifications": classifications,
        })
    return {
        "school": school,
        "record": {"id": record_id},
        "cycle": cycle,
        "group": map_fields(row, GROUP_FIELDS) or None,
        "status": map_fields(row, STATUS_FIELDS),
        "rurality": map_fields(row, RURALITY_FIELDS),
        "region": map_fields(row, REGION_FIELDS),
        "province": map_fields(row, PROVINCE_FIELDS),
        "commune": map_fields(row, COMMUNE_FIELDS),
        "department": map_fields(row, DEPARTMENT_FIELDS),
        "dependency": map_fields(row, DEPENDENCY_FIELDS),
        "dependency_group": map_fields(row, DEPENDENCY_GROUP_FIELDS),
        "version": version,
        "subjects": subjects,
    }


def load(uri, database_name, records):
    with Repository(uri) as repository:
        repository.create_schema(database_name)
        repository.seed_classifications(database_name)
        repository.bulk_upsert(database_name, records)
