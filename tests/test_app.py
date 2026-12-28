"""Tests de l'application. Tout le réseau est simulé. Lancer : python3 tests/test_app.py
Besoin : pip install playwright && playwright install chromium"""
import datetime, functools, http.server, io, pathlib, sys, threading

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
Handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
Handler.func.log_message = lambda *a: None
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{server.server_port}/"
NOW = datetime.datetime(2026, 12, 28, 13, 0)  # lundi


def node(i, **tags):
    tags.setdefault("amenity", "restaurant")
    return {"type": "node", "id": i, "lat": 48.885 + i * 0.0002, "lon": 2.336, "tags": tags}


BASE = [node(1, name="Midi", cuisine="french", opening_hours="Mo-Su 12:00-14:30,19:00-23:00"),
        node(2, name="Soir", opening_hours="Mo-Su 19:00-02:00"),
        node(3, name="Toujours", opening_hours="24/7"),
        node(4, name="Tel", phone="01 23 45 67 89 / 06 00 00 00 00", website="www.exemple.fr")]
MANY = BASE + [node(10 + i, name=f"Adresse {i}") for i in range(30)]


def open_app(browser, els=BASE, scheme="light", init=None, calls=None, allow=True, now=NOW):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, color_scheme=scheme, service_workers="block",
                              geolocation={"latitude": 48.885, "longitude": 2.336, "accuracy": 20}, permissions=["geolocation"])
    page = ctx.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.clock.set_fixed_time(now)
    if init:
        page.add_init_script(init)

    def overpass(route):
        if calls is not None:
            calls.append(1)
        route.fulfill(json={"elements": els})

    page.route("**/overpass-api.de/**", overpass)
    page.route("**/tile.openstreetmap.org/**", lambda r: r.abort())
    page.route("**/www.wikidata.org/**", lambda r: r.abort())
    page.goto(URL)
    if allow:
        page.click("#allow")
        page.wait_for_selector(".card", timeout=5000)
    return page


def card(page, name):
    return page.locator(".card", has=page.locator("h2", has_text=name))


def t01_hors_connexion(b):
    p = open_app(b, allow=False)
    p.context.set_offline(True)
    p.unroute("**/overpass-api.de/**")
    p.click("#allow")
    p.wait_for_timeout(1500)
    assert "connexion" in p.inner_text("#status"), p.inner_text("#status")


def t02_heure_de_fermeture_et_d_ouverture(b):
    p = open_app(b)
    assert "ferme à 14:30" in card(p, "Midi").text_content()
    assert "ouvre à 19:00" in card(p, "Soir").text_content()
    assert "ferme à" not in card(p, "Toujours").text_content()


def t03_deux_numeros(b):
    p = open_app(b)
    href = card(p, "Tel").locator("a[href^='tel:']").get_attribute("href")
    assert href == "tel:0123456789", href


def t04_site_sans_https(b):
    p = open_app(b)
    assert card(p, "Tel").locator("a[href='https://www.exemple.fr']").count() == 1


def t05_clavier_dans_la_fenetre(b):
    p = open_app(b, allow=False)
    assert p.evaluate("document.activeElement.id") == "allow"
    p.keyboard.press("Escape")
    assert not p.is_visible("#gate")


def t06_boutons_assez_grands(b):
    p = open_app(b)
    card(p, "Tel").locator("button.act").click()
    small = p.evaluate("""[...document.querySelectorAll('button,select,a.act,.more a,#q')]
        .filter(e=>e.offsetParent&&e.getBoundingClientRect().height<43.5).map(e=>e.className+':'+e.textContent.slice(0,15))""")
    assert not small, small[:5]


def t07_contraste(b):
    script = """()=>{const rgb=c=>c.match(/[\\d.]+/g).map(Number),lum=c=>{const[r,g,b]=rgb(c).map(v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4});return .2126*r+.7152*g+.0722*b};
    const bg=e=>{for(;e;e=e.parentElement){const c=getComputedStyle(e).backgroundColor,v=rgb(c);if(v.length<4||v[3]>0)return c}return getComputedStyle(document.body).backgroundColor};
    return [...document.querySelectorAll('.meta,.tag,.chip,.act,nav button,footer,#status,h2')].filter(e=>e.offsetParent).map(e=>{const a=lum(getComputedStyle(e).color),z=lum(bg(e));return[e.textContent.slice(0,20),(Math.max(a,z)+.05)/(Math.min(a,z)+.05)]}).filter(x=>x[1]<4.5)}"""
    for scheme in ("light", "dark"):
        low = open_app(b, scheme=scheme).evaluate(script)
        assert not low, (scheme, low[:4])


def t08_stockage_bloque(b):
    p = open_app(b, init="Object.defineProperty(window,'localStorage',{get(){throw new Error('bloqué')}})")
    p.locator(".fav").first.click()
    p.click("nav >> text=Favoris")
    assert p.locator(".card").count() == 1 and not p.errors, p.errors


def t09_touches_repetees(b):
    calls = []
    p = open_app(b, calls=calls, allow=False)
    p.evaluate("for(let i=0;i<5;i++)document.getElementById('allow').click()")
    p.wait_for_selector(".card")
    p.wait_for_timeout(500)
    assert len(calls) == 1, len(calls)


def t10_position_de_defilement(b):
    p = open_app(b, els=MANY)
    p.evaluate("scrollTo(0,900)")
    p.wait_for_timeout(200)
    before = p.evaluate("scrollY")
    p.click("nav >> text=Carte")
    p.click("nav >> text=Liste")
    p.wait_for_timeout(300)
    assert abs(p.evaluate("scrollY") - before) < 40, (before, p.evaluate("scrollY"))
    p.focus("#q")
    p.keyboard.press("Enter")
    assert p.evaluate("document.activeElement.id") != "q"


def t11_jours_feries(b):
    els = [node(1, name="Ferie", opening_hours="Mo-Su 12:00-14:30; PH off"),
           node(2, name="Dimanche", opening_hours="Mo-Sa 12:00-14:30; Su,PH off"),
           node(3, name="Nuit", opening_hours="Mo-Su 19:00-02:00; PH off"),
           node(4, name="Ailleurs", opening_hours="Mo-Su 12:00-14:30")]
    state = lambda p, name: card(p, name).locator(".tag").first.text_content()
    # 1er janvier (vendredi) et lundi de Pâques 2027
    for day in (datetime.datetime(2027, 1, 1, 13), datetime.datetime(2027, 3, 29, 13)):
        p = open_app(b, els=els, now=day)
        assert state(p, "Ferie") == "Fermé, ouvre à 12:00", (day, state(p, "Ferie"))  # le lendemain
        assert state(p, "Dimanche").startswith("Fermé"), (day, state(p, "Dimanche"))
        assert state(p, "Ailleurs").startswith("Ouvert"), (day, state(p, "Ailleurs"))
    # la veille au soir : pas de fausse réouverture le lendemain, et la nuit entamée continue
    p = open_app(b, els=els, now=datetime.datetime(2026, 12, 31, 23, 0))
    assert state(p, "Ferie") == "Fermé", state(p, "Ferie")
    p = open_app(b, els=els, now=datetime.datetime(2027, 1, 1, 1, 0))
    assert state(p, "Nuit") == "Ouvert, ferme à 02:00", state(p, "Nuit")
    # un lundi ordinaire reste inchangé
    assert state(open_app(b, els=els), "Ferie") == "Ouvert, ferme à 14:30"


if __name__ == "__main__":
    failed = total = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for name, test in sorted((n, f) for n, f in globals().items() if n[:1] == "t" and n[1:3].isdigit()):
            total += 1
            try:
                test(browser)
                print("OK   ", name)
            except Exception as error:
                failed += 1
                print("ÉCHEC", name, "->", str(error).split("\n")[0][:160])
            for context in browser.contexts:
                context.close()
        browser.close()
    print(f"{total - failed}/{total} réussis")
    sys.exit(1 if failed else 0)
