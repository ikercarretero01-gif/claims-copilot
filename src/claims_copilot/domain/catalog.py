"""Catálogo de productos de Nórtica Seguros: qué coberturas incluye cada modalidad.

Esto es configuración de negocio, no lógica: cambiar una modalidad no debería
obligar a tocar el agente. Las coberturas usan códigos estables que también
aparecen en las condiciones generales (data/conditions), para que el RAG y las
reglas hablen el mismo idioma.
"""

from enum import StrEnum


class Coverage(StrEnum):
    # Hogar
    FIRE = "incendio"
    WATER_DAMAGE = "danos_agua"
    HOME_LIABILITY = "responsabilidad_civil_hogar"
    WEATHER = "fenomenos_atmosfericos"
    GLASS = "rotura_cristales"
    THEFT_HOME = "robo_hogar"
    ELECTRICAL = "danos_electricos"
    HOME_ASSISTANCE = "asistencia_hogar"
    THEFT_OUTSIDE = "robo_fuera_vivienda"
    # Auto
    MANDATORY_LIABILITY = "rc_obligatoria"
    VOLUNTARY_LIABILITY = "rc_voluntaria"
    LEGAL_DEFENSE = "defensa_juridica"
    ROADSIDE = "asistencia_carretera"
    WINDOWS = "lunas"
    THEFT_CAR = "robo_vehiculo"
    FIRE_CAR = "incendio_vehiculo"
    OWN_DAMAGE = "danos_propios"


HOME_PLANS: dict[str, list[Coverage]] = {
    "basico": [Coverage.FIRE, Coverage.WATER_DAMAGE, Coverage.HOME_LIABILITY],
    "completo": [
        Coverage.FIRE, Coverage.WATER_DAMAGE, Coverage.HOME_LIABILITY,
        Coverage.WEATHER, Coverage.GLASS, Coverage.THEFT_HOME,
    ],
    "premium": [
        Coverage.FIRE, Coverage.WATER_DAMAGE, Coverage.HOME_LIABILITY,
        Coverage.WEATHER, Coverage.GLASS, Coverage.THEFT_HOME,
        Coverage.ELECTRICAL, Coverage.HOME_ASSISTANCE, Coverage.THEFT_OUTSIDE,
    ],
}

AUTO_PLANS: dict[str, list[Coverage]] = {
    "terceros": [
        Coverage.MANDATORY_LIABILITY, Coverage.VOLUNTARY_LIABILITY,
        Coverage.LEGAL_DEFENSE, Coverage.ROADSIDE,
    ],
    "terceros_ampliado": [
        Coverage.MANDATORY_LIABILITY, Coverage.VOLUNTARY_LIABILITY,
        Coverage.LEGAL_DEFENSE, Coverage.ROADSIDE,
        Coverage.WINDOWS, Coverage.THEFT_CAR, Coverage.FIRE_CAR,
    ],
    "todo_riesgo_franquicia": [
        Coverage.MANDATORY_LIABILITY, Coverage.VOLUNTARY_LIABILITY,
        Coverage.LEGAL_DEFENSE, Coverage.ROADSIDE,
        Coverage.WINDOWS, Coverage.THEFT_CAR, Coverage.FIRE_CAR, Coverage.OWN_DAMAGE,
    ],
}

# Franquicia (€) por modalidad: lo que paga el cliente en cada siniestro.
DEDUCTIBLES: dict[str, int] = {
    "basico": 150,
    "completo": 100,
    "premium": 0,
    "terceros": 0,
    "terceros_ampliado": 0,
    "todo_riesgo_franquicia": 300,
}
