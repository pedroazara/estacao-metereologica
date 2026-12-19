import 'dart:async';

import 'package:flutter/foundation.dart';

import '../ble/estacao_ble.dart';
import '../modelo/plano.dart';
import 'base_status.dart';
import 'cliente_planos.dart';

/// Planos da estação identificada por BLE, compartilhados entre lista e mapa.
class PlanoAtual extends ChangeNotifier {
  final EstacaoBle ble;
  final BaseStatus base;
  final ClientePlanos Function(String host) _cliente;

  PlanoAtual({
    required this.ble,
    required this.base,
    ClientePlanos Function(String host)? criarCliente,
  }) : _cliente = criarCliente ?? ((host) => ClientePlanos(base: host)) {
    _contextoObservado = (base.host, dev);
    _baseAlcancavel = base.alcancavel;
    _basePausada = base.pausado;
    ble.addListener(_aoMudar);
    base.addListener(_aoMudar);
    if (dev != null) unawaited(carregar());
  }

  List<PlanoResumo> lista = [];
  PlanoDetalhe? selecionado;
  bool carregando = false;
  int? escolhendo;
  String? erro;

  late (String, String?) _contextoObservado;
  (String, String)? _contextoDados;
  (String, String)? _contextoCarga;
  Future<void>? _carga;
  late bool _baseAlcancavel, _basePausada;
  int _geracao = 0, _geracaoEscolha = 0;
  bool _vivo = true;

  // A configuração é lida logo na conexão. Não é necessário esperar o próximo
  // pacote periódico de status para descobrir os planos desta estação.
  String? get dev {
    for (final valor in [ble.status?.dev, ble.config?.dev]) {
      final id = valor?.trim();
      if (id != null && id.isNotEmpty && id != '?') return id;
    }
    return null;
  }

  void _aoMudar() {
    final contexto = (base.host, dev);
    final mudou = contexto != _contextoObservado;
    final reconectou = base.alcancavel && !_baseAlcancavel;
    final retomou = !base.pausado && _basePausada;
    final pausou = base.pausado && !_basePausada;
    _contextoObservado = contexto;
    _baseAlcancavel = base.alcancavel;
    _basePausada = base.pausado;

    if (mudou || pausou) {
      _geracao++;
      _geracaoEscolha++;
      _carga = null;
      _contextoCarga = null;
      carregando = false;
      escolhendo = null;
      erro = null;
      if (mudou) {
        lista = [];
        selecionado = null;
        _contextoDados = null;
      }
    }
    notifyListeners();
    if (!base.pausado && dev != null && (mudou || reconectou || retomou)) {
      unawaited(carregar());
    }
  }

  Future<void> carregar() async {
    await base.pronto;
    if (!_vivo || base.pausado) return;
    final d = dev;
    if (d == null) return;
    final contexto = (base.host, d);
    if (_carga != null && _contextoCarga == contexto) return _carga;

    final geracao = ++_geracao;
    if (_contextoDados != contexto) {
      lista = [];
      selecionado = null;
    }
    _contextoDados = contexto;
    _contextoCarga = contexto;
    carregando = true;
    erro = null;
    notifyListeners();
    final carga = _buscar(contexto, geracao);
    _carga = carga;
    await carga;
    if (_carga == carga) {
      _carga = null;
      _contextoCarga = null;
    }
  }

  bool _atual((String, String) contexto, int geracao) =>
      _vivo &&
      !base.pausado &&
      geracao == _geracao &&
      contexto == (base.host, dev);

  Future<void> _buscar((String, String) contexto, int geracao) async {
    final cliente = _cliente(contexto.$1);
    try {
      final novos = await cliente.listar(contexto.$2);
      if (!_atual(contexto, geracao)) return;
      lista = novos;
      // A lista continua disponível mesmo se a consulta da área ativa falhar.
      selecionado = null;
      notifyListeners();
      final ativo = await cliente.ativoPara(contexto.$2);
      if (!_atual(contexto, geracao)) return;
      selecionado = ativo;
    } catch (_) {
      if (!_atual(contexto, geracao)) return;
      erro =
          'Não foi possível atualizar os planos de ${contexto.$1}. '
          'Confira a conexão e o endereço da base em Coletas.';
    } finally {
      if (_atual(contexto, geracao)) {
        carregando = false;
        notifyListeners();
      }
    }
  }

  /// A escolha só vale para os planos da estação e da base que estão na tela.
  Future<bool> escolher(int id) async {
    await base.pronto;
    if (!_vivo || base.pausado || carregando || escolhendo != null) {
      return false;
    }
    final d = dev;
    if (d == null || !lista.any((p) => p.id == id && p.dev == d)) return false;
    final contexto = (base.host, d);
    final geracao = ++_geracaoEscolha;
    escolhendo = id;
    notifyListeners();
    try {
      final ok = await _cliente(contexto.$1).ativar(id);
      if (!_vivo ||
          geracao != _geracaoEscolha ||
          contexto != (base.host, dev)) {
        return false;
      }
      if (ok) {
        // Uma atualização iniciada antes do POST pode trazer o ativo anterior.
        _geracao++;
        _carga = null;
        _contextoCarga = null;
        await carregar();
      }
      return ok;
    } catch (_) {
      return false;
    } finally {
      if (_vivo && geracao == _geracaoEscolha) {
        escolhendo = null;
        notifyListeners();
      }
    }
  }

  @override
  void notifyListeners() {
    if (_vivo) super.notifyListeners();
  }

  @override
  void dispose() {
    _vivo = false;
    _geracao++;
    _geracaoEscolha++;
    ble.removeListener(_aoMudar);
    base.removeListener(_aoMudar);
    super.dispose();
  }
}
