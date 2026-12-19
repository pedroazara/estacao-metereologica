import 'package:estacao_movel/ble/estacao_ble.dart';
import 'package:estacao_movel/modelo/leituras.dart';
import 'package:estacao_movel/modelo/plano.dart';
import 'package:estacao_movel/rede/base_status.dart';
import 'package:estacao_movel/rede/cliente_planos.dart';
import 'package:estacao_movel/rede/plano_atual.dart';
import 'package:estacao_movel/telas/tela_planos.dart';
import 'package:estacao_movel/tema/tema_skylog.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class _Servidor {
  List<PlanoResumo> planos = [];
  final consultas = <(String, String)>[];

  ClientePlanos cliente(String host) => _Cliente(this, host);
}

class _Cliente extends ClientePlanos {
  final _Servidor servidor;

  _Cliente(this.servidor, String host) : super(base: host);

  @override
  Future<List<PlanoResumo>> listar(String dev) async {
    servidor.consultas.add((base, dev));
    return List.of(servidor.planos.where((plano) => plano.dev == dev));
  }

  @override
  Future<PlanoDetalhe?> ativoPara(String dev) async {
    final ativos = servidor.planos.where((p) => p.dev == dev && p.ativo);
    if (ativos.isEmpty) return null;
    final ativo = ativos.first;
    return PlanoDetalhe(
      id: ativo.id,
      nome: ativo.nome,
      tracos: [],
      criadoEm: ativo.criadoEm,
      ativo: true,
    );
  }
}

PlanoResumo _plano(int id, String nome, {bool ativo = false}) => PlanoResumo(
  id: id,
  nome: nome,
  dev: 'esp32-01',
  criadoEm: '2026-10-14T12:00:00',
  ativo: ativo,
);

Widget _app(PlanoAtual planos, {double fonte = 1}) => MaterialApp(
  theme: TemaSkyLog.claro,
  builder: (context, child) => MediaQuery(
    data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(fonte)),
    child: child!,
  ),
  home: Scaffold(
    body: SafeArea(child: TelaPlanos(planos: planos)),
  ),
);

void main() {
  late EstacaoBle ble;
  late BaseStatus base;
  late PlanoAtual planos;
  late _Servidor servidor;

  Future<void> preparar() async {
    servidor = _Servidor();
    ble = EstacaoBle()
      ..estado = EstadoLigacao.ligado
      ..config = Configuracao.doJson({'dev': 'esp32-01'});
    base = BaseStatus(
      carregarHost: () async => 'raspberrypi.local',
      salvarHost: (_) async {},
      verificarHost: (_) async => true,
    );
    await base.agora();
    planos = PlanoAtual(ble: ble, base: base, criarCliente: servidor.cliente);
    await planos.carregar();
  }

  tearDown(() {
    planos.dispose();
    base.dispose();
    ble.dispose();
  });

  testWidgets('abrir Planos busca áreas criadas após a lista em cache', (
    tester,
  ) async {
    await preparar();
    servidor.planos = [_plano(1, 'Área anterior')];
    await planos.carregar();
    expect(planos.lista.single.nome, 'Área anterior');
    final consultasAntes = servidor.consultas.length;
    servidor.planos = [_plano(2, 'Área recém-criada')];

    await tester.pumpWidget(_app(planos));
    await tester.pumpAndSettle();

    expect(servidor.consultas.length, consultasAntes + 1);
    expect(servidor.consultas.last, ('raspberrypi.local', 'esp32-01'));
    expect(find.text('Área recém-criada'), findsOneWidget);
    expect(find.text('Área anterior'), findsNothing);
    expect(planos.lista.single.id, 2);
  });

  testWidgets('lista vazia permite puxar para buscar um plano novo', (
    tester,
  ) async {
    await preparar();
    await tester.pumpWidget(_app(planos));
    await tester.pumpAndSettle();
    expect(
      find.text(
        'Nenhum plano para esta estação.\nCrie uma área no painel da base.',
      ),
      findsOneWidget,
    );
    final consultasAntes = servidor.consultas.length;
    servidor.planos = [_plano(3, 'Área criada na base')];

    await tester.drag(find.byType(ListView), const Offset(0, 350));
    await tester.pumpAndSettle();

    expect(servidor.consultas.length, consultasAntes + 1);
    expect(find.text('Área criada na base'), findsOneWidget);
    expect(
      find.textContaining('Nenhum plano para esta estação.'),
      findsNothing,
    );
    expect(tester.takeException(), isNull);
  });

  testWidgets('nomes longos e ações cabem em 320 px com fonte ampliada', (
    tester,
  ) async {
    await preparar();
    tester.view.physicalSize = const Size(320, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    const ativo =
        'Levantamento de temperatura e luminosidade da área externa do laboratório';
    const disponivel =
        'Monitoramento ambiental dos caminhos entre os prédios e a estação de coleta';
    servidor.planos = [_plano(4, ativo, ativo: true), _plano(5, disponivel)];

    await tester.pumpWidget(_app(planos, fonte: 1.6));
    await tester.pumpAndSettle();
    expect(find.text(ativo), findsOneWidget);
    expect(find.text(disponivel), findsOneWidget);
    expect(find.text('Plano ativo'), findsOneWidget);
    expect(tester.takeException(), isNull);

    await tester.ensureVisible(find.text('Usar este plano'));
    await tester.pumpAndSettle();
    expect(find.text('Usar este plano').hitTestable(), findsOneWidget);
    expect(tester.takeException(), isNull);

    final atualizar = find.byTooltip('Atualizar planos');
    // O cabeçalho pode sair da árvore quando a ListView rola. Voltar pelo
    // gesto permite recriá-lo antes de procurar seu botão.
    for (
      var tentativa = 0;
      tentativa < 10 && atualizar.hitTestable().evaluate().isEmpty;
      tentativa++
    ) {
      await tester.drag(find.byType(ListView), const Offset(0, 240));
      await tester.pumpAndSettle();
    }
    expect(atualizar.hitTestable(), findsOneWidget);
    final consultasAntes = servidor.consultas.length;
    servidor.planos = [_plano(6, 'Área atualizada')];
    await tester.tap(atualizar);
    await tester.pumpAndSettle();

    expect(servidor.consultas.length, consultasAntes + 1);
    expect(find.text('Área atualizada'), findsOneWidget);
    expect(find.text(ativo), findsNothing);
    expect(find.text(disponivel), findsNothing);
    expect(tester.takeException(), isNull);
  });
}
