"""Carga tablas de formato a partir de datos locales verificados."""

from hashlib import sha256
from pathlib import Path

import config


SOMEKEY = {
    'file': 'SomeKey.bin', 'size': 5120, 'exe_offset': 38832368,
    'sha256': 'dcbac549cf95c8f0c967dea0085b571afac4ae968e5b91915f8f782f8e59557d',
}
DECRYPTKEY = {
    'file': 'decryptKey.bin', 'size': 65536,
    'sha256': 'c1e33e960ea90a6de71b752ef256e72124943e27671a2fb48ff2f79ca1ca050c',
}


def validar(datos, especificacion):
    if len(datos) != especificacion['size'] or sha256(datos).hexdigest() != especificacion['sha256']:
        raise ValueError(f"La tabla {especificacion['file']} no corresponde a la versión compatible.")
    return datos


def ensure_keys(allow_download=False):
    raiz = Path(config.KEYS)
    ruta = raiz / SOMEKEY['file']
    if ruta.is_file():
        validar(ruta.read_bytes(), SOMEKEY)
    else:
        with Path(config.EXE).open('rb') as origen:
            origen.seek(SOMEKEY['exe_offset'])
            datos = validar(origen.read(SOMEKEY['size']), SOMEKEY)
        with ruta.open('xb') as salida:
            salida.write(datos)
    archivo_fpd = raiz / DECRYPTKEY['file']
    return validar(archivo_fpd.read_bytes(), DECRYPTKEY)
