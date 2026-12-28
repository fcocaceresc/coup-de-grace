from neo4j import GraphDatabase

from coup_de_grace.simce.field_mapper import CLASSIFICATIONS
from coup_de_grace.simce.neo4j.schema import (
    CONSTRAINTS,
    SEED_CLASSIFICATIONS,
    UPSERT_RECORDS,
)


class Repository:
    def __init__(self, uri):
        self.driver = GraphDatabase.driver(uri, auth=None)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.driver.close()

    def create_schema(self, database_name):
        with self.driver.session(database=database_name) as session:
            for constraint in CONSTRAINTS:
                session.run(constraint).consume()

    def seed_classifications(self, database_name):
        with self.driver.session(database=database_name) as session:
            for label, definitions in CLASSIFICATIONS.items():
                classifications = [
                    {"code": code, "description": description}
                    for code, description in definitions.items()
                ]
                session.run(
                    SEED_CLASSIFICATIONS[label], classifications=classifications,
                ).consume()

    def bulk_upsert(self, database_name, records, batch_size=1000):
        with self.driver.session(database=database_name) as session:
            for start in range(0, len(records), batch_size):
                batch = records[start:start + batch_size]
                session.run(UPSERT_RECORDS, records=batch).consume()
