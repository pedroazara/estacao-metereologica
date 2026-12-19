import 'dart:async';
import 'dart:io';

import 'package:flutter/foundation.dart';

import 'endereco_base.dart';
import 'sincronizador.dart';

/// A conexão com a base é independente da conexão BLE com a estação.
/// Durante a coleta, as consultas à rede ficam suspensas.
class BaseStatus extends ChangeNotifier {
  BaseStatus({
    Future<bool> Function(String host)? verificarHost,
    Future<String> Function()? carregarHost,
    Future<void> Function(String host)? salvarHost,
    this.intervalo = const Duration(seconds: 10),
  }) : _verificarHost = verificarHost ?? _consultarHost,
       _carregarHost = carregarHost ?? Sincronizador.carregarBase,
       _salvarHost = salvarHost ?? _persistirHost;

  final Future<bool> Function(String host) _verificarHost;
  final Future<String> Function() _carregarHost;
  final Future<void> Function(String host) _salvarHost;
  final Duration intervalo;

  bool alcancavel = false;
  bool pausado = false;
  String host = 'raspberrypi.local';
  bool _verificando = false;
  bool _verificado = false;
  bool _hostPronto = false;
  bool _iniciado = false;
  bool _vivo = true;
  int _revisaoHost = 0;
  int _revisaoConsulta = 0;
  Timer? _timer;
  Future<void>? _consulta;
  Future<void>? _preparo;
  Future<void> _gravacao = Future<void>.value();

  bool get verificando => _verificando;

  /// Distingue uma consulta concluída (inclusive sem conexão) de "a verificar".
  bool get verificado => _verificado;

  /// Prepara o endereço salvo sem iniciar consultas ou um timer.
  Future<void> get pronto => _preparo ??= _preparar();

  Future<void> _preparar() async {
    if (_hostPronto || !_vivo) return;
    await _lerConfiguracao();
    // Uma edição iniciada durante a leitura tem preferência sobre o arquivo
    // anterior. Quem espera o host também espera essa gravação terminar.
    if (!_hostPronto && _vivo) {
      await _gravacao;
      if (!_hostPronto && _vivo) await _lerConfiguracao();
    }
  }

  void iniciar() {
    if (!_vivo || _iniciado) return;
    _iniciado = true;
    _iniciarTimer();
    unawaited(pronto.then((_) => _verificar()));
  }

  void _iniciarTimer() {
    if (!_vivo || pausado || !_iniciado || _timer != null) return;
    _timer = Timer.periodic(intervalo, (_) => unawaited(_verificar()));
  }

  void pausar() {
    if (!_vivo || pausado) return;
    pausado = true;
    _timer?.cancel();
    _timer = null;
    _invalidarConsulta();
    alcancavel = false;
    _verificado = false;
    notifyListeners();
  }

  void retomar() {
    if (!_vivo || !pausado) return;
    pausado = false;
    notifyListeners();
    _iniciarTimer();
    unawaited(_verificar());
  }

  Future<bool> _lerConfiguracao() async {
    if (!_vivo) return false;
    final revisao = ++_revisaoHost;
    String endereco;
    try {
      await _gravacao;
      endereco = validarHost(await _carregarHost());
    } catch (_) {
      // Falha ao ler uma preferência não substitui um endereço já conhecido.
      endereco = host;
    }
    if (!_vivo || revisao != _revisaoHost) return false;
    _aplicarHost(endereco);
    return true;
  }

  /// Atualiza também o endereço, caso ele tenha sido salvo por outra tela.
  Future<void> agora() async {
    if (await _lerConfiguracao()) await _verificar();
  }

  /// Salva antes de atualizar a UI. Um erro preserva o endereço anterior.
  Future<void> salvarHost(String endereco) async {
    final novo = validarHost(endereco);
    if (!_vivo) return;
    final revisao = ++_revisaoHost;
    // Serializa gravações para que o último pedido também vença no arquivo.
    final gravacao = _gravacao.then((_) async {
      await _salvarHost(novo);
      if (!_vivo || revisao != _revisaoHost) return;
      _aplicarHost(novo);
    });
    _gravacao = gravacao.then<void>(
      (_) {},
      onError: (Object _, StackTrace _) {},
    );
    await gravacao;
    if (!_vivo || revisao != _revisaoHost) return;
    await _verificar();
  }

  /// O campo recebe só nome ou IPv4. Porta e protocolo saem de EnderecoBase:
  /// 8771 em http na rede local, https em um domínio público.
  static String validarHost(String endereco) {
    final valor = endereco.trim();
    final labels = valor.split('.');
    final nomeValido =
        valor.isNotEmpty &&
        valor.length <= 253 &&
        labels.every(
          (label) =>
              RegExp(r'^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$')
                  .hasMatch(label),
        );
    final pareceIp = RegExp(r'^[0-9.]+$').hasMatch(valor);
    if (!nomeValido ||
        (pareceIp &&
            InternetAddress.tryParse(valor)?.type !=
                InternetAddressType.IPv4)) {
      throw const FormatException(
        'Informe apenas o nome ou IP da base, sem http://, porta ou caminho.',
      );
    }
    return valor;
  }

  void _aplicarHost(String endereco) {
    final mudou = host != endereco;
    _hostPronto = true;
    if (!mudou) return;
    _invalidarConsulta();
    host = endereco;
    alcancavel = false;
    _verificado = false;
    notifyListeners();
  }

  void _invalidarConsulta() {
    _revisaoConsulta++;
    _verificando = false;
    _consulta = null;
  }

  Future<void> _verificar() {
    if (!_vivo || pausado || !_hostPronto) return Future<void>.value();
    if (_consulta != null) return _consulta!;
    final revisao = ++_revisaoConsulta;
    final endereco = host;
    _verificando = true;
    // A microtask permite registrar a consulta antes de uma função injetada
    // terminar ou lançar uma exceção sincronicamente.
    final consulta = Future<void>.microtask(() async {
      if (!_vivo || pausado || revisao != _revisaoConsulta) return;
      var conectado = false;
      try {
        conectado = await _verificarHost(endereco);
      } catch (_) {
        conectado = false;
      }
      if (!_vivo || pausado || revisao != _revisaoConsulta) return;
      alcancavel = conectado;
      _verificando = false;
      _verificado = true;
      _consulta = null;
      notifyListeners();
    });
    _consulta = consulta;
    notifyListeners();
    return consulta;
  }

  static Future<void> _persistirHost(String host) =>
      Sincronizador().salvarBase(host);

  static Future<bool> _consultarHost(String host) async {
    const limite = Duration(seconds: 3);
    final cliente = HttpClient()..connectionTimeout = limite;
    try {
      // O limite cobre conexão, cabeçalhos e corpo: uma resposta que trava no
      // meio não pode deixar o indicador permanentemente em "Verificando".
      return await (() async {
        final chave = await EnderecoBase.carregarChave();
        final req = await cliente.getUrl(EnderecoBase.uri(host, '/sessoes'));
        EnderecoBase.autorizar(req, chave);
        final resp = await req.close();
        await resp.drain<void>();
        return resp.statusCode == HttpStatus.ok;
      })().timeout(limite);
    } finally {
      cliente.close(force: true);
    }
  }

  @override
  void dispose() {
    _vivo = false;
    _revisaoHost++;
    _invalidarConsulta();
    _timer?.cancel();
    super.dispose();
  }
}
