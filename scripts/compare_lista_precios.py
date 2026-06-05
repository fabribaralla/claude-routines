"""
Compara el LISTADO DE PRECIOS MAYORISTA (Google Drive) con el snapshot anterior.

Uso dentro de una sesión de Claude Code con MCP Google Drive:
  1. Descargar CSV fuente:  mcp__Google-Drive__download_file_content(fileId=SOURCE_SHEET_ID, mimeType='text/csv')
                            → guardar base64 en /tmp/src.b64
  2. Descargar snapshot:    mcp__Google-Drive__download_file_content(fileId=SNAPSHOT_ID, mimeType='text/csv')
                            → guardar base64 en /tmp/snap.b64
  3. python3 compare_lista_precios.py  → imprime cambios y escribe /tmp/new_snapshot.csv
  4. Subir nuevo snapshot:  mcp__Google-Drive__create_file(title='Snapshot_ListaPrecios', ...)

IDs de archivos:
  SOURCE_SHEET_ID = '1VLZtCgFt9bpIa8aBZYixjWWpUxKmTeOrnH-tRLxJZ6s'
  SNAPSHOT_ID     = '1MrGtm01ywUvKfsKPp6YO5D_9UTj0_HbGwytjz953-xk'  (versión más reciente subida)
  PARENT_FOLDER   = '0AJMnVRgk4gOrUk9PVA'

Estructura del CSV fuente (exportado de Google Sheets):
  Col A = Código (vacío → fila es encabezado de sección)
  Col B = Nombre
  Col C = Precio  (ej. "USD 1.180" — punto como separador de miles, estilo argentino)
  Col D = Stock   (STOCK | CONSULTAR | vacío)
  Col E = Obs     (etiquetas: PROMO, NEW IN!, INGRESANDO, etc.)

Estructura del snapshot CSV:
  SECCION, CODIGO, NOMBRE, PRECIO_RAW, PRECIO_USD, STOCK, OBS, FECHA
"""

import base64, csv, io, re
from datetime import date

TODAY = date.today().strftime('%d/%m/%Y')

SOURCE_B64_FILE  = '/tmp/src.b64'
SNAP_B64_FILE    = '/tmp/snap.b64'
NEW_SNAPSHOT_OUT = '/tmp/new_snapshot.csv'


def clean(s):
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', s).strip()


def parse_price(s):
    """'USD 1.180' → 1180.0  (punto = separador de miles, coma = decimal)"""
    s = re.sub(r'(?i)USD\s*', '', s)
    s = s.replace('.', '').replace(',', '.').strip()
    try:
        return float(s)
    except ValueError:
        return None


def load_source(b64_text):
    csv_text = base64.b64decode(b64_text).decode('latin-1')
    rows = []
    section = ''
    for row in csv.reader(io.StringIO(csv_text)):
        row = [clean(c) for c in row]
        while len(row) < 5:
            row.append('')
        code, name, price_raw, stock, obs = row[0], row[1], row[2], row[3], row[4]
        if not code and name:
            section = name
            continue
        if not code:
            continue
        rows.append({
            'seccion':    section,
            'codigo':     code,
            'nombre':     name,
            'precio_raw': price_raw,
            'precio_usd': parse_price(price_raw),
            'stock':      stock,
            'obs':        obs,
        })
    return rows


def load_snapshot(b64_text):
    csv_text = base64.b64decode(b64_text).decode('latin-1')
    snap = {}
    for row in csv.DictReader(io.StringIO(csv_text)):
        row = {k: clean(v) for k, v in row.items()}
        key = clean(row.get('CODIGO', ''))
        if key:
            snap[key] = row
    return snap


def compare(src_rows, snap):
    src = {r['codigo']: r for r in src_rows}

    price_changes    = []
    stock_changes    = []
    obs_changes      = []
    new_products     = []
    removed_products = []

    for code, cur in src.items():
        if code not in snap:
            new_products.append(cur)
        else:
            old = snap[code]
            old_price_str = old.get('PRECIO_RAW', '')
            old_price_usd = old.get('PRECIO_USD', '')
            old_price = parse_price(old_price_str) or (float(old_price_usd) if old_price_usd else None)
            new_price = cur['precio_usd']
            if old_price and new_price and abs(old_price - new_price) > 0.01:
                diff = new_price - old_price
                pct  = diff / old_price * 100
                price_changes.append({
                    'seccion': cur['seccion'], 'codigo': code, 'nombre': cur['nombre'],
                    'old_price': old_price, 'new_price': new_price, 'diff': diff, 'pct': pct,
                    'old_raw': old_price_str, 'new_raw': cur['precio_raw'],
                })

            old_stock = clean(old.get('STOCK', ''))
            new_stock = cur['stock']
            if old_stock.lower() != new_stock.lower():
                flag = ' ⚠️' if new_stock.upper() == 'CONSULTAR' else ''
                stock_changes.append({
                    'seccion': cur['seccion'], 'codigo': code, 'nombre': cur['nombre'],
                    'old_stock': old_stock, 'new_stock': new_stock, 'flag': flag,
                })

            old_obs = clean(old.get('OBS', ''))
            new_obs = cur['obs']
            if old_obs.lower() != new_obs.lower():
                obs_changes.append({
                    'seccion': cur['seccion'], 'codigo': code, 'nombre': cur['nombre'],
                    'old_obs': old_obs, 'new_obs': new_obs,
                })

    for code, old in snap.items():
        if code not in src:
            removed_products.append({
                'codigo': code,
                'nombre': clean(old.get('NOMBRE', '')),
                'seccion': old.get('SECCION', ''),
                'precio_raw': old.get('PRECIO_RAW', ''),
            })

    return price_changes, stock_changes, obs_changes, new_products, removed_products


def build_email(price_changes, stock_changes, obs_changes, new_products, removed_products):
    w = 70

    def section_line(title):
        pad = (w - len(title) - 2) // 2
        return "╔" + "═" * pad + " " + title + " " + "═" * (w - pad - len(title) - 2) + "╗"

    def end_line():
        return "╚" + "═" * w + "╝"

    def box(text=""):
        return "║  " + text

    L = []
    L.append("Reporte automático de cambios en lista de precios mayorista.")
    L.append("")

    L.append(section_line("A — Cambios de precio"))
    if price_changes:
        cur_sec = None
        for p in price_changes:
            if p['seccion'] != cur_sec:
                L.append(box(f"▸ {p['seccion']}"))
                cur_sec = p['seccion']
            arrow = "↓" if p['diff'] < 0 else "↑"
            L.append(box(f"  {p['codigo']}  {p['nombre'][:50]}"))
            L.append(box(f"  {p['old_raw']} → {p['new_raw']}  {arrow} {abs(p['diff']):.0f} ({p['pct']:+.1f}%)"))
    else:
        L.append(box("Sin cambios de precio."))
    L.append(end_line())
    L.append("")

    L.append(section_line("B — Cambios de stock"))
    if stock_changes:
        cur_sec = None
        for s in stock_changes:
            if s['seccion'] != cur_sec:
                L.append(box(f"▸ {s['seccion']}"))
                cur_sec = s['seccion']
            old_d = f'"{s["old_stock"]}"' if s["old_stock"] else '""'
            new_d = f'"{s["new_stock"]}"' if s["new_stock"] else '""'
            L.append(box(f"  {s['codigo']}  {s['nombre'][:48]}"))
            L.append(box(f"  {old_d} → {new_d}{s['flag']}"))
    else:
        L.append(box("Sin cambios de stock."))
    L.append(end_line())
    L.append("")

    L.append(section_line("C — Productos eliminados"))
    if removed_products:
        cur_sec = None
        for r in removed_products:
            if r['seccion'] != cur_sec:
                L.append(box(f"▸ {r['seccion']}"))
                cur_sec = r['seccion']
            L.append(box(f"  {r['codigo']}  {r['nombre'][:55]}"))
            L.append(box(f"  Último precio: {r['precio_raw']}"))
    else:
        L.append(box("Sin productos eliminados."))
    L.append(end_line())
    L.append("")

    L.append(section_line("D — Nuevos productos"))
    if new_products:
        cur_sec = None
        for n in new_products:
            if n['seccion'] != cur_sec:
                L.append(box(f"▸ {n['seccion']}"))
                cur_sec = n['seccion']
            obs_str = f"  [{n['obs']}]" if n['obs'] else ""
            L.append(box(f"  {n['codigo']}  {n['nombre'][:55]}"))
            L.append(box(f"  {n['precio_raw']}  |  {n['stock']}{obs_str}"))
    else:
        L.append(box("Sin nuevos productos."))
    L.append(end_line())
    L.append("")

    L.append(section_line("E — Cambios de observación / etiqueta"))
    if obs_changes:
        cur_sec = None
        for o in obs_changes:
            if o['seccion'] != cur_sec:
                L.append(box(f"▸ {o['seccion']}"))
                cur_sec = o['seccion']
            old_d = f'"{o["old_obs"]}"' if o["old_obs"] else '""'
            new_d = f'"{o["new_obs"]}"'
            L.append(box(f"  {o['codigo']}  {o['nombre'][:52]}"))
            L.append(box(f"  {old_d} → {new_d}"))
    else:
        L.append(box("Sin cambios de observación."))
    L.append(end_line())
    L.append("")

    L.append("─" * 72)
    L.append(f"Generado automáticamente el {TODAY}.")
    L.append("Fuente: LISTADO DE PRECIOS MAYORISTA (Google Drive)")

    return "\n".join(L)


def write_new_snapshot(src_rows, path):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(['SECCION', 'CODIGO', 'NOMBRE', 'PRECIO_RAW', 'PRECIO_USD', 'STOCK', 'OBS', 'FECHA'])
    for r in src_rows:
        usd = str(int(r['precio_usd'])) if r['precio_usd'] else ''
        writer.writerow([r['seccion'], r['codigo'], r['nombre'],
                         r['precio_raw'], usd, r['stock'], r['obs'], TODAY])
    with open(path, 'w', encoding='utf-8') as f:
        f.write(out.getvalue())
    print(f"Snapshot escrito: {len(src_rows)} productos → {path}")


if __name__ == '__main__':
    src_b64  = open(SOURCE_B64_FILE).read().strip()
    snap_b64 = open(SNAP_B64_FILE).read().strip()

    src_rows = load_source(src_b64)
    snap     = load_snapshot(snap_b64)

    price_ch, stock_ch, obs_ch, new_p, removed_p = compare(src_rows, snap)

    total = len(price_ch) + len(stock_ch) + len(obs_ch) + len(new_p) + len(removed_p)
    print(f"Cambios detectados: precio={len(price_ch)}  stock={len(stock_ch)}  "
          f"obs={len(obs_ch)}  nuevos={len(new_p)}  eliminados={len(removed_p)}")

    if total == 0:
        print("Sin cambios. No se envía email.")
    else:
        body = build_email(price_ch, stock_ch, obs_ch, new_p, removed_p)
        print("\n" + "=" * 72)
        print(body)
        print("=" * 72)
        with open('/tmp/email_body.txt', 'w', encoding='utf-8') as f:
            f.write(body)
        print("\nEmail body → /tmp/email_body.txt")
        print("Crear draft con mcp__Gmail__create_draft, luego subir snapshot.")

    write_new_snapshot(src_rows, NEW_SNAPSHOT_OUT)
