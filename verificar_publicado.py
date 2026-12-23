"""
verificar_publicado.py -- Revisa que el sitio muestre lo que debe y nada mas.

Lee la lista `exclude:` de _config.yml y los archivos del repo, y comprueba:
  1. que ninguna pagina pida un archivo excluido (sin red);
  2. con --url, que en el sitio ya publicado lo interno de 404 y el resto 200.

    python verificar_publicado.py
    python verificar_publicado.py --url=https://feninvestmentgroup.com

Se corre en el repo que publica ese sitio (el espejo, para el dominio oficial).
Las fotos no se piden una por una: se revisa una muestra. Sale con 1 si algo falla.
"""
from __future__ import annotations
import concurrent.futures as cf
import fnmatch
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

RAIZ = pathlib.Path(__file__).resolve().parent


def reglas() -> list[str]:
    texto = (RAIZ / "_config.yml").read_text(encoding="utf-8").split("exclude:", 1)[1]
    return [m.strip().strip('"') for m in re.findall(r"^\s+- (.+)$", texto, re.M)]


def excluido(ruta: str, rs: list[str]) -> bool:
    """Como Jekyll 3.10 (EntryFilter#glob_include?): comodin o «empieza con»."""
    return any(fnmatch.fnmatchcase(ruta, r) or ruta.startswith(r.rstrip("/")) for r in rs)


def estado(url: str) -> int:
    for intento in range(3):
        try:
            pedido = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(pedido, timeout=25) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
        except OSError:
            time.sleep(1 + intento)
    return 0


def main() -> int:
    rs = reglas()
    salida = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files"], cwd=RAIZ,
                            capture_output=True, text=True, encoding="utf-8", check=True).stdout
    todos = [f for f in salida.split("\n") if f and f != "CNAME" and not any(p[0] in "._" for p in f.split("/"))]
    dentro = [f for f in todos if excluido(f, rs)]
    fuera = [f for f in todos if f not in set(dentro)]
    print(f"{len(dentro)} archivos internos, {len(fuera)} publicos")

    malos = []
    for f in fuera:
        if f.endswith((".html", ".js", ".webmanifest")):
            t = (RAIZ / f).read_text(encoding="utf-8", errors="replace")
            t = re.sub(r"/\*.*?\*/|<!--.*?-->|^\s*//.*$", " ", t, flags=re.S | re.M)  # sin comentarios
            for x in dentro:
                if re.search(r"""["'(/]""" + re.escape(x.split("/")[-1]) + r"""["')?#]""", t):
                    malos.append(f"{f} pide {x}, que no se publica")

    url = next((a[6:].rstrip("/") for a in sys.argv[1:] if a.startswith("--url=")), "")
    if url:
        media = [f for f in fuera if f.startswith(("fotos/", "og/", "torneo/e/", "logos/"))]
        muestra = media[:: max(1, len(media) // 25)]
        pedir = [(f, 404) for f in dentro] + [(f, 200) for f in fuera if f not in set(media)] \
            + [(f, 200) for f in muestra]
        # Jekyll tambien convertia cada .md en una pagina .html
        pedir += [(f[:-3] + ".html", 404) for f in dentro if f.endswith(".md")]
        marca = f"?v={int(time.time())}"  # para no leer una copia vieja de la red
        with cf.ThreadPoolExecutor(8) as ex:
            vistos = list(ex.map(lambda p: estado(f"{url}/{urllib.parse.quote(p[0])}{marca}"), pedir))
        for (f, quiero), hay in zip(pedir, vistos):
            if hay != quiero:
                malos.append(f"{f}: responde {hay}, deberia {quiero}")
        print(f"{len(pedir)} direcciones revisadas en {url}")

    for m in malos[:60]:
        print("  FALLA", m)
    print(f"{len(malos)} problema(s)." if malos else "Todo calza.")
    return 1 if malos else 0


if __name__ == "__main__":
    sys.exit(main())
