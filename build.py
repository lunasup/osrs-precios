#!/usr/bin/env python3
"""Build del sitio estático OSRS precios (GitHub Pages) desde los MD.

Uso: /tmp/osrs-venv/bin/python build.py
Lee los MD de ~/workspace/your_files, aplica el scrub de privacidad
(ver SCRUBS) y escribe HTML en este mismo directorio.

Traducción del cuerpo (EN): body_i18n.json mapea el inner HTML exacto en
español de cada bloque del cuerpo (párrafo, ítem de lista, celda, título)
a su traducción en inglés. En el build, cada bloque se etiqueta con
data-i18n-html="b_NNNN" y se regenera i18n.js (claves de interfaz desde
i18n_ui.json + claves del cuerpo). El árabe (ar) conserva el texto en
español. Si un texto del MD cambia, su clave deja de coincidir y el build
falla en voz alta en vez de dejar el texto sin traducir.

Comparación de Home: al inicio del build se ejecuta
~/workspace/osrs-precios-work/build_index.py, que fusiona
index_parts/<server>.json en prices-index.json; compare.js (solo en
index.html) lee ese índice y compara precios entre servidores.
"""
import json
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
import markdown

HOME = Path.home()
SRC = HOME / "workspace" / "your_files"
COMP = SRC / "comparar-precios"
OUT = Path(__file__).resolve().parent
WORK = HOME / "workspace" / "osrs-precios-work"

# --- Privacidad -----------------------------------------------------------
# Los identificadores y frases sensibles se construyen por concatenación
# para que ni siquiera este script los contenga como literales.
_USR1 = "dark" + "lord19990"          # usuario de Discord (respaldo)
_USR2 = "luna" + "sup"                # usuario de Discord (personal)
_USR3 = "Sap" + "phire"               # personal de un servidor
_DSP = "Back" + "up"                  # nombre visible de la cuenta respaldo
_PROP5 = "propuesta-intermedia-" + "5"

# Reemplazos (en orden) para eliminar identificadores personales de los MD.
SCRUBS = [
    ("respaldo " + _DSP + " / " + _USR1, "una cuenta de respaldo"),
    ("respaldo (" + _USR1 + ", display name \"" + _DSP +
     "\", estado Invisible)", "una cuenta de respaldo (estado Invisible)"),
    ("respaldo (" + _USR1 + ", display name \"" + _DSP + "\")",
     "una cuenta de respaldo"),
    ("cuenta respaldo (" + _USR1 + ", «" + _DSP + "»)",
     "una cuenta de respaldo"),
    ("respaldo `" + _USR1 + "` (\"" + _DSP + "\"), estado Invisible",
     "una cuenta de respaldo (estado Invisible)"),
    ("No se inició sesión como Luna/" + _USR2 + ".",
     "No se inició sesión con la cuenta personal."),
    ("3 mensajes de " + _USR3 + ", del 10/10/26",
     "3 mensajes del personal de Machines, del 10/10/26"),
    ("publica mensajes como Luna", "publica mensajes visibles con la cuenta personal"),
    ("publica un mensaje visible como Luna", "publica mensajes visibles con la cuenta personal"),
]
# Red de seguridad: si queda algún identificador, que falle el build.
FORBIDDEN = [_USR1, _USR2, _USR3, _DSP, _PROP5]

PAGES = [
    # (source md, output html, page title, h1, title i18n key, h1 i18n key)
    (SRC / "osrs-machines-precios-completos.md", "machines.html",
     "OSRS Machines — Lista de precios completa", "OSRS Machines",
     "title_machines", None),
    (COMP / "tons-of-xp-precios.md", "tons.html",
     "TONS of XP — Precios", "TONS of XP", "title_tons", None),
    (COMP / "neer-death-precios.md", "neer.html",
     "Neer Death — Precios", "Neer Death", "title_neer", None),
    (COMP / "bald-precios.md", "bald.html",
     "Bald — Precios", "Bald", "title_bald", None),
    (COMP / "lorax-precios.md", "lorax.html",
     "Lorax Services — Precios", "Lorax Services", "title_lorax", None),
    (COMP / "elite-services-precios.md", "elite.html",
     "Elite Services — Precios", "Elite Services", "title_elite", None),
    (COMP / "kings-boosting-precios.md", "kings.html",
     "Kings Boosting — Precios", "Kings Boosting", "title_kings", None),
    (COMP / "propuesta-intermedia-6-servidores.md", "propuesta.html",
     "Propuesta intermedia — Precios Machines vs 6 servidores",
     "Propuesta intermedia", "title_propuesta", "h1_propuesta"),
]

# Etiquetas de navegación que se traducen (las demás son nombres propios).
NAV_KEYS = {"Inicio": "nav_inicio", "Propuesta": "nav_propuesta"}

NAV = [
    ("index.html", "Inicio"),
    ("machines.html", "Machines"),
    ("tons.html", "TONS"),
    ("neer.html", "Neer"),
    ("bald.html", "Bald"),
    ("lorax.html", "Lorax"),
    ("elite.html", "Elite"),
    ("kings.html", "Kings"),
    ("propuesta.html", "Propuesta"),
]

SEARCH_JS = """
<script>
document.getElementById('buscar').addEventListener('input', function (e) {
  var q = e.target.value.trim().toLowerCase();
  var shown = 0;
  document.querySelectorAll('main li, main tbody tr, main .card').forEach(function (el) {
    if (el.closest && el.closest('#comparar')) return; // la tabla de comparación no se filtra
    var hit = !q || el.textContent.toLowerCase().includes(q);
    el.style.display = hit ? '' : 'none';
    if (hit) shown++;
  });
  document.getElementById('sin-resultados').style.display =
    (q && shown === 0) ? 'block' : 'none';
});
</script>
"""

SEARCH_BOX = """
<div class="buscador">
  <label for="buscar" data-i18n="search_label">Buscar en esta página:</label>
  <input type="search" id="buscar" placeholder="Ej.: SOTE, quiver, synapse…" autocomplete="off" data-i18n-placeholder="search_placeholder">
  <p id="sin-resultados" class="sin-resultados" style="display:none" data-i18n="search_noresults">Sin resultados para esa búsqueda.</p>
</div>
"""

LANG_SWITCH = """
<div class="lang-switch" role="group" aria-label="Idioma / Language / اللغة">
  <button type="button" data-lang="es" class="active" aria-pressed="true">ES</button>
  <button type="button" data-lang="en" aria-pressed="false">EN</button>
  <button type="button" data-lang="ar" aria-pressed="false">عربي</button>
</div>
"""

# Panel de comparación (solo en Home): compare.js lo rellena al escribir.
COMPARE_HTML = """
<div id="comparar" class="comparar" hidden></div>
<p class="comparar-pista" data-i18n="cmp_hint">Prueba: 200 kc bandos, infernal, venator, sote…</p>
"""


def scrub(text: str, fname: str) -> str:
    for old, new in SCRUBS:
        text = text.replace(old, new)
    # Quitar la línea de Fuentes que cita el archivo de 5 servidores
    # (reemplazado por la versión de 6; el archivo no va en el sitio).
    text = re.sub(r"^.*" + _PROP5 + r"-servidores\.md.*\n?",
                  "", text, flags=re.MULTILINE)
    return text


def check_forbidden(text: str, fname: str) -> None:
    for bad in FORBIDDEN:
        if bad in text:
            raise SystemExit(f"PRIVACIDAD: '{bad}' sigue presente en {fname}")


def md_to_html(md_text: str) -> str:
    return markdown.markdown(
        md_text, extensions=["tables", "fenced_code", "sane_lists", "toc"]
    )


def page(title: str, h1: str, body: str, search: bool = False,
         title_key: str = None, h1_key: str = None,
         compare: bool = False) -> str:
    nav = "".join(
        f'<a href="{href}"' +
        (f' data-i18n="{NAV_KEYS[label]}"' if label in NAV_KEYS else "") +
        f'>{label}</a>'
        for href, label in NAV)
    search_html = SEARCH_BOX if search else ""
    compare_html = COMPARE_HTML if compare else ""
    js = SEARCH_JS if search else ""
    compare_js = '<script src="compare.js"></script>' if compare else ""
    title_attr = f' data-i18n="{title_key}"' if title_key else ""
    h1_attr = f' data-i18n="{h1_key}"' if h1_key else ""
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title{title_attr}>{title}</title>
<link rel="stylesheet" href="style.css">
</head>
<body>
<header class="top">
  <div class="wrap">
    <a class="brand" href="index.html" data-i18n="brand">Comparación de precios OSRS</a>
    <nav>{nav}</nav>
    {LANG_SWITCH}
  </div>
</header>
<main class="wrap">
  <h1{h1_attr}>{h1}</h1>
  {search_html}
  {compare_html}
  {body}
</main>
<footer class="wrap">
  <p data-i18n="footer">Precios tal como los publica cada servidor (extracción del 9 de noviembre de 2026; revisión y actualización del 15 de diciembre de 2026). Sin afiliación con ninguno de los servidores. Los precios pueden cambiar; verifica siempre en el servidor antes de cotizar.</p>
</footer>
<script src="i18n.js"></script>
{compare_js}
{js}
</body>
</html>
"""


# Intro/método de la propuesta: prefijos exactos del HTML generado desde
# el MD (línea Fecha, título Método y su párrafo). Solo se les añade el
# atributo data-i18n-html; el texto traducido vive en i18n.js.
PROP_I18N = [
    ("<p>Fecha: lunes 2026-11-09,",
     '<p data-i18n-html="prop_fecha">Fecha: lunes 2026-11-09,'),
    ('<h2 id="metodo-el-mismo-de-la-propuesta-de-5-servidores-a-validar-por-la-usuaria">',
     '<h2 id="metodo-el-mismo-de-la-propuesta-de-5-servidores-a-validar-por-la-usuaria" data-i18n-html="prop_metodo_h">'),
    ("<p>Precio intermedio = punto medio",
     '<p data-i18n-html="prop_metodo_p">Precio intermedio = punto medio'),
]


# --- Traducción del cuerpo (es -> en) ------------------------------------
# body_i18n.json: {inner_html_es: {"key": "b_NNNN", "en": inner_html_en}}
BODY_I18N_FILE = OUT / "body_i18n.json"
I18N_UI_FILE = OUT / "i18n_ui.json"
I18N_JS_FILE = OUT / "i18n.js"

# Bloques que pueden llevar traducción: hojas (sin descendientes de
# bloque). h1 es el título que viene del MD (el h1 de la plantilla se
# añade después del etiquetado, así que nunca se toca aquí).
_I18N_BLOCK = {"p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "td", "th",
               "blockquote"}
_I18N_BLOCK_DESC = _I18N_BLOCK | {"table", "ul", "ol", "pre", "div", "hr",
                                  "thead", "tbody", "tr"}
_I18N_VOID = {"br", "hr", "img", "input", "meta", "link"}


class _Node:
    def __init__(self, tag, attrs, start, start_end):
        self.tag = tag
        self.attrs = dict(attrs)
        self.start = start
        self.start_end = start_end
        self.end = None
        self.children = []
        self.parent = None


class _TreeParser(HTMLParser):
    """Parser mínimo que conserva las posiciones exactas de cada etiqueta
    en el texto original, para etiquetar sin re-serializar nada."""

    def __init__(self, text):
        super().__init__(convert_charrefs=False)
        self.text = text
        self.root = _Node("root", [], 0, 0)
        self.stack = [self.root]
        self._line_offs = None

    def _offset(self):
        line, col = self.getpos()
        if self._line_offs is None:
            offs = [0]
            for i, ch in enumerate(self.text):
                if ch == "\n":
                    offs.append(i + 1)
            self._line_offs = offs
        return self._line_offs[line - 1] + col

    def handle_starttag(self, tag, attrs):
        start = self._offset()
        gt = self.text.find(">", start)
        node = _Node(tag, attrs, start, gt + 1)
        node.parent = self.stack[-1]
        self.stack[-1].children.append(node)
        if tag not in _I18N_VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        start = self._offset()
        gt = self.text.find(">", start)
        node = _Node(tag, attrs, start, gt + 1)
        node.parent = self.stack[-1]
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        start = self._offset()
        gt = self.text.find(">", start)
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                self.stack[i].end = start
                del self.stack[i:]
                return

    def handle_data(self, data):
        pass


def _iter_nodes(node):
    yield node
    for c in node.children:
        yield from _iter_nodes(c)


def _has_block_descendant(node):
    for c in node.children:
        if c.tag in _I18N_BLOCK_DESC:
            return True
        if _has_block_descendant(c):
            return True
    return False


def _inside_pre(node):
    n = node.parent
    while n is not None:
        if n.tag == "pre":
            return True
        n = n.parent
    return False


def load_body_map():
    """Carga body_i18n.json ({} si aún no existe: build sin traducir)."""
    if not BODY_I18N_FILE.exists():
        return {}
    data = json.loads(BODY_I18N_FILE.read_text(encoding="utf-8"))
    seen_keys = set()
    for es, entry in data.items():
        if set(entry) != {"key", "en"}:
            raise SystemExit(f"body_i18n: entrada inválida para {es[:60]!r}")
        if entry["key"] in seen_keys:
            raise SystemExit(f"body_i18n: clave duplicada {entry['key']}")
        seen_keys.add(entry["key"])
        for v in (es, entry["en"]):
            if "</script" in v.lower():
                raise SystemExit("body_i18n: '</script' no permitido en textos")
    return data


def tag_body_i18n(body: str, fname: str, body_map, matched: set) -> str:
    """Etiqueta con data-i18n-html cada bloque hoja cuyo inner HTML exacto
    esté en body_map. No re-serializa nada: inserta el atributo en la
    etiqueta de apertura original. matched acumula las claves usadas."""
    if not body_map:
        return body
    parser = _TreeParser(body)
    parser.feed(body)
    parser.close()
    inserts = []
    for node in _iter_nodes(parser.root):
        if node.tag not in _I18N_BLOCK:
            continue
        if "data-i18n" in node.attrs or "data-i18n-html" in node.attrs:
            continue
        if _has_block_descendant(node) or _inside_pre(node):
            continue
        if node.end is None:
            continue
        inner = body[node.start_end:node.end]
        entry = body_map.get(inner)
        if entry is None:
            continue
        inserts.append((node.start_end - 1,
                        f' data-i18n-html="{entry["key"]}"'))
        matched.add(entry["key"])
    out = body
    for off, attr in sorted(inserts, reverse=True):
        out = out[:off] + attr + out[off:]
    if inserts:
        print(f"  i18n: {len(inserts)} bloques etiquetados en {fname}")
    return out


I18N_HEADER = """/* Selector de idioma del sitio OSRS precios: es (por defecto), en, ar (árabe de Egipto).
   Traduce la interfaz y todo el texto en español de las páginas: las
   claves b_* del cuerpo se generan desde body_i18n.json (el árabe
   conserva el texto en español). Los precios y los nombres de servicios
   quedan como los publica cada servidor. */
"""

I18N_LOGIC = """var LANG_KEY = "osrs-lang";

function applyLang(lang) {
  if (!I18N[lang]) lang = "es";
  var dict = I18N[lang];
  document.documentElement.lang = lang;
  document.documentElement.dir = (lang === "ar") ? "rtl" : "ltr";
  try { localStorage.setItem(LANG_KEY, lang); } catch (e) {}
  document.querySelectorAll("[data-i18n]").forEach(function (el) {
    var v = dict[el.getAttribute("data-i18n")];
    if (v != null) el.textContent = v;
  });
  document.querySelectorAll("[data-i18n-html]").forEach(function (el) {
    var v = dict[el.getAttribute("data-i18n-html")];
    if (v != null) el.innerHTML = v;
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach(function (el) {
    var v = dict[el.getAttribute("data-i18n-placeholder")];
    if (v != null) el.setAttribute("placeholder", v);
  });
  document.querySelectorAll(".lang-switch button").forEach(function (b) {
    var on = b.getAttribute("data-lang") === lang;
    b.classList.toggle("active", on);
    b.setAttribute("aria-pressed", on ? "true" : "false");
  });
}

function initI18n() {
  var saved = null;
  try { saved = localStorage.getItem(LANG_KEY); } catch (e) {}
  applyLang(saved && I18N[saved] ? saved : "es");
  document.querySelectorAll(".lang-switch button").forEach(function (b) {
    b.addEventListener("click", function () { applyLang(b.getAttribute("data-lang")); });
  });
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initI18n);
} else {
  initI18n();
}
"""


def write_i18n_js(body_map) -> None:
    """Regenera i18n.js: claves UI (i18n_ui.json) + claves del cuerpo.
    es = texto español original; en = traducción; ar = español (el árabe
    queda como estaba: prosa en español)."""
    ui = json.loads(I18N_UI_FILE.read_text(encoding="utf-8"))
    merged = {}
    for lang in ("es", "en", "ar"):
        d = dict(ui[lang])
        for es_inner in sorted(body_map, key=lambda s: body_map[s]["key"]):
            entry = body_map[es_inner]
            key = entry["key"]
            if key in d:
                raise SystemExit(f"i18n: la clave {key} ya existe en "
                                 f"i18n_ui.json")
            d[key] = es_inner if lang in ("es", "ar") else entry["en"]
        merged[lang] = d
    text = (I18N_HEADER + "var I18N = " +
            json.dumps(merged, ensure_ascii=False, indent=2) +
            ";\n\n" + I18N_LOGIC)
    I18N_JS_FILE.write_text(text, encoding="utf-8")
    n_body = len(body_map)
    print(f"OK i18n.js ({n_body} claves del cuerpo + "
          f"{len(ui['es'])} claves UI por idioma)")


def main() -> None:
    # Regenerar el índice de precios para la comparación de Home.
    gen = WORK / "build_index.py"
    if gen.exists() and (WORK / "index_parts").exists():
        r = subprocess.run([sys.executable, str(gen)],
                           capture_output=True, text=True)
        print(r.stdout, end="")
        if r.returncode != 0:
            print(r.stderr, end="")
            raise SystemExit("build: build_index.py falló")
    body_map = load_body_map()
    matched = set()
    for src, out_name, title, h1, title_key, h1_key in PAGES:
        text = src.read_text(encoding="utf-8")
        text = scrub(text, src.name)
        check_forbidden(text, src.name)
        body = md_to_html(text)
        if out_name == "propuesta.html":
            # Traducir solo la intro (línea Fecha) y el método: se marca el
            # HTML generado con data-i18n-html, sin tocar el MD. Si el texto
            # del MD cambia, el build falla en voz alta en vez de callar.
            # Va ANTES del etiquetado general: esos bloques ya quedan
            # marcados y el etiquetador los salta.
            for old, new in PROP_I18N:
                if body.count(old) != 1:
                    raise SystemExit(
                        f"i18n: no se encontró exactamente 1 vez en "
                        f"propuesta: {old[:60]}")
                body = body.replace(old, new)
        body = tag_body_i18n(body, out_name, body_map, matched)
        check_forbidden(body, out_name)
        (OUT / out_name).write_text(
            page(title, h1, body, search=True,
                 title_key=title_key, h1_key=h1_key), encoding="utf-8")
        print(f"OK {out_name} ({len(body)} caracteres HTML)")

    # --- index.html: tabla headline extraída de la propuesta ----------------
    prop = (COMP / "propuesta-intermedia-6-servidores.md").read_text(
        encoding="utf-8")
    lines = prop.splitlines()
    # Tabla headline: desde "## Tabla" hasta antes de "## Lo que Kings cambia"
    start = next(i for i, l in enumerate(lines) if l.startswith("## Tabla"))
    end = next(i for i, l in enumerate(lines)
               if l.startswith("## Lo que Kings cambia"))
    table_md = "\n".join(lines[start:end])
    table_md = scrub(table_md, "propuesta (tabla)")
    check_forbidden(table_md, "index tabla")
    table_html = md_to_html(table_md)
    table_html = tag_body_i18n(table_html, "index.html (tabla)",
                               body_map, matched)

    cards = "".join(
        f'<a class="card" href="{href}"><strong>{label}</strong>'
        f'<span data-i18n="{key}">{desc}</span></a>'
        for href, label, desc, key in [
            ("machines.html", "OSRS Machines",
             "Lista completa de precios (servidor de referencia)",
             "card_machines"),
            ("tons.html", "TONS of XP", "Precios del servidor 1",
             "card_tons"),
            ("neer.html", "Neer Death", "Precios del servidor 2",
             "card_neer"),
            ("bald.html", "Bald", "Precios del servidor 3", "card_bald"),
            ("lorax.html", "Lorax Services", "Precios del servidor 4",
             "card_lorax"),
            ("elite.html", "Elite Services", "Precios del servidor 5",
             "card_elite"),
            ("kings.html", "Kings Boosting", "Precios del servidor 6",
             "card_kings"),
            ("propuesta.html", "Propuesta intermedia",
             "Precios intermedios propuestos para Machines + addenda",
             "card_propuesta"),
        ])
    intro = """
<p data-i18n-html="intro_p1">Comparación de precios de servicios de Old School RuneScape entre
<strong>OSRS Machines</strong> y seis servidores de boosting (TONS of XP,
Neer Death, Bald, Lorax, Elite Services y Kings Boosting), extraídos el
<strong>9 de noviembre de 2026</strong> y revisados el <strong>15 de diciembre
de 2026</strong>. La propuesta intermedia es el punto
medio entre el precio actual de Machines y la mediana de los competidores
que publican cada servicio: ni el más barato ni el más caro, un precio
justo para el cliente.</p>
<p data-i18n-html="intro_p2">Los precios están tal como los publica cada servidor, sin recalcular.
Las páginas de cada servidor incluyen un buscador para filtrar la lista.
Las consultas en vivo (ítems garantizados, chinchompas, Sailing…) están
en la página de la propuesta, con addenda del 12 al 18 de noviembre de 2026.</p>
"""
    body = (intro + "<h2 data-i18n=\"h2_propuestos\">Precios intermedios propuestos</h2>\n" + table_html +
            "<p><a href=\"propuesta.html\" data-i18n=\"link_propuesta\">Ver la propuesta completa →</a></p>"
            "<h2 data-i18n=\"h2_servidores\">Servidores</h2>\n<div class=\"cards\">" + cards + "</div>")
    (OUT / "index.html").write_text(
        page("Comparación de precios OSRS — Machines vs 6 servidores",
             "Comparación de precios OSRS", body, search=True, compare=True,
             title_key="title_index", h1_key="h1_index"), encoding="utf-8")
    print("OK index.html")

    # Cada clave del mapa debe haber coincidido con al menos un bloque; si
    # un texto del MD cambió, su clave queda huérfana y el build falla.
    all_keys = {e["key"] for e in body_map.values()}
    missing = sorted(all_keys - matched)
    if missing:
        raise SystemExit(
            f"i18n: {len(missing)} clave(s) del cuerpo sin coincidencia "
            f"en el HTML generado (texto del MD cambiado?): {missing[:20]}")
    write_i18n_js(body_map)


if __name__ == "__main__":
    main()
