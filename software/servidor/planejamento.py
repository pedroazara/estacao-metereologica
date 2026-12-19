#!/usr/bin/env python3
"""
Planejador de area: o usuario PINTA, no painel do Pi, a area que quer que
seja medida - arrasta o mouse como um pincel, com um tamanho de pincel
escolhido por ele. So isso e o PRE-processamento: fica gravada a area (os
tracos da pintura), nada mais.

O usuario sai a campo e mede do jeito que sempre mediu (sessoes sincronizadas
normalmente, sem nenhum casamento especial no momento do /sync).

O POS-processamento acontece quando alguem ABRE o plano de novo, ao vivo, sem
nada pre-calculado: `pontos_do_plano()` cruza a area pintada contra as
amostras (`derivado`) que aquele `dev` ja tem no banco e devolve as que
caem dentro de alguma pincelada - essas viram os pontos do Voronoi. Como e
tudo calculado na hora, nao existe "nuvem de pontos-alvo" fixa pra decorar
nem pontos "travados" num raio errado - o usuario escolhe o raio de
abrangencia (o quanto cada amostra "puxa" a celula do Voronoi) na hora de
olhar, nao na hora de planejar.

Versao anterior gerava uma grade dos dos pontos-alvo (hexagonal) igual pra
todo mundo andar em cima - foi abandonada por dar trabalho demais ao usuario
(saber que tem que visitar 174 pontos exatos antes de sair de casa) sem
ganho real, ja que o Voronoi no fim das contas particiona o espaco inteiro
de qualquer jeito.
"""

import json
import math
import sqlite3
from datetime import datetime

from processar_sessao import abrir_banco
from camadas import catalogo_pontos, json_objeto, numero, ponto_da_linha

GRAUS_PARA_M = 111320.0


def _para_metros(lat, lon, lat0, lon0):
    cos_lat = math.cos(math.radians(lat0))
    return ((lat - lat0) * GRAUS_PARA_M, (lon - lon0) * GRAUS_PARA_M * cos_lat)


def _dist_ponto_segmento(px, py, ax, ay, bx, by):
    """Distancia (em metros, ja que px..by estao em metros locais) de um
    ponto ate o SEGMENTO a-b, nao a reta infinita - projeta e limita t em
    [0,1]."""
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-9:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


ESQUEMA = """
CREATE TABLE IF NOT EXISTS planos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT,
    dev TEXT,
    rota TEXT,
    criado_em TEXT,
    ativo INTEGER DEFAULT 0
);
"""


def _abrir(caminho_db):
    con = abrir_banco(caminho_db)
    con.executescript(ESQUEMA)
    return con


def criar_plano(caminho_db, nome, dev, tracos):
    """Grava a area pintada. `tracos`: lista de pinceladas {"raio_m": float,
    "pontos": [[lat,lon], ...]}, cada uma com o proprio raio (largura do
    pincel naquele momento - mudar o slider depois nao redesenha o que ja
    foi pintado). Retorna o id do plano. Nao gera nem grava nenhum ponto -
    isso e trabalho do pos-processamento, ver pontos_do_plano()."""
    con = _abrir(caminho_db)
    try:
        cur = con.execute(
            "INSERT INTO planos (nome, dev, rota, criado_em) VALUES (?,?,?,?)",
            (nome, dev, json.dumps(tracos),
             datetime.now().isoformat(timespec="seconds")))
        plano_id = cur.lastrowid
        con.commit()
    finally:
        con.close()
    return plano_id


def atualizar_plano(caminho_db, plano_id, tracos):
    """Substitui a area pintada de um plano ja existente - edicao, nao cria
    outro plano. Nome, dev, ativo e criado_em ficam como estavam."""
    con = _abrir(caminho_db)
    try:
        cur = con.execute(
            "UPDATE planos SET rota = ? WHERE id = ?",
            (json.dumps(tracos), plano_id))
        ok = cur.rowcount > 0
        con.commit()
    finally:
        con.close()
    return ok


def listar_planos(caminho_db, dev=None):
    """`dev=None` lista de todos os medidores (usado pelo painel da base);
    `dev="esp32-01"` filtra so os planos daquele medidor (usado pelo app,
    que so precisa ver os planos da estacao conectada)."""
    con = _abrir(caminho_db)
    try:
        if dev:
            linhas = con.execute(
                "SELECT id, nome, dev, criado_em, ativo FROM planos "
                "WHERE dev = ? ORDER BY criado_em DESC", (dev,)).fetchall()
        else:
            linhas = con.execute(
                "SELECT id, nome, dev, criado_em, ativo FROM planos "
                "ORDER BY criado_em DESC").fetchall()
    finally:
        con.close()
    return [{"id": i, "nome": n, "dev": d, "criado_em": c, "ativo": bool(a)}
            for (i, n, d, c, a) in linhas]


def obter_plano(caminho_db, plano_id):
    con = _abrir(caminho_db)
    try:
        p = con.execute(
            "SELECT nome, dev, rota, criado_em, ativo FROM planos "
            "WHERE id = ?", (plano_id,)).fetchone()
    finally:
        con.close()
    if p is None:
        return None
    nome, dev, rota, criado_em, ativo = p
    return {"nome": nome, "dev": dev, "tracos": json.loads(rota),
            "criado_em": criado_em, "ativo": bool(ativo)}


def apagar_plano(caminho_db, plano_id):
    con = _abrir(caminho_db)
    try:
        con.execute("DELETE FROM planos WHERE id = ?", (plano_id,))
        con.commit()
    finally:
        con.close()


def ativar_plano(caminho_db, plano_id):
    """Marca `plano_id` como o plano ATIVO do seu `dev` - so um ativo por
    medidor de cada vez, por isso desativa qualquer outro plano do mesmo dev
    antes. E o plano que `plano_ativo()` devolve para o app buscar (fase
    seguinte, fora desta rodada - aqui so deixamos o dado pronto)."""
    con = _abrir(caminho_db)
    try:
        dev = con.execute(
            "SELECT dev FROM planos WHERE id = ?", (plano_id,)).fetchone()
        if dev is None:
            return False
        con.execute("UPDATE planos SET ativo = 0 WHERE dev = ?", dev)
        con.execute("UPDATE planos SET ativo = 1 WHERE id = ?", (plano_id,))
        con.commit()
    finally:
        con.close()
    return True


def desativar_plano(caminho_db, plano_id):
    con = _abrir(caminho_db)
    try:
        con.execute("UPDATE planos SET ativo = 0 WHERE id = ?", (plano_id,))
        con.commit()
    finally:
        con.close()


def plano_ativo(caminho_db, dev):
    """O plano ativo de um medidor, no formato que o APP vai consumir quando
    chegar a vez dele (fase seguinte): a area (tracos) para guiar o usuario
    ate la, nao pontos exatos - o app nao precisa saber do pos-processamento,
    so de onde e a area. `None` se esse dev nao tem plano ativo."""
    con = _abrir(caminho_db)
    try:
        p = con.execute(
            "SELECT id, nome, rota, criado_em FROM planos "
            "WHERE dev = ? AND ativo = 1", (dev,)).fetchone()
    finally:
        con.close()
    if p is None:
        return None
    plano_id, nome, rota, criado_em = p
    return {"id": plano_id, "nome": nome, "tracos": json.loads(rota),
            "criado_em": criado_em, "ativo": True}


def _segmentos_dos_tracos(tracos, lat0, lon0):
    """Tracos (ja filtrados/validos) em segmentos de metros locais, cada um
    com o raio da sua propria pincelada - a mesma conversao usada tanto para
    achar amostras dentro de um plano quanto para saber se um ponto de
    sessao caiu dentro dele."""
    segmentos = []  # (ax, ay, bx, by, raio_m)
    for t in tracos:
        raio = t["raio_m"]
        m = [_para_metros(p[0], p[1], lat0, lon0) for p in t["pontos"]]
        if len(m) == 1:
            segmentos.append((m[0][0], m[0][1], m[0][0], m[0][1], raio))
        else:
            for i in range(len(m) - 1):
                segmentos.append(
                    (m[i][0], m[i][1], m[i + 1][0], m[i + 1][1], raio))
    return segmentos


def _ponto_dentro(lat, lon, segmentos, lat0, lon0):
    ax, ay = _para_metros(lat, lon, lat0, lon0)
    return any(
        _dist_ponto_segmento(ax, ay, sx1, sy1, sx2, sy2) <= raio
        for (sx1, sy1, sx2, sy2, raio) in segmentos)


def _tracos_validos(rota_json):
    tracos = [t for t in json.loads(rota_json)
              if t.get("pontos") and t.get("raio_m", 0) > 0]
    if not tracos:
        return None, None, None
    todos_pontos = [p for t in tracos for p in t["pontos"]]
    lat0 = sum(p[0] for p in todos_pontos) / len(todos_pontos)
    lon0 = sum(p[1] for p in todos_pontos) / len(todos_pontos)
    return tracos, lat0, lon0


def pontos_do_plano(caminho_db, plano_id):
    """POS-processamento: cruza a area pintada do plano contra as amostras
    (`derivado`) que o `dev` dele ja tem no banco, na hora, sem nada
    pre-calculado. Devolve as amostras que caem dentro de alguma pincelada -
    e o que a tela usa para colorir por temperatura e montar o Voronoi.
    Roda de novo toda vez que o plano e aberto, entao reflete sync novos
    automaticamente, sem precisar de nenhum passo especial no /sync."""
    con = _abrir(caminho_db)
    try:
        p = con.execute(
            "SELECT dev, rota FROM planos WHERE id = ?", (plano_id,)).fetchone()
        if p is None:
            return []
        dev, rota = p
        tracos, lat0, lon0 = _tracos_validos(rota)
        if tracos is None:
            return []
        try:
            con.row_factory = sqlite3.Row
            amostras = con.execute(
                "SELECT * FROM derivado WHERE dev = ? ORDER BY ts, rowid", (dev,)).fetchall()
        except sqlite3.Error:
            return []
    finally:
        con.close()
    if not amostras:
        return []

    segmentos = _segmentos_dos_tracos(tracos, lat0, lon0)
    resultado = []
    for linha in amostras:
        if numero(linha["lat"], -90, 90) is None or numero(linha["lon"], -180, 180) is None:
            continue
        if _ponto_dentro(linha["lat"], linha["lon"], segmentos, lat0, lon0):
            resultado.append(ponto_da_linha(linha))
    return resultado


def camadas_do_plano(caminho_db, plano_id):
    """Catálogo das camadas dos pontos da área, incluindo selecionadas sem leitura."""
    pontos = pontos_do_plano(caminho_db, plano_id)
    sessoes = {p["sessao"] for p in pontos}
    ids = set()
    con = _abrir(caminho_db)
    try:
        for sessao in sessoes:
            linha = con.execute("SELECT metadados FROM sessoes WHERE sessao = ?", (sessao,)).fetchone()
            ids.update(json_objeto(linha[0] if linha else None).get("camadas_ids", []))
    finally:
        con.close()
    return catalogo_pontos(pontos, ids)


def cobertura_sessao(caminho_db, dev, sessao):
    """Para a aba Sessoes: cruza os pontos de UMA sessao especifica contra o
    plano ATIVO daquele medidor (se tiver um) - responde "quais pontos desta
    caminhada cairam dentro da area planejada". Cada ponto vem com
    `dentro: bool`; `None` se o dev nao tem plano ativo."""
    con = _abrir(caminho_db)
    try:
        p = con.execute(
            "SELECT id, nome, rota FROM planos WHERE dev = ? AND ativo = 1",
            (dev,)).fetchone()
        if p is None:
            return None
        plano_id, nome, rota = p
        tracos, lat0, lon0 = _tracos_validos(rota)
        try:
            con.row_factory = sqlite3.Row
            amostras = con.execute(
                "SELECT * FROM derivado "
                "WHERE dev = ? AND sessao = ? ORDER BY ts", (dev, sessao)
            ).fetchall()
        except sqlite3.Error:
            amostras = []
    finally:
        con.close()

    segmentos = _segmentos_dos_tracos(tracos, lat0, lon0) if tracos else []
    pontos = []
    for linha in amostras:
        if numero(linha["lat"], -90, 90) is None or numero(linha["lon"], -180, 180) is None:
            continue
        ponto = ponto_da_linha(linha)
        ponto["dentro"] = bool(segmentos) and _ponto_dentro(
            ponto["lat"], ponto["lon"], segmentos, lat0, lon0)
        pontos.append(ponto)
    return {"plano_id": plano_id, "plano_nome": nome,
            "tracos": tracos or [], "pontos": pontos}
