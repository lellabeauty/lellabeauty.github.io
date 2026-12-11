"""Atualiza a vitrine da Lella Beauty (lellabeauty.github.io).

Roda sozinho no GitHub a cada 2 horas:
  1. baixa a busca mais nova do robô (pacote público "lella-ofertas" no npm);
  2. confere os preços dos produtos que já estão na vitrine (e tira os que acabaram);
  3. acrescenta as melhores ofertas novas (loja oficial + desconto conferido);
  4. tira o que tem mais de 10 dias e monta o index.html a partir do modelo.html.
"""
import base64, io, json, os, sys, tarfile, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

AQUI = Path(__file__).parent
IMG = AQUI / "img"; IMG.mkdir(exist_ok=True)
DIAS = 10           # some da vitrine depois disso
MAX = 300           # máximo de produtos
DESCONTO_MIN = 15   # oferta nova do robô só entra com desconto real a partir disso


def baixar_feed():
    with urllib.request.urlopen("https://registry.npmjs.org/lella-ofertas/latest", timeout=60) as r:
        tar_url = json.load(r)["dist"]["tarball"]
    with urllib.request.urlopen(tar_url, timeout=120) as r:
        tf = tarfile.open(fileobj=io.BytesIO(r.read()))
    txt = tf.extractfile("package/feed.js").read().decode()
    return json.loads(txt[txt.index("=") + 1:].rstrip().rstrip(";"))


def salvar_foto(pid, data_uri):
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(base64.b64decode(data_uri.split(",", 1)[1]))).convert("RGB")
        im.thumbnail((720, 720)); im.save(IMG / f"{pid}.jpg", quality=86, optimize=True)
        return True
    except Exception as e:
        print("foto", pid, e); return False


def num(v):
    try: return float(v)
    except Exception: return None


def main():
    dados = json.loads((AQUI / "dados.json").read_text())
    prods = {p["id"]: p for p in dados.get("produtos", [])}
    try:
        feed = baixar_feed()
    except Exception as e:
        print("não deu pra baixar a busca do robô:", e); feed = {"novas": [], "precos": {}}
    print("busca do robô:", feed.get("rodada"), feed.get("gerado_em"))

    # 1) preços conferidos
    for pid, pr in (feed.get("precos") or {}).items():
        p = prods.get(pid)
        if not p: continue
        if pr.get("sumiu"): prods.pop(pid); continue
        preco = num(pr.get("preco"))
        if not preco: continue
        de = p.get("preco_original") if p.get("preco_original") and p["preco_original"] > preco else None
        p.update(preco=preco, preco_original=de, desconto=round((1 - preco / de) * 100) if de else 0)
        if pr.get("desconto_api") is not None: p["desconto_api"] = int(pr["desconto_api"] or 0)
        if not de and p.get("loja") == "shopee" and p.get("desconto_api"): p["desconto"] = p["desconto_api"]   # desconto que a Shopee mostra
        if pr.get("conferido_em"):
            p["quando"] = pr["conferido_em"]; p["data"] = pr["conferido_em"][:10]

    # 1a) conferência de preços feita antes de cada post do WhatsApp (10x por dia): vale a mais nova
    try:
        with urllib.request.urlopen("https://raw.githubusercontent.com/marcelaalbuquerquep-star/lella-postagens/main/precos_ml.json", timeout=60) as r:
            extra = json.load(r).get("precos") or {}
        n = 0
        for pid, pr in extra.items():
            p = prods.get(pid); preco = num(pr.get("preco"))
            if not p or not preco or str(pr.get("conferido_em") or "") <= str(p.get("quando") or ""): continue
            de = num(pr.get("preco_original")) or p.get("preco_original")
            de = de if de and de > preco else None
            p.update(preco=preco, preco_original=de, desconto=round((1 - preco / de) * 100) if de else 0)
            p["quando"] = pr["conferido_em"]; p["data"] = pr["conferido_em"][:10]; n += 1
        print("preços da conferência de antes dos posts:", n)
        # Mercado Livre sem preço conferido há 24h (e a conferência rodou agora há pouco) = sai da vitrine
        from datetime import datetime, timedelta, timezone
        agora = datetime.now(timezone.utc)
        def dt(x):
            try:
                d = datetime.fromisoformat(str(x).replace("Z", "+00:00")); return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
            except Exception: return None
        em = dt(json.loads(urllib.request.urlopen("https://raw.githubusercontent.com/marcelaalbuquerquep-star/lella-postagens/main/precos_ml.json", timeout=60).read()).get("em"))
        busca = dt(feed.get("gerado_em"))
        if em and agora - em < timedelta(hours=6) and busca and agora - busca < timedelta(hours=16):
            fora = [pid for pid, p in prods.items() if p.get("origem") not in ("manual", "compartilhado") and (not dt(p.get("quando")) or agora - dt(p.get("quando")) > timedelta(hours=24))]
            for pid in fora: prods.pop(pid)
            print("Sem preço conferido há 24h (qualquer loja), saiu da vitrine:", len(fora))
    except Exception as e:
        print("conferência de preços não abriu:", e)

    # 1b) fotos melhores pros produtos que já estão no site
    for pid, uri in (feed.get("fotos_hd") or {}).items():
        if pid in prods: salvar_foto(pid, uri)

    # 2) ofertas novas boas do robô
    for n in feed.get("novas", []):
        pid = n["id"]
        if pid in prods: continue
        desc = int(num(n.get("desconto")) or 0)
        desc_api = int(num(n.get("desconto_api")) or 0)
        if n["loja"] == "shopee":
            # Shopee: só loja oficial (Shopee Mall) com o desconto que a própria Shopee mostra
            boa = (n.get("oficial") or n.get("selo") == "Shopee Mall") and desc_api >= DESCONTO_MIN and n.get("marca")
            if boa and not desc: desc = desc_api
        else:
            boa = n.get("oficial") and n.get("de_confirmado") and desc >= DESCONTO_MIN
        if not (boa and n.get("link") and n.get("foto")):
            continue
        if not salvar_foto(pid, n["foto"]): continue
        quando = n.get("preco_conferido_em") or n.get("criado_em")
        prods[pid] = {
            "id": pid, "nome": n["nome"], "preco": num(n["preco"]), "preco_original": num(n.get("preco_original")),
            "desconto": desc, "loja": n["loja"], "selo": n.get("selo"), "oficial": True, "marca": n.get("marca"),
            "link": n["link"], "foto_id": pid, "cupom": None, "cupom_desc": "", "cupom_link": "",
            "cat": None, "categoria": n.get("categoria"), "vendas": int(num(n.get("vendas")) or 0),
            "cupom_produto": n.get("cupom_produto"), "desconto_api": desc_api, "quando": quando, "data": str(quando)[:10], "origem": "robo"}

    # 3) tira os velhos e os sem foto
    limite = (datetime.now(timezone.utc) - timedelta(days=DIAS)).date().isoformat()
    # Mercado Livre: o robô só consegue conferir o que aparece na vitrine da loja oficial;
    # se o preço não foi conferido nos últimos 3 dias, sai do site (pra nunca mostrar preço velho)
    limite_ml = (datetime.now(timezone.utc) - timedelta(days=3)).date().isoformat()
    lista = [p for p in prods.values() if str(p.get("data", "")) >= limite and (IMG / f"{p['id']}.jpg").exists()
             and not (p.get("loja") == "mercadolivre" and str(p.get("data", "")) < limite_ml)]
    # só fica o que ainda está em promoção (desconto de verdade, desconto da loja ou cupom do produto)
    def em_promo(p):
        return (p.get("desconto") or 0) >= 5 or (p.get("desconto_api") or 0) >= 5 or bool(p.get("cupom_produto"))
    fora = [p["nome"][:40] for p in lista if not em_promo(p)]
    lista = [p for p in lista if em_promo(p)]
    if fora: print(f"saíram {len(fora)} que não estão mais em promoção")
    lista.sort(key=lambda p: str(p.get("quando") or ""), reverse=True)
    lista = lista[:MAX]
    hoje = datetime.now(timezone.utc).date().isoformat()
    cupons = [c for c in dados.get("cupons", []) if not c.get("validade") or c["validade"] >= hoje]

    # limpa fotos que não são mais usadas
    usados = {p["id"] for p in lista}
    for f in IMG.glob("*.jpg"):
        if f.stem not in usados: f.unlink()

    novo = {"produtos": lista, "cupons": cupons, "atualizado": datetime.now(timezone.utc).isoformat()}
    (AQUI / "dados.json").write_text(json.dumps(novo, ensure_ascii=False, indent=0))
    modelo = (AQUI / "modelo.html").read_text()
    js = json.dumps(novo, ensure_ascii=False).replace("</", "<\\/")
    (AQUI / "index.html").write_text(modelo.replace("__DADOS__", js, 1))
    print(f"vitrine: {len(lista)} produtos, {len(cupons)} cupons")


if __name__ == "__main__":
    main()
