"""Static assets served locally with a narrow extension/root whitelist."""
import http.client
import sys
import tempfile
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import servidor_telemetria as servidor


class AssetsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.web = self.base / "web"
        self.assets = self.web / "assets"
        self.assets.mkdir(parents=True)
        (self.web / "index.html").write_text("<!doctype html><title>Skylog</title>")
        (self.web / "painel.js").write_text("'use strict';")
        (self.web / "painel.css").write_text("body{color:blue}")
        for nome, conteudo in (("logo.svg", b"<svg></svg>"), ("mono.woff2", b"wOF2"),
                               ("map.png", b"\x89PNG\r\n\x1a\n"), ("vendor.js", b"// local"),
                               ("vendor.css", b".map{color:blue}"), ("nao-publicar.json", b'{"private":1}')):
            (self.assets / nome).write_bytes(conteudo)
        (self.base / "secret.js").write_text("not public")
        (self.assets / "link.js").symlink_to(self.base / "secret.js")
        self.patch = patch.object(servidor, "PASTA_PAINEL", str(self.web))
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

    def get(self, path):
        con = http.client.HTTPConnection("127.0.0.1", self.http.server_port)
        try:
            con.request("GET", path)
            resposta = con.getresponse()
            return resposta.status, resposta.getheader("Content-Type"), resposta.read()
        finally:
            con.close()

    def test_fontes_logo_e_recursos_de_mapa_locais(self):
        for arquivo, tipo in (("logo.svg", "image/svg+xml"), ("mono.woff2", "font/woff2"),
                              ("map.png", "image/png"), ("vendor.js", "text/javascript; charset=utf-8"),
                              ("vendor.css", "text/css; charset=utf-8")):
            with self.subTest(arquivo=arquivo):
                status, content_type, corpo = self.get("/assets/" + arquivo + "?v=1")
                self.assertEqual(status, 200)
                self.assertEqual(content_type, tipo)
                self.assertEqual(corpo, (self.assets / arquivo).read_bytes())
        self.assertEqual(self.get("/")[0], 200)
        self.assertEqual(self.get("/painel.js")[0], 200)
        self.assertEqual(self.get("/painel.css")[0], 200)

    def test_traversal_encoded_symlink_extensao_e_ausente_retornam_404(self):
        for caminho in ("/assets/../../secret.js", "/assets/%2e%2e/%2e%2e/secret.js",
                        "/assets/link.js", "/assets/nao-publicar.json", "/assets/missing.svg",
                        "/assets/..%5c..%5csecret.js", "/assets/%00.svg", "/assets/../painel.js"):
            with self.subTest(caminho=caminho):
                self.assertEqual(self.get(caminho)[0], 404)

    def test_leaflet_vendorizado_e_licenca_presentes(self):
        vendor = Path(__file__).resolve().parents[1] / "src/web/assets/leaflet"
        self.assertIn("1.9.4", (vendor / "leaflet.js").read_text()[:400])
        self.assertIn("Copyright", (vendor / "LICENSE").read_text())
        self.assertTrue((vendor / "images/marker-icon.png").read_bytes().startswith(b"\x89PNG"))
        with patch.object(servidor, "PASTA_PAINEL", str(vendor.parent.parent)):
            status, tipo, corpo = self.get("/assets/leaflet/leaflet.js")
        self.assertEqual(status, 200)
        self.assertEqual(corpo, (vendor / "leaflet.js").read_bytes())
        self.assertEqual(tipo, "text/javascript; charset=utf-8")


if __name__ == "__main__":
    unittest.main()
