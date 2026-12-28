from coup_de_grace.simce.field_mapper import CLASSIFICATIONS

NODE_KEYS = {
    "School": "rbd",
    "AssessmentRecord": "id",
    "AssessmentCycle": "id",
    "SocioeconomicGroup": "code",
    "ParticipationStatus": "code",
    "SubjectResult": "id",
    "Subject": "code",
    "Commune": "code",
    "Province": "code",
    "Region": "code",
    "Dependency": "code",
    "DependencyGroup": "code",
    "ProvincialEducationDepartment": "code",
    "DatasetVersion": "id",
    "Rurality": "code",
    "Significance": "code",
    "ScoreReportingReason": "code",
    "DifferenceReportingReason": "code",
}

CONSTRAINTS = tuple(
    f"CREATE CONSTRAINT {label.lower()}_{key}_unique IF NOT EXISTS "
    f"FOR (n:{label}) REQUIRE n.{key} IS UNIQUE"
        for label, key in NODE_KEYS.items()
)

SEED_CLASSIFICATIONS = {
    label: f"""
UNWIND $classifications AS item
MERGE (n:{label} {{code: item.code}})
SET n = item
"""
    for label in CLASSIFICATIONS
}

MATCH_CLASSIFICATIONS = """
UNWIND $records AS row

MATCH (status:ParticipationStatus {code: row.status.code})
MATCH (rurality:Rurality {code: row.rurality.code})
MATCH (dependency:Dependency {code: row.dependency.code})
MATCH (dependencyGroup:DependencyGroup {code: row.dependency_group.code})

OPTIONAL MATCH (gse:SocioeconomicGroup {code: row.group.code})
"""

UPSERT_ASSESSMENT = """
MERGE (school:School {rbd: row.school.rbd})
SET school = row.school

MERGE (record:AssessmentRecord {id: row.record.id})
SET record = row.record

MERGE (cycle:AssessmentCycle {id: row.cycle.id})
SET cycle = row.cycle

MERGE (version:DatasetVersion {id: row.version.id})
SET version = row.version

MERGE (school)-[:HAS_ASSESSMENT_RECORD]->(record)
MERGE (record)-[:IN_CYCLE]->(cycle)
MERGE (record)-[:HAS_PARTICIPATION_STATUS]->(status)
MERGE (record)-[:PUBLISHED_IN]->(version)
"""

UPSERT_GEOGRAPHY = """
MERGE (region:Region {code: row.region.code})
SET region = row.region

MERGE (province:Province {code: row.province.code})
SET province = row.province

MERGE (commune:Commune {code: row.commune.code})
SET commune = row.commune

MERGE (school)-[:LOCATED_IN]->(commune)
MERGE (commune)-[:PART_OF]->(province)
MERGE (province)-[:PART_OF]->(region)
"""

UPSERT_ADMINISTRATION = """
MERGE (department:ProvincialEducationDepartment {
    code: row.department.code
})
SET department = row.department

MERGE (school)-[:UNDER_JURISDICTION_OF]->(department)
MERGE (school)-[:HAS_RURALITY]->(rurality)
MERGE (school)-[:HAS_DEPENDENCY]->(dependency)
MERGE (dependency)-[:BELONGS_TO]->(dependencyGroup)
"""

UPSERT_SOCIOECONOMIC_GROUP = """
FOREACH (groupNode IN CASE
    WHEN gse IS NULL THEN []
    ELSE [gse]
END |
    MERGE (record)-[:IN_GROUP]->(groupNode)
)
"""

UPSERT_SUBJECTS = """
WITH row, record, cycle

UNWIND row.subjects AS entry

MERGE (subject:Subject {code: entry.subject.code})
SET subject = entry.subject

MERGE (cycle)-[:ASSESSES_SUBJECT]->(subject)
"""

MATCH_RESULT_CLASSIFICATIONS = """
WITH record, entry, subject

OPTIONAL MATCH (previousSignificance:Significance {
    code: entry.classifications.previous_significance_code
})

OPTIONAL MATCH (groupSignificance:Significance {
    code: entry.classifications.group_significance_code
})

OPTIONAL MATCH (scoreReason:ScoreReportingReason {
    code: entry.classifications.score_reporting_reason_code
})

OPTIONAL MATCH (differenceReason:DifferenceReportingReason {
    code: entry.classifications.difference_reporting_reason_code
})
"""

UPSERT_SUBJECT_RESULTS = """
FOREACH (resultData IN CASE
    WHEN entry.result IS NULL THEN []
    ELSE [entry.result]
END |
    MERGE (result:SubjectResult {id: resultData.id})
    SET result = resultData

    MERGE (record)-[:HAS_RESULT]->(result)
    MERGE (result)-[:FOR_SUBJECT]->(subject)

    FOREACH (item IN CASE
        WHEN previousSignificance IS NULL THEN []
        ELSE [previousSignificance]
    END |
        MERGE (result)-[:HAS_PREVIOUS_SIGNIFICANCE]->(item)
    )

    FOREACH (item IN CASE
        WHEN groupSignificance IS NULL THEN []
        ELSE [groupSignificance]
    END |
        MERGE (result)-[:HAS_GROUP_SIGNIFICANCE]->(item)
    )

    FOREACH (item IN CASE
        WHEN scoreReason IS NULL THEN []
        ELSE [scoreReason]
    END |
        MERGE (result)-[:HAS_SCORE_REPORTING_REASON]->(item)
    )

    FOREACH (item IN CASE
        WHEN differenceReason IS NULL THEN []
        ELSE [differenceReason]
    END |
        MERGE (result)-[:HAS_DIFFERENCE_REPORTING_REASON]->(item)
    )
)
"""

UPSERT_RECORDS = "\n".join((
    MATCH_CLASSIFICATIONS,
    UPSERT_ASSESSMENT,
    UPSERT_GEOGRAPHY,
    UPSERT_ADMINISTRATION,
    UPSERT_SOCIOECONOMIC_GROUP,
    UPSERT_SUBJECTS,
    MATCH_RESULT_CLASSIFICATIONS,
    UPSERT_SUBJECT_RESULTS,
))
