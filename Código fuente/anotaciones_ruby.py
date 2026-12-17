"""Aplica lecturas localizadas sobre anotaciones ruby revisadas individualmente."""

import re


RUBY = re.compile(r'\[ruby text=(?:"[^"]*"|[^\s\]]+)(?: (?:char=[1-9][0-9]*|o2o=1))?\]')
LECTURA = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿĀ-žŒœŋŊ0-9 ,.¿?¡!…'·-]+")


def localizar(texto, anotaciones, clave):
    """Verifica el comando y la palabra anotada antes de cambiar la lectura."""
    marcas = list(RUBY.finditer(texto))
    reemplazos = {}
    for anotacion in anotaciones:
        marca = anotacion['marca']
        lectura = anotacion.get('lectura')
        redundante = anotacion.get('retirar_redundante', False)
        ancla = anotacion['ancla']
        compatibles = [m for m in marcas if m.group() == marca and texto.startswith(ancla, m.end())]
        if (len(compatibles) != 1 or not ancla or not all(c.isalpha() or c in " '-" for c in ancla)
                or (redundante and lectura is not None)
                or (not redundante and (not lectura or lectura != lectura.strip() or not LECTURA.fullmatch(lectura)))):
            raise ValueError(f'Anotación ruby ambigua o no válida: {clave}')
        intervalo = compatibles[0].span()
        if intervalo in reemplazos:
            raise ValueError(f'Anotación ruby duplicada: {clave}')
        hasta = intervalo[1] + len(ancla)
        if hasta < len(texto) and texto[hasta].isalpha():
            raise ValueError(f'El ancla ruby termina dentro de una palabra: {clave}')
        reemplazos[intervalo] = '' if redundante else f'[ruby text="{lectura}" char={len(ancla)}]'
    for (inicio, fin), comando in sorted(reemplazos.items(), reverse=True):
        texto = texto[:inicio] + comando + texto[fin:]
    return texto


def aplicar(datos, anotaciones, tabla_cls):
    """Actúa después de la validación de los campos y conserva toda la demás sintaxis."""
    if not anotaciones:
        return datos
    tabla = tabla_cls(datos)
    lineas = tabla.lineas.copy()
    cambios = {}
    pendientes = anotaciones.copy()
    for campo in tabla.exportar():
        clave = campo['id'], campo['columna']
        if clave not in pendientes:
            continue
        numero = campo['linea']
        fila, _ = tabla.filas[numero]
        valores = cambios.setdefault(numero, fila.copy())
        valores[tabla.columnas.index(campo['columna'])] = localizar(
            campo['original'], pendientes.pop(clave), clave)
    if pendientes:
        raise ValueError(f'Hay lecturas ruby en campos ausentes: {tuple(pendientes)}')
    for numero, campos in cambios.items():
        _, fin = tabla.filas[numero]
        lineas[numero - 1] = '::'.join(campos) + '::' + fin
    return ''.join(lineas).encode(tabla.codificacion)
