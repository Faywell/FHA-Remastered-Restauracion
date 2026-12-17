"""Transporta los cambios editoriales del selector sin copiar la tabla original."""

from hashlib import sha256
from itertools import zip_longest


def preparar(original, traducida, tabla_cls):
    antes, despues = tabla_cls(original), tabla_cls(traducida)
    if (antes.columnas != despues.columnas or antes.filas.keys() != despues.filas.keys()
            or antes.lineas[:2] != despues.lineas[:2] or antes.codificacion != despues.codificacion):
        raise ValueError('Cambió el formato de la tabla del selector.')
    cambios = []
    for numero, (fila, fin) in antes.filas.items():
        nueva, fin_nuevo = despues.filas[numero]
        if fila[0] != nueva[0] or fin != fin_nuevo:
            raise ValueError(f'Cambió la identidad de la fila {numero}.')
        for columna, (base, revision) in enumerate(zip(fila, nueva, strict=True)):
            if base != revision:
                cambios.append([numero, columna, revision])
    espacios = []
    for numero, (linea, revision) in enumerate(zip_longest(antes.lineas, despues.lineas), 1):
        if numero <= 2 or numero in antes.filas or linea == revision:
            continue
        if (linea or '').strip() or (revision or '').strip():
            raise ValueError(f'Cambió una línea fuera de la tabla: {numero}.')
        espacios.append([numero, revision])
    receta = {
        'origen': antes.huella,
        'destino': despues.huella,
        'cambios': cambios,
        'espacios': espacios,
        'lineas': len(despues.lineas),
    }
    if aplicar(original, receta, tabla_cls) != traducida:
        raise ValueError('Los cambios no reproducen la tabla revisada.')
    return receta


def aplicar(original, receta, tabla_cls):
    sha = sha256(original).hexdigest()
    if sha == receta['destino']:
        return original
    migracion = receta.get('revisiones_previas', {}).get(sha)
    if sha != receta['origen'] and migracion is None:
        raise ValueError('El selector del juego corresponde a otra versión o a otro mod.')
    tabla = tabla_cls(original)
    lineas = tabla.lineas.copy()
    modificadas = {}
    for numero, columna, texto in receta['cambios'] if migracion is None else migracion:
        modificadas.setdefault(numero, tabla.filas[numero][0].copy())[columna] = texto
    for numero, campos in modificadas.items():
        lineas[numero - 1] = '::'.join(campos) + '::' + tabla.filas[numero][1]
    if migracion is None:
        lineas.extend([''] * max(0, receta['lineas'] - len(lineas)))
        for numero, revision in receta['espacios']:
            if revision is not None:
                lineas[numero - 1] = revision
        del lineas[receta['lineas']:]
    resultado = ''.join(lineas).encode(tabla.codificacion)
    if sha256(resultado).hexdigest() != receta['destino']:
        raise ValueError('El selector reconstruido no coincide con la traducción revisada.')
    return resultado
