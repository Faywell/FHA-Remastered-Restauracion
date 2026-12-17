"""Estado y operaciones transaccionales del instalador de restauración."""

import argparse
from contextlib import contextmanager, nullcontext
from ctypes import WinDLL, WinError, get_last_error
from ctypes import wintypes
import json
from pathlib import Path
import sys
from subprocess import SubprocessError
from tempfile import gettempdir

from entradas_locales import origen_desde_data, remastered_desde_marcador
from instalar_paquetes import MODOS, PAQUETES, consultar, ejecutar
from modos_preparados import activar, disponibilidades, firma_de_preparacion, retirar_preparaciones
from progreso_instalacion import Fase, registrar_en


@contextmanager
def bloquear_traduccion(remastered):
    """Comparte la exclusión del instalador español mientras se operan los paquetes."""
    kernel = WinDLL('kernel32', use_last_error=True)
    crear = kernel.CreateFileW
    crear.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                      wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    crear.restype = wintypes.HANDLE
    cerrar = kernel.CloseHandle
    cerrar.argtypes = (wintypes.HANDLE,)
    cerrar.restype = wintypes.BOOL

    sincronizacion = remastered.resolve() / '.fate-es.instalacion.lock'
    lectura_escritura = 0xc0000000
    crear_nuevo = 1
    temporal = 0x100
    borrar_al_cerrar = 0x04000000
    abrir_sin_seguir_enlaces = 0x00200000
    handle = crear(str(sincronizacion), lectura_escritura, 0, None, crear_nuevo,
                   temporal | borrar_al_cerrar | abrir_sin_seguir_enlaces, None)
    if handle == wintypes.HANDLE(-1).value:
        error = get_last_error()
        if error in {32, 33, 80, 183}:
            raise ValueError('Hay otra instalación o restauración en curso. Espera a que termine y vuelve a intentarlo.')
        raise WinError(error)
    try:
        yield
    finally:
        cerrar(handle)



def recibir_preparados(carpeta, modo, laboratorio):
    informe = json.loads((carpeta / 'Comprobación de paquetes.json').read_text(encoding='utf-8'))
    if informe['modo'] != modo:
        raise ValueError('La variante preparada no coincide con la seleccionada.')
    if not laboratorio and (informe['solo_laboratorio'] or informe['campos_pendientes']):
        raise ValueError('La variante todavía está en revisión editorial.')
    archivos = informe['sha256']
    if set(archivos) != set(PAQUETES):
        raise ValueError('La preparación no identifica los dos paquetes de restauración.')
    return archivos


def principal():
    if len(sys.argv) > 1 and sys.argv[1] == 'generar-base':
        from generar_base_local import principal as generar_base
        generar_base(sys.argv[2:])
        return
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding='utf-8')
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('operacion', choices=('estado', 'aplicar', 'desactivar', 'quitar'))
    cli.add_argument('marcador', type=Path)
    cli.add_argument('--datos-2005', type=Path)
    cli.add_argument('--preparados', type=Path)
    cli.add_argument('--insumos', type=Path)
    cli.add_argument('--base-de-prueba', type=Path)
    cli.add_argument('--modo', choices=MODOS)
    cli.add_argument('--laboratorio', type=Path)
    cli.add_argument('--respuesta', type=Path)
    cli.add_argument('--progreso', type=Path)
    cli.add_argument('--listar-modos', action='store_true')
    cli.add_argument('--reinstalar', action='store_true')
    args = cli.parse_args()
    informar = registrar_en(args.progreso)

    def responder(estado=None, detalle=None, modos=0):
        if args.respuesta:
            # El proceso padre proporciona una ruta nueva dentro de su directorio de trabajo.
            with args.respuesta.open('x', encoding='utf-8', newline='\n') as archivo:
                archivo.write((estado or 'error') + '\n')
                if detalle:
                    archivo.write(detalle)
                elif args.listar_modos:
                    archivo.write(f'modos={modos}')
        else:
            datos = {'correcto': not detalle}
            datos['detalle' if detalle else 'estado'] = detalle or estado
            print(json.dumps(datos, ensure_ascii=False))

    try:
        informar(2, Fase.ENTRADAS)
        remastered = remastered_desde_marcador(args.marcador)
        laboratorio = args.laboratorio
        if laboratorio and (laboratorio.resolve().name != 'Temporales'
                            or not remastered.resolve().is_relative_to(laboratorio.resolve())):
            raise ValueError('La prueba debe usar una instalación aislada dentro de Temporales.')
        bloqueo = nullcontext() if args.operacion == 'estado' else bloquear_traduccion(remastered)
        with bloqueo:
            integrados = Path(__file__).resolve().parent / 'preparador'
            firma = firma_de_preparacion(remastered, integrados) if integrados.is_dir() and not laboratorio else None
            if args.operacion == 'aplicar':
                if args.modo is None:
                    raise ValueError('Indica el modo de restauración.')
                if args.preparados:
                    if args.datos_2005 is None:
                        raise ValueError('Indica data.xp3 para verificar los paquetes preparados.')
                    origen_desde_data(args.datos_2005)
                    esperadas = recibir_preparados(args.preparados, args.modo, laboratorio)
                    ejecutar(args.marcador, args.preparados, args.modo, huellas_esperadas=esperadas,
                             reinstalar=args.reinstalar,
                             avance=lambda fraccion: informar(15 + 79 * fraccion, Fase.ACTIVAR))
                elif not activar(args.marcador, args.modo, firma, reinstalar=args.reinstalar,
                                 avance=lambda fraccion: informar(15 + 79 * fraccion, Fase.ACTIVAR)):
                    if args.datos_2005 is None:
                        if args.reinstalar:
                            raise ValueError('No hay una copia preparada íntegra. Selecciona data.xp3 de 2005 para reconstruirla.')
                        raise ValueError('Este modo todavía no está preparado. Selecciona data.xp3 para generarlo.')
                    from fabricar_restauracion import fabricar, Insumos
                    if args.insumos and not laboratorio:
                        raise ValueError('Solo una prueba aislada admite insumos externos.')
                    ruta = args.insumos or integrados
                    if not ruta.is_dir():
                        raise ValueError('Este instalador todavía no contiene el preparador completo.')
                    fabricar(args.datos_2005, args.marcador, args.modo, Insumos.desde(ruta),
                             laboratorio or Path(gettempdir()), laboratorio=bool(laboratorio),
                             base_de_prueba=args.base_de_prueba, firma_preparacion=firma,
                             reinstalar=args.reinstalar, informar=informar)
            elif args.operacion in {'desactivar', 'quitar'}:
                informar(8, Fase.RETIRAR)
                if consultar(args.marcador) != 'desactivada':
                    ejecutar(args.marcador, avance=lambda fraccion: informar(20 + 62 * fraccion, Fase.RETIRAR))
                if args.operacion == 'quitar':
                    informar(86, Fase.LIMPIAR)
                    retirar_preparaciones(args.marcador.parent,
                                          avance=lambda fraccion: informar(86 + 8 * fraccion, Fase.LIMPIAR))
            informar(97, Fase.FINAL)
            estado = consultar(args.marcador)
            modos = disponibilidades(args.marcador.parent, firma) if args.listar_modos else 0
    except (OSError, RuntimeError, ValueError, KeyError, ImportError, SubprocessError) as error:
        responder(detalle=str(error))
        raise SystemExit(1) from error
    responder(estado=estado, modos=modos)


if __name__ == '__main__':
    principal()
