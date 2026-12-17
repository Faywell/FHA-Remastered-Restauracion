"""Lee y escribe EPK de Fate a partir de las tablas extraídas localmente."""

from functools import lru_cache
from hashlib import md5
import os
from pathlib import Path
from struct import Struct, unpack


PAR = Struct('>II')
TAMANO = Struct('>I')
MAGIC = b'8FE9D249BD2689BB4B70F5AE88A9E645'
MASCARA = 0xffffffff
DIGITOS = '0123456789abcdefghijklmnopqrstuv'
PIE = 48


def stem_of(ruta):
    return Path(ruta).stem.encode('utf-8')


def epk_name(nombre_guion):
    entero = int.from_bytes(md5(nombre_guion.encode('utf-8')).digest(), 'big')
    return ''.join(DIGITOS[(entero >> bit) & 31] for bit in range(125, -1, -5))


def _par(izquierda, derecha, subclaves, cajas):
    for subclave in subclaves[:16]:
        izquierda ^= subclave
        a = cajas[izquierda >> 24]
        b = cajas[4 + ((izquierda >> 16) & 255)]
        c = cajas[8 + ((izquierda >> 8) & 255)]
        d = cajas[12 + (izquierda & 255)]
        izquierda, derecha = derecha ^ (((a + b) & MASCARA) ^ c ^ d), izquierda
    return derecha ^ subclaves[17], izquierda ^ subclaves[16]


@lru_cache(maxsize=768)
def _plan(semilla, stem):
    inicial = unpack('>1280I', semilla)
    subclaves = list(inicial[:18])
    cajas = [0] * 268
    for numero in range(4):
        origen = 18 + 256 * numero
        comienzo = 4 * numero
        cajas[comienzo:comienzo + 256] = inicial[origen:origen + 256]
    repetida = (stem * (72 // len(stem) + 1))[:72]
    for i, valor in enumerate(unpack('>18I', repetida)):
        subclaves[i] ^= valor

    izquierda, derecha = 0, 0
    for i in range(0, 18, 2):
        izquierda, derecha = _par(izquierda, derecha, subclaves, cajas)
        subclaves[i:i + 2] = izquierda, derecha
    for comienzo in range(0, 16, 4):
        for i in range(comienzo, comienzo + 256, 2):
            izquierda, derecha = _par(izquierda, derecha, subclaves, cajas)
            cajas[i:i + 2] = izquierda, derecha
    return tuple(subclaves), tuple(cajas)


@lru_cache(maxsize=4)
def _leer_semilla(ruta, mtime_ns):
    datos = ruta.read_bytes()
    if len(datos) != 5120:
        raise ValueError('La tabla local EPK debe tener 5120 bytes.')
    return datos


def _procesar(datos, stem, *, invertir):
    if not stem:
        raise ValueError('La tabla EPK necesita el nombre original.')
    ruta = Path(os.environ['FHAR_WORK']) / 'keys/SomeKey.bin'
    subclaves, cajas = _plan(_leer_semilla(ruta, ruta.stat().st_mtime_ns), stem)
    if invertir:
        subclaves = subclaves[::-1]
    salida = bytearray(datos)
    for inicio in range(0, len(datos) - len(datos) % PAR.size, PAR.size):
        izquierda, derecha = PAR.unpack_from(datos, inicio)
        PAR.pack_into(salida, inicio, *_par(izquierda, derecha, subclaves, cajas))
    return bytes(salida)


def decrypt(datos, stem):
    if len(datos) < PIE:
        raise ValueError('La tabla EPK está truncada.')
    cifrado = datos[:-PIE]
    longitud, = TAMANO.unpack_from(datos, len(datos) - 32)
    if longitud > len(cifrado) or len(cifrado) - longitud > 3:
        raise ValueError('La longitud de la tabla EPK es incompatible con su pie.')
    claro = _procesar(cifrado, stem, invertir=True)
    return claro[:longitud]


def encrypt(datos, stem):
    cifrado = _procesar(datos + bytes(-len(datos) % 4), stem, invertir=False)
    pie = bytes(16) + TAMANO.pack(len(datos)) + bytes(12)
    return cifrado + pie + md5(cifrado + MAGIC).digest()
