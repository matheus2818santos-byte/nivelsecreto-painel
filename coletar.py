"""Coleta grátis de métricas (sem vidIQ): roda de hora em hora no GitHub Actions.

YouTube: API oficial (chave em YT_API_KEY). TikTok: páginas públicas do perfil e dos vídeos.
Acrescenta uma leitura em data/historico.json.
"""
import json, os, re, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path

CANAL_YT = "UCiSpTBXy2uLDs0wZWQ-HoVg"
TIKTOK = "nivelsecreto.br"
INICIO = "2026-12-26"          # vídeos do canal antes disso são de outra fase
LIMITE = 4 * 24 * 180          # ~180 dias de leituras a cada 15 min
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
DADOS = Path(__file__).parent / "data" / "historico.json"


def baixar(url, tentativas=3):
    for i in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            erro = e; time.sleep(3 * (i + 1))
    raise erro


def youtube():
    chave = os.environ.get("YT_API_KEY")
    if not chave:
        return {"erro": "sem chave"}
    base = "https://www.googleapis.com/youtube/v3"
    canal = json.loads(baixar(f"{base}/channels?part=statistics&id={CANAL_YT}&key={chave}"))["items"][0]["statistics"]
    itens = json.loads(baixar(f"{base}/playlistItems?part=contentDetails&maxResults=50&playlistId=UU{CANAL_YT[2:]}&key={chave}"))
    ids = [i["contentDetails"]["videoId"] for i in itens.get("items", [])]
    videos = []
    if ids:
        dados = json.loads(baixar(f"{base}/videos?part=snippet,statistics&id={','.join(ids)}&key={chave}"))
        for v in dados.get("items", []):
            if v["snippet"]["publishedAt"][:10] < INICIO:
                continue
            s = v["statistics"]
            videos.append({"id": v["id"], "titulo": v["snippet"]["title"].replace("#shorts", "").strip(),
                           "publicado": v["snippet"]["publishedAt"], "views": int(s.get("viewCount", 0)),
                           "likes": int(s.get("likeCount", 0)), "comentarios": int(s.get("commentCount", 0))})
    return {"inscritos": int(canal.get("subscriberCount", 0)), "views_canal": int(canal.get("viewCount", 0)), "videos": videos}


def _stats(html):
    m = re.search(r'"statsV2":\{([^}]*)\}', html) or re.search(r'"stats":\{([^}]*)\}', html)
    if not m:
        return None
    return {k: int(str(v).strip('"')) for k, v in re.findall(r'"(\w+)":("?\d+"?)', m.group(1))}


def tiktok(anterior=None):
    """Um pedido só (página de incorporação do perfil) traz as views de todos os vídeos.
    Curtidas, comentários etc. vêm das páginas dos vídeos quando o TikTok deixa; senão, da leitura anterior."""
    embed = baixar(f"https://www.tiktok.com/embed/@{TIKTOK}")
    m = re.search(r'<script[^>]*id="__FRONTITY_CONNECT_STATE__"[^>]*>(.*?)</script>', embed, re.S) or \
        re.search(r'<script[^>]*>(\{"source".*?)</script>', embed, re.S)
    dados = json.loads(m.group(1))
    pagina = next(v for k, v in dados["source"]["data"].items() if k.startswith("/embed/@"))
    ant = {v["id"]: v for v in (anterior or {}).get("videos", [])}
    lista = list(pagina.get("videoList", []))
    vistos = {str(v.get("id")) for v in lista}
    # a página de incorporação às vezes omite vídeos: os já conhecidos continuam na lista
    lista += [{"id": i, "desc": a.get("titulo"), "playCount": a.get("views", 0)} for i, a in ant.items() if i not in vistos]
    videos = []
    for v in lista:
        vid = str(v.get("id"))
        base = ant.get(vid, {})
        item = {"id": vid, "titulo": (v.get("desc") or base.get("titulo") or vid).split("#")[0].strip()[:90],
                "publicado": datetime.fromtimestamp(int(v["createTime"]), timezone.utc).isoformat() if v.get("createTime") else base.get("publicado"),
                "views": int(v.get("playCount") or 0)}
        for k in ("likes", "comentarios", "compart", "salvos"):
            item[k] = base.get(k, 0)
        try:  # detalhes; se o TikTok recusar, fica o da leitura anterior
            s = _stats(baixar(f"https://www.tiktok.com/@{TIKTOK}/video/{vid}", tentativas=1)) or {}
            if "playCount" in s:
                item.update(views=s["playCount"], likes=s.get("diggCount", 0), comentarios=s.get("commentCount", 0),
                            compart=s.get("shareCount", 0), salvos=s.get("collectCount", 0))
        except Exception:
            pass
        videos.append(item); time.sleep(2)
    info = pagina.get("userInfo") or {}
    st = info.get("stats") or {}
    return {"seguidores": st.get("followerCount", (anterior or {}).get("seguidores", 0)),
            "curtidas_perfil": st.get("heartCount", (anterior or {}).get("curtidas_perfil", 0)), "videos": videos}


def instagram():
    """O Instagram só sai pelo vidIQ: a rotina diária grava data/instagram.json neste repositório,
    e aqui só copiamos a última leitura para o histórico."""
    arq = Path(__file__).parent / "data" / "instagram.json"
    if not arq.exists():
        return {"erro": "ainda sem leitura do Instagram"}
    return json.loads(arq.read_text(encoding="utf-8"))


def main():
    leitura = {"at": datetime.now(timezone.utc).replace(microsecond=0).isoformat()}
    hist = json.loads(DADOS.read_text(encoding="utf-8")) if DADOS.exists() else []
    ultimo_bom = lambda rede: next((h[rede] for h in reversed(hist) if rede in h and "erro" not in h[rede]), None)
    for nome, f in (("youtube", youtube), ("tiktok", lambda: tiktok(ultimo_bom("tiktok"))), ("instagram", instagram)):
        try:
            leitura[nome] = f()
        except Exception as e:
            bom = ultimo_bom(nome)
            # rede recusou agora: repete a última leitura boa (marcada) para o painel não cair para zero
            leitura[nome] = {**bom, "repetido": True, "aviso": str(e)[:120]} if bom else {"erro": str(e)[:200]}
    hist.append(leitura)
    DADOS.parent.mkdir(exist_ok=True)
    DADOS.write_text(json.dumps(hist[-LIMITE:], ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    yt, tt = leitura["youtube"], leitura["tiktok"]
    print("YouTube:", yt.get("erro") or f'{len(yt["videos"])} vídeos', "| TikTok:", tt.get("erro") or f'{len(tt["videos"])} vídeos')


if __name__ == "__main__":
    main()
