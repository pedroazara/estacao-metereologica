#!/usr/bin/env python3
"""Base HTTP: recebe coletas do celular e serve sessões, camadas e áreas.

    python3 software/servidor/servidor_telemetria.py --porta 8771

Hospedada na internet, a base escuta no endereço indicado pelo provedor e
exige a chave de SKYLOG_TOKEN (ver docs/06-hospedagem.md):

    SKYLOG_TOKEN=... python3 software/servidor/servidor_telemetria.py --host :: --porta 8100

O JSONL é preservado. O SQLite associa as leituras ao GPS do telefone,
sem Kalman ou MQTT. A interface e os recursos locais ficam em software/servidor/web/.
"""

import argparse
import base64
import gzip
import hmac
import json
import os
import socket
import sqlite3
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from processar_sessao import _epoch, abrir_banco, atualizar_derivados, processar_sessao
from camadas import catalogo_pontos, json_objeto, numero, ponto_da_linha
import planejamento


# ---------------------------------------------------------------------------
# Caminhos e banco
# ---------------------------------------------------------------------------
def _raiz():
    # Raiz do repositório: este arquivo fica em software/servidor/.
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _pasta_sincronizadas():
    pasta = os.path.join(_raiz(), "data", "sincronizadas")
    os.makedirs(pasta, exist_ok=True)
    return pasta


def _caminho_banco():
    return os.path.join(_raiz(), "data", "estacao.db")


# ---------------------------------------------------------------------------
# Acesso
# ---------------------------------------------------------------------------
def _token():
    """Chave de acesso da base, lida de SKYLOG_TOKEN a cada pedido.

    Sem a variável, a base aceita tudo: é o modo da rede local (Raspberry).
    Com ela, toda escrita exige a chave, e a leitura também, a menos que
    SKYLOG_LEITURA_PUBLICA=1 abra o site para qualquer visitante.
    """
    return os.environ.get("SKYLOG_TOKEN", "").strip()


def _leitura_publica():
    valor = os.environ.get("SKYLOG_LEITURA_PUBLICA", "").strip().lower()
    return valor in ("1", "true", "sim")


def _chave_do_pedido(cabecalho):
    """Extrai a chave de `Authorization`.

    Bearer é o que o aplicativo envia. Basic é o que o navegador envia depois
    de perguntar sozinho ao receber 401; o nome de usuário é ignorado e a
    senha é a chave. Assim o painel funciona sem código próprio de login.
    """
    tipo, _, valor = (cabecalho or "").partition(" ")
    tipo, valor = tipo.lower(), valor.strip()
    if tipo == "bearer":
        return valor
    if tipo == "basic":
        try:
            texto = base64.b64decode(valor, validate=True).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return ""
        return texto.partition(":")[2]
    return ""


def _validar_tracos(tracos):
    """Confere o formato de `tracos`: lista de {"raio_m": numero (0,500],
    "pontos": [[lat,lon], ...] nao vazia}. Devolve a mensagem de erro, ou None
    se estiver tudo certo. Cada pincelada carrega o proprio raio - e o que
    permite mudar o tamanho do pincel sem afetar o que ja foi pintado."""
    if not isinstance(tracos, list) or not tracos:
        return "tracos precisa ser uma lista nao vazia"
    for t in tracos:
        if not isinstance(t, dict):
            return "cada traco precisa ser {raio_m, pontos}"
        raio_m = t.get("raio_m")
        pontos = t.get("pontos")
        if not isinstance(raio_m, (int, float)) or raio_m <= 0 or raio_m > 500:
            return "raio_m de um traco fora da faixa (0-500 m)"
        if not isinstance(pontos, list) or not pontos:
            return "um traco esta sem pontos"
    return None


def _limpar_nome(s):
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in s)[:40] or "x"


def _contar_linhas(caminho):
    try:
        with open(caminho, "rb") as f:
            return sum(1 for _ in f)
    except OSError:
        return 0


def _ler_corpo(handler):
    """Le o corpo do POST aceitando as DUAS formas de envio.

    O HttpClient do Dart, quando o Content-Length nao e definido, manda o corpo
    em "chunked" (Transfer-Encoding), sem Content-Length. A leitura antiga so
    olhava Content-Length e recebia 0 bytes - era o bug de "chega 0 dados"
    apesar de o arquivo no telefone ter tudo. Agora: se ha Content-Length, le
    n bytes; senao, se for chunked, decodifica os pedacos ate o de tamanho 0.
    """
    cl = handler.headers.get("Content-Length")
    if cl is not None:
        n = int(cl)
        return handler.rfile.read(n) if n > 0 else b""

    te = (handler.headers.get("Transfer-Encoding") or "").lower()
    if "chunked" in te:
        partes = []
        while True:
            linha = handler.rfile.readline().strip()
            if not linha:
                continue
            tamanho = int(linha.split(b";")[0], 16)
            if tamanho == 0:
                handler.rfile.readline()   # consome o CRLF final
                break
            partes.append(handler.rfile.read(tamanho))
            handler.rfile.readline()        # CRLF apos cada pedaco
        return b"".join(partes)

    return b""


def _listar_sessoes():
    db = _caminho_banco()
    if not os.path.exists(db):
        return {"sessoes": []}
    con = abrir_banco(db)
    con.row_factory = sqlite3.Row
    try:
        linhas = con.execute(
            "SELECT sessao, dev, processada_em, n_derivado, metadados, bruto_sha256 AS revisao FROM sessoes "
            "ORDER BY sessao DESC").fetchall()
    finally:
        con.close()
    sessoes = []
    for linha in linhas:
        item = dict(linha)
        meta = json_objeto(item.pop("metadados"))
        item.update({k: meta.get(k) for k in
                     ("inicio", "fim", "sensores_selecionados", "selecao_registrada")})
        item["n_camadas"] = len(meta.get("camadas_ids", []))
        sessoes.append(item)
    # Prefixos diferentes (esp32-*, teste-*) não determinam a ordem temporal.
    sessoes.sort(key=lambda s: s.get("inicio") if numero(s.get("inicio")) is not None
                 else (_epoch(s.get("processada_em")) or 0), reverse=True)
    return {"sessoes": sessoes}


def _dev_da_sessao(nome):
    db = _caminho_banco()
    if not nome or not os.path.exists(db):
        return None
    con = abrir_banco(db)
    try:
        r = con.execute(
            "SELECT dev FROM sessoes WHERE sessao = ?", (nome,)).fetchone()
    finally:
        con.close()
    return r[0] if r else None


def _trajeto_sessao(nome):
    nome = os.path.basename(nome or "")
    db = _caminho_banco()
    vazio = {"cru": [], "kf": [], "pontos": [], "resumo": {}, "camadas": [],
             "sensores_selecionados": [], "selecao_registrada": False}
    if not nome or not os.path.exists(db):
        return vazio
    con = abrir_banco(db)
    con.row_factory = sqlite3.Row
    try:
        linhas = con.execute(
            "SELECT * FROM derivado WHERE sessao = ? ORDER BY ts, rowid", (nome,)).fetchall()
        sessao = con.execute("SELECT metadados FROM sessoes WHERE sessao = ?", (nome,)).fetchone()
        # AVG soma antes de dividir e pode transbordar com números finitos.
        # Normalizar pela maior magnitude mantém os termos entre -1 e 1.
        brutos = {r[0]: dict(n=r[1], min=r[2], max=r[3], media=numero(r[4])) for r in con.execute(
            """WITH escalas AS (
                SELECT camada,MAX(ABS(valor)) AS escala FROM amostras
                WHERE sessao = ? GROUP BY camada
            ) SELECT a.camada,COUNT(*),MIN(a.valor),MAX(a.valor),
                AVG(CASE WHEN e.escala = 0 THEN 0 ELSE a.valor / e.escala END) * e.escala
                FROM amostras a JOIN escalas e ON a.camada = e.camada
                WHERE a.sessao = ? GROUP BY a.camada""", (nome, nome))}
    finally:
        con.close()
    linhas = [r for r in linhas if numero(r["lat"], -90, 90) is not None and numero(r["lon"], -180, 180) is not None]
    meta = json_objeto(sessao[0] if sessao else None)
    pontos = [ponto_da_linha(r) for r in linhas]
    camadas = catalogo_pontos(pontos, meta.get("camadas_ids", []))
    for camada in camadas:
        stats = brutos.get(camada["id"], {"n": 0, "min": None, "max": None, "media": None})
        camada["n_amostras"] = stats["n"]
        camada["estatisticas_amostras"] = stats
    resumo = {"n": len(pontos), "duracao_s": max(0, (meta.get("fim") or 0) - (meta.get("inicio") or 0))}
    if pontos:
        ultimo = pontos[-1]
        resumo.update(vel=ultimo["vel"], sigma=ultimo["valores"].get("gps_precisao"))
        for medida in ("temp", "umid", "db", "t28", "t13", "lux"):
            vals = [p[medida] for p in pontos if p[medida] is not None]
            resumo[medida] = ultimo[medida]
            resumo[medida + "_min"] = min(vals) if vals else None
            resumo[medida + "_max"] = max(vals) if vals else None
    return {"cru": [[r["lat"], r["lon"]] for r in linhas],
            "kf": [[r["kf_lat"] if numero(r["kf_lat"], -90, 90) is not None else r["lat"],
                    r["kf_lon"] if numero(r["kf_lon"], -180, 180) is not None else r["lon"]] for r in linhas],
            "pontos": pontos, "resumo": resumo, "camadas": camadas,
            "sensores_selecionados": meta.get("sensores_selecionados", list(dict.fromkeys(c["sensor"] for c in camadas))),
            "selecao_registrada": meta.get("selecao_registrada", False), "metadados": meta}


# ---------------------------------------------------------------------------
# Painel
# ---------------------------------------------------------------------------
PASTA_PAINEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


TIPOS_ESTATICOS = {
    ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png",
    ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
}


def _arquivo_estatico(caminho):
    """Resolve somente a página conhecida e assets locais, sem escapar da pasta.

    A resolução real também impede que um symlink publique arquivos externos.
    A lista de extensões não permite banco, JSONL, Python ou arquivos de sistema.
    """
    fixos = {"/": ("index.html", "text/html; charset=utf-8"),
             "/painel.css": ("painel.css", TIPOS_ESTATICOS[".css"]),
             "/painel.js": ("painel.js", TIPOS_ESTATICOS[".js"])}
    raiz = Path(PASTA_PAINEL).resolve()
    if caminho in fixos:
        arquivo, tipo = fixos[caminho]
        return raiz / arquivo, tipo
    if not caminho.startswith("/assets/") or "\\" in caminho or "\0" in caminho:
        return None
    destino = (raiz / caminho.lstrip("/")).resolve()
    try:
        destino.relative_to(raiz / "assets")
    except ValueError:
        return None
    tipo = TIPOS_ESTATICOS.get(destino.suffix.lower())
    return (destino, tipo) if tipo else None



# ---------------------------------------------------------------------------
# Servidor HTTP
# ---------------------------------------------------------------------------
class Manipulador(BaseHTTPRequestHandler):
    # Um cliente que para de ler (celular saindo do Wi-Fi no meio de uma
    # resposta grande) segurava o servidor inteiro. Com uma thread por conexao
    # e este timeout, ele so prende a propria thread, e por no maximo 30 s.
    timeout = 30

    def log_message(self, formato, *args):
        pass

    def _json(self, codigo, obj):
        corpo = json.dumps(obj).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _acesso_permitido(self, escrita):
        token = _token()
        if not token or (not escrita and _leitura_publica()):
            return True
        chave = _chave_do_pedido(self.headers.get("Authorization"))
        if chave and hmac.compare_digest(chave.encode(), token.encode()):
            return True
        self._negar()
        return False

    def _negar(self):
        # Consome o corpo (até 4 MB) antes de responder: fechar a conexão com
        # o envio pela metade faz o cliente ver "conexão reiniciada" no lugar
        # do 401, e o aplicativo não saberia dizer que a chave está errada.
        try:
            restante = min(int(self.headers.get("Content-Length") or 0), 4 * 1024 * 1024)
            while restante > 0:
                lido = self.rfile.read(min(restante, 65536))
                if not lido:
                    break
                restante -= len(lido)
        except (ValueError, OSError):
            pass
        corpo = json.dumps(
            {"ok": False, "erro": "chave de acesso ausente ou incorreta"}).encode()
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="SkyLog", charset="UTF-8"')
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_POST(self):
        if not self._acesso_permitido(escrita=True):
            return
        if self.path == "/plano":
            self._post_plano()
            return
        if self.path == "/plano/atualizar":
            self._post_plano_atualizar()
            return
        if self.path == "/plano/apagar":
            self._post_plano_apagar()
            return
        if self.path == "/plano/ativar":
            self._post_plano_ativar()
            return
        if self.path == "/plano/desativar":
            self._post_plano_desativar()
            return
        if self.path != "/sync":
            self.send_error(404)
            return

        # Recepcao das coletas do celular. Manifesto por nome de arquivo: se a
        # sessao ja chegou, nao regrava (evita duplicata quando o envio repete).
        dev = self.headers.get("X-Dev", "desconhecido")
        sessao = os.path.basename(self.headers.get("X-Sessao", ""))
        if not sessao or "/" in sessao or "\\" in sessao:
            self._json(400, {"ok": False, "erro": "cabecalho X-Sessao invalido"})
            return
        try:
            corpo = _ler_corpo(self)
        except (ValueError, OSError) as e:
            self._json(400, {"ok": False, "erro": f"corpo ilegivel: {e}"})
            return

        pasta_dev = os.path.join(_pasta_sincronizadas(), _limpar_nome(dev))
        os.makedirs(pasta_dev, exist_ok=True)
        destino = os.path.join(pasta_dev, sessao)
        # Manifesto por TAMANHO, nao so por nome: se a sessao ja chegou mas o
        # novo envio e MAIOR, e uma versao mais completa da mesma coleta (o caso
        # de ter sincronizado durante a gravacao e reenviado depois de parar).
        # Aceita a maior e reprocessa; um reenvio igual ou menor e no-op.
        if os.path.exists(destino) and len(corpo) <= os.path.getsize(destino):
            try:
                n = processar_sessao(destino, _caminho_banco(), dev=dev)
                erro = None
            except Exception as exc:
                n, erro = 0, str(exc)
            self._json(200, {"ok": True, "ja_tinha": True,
                             "linhas": _contar_linhas(destino), "derivados": n,
                             "erro_processamento": erro})
            return

        # Grava em arquivo temporario e renomeia: uma queda no meio da escrita
        # nao deixa um arquivo pela metade passar por sessao completa.
        tmp = destino + ".parcial"
        try:
            with open(tmp, "wb") as f:
                f.write(corpo)
            os.replace(tmp, destino)
        except OSError as e:
            self._json(500, {"ok": False, "erro": str(e)})
            return

        linhas = _contar_linhas(destino)
        print(f"\nsync: recebida {dev}/{sessao} - {linhas} registros")

        # Processa na chegada. Uma falha aqui NAO perde a coleta - o cru ja esta
        # salvo, a sessao pode ser reprocessada depois. Planos NAO entram
        # aqui mais - o cruzamento com a area pintada e pos-processamento sob
        # demanda (planejamento.pontos_do_plano), nao um passo do /sync.
        n_deriv, erro = 0, None
        try:
            n_deriv = processar_sessao(destino, _caminho_banco(), dev=dev)
            print(f"sync: processada {sessao} - {n_deriv} pontos no banco")
        except Exception as e:      # noqa: BLE001 - custodia acima de tudo
            erro = str(e)
            print(f"sync: cru salvo, processamento falhou: {e}")

        self._json(200, {"ok": True, "ja_tinha": False, "linhas": linhas,
                         "derivados": n_deriv, "erro_processamento": erro})

    def _corpo_json(self):
        corpo = _ler_corpo(self)
        return json.loads(corpo.decode("utf-8")) if corpo else {}

    def _post_plano(self):
        try:
            j = self._corpo_json()
        except (ValueError, OSError, json.JSONDecodeError) as e:
            self._json(400, {"ok": False, "erro": f"corpo invalido: {e}"})
            return
        nome = str(j.get("nome") or "").strip()
        dev = str(j.get("dev") or "").strip()
        tracos = j.get("tracos")
        if not nome or not dev:
            self._json(400, {"ok": False, "erro": "esperado {nome, dev, tracos}"})
            return
        erro = _validar_tracos(tracos)
        if erro:
            self._json(400, {"ok": False, "erro": erro})
            return
        plano_id = planejamento.criar_plano(_caminho_banco(), nome, dev, tracos)
        p = planejamento.obter_plano(_caminho_banco(), plano_id)
        print(f"\nplano: criado '{nome}' ({dev})")
        self._json(200, {"ok": True, "id": plano_id, "plano": p})

    def _post_plano_atualizar(self):
        """Reedita o desenho de um plano ja salvo (substitui os tracos) -
        nome/dev/ativo continuam os mesmos, so a area pintada muda."""
        try:
            j = self._corpo_json()
            plano_id = int(j.get("id"))
        except (TypeError, ValueError, OSError, json.JSONDecodeError) as e:
            self._json(400, {"ok": False, "erro": f"esperado {{id, tracos}}: {e}"})
            return
        tracos = j.get("tracos")
        erro = _validar_tracos(tracos)
        if erro:
            self._json(400, {"ok": False, "erro": erro})
            return
        ok = planejamento.atualizar_plano(_caminho_banco(), plano_id, tracos)
        if not ok:
            self._json(404, {"ok": False, "erro": "plano nao encontrado"})
            return
        p = planejamento.obter_plano(_caminho_banco(), plano_id)
        self._json(200, {"ok": True, "plano": p})

    def _post_plano_apagar(self):
        try:
            j = self._corpo_json()
        except (ValueError, OSError, json.JSONDecodeError) as e:
            self._json(400, {"ok": False, "erro": f"corpo invalido: {e}"})
            return
        try:
            plano_id = int(j.get("id"))
        except (TypeError, ValueError):
            self._json(400, {"ok": False, "erro": "esperado {id}"})
            return
        planejamento.apagar_plano(_caminho_banco(), plano_id)
        self._json(200, {"ok": True})

    def _post_plano_ativar(self):
        """Marca um plano como o ativo do seu medidor - so guarda o dado.
        Quem vai LER isto (GET /plano/ativo?dev=) e o app, fase seguinte;
        nesta rodada so deixamos a base pronta para quando isso acontecer."""
        try:
            j = self._corpo_json()
            plano_id = int(j.get("id"))
        except (TypeError, ValueError, OSError, json.JSONDecodeError) as e:
            self._json(400, {"ok": False, "erro": f"esperado {{id}}: {e}"})
            return
        ok = planejamento.ativar_plano(_caminho_banco(), plano_id)
        if not ok:
            self._json(404, {"ok": False, "erro": "plano nao encontrado"})
            return
        self._json(200, {"ok": True})

    def _post_plano_desativar(self):
        try:
            j = self._corpo_json()
            plano_id = int(j.get("id"))
        except (TypeError, ValueError, OSError, json.JSONDecodeError) as e:
            self._json(400, {"ok": False, "erro": f"esperado {{id}}: {e}"})
            return
        planejamento.desativar_plano(_caminho_banco(), plano_id)
        self._json(200, {"ok": True})

    def do_GET(self):
        if not self._acesso_permitido(escrita=False):
            return
        caminho = unquote(urlparse(self.path).path)
        if caminho in ("/", "/painel.css", "/painel.js") or caminho.startswith("/assets/"):
            recurso = _arquivo_estatico(caminho)
            if recurso is None:
                self.send_error(404)
                return
            arquivo, tipo = recurso
            try:
                corpo = arquivo.read_bytes()
            except (OSError, ValueError):
                self.send_error(404)
                return
        elif self.path.startswith("/sessoes"):
            corpo, tipo = json.dumps(_listar_sessoes()).encode(), "application/json"
        elif self.path.startswith("/sessao/cobertura"):
            # Cruza os pontos DESTA sessao com o plano ATIVO do medidor dela -
            # "quais pontos desta caminhada cairam dentro da area planejada".
            q = parse_qs(urlparse(self.path).query)
            nome = (q.get("nome") or [""])[0]
            dev = _dev_da_sessao(nome)
            cov = planejamento.cobertura_sessao(_caminho_banco(), dev, nome) \
                if dev else None
            corpo = json.dumps(cov if cov else {}).encode()
            tipo = "application/json"
        elif self.path.startswith("/sessao"):
            q = parse_qs(urlparse(self.path).query)
            nome = (q.get("nome") or [""])[0]
            corpo, tipo = json.dumps(_trajeto_sessao(nome)).encode(), "application/json"
        elif self.path.startswith("/planos"):
            # `?dev=` filtra (o app so quer ver os planos da propria estacao);
            # sem o parametro, lista todos (o painel da base quer ver tudo).
            q = parse_qs(urlparse(self.path).query)
            dev = (q.get("dev") or [None])[0]
            corpo = json.dumps(
                planejamento.listar_planos(_caminho_banco(), dev)).encode()
            tipo = "application/json"
        elif self.path.startswith("/plano/ativo"):
            # Endpoint pronto para o APP consumir (fase seguinte, fora desta
            # rodada) - devolve o plano ativo daquele medidor, ou {} se
            # nenhum plano estiver marcado ativo para ele.
            q = parse_qs(urlparse(self.path).query)
            dev = (q.get("dev") or [""])[0]
            p = planejamento.plano_ativo(_caminho_banco(), dev)
            corpo = json.dumps(p if p else {}).encode()
            tipo = "application/json"
        elif self.path.startswith("/plano/camadas"):
            q = parse_qs(urlparse(self.path).query)
            try:
                plano_id = int((q.get("id") or ["0"])[0])
            except ValueError:
                plano_id = 0
            corpo = json.dumps(planejamento.camadas_do_plano(_caminho_banco(), plano_id)).encode()
            tipo = "application/json"
        elif self.path.startswith("/plano/pontos"):
            # POS-processamento sob demanda: cruza a area do plano contra as
            # amostras que ja existem no banco, na hora - nada pre-calculado
            # (ver planejamento.pontos_do_plano).
            q = parse_qs(urlparse(self.path).query)
            try:
                plano_id = int((q.get("id") or ["0"])[0])
            except ValueError:
                plano_id = 0
            corpo = json.dumps(
                planejamento.pontos_do_plano(_caminho_banco(), plano_id)).encode()
            tipo = "application/json"
        elif self.path.startswith("/plano"):
            q = parse_qs(urlparse(self.path).query)
            try:
                plano_id = int((q.get("id") or ["0"])[0])
            except ValueError:
                plano_id = 0
            p = planejamento.obter_plano(_caminho_banco(), plano_id)
            corpo = json.dumps(p if p else {}).encode()
            tipo = "application/json"
        else:
            self.send_error(404)
            return
        # Uma sessao de ~1000 pontos passa de 1,3 MB em JSON e levava varios
        # segundos no Wi-Fi do Pi; comprimida fica ~10x menor e custa ~0,2 s
        # de CPU. So comprime quando o cliente aceita, e nunca fonte/imagem
        # (woff2 e png ja vem comprimidos).
        comprimir = (len(corpo) > 1024 and not tipo.startswith(("font/", "image/png"))
                     and "gzip" in (self.headers.get("Accept-Encoding") or "").lower())
        if comprimir:
            corpo = gzip.compress(corpo, 5)
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Vary", "Accept-Encoding")
        if comprimir:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)


def criar_servidor(host, porta):
    """Cria o servidor HTTP; um endereço com ':' é IPv6.

    Provedores como a alwaysdata entregam um endereço IPv6 e uma porta para o
    programa escutar. O padrão 0.0.0.0 continua valendo para a rede local.
    """
    classe = ThreadingHTTPServer
    if ":" in host:
        class classe(ThreadingHTTPServer):
            address_family = socket.AF_INET6
    return classe((host, porta), Manipulador)


def main():
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--porta", type=int, default=8771, help="porta do painel web")
    p.add_argument("--host", default="0.0.0.0",
                   help="endereço de escuta; aceita IPv6 (ex.: ::)")
    args = p.parse_args()

    os.makedirs(os.path.join(_raiz(), "data"), exist_ok=True)
    migracao = atualizar_derivados(_pasta_sincronizadas(), _caminho_banco())
    if migracao["processadas"] or migracao["erros"]:
        print("atualização de camadas:", json.dumps(migracao, ensure_ascii=False))
    servidor = criar_servidor(args.host, args.porta)
    print(f"base no ar em http://localhost:{args.porta}")
    if not _token():
        print("acesso: SEM chave (SKYLOG_TOKEN vazio) - use apenas em rede local")
    elif _leitura_publica():
        print("acesso: leitura pública, escrita com chave")
    else:
        print("acesso: leitura e escrita com chave")
    print("recebendo coletas em POST /sync   ·   Ctrl+C para parar")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nencerrando.")


if __name__ == "__main__":
    main()
