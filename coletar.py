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
LIMITE = 24 * 180              # ~180 dias de leituras por hora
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


def tiktok():
    perfil = baixar(f"https://www.tiktok.com/@{TIKTOK}")
    st = _stats(perfil) or {}
    embed = baixar(f"https://www.tiktok.com/embed/@{TIKTOK}")
    ids = sorted(set(re.findall(r'"id":"(7\d{18})"', embed)) | set(re.findall(r"/video/(7\d{18})", embed)))
    videos = []
    for vid in ids:
        try:
            pg = baixar(f"https://www.tiktok.com/@{TIKTOK}/video/{vid}")
        except Exception:
            continue
        s = _stats(pg)
        if s is None or "playCount" not in s:
            continue
        desc = re.search(r'"desc":"((?:[^"\\]|\\.)*)"', pg)
        cria = re.search(r'"createTime":"?(\d+)', pg)
        titulo = json.loads('"' + desc.group(1) + '"').split("#")[0].strip() if desc else vid
        videos.append({"id": vid, "titulo": titulo[:90],
                       "publicado": datetime.fromtimestamp(int(cria.group(1)), timezone.utc).isoformat() if cria else None,
                       "views": s.get("playCount", 0), "likes": s.get("diggCount", 0), "comentarios": s.get("commentCount", 0),
                       "compart": s.get("shareCount", 0), "salvos": s.get("collectCount", 0)})
        time.sleep(1.5)
    return {"seguidores": st.get("followerCount", 0), "curtidas_perfil": st.get("heartCount", 0), "videos": videos}


def instagram():
    """O Instagram só sai pelo vidIQ: a rotina diária grava metricas/instagram.json no repositório
    privado da máquina, e aqui só copiamos a última leitura (token em PRIV_TOKEN)."""
    token = os.environ.get("PRIV_TOKEN")
    if not token:
        return {"erro": "sem acesso ao arquivo do Instagram"}
    req = urllib.request.Request(
        "https://api.github.com/repos/matheus2818santos-byte/maquina-reels-2027/contents/metricas/instagram.json",
        headers={"Authorization": f"token {token}", "Accept": "application/vnd.github.raw", "User-Agent": "coletor"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    leitura = {"at": datetime.now(timezone.utc).replace(microsecond=0).isoformat()}
    for nome, f in (("youtube", youtube), ("tiktok", tiktok), ("instagram", instagram)):
        try:
            leitura[nome] = f()
        except Exception as e:
            leitura[nome] = {"erro": str(e)[:200]}
    hist = json.loads(DADOS.read_text(encoding="utf-8")) if DADOS.exists() else []
    hist.append(leitura)
    DADOS.parent.mkdir(exist_ok=True)
    DADOS.write_text(json.dumps(hist[-LIMITE:], ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    yt, tt = leitura["youtube"], leitura["tiktok"]
    print("YouTube:", yt.get("erro") or f'{len(yt["videos"])} vídeos', "| TikTok:", tt.get("erro") or f'{len(tt["videos"])} vídeos')


if __name__ == "__main__":
    main()
