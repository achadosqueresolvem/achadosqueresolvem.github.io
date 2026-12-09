#!/usr/bin/env python3
"""Responde "comente QUERO" automaticamente: manda o link do produto no direct (resposta privada
oficial da API do Instagram) e responde no comentário "Te mandei o link no direct! 📩".

Uso:
  python3 engine/responder_comentarios.py [--simular] [--max 30]

Chave da API:
  - Na sessão do Claude: o proxy injeta a chave (cabeçalho "Bearer PROXY").
  - Fora dela (ex.: GitHub Actions): variável de ambiente IG_TOKEN (segredo do repositório).

De onde vem o link: aba pública "Página" da planilha (CSV), casando o permalink do Reel.
Sem estado: um comentário já atendido tem resposta da própria conta; a API também só aceita
1 mensagem privada por comentário (e só até 7 dias depois do comentário).
Documentação conferida em 27/11/2026: developers.facebook.com/docs/instagram-platform/private-replies
"""
import argparse
import csv
import io
import json
import os
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://graph.facebook.com/v27.0"
IG_ID = "17841467902997565"
CONTA = "achadosqueresolvem_br"
CSV_URL = ("https://docs.google.com/spreadsheets/d/e/2PACX-1vRNR3e-aXT3_U8IX_1GbzIJ5W_0RhvPOvfIUsPoFWPYoM1lwUB-"
           "OHNmXi6TmdktTRQ4ov5YLzMRPw__/pub?gid=6&single=true&output=csv")
PALAVRAS = ("quero", "link", "eu quero", "manda", "me manda")
RESPOSTA_PUBLICA = "Te mandei o link no direct! 📩"
PAGINA = "https://achadosqueresolvem.github.io/"
CANAL = "https://whatsapp.com/channel/0029Vb9V0zpE50Uls6eM6Z3d"
CONVITE = "\n\n📲 Quer um achado por dia? Siga nosso canal no WhatsApp: " + CANAL
MSG_GERAL = ("Oi! Aqui estão todos os achados, com os links de cada produto 👇\n" + PAGINA +
             "\n\n#publi: são links de afiliado, posso receber comissão pela compra, sem custo extra para você. 💛" + CONVITE)
TOKEN = os.environ.get("IG_TOKEN") or "PROXY"
if os.environ.get("GITHUB_ACTIONS") and TOKEN == "PROXY":
    sys.exit("ERRO: segredo IG_TOKEN não configurado no repositório (Settings → Secrets and variables → Actions).")


def chamar(metodo, caminho, params=None, corpo=None):
    url = caminho if caminho.startswith("http") else f"{API}/{caminho.lstrip('/')}"
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    data, headers = None, {"Authorization": f"Bearer {TOKEN}"}
    if corpo is not None:
        data = json.dumps(corpo).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=metodo, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{metodo} {caminho}: HTTP {e.code} {e.read().decode(errors='replace')[:300]}") from None


def normalizar(t):
    t = unicodedata.normalize("NFD", t or "").lower()
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def pediu_link(texto):
    t = normalizar(texto)
    return any(p in t for p in PALAVRAS)


def produtos_por_reel():
    req = urllib.request.Request(CSV_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        linhas = list(csv.DictReader(io.StringIO(r.read().decode("utf-8"))))
    mapa = {}
    for l in linhas:
        reel = (l.get("reel") or "").strip().rstrip("/")
        link = (l.get("link") or "").strip()
        if reel and link.startswith("https://meli.la/"):
            mapa[reel] = l
            # versões extras do Reel do mesmo produto (coluna "reels_extras", separadas por espaço)
            for extra in (l.get("reels_extras") or "").split():
                mapa[extra.strip().rstrip("/")] = l
    return mapa


def mensagem(prod):
    nome = prod.get("produto", "o produto")
    lista = (prod.get("lista") or "").strip()
    texto = f"Oi! Aqui está o link do {nome} 👇\n{prod['link']}\n"
    if lista:
        texto += f"\nEle abre a lista {lista} no Mercado Livre: procure o produto pela foto.\n"
    texto += "\n#publi: é um link de afiliado, posso receber comissão pela compra, sem custo extra para você. 💛"
    return texto + CONVITE


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--simular", action="store_true", help="não envia nada; só mostra o que faria")
    ap.add_argument("--max", type=int, default=30, help="limite de respostas por execução")
    a = ap.parse_args()

    agora = datetime.now(timezone.utc)
    limite = agora - timedelta(days=7)
    mapa = produtos_por_reel()
    midias = chamar("GET", f"{IG_ID}/media", {"fields": "id,permalink,timestamp", "limit": 25}).get("data", [])
    feitos, ignorados, erros = [], 0, []
    for m in midias:
        prod = mapa.get((m.get("permalink") or "").rstrip("/"))  # None = carrossel/post geral: manda a página
        comentarios = chamar("GET", f"{m['id']}/comments",
                             {"fields": "id,text,timestamp,username,replies{username}", "limit": 50}).get("data", [])
        for c in comentarios:
            if len(feitos) >= a.max:
                break
            quando = datetime.strptime(c["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
            ja = any(r.get("username") == CONTA for r in (c.get("replies") or {}).get("data", []))
            if c.get("username") == CONTA or quando < limite or ja or not pediu_link(c.get("text")):
                ignorados += 1
                continue
            texto = mensagem(prod) if prod else MSG_GERAL
            item = {"comentario": c["id"], "reel": m["permalink"], "produto": prod.get("produto") if prod else "(página com todos)"}
            if a.simular:
                item["mensagem"] = texto
                feitos.append(item)
                continue
            try:
                chamar("POST", f"{IG_ID}/messages",
                       corpo={"recipient": {"comment_id": c["id"]}, "message": {"text": texto}})
            except RuntimeError as e:
                # 1 mensagem por comentário: se já foi enviada antes, só falta a resposta pública
                if "already" not in str(e).lower() and "2534022" not in str(e):
                    erros.append({**item, "erro": str(e)[:200]})
                    continue
            try:
                chamar("POST", f"{c['id']}/replies", {"message": RESPOSTA_PUBLICA})
            except RuntimeError as e:
                erros.append({**item, "erro": "resposta pública: " + str(e)[:200]})
                continue
            feitos.append(item)
    print(json.dumps({"respondidos": feitos, "ignorados": ignorados, "erros": erros,
                      "simulado": a.simular, "hora_utc": agora.isoformat(timespec="seconds")},
                     ensure_ascii=False, indent=2))
    sys.exit(1 if erros else 0)


if __name__ == "__main__":
    main()
