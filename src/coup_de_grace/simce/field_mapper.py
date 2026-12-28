CANONICAL_NAME_FIELDS = (
    ("rbd", "nom_rbd"),
    ("cod_reg_rbd", "nom_reg_rbd"),
    ("cod_pro_rbd", "nom_pro_rbd"),
    ("cod_com_rbd", "nom_com_rbd"),
    ("cod_deprov_rbd", "nom_deprov_rbd"),
)

SCHOOL_FIELDS = {
    "rbd": ("rbd", "int"),
    "dvrbd": ("rbd_check_digit", "string"),
    "nom_rbd": ("name", "string"),
}

CYCLE_FIELDS = {
    "agno": ("year", "int"),
    "grado": ("grade", "string"),
}

VERSION_FIELDS = {
    "codigo_bbdd": ("code", "string"),
    "fecha_bbdd": ("date", "date"),
}

GRADE_SUBJECTS = {
    "4b": ("lect", "mate"),
    "8b": ("lect", "mate", "hist"),
    "2m": ("lect", "mate"),
}

SUBJECTS = {
    "lect": {"code": "lect", "name": "Reading"},
    "mate": {"code": "mate", "name": "Mathematics"},
    "hist": {"code": "hist", "name": "History"},
}

RESULT_FIELDS = {
    "nalu": ("assessed_students", "int"),
    "prom": ("average_score", "double"),
    "dif": ("previous_score_difference", "double"),
    "difgru": ("group_score_difference", "double"),
}

RESULT_CLASSIFICATION_FIELDS = {
    "sigdif": ("previous_significance_code", "string"),
    "siggru": ("group_significance_code", "string"),
    "marca": ("score_reporting_reason_code", "string"),
    "marcadif": ("difference_reporting_reason_code", "string"),
}

ACHIEVEMENT_FIELDS = {
    "palu_eda_ins": ("insufficient_percentage", "double"),
    "palu_eda_ele": ("elementary_percentage", "double"),
    "palu_eda_ade": ("adequate_percentage", "double"),
}

GROUP_FIELDS = {"cod_grupo": ("code", "string")}

STATUS_FIELDS = {"noaplica": ("code", "string")}

RURALITY_FIELDS = {"cod_rural_rbd": ("code", "string")}

REGION_FIELDS = {
    "cod_reg_rbd": ("code", "string"),
    "nom_reg_rbd": ("name", "string"),
}

PROVINCE_FIELDS = {
    "cod_pro_rbd": ("code", "string"),
    "nom_pro_rbd": ("name", "string"),
}

COMMUNE_FIELDS = {
    "cod_com_rbd": ("code", "string"),
    "nom_com_rbd": ("name", "string"),
}

DEPARTMENT_FIELDS = {
    "cod_deprov_rbd": ("code", "string"),
    "nom_deprov_rbd": ("name", "string"),
}
DEPENDENCY_FIELDS = {"cod_depe1": ("code", "string")}

DEPENDENCY_GROUP_FIELDS = {"cod_depe2": ("code", "string")}

DEPENDENCIES = {
    "1": "Municipal Corporación",
    "2": "Municipal DAEM",
    "3": "Particular subvencionado",
    "4": "Particular pagado",
    "5": "Corporación de administración delegada",
    "6": "Servicio Local de Educación",
}

DEPENDENCY_GROUPS = {
    "1": "Municipal",
    "2": "Particular subvencionado",
    "3": "Particular pagado",
    "4": "Servicio Local de Educación",
}

SOCIOECONOMIC_GROUPS = {
    "1": "Bajo",
    "2": "Medio bajo",
    "3": "Medio",
    "4": "Medio alto",
    "5": "Alto",
}

RURALITIES = {
    "1": "Urbano",
    "2": "Rural",
}

SIGNIFICANCES = {
    "1": "Diferencia positiva y estadísticamente significativa",
    "0": "Diferencia estadísticamente NO significativa",
    "-1": "Diferencia negativa y estadísticamente significativa",
}

SCORE_REPORTING_REASONS = {
    "1": "No es posible reportar resultados, porque la cantidad de estudiantes "
         "evaluados es insuficiente. (6 o menos)",
    "2": "Por causas ajenas a la Agencia, los resultados no son representativos del "
         "desempeño de los estudiantes",
    "3": "Por causas ajenas al establecimiento, los resultados no son representativos "
         "del desempeño de los estudiantes",
    "4": "La aplicación de la prueba extendida no permite evaluar esta asignatura.",
}

DIFFERENCE_REPORTING_REASONS = {
    "1": "No es posible reportar esta información porque en una o en ambas "
         "aplicaciones comparadas no hubo resultados o estos no permiten una "
         "comparación válida. (irregularidad o baja asistencia)",
    "2": "No es posible comparar resultados, porque la cantidad de estudiantes "
         "evaluados es insuficiente o el establecimiento no presenta resultados por "
         "género en uno o más años de aplicación. (menosde 6 estudiantes)",
}

PARTICIPATION_STATUSES = {
    "0": "Establecimientos rindieron Simce",
    "1": "En su totalidad ausentes y sin material aplicado",
    "2": "En su totalidad estudiantes integrados (NEEP)",
    "3": "En su totalidad ausentes y que se encuentran con algún cuestionario "
         "aplicado (alumnos y/o padres)",
    "4": "En su totalidad estudiantes renuncian a responder",
    "5": "Establecimientos en paro",
    "6": "Con pérdida total de material en la aplicación",
    "7": "Comunidad educativa se niega a rendir",
}

CLASSIFICATIONS = {
    "Dependency": DEPENDENCIES,
    "DependencyGroup": DEPENDENCY_GROUPS,
    "SocioeconomicGroup": SOCIOECONOMIC_GROUPS,
    "Rurality": RURALITIES,
    "Significance": SIGNIFICANCES,
    "ScoreReportingReason": SCORE_REPORTING_REASONS,
    "DifferenceReportingReason": DIFFERENCE_REPORTING_REASONS,
    "ParticipationStatus": PARTICIPATION_STATUSES,
}


def subject_fields(subject, grade):
    fields = RESULT_FIELDS | RESULT_CLASSIFICATION_FIELDS
    if subject != "hist":
        fields |= ACHIEVEMENT_FIELDS
    return {
        f"{prefix}_{subject}{grade}_rbd": target
        for prefix, target in fields.items()
    }
