"""Dibuja el icono del instalador como un eclipse y un destello."""

from pathlib import Path
import struct
import sys


def capa(tamano):
    lienzo = bytearray()
    for fila in reversed(range(tamano)):
        for columna in range(tamano):
            colores = []
            for dy in (0.125, 0.375, 0.625, 0.875):
                for dx in (0.125, 0.375, 0.625, 0.875):
                    x = (columna + dx) * 32 / tamano
                    y = (fila + dy) * 32 / tamano
                    borde = (max(abs(x - 16) - 8, 0)**2 + max(abs(y - 16) - 8, 0)**2) ** 0.5
                    if borde >= 7:
                        continue
                    luna = (x - 14.6)**2 + (y - 16.9)**2 < 9.5**2
                    sombra = (x - 18.5)**2 + (y - 13.2)**2 < 8.6**2
                    destello = abs(x - 22.1) / 3 + abs(y - 9.9) / 4.1 < 1
                    if destello:
                        colores.append((249, 218, 226))
                    elif luna and not sombra:
                        colores.append((237, 141, 182))
                    else:
                        colores.append((39, 31, 55))
            if colores:
                r, g, b = [round(sum(canal) / len(colores)) for canal in zip(*colores, strict=True)]
                lienzo.extend((b, g, r, round(255 * len(colores) / 16)))
            else:
                lienzo.extend((0, 0, 0, 0))
    cabecera = struct.pack("<IiiHHIIiiII", 40, tamano, tamano * 2, 1, 32, 0, len(lienzo), 0, 0, 0, 0)
    mascara = bytes(tamano * ((tamano + 31) // 32) * 4)
    return cabecera + lienzo + mascara


def generar(ruta):
    tamanos = (16, 24, 32, 48, 64)
    posicion = 6 + len(tamanos) * 16
    indice = bytearray(struct.pack("<HHH", 0, 1, len(tamanos)))
    datos = []
    for tamano in tamanos:
        entrada = capa(tamano)
        indice.extend(struct.pack("<BBBBHHII", tamano, tamano, 0, 0, 1, 32, len(entrada), posicion))
        datos.append(entrada)
        posicion += len(entrada)
    ruta.write_bytes(indice + b"".join(datos))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Indica la ruta del archivo ICO.")
    generar(Path(sys.argv[1]))
