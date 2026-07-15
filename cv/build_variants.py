import pathlib
from playwright.sync_api import sync_playwright

BASE = pathlib.Path(__file__).parent
TPL = (BASE / "cv_template.html").read_text()

PALETTES = {
    "azul-confianza": {
        "--ink": "#173a5e",         # azul profundo (confianza, serenidad)
        "--accent": "#2f80c3",
        "--accent2": "#5fb0e6",
        "--accent-deep": "#1f6aa8",
        "--soft": "#eaf3fb",
        "--soft-border": "#c9e0f2",
        "--side-bg": "#f2f7fb",
        "--track": "#e2eaf1",
    },
    "verde-crecimiento": {
        "--ink": "#1d4d3b",         # verde bosque (crecimiento, equilibrio)
        "--accent": "#2f9e6e",
        "--accent2": "#6fc79c",
        "--accent-deep": "#23855b",
        "--soft": "#ecf7f1",
        "--soft-border": "#cdeadb",
        "--side-bg": "#f2f9f5",
        "--track": "#e2efe8",
    },
    "teal-armonia": {
        "--ink": "#11505e",         # azul petróleo (frescura, apertura)
        "--accent": "#149ea0",
        "--accent2": "#54cbc4",
        "--accent-deep": "#0f8486",
        "--soft": "#eaf8f7",
        "--soft-border": "#c6e9e6",
        "--side-bg": "#f0f9f8",
        "--track": "#e0efee",
    },
    "indigo-sereno": {
        "--ink": "#3a3768",         # índigo suave (calma, creatividad)
        "--accent": "#6c63cf",
        "--accent2": "#9d93ee",
        "--accent-deep": "#5a51ba",
        "--soft": "#f0eefb",
        "--soft-border": "#d9d4f2",
        "--side-bg": "#f5f4fb",
        "--track": "#e8e6f3",
    },
}

files = []
for name, pal in PALETTES.items():
    css = ":root {\n" + "\n".join(f"    {k}: {v};" for k, v in pal.items()) + "\n  }"
    html = TPL.replace("__PALETTE__", css)
    f = BASE / f"cv_{name}.html"
    f.write_text(html)
    files.append((name, f))

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium-1194/chrome-linux/chrome",
                                args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 900, "height": 1200})
    for name, f in files:
        page.goto(f.as_uri())
        page.pdf(path=str(BASE / f"CV_Fabrizio_Baralla_{name}.pdf"),
                 format="A4", print_background=True,
                 margin={"top": "0", "bottom": "0", "left": "0", "right": "0"})
        pg1 = page.locator(".page").first
        pg1.screenshot(path=str(BASE / f"preview_{name}.png"))
        print("ok", name)
    browser.close()
