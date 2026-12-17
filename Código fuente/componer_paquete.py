"""Añade las tablas localizadas al paquete suplementario que se armó en esta PC."""

from hashlib import sha256
import os
from pathlib import Path
import zlib

from paquetes_fate import CABECERA, DESCRIPTOR, combinar_xor, copiar_entrada, extraer_entrada, leer_indice


def componer(referencia, destino, clave, cambios, *, prefijo='root/data/'):
    if referencia.resolve() == destino.resolve():
        raise ValueError('El paquete fuente y el destino deben ser archivos distintos.')
    with referencia.open('rb') as fuente:
        cabecera, _, indice = leer_indice(fuente, referencia.stat().st_size, clave)
        _, version, _, _, reserva = CABECERA.unpack(cabecera)
        nombres = bytearray()
        descriptores = bytearray()
        nuevos = {}
        posicion = 0
        rutas = sorted(indice.keys() | cambios.keys())
        for ruta in rutas:
            if not ruta.startswith(prefijo) or '\0' in ruta:
                raise ValueError(f'Ruta interna inesperada: {ruta}')
            cambio = cambios.get(ruta)
            if cambio is None:
                original = indice[ruta]
                tamano, expandido = original.tamano, original.expandido
            else:
                if not cambio:
                    raise ValueError(f'Recurso vacío: {ruta}')
                nuevos[ruta] = combinar_xor(cambio, clave)
                tamano, expandido = len(cambio), 0
            descriptores.extend(DESCRIPTOR.pack(len(nombres), posicion, tamano, expandido))
            nombres.extend(ruta.encode('utf-8') + b'\0')
            posicion += tamano + (-tamano % 16)
        tabla = combinar_xor(descriptores + zlib.compress(nombres), clave)
        with destino.open('xb') as salida:
            salida.write(CABECERA.pack(b'FPD\0', version, len(rutas), CABECERA.size + len(tabla), reserva))
            salida.write(tabla)
            for ruta in rutas:
                if ruta in nuevos:
                    salida.write(nuevos[ruta])
                    tamano = len(nuevos[ruta])
                else:
                    entrada = indice[ruta]
                    copiar_entrada(fuente, salida, entrada)
                    tamano = entrada.tamano
                salida.write(bytes(-tamano % 16))
            salida.flush()
            os.fsync(salida.fileno())
        with destino.open('rb') as resultado:
            _, _, generado = leer_indice(resultado, destino.stat().st_size, clave)
            if set(generado) != set(rutas):
                raise ValueError('El paquete generado tiene un índice distinto al previsto.')
            for ruta, entrada in generado.items():
                esperado = cambios[ruta] if ruta in cambios else extraer_entrada(fuente, indice[ruta], clave)
                if sha256(esperado).digest() != sha256(extraer_entrada(resultado, entrada, clave)).digest():
                    raise ValueError(f'El recurso se alteró al generar el paquete: {ruta}')
    return len(rutas)
