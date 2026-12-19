/// Modelos das leituras que chegam por BLE.
///
/// Cada classe corresponde a uma caracteristica do servico. Os campos seguem
/// exatamente as chaves que o firmware emite (ver publicarPosicao,
/// publicarAmbiente e publicarImu em painel_wifi.ino).
library;

class Status {
  final String dev;
  final int uptimeS;
  final bool wifi, mqtt, ambViva, gpsVivo, fix;
  final int satelites;

  /// O firmware informa a bateria (chaves `bat_*` presentes no status).
  /// Firmwares antigos nao mandam as chaves; sem o MAX17048 elas vem null.
  final bool informaBateria;

  /// Carga da celula 18650 em %, pelo MAX17048. Null sem leitura valida.
  final double? bateriaPct;

  /// Tensao da celula, em volts.
  final double? bateriaV;

  /// Taxa de carga em %/h; negativa = descarregando.
  final double? bateriaTaxa;

  const Status({
    required this.dev,
    required this.uptimeS,
    required this.wifi,
    required this.mqtt,
    required this.ambViva,
    required this.gpsVivo,
    required this.fix,
    required this.satelites,
    this.informaBateria = false,
    this.bateriaPct,
    this.bateriaV,
    this.bateriaTaxa,
  });

  factory Status.doJson(Map<String, dynamic> j) => Status(
    dev: (j['dev'] ?? '?') as String,
    uptimeS: (j['up'] ?? 0) as int,
    wifi: j['wifi'] == true,
    mqtt: j['mqtt'] == true,
    ambViva: j['amb'] == true,
    gpsVivo: j['gps'] == true,
    fix: j['fix'] == true,
    satelites: (j['sat'] ?? 0) as int,
    informaBateria: j.containsKey('bat_pct'),
    bateriaPct: _numeroFinito(j['bat_pct'], 0, 100),
    bateriaV: _numeroFinito(j['bat_v'], 0, 5),
    bateriaTaxa: _numeroFinito(j['bat_taxa'], -1000, 1000),
  );
}

double? _numeroFinito(Object? valor, double minimo, double maximo) {
  if (valor is! num || !valor.isFinite) return null;
  final v = valor.toDouble();
  return v < minimo || v > maximo ? null : v;
}

class Ambiente {
  final int seq;
  final double temperatura, umidade;

  /// Ruido (dB, Leq do ciclo - KY-038), temperaturas auxiliares pro Kalman
  /// (KY-028/KY-013, ainda sem fusao no app) e luminosidade (lux - GY-302).
  /// -1 em `luminosidade` significa sensor ausente ou sem leitura valida
  /// naquele ciclo (ver publicarAmbiente() em painel_wifi.ino).
  final double ruidoDb, temperaturaAux28, temperaturaAux13, luminosidade;
  final double? eco2, tvoc, aqi, temperaturaAht21, umidadeAht21;
  final String? estadoEns160;
  final bool? ens160Valido;
  final bool? ens160Compensado;

  const Ambiente({
    required this.seq,
    required this.temperatura,
    required this.umidade,
    required this.ruidoDb,
    required this.temperaturaAux28,
    required this.temperaturaAux13,
    required this.luminosidade,
    this.eco2,
    this.tvoc,
    this.aqi,
    this.temperaturaAht21,
    this.umidadeAht21,
    this.estadoEns160,
    this.ens160Valido,
    this.ens160Compensado,
  });

  factory Ambiente.doJson(Map<String, dynamic> j) => Ambiente(
    seq: (j['seq'] ?? 0) as int,
    temperatura: _d(j['temp']),
    umidade: _d(j['umid']),
    ruidoDb: _d(j['db']),
    temperaturaAux28: _d(j['t28']),
    temperaturaAux13: _d(j['t13']),
    luminosidade: j.containsKey('lux') ? _d(j['lux']) : -1.0,
    eco2: _numeroOpcional(j['ens160_eco2']),
    tvoc: _numeroOpcional(j['ens160_tvoc']),
    aqi: _numeroOpcional(j['ens160_aqi']),
    temperaturaAht21: _numeroOpcional(j['aht21_temp']),
    umidadeAht21: _numeroOpcional(j['aht21_umid']),
    estadoEns160: j['ens160_estado'] is String
        ? j['ens160_estado'] as String
        : null,
    ens160Valido: j['ens160_valido'] is bool
        ? j['ens160_valido'] as bool
        : null,
    ens160Compensado: j['ens160_compensado'] is bool
        ? j['ens160_compensado'] as bool
        : null,
  );
}

/// Configuracao da estacao — o que a caracteristica `cfg` le e escreve.
class Configuracao {
  final String dev;
  final bool gps, imu, amb, mqtt;
  final int pubMs, lote, loteMax;

  const Configuracao({
    required this.dev,
    required this.gps,
    required this.imu,
    required this.amb,
    required this.mqtt,
    required this.pubMs,
    required this.lote,
    required this.loteMax,
  });

  factory Configuracao.doJson(Map<String, dynamic> j) => Configuracao(
    dev: (j['dev'] ?? '?') as String,
    gps: j['gps'] == true,
    imu: j['imu'] == true,
    amb: j['amb'] == true,
    mqtt: j['mqtt'] == true,
    pubMs: (j['pubms'] ?? 1000) as int,
    lote: (j['lote'] ?? 10) as int,
    loteMax: (j['lotemax'] ?? 10) as int,
  );

  Configuracao copiaCom({
    bool? gps,
    bool? imu,
    bool? amb,
    bool? mqtt,
    int? pubMs,
    int? lote,
  }) => Configuracao(
    dev: dev,
    gps: gps ?? this.gps,
    imu: imu ?? this.imu,
    amb: amb ?? this.amb,
    mqtt: mqtt ?? this.mqtt,
    pubMs: pubMs ?? this.pubMs,
    lote: lote ?? this.lote,
    loteMax: loteMax,
  );

  /// So os campos que o firmware aceita escrever. `dev` e `lotemax` sao
  /// informativos e mandar de volta so daria trabalho ao parser do ESP32.
  Map<String, dynamic> paraEscrita() => {
    'gps': gps,
    'imu': imu,
    'amb': amb,
    'mqtt': mqtt,
    'pubms': pubMs,
    'lote': lote,
  };
}

double _d(dynamic v) => v is num ? v.toDouble() : 0.0;
double? _numeroOpcional(dynamic v) =>
    v is num && v.isFinite ? v.toDouble() : null;
