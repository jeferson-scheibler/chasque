"""Baixa uma página do site oficial de um lugar, com as mesmas defesas da agenda (agenda/ical.py).

O endereço vem do OpenStreetMap, que qualquer um edita, então é tratado como entrada de risco (SSRF): só HTTP
ou HTTPS nas portas padrão, o nome precisa resolver para IPs públicos, a conexão vai direto ao IP conferido,
cada redirecionamento é conferido de novo, e tamanho e tempo são limitados. O robots.txt do site é respeitado.
Sites de pequenos negócios ainda vivem em HTTP: por isso, ao contrário da agenda, HTTP também vale.
"""

import http.client
import ipaddress
import re
import socket
import ssl
from html.parser import HTMLParser
from urllib import robotparser
from urllib.parse import urljoin, urlsplit

AGENTE = "Chasque/1.0 (leitura do site oficial para mostrar o ingresso)"
TAMANHO_MAXIMO = 2 * 1024 * 1024
TEMPO_LIMITE = 12
REDIRECIONAMENTOS = 4
PORTAS = {"http": 80, "https": 443}


class PaginaIndisponivel(Exception):
    pass


def normalizar(url):
    url = (url or "").strip()
    if url and "://" not in url:
        url = "https://" + url
    partes = urlsplit(url)
    if partes.scheme not in PORTAS or not partes.hostname:
        raise PaginaIndisponivel("endereço inválido")
    if partes.port not in (None, PORTAS[partes.scheme]) or partes.username or partes.password:
        raise PaginaIndisponivel("endereço fora do padrão")
    return url


def _ips_publicos(host, porta):
    try:
        enderecos = {info[4][0] for info in socket.getaddrinfo(host, porta, type=socket.SOCK_STREAM)}
    except (socket.gaierror, UnicodeError):
        raise PaginaIndisponivel("servidor não encontrado")
    ips = [ipaddress.ip_address(e.split("%")[0]) for e in enderecos]
    if not ips or not all(ip.is_global for ip in ips):
        raise PaginaIndisponivel("endereço não público")
    return [str(ip) for ip in sorted(ips, key=lambda ip: (ip.version, str(ip)))]


def _conectar(ips, porta, tempo):
    erro = None
    for ip in ips:
        try:
            return socket.create_connection((ip, porta), tempo)
        except OSError as e:
            erro = e
    raise erro


class _Https(http.client.HTTPSConnection):
    def __init__(self, host, ips):
        super().__init__(host, 443, timeout=TEMPO_LIMITE, context=ssl.create_default_context())
        self._ips = ips

    def connect(self):
        self.sock = self._context.wrap_socket(_conectar(self._ips, 443, self.timeout), server_hostname=self.host)


class _Http(http.client.HTTPConnection):
    def __init__(self, host, ips):
        super().__init__(host, 80, timeout=TEMPO_LIMITE)
        self._ips = ips

    def connect(self):
        self.sock = _conectar(self._ips, 80, self.timeout)


def _get(url, aceita="text/html"):
    """(url final, tipo, bytes). Segue redirecionamentos conferindo cada destino."""
    url = normalizar(url)
    for _ in range(REDIRECIONAMENTOS + 1):
        partes = urlsplit(url)
        porta = PORTAS[partes.scheme]
        classe = _Https if partes.scheme == "https" else _Http
        conexao = classe(partes.hostname, _ips_publicos(partes.hostname, porta))
        caminho = (partes.path or "/") + (f"?{partes.query}" if partes.query else "")
        try:
            conexao.request("GET", caminho, headers={"User-Agent": AGENTE, "Accept": aceita,
                                                     "Accept-Language": "pt-BR,pt;q=0.9"})
            resposta = conexao.getresponse()
            if resposta.status in (301, 302, 303, 307, 308):
                url = normalizar(urljoin(url, resposta.getheader("Location", "")))
                continue
            if resposta.status != 200:
                raise PaginaIndisponivel(f"HTTP {resposta.status}")
            tipo = resposta.getheader("Content-Type", "")
            dados = resposta.read(TAMANHO_MAXIMO + 1)
        except (OSError, http.client.HTTPException) as erro:
            raise PaginaIndisponivel(f"sem conexão: {type(erro).__name__}")
        finally:
            conexao.close()
        if len(dados) > TAMANHO_MAXIMO:
            raise PaginaIndisponivel("página grande demais")
        return url, tipo, dados
    raise PaginaIndisponivel("redirecionamentos demais")


def permitido(url):
    """O robots.txt do site deixa ler essa página? Sem robots.txt (ou ilegível), deixa."""
    partes = urlsplit(normalizar(url))
    regras = robotparser.RobotFileParser()
    try:
        _, _, dados = _get(f"{partes.scheme}://{partes.netloc}/robots.txt", aceita="text/plain")
    except PaginaIndisponivel:
        return True
    regras.parse(dados.decode("utf-8", errors="replace").splitlines())
    return regras.can_fetch(AGENTE, url)


class _Leitor(HTMLParser):
    """Texto visível e links (texto, endereço) de uma página HTML."""

    IGNORAR = {"script", "style", "noscript", "svg", "template", "head"}
    QUEBRA = {"p", "div", "li", "tr", "br", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "td", "th"}

    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.partes = []
        self.links = []
        self._ignorando = 0
        self._link = None

    def handle_starttag(self, tag, attrs):
        if tag in self.IGNORAR:
            self._ignorando += 1
        elif tag == "a":
            href = dict(attrs).get("href") or ""
            self._link = [urljoin(self.base, href.strip()), []] if href and not href.startswith(("#", "javascript:", "mailto:", "tel:")) else None
        if tag in self.QUEBRA:
            self.partes.append("\n")

    def handle_endtag(self, tag):
        if tag in self.IGNORAR and self._ignorando:
            self._ignorando -= 1
        elif tag == "a" and self._link:
            texto = " ".join(" ".join(self._link[1]).split())
            self.links.append((texto, self._link[0]))
            self._link = None
        if tag in self.QUEBRA:
            self.partes.append("\n")
        elif tag in ("a", "span", "button", "td"):
            self.partes.append(" ")  # palavras de elementos vizinhos não grudam

    def handle_data(self, dados):
        if self._ignorando:
            return
        self.partes.append(dados)
        if self._link is not None:
            self._link[1].append(dados)

    def texto(self):
        linhas = (" ".join(l.split()) for l in "".join(self.partes).split("\n"))
        return "\n".join(l for l in linhas if l)


def _decodificar(tipo, dados):
    achado = re.search(r"charset=([\w-]+)", tipo or "") or re.search(rb'charset=["\']?([\w-]+)', dados[:4096])
    codificacao = achado.group(1) if achado else "utf-8"
    if isinstance(codificacao, bytes):
        codificacao = codificacao.decode("ascii", errors="ignore")
    try:
        return dados.decode(codificacao, errors="replace")
    except LookupError:
        return dados.decode("utf-8", errors="replace")


def pagina(url):
    """(url final, texto visível, [(texto do link, endereço)]). PaginaIndisponivel se não deu para ler."""
    if not permitido(url):
        raise PaginaIndisponivel("o robots.txt do site não deixa")
    final, tipo, dados = _get(url)
    if "html" not in tipo.lower():
        raise PaginaIndisponivel(f"não é HTML ({tipo.split(';')[0] or 'sem tipo'})")
    leitor = _Leitor(final)
    leitor.feed(_decodificar(tipo, dados))
    return final, leitor.texto(), leitor.links
