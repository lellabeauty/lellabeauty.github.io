"""Pins do Pinterest (de graça, pelo "publicar automaticamente via RSS" do Pinterest Business).

Gera uma imagem vertical 1000x1500 por oferta da vitrine (pins/<id>.jpg) e o arquivo
pinterest.xml com as ofertas mais novas. O Pinterest lê esse arquivo sozinho (umas vezes
por dia) e cria um Pin para cada oferta nova, que leva para a vitrine.
A imagem NÃO mostra preço (o Pin fica no ar para sempre e o preço muda): o preço do dia
está na vitrine.
"""
import json
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw, ImageFont

AQUI = Path(__file__).parent
PINS = AQUI / "pins"; PINS.mkdir(exist_ok=True)
F = AQUI / "fontes"
SITE = "https://lellabeauty.github.io"
W, H = 1000, 1500
VINHO, OURO, CREME, ROSA = (142, 33, 64), (201, 160, 92), (251, 238, 232), (226, 120, 150)
CAT = {"perfume": "Perfumaria", "make": "Maquiagem", "skin": "Skincare", "cabelo": "Cabelo", "corpo": "Corpo e banho"}
TAGS = {"perfume": "#perfume #perfumeimportado", "make": "#maquiagem #make", "skin": "#skincare #cuidadoscomapele",
        "cabelo": "#cabelo #cabelos", "corpo": "#corpoebanho #hidratante"}


import re
REGRAS = [("perfume", r"perfume|eau de|parfum|\bedt\b|\bedp\b|col[oô]nia|body splash|body mist"),
          ("cabelo", r"cabel|shampoo|condicionador|m[aá]scara capilar|leave|finalizador|secador|chapinha|escova|prancha|liso|cachos|fios"),
          ("make", r"batom|base |base$|corretivo|r[ií]mel|m[aá]scara de c[ií]lios|blush|sombra|paleta|delineador|gloss|p[oó] (compacto|facial|solto)|iluminador|primer|bruma"),
          ("corpo", r"hidratante corporal|lo[cç][aã]o|corpo|sabonete|desodorante|banho|[oó]leo corporal|manteiga"),
          ("skin", r"s[eé]rum|facial|protetor|filtro solar|limpeza|t[oô]nico|anti|olhos|vitamina c|[aá]cido|cleanser|gel de limpeza|creme")]


def categoria(p):
    n = str(p.get("nome") or "").lower()
    for c, r in REGRAS:
        if re.search(r, n): return c
    return str(p.get("categoria"))


def fonte(arq, t, peso=None):
    f = ImageFont.truetype(str(F / arq), t)
    if peso:
        try: f.set_variation_by_name(peso)
        except Exception: pass
    return f


def quebrar(d, texto, f, largura, max_linhas):
    linhas, atual = [], ""
    for p in texto.split():
        t = (atual + " " + p).strip()
        if d.textlength(t, font=f) <= largura: atual = t
        else:
            if atual: linhas.append(atual)
            atual = p
    if atual: linhas.append(atual)
    if len(linhas) > max_linhas:
        linhas = linhas[:max_linhas]
        while d.textlength(linhas[-1] + "…", font=f) > largura and " " in linhas[-1]:
            linhas[-1] = linhas[-1].rsplit(" ", 1)[0]
        linhas[-1] += "…"
    return linhas


def centro(d, y, texto, f, cor):
    d.text(((W - d.textlength(texto, font=f)) / 2, y), texto, font=f, fill=cor)


def imagem(p) -> bool:
    foto = AQUI / "img" / f"{p['id']}.jpg"
    if not foto.exists():
        return False
    im = Image.new("RGB", (W, H), CREME); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 150], fill=VINHO)
    centro(d, 22, "Lella Beauty", fonte("GreatVibes.ttf", 78), CREME)
    centro(d, 112, "ACHADINHOS DE BELEZA · LOJAS OFICIAIS", fonte("Inter.ttf", 24, "SemiBold"), OURO)
    # foto num cartão branco
    d.rounded_rectangle([70, 200, W - 70, 1060], radius=36, fill=(255, 255, 255))
    ft = Image.open(foto).convert("RGB"); ft.thumbnail((800, 800))
    im.paste(ft, ((W - ft.width) // 2, 230 + (800 - ft.height) // 2))
    selo = CAT.get(categoria(p), "Beleza")
    f = fonte("Inter.ttf", 26, "Bold"); lw = d.textlength(selo.upper(), font=f) + 48
    d.rounded_rectangle([(W - lw) / 2, 1030, (W + lw) / 2, 1090], radius=30, fill=ROSA)
    centro(d, 1043, selo.upper(), f, (255, 255, 255))
    marca = str(p.get("marca") or "").strip()
    y = 1115
    if marca and marca != "None":
        centro(d, y, marca, fonte("CormorantGaramond.ttf", 52, "Bold"), VINHO); y += 66
    fn = fonte("Inter.ttf", 36, "SemiBold")
    for l in quebrar(d, str(p.get("nome") or ""), fn, W - 140, 3):
        centro(d, y, l, fn, (60, 30, 40)); y += 46
    d.rounded_rectangle([200, 1390, W - 200, 1462], radius=36, fill=VINHO)
    centro(d, 1407, "Ver oferta de hoje →", fonte("Inter.ttf", 32, "Bold"), CREME)
    im.save(PINS / f"{p['id']}.jpg", quality=88, optimize=True)
    return True


def main(max_itens=40):
    dados = json.loads((AQUI / "dados.json").read_text())
    prods = sorted(dados.get("produtos", []), key=lambda p: str(p.get("quando") or ""), reverse=True)
    usados, itens = set(), []
    for p in prods:
        if not p.get("id"): continue
        if not (PINS / f"{p['id']}.jpg").exists() and not imagem(p):
            continue
        usados.add(p["id"])
        if len(itens) >= max_itens: continue
        nome = str(p.get("nome") or "").strip()
        marca = str(p.get("marca") or "").strip()
        marca = "" if marca == "None" else marca
        cat = categoria(p)
        titulo = (f"{nome}" if marca.lower() in nome.lower() or not marca else f"{marca} · {nome}")[:100]
        desc = (f"{nome}{' — ' + marca if marca else ''}, em loja oficial. Achadinhos de beleza conferidos todos os dias "
                f"na vitrine da Lella Beauty: perfumes, make, skincare e cabelo com desconto de verdade. 💖 "
                f"{TAGS.get(cat, '#beleza')} #achadinhos #achadinhosdebeleza #promoção")[:500]
        quando = str(p.get("quando") or datetime.now(timezone.utc).isoformat())
        try: dt = datetime.fromisoformat(quando.replace("Z", "+00:00"))
        except Exception: dt = datetime.now(timezone.utc)
        img = f"{SITE}/pins/{p['id']}.jpg"
        link = f"{SITE}/?p={p['id']}&utm_source=pinterest"
        itens.append(f"""<item><title>{escape(titulo)}</title><link>{escape(link)}</link><guid isPermaLink="false">{escape(p['id'])}</guid>
<description>{escape(desc)}</description><pubDate>{format_datetime(dt)}</pubDate>
<enclosure url="{escape(img)}" type="image/jpeg" length="{(PINS / (p['id'] + '.jpg')).stat().st_size}"/>
<media:content url="{escape(img)}" medium="image" type="image/jpeg"/></item>""")
    for f in PINS.glob("*.jpg"):
        if f.stem not in usados: f.unlink()
    agora = format_datetime(datetime.now(timezone.utc))
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel>
<title>Lella Beauty · Achadinhos de Beleza</title><link>{SITE}/</link>
<description>Ofertas de beleza conferidas todos os dias, só de lojas oficiais.</description>
<language>pt-br</language><lastBuildDate>{agora}</lastBuildDate>
{chr(10).join(itens)}
</channel></rss>
"""
    (AQUI / "pinterest.xml").write_text(xml)
    print(f"Pinterest: {len(itens)} ofertas no pinterest.xml, {len(usados)} imagens de Pin")


if __name__ == "__main__":
    main()
