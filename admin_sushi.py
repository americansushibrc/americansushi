"""Gestor local de precios American Sushi. Ejecutar con python3 admin_sushi_web.py."""
import html
import json
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

FIELDS = {
    "p_12_var": "12 piezas variadas", "p_12_prem": "12 piezas premium",
    "p_20_var": "20 piezas variadas", "p_20_prem": "20 piezas premium",
    "p_30_var": "30 piezas variadas", "p_30_prem": "30 piezas premium",
    "p_45_var": "45 piezas variadas", "p_45_prem": "45 piezas premium",
    "p_hotrolls": "Hot rolls", "burguer_price": "Hamburguesa",
    "p_rabas": "Rabas", "p_empanadas": "Empanadas de salmón",
}
DESKTOP_INDEX = Path.home() / "Desktop" / "Antigravity 2" / "index.html"
LOCAL_INDEX = Path(__file__).resolve().parent / "index.html"

def read_prices(content):
    match = re.search(r"prices:\s*\{([^}]+)\}", content)
    if not match:
        raise ValueError("No se encontró el bloque prices en index.html.")
    values = dict(re.findall(r"""['"]?([a-zA-Z0-9_]+)['"]?\s*:\s*(\d+)""", match.group(1)))
    missing = [key for key in FIELDS if key not in values]
    if missing:
        raise ValueError("Faltan precios en el HTML: " + ", ".join(missing))
    return {key: int(values[key]) for key in FIELDS}

class Editor:
    def format_currency_ar(self, val):
            s = f"{val:,}".replace(",", ".")
            return f"${s}"

    def update_html_content(self, html_content, prices):
            new_version = f"v_{int(time.time())}"
        
            # 1. Actualizar DEFAULT_CONFIG.configVersion
            if "configVersion:" in html_content:
                html_content = re.sub(
                    r"configVersion:\s*['\"][^'\"]+['\"]",
                    f"configVersion: '{new_version}'",
                    html_content
                )
            else:
                html_content = re.sub(
                    r"const DEFAULT_CONFIG = \{",
                    f"const DEFAULT_CONFIG = {{\n    configVersion: '{new_version}',",
                    html_content
                )
        
            # 2. Actualizar valores en DEFAULT_CONFIG.prices
            for key, val in prices.items():
                html_content = re.sub(
                    rf"(['\"]?{key}['\"]?\s*:\s*)[0-9]+",
                    rf"\g<1>{val}",
                    html_content
                )
                html_content = re.sub(
                    rf'(id="cms_{key}"\s+value=")[0-9]+(")',
                    rf"\g<1>{val}\g<2>",
                    html_content
                )
                html_content = re.sub(
                    rf'(value=")[0-9]+("\s+id="cms_{key}")',
                    rf"\g<1>{val}\g<2>",
                    html_content
                )
            
            # 3. Actualizar precios visibles estáticos en el HTML
            piece_sections = [
                ("12", prices.get("p_12_var"), prices.get("p_12_prem")),
                ("20", prices.get("p_20_var"), prices.get("p_20_prem")),
                ("30", prices.get("p_30_var"), prices.get("p_30_prem")),
                ("45", prices.get("p_45_var"), prices.get("p_45_prem")),
            ]
            for pieces, p_var, p_prem in piece_sections:
                if p_var is not None:
                    fmt_var = self.format_currency_ar(p_var)
                    html_content = re.sub(
                        rf'(<h3 class="piece-banner-title">{pieces} PIEZAS</h3>.*?<span class="price-list-title">Variadas</span>.*?<div class="price-list-price">\s*<span>)[0-9$. ]+(</span>)',
                        rf'\g<1>{fmt_var}\g<2>',
                        html_content,
                        count=1,
                        flags=re.DOTALL
                    )
                if p_prem is not None:
                    fmt_prem = self.format_currency_ar(p_prem)
                    html_content = re.sub(
                        rf'(<h3 class="piece-banner-title">{pieces} PIEZAS</h3>.*?<span class="price-list-title">Premium</span>.*?<div class="price-list-price">\s*<span>)[0-9$. ]+(</span>)',
                        rf'\g<1>{fmt_prem}\g<2>',
                        html_content,
                        count=1,
                        flags=re.DOTALL
                    )

            if prices.get("p_hotrolls") is not None:
                fmt_hr = self.format_currency_ar(prices["p_hotrolls"])
                for hr_title in ["Salmón", "Langostinos", "Kanikama", "Atún", "Vegetarianos"]:
                    html_content = re.sub(
                        rf'(<span class="price-list-title">{re.escape(hr_title)}</span>\s*<span class="price-list-separator"></span>\s*<div class="price-list-price">\s*<span>)[0-9$. ]+(</span>)',
                        rf'\g<1>{fmt_hr}\g<2>',
                        html_content,
                        count=1
                    )

            if prices.get("burguer_price") is not None:
                fmt_burg = self.format_currency_ar(prices["burguer_price"])
                html_content = re.sub(
                    r'(id="burguers".*?<div class="price-list-price">\s*<span>)[0-9$. ]+(</span>)',
                    rf'\g<1>{fmt_burg}\g<2>',
                    html_content,
                    count=1,
                    flags=re.DOTALL
                )

            extras_map = [
                ("RABAS", prices.get("p_rabas")),
                ("Empanadas de Salmón (4u)", prices.get("p_empanadas")),
            ]
            for ex_title, ex_price in extras_map:
                if ex_price is not None:
                    fmt_ex = self.format_currency_ar(ex_price)
                    html_content = re.sub(
                        rf'(<span class="price-list-title">{re.escape(ex_title)}</span>\s*<span class="price-list-separator"></span>\s*<div class="price-list-price">\s*<span>)[0-9$. ]+(</span>)',
                        rf'\g<1>{fmt_ex}\g<2>',
                        html_content,
                        count=1
                    )

            return html_content, new_version

def save_prices(path, prices):
    content = path.read_text(encoding="utf-8")
    read_prices(content)
    updated, version = Editor().update_html_content(content, prices)
    if read_prices(updated) != prices:
        raise ValueError("No se pudieron actualizar todos los precios.")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup = path.with_name(path.name + ".bak-" + stamp)
    shutil.copy2(path, backup)
    json_path = path.with_name("prices.json")
    if json_path.exists():
        shutil.copy2(json_path, json_path.with_name(json_path.name + ".bak-" + stamp))
    payload = {"configVersion": version, "updatedAt": datetime.now().isoformat(timespec="seconds"), "prices": prices}
    path.write_text(updated, encoding="utf-8")
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return backup

def publish_prices(path):
    """Publicar únicamente los dos archivos del sitio desde una copia Git existente."""
    folder = path.parent
    if path.name != "index.html":
        raise ValueError("El archivo debe llamarse index.html.")

    def git(*args, allow_failure=False):
        result = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True)
        if result.returncode and not allow_failure:
            raise ValueError(result.stderr.strip() or result.stdout.strip() or "Git no pudo completar la operación.")
        return result

    root = Path(git("rev-parse", "--show-toplevel").stdout.strip()).resolve()
    if root != folder.resolve():
        raise ValueError("Abrí el index.html de la carpeta principal del repositorio Git.")
    branch = git("branch", "--show-current").stdout.strip()
    if not branch:
        raise ValueError("El repositorio debe estar en una rama.")
    upstream = git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}").stdout.strip()
    if upstream != "origin/" + branch:
        raise ValueError("La rama debe seguir a origin/" + branch + ".")
    remote = git("remote", "get-url", "origin").stdout.strip()
    if not (remote.startswith("https://github.com/") or remote.startswith("git@github.com:") or remote.startswith("ssh://git@github.com/")):
        raise ValueError("El repositorio origin debe ser de GitHub.")
    if git("rev-list", "--count", upstream + "..HEAD").stdout.strip() != "0":
        raise ValueError("Hay commits locales pendientes. Revisalos antes de publicar.")
    if git("rev-list", "--count", "HEAD.." + upstream).stdout.strip() != "0":
        raise ValueError("La copia local está atrasada. Actualizala antes de publicar.")
    if git("diff", "--cached", "--quiet", allow_failure=True).returncode:
        raise ValueError("Hay cambios preparados en Git. Terminá esa operación antes de publicar.")
    files = ["index.html", "prices.json"]
    git("add", "--", *files)
    if git("diff", "--cached", "--quiet", allow_failure=True).returncode == 0:
        return "Los archivos ya coinciden con el último commit."
    git("commit", "-m", "Actualizar precios American Sushi", "--", *files)
    git("push", "origin", "HEAD:refs/heads/" + branch)
    return "Precios publicados en GitHub en la rama " + branch + "."

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def page(self, path, values=None, notice=""):
        esc = lambda value: html.escape(str(value), quote=True)
        fields = ""
        if values:
            fields = "".join(
                f'<label>{esc(label)}<input name="{key}" type="number" min="0" step="1" required value="{esc(values[key])}"></label>'
                for key, label in FIELDS.items()
            )
        document = f"""<!doctype html><html lang="es"><meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>American Sushi · Precios</title>
        <style>
        body{{font:16px system-ui;background:#12161e;color:#fff;max-width:850px;margin:30px auto;padding:16px}}
        input,button{{font:inherit;padding:10px;border-radius:6px;border:1px solid #465366}}
        input{{background:#1a222d;color:white;box-sizing:border-box;width:100%;margin:5px 0 12px}}
        button{{background:#f04d0b;color:white;cursor:pointer}} .grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}}
        p{{line-height:1.5}} aside{{color:#f7a072;white-space:pre-wrap}}
        </style><h1>🍣 American Sushi</h1><h2>Gestor de precios</h2>
        <aside>{esc(notice)}</aside>
        <form method="post"><label>Ruta de index.html<input name="path" required value="{esc(path)}"></label>
        <button name="action" value="load">Cargar archivo</button>
        <div class="grid">{fields}</div>
        {('<button name="action" value="save">Guardar precios</button> <button name="action" value="publish">Guardar y publicar en GitHub</button>' if values else '')}</form>
        <p>Al guardar se actualizan index.html y prices.json. Para publicar, usá la copia local del repositorio de GitHub.</p>
        </html>"""
        data = document.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = LOCAL_INDEX if LOCAL_INDEX.exists() else DESKTOP_INDEX
        try:
            values = read_prices(path.read_text(encoding="utf-8"))
            self.page(path, values)
        except (OSError, ValueError) as error:
            self.page(path, notice=str(error))

    def do_POST(self):
        path = Path("")
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 16384:
                raise ValueError("Solicitud demasiado grande.")
            form = parse_qs(self.rfile.read(length).decode("utf-8"))
            path = Path(form["path"][0]).expanduser().resolve()
            if form.get("action") == ["save"]:
                prices = {key: int(form[key][0]) for key in FIELDS}
                if any(value < 0 for value in prices.values()):
                    raise ValueError("Los precios deben ser positivos o cero.")
                backup = save_prices(path, prices)
                notice = "Guardado. Copia anterior: " + str(backup)
                self.page(path, prices, notice)
            elif form.get("action") == ["publish"]:
                prices = {key: int(form[key][0]) for key in FIELDS}
                if any(value < 0 for value in prices.values()):
                    raise ValueError("Los precios deben ser positivos o cero.")
                backup = save_prices(path, prices)
                try:
                    notice = publish_prices(path)
                except (OSError, ValueError) as error:
                    notice = "Guardado localmente. No se pudo publicar: " + str(error)
                self.page(path, prices, notice + "\nCopia anterior: " + str(backup))
            else:
                self.page(path, read_prices(path.read_text(encoding="utf-8")), "Archivo cargado.")
        except (OSError, ValueError, KeyError) as error:
            self.page(path, notice="No se pudo completar la operación: " + str(error))

if __name__ == "__main__":
    server = HTTPServer(("127.0.0.1", 0), Handler)
    url = f"http://127.0.0.1:{server.server_port}/"
    print("Abrí esta dirección en tu navegador:", url, flush=True)
    print("Para cerrar el gestor, presioná Ctrl+C.", flush=True)
    if "--no-browser" not in sys.argv:
        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
