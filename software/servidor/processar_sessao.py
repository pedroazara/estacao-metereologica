#!/usr/bin/env python3
"""Deriva camadas geográficas do JSONL imutável e migra bases antigas.

    python3 software/servidor/processar_sessao.py arquivo.jsonl --banco data/estacao.db
    python3 software/servidor/processar_sessao.py --reprocessar-pendentes data/sincronizadas

Cada fix conserva apenas leituras anteriores/recentes (até 5 s), por fonte.
Amostras sem GPS também são preservadas, com seleção e estatísticas próprias.
"""

import argparse
import hashlib
import json
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from camadas import CATALOGO, LEGADO, ids_dos_sensores, numero, valor_valido

VERSAO_PROCESSADOR = 2
IDADE_MAXIMA_S = 5.0
FUSO_SEM_OFFSET = "America/Sao_Paulo"


def _epoch(iso):
    """ts_app é chegada no celular; arquivos antigos não registram offset."""
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=ZoneInfo(FUSO_SEM_OFFSET))
        return dt.timestamp()
    except (ValueError, TypeError, AttributeError, OverflowError):
        return None


COLUNAS_DERIVADO = [
    ("dev", "TEXT"), ("sessao", "TEXT"), ("ts", "REAL"),
    ("lat", "REAL"), ("lon", "REAL"), ("kf_lat", "REAL"), ("kf_lon", "REAL"),
    ("kf_vel", "REAL"), ("kf_sigma", "REAL"), ("kf_parado", "INTEGER"),
    ("sat", "INTEGER"), ("hdop", "REAL"), ("temp", "REAL"), ("umid", "REAL"),
    ("ruido_db", "REAL"), ("temp_aux28", "REAL"), ("temp_aux13", "REAL"),
    ("luminosidade", "REAL"), ("valores", "TEXT"), ("metadados", "TEXT"),
]
COLUNAS_SESSOES = [
    ("metadados", "TEXT"), ("versao_processador", "INTEGER"),
    ("bruto_sha256", "TEXT"), ("bruto_tamanho", "INTEGER"),
]
ESQUEMA_SESSOES = """
CREATE TABLE IF NOT EXISTS sessoes (
    sessao TEXT PRIMARY KEY, dev TEXT, processada_em TEXT, n_derivado INTEGER
);
CREATE TABLE IF NOT EXISTS amostras (
    sessao TEXT, dev TEXT, ts REAL, camada TEXT, valor REAL, metadados TEXT
);
CREATE INDEX IF NOT EXISTS ix_amostras_sessao ON amostras(sessao);
"""


def _garantir_chave_sessoes(con):
    """Bancos antigos têm `sessoes` sem PRIMARY KEY, e o upsert do processador
    falha com "ON CONFLICT clause does not match". Recria a tabela com a chave,
    mantendo a linha mais recente de cada sessão."""
    info = con.execute("PRAGMA table_info(sessoes)").fetchall()
    if not info or any(c[1] == "sessao" and c[5] for c in info):
        return
    novas = ["sessao", "dev", "processada_em", "n_derivado"] + [n for n, _ in COLUNAS_SESSOES]
    colunas = ", ".join(c[1] for c in info if c[1] in novas)
    with con:
        con.execute("ALTER TABLE sessoes RENAME TO sessoes_sem_chave")
        con.execute("CREATE TABLE sessoes (sessao TEXT PRIMARY KEY, dev TEXT, "
                    "processada_em TEXT, n_derivado INTEGER, %s)" % ", ".join(
                        f"{n} {t}" for n, t in COLUNAS_SESSOES))
        con.execute(f"INSERT OR REPLACE INTO sessoes ({colunas}) SELECT {colunas} "
                    "FROM sessoes_sem_chave WHERE sessao IS NOT NULL ORDER BY rowid")
        con.execute("DROP TABLE sessoes_sem_chave")


def abrir_banco(caminho):
    con = sqlite3.connect(caminho)
    _garantir_chave_sessoes(con)
    con.executescript(ESQUEMA_SESSOES)
    con.execute("CREATE TABLE IF NOT EXISTS derivado (%s)" % ", ".join(
        f"{nome} {tipo}" for nome, tipo in COLUNAS_DERIVADO))
    for tabela, colunas in (("derivado", COLUNAS_DERIVADO), ("sessoes", COLUNAS_SESSOES)):
        existentes = {l[1] for l in con.execute(f"PRAGMA table_info({tabela})")}
        for nome, tipo in colunas:
            if nome not in existentes:
                con.execute(f"ALTER TABLE {tabela} ADD COLUMN {nome} {tipo}")
    con.executescript(
        "CREATE INDEX IF NOT EXISTS ix_derivado_dev_ts ON derivado(dev, ts);"
        "CREATE INDEX IF NOT EXISTS ix_derivado_sessao ON derivado(sessao);")
    con.commit()
    return con


def _device(caminho, alternativa=None):
    nome = os.path.basename(caminho)
    # O dev contém hífens. split('-')[0] transformava esp32-01 em esp32.
    match = re.match(r"^(.*)-\d{8}-\d{6}(?:[^/]*)\.jsonl$", nome)
    return match.group(1) if match else alternativa or Path(caminho).parent.name


def normalizar_dispositivos(con):
    """Recupera dev completo e migra plano truncado apenas com destino único.

    O app legado envia X-Dev=esp32 para arquivos esp32-01-AAAAMMDD-....
    O nome da sessão mantém a identidade; o header truncado não a substitui.
    """
    for sessao, dev in con.execute("SELECT sessao,dev FROM sessoes").fetchall():
        completo = _device(sessao, dev)
        if completo != dev:
            for tabela in ("sessoes", "derivado", "amostras"):
                con.execute(f"UPDATE {tabela} SET dev = ? WHERE sessao = ?", (completo, sessao))
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='planos'").fetchone():
        return
    devices = {r[0] for r in con.execute("SELECT DISTINCT dev FROM sessoes")}
    for (antigo,) in con.execute("SELECT DISTINCT dev FROM planos").fetchall():
        if antigo in devices:
            continue
        destinos = [d for d in devices if d and d.split("-")[0] == antigo]
        if len(destinos) == 1:
            destino = destinos[0]
            # Ao unir identidades, o plano já ativo na estação completa tem
            # prioridade; nunca passam a existir dois planos ativos do dev.
            if con.execute("SELECT 1 FROM planos WHERE dev = ? AND ativo = 1", (destino,)).fetchone():
                con.execute("UPDATE planos SET ativo = 0 WHERE dev = ?", (antigo,))
            con.execute("UPDATE planos SET dev = ? WHERE dev = ?", (destino, antigo))


def _json(valor):
    return json.dumps(valor, ensure_ascii=False, allow_nan=False)


def processar_sessao(caminho_jsonl, caminho_db, dev=None):
    """Substituição atômica do derivado, sem alterar bruto ou data da sessão."""
    sessao = os.path.basename(caminho_jsonl)
    dev = _device(caminho_jsonl, dev)
    bruto = Path(caminho_jsonl).read_bytes()
    eventos, selecao, invalidos = [], None, 0
    for indice, linha in enumerate(bruto.decode("utf-8").splitlines()):
        if not linha.strip():
            continue
        try:
            env = json.loads(linha)
        except (ValueError, TypeError):
            invalidos += 1
            continue
        if not isinstance(env, dict) or not isinstance(env.get("m"), dict):
            invalidos += 1
            continue
        src, m = env.get("src"), env["m"]
        if src == "selecao" and selecao is None and isinstance(m.get("sensores"), list):
            selecao = list(dict.fromkeys(s for s in m["sensores"] if isinstance(s, str)))
        t = _epoch(env.get("ts_app"))
        if t is None:
            invalidos += 1
            continue
        eventos.append((t, indice, src, m))
    # Arquivo totalmente ilegível nunca apaga uma sessão já derivada.
    if not eventos:
        raise ValueError("Sessão sem registros válidos; derivado anterior preservado")
    eventos.sort(key=lambda e: (e[0], e[1]))
    ids = set(ids_dos_sensores(selecao or []))
    estado, derivadas, amostras = {}, [], []
    for t, _, src, m in eventos:
        if src == "gps":
            lat, lon = numero(m.get("lat"), -90, 90), numero(m.get("lon"), -180, 180)
            if lat is None or lon is None:
                invalidos += 1
                continue
            # Cada fix tem seus próprios campos opcionais, mesmo se dois fixes
            # compartilharem o mesmo ts_app. Nunca herdar velocidade/precisão.
            for id_ in list(estado):
                if CATALOGO[id_]["src"] == "gps":
                    del estado[id_]
        for id_, d in CATALOGO.items():
            if d["src"] != src or selecao is not None and d["sensor"] not in selecao:
                continue
            campo = d["campo"]
            ens160 = d["sensor"] == "qualidadeArEns160"
            ens160_invalido = ens160 and (
                m.get("ens160_valido") is False or
                "ens160_estado" in m and m["ens160_estado"] != "normal")
            if ens160_invalido:
                estado.pop(id_, None)
            if campo not in m:
                continue
            ids.add(id_)
            valor = None if ens160_invalido else valor_valido(id_, m[campo])
            meta = {"ts": t, "src": src}
            if ens160:
                for chave in ("ens160_estado", "ens160_valido", "ens160_compensado"):
                    if chave in m:
                        meta[chave] = m[chave]
            if src == "som_celular":
                meta.update({k: m.get(k) is True for k in ("calibrado", "saturado", "sem_sinal")})
                meta.update(ajuste_db=numero(m.get("ajuste_db")), janela_ms=numero(m.get("janela_ms"), 0))
                if isinstance(m.get("microfone"), str):
                    meta["microfone"] = m["microfone"]
                if m.get("sem_sinal") is True or id_ == "celular_db_spl" and m.get("calibrado") is not True:
                    valor = None
            if numero(m.get("seq"), 0) is not None:
                meta["seq"] = m["seq"]
            # Uma amostra explicitamente inválida interrompe a retenção anterior.
            # Campo omitido não substitui leitura de outra fonte; expira por idade.
            if valor is None:
                estado.pop(id_, None)
                continue
            estado[id_] = (valor, t, meta)
            amostras.append((sessao, dev, t, id_, valor, _json(meta)))
        if src != "gps" or selecao is not None and "gpsCelular" not in selecao:
            continue
        valores, metadados = {}, {}
        for id_, (valor, ts, meta) in estado.items():
            idade = t - ts
            if 0 <= idade <= IDADE_MAXIMA_S and (CATALOGO[id_]["src"] != "gps" or ts == t):
                valores[id_] = valor
                metadados[id_] = dict(meta, idade_s=round(idade, 6))
        leg = {campo: valores.get(id_) for campo, id_ in LEGADO.items()}
        derivadas.append((dev, sessao, t, lat, lon, lat, lon,
                          valores.get("gps_vel"), valores.get("gps_precisao"), 0,
                          None, None, leg["temp"], leg["umid"], leg["db"],
                          leg["t28"], leg["t13"], leg["lux"], _json(valores), _json(metadados)))
    sensores = selecao if selecao is not None else list(dict.fromkeys(
        d["sensor"] for id_, d in CATALOGO.items() if id_ in ids))
    metadata = {"sensores_selecionados": sensores, "selecao_registrada": selecao is not None,
                "camadas_ids": [id_ for id_ in CATALOGO if id_ in ids],
                "inicio": eventos[0][0] if eventos else None,
                "fim": eventos[-1][0] if eventos else None,
                "n_registros": len(eventos), "n_registros_invalidos": invalidos,
                "idade_maxima_s": IDADE_MAXIMA_S, "referencia_tempo": "ts_app",
                "fuso_sem_offset": FUSO_SEM_OFFSET}
    con = abrir_banco(caminho_db)
    try:
        with con:
            con.execute("DELETE FROM derivado WHERE sessao = ?", (sessao,))
            con.execute("DELETE FROM amostras WHERE sessao = ?", (sessao,))
            colunas = ", ".join(nome for nome, _ in COLUNAS_DERIVADO)
            marcadores = ", ".join("?" * len(COLUNAS_DERIVADO))
            con.executemany(f"INSERT INTO derivado ({colunas}) VALUES ({marcadores})", derivadas)
            con.executemany("INSERT INTO amostras VALUES (?,?,?,?,?,?)", amostras)
            con.execute("""INSERT INTO sessoes
                (sessao,dev,processada_em,n_derivado,metadados,versao_processador,bruto_sha256,bruto_tamanho)
                VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(sessao) DO UPDATE SET
                dev=excluded.dev,n_derivado=excluded.n_derivado,metadados=excluded.metadados,
                versao_processador=excluded.versao_processador,bruto_sha256=excluded.bruto_sha256,
                bruto_tamanho=excluded.bruto_tamanho""",
                (sessao, dev, datetime.now().isoformat(timespec="seconds"), len(derivadas),
                 _json(metadata), VERSAO_PROCESSADOR, hashlib.sha256(bruto).hexdigest(), len(bruto)))
            normalizar_dispositivos(con)
    finally:
        con.close()
    return len(derivadas)


def atualizar_derivados(pasta, caminho_db, forcar=False):
    """Atualiza derivados com backup anterior a qualquer migração estrutural.

    Sessões sem bruto permanecem disponíveis. Cada falha é isolada; conteúdo
    e versão idênticos não são reprocessados, nem geram backups repetidos.
    """
    existia = os.path.exists(caminho_db)
    registros, erros, pendentes = {}, [], []
    backup = None
    precisa_migrar = False
    if existia:
        con = sqlite3.connect(caminho_db)
        try:
            col_sessao = {r[1] for r in con.execute("PRAGMA table_info(sessoes)")}
            col_derivado = {r[1] for r in con.execute("PRAGMA table_info(derivado)")}
            precisa_migrar = not set(n for n, _ in COLUNAS_SESSOES).issubset(col_sessao) or not set(n for n, _ in COLUNAS_DERIVADO).issubset(col_derivado)
            if col_sessao:
                if {"versao_processador", "bruto_sha256"}.issubset(col_sessao):
                    registros = {r[0]: r[1:] for r in con.execute(
                        "SELECT sessao,versao_processador,bruto_sha256 FROM sessoes")}
                else:
                    registros = {r[0]: (None, None) for r in con.execute("SELECT sessao FROM sessoes")}
                precisa_migrar |= any(_device(s, d) != d for s, d in con.execute("SELECT sessao,dev FROM sessoes"))
        finally:
            con.close()
    for caminho in sorted(Path(pasta).rglob("*.jsonl")):
        try:
            digest = hashlib.sha256(caminho.read_bytes()).hexdigest()
        except OSError as exc:
            erros.append({"sessao": caminho.name, "erro": str(exc)})
            continue
        anterior = registros.get(caminho.name)
        if forcar or anterior is None or anterior[0] != VERSAO_PROCESSADOR or anterior[1] != digest:
            pendentes.append(caminho)
    if existia and (pendentes or precisa_migrar):
        backup = str(caminho_db) + ".backup-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        con, copia = sqlite3.connect(caminho_db), sqlite3.connect(backup)
        try:
            con.backup(copia)
        finally:
            copia.close()
            con.close()
    # Só agora se pode alterar o banco, após a cópia íntegra do schema antigo.
    con = abrir_banco(caminho_db)
    con.close()
    resultado = {"processadas": 0, "erros": erros, "backup": backup}
    for caminho in pendentes:
        try:
            processar_sessao(caminho, caminho_db)
            resultado["processadas"] += 1
        except (ValueError, OSError, sqlite3.Error) as exc:
            resultado["erros"].append({"sessao": caminho.name, "erro": str(exc)})
    con = abrir_banco(caminho_db)
    try:
        with con:
            normalizar_dispositivos(con)
    finally:
        con.close()
    return resultado


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arquivo", nargs="?")
    parser.add_argument("--banco", default=str(Path(__file__).resolve().parents[2] / "data/estacao.db"))
    parser.add_argument("--reprocessar-pendentes", metavar="PASTA")
    parser.add_argument("--forcar", action="store_true")
    args = parser.parse_args()
    if args.reprocessar_pendentes:
        print(_json(atualizar_derivados(args.reprocessar_pendentes, args.banco, args.forcar)))
    elif args.arquivo:
        print(f"{processar_sessao(args.arquivo, args.banco)} pontos derivados")
    else:
        parser.error("informe arquivo.jsonl ou --reprocessar-pendentes PASTA")


if __name__ == "__main__":
    main()
