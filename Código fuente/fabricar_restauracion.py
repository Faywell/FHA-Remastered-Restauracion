"""Genera, compone e instala la restauración desde las dos instalaciones locales."""

from collections import deque
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from entradas_locales import origen_desde_data, remastered_desde_marcador
from instalar_paquetes import consultar, ejecutar
from modos_preparados import activar, conservar
from preparar_paquetes import preparar, VARIANTES
from progreso_instalacion import Fase, sin_avance


@dataclass(frozen=True)
class Insumos:
    generador: Path
    clave_fpd: Path
    semilla_epk: Path
    receta_editorial: Path
    receta_voces: Path
    codificador: Path
    configuracion: Path

    @classmethod
    def desde(cls, raiz):
        raiz = raiz.resolve(strict=True)
        return cls(raiz / 'Núcleo', raiz / 'decryptKey.bin', raiz / 'SomeKey.bin',
                   raiz / 'Textos españoles.json', raiz / 'Voces identificadas.json',
                   raiz / 'ffmpeg.exe', raiz)


def fabricar(data_xp3, pack00m, modo, insumos, zona, *, laboratorio=False, base_de_prueba=None,
             firma_preparacion=None, reinstalar=False, informar=sin_avance):
    origen = origen_desde_data(data_xp3)
    remastered = remastered_desde_marcador(pack00m)
    zona = zona.resolve(strict=True)
    if laboratorio and not remastered.resolve().is_relative_to(zona):
        raise ValueError('Para instalar una prueba, el Remastered debe ser una copia aislada bajo Temporales.')

    receta = json.loads(insumos.receta_editorial.read_text(encoding='utf-8'))
    if not laboratorio and (receta['solo_laboratorio'] or receta['pendientes']):
        raise ValueError('La traducción de la restauración todavía está en revisión editorial.')
    consultar(pack00m)
    if base_de_prueba and not laboratorio:
        raise ValueError('Un banco ya generado solo se puede reutilizar en una prueba aislada.')
    sys.path.insert(1, str(insumos.generador.resolve(strict=True)))

    with TemporaryDirectory(prefix='FHA-preparación-', dir=zona) as temporal:
        espacio = Path(temporal)
        banco, listo = espacio / 'banco', espacio / 'paquetes'
        if base_de_prueba is not None:
            banco = base_de_prueba.resolve(strict=True)
            comprobacion = banco / 'Generación local comprobada.json'
            sello = json.loads(comprobacion.read_text(encoding='utf-8'))
            if VARIANTES[modo] not in sello['variantes']:
                raise ValueError('El banco de prueba no contiene el modo indicado.')
        else:
            informar(7, Fase.PREPARAR)
            generar_banco(data_xp3, pack00m, modo, insumos, espacio, banco, informar)

        informar(55, Fase.ESPANOL)
        informe = preparar(remastered, banco, insumos.configuracion, listo, modo, laboratorio,
                           origen_2005=origen, ffmpeg=insumos.codificador, receta_editorial=insumos.receta_editorial,
                           receta_sonora=insumos.receta_voces, zona_laboratorio=zona, informar=informar)
        informar(91, Fase.PAQUETES)
        def avance_activacion(fraccion):
            informar(94 + 2 * fraccion, Fase.ACTIVAR)

        if firma_preparacion:
            conservar(pack00m, modo, firma_preparacion, listo, informe['sha256'])
            activo = activar(pack00m, modo, firma_preparacion, reinstalar=reinstalar, avance=avance_activacion)
            if activo is None:
                raise ValueError('La preparación guardada desapareció antes de activarla.')
            informe['sha256'] = activo
        else:
            ejecutar(pack00m, listo, modo, huellas_esperadas=informe['sha256'],
                     reinstalar=reinstalar, avance=avance_activacion)
        return informe


def generar_banco(data_xp3, pack00m, modo, insumos, espacio, banco, informar=sin_avance):
    opciones = [
        str(data_xp3.resolve(strict=True)), str(pack00m.resolve(strict=True)), str(banco),
        str(insumos.generador), str(insumos.clave_fpd), '--modo', VARIANTES[modo],
        '--clave-epk', str(insumos.semilla_epk.resolve(strict=True)), '--zona-temporal', str(espacio),
        '--informar-avance',
    ]
    if getattr(sys, 'frozen', False):
        comando = [sys.executable, 'generar-base', *opciones]
    else:
        comando = [sys.executable, '-B', str(Path(__file__).with_name('generar_base_local.py')), *opciones]

    entorno = {**os.environ, 'TEMP': str(espacio), 'TMP': str(espacio), 'PYTHONIOENCODING': 'utf-8'}
    diagnostico = deque(maxlen=60)
    with subprocess.Popen(comando, cwd=espacio, env=entorno, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          encoding='utf-8', errors='replace', creationflags=subprocess.CREATE_NO_WINDOW) as proceso:
        for linea in proceso.stdout:
            if not linea.startswith('FHA_AVANCE '):
                diagnostico.append(linea)
                continue
            _, porcentaje, fase = linea.split()
            informar(int(porcentaje), Fase(int(fase)))
        if proceso.wait():
            raise ValueError('No se pudo generar la restauración desde los archivos seleccionados.\n'
                             + ''.join(diagnostico).strip())
