import 'dart:async';
import 'dart:io';

import 'package:estacao_movel/ble/estacao_ble.dart';
import 'package:estacao_movel/modelo/leituras.dart';
import 'package:estacao_movel/modelo/plano.dart';
import 'package:estacao_movel/rede/base_status.dart';
import 'package:estacao_movel/rede/cliente_planos.dart';
import 'package:estacao_movel/rede/plano_atual.dart';
import 'package:flutter_test/flutter_test.dart';

class _Estacao extends EstacaoBle {
  void identificar(String dev) {
    estado = EstadoLigacao.ligado;
    config = Configuracao.doJson({'dev': dev});
    notifyListeners();
  }
}

class _Pedido<T> {
  final String host;
  final String dev;
  final resposta = Completer<T>();

  _Pedido(this.host, this.dev);
}

class _Servidor {
  final listas = <_Pedido<List<PlanoResumo>>>[];
  final ativos = <_Pedido<PlanoDetalhe?>>[];
  final ativacoes = <(String, int)>[];

  ClientePlanos cliente(String host) => _Cliente(this, host);
}

class _Cliente extends ClientePlanos {
  final _Servidor servidor;

  _Cliente(this.servidor, String host) : super(base: host);

  @override
  Future<List<PlanoResumo>> listar(String dev) {
    final pedido = _Pedido<List<PlanoResumo>>(base, dev);
    servidor.listas.add(pedido);
    return pedido.resposta.future;
  }

  @override
  Future<PlanoDetalhe?> ativoPara(String dev) {
    final pedido = _Pedido<PlanoDetalhe?>(base, dev);
    servidor.ativos.add(pedido);
    return pedido.resposta.future;
  }

  @override
  Future<bool> ativar(int id) async {
    servidor.ativacoes.add((base, id));
    return true;
  }
}

PlanoResumo _resumo(int id, {String dev = 'esp32-01'}) => PlanoResumo(
  id: id,
  nome: 'Área $id',
  dev: dev,
  criadoEm: '2026-10-14',
  ativo: true,
);

PlanoDetalhe _detalhe(int id) => PlanoDetalhe(
  id: id,
  nome: 'Área $id',
  tracos: [],
  criadoEm: '2026-10-14',
  ativo: true,
);

// As respostas são controladas pelos testes. Esse turno do event loop permite
// que os listeners e as continuações de Futures já resolvidos sejam executados.
Future<void> _avancar() => Future<void>.delayed(Duration.zero);

Future<void> _responder(
  _Servidor servidor,
  _Pedido<List<PlanoResumo>> pedido,
  List<PlanoResumo> lista, {
  PlanoDetalhe? ativo,
}) async {
  final ativosAntes = servidor.ativos.length;
  pedido.resposta.complete(lista);
  await _avancar();
  expect(servidor.ativos.length, ativosAntes + 1);
  final consultaAtivo = servidor.ativos.last;
  expect((consultaAtivo.host, consultaAtivo.dev), (pedido.host, pedido.dev));
  consultaAtivo.resposta.complete(ativo);
  await _avancar();
}

void main() {
  late _Estacao ble;
  late _Servidor servidor;
  late BaseStatus base;
  PlanoAtual? planos;
  late bool alcancavel;
  late String hostSalvo;

  setUp(() {
    ble = _Estacao();
    servidor = _Servidor();
    alcancavel = false;
    hostSalvo = 'raspberrypi.local';
    base = BaseStatus(
      carregarHost: () async => hostSalvo,
      salvarHost: (host) async => hostSalvo = host,
      verificarHost: (_) async => alcancavel,
    );
    planos = null;
  });

  tearDown(() {
    planos?.dispose();
    base.dispose();
    ble.dispose();
  });

  PlanoAtual criar() =>
      planos = PlanoAtual(ble: ble, base: base, criarCliente: servidor.cliente);

  test('usa config.dev e carrega planos antes de receber status', () async {
    ble.identificar('esp32-01');
    final controlador = criar();
    await _avancar();

    expect(ble.status, isNull);
    expect(controlador.dev, 'esp32-01');
    expect(servidor.listas, hasLength(1));
    expect(servidor.listas.single.dev, 'esp32-01');
    await _responder(servidor, servidor.listas.single, [
      _resumo(1),
    ], ativo: _detalhe(1));
    expect(controlador.lista.map((plano) => plano.id), [1]);
    expect(controlador.selecionado?.id, 1);
    expect(controlador.carregando, isFalse);
    expect(controlador.erro, isNull);
  });

  test(
    'aguarda endereço salvo sem consultar o host padrão provisório',
    () async {
      base.dispose();
      final leitura = Completer<String>();
      base = BaseStatus(
        carregarHost: () => leitura.future,
        salvarHost: (_) async {},
        verificarHost: (_) async => false,
      );
      ble.identificar('esp32-01');
      final controlador = criar();
      final atualizacaoManual = controlador.carregar();
      await _avancar();
      expect(servidor.listas, isEmpty);

      leitura.complete('192.168.0.162');
      await _avancar();
      expect(servidor.listas, hasLength(1));
      expect(servidor.listas.single.host, '192.168.0.162');
      await _responder(servidor, servidor.listas.single, [_resumo(2)]);
      await atualizacaoManual;
      expect(controlador.lista.single.id, 2);
      expect(
        servidor.listas.any((p) => p.host == 'raspberrypi.local'),
        isFalse,
      );
    },
  );

  test('retorno da base atualiza os planos da mesma estação', () async {
    ble.identificar('esp32-01');
    final controlador = criar();
    await _avancar();
    servidor.listas.single.resposta.completeError(
      const SocketException('base fora de alcance'),
    );
    await _avancar();
    expect(controlador.erro, isNotNull);
    expect(controlador.carregando, isFalse);

    await base.agora();
    expect(servidor.listas, hasLength(1));
    alcancavel = true;
    await base.agora();
    await _avancar();
    expect(servidor.listas, hasLength(2));
    expect(servidor.listas.last.dev, 'esp32-01');
    await _responder(servidor, servidor.listas.last, [_resumo(3)]);
    expect(controlador.lista.single.id, 3);
    expect(controlador.erro, isNull);
  });

  test('mudança de host ignora lista atrasada da base anterior', () async {
    ble.identificar('esp32-01');
    final controlador = criar();
    await _avancar();
    final anterior = servidor.listas.single;

    await base.salvarHost('base-nova.local');
    await _avancar();
    expect(servidor.listas, hasLength(2));
    expect(servidor.listas.last.host, 'base-nova.local');
    await _responder(servidor, servidor.listas.last, [
      _resumo(4),
    ], ativo: _detalhe(4));
    anterior.resposta.complete([_resumo(1)]);
    await _avancar();

    expect(controlador.lista.single.id, 4);
    expect(controlador.selecionado?.id, 4);
    expect(controlador.carregando, isFalse);
    expect(controlador.erro, isNull);
    expect(servidor.ativos, hasLength(1));
    expect(servidor.ativos.single.host, 'base-nova.local');
  });

  test('mudança de estação ignora plano ativo recebido da anterior', () async {
    ble.identificar('esp32-01');
    final controlador = criar();
    await _avancar();
    servidor.listas.single.resposta.complete([_resumo(1)]);
    await _avancar();
    final ativoAnterior = servidor.ativos.single;

    ble.identificar('esp32-02');
    await _avancar();
    expect(controlador.lista, isEmpty);
    expect(controlador.selecionado, isNull);
    expect(servidor.listas, hasLength(2));
    expect(servidor.listas.last.dev, 'esp32-02');
    await _responder(servidor, servidor.listas.last, [
      _resumo(5, dev: 'esp32-02'),
    ], ativo: _detalhe(5));
    ativoAnterior.resposta.complete(_detalhe(1));
    await _avancar();

    expect(controlador.lista.single.dev, 'esp32-02');
    expect(controlador.selecionado?.id, 5);
    expect(controlador.carregando, isFalse);
  });

  test(
    'pausa mantém planos e ignora consulta pendente sem criar novas',
    () async {
      ble.identificar('esp32-01');
      final controlador = criar();
      await _avancar();
      await _responder(servidor, servidor.listas.single, [
        _resumo(6),
      ], ativo: _detalhe(6));

      final cargaAnterior = controlador.carregar();
      await _avancar();
      final pendente = servidor.listas.last;
      expect(servidor.listas, hasLength(2));
      base.pausar();
      expect(controlador.carregando, isFalse);
      expect(controlador.lista.single.id, 6);
      expect(controlador.selecionado?.id, 6);

      pendente.resposta.complete([_resumo(7)]);
      await cargaAnterior;
      await controlador.carregar();
      expect(await controlador.escolher(6), isFalse);
      expect(servidor.listas, hasLength(2));
      expect(servidor.ativos, hasLength(1));
      expect(servidor.ativacoes, isEmpty);
      expect(controlador.lista.single.id, 6);
      expect(controlador.selecionado?.id, 6);
      expect(controlador.erro, isNull);
    },
  );

  test('falha ao consultar plano ativo mantém lista disponível', () async {
    ble.identificar('esp32-01');
    final controlador = criar();
    await _avancar();
    servidor.listas.single.resposta.complete([_resumo(8), _resumo(9)]);
    await _avancar();
    servidor.ativos.single.resposta.completeError(
      const SocketException('consulta do plano ativo interrompida'),
    );
    await _avancar();

    expect(controlador.lista.map((plano) => plano.id), [8, 9]);
    expect(controlador.selecionado, isNull);
    expect(controlador.carregando, isFalse);
    expect(controlador.erro, contains('Não foi possível atualizar'));
  });

  test('não ativa plano de outra estação nem ID ausente na lista', () async {
    ble.identificar('esp32-01');
    final controlador = criar();
    await _avancar();
    await _responder(servidor, servidor.listas.single, [
      _resumo(10),
      _resumo(11, dev: 'esp32-02'),
    ]);

    expect(await controlador.escolher(11), isFalse);
    expect(await controlador.escolher(99), isFalse);
    expect(servidor.ativacoes, isEmpty);
    expect(controlador.escolhendo, isNull);
    expect(servidor.listas, hasLength(1));
  });
}
