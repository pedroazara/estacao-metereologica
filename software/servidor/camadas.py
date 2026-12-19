"""Catálogo e serialização das grandezas, sem misturar sensores ou unidades."""

import json
import math

# As chaves do protocolo legado continuam aceitas. Os campos ENS/AHT são
# explícitos: nunca se infere que `temp`/`umid` de RS485 vieram do AHT21.
_DEFINICOES = [
    ("rs485_temp", "ambienteRs485", "Temperatura · RS485", "°C", 1, "amb", "temp", -80, 150),
    ("rs485_umid", "ambienteRs485", "Umidade · RS485", "%", 1, "amb", "umid", 0, 100),
    ("aht21_temp", "ambienteAht21", "Temperatura · AHT21", "°C", 1, "amb", "aht21_temp", -80, 150),
    ("aht21_umid", "ambienteAht21", "Umidade · AHT21", "%", 1, "amb", "aht21_umid", 0, 100),
    ("ens160_eco2", "qualidadeArEns160", "eCO₂ estimado · ENS160", "ppm", 0, "amb", "ens160_eco2", 400, 65000),
    ("ens160_tvoc", "qualidadeArEns160", "TVOC · ENS160", "ppb", 0, "amb", "ens160_tvoc", 0, 65000),
    ("ens160_aqi", "qualidadeArEns160", "AQI UBA · ENS160", "índice", 0, "amb", "ens160_aqi", 1, 5),
    ("ky028_temp", "temperaturaKy028", "Temperatura · KY-028", "°C", 1, "amb", "t28", -80, 150),
    ("gy302_lux", "luminosidadeGy302", "Luminosidade · GY-302", "lx", 0, "amb", "lux", 0, None),
    ("celular_dbfs", "somCelular", "Nível digital · Celular", "dBFS", 1, "som_celular", "nivel_dbfs", None, 0),
    ("celular_db_spl", "somCelular", "Nível sonoro estimado · Celular", "dB SPL", 1, "som_celular", "nivel_db_spl_estimado", None, None),
    ("gps_vel", "gpsCelular", "Velocidade · GPS", "km/h", 1, "gps", "vel", 0, None),
    ("gps_precisao", "gpsCelular", "Precisão horizontal · GPS", "m", 1, "gps", "precisao", 0, None),
    ("gps_rumo", "gpsCelular", "Rumo · GPS", "°", 0, "gps", "rumo", 0, 360),
    ("ky013_temp", "temperaturaKy013", "Temperatura · KY-013", "°C", 1, "amb", "t13", -80, 150),
    ("ky038_db", "ruidoKy038", "Ruído estimado · KY-038", "dB", 1, "amb", "db", None, None),
]
CATALOGO = {
    id_: dict(id=id_, sensor=sensor, rotulo=rotulo, unidade=unidade, casas=casas,
              src=src, campo=campo, minimo=minimo, maximo=maximo)
    for id_, sensor, rotulo, unidade, casas, src, campo, minimo, maximo in _DEFINICOES
}
LEGADO = {"temp": "rs485_temp", "umid": "rs485_umid", "db": "ky038_db",
          "t28": "ky028_temp", "t13": "ky013_temp", "lux": "gy302_lux"}
COLUNAS_LEGADO = {"temp": "temp", "umid": "umid", "db": "ruido_db",
                  "t28": "temp_aux28", "t13": "temp_aux13", "lux": "luminosidade"}


def numero(valor, minimo=None, maximo=None):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    try:
        if not math.isfinite(valor):
            return None
    except OverflowError:
        return None
    if minimo is not None and valor < minimo or maximo is not None and valor > maximo:
        return None
    return valor


def valor_valido(id_, valor):
    d = CATALOGO[id_]
    valor = numero(valor, d["minimo"], d["maximo"])
    if id_ == "ens160_aqi" and valor is not None and valor != int(valor):
        return None
    return valor


def ids_dos_sensores(sensores):
    return [id_ for id_, d in CATALOGO.items() if d["sensor"] in sensores]


def json_objeto(valor, padrao=None):
    try:
        return json.loads(valor) if valor else ({} if padrao is None else padrao)
    except (ValueError, TypeError):
        return {} if padrao is None else padrao


def catalogo_pontos(pontos, ids=(), amostras=None):
    """`n` conta pontos geográficos; n_amostras conta leituras brutas quando há.

    Uma seleção sem fix permanece visível com n=0. As estatísticas principais
    descrevem os pontos exibidos; estatisticas_amostras descreve a coleta,
    inclusive a sessão sem GPS, sem fabricar uma localização.
    """
    presentes = set(ids)
    for p in pontos:
        presentes.update(p.get("valores", {}))
    resultado = []
    for id_, d in CATALOGO.items():
        if id_ not in presentes:
            continue
        vals = [p["valores"][id_] for p in pontos if id_ in p.get("valores", {})]
        item = {k: d[k] for k in ("id", "sensor", "rotulo", "unidade", "casas")}
        item.update(estatisticas(vals))
        if amostras is not None:
            brutos = amostras.get(id_, [])
            item["n_amostras"] = len(brutos)
            item["estatisticas_amostras"] = estatisticas(brutos)
        resultado.append(item)
    return resultado


def estatisticas(vals):
    return {"n": len(vals), "min": min(vals) if vals else None,
            "max": max(vals) if vals else None,
            "media": math.fsum(v / len(vals) for v in vals) if vals else None}


def ponto_da_linha(linha):
    """SQLite Row -> API; fallback também atende banco antigo sem arquivo cru."""
    r = dict(linha)
    valores = json_objeto(r.get("valores"))
    # NULL significa derivado pré-migração. {} significa ausência intencional,
    # e nunca pode ressuscitar uma leitura inválida a partir da coluna antiga.
    if r.get("valores") is None:
        for campo, id_ in LEGADO.items():
            valor = valor_valido(id_, r.get(COLUNAS_LEGADO[campo]))
            if valor is not None:
                valores[id_] = valor
        for coluna, id_ in (("kf_vel", "gps_vel"), ("kf_sigma", "gps_precisao")):
            valor = valor_valido(id_, r.get(coluna))
            if valor is not None:
                valores[id_] = valor
    valores = {id_: v for id_, v in valores.items()
               if id_ in CATALOGO and valor_valido(id_, v) is not None}
    ponto = {"lat": r.get("lat"), "lon": r.get("lon"), "ts": r.get("ts"),
             "vel": valores.get("gps_vel"), "sessao": r.get("sessao"),
             "valores": valores, "metadados": json_objeto(r.get("metadados"))}
    ponto.update({campo: valores.get(id_) for campo, id_ in LEGADO.items()})
    return ponto
