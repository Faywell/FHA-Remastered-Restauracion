"""Prepara envoltorios FCD de voces a partir del audio japonés instalado localmente."""

from hashlib import md5, sha256
import re
import struct
import subprocess


VELOCIDADES = (100, 130, 200)
IDENTIFICADOR = re.compile(r'fha_[a-f0-9]{18}')


def envolver(ogg, velocidad):
    if not ogg.startswith(b'OggS') or b'\x01vorbis' not in ogg[:80]:
        raise ValueError('La voz preparada no contiene un flujo Ogg Vorbis.')
    if velocidad == 100:
        cabecera = struct.pack('>4sII', b'FCD\0', 0x20000, 12)
    elif velocidad in VELOCIDADES:
        factor = velocidad * 65536 // 100
        cabecera = struct.pack('>4sIIIIQ', b'FCD\0', 0x20001, 28, 3, factor, 0)
    else:
        raise ValueError('Velocidad de voz incompatible.')
    return cabecera + ogg


def codificar(audio, velocidad, ffmpeg):
    opciones = ['-c:a', 'libvorbis', '-q:a', '5']
    if velocidad != 100:
        opciones += ['-af', f'atempo={velocidad / 100:g}']
    datos = subprocess.run(
        [str(ffmpeg), '-nostdin', '-v', 'error', '-i', 'pipe:0', '-map', '0:a:0',
         '-map_metadata', '-1', *opciones, '-f', 'ogg', 'pipe:1'],
        input=audio, capture_output=True, check=True, creationflags=subprocess.CREATE_NO_WINDOW,
    ).stdout
    fcd = envolver(datos, velocidad)
    return fcd, sha256(fcd).hexdigest()


def ampliar_catalogo(cat, clips, velocidad):
    """Conserva los registros oficiales y apunta los clips propios a un DAT independiente."""
    if velocidad not in VELOCIDADES:
        raise ValueError('Catálogo de velocidad incompatible.')
    sufijo = '' if velocidad == 100 else str(velocidad)
    audio = f'voice_fha{sufijo}.dat'
    existentes = {linea.partition(b'::')[0] for linea in cat.splitlines()}
    recursos = bytearray()
    filas = []
    for storage, fcd in clips:
        if not IDENTIFICADOR.fullmatch(storage):
            raise ValueError(f'Identificador de voz incorrecto: {storage}')
        nombre = storage + (f'@{sufijo}' if sufijo else '')
        if nombre.encode('ascii') in existentes:
            raise ValueError(f'Ya existe un registro para {nombre}.')
        existentes.add(nombre.encode('ascii'))
        offset = len(recursos)
        if not fcd.startswith(b'FCD\0'):
            raise ValueError(f'La voz {nombre} no está en formato FCD.')
        recursos.extend(fcd)
        recursos.extend(bytes(-len(recursos) % 16))
        filas.append(f'{nombre}::fcd::{audio}::{offset}::{len(fcd)}::{md5(fcd).hexdigest()}::0::1.0::0::0::')
    if not filas:
        raise ValueError('No se indicó ningún clip para el catálogo.')
    salto = b'\r\n' if b'\r\n' in cat else b'\n'
    prefijo = cat if cat.endswith(salto) else cat + salto
    ampliado = prefijo + salto.join(fila.encode('ascii') for fila in filas) + salto
    return f'pack/{audio}', bytes(recursos), ampliado
