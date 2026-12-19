#!/usr/bin/env python3
"""
Painel local da mini estação ultrassônica UWS-SDTH.

Lê o sensor pelo USB-RS485 em segundo plano, grava cada leitura em
data/uws/AAAA-MM-DD.csv e serve uma página com valores ao vivo e gráficos.

    python3 software/bancada/painel_uws.py                # http://localhost:8950
    python3 software/bancada/painel_uws.py --sem-sensor   # só mostra o que já foi gravado

Rotas:
    /                       página (software/bancada/uws.html)
    /api/atual              última leitura + estado da conexão
    /api/historico?horas=N  leituras das últimas N horas (padrão 1)
    /api/dias               dias com CSV gravado
    /api/csv?dia=AAAA-MM-DD baixa o CSV de um dia
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import threading
import time
from dataclasses import asdict, fields
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from uws_sdth import (BAUD_PADRAO, ENDERECO_PADRAO, PORTA_PADRAO,  # noqa: E402
                      UWS_SDTH, ErroModbus, LeituraUWS, decodificar)

RAIZ = Path(__file__).resolve().parents[2]  # raiz do repositório
WEB = Path(__file__).resolve().parent       # uws.html fica ao lado deste arquivo
PASTA_DADOS = RAIZ / "data" / "uws"
CAMPOS = [f.name for f in fields(LeituraUWS)]
MAX_MEMORIA = 24 * 3600  # um dia a 1 Hz

TIPOS = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript",
         ".svg": "image/svg+xml", ".woff2": "font/woff2", ".png": "image/png"}


class Coletor(threading.Thread):
    """Lê o sensor em laço, guarda em memória e no CSV do dia."""

    def __init__(self, porta: str, baud: int, endereco: int, intervalo: float, ativo: bool):
        super().__init__(daemon=True)
        self.porta, self.baud, self.endereco = porta, baud, endereco
        self.intervalo = intervalo
        self.ativo = ativo
        self.trava = threading.Lock()
        self.pontos: list[dict] = []
        self.ultima: dict | None = None
        self.estado = "desligado" if not ativo else "conectando"
        self.erro = ""
        self.falhas_seguidas = 0
        self._carregar_gravados()

    # --- histórico em disco -------------------------------------------------
    def _carregar_gravados(self) -> None:
        """Recarrega ontem e hoje, para o gráfico não começar vazio."""
        for dia in (datetime.now() - timedelta(days=1), datetime.now()):
            self.pontos.extend(ler_csv(PASTA_DADOS / f"{dia:%Y-%m-%d}.csv"))
        self.pontos = self.pontos[-MAX_MEMORIA:]
        if self.pontos:
            self.ultima = self.pontos[-1]

    def _gravar(self, ponto: dict) -> None:
        PASTA_DADOS.mkdir(parents=True, exist_ok=True)
        caminho = PASTA_DADOS / f"{datetime.fromtimestamp(ponto['t']):%Y-%m-%d}.csv"
        novo = not caminho.exists()
        with open(caminho, "a", newline="") as f:
            w = csv.writer(f)
            if novo:
                w.writerow(["hora"] + CAMPOS)
            w.writerow([datetime.fromtimestamp(ponto["t"]).isoformat(timespec="seconds")]
                       + [ponto[c] for c in CAMPOS])

    # --- laço de leitura ----------------------------------------------------
    def run(self) -> None:
        if not self.ativo:
            return
        sensor = None
        while True:
            try:
                if sensor is None:
                    sensor = UWS_SDTH(self.porta, self.baud, self.endereco)
                bruto = sensor.ler_bruto()
                leitura = decodificar(bruto)
                # Logo após ligar, o sensor devolve T e UR zerados por ~2 s.
                if leitura.temperatura_c == 0 and leitura.umidade_rh == 0:
                    time.sleep(self.intervalo)
                    continue
                ponto = {"t": time.time(), **asdict(leitura),
                         "direcao_nome": leitura.direcao_nome}
                with self.trava:
                    self.pontos.append(ponto)
                    if len(self.pontos) > MAX_MEMORIA:
                        del self.pontos[: len(self.pontos) - MAX_MEMORIA]
                    self.ultima = ponto
                    self.estado, self.erro, self.falhas_seguidas = "online", "", 0
                self._gravar(ponto)
            except ErroModbus as e:
                with self.trava:
                    self.falhas_seguidas += 1
                    self.erro = str(e)
                    if self.falhas_seguidas >= 3:
                        self.estado = "sem resposta"
            except Exception as e:  # porta sumiu, permissão etc.
                with self.trava:
                    self.estado, self.erro = "porta indisponível", str(e)
                if sensor is not None:
                    try:
                        sensor.fechar()
                    except Exception:
                        pass
                sensor = None
                time.sleep(3)
            time.sleep(self.intervalo)

    def historico(self, horas: float) -> list[dict]:
        limite = time.time() - horas * 3600
        with self.trava:
            return [p for p in self.pontos if p["t"] >= limite]

    def atual(self) -> dict:
        with self.trava:
            return {"estado": self.estado, "erro": self.erro, "leitura": self.ultima,
                    "porta": self.porta, "baud": self.baud, "endereco": self.endereco,
                    "agora": time.time()}


def ler_csv(caminho: Path) -> list[dict]:
    if not caminho.exists():
        return []
    pontos = []
    with open(caminho, newline="") as f:
        for linha in csv.DictReader(f):
            try:
                p = {"t": datetime.fromisoformat(linha["hora"]).timestamp()}
                for c in CAMPOS:
                    v = linha.get(c, "")
                    p[c] = float(v) if v not in ("", None) else None
                for c in ("vento_beaufort", "direcao_setor", "direcao_graus",
                          "pm25_ugm3", "pm10_ugm3", "luz_lux"):
                    if p.get(c) is not None:
                        p[c] = int(p[c])
                pontos.append(p)
            except (ValueError, KeyError):
                continue
    return pontos


def criar_handler(coletor: Coletor):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def _json(self, dados, status=200):
            corpo = json.dumps(dados, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def _arquivo(self, caminho: Path, tipo: str | None = None, baixar: str | None = None):
            if not caminho.is_file():
                self.send_error(404)
                return
            dados = caminho.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", tipo or TIPOS.get(caminho.suffix, "application/octet-stream"))
            self.send_header("Content-Length", str(len(dados)))
            if baixar:
                self.send_header("Content-Disposition", f'attachment; filename="{baixar}"')
            self.end_headers()
            self.wfile.write(dados)

        def do_GET(self):
            url = urlparse(self.path)
            q = parse_qs(url.query)
            if url.path in ("/", "/index.html"):
                return self._arquivo(WEB / "uws.html")
            if url.path == "/api/atual":
                return self._json(coletor.atual())
            if url.path == "/api/historico":
                try:
                    horas = min(max(float(q.get("horas", ["1"])[0]), 0.01), 24)
                except ValueError:
                    horas = 1
                return self._json(coletor.historico(horas))
            if url.path == "/api/dias":
                dias = sorted((p.stem for p in PASTA_DADOS.glob("*.csv")), reverse=True)
                return self._json(dias)
            if url.path == "/api/csv":
                dia = q.get("dia", [""])[0]
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", dia):
                    return self.send_error(400)
                return self._arquivo(PASTA_DADOS / f"{dia}.csv", "text/csv; charset=utf-8",
                                     f"uws-{dia}.csv")
            if url.path.startswith("/assets/"):
                alvo = (WEB / url.path.lstrip("/")).resolve()
                if WEB.resolve() in alvo.parents:
                    return self._arquivo(alvo)
            self.send_error(404)

    return Handler


def main() -> int:
    ap = argparse.ArgumentParser(description="Painel local da estação UWS-SDTH")
    ap.add_argument("--porta-http", type=int, default=8950)
    ap.add_argument("--porta", default=PORTA_PADRAO, help="porta serial")
    ap.add_argument("--baud", type=int, default=BAUD_PADRAO)
    ap.add_argument("--endereco", type=int, default=ENDERECO_PADRAO)
    ap.add_argument("--intervalo", type=float, default=1.0, help="segundos entre leituras")
    ap.add_argument("--sem-sensor", action="store_true", help="só mostra dados já gravados")
    a = ap.parse_args()

    coletor = Coletor(a.porta, a.baud, a.endereco, max(a.intervalo, 0.2), not a.sem_sensor)
    coletor.start()
    srv = ThreadingHTTPServer(("0.0.0.0", a.porta_http), criar_handler(coletor))
    print(f"Painel em http://localhost:{a.porta_http}  (dados em {PASTA_DADOS})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
