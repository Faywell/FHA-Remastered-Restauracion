"""Rutas del generador local sin comprobaciones dependientes del ejecutable del juego."""

import os
from pathlib import Path


SUPPORTED_GAME_VERSION = '1.0.4.729'
FAN_ARCHIVES = ('data.xp3', 'patch.xp3', 'patch2.xp3', 'patch3.xp3', 'patch_lang_english.xp3',
                'image.xp3', 'fgimage.xp3', 'bgimage.xp3', 'sound.xp3', 'patch_decensor.xp3')
FAN_FILTER = str(Path('Android/xp3filter.tjs'))
RUTAS = {
    'GAME': ('FHAR_GAME', ''),
    'FAN': ('FHAR_FAN', ''),
    'WORK': ('FHAR_WORK', ''),
    'OBB': ('FHAR_GAME', 'obb'),
    'EXE': ('FHAR_GAME', 'hollow-win64vc14-release.exe'),
    'KEYS': ('FHAR_WORK', 'keys'),
    'CACHE': ('FHAR_WORK', 'cache'),
}


def __getattr__(nombre):
    if nombre not in RUTAS:
        raise AttributeError(nombre)
    variable, relativa = RUTAS[nombre]
    raiz = os.environ.get(variable)
    if not raiz:
        raise RuntimeError(f'No se indicó la ruta local que usa el generador ({variable}).')
    return str(Path(raiz) / relativa)
