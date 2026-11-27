#!/usr/bin/env python3
"""Carrossel semanal "Achados da semana": gera os slides (JPEG 1080x1350) com os produtos publicados
nos últimos 7 dias (aba pública "Página" da planilha) e, com --publicar, publica no Instagram.

Uso:
  python3 automacao/carrossel_semanal.py gerar   --saida carrossel/AAAA-MM-DD
  python3 automacao/carrossel_semanal.py publicar --saida carrossel/AAAA-MM-DD --base-url https://achadosqueresolvem.github.io

A API do Instagram só aceita imagens de carrossel por URL pública: por isso os slides são gravados no
repositório (GitHub Pages) antes de publicar. Token: variável IG_TOKEN (segredo do repositório).
Regras de conteúdo: sem preço, sem desconto, nomes já usados nos Reels, #publi na legenda.
"""
import argparse
import csv
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
CSV_URL = ("https://docs.google.com/spreadsheets/d/e/2PACX-1vRNR3e-aXT3_U8IX_1GbzIJ5W_0RhvPOvfIUsPoFWPYoM1lwUB-"
           "OHNmXi6TmdktTRQ4ov5YLzMRPw__/pub?gid=6&single=true&output=csv")
API = "https://graph.facebook.com/v27.0"
IG_ID = "17841467902997565"
BRT = timezone(timedelta(hours=-3))
W, H = 1080, 1350
NAVY, NAVY2, YELLOW, WHITE, GRAY = (15, 39, 71), (22, 53, 95), (255, 183, 3), (248, 250, 252), (180, 192, 210)
MIN_PRODUTOS, MAX_PRODUTOS = 3, 8


def fonte(peso, tam):
    return ImageFont.truetype(str(AQUI / "fontes" / f"Poppins-{peso}.ttf"), tam)


def baixar(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def produtos_da_semana(agora):
    linhas = list(csv.DictReader(io.StringIO(baixar(CSV_URL).decode("utf-8"))))
    inicio = agora - timedelta(days=7)
    sel = []
    for l in linhas:
        try:
            quando = datetime.strptime(l["publicado_em"].strip(), "%Y-%m-%d %H:%M").replace(tzinfo=BRT)
        except (KeyError, ValueError):
            continue
        if inicio <= quando <= agora and l.get("link", "").startswith("https://meli.la/"):
            sel.append({**l, "_quando": quando})
    sel.sort(key=lambda x: x["_quando"])
    return sel[-MAX_PRODUTOS:]


def foto(l):
    f = l["foto"].strip()
    raw = (RAIZ / f).read_bytes() if not f.startswith("http") else baixar(f)
    return Image.open(io.BytesIO(raw)).convert("RGB")


def quebrar(d, texto, f, largura):
    linhas, atual = [], ""
    for p in texto.split():
        t = f"{atual} {p}".strip()
        if d.textlength(t, font=f) <= largura:
            atual = t
        else:
            linhas.append(atual)
            atual = p
    return linhas + ([atual] if atual else [])


def centro(d, y, texto, f, cor, largura=W - 140, entre=1.18):
    linhas = quebrar(d, texto, f, largura)
    for i, l in enumerate(linhas):
        d.text(((W - d.textlength(l, font=f)) / 2, y + i * f.size * entre), l, font=f, fill=cor)
    return y + len(linhas) * f.size * entre


def fundo():
    im = Image.new("RGB", (W, H), NAVY)
    brilho = Image.new("L", (W, H), 0)
    ImageDraw.Draw(brilho).ellipse([W * .45, -300, W * 1.4, 600], fill=90)
    brilho = brilho.filter(ImageFilter.GaussianBlur(160))
    im.paste(Image.new("RGB", (W, H), (46, 92, 158)), (0, 0), brilho)
    return im


def logo(tam):
    return Image.open(AQUI / "logo.png").convert("RGBA").resize((tam, tam), Image.LANCZOS)


def slide_capa(n, ini, fim):
    im = fundo()
    im.paste(logo(260), ((W - 260) // 2, 150), logo(260))
    d = ImageDraw.Draw(im)
    y = centro(d, 480, "Achados da semana", fonte("ExtraBold", 108), WHITE)
    y = centro(d, y + 30, f"{n} produtos úteis do Mercado Livre", fonte("SemiBold", 50), YELLOW)
    centro(d, y + 30, f"{ini:%d/%m} a {fim:%d/%m}", fonte("Regular", 40), GRAY)
    f = fonte("Bold", 44)
    t = "Arraste para o lado  >"
    d.rounded_rectangle([(W - d.textlength(t, font=f)) / 2 - 40, 1120, (W + d.textlength(t, font=f)) / 2 + 40, 1210],
                        radius=45, fill=YELLOW)
    d.text(((W - d.textlength(t, font=f)) / 2, 1134), t, font=f, fill=NAVY)
    return im


def slide_produto(i, n, l):
    im = fundo()
    d = ImageDraw.Draw(im)
    fb = fonte("Bold", 38)
    marca = f"{i}/{n}"
    d.rounded_rectangle([70, 70, 70 + d.textlength(marca, font=fb) + 50, 140], radius=35, fill=YELLOW)
    d.text((95, 78), marca, font=fb, fill=NAVY)
    fl = fonte("SemiBold", 34)
    lista = (l.get("lista") or "").upper()
    d.text((W - 70 - d.textlength(lista, font=fl), 88), lista, font=fl, fill=GRAY)
    # foto
    ft = foto(l)
    s = min(ft.size)
    ft = ft.crop(((ft.width - s) // 2, (ft.height - s) // 2, (ft.width - s) // 2 + s, (ft.height - s) // 2 + s)).resize((860, 860), Image.LANCZOS)
    mask = Image.new("L", (860, 860), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, 859, 859], radius=48, fill=255)
    im.paste(ft, (110, 180), mask)
    d = ImageDraw.Draw(im)
    centro(d, 1075, l["produto"], fonte("ExtraBold", 58), WHITE, largura=W - 160, entre=1.15)
    f = fonte("SemiBold", 36)
    t = "Comente QUERO e receba o link no direct"
    d.text(((W - d.textlength(t, font=f)) / 2, 1265), t, font=f, fill=YELLOW)
    return im


def slide_final():
    im = fundo()
    im.paste(logo(300), ((W - 300) // 2, 170), logo(300))
    d = ImageDraw.Draw(im)
    y = centro(d, 540, "Gostou de algum?", fonte("ExtraBold", 96), WHITE)
    y = centro(d, y + 40, "Comente QUERO que eu te mando os links no direct", fonte("Bold", 54), YELLOW, largura=W - 180)
    y = centro(d, y + 40, "ou acesse todos os achados pelo link da bio", fonte("Regular", 42), WHITE, largura=W - 120)
    centro(d, 1230, "#publi · contém links de afiliado", fonte("Regular", 34), GRAY)
    return im


def legenda(prods):
    nomes = "\n".join(f"{i}. {p['produto']} ({p.get('lista', '').strip()})" for i, p in enumerate(prods, 1))
    return (f"Os achados da semana 🛒\n\n{nomes}\n\n"
            "💬 Comente QUERO que eu te mando os links no direct\n"
            "Ou confira os preços atualizados no link da bio 👆\n\n"
            "#publi Contém links de afiliado — posso receber comissão por compras feitas pelos links, "
            "sem custo extra para você.\n\n"
            "#achadosqueresolvem #achadosdasemana #achadinhos #mercadolivre #organizacao #casaorganizada")


def cmd_gerar(a):
    agora = datetime.now(BRT)
    prods = produtos_da_semana(agora)
    if len(prods) < MIN_PRODUTOS:
        print(json.dumps({"gerado": False, "motivo": f"só {len(prods)} produto(s) na semana (mínimo {MIN_PRODUTOS})"},
                         ensure_ascii=False))
        return
    out = RAIZ / a.saida
    out.mkdir(parents=True, exist_ok=True)
    slides = [slide_capa(len(prods), agora - timedelta(days=7), agora)]
    slides += [slide_produto(i, len(prods), p) for i, p in enumerate(prods, 1)]
    slides.append(slide_final())
    nomes = []
    for i, s in enumerate(slides, 1):
        nome = f"slide_{i:02d}.jpg"
        s.save(out / nome, "JPEG", quality=90)
        nomes.append(nome)
    (out / "legenda.txt").write_text(legenda(prods), encoding="utf-8")
    (out / "slides.json").write_text(json.dumps(nomes), encoding="utf-8")
    print(json.dumps({"gerado": True, "pasta": a.saida, "slides": len(nomes),
                      "produtos": [p["produto"] for p in prods]}, ensure_ascii=False, indent=2))


def chamar(metodo, caminho, params=None):
    token = os.environ.get("IG_TOKEN")
    if not token:
        sys.exit("ERRO: IG_TOKEN não configurado.")
    url = f"{API}/{caminho}"
    data = urllib.parse.urlencode(params).encode() if (params and metodo == "POST") else None
    if params and metodo == "GET":
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, data=data, method=metodo, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{metodo} {caminho}: HTTP {e.code} {e.read().decode(errors='replace')[:300]}") from None


def esperar(cid, limite=300):
    t0 = time.time()
    while True:
        st = chamar("GET", cid, {"fields": "status_code"}).get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED") or time.time() - t0 > limite:
            raise RuntimeError(f"container {cid}: {st}")
        time.sleep(5)


def cmd_publicar(a):
    out = RAIZ / a.saida
    if not (out / "slides.json").exists():
        print(json.dumps({"publicado": False, "motivo": "nada gerado esta semana"}, ensure_ascii=False))
        return
    nomes = json.loads((out / "slides.json").read_text())
    urls = [f"{a.base_url.rstrip('/')}/{a.saida}/{n}" for n in nomes]
    # o GitHub Pages leva ~1 min para servir os arquivos novos
    for u in urls:
        for _ in range(60):
            try:
                urllib.request.urlopen(urllib.request.Request(u, method="HEAD"), timeout=20)
                break
            except Exception:
                time.sleep(10)
        else:
            raise RuntimeError(f"imagem não ficou pública a tempo: {u}")
    filhos = []
    for u in urls:
        cid = chamar("POST", f"{IG_ID}/media", {"image_url": u, "is_carousel_item": "true"})["id"]
        filhos.append(cid)
    for cid in filhos:
        esperar(cid)
    cid = chamar("POST", f"{IG_ID}/media", {"media_type": "CAROUSEL", "children": ",".join(filhos),
                                           "caption": (out / "legenda.txt").read_text(encoding="utf-8")})["id"]
    esperar(cid)
    mid = chamar("POST", f"{IG_ID}/media_publish", {"creation_id": cid})["id"]
    info = chamar("GET", mid, {"fields": "permalink,timestamp"})
    print(json.dumps({"publicado": True, "media_id": mid, **info}, ensure_ascii=False, indent=2))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["gerar", "publicar"])
    p.add_argument("--saida", required=True)
    p.add_argument("--base-url", default="https://achadosqueresolvem.github.io")
    a = p.parse_args()
    (cmd_gerar if a.cmd == "gerar" else cmd_publicar)(a)


if __name__ == "__main__":
    main()
