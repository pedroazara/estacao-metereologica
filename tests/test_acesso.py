"""Chave de acesso da base hospedada: SKYLOG_TOKEN e SKYLOG_LEITURA_PUBLICA."""
import base64
import http.client
import os
import socket
import sys
import tempfile
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import servidor_telemetria as servidor

CHAVE = "chave-de-teste-123"


def basic(usuario, senha):
    return "Basic " + base64.b64encode(f"{usuario}:{senha}".encode()).decode()


class AcessoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        web = Path(self.tmp.name) / "web"
        web.mkdir()
        (web / "index.html").write_text("<!doctype html><title>Skylog</title>")
        self.patch = patch.object(servidor, "PASTA_PAINEL", str(web))
        self.patch.start()
        self.http = HTTPServer(("127.0.0.1", 0), servidor.Manipulador)
        self.thread = threading.Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.http.shutdown()
        self.http.server_close()
        self.thread.join()
        self.patch.stop()
        self.tmp.cleanup()

    def pedir(self, metodo, caminho, corpo=None, autorizacao=None):
        con = http.client.HTTPConnection("127.0.0.1", self.http.server_port, timeout=10)
        cabecalhos = {"Authorization": autorizacao} if autorizacao else {}
        try:
            con.request(metodo, caminho, body=corpo, headers=cabecalhos)
            resposta = con.getresponse()
            resposta.read()
            return resposta.status, resposta.getheader("WWW-Authenticate")
        finally:
            con.close()

    def ambiente(self, **variaveis):
        limpo = {k: v for k, v in os.environ.items() if not k.startswith("SKYLOG_")}
        return patch.dict(os.environ, {**limpo, **variaveis}, clear=True)

    def test_sem_chave_configurada_a_base_fica_aberta(self):
        with self.ambiente():
            self.assertEqual(self.pedir("GET", "/")[0], 200)
            # 400 = passou pelo acesso e parou na validação do corpo.
            self.assertEqual(self.pedir("POST", "/plano/ativar", b"{}")[0], 400)

    def test_com_chave_leitura_e_escrita_exigem_autorizacao(self):
        with self.ambiente(SKYLOG_TOKEN=CHAVE):
            status, desafio = self.pedir("GET", "/")
            self.assertEqual(status, 401)
            self.assertIn("Basic", desafio)
            self.assertEqual(self.pedir("GET", "/sessoes")[0], 401)
            self.assertEqual(self.pedir("POST", "/plano/apagar", b'{"id": 1}')[0], 401)
            self.assertEqual(self.pedir("POST", "/sync", b"{}")[0], 401)

    def test_bearer_do_aplicativo(self):
        with self.ambiente(SKYLOG_TOKEN=CHAVE):
            self.assertEqual(self.pedir("GET", "/", autorizacao="Bearer " + CHAVE)[0], 200)
            self.assertEqual(
                self.pedir("POST", "/plano/ativar", b"{}", "Bearer " + CHAVE)[0], 400)
            self.assertEqual(self.pedir("GET", "/", autorizacao="Bearer errada")[0], 401)
            self.assertEqual(self.pedir("GET", "/", autorizacao="Bearer ")[0], 401)

    def test_basic_do_navegador_usa_so_a_senha(self):
        with self.ambiente(SKYLOG_TOKEN=CHAVE):
            self.assertEqual(self.pedir("GET", "/", autorizacao=basic("qualquer", CHAVE))[0], 200)
            self.assertEqual(self.pedir("GET", "/", autorizacao=basic("", CHAVE))[0], 200)
            self.assertEqual(self.pedir("GET", "/", autorizacao=basic(CHAVE, "errada"))[0], 401)
            self.assertEqual(self.pedir("GET", "/", autorizacao="Basic %%%")[0], 401)

    def test_leitura_publica_mantem_a_escrita_protegida(self):
        with self.ambiente(SKYLOG_TOKEN=CHAVE, SKYLOG_LEITURA_PUBLICA="1"):
            self.assertEqual(self.pedir("GET", "/")[0], 200)
            self.assertEqual(self.pedir("POST", "/plano/apagar", b'{"id": 1}')[0], 401)
            self.assertEqual(
                self.pedir("POST", "/plano/ativar", b"{}", "Bearer " + CHAVE)[0], 400)

    def test_leitura_publica_sem_chave_nao_protege_nem_quebra(self):
        with self.ambiente(SKYLOG_LEITURA_PUBLICA="1"):
            self.assertEqual(self.pedir("GET", "/")[0], 200)

    def test_envio_grande_sem_chave_recebe_401_e_nao_conexao_cortada(self):
        with self.ambiente(SKYLOG_TOKEN=CHAVE):
            self.assertEqual(self.pedir("POST", "/sync", b"x" * 300_000)[0], 401)


class EscutaTest(unittest.TestCase):
    def test_endereco_ipv6(self):
        if not socket.has_ipv6:
            self.skipTest("sem IPv6")
        try:
            base = servidor.criar_servidor("::1", 0)
        except OSError:
            self.skipTest("IPv6 indisponível nesta máquina")
        thread = threading.Thread(target=base.serve_forever, daemon=True)
        thread.start()
        try:
            con = http.client.HTTPConnection("::1", base.server_port, timeout=10)
            con.request("GET", "/caminho-inexistente")
            self.assertEqual(con.getresponse().status, 404)
            con.close()
        finally:
            base.shutdown()
            base.server_close()
            thread.join()

    def test_endereco_ipv4_padrao(self):
        http = servidor.criar_servidor("127.0.0.1", 0)
        try:
            self.assertEqual(http.address_family, socket.AF_INET)
        finally:
            http.server_close()


if __name__ == "__main__":
    unittest.main()
