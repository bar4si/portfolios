"""Gera as revistas HTML dos portfolios e a pagina-indice do site.

Uso:
    python gerar.py resiliencia-organica    gera so esse portfolio (e o indice)
    python gerar.py                         gera todos (e o indice)

Cada portfolio e uma pasta com:
    textos.json     textos e sequencia de paginas
    images/         as fotos (N.jpg), com os nomes usados em "fotos" no textos.json
    modelo.html     o visual da revista (cada portfolio tem o seu)

O resultado sai em <pasta>/index.html, com as fotos embutidas, e em index.html
na raiz, que lista todos os portfolios (visual em modelo-indice.html).

Com "baixar": true no textos.json, o portfolio e uma galeria de papeis de parede:
cada foto e gravada em <pasta>/papeis/, em 2160 de altura, para download, e em
<pasta>/previas/, em 1440, para a pagina mostrar. So as miniaturas da faixa de
navegacao vao embutidas no HTML, que assim fica leve.
Cada foto ganha tambem <pasta>/celular/<nome>.jpg, em 3120 de altura: a pagina
deixa o visitante escolher uma fatia vertical (9:19,5) e recorta no navegador.
"foco" na foto (0 a 1, da esquerda para a direita) e onde a fatia comeca; sem
ele, no centro. Fotos com menos de 2160 de altura nao tem versao de celular.
"celular": false no textos.json dispensa essa versao. "alturas" (opcional) troca as
alturas do download e da previa: {"papel": 3840, "previa": 1920}, para fotos verticais.
"datas": true no textos.json leva para a pagina a data em que cada foto foi tirada,
lida do proprio arquivo (EXIF). Se a foto nao tiver, escreva na foto: "data": "2026-12-05".
O nome do arquivo vem de "arquivo" na foto (ou do nome da foto, se faltar).
"grupos" (opcional) divide a galeria: [{"titulo": ..., "fotos": [nomes]}]. A ordem
da lista e a ordem da pagina; fotos fora de qualquer grupo vao para "Outras", no fim.
Publicado no GitHub Pages, cada portfolio abre em .../<pasta>/.
"""
import base64, html, io, json, os, sys
from datetime import datetime
from PIL import Image, ImageOps

RAIZ = os.path.dirname(os.path.abspath(__file__))
ALTURA_MAX = 2160
ALTURA_CAPA = 1200
ALTURA_PREVIA = 1440
ALTURA_MINI = 270
ALTURA_CELULAR = 3120
ALTURA_MIN_CELULAR = 2160
PROPORCAO_CELULAR = 9 / 19.5
PASTA_PAPEIS = "papeis"
PASTA_CELULAR = "celular"
PASTA_PREVIAS = "previas"
MARCA = "/*__IMGS__*/"
MARCA_CARTOES = "<!--__CARTOES__-->"
MARCA_AUTOR = "<!--__AUTOR__-->"


def ler(caminho):
    with open(caminho, encoding="utf-8") as f:
        return f.read()


def gravar(caminho, conteudo):
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(conteudo)


def abrir(pasta, chave, altura):
    """Le images/<chave>.jpg e reduz para a altura dada. Devolve a imagem e o perfil de cor."""
    original = Image.open(os.path.join(pasta, "images", f"{chave}.jpg"))
    icc = original.info.get("icc_profile")
    im = ImageOps.exif_transpose(original).convert("RGB")
    if im.height > altura:
        im = im.resize((round(im.width * altura / im.height), altura), Image.LANCZOS)
    return im, icc


def foto(pasta, chave, altura, qualidade=82):
    """Le images/<chave>.jpg, reduz para a altura dada e devolve como data URI."""
    im, _ = abrir(pasta, chave, altura)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=qualidade, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def data_da_foto(pasta, chave):
    """Data em que images/<chave>.jpg foi tirada, como "2026-12-05T18:22:39", ou None se o arquivo nao disser."""
    with Image.open(os.path.join(pasta, "images", f"{chave}.jpg")) as im:
        tirada = im.getexif().get_ifd(0x8769).get(36867)  # DateTimeOriginal: "2026:12:05 18:22:39"
    try:
        return datetime.strptime(tirada, "%Y:%m:%d %H:%M:%S").isoformat()
    except (TypeError, ValueError):
        return None


def papel(pasta, chave, nome, altura=ALTURA_MAX):
    """Grava papeis/<nome>-<largura>x<altura>.jpg, o arquivo que o visitante baixa."""
    im, icc = abrir(pasta, chave, altura)
    sobra = im.width - round(im.height * 16 / 9)
    if 0 < sobra <= 2:  # o arredondamento deixou 3841 de largura: corta para 16:9 exato
        im = im.crop((sobra // 2, 0, sobra // 2 + im.width - sobra, im.height))
    arquivo = f"{PASTA_PAPEIS}/{nome}-{im.width}x{im.height}.jpg"
    salvar(im, icc, pasta, arquivo, 92)
    return {"baixar": arquivo, "largura": im.width, "altura": im.height}


def previa(pasta, chave, nome, altura=ALTURA_PREVIA):
    """Grava previas/<nome>.jpg, a versao que a pagina mostra, e devolve o caminho."""
    im, icc = abrir(pasta, chave, altura)
    arquivo = f"{PASTA_PREVIAS}/{nome}.jpg"
    salvar(im, icc, pasta, arquivo, 82)
    return arquivo


def celular(pasta, chave, nome):
    """Grava celular/<nome>.jpg, de onde a pagina recorta a fatia vertical. None se a foto for baixa demais."""
    im, icc = abrir(pasta, chave, ALTURA_CELULAR)
    if im.height < ALTURA_MIN_CELULAR:
        return None
    arquivo = f"{PASTA_CELULAR}/{nome}.jpg"
    salvar(im, icc, pasta, arquivo, 90)
    largura = round(im.height * PROPORCAO_CELULAR)
    return {"fonte": arquivo, "fonte_largura": im.width, "largura": largura, "altura": im.height,
            "nome": f"{nome}-celular-{largura}x{im.height}.jpg"}


def salvar(im, icc, pasta, arquivo, qualidade):
    destino = os.path.join(pasta, arquivo)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    extras = {"icc_profile": icc} if icc else {}
    im.save(destino, "JPEG", quality=qualidade, optimize=True, progressive=True, **extras)


def organizar_grupos(textos):
    """Confere "grupos" e reordena "fotos" na ordem dos grupos. Fotos sem grupo vao para "Outras"."""
    grupos, fotos = textos.get("grupos"), textos["fotos"]
    if not grupos:
        return
    vistas = set()
    for g in grupos:
        for k in g["fotos"]:
            if k not in fotos:
                sys.exit(f'Grupo "{g["titulo"]}": foto "{k}" nao esta em "fotos".')
            if k in vistas:
                sys.exit(f'Foto "{k}" aparece em mais de um grupo.')
            vistas.add(k)
    soltas = [k for k in fotos if k not in vistas]
    if soltas:
        grupos.append({"titulo": "Outras", "fotos": soltas})
    textos["grupos"] = [g for g in grupos if g["fotos"]]
    textos["fotos"] = {k: fotos[k] for g in textos["grupos"] for k in g["fotos"]}


def portfolios():
    return sorted(d for d in os.listdir(RAIZ) if os.path.exists(os.path.join(RAIZ, d, "textos.json")))


def gerar(nome):
    pasta = os.path.join(RAIZ, nome)
    textos = json.loads(ler(os.path.join(pasta, "textos.json")))
    modelo = ler(os.path.join(pasta, "modelo.html"))
    assert MARCA in modelo, "modelo.html sem o marcador " + MARCA

    baixar = textos.get("baixar")
    if baixar:  # galeria: so as miniaturas vao embutidas; previas e papeis sao arquivos a parte
        organizar_grupos(textos)
        alturas = textos.get("alturas", {})
        for chave, f in textos["fotos"].items():
            arquivo = f.get("arquivo", chave)
            if textos.get("datas") and not f.get("data"):
                f["data"] = data_da_foto(pasta, chave)
                if not f["data"]:
                    sys.exit(f'Foto "{chave}" sem data no arquivo: escreva "data": "AAAA-MM-DD" no textos.json.')
            f.update(papel(pasta, chave, arquivo, alturas.get("papel", ALTURA_MAX)))
            f["previa"] = previa(pasta, chave, arquivo, alturas.get("previa", ALTURA_PREVIA))
            cel = celular(pasta, chave, arquivo) if textos.get("celular", True) else None
            if cel:
                f["celular"] = cel
            f["mini"] = foto(pasta, chave, ALTURA_MINI, 75)
        fotos = {}
    else:
        fotos = {chave: foto(pasta, chave, ALTURA_MAX) for chave in textos["fotos"]}
    dados = ("const IMG=" + json.dumps(fotos) + ";\nconst T="
             + json.dumps(textos, ensure_ascii=False).replace("</", "<" + chr(92) + "/") + ";")
    saida = os.path.join(pasta, "index.html")
    gravar(saida, modelo.replace(MARCA, dados))
    print(f"{nome}/index.html gerada ({os.path.getsize(saida) / 1e6:.1f} MB, {len(textos['fotos'])} fotos)")


def gerar_indice():
    modelo = ler(os.path.join(RAIZ, "modelo-indice.html"))
    for marca in (MARCA_CARTOES, MARCA_AUTOR):
        assert marca in modelo, "modelo-indice.html sem o marcador " + marca

    e = html.escape
    cartoes, autores = [], []
    for nome in portfolios():
        pasta = os.path.join(RAIZ, nome)
        if not os.path.exists(os.path.join(pasta, "index.html")):
            continue  # ainda nao gerado
        t = json.loads(ler(os.path.join(pasta, "textos.json")))
        capa = t["capa"]
        if capa["autor"] not in autores:
            autores.append(capa["autor"])
        # rotulo do cartao: a data da chamada ("... · Novembro de 2026") ou, sem data, o total de fotos
        rotulo = capa["chamada"].split("·")[-1].strip() if "·" in capa["chamada"] else f'{len(t["fotos"])} fotos'
        cartoes.append(
            f'<a class="cartao" href="{e(nome)}/">'
            f'<figure><img src="{foto(pasta, capa["foto"], ALTURA_CAPA, 80)}" alt="Capa de {e(t["titulo"])} {e(t["titulo_italico"])}"></figure>'
            f'<div class="lab">{e(rotulo)}</div>'
            f'<h2>{e(t["titulo"])} <em>{e(t["titulo_italico"])}</em></h2>'
            f'<p>{e(t["subtitulo"])}</p></a>')

    saida = os.path.join(RAIZ, "index.html")
    gravar(saida, modelo.replace(MARCA_CARTOES, "\n".join(cartoes)).replace(MARCA_AUTOR, e(" · ".join(autores))))
    print(f"index.html gerado ({os.path.getsize(saida) / 1e6:.1f} MB, {len(cartoes)} portfolio(s))")


if __name__ == "__main__":
    nomes = [a.strip("/\\") for a in sys.argv[1:]] or portfolios()
    if not nomes:
        sys.exit("Nenhum portfolio encontrado (pasta com textos.json).")
    for n in nomes:
        gerar(n)
    gerar_indice()
