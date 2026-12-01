"""Reglas de disponibilidad de citas en Python puro (sin Django).

Se mantienen aparte de los modelos para poder probarlas sin base de datos.
Las horas se manejan como `datetime.time` y las duraciones en minutos.
"""
from datetime import date, datetime, time, timedelta


def a_minutos(hora: time) -> int:
    return hora.hour * 60 + hora.minute


def formato_hora(hora: time) -> str:
    """7:30 a. m., 1:00 p. m."""
    sufijo = "a. m." if hora.hour < 12 else "p. m."
    return f"{hora.hour % 12 or 12}:{hora.minute:02d} {sufijo}"


def franjas_del_dia(fecha: date, horario: dict, paso_min: int = 30) -> list:
    """Horas de inicio posibles ese día (vacío si el taller no abre)."""
    rango = horario.get(fecha.weekday())
    if not rango:
        return []
    apertura, cierre = a_minutos(rango[0]), a_minutos(rango[1])
    return [
        time(minuto // 60, minuto % 60)
        for minuto in range(apertura, cierre - paso_min + 1, paso_min)
    ]


def cabe_en_horario(fecha: date, hora: time, duracion_min: int, horario: dict) -> bool:
    """La cita debe empezar y terminar dentro del horario de ese día."""
    rango = horario.get(fecha.weekday())
    if not rango:
        return False
    inicio = a_minutos(hora)
    return a_minutos(rango[0]) <= inicio and inicio + duracion_min <= a_minutos(rango[1])


def hay_cupo(hora: time, duracion_min: int, ocupadas: list, capacidad: int, paso: int = 5) -> bool:
    """¿Se puede añadir una cita sin superar `capacidad` vehículos a la vez?

    `ocupadas` es una lista de (hora_inicio, duracion_min) de las citas activas
    del día. Se revisa la concurrencia real minuto a minuto, no solo cuántas
    citas se tocan, para no rechazar citas que sí caben.
    """
    inicio = a_minutos(hora)
    intervalos = [(a_minutos(h), a_minutos(h) + d) for h, d in ocupadas]
    for t in range(inicio, inicio + duracion_min, paso):
        if sum(1 for a, b in intervalos if a <= t < b) >= capacidad:
            return False
    return True


def fecha_reservable(fecha: date, hoy: date, min_dias: int, max_dias: int) -> bool:
    return hoy + timedelta(days=min_dias) <= fecha <= hoy + timedelta(days=max_dias)


def puede_modificar(inicio_cita: datetime, ahora: datetime, horas_limite: int) -> bool:
    """Cancelar o reprogramar solo hasta `horas_limite` horas antes de la cita."""
    return inicio_cita - ahora >= timedelta(hours=horas_limite)
