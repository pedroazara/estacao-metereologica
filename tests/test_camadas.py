"""Regressões de seleção, correlação temporal, migração e APIs multicamadas."""

import hashlib
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import planejamento
import servidor_telemetria as servidor
from processar_sessao import abrir_banco, atualizar_derivados, processar_sessao


@contextmanager
def conexao(caminho):
    con = sqlite3.connect(caminho)
    try:
        with con:
            yield con
    finally:
        con.close()


class CamadasTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = self.root / "estacao.db"
        self.pasta = self.root / "sincronizadas/esp32-01"
        self.pasta.mkdir(parents=True)
        self.arquivo = self.pasta / "esp32-01-20261014-120000.jsonl"
        self.inicio = datetime(2026, 10, 14, 12, tzinfo=timezone(timedelta(hours=-3)))

    def tearDown(self):
        self.tmp.cleanup()

    def evento(self, src, m, s=0):
        return {"src": src, "ts_app": (self.inicio + timedelta(seconds=s)).isoformat(), "m": m}

    def gravar(self, eventos):
        self.arquivo.write_text("\n".join(json.dumps(e) for e in eventos) + "\n")
        processar_sessao(self.arquivo, self.db)
        with patch.object(servidor, "_caminho_banco", return_value=str(self.db)):
            return servidor._trajeto_sessao(self.arquivo.name)

    def gps(self, s, **valores):
        return self.evento("gps", dict(lat=-22, lon=-43, **valores), s)

    def test_selecao_limita_fontes_e_preserva_sem_leituras(self):
        resultado = self.gravar([
            self.evento("selecao", {"sensores": ["gpsCelular", "ambienteRs485", "temperaturaKy028"]}),
            self.evento("amb", {"temp": 22.5, "umid": 60, "lux": 400, "aht21_temp": 31}),
            self.gps(1),
        ])
        valores = resultado["pontos"][0]["valores"]
        self.assertEqual(valores, {"rs485_temp": 22.5, "rs485_umid": 60})
        catalogo = {c["id"]: c for c in resultado["camadas"]}
        self.assertEqual(catalogo["ky028_temp"]["n"], 0)
        self.assertIsNone(catalogo["ky028_temp"]["min"])
        self.assertNotIn("gy302_lux", catalogo)
        self.assertTrue(resultado["selecao_registrada"])

    def test_fontes_de_temperatura_nao_se_misturam(self):
        resultado = self.gravar([
            self.evento("amb", {"temp": 22, "umid": 40, "aht21_temp": 31, "aht21_umid": 70,
                                "ens160_eco2": 510, "ens160_tvoc": 12, "ens160_aqi": 2, "t28": 25}),
            self.gps(1),
        ])
        valores = resultado["pontos"][0]["valores"]
        self.assertEqual(valores["rs485_temp"], 22)
        self.assertEqual(valores["aht21_temp"], 31)
        self.assertEqual(valores["ky028_temp"], 25)
        self.assertEqual(valores["ens160_eco2"], 510)
        self.assertEqual(resultado["pontos"][0]["temp"], 22)

    def test_ens160_aquecimento_invalida_amostra_anterior_e_preserva_compensacao(self):
        resultado = self.gravar([
            self.evento("selecao", {"sensores": ["gpsCelular", "qualidadeArEns160", "ambienteAht21"]}),
            self.evento("amb", {"ens160_eco2": 500, "ens160_tvoc": 0, "ens160_aqi": 1,
                                "ens160_estado": "normal", "ens160_valido": True,
                                "ens160_compensado": True, "aht21_temp": 25, "aht21_umid": 50}),
            self.gps(0),
            self.evento("amb", {"ens160_eco2": 600, "ens160_tvoc": 4, "ens160_aqi": 2,
                                "ens160_estado": "aquecimento", "ens160_valido": False}, 1),
            self.gps(2),
        ])
        primeiro, segundo = resultado["pontos"]
        self.assertEqual(primeiro["valores"]["ens160_tvoc"], 0)
        self.assertTrue(primeiro["metadados"]["ens160_eco2"]["ens160_compensado"])
        self.assertEqual(segundo["valores"], {"aht21_temp": 25, "aht21_umid": 50})
        catalogo = {c["id"]: c for c in resultado["camadas"]}
        self.assertEqual(catalogo["ens160_eco2"]["n_amostras"], 1)

    def test_ens160_estado_sem_valores_limpa_cache_e_faixas_invalidas_sao_rejeitadas(self):
        resultado = self.gravar([
            self.evento("amb", {"ens160_eco2": 500, "ens160_tvoc": 0, "ens160_aqi": 1}),
            self.gps(0),
            self.evento("amb", {"ens160_estado": "erro", "ens160_valido": False}, 1),
            self.gps(2),
            self.evento("amb", {"ens160_eco2": 399, "ens160_tvoc": 65001,
                                "ens160_aqi": 2.5, "ens160_estado": "normal"}, 3),
            self.gps(4),
        ])
        self.assertEqual(resultado["pontos"][1]["valores"], {})
        self.assertEqual(resultado["pontos"][2]["valores"], {})

    def test_ordem_temporal_sem_futuro_e_sem_retenção_infinita(self):
        resultado = self.gravar([
            self.gps(1), self.evento("amb", {"temp": 20}, 0),
            self.evento("amb", {"temp": 99}, 10), self.gps(7), self.gps(11),
        ])
        pontos = resultado["pontos"]
        self.assertEqual([p["temp"] for p in pontos], [20, None, 99])
        self.assertEqual(pontos[0]["metadados"]["rs485_temp"]["idade_s"], 1)
        self.assertEqual(pontos[0]["metadados"]["rs485_temp"]["ts"], self.inicio.timestamp())

    def test_zero_valido_sentinel_nan_e_nulo_nao_viram_zero(self):
        resultado = self.gravar([
            self.evento("amb", {"temp": 0, "lux": 0}), self.gps(0),
            self.evento("amb", {"temp": None, "lux": -1, "umid": float("nan"), "t28": True}, 1),
            self.gps(2),
        ])
        self.assertEqual(resultado["pontos"][0]["lux"], 0)
        self.assertEqual(resultado["pontos"][0]["temp"], 0)
        self.assertEqual(resultado["pontos"][1]["valores"], {})
        json.dumps(resultado, allow_nan=False)

    def test_gps_invalido_rejeitado_e_campos_ausentes_nao_herdados(self):
        resultado = self.gravar([
            self.evento("gps", {"lat": 91, "lon": 0}),
            self.evento("gps", {"lat": float("nan"), "lon": 0}),
            self.gps(1, vel=0, precisao=0, rumo=0), self.gps(1),
        ])
        self.assertEqual(len(resultado["pontos"]), 2)
        self.assertEqual(resultado["pontos"][0]["valores"]["gps_vel"], 0)
        self.assertIsNone(resultado["pontos"][1]["vel"])
        self.assertEqual(resultado["pontos"][1]["valores"], {})

    def test_som_separa_dbfs_spl_e_preserva_metadados(self):
        resultado = self.gravar([
            self.evento("som_celular", {"nivel_dbfs": -30, "nivel_db_spl_estimado": 80, "calibrado": False}),
            self.gps(0),
            self.evento("som_celular", {"nivel_dbfs": -20, "nivel_db_spl_estimado": 90, "calibrado": True,
                                        "ajuste_db": 110, "saturado": True, "microfone": "teste", "janela_ms": 100}, 1),
            self.gps(1),
            self.evento("som_celular", {"nivel_dbfs": -100, "nivel_db_spl_estimado": 10, "sem_sinal": True}, 2),
            self.gps(2),
        ])
        a, b, c = resultado["pontos"]
        self.assertNotIn("celular_db_spl", a["valores"])
        self.assertEqual(b["valores"]["celular_db_spl"], 90)
        self.assertTrue(b["metadados"]["celular_db_spl"]["saturado"])
        self.assertEqual(b["metadados"]["celular_db_spl"]["ajuste_db"], 110)
        self.assertEqual(c["valores"], {})
        self.assertIsNone(b["db"])

    def test_sem_gps_preserva_selecao_amostras_e_catalogo(self):
        resultado = self.gravar([
            self.evento("selecao", {"sensores": ["ambienteRs485"]}),
            self.evento("amb", {"temp": 20, "umid": 70}, 1),
            self.evento("amb", {"temp": 22, "umid": 80}, 2),
            self.gps(2),  # mesmo dado indevido não supera a seleção
        ])
        self.assertEqual(resultado["pontos"], [])
        temp = next(c for c in resultado["camadas"] if c["id"] == "rs485_temp")
        self.assertEqual(temp["n"], 0)
        self.assertEqual(temp["n_amostras"], 2)
        self.assertEqual(temp["estatisticas_amostras"]["media"], 21)

    def test_idempotencia_dev_com_hifen_e_bruto_imutavel(self):
        self.gravar([self.evento("amb", {"temp": 20}), self.gps(1, vel=4)])
        hash_antes = hashlib.sha256(self.arquivo.read_bytes()).hexdigest()
        with conexao(self.db) as con:
            con.execute("UPDATE sessoes SET processada_em='data-preservada'")
        processar_sessao(self.arquivo, self.db)
        processar_sessao(self.arquivo, self.db)
        with conexao(self.db) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM derivado").fetchone()[0], 1)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM amostras").fetchone()[0], 2)
            self.assertEqual(con.execute("SELECT dev,processada_em FROM sessoes").fetchone(), ("esp32-01", "data-preservada"))
        self.assertEqual(hash_antes, hashlib.sha256(self.arquivo.read_bytes()).hexdigest())

    def test_bruto_corrompido_ou_vazio_preserva_derivado(self):
        self.gravar([self.evento("amb", {"temp": 20}), self.gps(1)])
        for bruto in ("corrompido", ""):
            self.arquivo.write_text(bruto)
            with self.assertRaises(ValueError):
                processar_sessao(self.arquivo, self.db)
            with conexao(self.db) as con:
                self.assertEqual(con.execute("SELECT temp FROM derivado").fetchone()[0], 20)

    def test_migracao_banco_antigo_sem_bruto_preserva_planos(self):
        with conexao(self.db) as con:
            con.executescript("""
                CREATE TABLE sessoes (sessao TEXT PRIMARY KEY,dev TEXT,processada_em TEXT,n_derivado INTEGER);
                INSERT INTO sessoes VALUES ('antiga.jsonl','esp32-01','ontem',1);
                CREATE TABLE derivado (dev TEXT,sessao TEXT,ts REAL,lat REAL,lon REAL,temp REAL,umid REAL);
                INSERT INTO derivado VALUES ('esp32-01','antiga.jsonl',1,-22,-43,24,60);
            """)
        plano = planejamento.criar_plano(self.db, "Área", "esp32-01", [{"raio_m": 20, "pontos": [[-22, -43]]}])
        resultado = atualizar_derivados(self.pasta, self.db)
        self.assertEqual(resultado["processadas"], 0)
        with patch.object(servidor, "_caminho_banco", return_value=str(self.db)):
            antiga = servidor._trajeto_sessao("antiga.jsonl")
        self.assertEqual(antiga["pontos"][0]["valores"]["rs485_temp"], 24)
        self.assertEqual(planejamento.obter_plano(self.db, plano)["nome"], "Área")

    def test_reprocessamento_versionado_backup_e_sem_duplicata(self):
        self.gravar([self.evento("amb", {"temp": 21}), self.gps(1)])
        with conexao(self.db) as con:
            con.execute("UPDATE sessoes SET versao_processador=0,processada_em='original'")
        resultado = atualizar_derivados(self.pasta.parent, self.db)
        self.assertEqual(resultado["processadas"], 1)
        self.assertTrue(Path(resultado["backup"]).exists())
        segundo = atualizar_derivados(self.pasta.parent, self.db)
        self.assertEqual(segundo, {"processadas": 0, "erros": [], "backup": None})
        with conexao(self.db) as con:
            self.assertEqual(con.execute("SELECT processada_em FROM sessoes").fetchone()[0], "original")

    def test_area_tem_mesmas_camadas_e_cobertura_preservada(self):
        self.gravar([
            self.evento("selecao", {"sensores": ["gpsCelular", "ambienteRs485", "luminosidadeGy302"]}),
            self.evento("amb", {"temp": 21, "lux": 120}), self.gps(1),
            self.evento("gps", {"lat": -23, "lon": -44}, 2),
        ])
        plano = planejamento.criar_plano(self.db, "Área", "esp32-01", [{"raio_m": 20, "pontos": [[-22, -43]]}])
        planejamento.ativar_plano(self.db, plano)
        pontos = planejamento.pontos_do_plano(self.db, plano)
        self.assertEqual(len(pontos), 1)
        self.assertEqual(pontos[0]["valores"]["gy302_lux"], 120)
        camadas = {c["id"]: c for c in planejamento.camadas_do_plano(self.db, plano)}
        self.assertEqual(camadas["gy302_lux"]["n"], 1)
        self.assertEqual(camadas["rs485_umid"]["n"], 0)
        cobertura = planejamento.cobertura_sessao(self.db, "esp32-01", self.arquivo.name)
        self.assertEqual([p["dentro"] for p in cobertura["pontos"]], [True, False])
        self.assertEqual(cobertura["pontos"][0]["valores"]["gy302_lux"], 120)

    def test_header_truncado_nao_muda_device_e_plano_legado_e_preservado(self):
        plano = planejamento.criar_plano(self.db, "Área antiga", "esp32", [{"raio_m": 20, "pontos": [[-22, -43]]}])
        self.arquivo.write_text(json.dumps(self.gps(0)) + "\n")
        processar_sessao(self.arquivo, self.db, dev="esp32")
        with conexao(self.db) as con:
            self.assertEqual(con.execute("SELECT dev FROM sessoes").fetchone()[0], "esp32-01")
        self.assertEqual(planejamento.obter_plano(self.db, plano)["dev"], "esp32-01")
        self.assertEqual(len(planejamento.pontos_do_plano(self.db, plano)), 1)
        atualizar_derivados(self.pasta.parent, self.db)
        self.assertEqual(planejamento.obter_plano(self.db, plano)["dev"], "esp32-01")

    def test_plano_truncado_ambiguo_nao_e_atribuido_a_estacao_errada(self):
        self.gravar([self.gps(0)])
        segundo = self.pasta / "esp32-02-20261014-120000.jsonl"
        segundo.write_text(self.arquivo.read_text())
        processar_sessao(segundo, self.db, dev="esp32")
        plano = planejamento.criar_plano(self.db, "Área antiga", "esp32", [{"raio_m": 20, "pontos": [[-22, -43]]}])
        atualizar_derivados(self.pasta.parent, self.db)
        self.assertEqual(planejamento.obter_plano(self.db, plano)["dev"], "esp32")

    def test_uniao_de_devices_preserva_um_unico_plano_ativo(self):
        tracos = [{"raio_m": 20, "pontos": [[-22, -43]]}]
        antigo = planejamento.criar_plano(self.db, "Antigo", "esp32", tracos)
        atual = planejamento.criar_plano(self.db, "Atual", "esp32-01", tracos)
        planejamento.ativar_plano(self.db, antigo)
        planejamento.ativar_plano(self.db, atual)
        self.gravar([self.gps(0)])
        self.assertFalse(planejamento.obter_plano(self.db, antigo)["ativo"])
        self.assertEqual(planejamento.plano_ativo(self.db, "esp32-01")["id"], atual)

    def test_backup_conserva_schema_anterior_antes_da_migracao(self):
        with conexao(self.db) as con:
            con.executescript("""
                CREATE TABLE sessoes (sessao TEXT PRIMARY KEY,dev TEXT,processada_em TEXT,n_derivado INTEGER);
                INSERT INTO sessoes VALUES ('antiga.jsonl','esp32-01','ontem',0);
                CREATE TABLE derivado (dev TEXT,sessao TEXT,ts REAL,lat REAL,lon REAL,temp REAL,umid REAL);
            """)
        resultado = atualizar_derivados(self.pasta, self.db)
        self.assertIsNotNone(resultado["backup"])
        with conexao(resultado["backup"]) as copia:
            self.assertEqual(len(copia.execute("PRAGMA table_info(sessoes)").fetchall()), 4)
            self.assertEqual(copia.execute("SELECT processada_em FROM sessoes").fetchone()[0], "ontem")
        self.assertIsNone(atualizar_derivados(self.pasta, self.db)["backup"])

    def test_media_de_numeros_finitos_extremos_continua_json_valido(self):
        resultado = self.gravar([
            self.evento("som_celular", {"nivel_db_spl_estimado": 1e308, "calibrado": True}),
            self.gps(0),
            self.evento("som_celular", {"nivel_db_spl_estimado": 1e308, "calibrado": True}, 1),
            self.gps(1),
        ])
        json.dumps(resultado, allow_nan=False)
        som = next(c for c in resultado["camadas"] if c["id"] == "celular_db_spl")
        self.assertEqual(som["estatisticas_amostras"]["media"], 1e308)

    def test_lista_ordena_por_data_independente_do_prefixo(self):
        self.gravar([self.gps(0)])
        with conexao(self.db) as con:
            con.execute("INSERT INTO sessoes(sessao,dev,processada_em,n_derivado) VALUES (?,?,?,?)",
                        ("zzz-antiga.jsonl", "teste", "2026-08-01T12:00:00", 0))
            con.execute("INSERT INTO sessoes(sessao,dev,processada_em,n_derivado) VALUES (?,?,?,?)",
                        ("aaa-nova-sem-bruto.jsonl", "teste", "2026-10-15T12:00:00", 0))
        with patch.object(servidor, "_caminho_banco", return_value=str(self.db)):
            sessoes = servidor._listar_sessoes()["sessoes"]
        self.assertEqual([s["sessao"] for s in sessoes],
                         ["aaa-nova-sem-bruto.jsonl", self.arquivo.name, "zzz-antiga.jsonl"])

    def test_revisao_muda_com_novos_valores_mesmo_numero_de_pontos(self):
        self.gravar([self.evento("amb", {"temp": 20}), self.gps(1)])
        with patch.object(servidor, "_caminho_banco", return_value=str(self.db)):
            antes = servidor._listar_sessoes()["sessoes"][0]
        self.gravar([self.evento("amb", {"temp": 22}), self.gps(1)])
        with patch.object(servidor, "_caminho_banco", return_value=str(self.db)):
            depois = servidor._listar_sessoes()["sessoes"][0]
        self.assertEqual(antes["n_derivado"], depois["n_derivado"])
        self.assertNotEqual(antes["revisao"], depois["revisao"])
        self.assertEqual(len(depois["revisao"]), 64)
        self.assertNotIn("bruto", depois)

    def test_endpoints_http_sessao_plano_e_catalogo(self):
        self.gravar([self.evento("amb", {"temp": 21, "lux": 0}), self.gps(1)])
        plano = planejamento.criar_plano(self.db, "Área", "esp32-01", [{"raio_m": 20, "pontos": [[-22, -43]]}])
        http = HTTPServer(("127.0.0.1", 0), servidor.Manipulador)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.object(servidor, "_caminho_banco", return_value=str(self.db)):
                base = f"http://127.0.0.1:{http.server_port}"
                with urlopen(base + "/sessao?nome=" + self.arquivo.name) as resposta:
                    sessao = json.load(resposta)
                with urlopen(base + f"/plano/pontos?id={plano}") as resposta:
                    pontos = json.load(resposta)
                with urlopen(base + f"/plano/camadas?id={plano}") as resposta:
                    camadas = json.load(resposta)
            self.assertEqual(sessao["pontos"][0]["valores"], pontos[0]["valores"])
            self.assertEqual([c["id"] for c in sessao["camadas"]], [c["id"] for c in camadas])
        finally:
            http.shutdown()
            http.server_close()
            thread.join()

    def test_fixture_com_todos_os_sensores(self):
        fixture = Path(__file__).parent / "fixtures/multicamadas.jsonl"
        self.arquivo.write_bytes(fixture.read_bytes())
        processar_sessao(self.arquivo, self.db)
        with patch.object(servidor, "_caminho_banco", return_value=str(self.db)):
            resultado = servidor._trajeto_sessao(self.arquivo.name)
        self.assertEqual(len(resultado["pontos"]), 25)
        self.assertEqual(len(resultado["sensores_selecionados"]), 7)
        self.assertIn("celular_db_spl", {c["id"] for c in resultado["camadas"]})
        json.dumps(resultado, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
