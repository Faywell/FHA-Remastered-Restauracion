"""Reconstruye contenedores FPD v2 conservando las entradas originales sin cambios."""

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import struct
from tempfile import NamedTemporaryFile
import zlib


CABECERA = struct.Struct(">4sIQQ32s")
DESCRIPTOR = struct.Struct(">QQQQ")


@dataclass(frozen=True)
class Entrada:
    nombre: str
    posicion_nombre: int
    posicion: int
    tamano: int
    expandido: int


def combinar_xor(datos, clave):
    repetida = (clave * (len(datos) // len(clave) + 1))[:len(datos)]
    valor = int.from_bytes(datos, "little") ^ int.from_bytes(repetida, "little")
    return valor.to_bytes(len(datos), "little")


def leer_indice(origen, longitud, clave):
    if len(clave) != 65536:
        raise ValueError("La clave FPD debe tener 65.536 bytes.")
    fija = origen.read(CABECERA.size)
    if len(fija) != CABECERA.size:
        raise ValueError("Cabecera FPD incompleta.")
    firma, version, cantidad, inicio, _ = CABECERA.unpack(fija)
    corte = cantidad * DESCRIPTOR.size
    if firma != b"FPD\0" or version != 2 or not CABECERA.size + corte <= inicio <= longitud:
        raise ValueError("La cabecera FPD v2 o los límites del índice no son válidos.")
    tabla = combinar_xor(origen.read(inicio - CABECERA.size), clave)
    tabla_nombres = tabla[corte:]
    nombres = zlib.decompress(tabla_nombres)
    entradas = {}
    for posicion_nombre, posicion, tamano, expandido in DESCRIPTOR.iter_unpack(tabla[:corte]):
        fin = nombres.find(b"\0", posicion_nombre)
        if fin <= posicion_nombre or inicio + posicion + tamano > longitud:
            raise ValueError("Una entrada FPD queda fuera de sus límites.")
        nombre = nombres[posicion_nombre:fin].decode("utf-8")
        if nombre in entradas:
            raise ValueError(f"Nombre duplicado en el contenedor: {nombre}")
        entradas[nombre] = Entrada(nombre, posicion_nombre, inicio + posicion, tamano, expandido)
    return fija, tabla_nombres, entradas


def copiar_entrada(origen, destino, entrada):
    origen.seek(entrada.posicion)
    restante = entrada.tamano
    while restante:
        bloque = origen.read(min(restante, 1024 * 1024))
        if not bloque:
            raise ValueError(f"Entrada truncada: {entrada.nombre}")
        destino.write(bloque)
        restante -= len(bloque)


def extraer_entrada(origen, entrada, clave):
    origen.seek(entrada.posicion)
    almacenado = origen.read(entrada.tamano)
    if len(almacenado) != entrada.tamano:
        raise ValueError(f"Entrada truncada: {entrada.nombre}")
    claro = combinar_xor(almacenado, clave)
    if entrada.expandido:
        claro = zlib.decompress(claro)
        if len(claro) != entrada.expandido:
            raise ValueError(f"Tamaño expandido incorrecto: {entrada.nombre}")
    return claro


def reconstruir(origen, salida, clave, reemplazos):
    if not reemplazos:
        raise ValueError("No se indicaron entradas para reemplazar.")
    with origen.open("rb") as fuente:
        cabecera, tabla_nombres, entradas = leer_indice(fuente, origen.stat().st_size, clave)
        desconocidas = reemplazos.keys() - entradas.keys()
        if desconocidas:
            raise ValueError(f"El paquete no contiene estas entradas: {', '.join(sorted(desconocidas))}")

        tabla = bytearray()
        datos_nuevos = {}
        posicion = 0
        for entrada in entradas.values():
            tamano, expandido = entrada.tamano, entrada.expandido
            reemplazo = reemplazos.get(entrada.nombre)
            if reemplazo is not None:
                datos = reemplazo.read_bytes()
                if not datos:
                    raise ValueError(f"El reemplazo está vacío: {entrada.nombre}")
                expandido = len(datos) if entrada.expandido else 0
                almacenados = zlib.compress(datos) if expandido else datos
                datos_nuevos[entrada.nombre] = combinar_xor(almacenados, clave)
                tamano = len(almacenados)
            tabla.extend(DESCRIPTOR.pack(entrada.posicion_nombre, posicion, tamano, expandido))
            posicion += tamano
        tabla.extend(tabla_nombres)

        with NamedTemporaryFile(dir=salida.parent, prefix=salida.name + ".", suffix=".part", delete=False) as destino:
            parcial = Path(destino.name)
        try:
            with parcial.open("wb") as destino:
                destino.write(cabecera)
                destino.write(combinar_xor(tabla, clave))
                for entrada in entradas.values():
                    nuevos = datos_nuevos.get(entrada.nombre)
                    if nuevos is None:
                        copiar_entrada(fuente, destino, entrada)
                    else:
                        destino.write(nuevos)
                destino.flush()
                os.fsync(destino.fileno())
            os.link(parcial, salida)
        finally:
            parcial.unlink()


def principal():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("salida", type=Path)
    parser.add_argument("--clave", type=Path, required=True)
    parser.add_argument("--reemplazos", type=Path, required=True)
    args = parser.parse_args()
    mapa = json.loads(args.reemplazos.read_text(encoding="utf-8-sig"))
    if not isinstance(mapa, dict) or any(not isinstance(ruta, str) for ruta in mapa.values()):
        parser.error("El manifiesto debe relacionar rutas internas con archivos.")
    archivos = {nombre: args.reemplazos.parent / ruta for nombre, ruta in mapa.items()}
    reconstruir(args.original, args.salida, args.clave.read_bytes(), archivos)


if __name__ == "__main__":
    principal()
