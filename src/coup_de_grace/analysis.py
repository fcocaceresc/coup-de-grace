import json
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import plotly.express as px
from IPython.display import display
from neo4j import GraphDatabase
from pymongo import GEOSPHERE, MongoClient

from coup_de_grace.config import Config

EVALUACION = ["grado", "asignatura"]
CLAVE = ["rbd", "year", *EVALUACION]
GRADOS = {"4b": "4° básico", "8b": "8° básico", "2m": "2° medio"}
ASIGNATURAS = {"lect": "Lenguaje", "mate": "Matemática", "hist": "Historia"}
GSE = {"1": "Bajo", "2": "Medio bajo", "3": "Medio", "4": "Medio alto", "5": "Alto"}
DEPENDENCIA = {
    "1": "Municipal Corporación",
    "2": "Municipal DAEM",
    "3": "Particular subvencionado",
    "4": "Particular pagado",
    "5": "Administración delegada",
    "6": "SLEP",
}
RURALIDAD = {"1": "Urbano", "2": "Rural"}
ESTADOS = ["No participa", "Puntaje restringido", "Válido"]
ESTRATEGIAS = [
    "Evaluación",
    "+ GSE",
    "+ Dependencia",
    "+ Ruralidad",
    "+ Región",
    "+ Provincia",
    "+ Comuna",
]
ORDEN_CONCENTRACION = ["0", "1–5", "6–15", "16–30", "Más de 30"]
ORDEN_TAMANO = ["Hasta 200", "201–500", "501–1000", "Más de 1000"]

_EVALUACIONES = """
MATCH (s:School)-[:HAS_ASSESSMENT_RECORD]->(a:AssessmentRecord)
      -[:IN_CYCLE]->(c:AssessmentCycle {year: $year})
MATCH (c)-[:ASSESSES_SUBJECT]->(u:Subject)
OPTIONAL MATCH (a)-[:HAS_RESULT]->(r:SubjectResult)-[:FOR_SUBJECT]->(u)
OPTIONAL MATCH (a)-[:HAS_PARTICIPATION_STATUS]->(e:ParticipationStatus)
OPTIONAL MATCH (r)-[:HAS_SCORE_REPORTING_REASON]->(m:ScoreReportingReason)
"""

CONSULTA_CALIDAD_SIMCE = (
    _EVALUACIONES + """
                    WITH c.grade AS grado, u.code AS asignatura,
     CASE WHEN e.code IS NULL OR e.code <> '0' THEN 'No participa'
          WHEN m.code IS NOT NULL THEN 'Puntaje restringido'
          ELSE 'Válido' END AS estado
WITH grado, asignatura,
     count(CASE WHEN estado = 'No participa' THEN 1 END) AS ausentes,
     count(CASE WHEN estado = 'Puntaje restringido' THEN 1 END) AS restringidos,
     count(CASE WHEN estado = 'Válido' THEN 1 END) AS validos,
     count(*) AS total
RETURN collect({grado: grado, asignatura: asignatura, ausentes: ausentes,
                restringidos: restringidos, validos: validos, total: total}) AS 
                evaluaciones,
       [sum(ausentes), sum(restringidos), sum(validos)] AS totales
                    """
)

_VALIDOS = (
    _EVALUACIONES + """
WITH s, a, c, u, r WHERE e.code = '0' AND m.code IS NULL
"""
)

_CONTEXTO = (
    _VALIDOS + """
MATCH (a)-[:IN_GROUP]->(g:SocioeconomicGroup)
MATCH (s)-[:HAS_DEPENDENCY]->(d:Dependency)
MATCH (s)-[:HAS_RURALITY]->(ru:Rurality)
MATCH (s)-[:LOCATED_IN]->(co:Commune)-[:PART_OF]->(p:Province)-[:PART_OF]->(re:Region)
WHERE g.code IN ['1','2','3','4','5'] AND d.code IN ['1','2','3','4','5','6']
  AND ru.code IN ['1','2'] AND co.code IS NOT NULL AND p.code IS NOT NULL
  AND re.code IS NOT NULL
"""
)

_ESTADISTICAS = """
     count(*) AS escuelas, avg(r.average_score) AS media,
     percentileCont(r.average_score, 0.5) AS mediana,
     CASE WHEN count(r.average_score) > 1 THEN stDev(r.average_score) END AS desviacion,
     min(r.average_score) AS minimo, max(r.average_score) AS maximo,
     percentileCont(r.average_score, 0.25) AS p25,
     percentileCont(r.average_score, 0.75) AS p75
"""
_COLUMNAS_ESTADISTICAS = (
    "escuelas, media, mediana, desviacion, minimo, maximo, p25, p75, p75 - p25 AS iqr"
)

CONSULTA_VARIACION_ACADEMICA = (
    _VALIDOS + """
WITH c.grade AS grado, u.code AS asignatura,
""" + _ESTADISTICAS + "RETURN grado, asignatura, " + _COLUMNAS_ESTADISTICAS
)

CONSULTA_DISTRIBUCION_PUNTAJES = (
    _VALIDOS + """
RETURN c.grade AS grado, u.code AS asignatura, r.average_score AS puntaje
"""
)

CONSULTA_RESUMEN_CONTEXTO = (
    _CONTEXTO + """
UNWIND [{campo:'gse', codigo:g.code}, {campo:'dependencia', codigo:d.code},
        {campo:'ruralidad', codigo:ru.code}] AS atributo
WITH c.grade AS grado, u.code AS asignatura, atributo.campo AS campo,
     atributo.codigo AS codigo,
""" + _ESTADISTICAS + "RETURN grado, asignatura, campo, codigo, "
                      "" + _COLUMNAS_ESTADISTICAS
)

CONSULTA_DISTRIBUCION_CONTEXTO = (
    _CONTEXTO + """
RETURN c.grade AS grado, u.code AS asignatura, r.average_score AS puntaje,
       g.code AS gse, d.code AS dependencia, ru.code AS ruralidad
"""
)

CONSULTA_GSE_RURALIDAD = (
    _CONTEXTO + """
WITH c.grade AS grado, u.code AS asignatura, g.code AS gse, ru.code AS ruralidad,
""" + _ESTADISTICAS + "RETURN grado, asignatura, gse, ruralidad, "
                      "" + _COLUMNAS_ESTADISTICAS + ", escuelas >= 5 AS mostrar"
)

CONSULTA_TERRITORIO = """
MATCH (s:School)-[:HAS_ASSESSMENT_RECORD]->(a:AssessmentRecord)
      -[:IN_CYCLE]->(c:AssessmentCycle {year:$year})
MATCH (a)-[:HAS_RESULT]->(r:SubjectResult)-[:FOR_SUBJECT]->(u:Subject)
MATCH (a)-[:HAS_PARTICIPATION_STATUS]->(:ParticipationStatus {code:'0'})
MATCH (s)-[:LOCATED_IN]->(co:Commune)-[:PART_OF]->(p:Province)-[:PART_OF]->(re:Region)
WHERE r.average_score IS NOT NULL AND NOT EXISTS { MATCH (r)-[
:HAS_SCORE_REPORTING_REASON]->() }
UNWIND [{nivel:'region', territorio:re}, {nivel:'provincia', territorio:p},
        {nivel:'comuna', territorio:co}] AS t
WITH c, u, t.nivel AS nivel, t.territorio AS territorio, r
RETURN c.grade AS grado, u.code AS asignatura, nivel, territorio.code AS codigo,
       territorio.name AS nombre, count(r) AS escuelas, avg(r.average_score) AS media,
       percentileCont(r.average_score,0.5) AS mediana, stDev(r.average_score) AS 
       desviacion,
       percentileCont(r.average_score,0.75)-percentileCont(r.average_score,0.25) AS iqr,
       nivel = 'region' AND count(r) >= $minimo AS mostrar
"""

_POBLACION_PARES = """
MATCH (s:School)-[:HAS_ASSESSMENT_RECORD]->(a:AssessmentRecord)
      -[:IN_CYCLE]->(c:AssessmentCycle {year:$year})
MATCH (a)-[:HAS_RESULT]->(r:SubjectResult)-[:FOR_SUBJECT]->(u:Subject)
MATCH (a)-[:HAS_PARTICIPATION_STATUS]->(:ParticipationStatus {code:'0'})
MATCH (a)-[:IN_GROUP]->(g:SocioeconomicGroup)
MATCH (s)-[:HAS_DEPENDENCY]->(d:Dependency)
MATCH (s)-[:HAS_RURALITY]->(ru:Rurality)
MATCH (s)-[:LOCATED_IN]->(co:Commune)-[:PART_OF]->(p:Province)-[:PART_OF]->(re:Region)
WHERE r.average_score IS NOT NULL AND NOT EXISTS { MATCH (r)-[
:HAS_SCORE_REPORTING_REASON]->() }
  AND g.code IN ['1','2','3','4','5'] AND d.code IN ['1','2','3','4','5','6']
  AND ru.code IN ['1','2']
"""

_REFERENCIAS = """
               WITH c,
                    u,
                    orden,
                    nodos,
                    collect({rbd:s.rbd, puntaje:r.average_score})
                        AS miembros, sum (r.average_score) AS suma, count (r) - 1 AS
                   pares
                   UNWIND miembros AS miembro
               WITH c, u, orden, nodos, miembro.rbd AS rbd, pares, miembro.puntaje AS
                   puntaje, CASE WHEN pares > 0 THEN (suma - miembro.puntaje) /
                   toFloat(pares)
               END
               AS media_pares \
               """

CONSULTA_COMPARACION_CONTEXTUAL = (
    _POBLACION_PARES + """
UNWIND range(0, 6) AS orden
WITH c, u, s, r, orden,
     [[], [g], [g,d], [g,d,ru], [g,d,ru,re], [g,d,ru,p], [g,d,ru,co]][orden] AS nodos
""" + _REFERENCIAS + """
WITH c, u, rbd,
     max(CASE WHEN orden = 6 AND pares >= $minimo THEN 1 ELSE 0 END) AS comun,
     collect({orden:orden, pares:pares, diferencia:abs(puntaje-media_pares)}) AS 
     estrategias
UNWIND estrategias AS estrategia
WITH c.grade AS grado, u.code AS asignatura, estrategia.orden AS orden,
     count(*) AS total, count(CASE WHEN estrategia.pares >= $minimo THEN 1 END) AS 
     cubiertas,
     sum(comun) AS n_comun,
     percentileCont(CASE WHEN comun = 1 THEN estrategia.diferencia END, 0.5) AS 
     mediana_diferencia
WITH *, toFloat(cubiertas) / total AS cobertura
RETURN grado, asignatura, orden, $estrategias[orden] AS estrategia, total, cubiertas,
       cobertura, 100 * cobertura AS cobertura_pct,
       CASE WHEN n_comun > 0 THEN n_comun END AS n_comun, mediana_diferencia
ORDER BY grado, asignatura, orden
"""
)

_PROVINCIALES = (
    _POBLACION_PARES + """
WITH s, r, c, u, 5 AS orden, [g,d,ru,p] AS nodos
""" + _REFERENCIAS + """
WHERE pares >= $minimo
WITH *, puntaje - media_pares AS diferencia
"""
)

CONSULTA_PARES_PROVINCIALES = (
    _PROVINCIALES + """
RETURN rbd, c.year AS year, c.grade AS grado, u.code AS asignatura,
       reduce(id = c.grade + '|' + u.code + '|5', nodo IN nodos | id + '|' + 
       nodo.code) AS grupo,
       pares, media_pares, diferencia, abs(diferencia) AS diferencia_absoluta
"""
)

CONSULTA_VARIACION_RESTANTE = (
    _PROVINCIALES + """
RETURN c.grade AS grado, u.code AS asignatura, count(*) AS escuelas,
       percentileCont(abs(diferencia), 0.5) AS mediana,
       100.0 * avg(CASE WHEN abs(diferencia) > 20 THEN 1.0 ELSE 0.0 END) AS sobre_20_pct
ORDER BY grado, asignatura
"""
)

_COMUNALES = (
    _POBLACION_PARES + """
                       WITH c, u, s, r, g, d, ru, co,
     c.grade + '|' + u.code + '|6|' + g.code + '|' + d.code + '|' + ru.code + '|' + 
     co.code AS grupo
                       """
)

CONSULTA_GRUPOS_COMUNALES = (
    _COMUNALES + """
                 WITH c, u, grupo, count(*) AS n, min(r.average_score) AS minimo, 
                 max(r.average_score) AS maximo,
     percentileCont(r.average_score, 0.5) AS mediana,
     percentileCont(r.average_score, 0.75) - percentileCont(r.average_score, 0.25) AS 
     iqr
WHERE n > $minimo
                 WITH c, u, collect({grupo:grupo, n:n, minimo:minimo, maximo:maximo,
                 mediana:mediana,
                 iqr:iqr, rango:maximo-minimo}) AS grupos,
                 percentileCont(CASE WHEN n <= 15 THEN maximo-minimo END, 0.75) AS
                 objetivo
                 UNWIND grupos AS fila
                 WITH c, u, fila, objetivo
                 ORDER BY CASE WHEN fila.n <= 15 THEN abs(fila.rango-objetivo) END, 
                 fila.grupo
WITH c, u, collect(fila) AS filas
UNWIND filas AS t
RETURN c.grade AS grado, u.code AS asignatura, t.grupo AS grupo, t.n AS n,
       t.minimo AS minimo, t.maximo AS maximo, t.mediana AS mediana, t.iqr AS iqr,
       t.rango AS rango, t.grupo = filas[0].grupo AND t.n <= 15 AS seleccionado
ORDER BY grado, asignatura, grupo
                 """
)

CONSULTA_CASOS_COMPARABLES = (
    _COMUNALES + """
WHERE grupo IN $grupos
WITH grupo, c, u, g, d, ru, co, count(*) - 1 AS pares, sum(r.average_score) AS suma,
     collect({rbd:s.rbd, escuela:s.name, evaluados:r.assessed_students, 
     puntaje:r.average_score}) AS miembros
UNWIND miembros AS m
WITH *, (suma - m.puntaje) / toFloat(pares) AS media_pares
RETURN c.grade AS grado, u.code AS asignatura, m.rbd AS rbd, m.escuela AS escuela,
       co.name AS nombre_comuna, g.code AS gse, d.code AS dependencia, ru.code AS 
       ruralidad,
       m.evaluados AS evaluados, m.puntaje AS puntaje, media_pares, 
       m.puntaje-media_pares AS diferencia
ORDER BY puntaje DESC
"""
)

CONSULTA_OFERTA_SIMCE = """
MATCH (s:School)-[:HAS_ASSESSMENT_RECORD]->(:AssessmentRecord)
      -[:IN_CYCLE]->(c:AssessmentCycle {year:$year})-[:ASSESSES_SUBJECT]->(:Subject)
RETURN DISTINCT s.rbd AS rbd, c.grade AS grado
"""

CONSULTA_SIMCE_INTEGRACION = (
    _CONTEXTO + """
RETURN s.rbd AS rbd, c.year AS year, c.grade AS grado, u.code AS asignatura, 
r.average_score AS puntaje
"""
)

_ATRIBUTOS = {
    "gse": ("grupo_socioeconomico", GSE),
    "dependencia": ("tipo_dependencia", DEPENDENCIA),
    "ruralidad": ("tipo_ruralidad", RURALIDAD),
}


def _etiquetar(datos, *campos):
    for campo in campos:
        nombre, categorias = _ATRIBUTOS[campo]
        datos = datos.rename(columns={campo: nombre})
        datos[nombre] = datos[nombre].map(categorias)
    return datos


@dataclass(frozen=True)
class BasesDeDatos:
    neo4j_uri: str = Config.NEO4J_URI
    neo4j_db: str = Config.NEO4J_DATABASE
    mongo_uri: str = Config.MONGO_URI
    mongo_db: str = Config.MONGO_DATABASE

    def _consultar(self, consulta, año, **parametros):
        with (
            GraphDatabase.driver(self.neo4j_uri, auth=None) as driver, driver.session(
            database=self.neo4j_db, ) as sesion, ):
            return pd.DataFrame(sesion.run(consulta, year=año, **parametros).data())

    def calidad_simce(self, año):
        fila = self._consultar(CONSULTA_CALIDAD_SIMCE, año).iloc[0]
        calidad = pd.DataFrame(fila.evaluaciones).rename(
            columns={
                "ausentes": ESTADOS[0],
                "restringidos": ESTADOS[1],
                "validos": ESTADOS[2],
                "total": "Total",
            }, )
        calidad = calidad[[*EVALUACION, *ESTADOS, "Total"]].rename_axis(
            columns="estado", )
        orden = orden_evaluaciones(calidad)
        estados = pd.DataFrame({"estado": ESTADOS, "cantidad": fila.totales})
        return calidad.set_index(EVALUACION).reindex(orden).reset_index(), estados

    def variacion_academica(self, año, orden):
        return (self._consultar(CONSULTA_VARIACION_ACADEMICA, año).set_index(
            EVALUACION, ).reindex(orden).reset_index())

    def distribucion_puntajes(self, año):
        return self._consultar(CONSULTA_DISTRIBUCION_PUNTAJES, año)

    def resumen_contexto(self, año):
        datos = self._consultar(CONSULTA_RESUMEN_CONTEXTO, año)
        return {campo: _etiquetar(
            grupo.drop(columns="campo").rename(columns={"codigo": campo}),
            campo, ).sort_values([*EVALUACION, _ATRIBUTOS[campo][0]], ignore_index=True)
            for campo, grupo in datos.groupby("campo")}

    def distribucion_contexto(self, año):
        return _etiquetar(
            self._consultar(CONSULTA_DISTRIBUCION_CONTEXTO, año), *_ATRIBUTOS, )

    def cruce_gse_ruralidad(self, año):
        datos = self._consultar(CONSULTA_GSE_RURALIDAD, año)
        datos = _etiquetar(datos, "gse", "ruralidad").sort_values(
            [*EVALUACION, "grupo_socioeconomico", "tipo_ruralidad"],
            ignore_index=True, )

        mostrar = datos.pop("mostrar")
        return datos, datos.loc[mostrar]

    def cargar_territorios(self, año, minimo):
        datos = self._consultar(CONSULTA_TERRITORIO, año, minimo=minimo)
        mostrar = datos.pop("mostrar")
        return datos, datos.loc[mostrar]

    def comparacion_contextual(self, año, minimo):
        return self._consultar(
            CONSULTA_COMPARACION_CONTEXTUAL,
            año,
            minimo=minimo,
            estrategias=ESTRATEGIAS, )

    def pares_provinciales(self, año, minimo):
        return self._consultar(CONSULTA_PARES_PROVINCIALES, año, minimo=minimo)

    def variacion_restante(self, año, minimo):
        return self._consultar(CONSULTA_VARIACION_RESTANTE, año, minimo=minimo)

    def grupos_comunales(self, año, minimo):
        grupos = self._consultar(CONSULTA_GRUPOS_COMUNALES, año, minimo=minimo)
        seleccion = grupos.loc[grupos.seleccionado, "grupo"].tolist()
        return grupos.drop(columns="seleccionado"), seleccion

    def casos_comparables(self, año, seleccion):
        datos = self._consultar(CONSULTA_CASOS_COMPARABLES, año, grupos=seleccion)
        return _etiquetar(datos, *_ATRIBUTOS)

    def oferta_simce(self, año):
        return self._consultar(CONSULTA_OFERTA_SIMCE, año)

    def simce_integracion(self, año):
        return self._consultar(CONSULTA_SIMCE_INTEGRACION, año)

    def _agregar(self, pipeline):
        with MongoClient(self.mongo_uri, serverSelectionTimeoutMS=5000) as cliente:
            return pd.DataFrame(
                list(cliente[self.mongo_db]["schools"].aggregate(pipeline)), )

    def distribucion_regional(self, año):
        datos = self._agregar(_pipeline_distribucion_regional(año))
        return datos[
            [
                "region", "ruralidad", "establecimientos", "matricula_total",
                "matricula_promedio",
            ]
        ]

    def establecimientos(self, año):
        return self._agregar([
            {"$match": {"year": año}}, {"$project": {"_id": 0, "rbd": 1}},
        ])

    def cargar_escuelas(self, año, registros):
        return self._agregar(_pipeline_perfiles(año, registros.rbd.unique().tolist()))

    def contar_alternativas(self, oferta, coincidencias, año, radio):
        grupos = {clave: datos.rbd.tolist() for clave, datos in
            oferta.groupby(["grado", "segmento"])}
        objetivos = oferta.merge(
            coincidencias[["rbd", "grado"]].drop_duplicates(),
            on=["rbd", "grado"],
            validate="one_to_one", )
        columna = f"competidores_{radio}km"
        filas = []
        with MongoClient(self.mongo_uri, serverSelectionTimeoutMS=5000) as cliente:
            escuelas = cliente[self.mongo_db]["schools"]
            escuelas.create_index([("location", GEOSPHERE)])
            escuelas.create_index([("year", 1), ("rbd", 1)])
            for fila in objetivos.itertuples(index=False):
                candidatos = grupos[fila.grado, fila.segmento]
                consulta = _pipeline_concentracion(fila, candidatos, año, radio)
                conteo = next(escuelas.aggregate(consulta), {}).get("cantidad", 0)
                filas.append((fila.rbd, fila.grado, conteo))
        return pd.DataFrame(filas, columns=["rbd", "grado", columna])


def _pipeline_distribucion_regional(año):
    return [
        {"$match": {"year": año}},
        {
            "$group": {
                "_id": {"region": "$region_code", "rural": "$is_rural"},
                "region": {"$first": "$region_name"},
                "establecimientos": {"$sum": 1},
                "matricula_total": {"$sum": "$total_enrollment"},
                "matricula_promedio": {"$avg": "$total_enrollment"},
            },
        },
        {"$set": {"orden": {"$toInt": "$_id.region"}}},
        {"$sort": {"orden": 1, "_id.rural": 1}},
        {
            "$project": {
                "_id": 0,
                "region": {"$ifNull": ["$region", "$_id.region"]},
                "ruralidad": {
                    "$switch": {
                        "branches": [
                            {"case": {"$eq": ["$_id.rural", False]}, "then": "Urbano"},
                            {"case": {"$eq": ["$_id.rural", True]}, "then": "Rural"},
                        ], "default": "Sin información",
                    },
                },
                "establecimientos": 1,
                "matricula_total": 1,
                "matricula_promedio": 1,
            },
        },
    ]


def _pipeline_perfiles(año, rbd):
    return [
        {"$match": {"year": año, "rbd": {"$in": rbd}}}, {
            "$project": {
                "_id": 0,
                "rbd": 1,
                "school_name": 1,
                "total_enrollment": 1,
                "lon": {"$arrayElemAt": ["$location.coordinates", 0]},
                "lat": {"$arrayElemAt": ["$location.coordinates", 1]},
                "segmento": {
                    "$switch": {
                        "branches": [
                            {
                                "case": {"$in": ["$dependency_code", [1, 2, 3, 5, 6]]},
                                "then": "Público/subvencionado",
                            }, {
                                "case": {"$eq": ["$dependency_code", 4]},
                                "then": "Particular pagado",
                            },
                        ], "default": None,
                    },
                },
                "tamano": {
                    "$switch": {
                        "branches": [
                            {
                                "case": {
                                    "$or": [
                                        {"$not": [{"$isNumber": "$total_enrollment"}]},
                                        {"$lt": ["$total_enrollment", 0]},
                                    ],
                                }, "then": None,
                            }, *[{
                                "case": {"$lte": ["$total_enrollment", limite]},
                                "then": etiqueta,
                            } for limite, etiqueta in
                                zip([200, 500, 1000], ORDEN_TAMANO[:3])],
                        ], "default": ORDEN_TAMANO[-1],
                    },
                },
            },
        },
    ]


def _pipeline_concentracion(escuela, candidatos, año, radio):
    return [
        {
            "$geoNear": {
                "near": {"type": "Point", "coordinates": [escuela.lon, escuela.lat]},
                "key": "location",
                "distanceField": "distancia_m",
                "spherical": True,
                "maxDistance": radio * 1000,
                "query": {"year": año, "rbd": {"$in": candidatos, "$ne": escuela.rbd}},
            },
        }, {"$count": "cantidad"},
    ]


class Salida:
    def __init__(self, ruta: Path):
        self.tablas = ruta / "tablas"
        self.graficos = ruta / "graficos"
        for carpeta in (self.tablas, self.graficos):
            carpeta.mkdir(parents=True, exist_ok=True)

    def tabla(self, nombre, datos, n=20):
        datos.to_csv(self.tablas / f"{nombre}.csv", index=False, encoding="utf-8")
        display(datos.head(n).round(3) if n is not None else datos.round(3))

    def grafico(self, nombre, figura, *, html=False):
        if html:
            figura.write_html(self.graficos / f"{nombre}.html")
        figura.write_image(self.graficos / f"{nombre}.png")
        figura.show()

    def por_evaluacion(self, nombre, datos, construir, *args):
        for (grado, asignatura), grupo in datos.groupby(EVALUACION):
            evaluacion = f"{grado} - {ASIGNATURAS[asignatura]}"
            self.grafico(f"{nombre}_{evaluacion}", construir(grupo, evaluacion, *args))


def orden_evaluaciones(simce):
    combinaciones = set(zip(simce.grado, simce.asignatura))
    return [(g, a) for g in GRADOS for a in ASIGNATURAS if (g, a) in combinaciones]


def resumen(datos, *grupos, variable="puntaje"):
    return (datos.groupby([*EVALUACION, *grupos], observed=True, dropna=False)[
                variable
            ].agg(
        escuelas="size",
        media="mean",
        mediana="median",
        desviacion="std",
        minimo="min",
        maximo="max",
        p25=lambda s: s.quantile(0.25),
        p75=lambda s: s.quantile(0.75), ).assign(
        iqr=lambda d: d.p75 - d.p25, ).reset_index())


def cargar_limites_regionales(mapas):
    archivo = next((mapas / "regiones").rglob("*.shp"))
    return (gpd.read_file(archivo)[["codregion", "Region", "geometry"]].rename(
        columns={"codregion": "codigo", "Region": "territorio"}, ).loc[
                lambda d: d.codigo.ne(0)
            ].astype({"codigo": str}).to_crs(3857).assign(
        geometry=lambda d: d.geometry.simplify(
            1000, preserve_topology=False, ).make_valid(
            method="structure", keep_collapsed=False, ), ).to_crs(4326))


def cruzar_escuelas(resultados, escuelas):
    return resultados.merge(
        escuelas,
        on="rbd",
        how="left",
        validate="many_to_one",
        indicator=True, ).assign(
        coincide=lambda d: d._merge.eq("both"), )


def incorporar_pares(cruce, provinciales):
    return (cruce.loc[cruce.coincide].drop(columns=["_merge", "coincide"]).merge(
        provinciales[[*CLAVE, "diferencia"]],
        on=CLAVE,
        how="left",
        validate="one_to_one", ))


def oferta_escolar(registros, escuelas):
    return (registros.loc[registros.grado.isin(GRADOS)].merge(
        escuelas[["rbd", "segmento", "lat", "lon"]],
        on="rbd",
        validate="many_to_one", ).dropna(subset=["segmento", "lat", "lon"]))


def incorporar_concentracion(coincidencias, espacial, radio):
    return coincidencias.merge(
        espacial, on=["rbd", "grado"], how="left", validate="many_to_one", ).assign(
        nivel_concentracion=lambda d: pd.cut(
            d[f"competidores_{radio}km"],
            [-1, 0, 5, 15, 30, np.inf],
            labels=ORDEN_CONCENTRACION, ), tamano=lambda d: pd.Categorical(
            d.tamano, categories=ORDEN_TAMANO, ordered=True, ), )


def cobertura_bases(simce, escuelas):
    ids_s, ids_g = set(simce.rbd.dropna()), set(escuelas.rbd)
    return pd.DataFrame({
        "origen": ["Ambas bases", "Solo Neo4j", "Solo MongoDB"], "establecimientos": [
            len(ids_s & ids_g), len(ids_s - ids_g), len(ids_g - ids_s),
        ],
    }).assign(porcentaje=lambda d: 100 * d.establecimientos / len(ids_s | ids_g))


def cobertura_evaluaciones(cruce):
    return (cruce.groupby(EVALUACION).agg(
        resultados_simce=("rbd", "size"),
        resultados_cruzados=("coincide", "sum"), ).reset_index().assign(
        cobertura_pct=lambda d: 100 * d.resultados_cruzados / d.resultados_simce, ))


def cobertura_variables(integrado):
    filas = []
    for nombre, variable, datos in [
        ("Concentración", "nivel_concentracion", integrado),
        ("Matrícula", "tamano", integrado),
    ]:
        for (grado, asignatura), d in datos.groupby(EVALUACION):
            disponibles = d.dropna(subset=[variable, "puntaje"])
            filas.append({
                "grado": grado,
                "asignatura": asignatura,
                "variable": nombre,
                "cruzados": len(d),
                "disponibles": len(disponibles),
                "muestra_comun": disponibles.diferencia.count(),
            })
    return pd.DataFrame(filas)


def muestra_comun(datos, variable):
    return datos.dropna(subset=[variable, "puntaje", "diferencia"])


def _brechas(nombre, variable, puntaje, diferencia, mayor, menor, minimo):
    resultados = {"puntaje": puntaje, "diferencia": diferencia}
    filas = []
    for resultado, t in resultados.items():
        for (grado, asignatura), datos in t.groupby(EVALUACION):
            d = datos.set_index(variable)
            a, b = d.loc[mayor], d.loc[menor]
            if min(a.escuelas, b.escuelas) < minimo:
                continue
            filas.append({
                "grado": grado,
                "asignatura": asignatura,
                "variable": nombre,
                "resultado": resultado,
                "comparacion": f"{mayor} - {menor}",
                "escuelas_primera": int(a.escuelas),
                "escuelas_segunda": int(b.escuelas),
                "media_primera": a.media,
                "media_segunda": b.media,
                "brecha": a.media - b.media,
            })
    return pd.DataFrame(
        filas, columns=[
            *EVALUACION,
            "variable",
            "resultado",
            "comparacion",
            "escuelas_primera",
            "escuelas_segunda",
            "media_primera",
            "media_segunda",
            "brecha",
        ], )


def sintesis_brechas(
    puntaje_concentracion,
    diferencia_concentracion,
    puntaje_matricula,
    diferencia_matricula,
    minimo, ):
    return pd.concat(
        [
            _brechas(
                "Concentración",
                "nivel_concentracion",
                puntaje_concentracion,
                diferencia_concentracion,
                "Más de 30",
                "0",
                minimo, ), _brechas(
            "Matrícula",
            "tamano",
            puntaje_matricula,
            diferencia_matricula,
            "Más de 1000",
            "Hasta 200",
            minimo, ),
        ], ignore_index=True, )


def distribucion_estados(distribucion):
    return px.pie(
        distribucion,
        names="estado",
        values="cantidad",
        hole=0.5,
        title="Disponibilidad de resultados SIMCE",
        color="estado", ).update_traces(textinfo="percent")


def distribucion_simce(validos):
    return px.box(
        validos,
        x="grado",
        y="puntaje",
        color="asignatura",
        category_orders={"grado": list(GRADOS), "asignatura": list(ASIGNATURAS)},
        title="Variación de puntajes SIMCE entre establecimientos",
        labels={
            "grado": "Grado", "asignatura": "Asignatura", "puntaje": "Puntaje SIMCE",
        }, )


def histograma_puntajes(datos, evaluacion):
    return px.histogram(
        datos,
        x="puntaje",
        nbins=35,
        title=f"{evaluacion} - Distribución de puntajes",
        labels={"puntaje": "Puntaje SIMCE", "count": "Escuelas"}, )


def puntaje_por_contexto(datos, evaluacion, nombre):
    columna, etiquetas = _ATRIBUTOS[nombre]
    orden = list(etiquetas.values())
    return px.box(
        datos,
        x=columna,
        y="puntaje",
        category_orders={columna: orden},
        title=f"{evaluacion}: puntaje por {nombre}",
        labels={columna: nombre.capitalize(), "puntaje": "Puntaje SIMCE"}, )


def media_por_ruralidad(datos, evaluacion):
    return px.bar(
        datos,
        x="grupo_socioeconomico",
        y="media",
        color="tipo_ruralidad",
        barmode="group",
        category_orders={"grupo_socioeconomico": list(GSE.values())},
        hover_data=["escuelas"],
        title=f"{evaluacion} - Puntaje medio por GSE y ruralidad",
        labels={
            "media": "Puntaje medio",
            "grupo_socioeconomico": "GSE",
            "tipo_ruralidad": "Ruralidad",
        }, )


def media_regional(datos, evaluacion, limites):
    datos = datos[["codigo", "escuelas", "media"]]
    titulo = f"{evaluacion}: media por región"
    valor = "media"
    g = limites.merge(datos, on="codigo", how="left", validate="one_to_one")
    gj = json.loads(g[["codigo", "geometry"]].to_json())
    fig = px.choropleth_map(
        g.loc[g[valor].notna()],
        geojson=gj,
        locations="codigo",
        featureidkey="properties.codigo",
        color=valor,
        hover_name="territorio",
        hover_data={"codigo": True, "escuelas": True, valor: ":.2f"},
        map_style="carto-positron",
        center={"lat": -36.5, "lon": -73.5},
        zoom=2.8,
        title=titulo,
        height=650, )
    fig.update_layout(
        margin={"l": 0, "r": 0, "t": 55, "b": 35}, annotations=[
            {"x": 0, "y": -0.04, "xref": "paper", "yref": "paper", "showarrow": False},
        ], )
    return fig


def similitud_contextual(datos, evaluacion):
    return px.bar(
        datos,
        x="estrategia",
        y="mediana_diferencia",
        category_orders={"estrategia": ESTRATEGIAS},
        hover_data=["n_comun", "cobertura_pct"],
        title=f"{evaluacion} - Diferencia respecto a pares al agregar características "
              f"(misma muestra)",
        labels={
            "mediana_diferencia": "Mediana de diferencia absoluta (puntos)",
            "estrategia": "Criterio",
        }, )


def histograma_diferencias(datos, evaluacion):
    return px.histogram(
        datos,
        x="diferencia",
        nbins=35,
        title=f"{evaluacion} - Diferencias entre escuelas y sus pares provinciales",
        labels={"diferencia": "Puntaje menos media de pares (puntos)"}, ).add_vline(x=0)


def diferencias_caso(datos, evaluacion):
    return px.bar(
        datos.sort_values("diferencia"),
        x="diferencia",
        y="escuela",
        orientation="h",
        hover_data=["puntaje", "media_pares", "rbd"],
        title=f"{evaluacion} - Caso: diferencias entre escuelas del mismo contexto",
        labels={"diferencia": "Puntos respecto a pares", "escuela": "Escuela"}, )


def distribucion_bases(cobertura):
    fig = px.pie(
        cobertura,
        names="origen",
        values="establecimientos",
        hole=0.5,
        title="Cobertura de establecimientos en ambas bases de datos",
        hover_data=["porcentaje"], ).update_traces(textinfo="label+value+percent")
    cantidades = cobertura.set_index("origen").establecimientos
    total_simce = cantidades["Ambas bases"] + cantidades["Solo Neo4j"]
    cobertura_simce = 100 * cantidades["Ambas bases"] / total_simce
    fig.add_annotation(
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        showarrow=False,
        text=f"<b>{cobertura_simce:.2f}%</b><br>SIMCE cruzado",
        font={"size": 14}, )
    return fig


def mapa_concentracion(integrado, grado, radio):
    concentracion = f"competidores_{radio}km"
    datos = (
        integrado.loc[integrado.grado.eq(grado)].dropna(
            subset=[concentracion], ).drop_duplicates(["rbd", "grado"]).dropna(
            subset=["lat", "lon"], )
    )
    fig = px.scatter_map(
        datos,
        lat="lat",
        lon="lon",
        color=concentracion,
        hover_name="school_name",
        hover_data={
            "rbd": True,
            "segmento": True,
            "total_enrollment": True,
            "lat": False,
            "lon": False,
        },
        color_continuous_scale="YlOrRd",
        map_style="carto-positron",
        center={"lat": -36.5, "lon": -73.5},
        zoom=2.3,
        height=750,
        title=f"{GRADOS[grado]} - Alternativas a {radio} km",
        labels={concentracion: "Alternativas cercanas"}, )
    fig.update_traces(marker={"size": 5, "opacity": 0.8})
    fig.update_layout(margin={"l": 0, "r": 0, "t": 60, "b": 0})
    return fig


def _con_evaluacion(datos):
    return datos.assign(
        evaluacion=datos.grado.map(GRADOS) + " - " + datos.asignatura.map(
            ASIGNATURAS, ), )


def _etiquetas(orden):
    return [f"{GRADOS[g]} - {ASIGNATURAS[a]}" for g, a in orden]


def _facetas(datos, variable, categorias, orden):
    presentes = set(datos.evaluacion)
    evaluaciones = [e for e in _etiquetas(orden) if e in presentes]
    return {
        "x": variable,
        "facet_col": "evaluacion",
        "facet_col_wrap": 3,
        "category_orders": {variable: categorias, "evaluacion": evaluaciones},
        "height": 340 * int(np.ceil(len(evaluaciones) / 3)) + 80,
    }


def _formatear_facetas(fig):
    fig.update_xaxes(tickangle=-30)
    fig.for_each_annotation(lambda a: a.update(text=a.text.split("=", 1)[-1]))
    return fig


def _grafico_medias(datos, variable, etiqueta, orden, minimo, *, diferencia):
    categorias = {"nivel_concentracion": ORDEN_CONCENTRACION, "tamano": ORDEN_TAMANO}[
        variable
    ]
    muestra = (
        datos.loc[datos.escuelas.ge(minimo)].pipe(_con_evaluacion).assign(**{
            variable: lambda d: pd.Categorical(
                d[variable], categories=categorias, ordered=True, ),
        }).sort_values(["evaluacion", variable])
    )
    titulo = (
        "Diferencia respecto a pares provinciales" if diferencia else "Puntaje SIMCE"
    )
    unidad = "Diferencia media (puntos)" if diferencia else "Puntaje medio"
    opciones = dict(
        **_facetas(muestra, variable, categorias, orden),
        y="media",
        hover_data=["escuelas", "mediana", "p25", "p75"],
        title=f"{titulo} según {etiqueta.lower()} (muestra común)",
        labels={variable: etiqueta, "media": unidad, "evaluacion": "Evaluación"}, )
    if diferencia:
        fig = px.bar(muestra, **opciones).add_hline(y=0)
    else:
        fig = px.line(muestra, markers=True, **opciones).update_traces(marker_size=8)
    return _formatear_facetas(fig)


def grafico_puntaje(datos, variable, etiqueta, orden, minimo):
    return _grafico_medias(datos, variable, etiqueta, orden, minimo, diferencia=False)


def grafico_diferencia(datos, variable, etiqueta, orden, minimo):
    return _grafico_medias(datos, variable, etiqueta, orden, minimo, diferencia=True)


def distribucion_matricula(muestra, orden, minimo):
    datos = _con_evaluacion(muestra)
    conteos = datos.groupby(["evaluacion", "tamano"], observed=True).rbd.transform(
        "size", )
    datos = datos.loc[conteos.ge(minimo)]
    fig = px.box(
        datos,
        y="diferencia",
        **_facetas(datos, "tamano", ORDEN_TAMANO, orden),
        title="Distribución de diferencias respecto a pares según matrícula",
        labels={
            "tamano": "Matrícula total",
            "diferencia": "Diferencia respecto a pares (puntos)",
        }, ).add_hline(y=0)
    return _formatear_facetas(fig)


def _grafico_regional(datos, variable, etiqueta):
    return px.bar(
        datos,
        x="region",
        y=variable,
        color="ruralidad",
        barmode="group",
        category_orders={"ruralidad": ["Urbano", "Rural", "Sin información"]},
        labels={"region": "Región", variable: etiqueta, "ruralidad": "Ruralidad"},
        title=f"{etiqueta} por región y ruralidad", )


def grafico_establecimientos_regionales(datos):
    return _grafico_regional(datos, "establecimientos", "Establecimientos")


def grafico_matricula_regional(datos):
    return _grafico_regional(datos, "matricula_total", "Matrícula total")


def mapas_concentracion(integrado, salida, radio):
    for grado in GRADOS:
        salida.grafico(
            f"P10_mapa_concentracion_{grado}",
            mapa_concentracion(integrado, grado, radio),
            html=True, )


def grafico_sintesis(sintesis, orden):
    p = _con_evaluacion(sintesis.loc[sintesis.resultado.eq("diferencia")])
    return px.bar(
        p,
        x="evaluacion",
        y="brecha",
        color="variable",
        barmode="group",
        category_orders={
            "evaluacion": _etiquetas(orden), "variable": ["Concentración", "Matrícula"],
        },
        hover_data=["comparacion", "escuelas_primera", "escuelas_segunda"],
        title="Brechas medias respecto a pares según características de Geoportal",
        labels={
            "evaluacion": "Evaluación",
            "brecha": "Brecha (puntos)",
            "variable": "Característica",
        }, ).add_hline(y=0)
