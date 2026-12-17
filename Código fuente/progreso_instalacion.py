"""Fases de la restauración que muestra el instalador de Windows."""
from enum import IntEnum


class Fase(IntEnum):
    ENTRADAS = 0
    PREPARAR = 1
    GRAFICOS = 2
    BASE = 3
    ESPANOL = 4
    VOCES = 5
    PAQUETES = 6
    ACTIVAR = 7
    RETIRAR = 8
    LIMPIAR = 9
    FINAL = 10


def sin_avance(*_):
    pass


def registrar_en(ruta):
    if ruta is None:
        return sin_avance
    ultimo = None

    def actualizar(porcentaje, fase):
        nonlocal ultimo
        dato = (int(porcentaje), int(fase))
        if dato == ultimo:
            return
        try:
            with ruta.open('a', encoding='ascii') as salida:
                salida.write(f'{dato[0]} {dato[1]}\n')
        except OSError:
            return
        ultimo = dato

    return actualizar
