"""Exporta y aplica cambios en campos localizables de tablas DAT de Fate."""

from collections import Counter
from hashlib import sha256
import argparse
import json
from pathlib import Path
import re


COMANDO = re.compile(r"""\[[A-Za-z_][\w-]*(?:\s+(?:[^"'\[\]]|"[^"]*"|'[^']*')*)?\]""")
ETIQUETA = re.compile(r"""</?[a-z][\w-]*(?:\s+(?:[^"'< >]| |"[^"]*"|'[^']*')*)?\s*/?>""")
MARCADOR = re.compile(
    r"\$\$\$[^$]+\$\$\$|\{[\w.]+\}|<[A-Z][A-Z0-9_]*>|%[A-Za-z_][\w]*%|%(?:\d+\$)?[-+#0 ]*\d*(?:\.\d+)?[diouxXeEfFgGcs](?!\w)|%%"
)

FIN_DE_TEXTO = re.compile(r"(?:\[(?:lr|r|p|rf|nolr)(?: [^\]]*)?\] ?)+$")


def separar_fin(linea):
    cuerpo = linea.rstrip("\r\n")
    return cuerpo, linea[len(cuerpo):]


class Tabla:
    def __init__(self, datos):
        self.huella = sha256(datos).hexdigest()
        self.codificacion = "utf-8-sig" if datos.startswith(b"\xef\xbb\xbf") else "utf-8"
        texto = datos.decode(self.codificacion)
        self.lineas = re.findall(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+$", texto)
        if len(self.lineas) < 2 or separar_fin(self.lineas[0])[0] != "DAT":
            raise ValueError("Falta la cabecera DAT.")
        esquema, _ = separar_fin(self.lineas[1])
        if not esquema.endswith("::"):
            raise ValueError("Falta el delimitador final del esquema.")
        definiciones = [campo.split("=", 1) for campo in esquema[:-2].split("::")]
        columnas = dict(definiciones)
        if len(columnas) != len(definiciones):
            raise ValueError("El esquema contiene columnas repetidas.")
        self.columnas = tuple(columnas)
        self.localizables = {nombre for nombre, tipo in columnas.items() if tipo == "lstr"}
        self.filas = {}
        for numero, linea in enumerate(self.lineas[2:], 3):
            cuerpo, fin = separar_fin(linea)
            if not cuerpo:
                continue
            campos = cuerpo[:-2].split("::")
            if not cuerpo.endswith("::") or len(campos) != len(self.columnas):
                raise ValueError(f"Cantidad de campos incorrecta en la línea {numero}.")
            self.filas[numero] = campos, fin

    def exportar(self):
        for numero, (campos, _) in self.filas.items():
            for nombre, valor in zip(self.columnas, campos, strict=True):
                if nombre in self.localizables and valor.strip():
                    yield {
                        "linea": numero,
                        "columna": nombre,
                        "id": campos[0],
                        "original": valor,
                        "traduccion": None,
                    }

    def aplicar(self, cambios, huella):
        if huella != self.huella:
            raise ValueError("La traducción corresponde a otra versión de la tabla.")
        lineas = self.lineas.copy()
        filas_editadas = {}
        utilizados = set()
        for cambio in cambios:
            traduccion = cambio["traduccion"]
            if traduccion is None:
                continue
            numero, columna = cambio["linea"], cambio["columna"]
            clave = numero, columna
            if clave in utilizados or numero not in self.filas or columna not in self.localizables:
                raise ValueError(f"Edición repetida o fuera del esquema: {clave}")
            utilizados.add(clave)
            campos, _ = self.filas[numero]
            indice = self.columnas.index(columna)
            original = campos[indice]
            if cambio["original"] != original or cambio["id"] != campos[0]:
                raise ValueError(f"La edición no corresponde al campo original: {clave}")
            validar_campo(original, traduccion, clave)
            filas_editadas.setdefault(numero, campos.copy())[indice] = traduccion
        for numero, campos in filas_editadas.items():
            _, fin = self.filas[numero]
            lineas[numero - 1] = "::".join(campos) + "::" + fin
        return "".join(lineas).encode(self.codificacion)


def validar_campo(original, traduccion, clave):
    if not isinstance(traduccion, str) or not traduccion.strip():
        raise ValueError(f"Campo sin contenido: {clave}")
    if "::" in traduccion or "\0" in traduccion or traduccion.splitlines() != [traduccion]:
        raise ValueError(f"El campo introduce un separador de tabla: {clave}")
    if original.count("\t") != traduccion.count("\t"):
        raise ValueError(f"Se alteraron los tabuladores de la interfaz: {clave}")
    for limpiar in (str.lstrip, str.rstrip):
        if len(original) - len(limpiar(original, " ")) != len(traduccion) - len(limpiar(traduccion, " ")):
            raise ValueError(f"Se alteraron los espacios de alineación: {clave}")
    if COMANDO.findall(original) != COMANDO.findall(traduccion):
        raise ValueError(f"Se alteraron los comandos o su orden: {clave}")
    fin = FIN_DE_TEXTO.search(original)
    if fin and not traduccion.endswith(fin[0]):
        raise ValueError(f"El comando de cierre debe quedar al final del campo: {clave}")
    if ETIQUETA.findall(original) != ETIQUETA.findall(traduccion):
        raise ValueError(f"Se alteraron las etiquetas de formato o su orden: {clave}")
    if Counter(MARCADOR.findall(original)) != Counter(MARCADOR.findall(traduccion)):
        raise ValueError(f"Se alteraron los marcadores de sustitución: {clave}")


def principal():
    parser = argparse.ArgumentParser(description=__doc__)
    modos = parser.add_subparsers(dest="modo", required=True)
    exportar = modos.add_parser("exportar")
    aplicar = modos.add_parser("aplicar")
    for modo in (exportar, aplicar):
        modo.add_argument("original", type=Path)
        modo.add_argument("traduccion", type=Path)
    aplicar.add_argument("salida", type=Path)
    args = parser.parse_args()
    tabla = Tabla(args.original.read_bytes())
    if args.modo == "exportar":
        contenido = {"sha256_origen": tabla.huella, "entradas": list(tabla.exportar())}
        ruta = args.traduccion
        datos = (json.dumps(contenido, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    else:
        contenido = json.loads(args.traduccion.read_text(encoding="utf-8-sig"))
        ruta = args.salida
        datos = tabla.aplicar(contenido["entradas"], contenido["sha256_origen"])
    with ruta.open("xb") as destino:
        destino.write(datos)


if __name__ == "__main__":
    principal()
