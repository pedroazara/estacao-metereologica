import 'dart:io';

import 'package:estacao_movel/ble/estacao_ble.dart';
import 'package:estacao_movel/modelo/leituras.dart';
import 'package:estacao_movel/rede/base_status.dart';
import 'package:estacao_movel/telas/tela_sessoes.dart';
import 'package:estacao_movel/telas/widgets/conexoes_inicio.dart';
import 'package:estacao_movel/tema/tema_skylog.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
// Interface usada pelo path_provider, sem depender de uma plataforma nativa.
// ignore: depend_on_referenced_packages
import 'package:path_provider_platform_interface/path_provider_platform_interface.dart';

class _Estacao extends EstacaoBle {
  void emitir(EstadoLigacao estado, {String? mensagem}) {
    this.estado = estado;
    if (mensagem != null) this.mensagem = mensagem;
    notifyListeners();
  }
}

class _Base extends BaseStatus {
  @override
  Future<void> get pronto => Future<void>.value();

  bool consultando = false;
  bool consultada = false;
  Object? erroSalvar;
  final salvos = <String>[];

  @override
  bool get verificando => consultando;

  @override
  bool get verificado => consultada;

  void emitir({bool verificando = false, bool? conectada, String? host}) {
    consultando = verificando;
    if (conectada != null) {
      alcancavel = conectada;
      consultada = true;
    }
    if (host != null) this.host = host;
    notifyListeners();
  }

  @override
  Future<void> salvarHost(String host) async {
    if (erroSalvar != null) throw erroSalvar!;
    this.host = BaseStatus.validarHost(host);
    salvos.add(this.host);
    notifyListeners();
  }
}

class _Pasta extends PathProviderPlatform {
  final String caminho;
  _Pasta(this.caminho);

  @override
  Future<String?> getApplicationDocumentsPath() async => caminho;
}

Widget _app(Widget tela, {double fonte = 1, bool escuro = false}) =>
    MaterialApp(
      theme: escuro ? TemaSkyLog.escuro : TemaSkyLog.claro,
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context)
            .copyWith(textScaler: TextScaler.linear(fonte)),
        child: child!,
      ),
      home: Scaffold(body: SafeArea(child: tela)),
    );

void main() {
  late _Estacao ble;
  late _Base base;

  setUp(() {
    ble = _Estacao();
    base = _Base();
  });

  tearDown(() {
    ble.dispose();
    base.dispose();
  });

  testWidgets('estação e base mostram conexões independentes e reativas', (
    tester,
  ) async {
    await tester.pumpWidget(_app(ConexoesInicio(ble: ble, base: base)));
    expect(find.text('Estação · Bluetooth'), findsOneWidget);
    expect(find.text('Base · Rede'), findsOneWidget);
    expect(find.text('Desconectada'), findsOneWidget);
    expect(find.text('Aguardando verificação'), findsOneWidget);

    ble.emitir(EstadoLigacao.procurando);
    base.emitir(verificando: true);
    await tester.pump();
    expect(find.text('Procurando…'), findsOneWidget);
    expect(find.text('Verificando…'), findsOneWidget);

    ble.emitir(EstadoLigacao.conectando);
    base.emitir(conectada: true);
    await tester.pump();
    expect(find.text('Conectando…'), findsOneWidget);
    expect(find.text('Conectada'), findsOneWidget);

    ble.status = Status.doJson({'dev': 'esp32-01'});
    ble.emitir(EstadoLigacao.ligado);
    await tester.pump();
    expect(find.text('Conectada'), findsNWidgets(2));
    expect(find.text('esp32-01'), findsOneWidget);

    ble.emitir(EstadoLigacao.desligado);
    await tester.pump();
    expect(find.text('Desconectada'), findsOneWidget);
    expect(find.text('Conectada'), findsOneWidget);
    expect(find.text('esp32-01'), findsNothing);

    base.emitir(conectada: false);
    await tester.pump();
    expect(find.text('Desconectada'), findsNWidgets(2));
    expect(find.byIcon(Icons.cloud_off_outlined), findsOneWidget);
  });

  testWidgets('mostra a bateria da estação enquanto conectada', (
    tester,
  ) async {
    await tester.pumpWidget(_app(ConexoesInicio(ble: ble, base: base)));

    // Firmware sem as chaves bat_*: nenhuma linha de bateria.
    ble.status = Status.doJson({'dev': 'esp32-01'});
    ble.emitir(EstadoLigacao.ligado);
    await tester.pump();
    expect(find.text('Bateria da estação'), findsNothing);

    // Chaves presentes, mas sem MAX17048 respondendo.
    ble.status = Status.doJson({
      'dev': 'esp32-01',
      'bat_pct': null,
      'bat_v': null,
      'bat_taxa': null,
    });
    ble.emitir(EstadoLigacao.ligado);
    await tester.pump();
    expect(find.text('Bateria da estação'), findsOneWidget);
    expect(find.text('Sem leitura'), findsOneWidget);
    expect(find.byIcon(Icons.battery_unknown), findsOneWidget);

    ble.status = Status.doJson({
      'dev': 'esp32-01',
      'bat_pct': 72.4,
      'bat_v': 3.912,
      'bat_taxa': -4.2,
    });
    ble.emitir(EstadoLigacao.ligado);
    await tester.pump();
    expect(find.text('72 %'), findsOneWidget);
    expect(find.text('3,91 V · descarregando 4,2 %/h'), findsOneWidget);

    ble.status = Status.doJson({
      'dev': 'esp32-01',
      'bat_pct': 9.6,
      'bat_v': 3.6,
    });
    ble.emitir(EstadoLigacao.ligado);
    await tester.pump();
    expect(find.text('10 % · bateria baixa'), findsOneWidget);
    expect(find.byIcon(Icons.battery_alert), findsOneWidget);

    ble.emitir(EstadoLigacao.desligado);
    await tester.pump();
    expect(find.text('Bateria da estação'), findsNothing);
  });

  test('Status ignora valores de bateria fora da faixa', () {
    final s = Status.doJson({'bat_pct': 140, 'bat_v': 'x', 'bat_taxa': 1.5});
    expect(s.informaBateria, isTrue);
    expect(s.bateriaPct, isNull);
    expect(s.bateriaV, isNull);
    expect(s.bateriaTaxa, 1.5);
  });

  testWidgets('pausa da base não aparece como desconexão durante coleta', (
    tester,
  ) async {
    ble.emitir(EstadoLigacao.ligado);
    base.emitir(conectada: true);
    await tester.pumpWidget(_app(ConexoesInicio(ble: ble, base: base)));
    base.pausar();
    await tester.pump();

    expect(find.text('Conectada'), findsOneWidget);
    expect(find.text('Verificação pausada durante a coleta'), findsOneWidget);
    expect(find.text('Desconectada'), findsNothing);
    expect(find.byIcon(Icons.pause_circle_outline), findsOneWidget);
  });

  testWidgets('falha e host longo cabem em 320 px com fonte ampliada', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(320, 1000);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    ble.emitir(
      EstadoLigacao.erro,
      mensagem: 'Ligue o Bluetooth e tente novamente.',
    );
    base.emitir(
      conectada: false,
      host: 'raspberrypi-estacao-laboratorio.local',
    );
    for (final escuro in [false, true]) {
      await tester.pumpWidget(
        _app(
          ListView(
            padding: const EdgeInsets.all(20),
            children: [ConexoesInicio(ble: ble, base: base)],
          ),
          fonte: 1.6,
          escuro: escuro,
        ),
      );
      expect(find.text('Falha na conexão'), findsOneWidget);
      expect(find.text('Ligue o Bluetooth e tente novamente.'), findsOneWidget);
      expect(tester.takeException(), isNull);
    }
  });

  Future<void> abrirColetas(WidgetTester tester) async {
    final anterior = PathProviderPlatform.instance;
    final pasta = (await tester.runAsync(
      () => Directory.systemTemp.createTemp('skylog-conexoes-'),
    ))!;
    PathProviderPlatform.instance = _Pasta(pasta.path);
    addTearDown(() async {
      PathProviderPlatform.instance = anterior;
      await pasta.delete(recursive: true);
    });
    await tester.runAsync(() async {
      await tester.pumpWidget(_app(TelaSessoes(base: base)));
      for (var i = 0; i < 20; i++) {
        await Future<void>.delayed(const Duration(milliseconds: 10));
        await tester.pump();
        if (find.byType(TextField).evaluate().isNotEmpty) return;
      }
    });
    expect(find.byType(TextField), findsOneWidget);
  }

  testWidgets('salvar endereço atualiza a base sem perder edição em curso', (
    tester,
  ) async {
    await abrirColetas(tester);
    await tester.enterText(find.byType(TextField), '192.168.0.162');
    base.emitir(verificando: true);
    await tester.pump();
    expect(find.text('192.168.0.162'), findsOneWidget);

    await tester.tap(find.text('Salvar endereço'));
    await tester.pumpAndSettle();
    expect(base.salvos, ['192.168.0.162']);
    expect(base.host, '192.168.0.162');
    expect(find.text('Endereço da base salvo.'), findsOneWidget);

    base.emitir(host: 'raspberrypi.local');
    await tester.pump();
    expect(find.text('raspberrypi.local'), findsOneWidget);
  });

  testWidgets('endereço inválido e falha ao salvar deixam erro visível', (
    tester,
  ) async {
    await abrirColetas(tester);
    await tester.enterText(find.byType(TextField), 'endereço com espaços');
    await tester.testTextInput.receiveAction(TextInputAction.done);
    await tester.pumpAndSettle();
    expect(
      tester.widget<TextField>(find.byType(TextField)).decoration?.errorText,
      isNotEmpty,
    );
    expect(base.host, 'raspberrypi.local');
    expect(base.salvos, isEmpty);

    base.erroSalvar = const FileSystemException('disco indisponível');
    await tester.enterText(find.byType(TextField), '192.168.0.162');
    await tester.tap(find.text('Salvar endereço'));
    await tester.pumpAndSettle();
    expect(
      find.text('Não foi possível salvar o endereço. Tente novamente.'),
      findsOneWidget,
    );
    expect(base.host, 'raspberrypi.local');
    expect(find.text('Endereço da base salvo.'), findsNothing);
  });
}
