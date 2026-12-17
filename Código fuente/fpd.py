"""Interfaz FPD sobre el lector de paquetes de la restauración."""

from pathlib import Path

from paquetes_fate import CABECERA, combinar_xor, extraer_entrada, leer_indice


HDR = CABECERA.size
xor = combinar_xor


class FPD:
    def __init__(self, ruta, clave):
        self.path = ruta
        self._clave = clave
        with open(ruta, 'rb') as archivo:
            cabecera, _, self._indice = leer_indice(archivo, Path(ruta).stat().st_size, clave)
        _, self.version, _, comienzo, _ = CABECERA.unpack(cabecera)
        self.block = comienzo - HDR
        self.entries = [
            {'stroff': entrada.posicion_nombre, 'offset': entrada.posicion - comienzo,
             'size': entrada.tamano, 'usize': entrada.expandido, 'name': entrada.nombre}
            for entrada in self._indice.values()
        ]

    def read(self, archivo, entrada):
        return extraer_entrada(archivo, self._indice[entrada['name']], self._clave)
