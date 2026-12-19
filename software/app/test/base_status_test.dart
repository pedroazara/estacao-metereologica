import 'dart:async';
import 'dart:io';

import 'package:estacao_movel/rede/base_status.dart';
import 'package:flutter_test/flutter_test.dart';

Future<void> _pendencias() => Future<void>.delayed(Duration.zero);

void main() {
  test('pronto carrega o endereço salvo sem consultar a rede', () async {
    var leituras = 0;
    var consultas = 0;
    final base = BaseStatus(
      carregarHost: () async {
        leituras++;
        return '192.168.0.162';
      },
      verificarHost: (_) async {
        consultas++;
        return true;
      },
    );
    addTearDown(base.dispose);
    await Future.wait([base.pronto, base.pronto]);
    expect(base.host, '192.168.0.162');
    expect(leituras, 1);
    expect(consultas, 0);
    expect(base.verificado, isFalse);
  });

  test('iniciar aguarda a preferência e não duplica a inicialização', () async {
    final endereco = Completer<String>();
    final resposta = Completer<bool>();
    final consultados = <String>[];
    final estados = <String>[];
    var leituras = 0;
    final base = BaseStatus(
      carregarHost: () {
        leituras++;
        return endereco.future;
      },
      verificarHost: (host) {
        consultados.add(host);
        return resposta.future;
      },
    );
    addTearDown(base.dispose);
    base.addListener(() {
      estados.add('${base.verificando}/${base.verificado}/${base.alcancavel}');
    });
    base.iniciar();
    base.iniciar();
    await _pendencias();
    expect(consultados, isEmpty);
    expect(leituras, 1);
    endereco.complete('192.168.0.162');
    await _pendencias();
    expect(consultados, ['192.168.0.162']);
    expect(base.verificando, isTrue);
    expect(base.verificado, isFalse);
    resposta.complete(true);
    await _pendencias();
    expect(base.alcancavel, isTrue);
    expect(base.verificando, isFalse);
    expect(base.verificado, isTrue);
    expect(estados, contains('true/false/false'));
    expect(estados.last, 'false/true/true');
  });

  test('conclui a verificação mesmo quando a base continua offline', () async {
    final base = BaseStatus(
      carregarHost: () async => 'raspberrypi.local',
      verificarHost: (_) async => throw const SocketException('sem rede'),
    );
    addTearDown(base.dispose);
    final estados = <bool>[];
    base.addListener(() => estados.add(base.verificando));
    await base.agora();
    expect(base.alcancavel, isFalse);
    expect(base.verificado, isTrue);
    expect(base.verificando, isFalse);
    expect(estados, [true, false]);
  });

  test('pedidos simultâneos compartilham a consulta do mesmo host', () async {
    final resposta = Completer<bool>();
    var consultas = 0;
    final base = BaseStatus(
      carregarHost: () async => 'raspberrypi.local',
      verificarHost: (_) {
        consultas++;
        return resposta.future;
      },
    );
    addTearDown(base.dispose);
    final primeiro = base.agora();
    await _pendencias();
    final segundo = base.agora();
    await _pendencias();
    expect(consultas, 1);
    resposta.complete(true);
    await Future.wait([primeiro, segundo]);
    expect(base.alcancavel, isTrue);
  });

  test(
    'troca de endereço ignora a resposta antiga ainda em andamento',
    () async {
      final antiga = Completer<bool>();
      final atual = Completer<bool>();
      var salvo = 'base-antiga.local';
      final consultados = <String>[];
      final base = BaseStatus(
        carregarHost: () async => salvo,
        salvarHost: (host) async => salvo = host,
        verificarHost: (host) {
          consultados.add(host);
          return host == 'base-antiga.local' ? antiga.future : atual.future;
        },
      );
      addTearDown(base.dispose);
      final primeira = base.agora();
      await _pendencias();
      final troca = base.salvarHost(' 192.168.0.162 ');
      await _pendencias();
      expect(base.host, '192.168.0.162');
      expect(salvo, base.host);
      expect(base.verificando, isTrue);
      expect(base.verificado, isFalse);
      antiga.complete(true);
      await primeira;
      expect(base.alcancavel, isFalse);
      expect(base.verificando, isTrue);
      atual.complete(false);
      await troca;
      expect(base.verificado, isTrue);
      expect(base.alcancavel, isFalse);
      expect(consultados, ['base-antiga.local', '192.168.0.162']);
    },
  );

  testWidgets(
    'pausa suspende consultas periódicas e retomada descarta resposta antiga',
    (tester) async {
      final antiga = Completer<bool>();
      final nova = Completer<bool>();
      var consultas = 0;
      final base = BaseStatus(
        carregarHost: () async => 'raspberrypi.local',
        verificarHost: (_) => ++consultas == 1 ? antiga.future : nova.future,
        intervalo: const Duration(seconds: 1),
      );
      base.iniciar();
      base.iniciar();
      await tester.pump();
      expect(consultas, 1);
      base.pausar();
      expect(base.verificando, isFalse);
      expect(base.verificado, isFalse);
      await tester.pump(const Duration(seconds: 30));
      expect(consultas, 1);
      base.retomar();
      await tester.pump();
      expect(consultas, 2);
      antiga.complete(true);
      await tester.pump();
      expect(base.alcancavel, isFalse);
      expect(base.verificando, isTrue);
      nova.complete(true);
      await tester.pump();
      expect(base.alcancavel, isTrue);
      expect(base.verificado, isTrue);
      base.dispose();
    },
  );

  test(
    'pausa durante leitura inicial não inicia consulta ao concluir',
    () async {
      final endereco = Completer<String>();
      var consultas = 0;
      final base = BaseStatus(
        carregarHost: () => endereco.future,
        verificarHost: (_) async {
          consultas++;
          return true;
        },
      );
      addTearDown(base.dispose);
      base.iniciar();
      base.pausar();
      endereco.complete('192.168.0.162');
      await _pendencias();
      expect(base.host, '192.168.0.162');
      expect(consultas, 0);
      base.retomar();
      await _pendencias();
      expect(consultas, 1);
      expect(base.alcancavel, isTrue);
    },
  );

  test('salva durante a pausa sem consultar a rede', () async {
    var consultas = 0;
    var salvo = '';
    final base = BaseStatus(
      salvarHost: (host) async => salvo = host,
      verificarHost: (_) async {
        consultas++;
        return true;
      },
    );
    addTearDown(base.dispose);
    base.pausar();
    await base.salvarHost('nova-base.local');
    expect(salvo, 'nova-base.local');
    expect(base.host, salvo);
    expect(consultas, 0);
    base.retomar();
    await _pendencias();
    expect(consultas, 1);
  });

  test(
    'endereço inválido e falha ao salvar preservam a base anterior',
    () async {
      var gravacoes = 0;
      final base = BaseStatus(
        carregarHost: () async => 'base-atual.local',
        salvarHost: (_) async {
          gravacoes++;
          throw const FileSystemException('sem espaço');
        },
        verificarHost: (_) async => true,
      );
      addTearDown(base.dispose);
      await base.agora();
      for (final host in [
        '',
        'http://base.local',
        'base.local:8771',
        'base.local/a',
        'base local',
        '999.168.0.1',
      ]) {
        await expectLater(base.salvarHost(host), throwsFormatException);
      }
      expect(gravacoes, 0);
      await expectLater(
        base.salvarHost('nova-base.local'),
        throwsA(isA<FileSystemException>()),
      );
      expect(gravacoes, 1);
      expect(base.host, 'base-atual.local');
      expect(base.alcancavel, isTrue);
      expect(base.verificado, isTrue);
    },
  );

  test(
    'gravações concorrentes persistem o último endereço na ordem solicitada',
    () async {
      final primeiraGravacao = Completer<void>();
      final gravados = <String>[];
      final consultados = <String>[];
      final base = BaseStatus(
        salvarHost: (host) async {
          gravados.add(host);
          if (host == 'primeira.local') await primeiraGravacao.future;
        },
        verificarHost: (host) async {
          consultados.add(host);
          return true;
        },
      );
      addTearDown(base.dispose);
      final primeira = base.salvarHost('primeira.local');
      final ultima = base.salvarHost('ultima.local');
      await _pendencias();
      expect(gravados, ['primeira.local']);
      primeiraGravacao.complete();
      await Future.wait([primeira, ultima]);
      expect(gravados, ['primeira.local', 'ultima.local']);
      expect(base.host, 'ultima.local');
      expect(consultados, ['ultima.local']);
    },
  );

  test('dispose ignora consultas e carregamentos pendentes', () async {
    final resposta = Completer<bool>();
    final base = BaseStatus(
      carregarHost: () async => 'base.local',
      verificarHost: (_) => resposta.future,
    );
    var notificacoes = 0;
    base.addListener(() => notificacoes++);
    final consulta = base.agora();
    await _pendencias();
    base.dispose();
    final antes = notificacoes;
    resposta.complete(true);
    await consulta;
    expect(notificacoes, antes);
    expect(base.alcancavel, isFalse);

    final endereco = Completer<String>();
    final outra = BaseStatus(carregarHost: () => endereco.future);
    final preparo = outra.pronto;
    outra.dispose();
    endereco.complete('outra-base.local');
    await preparo;
    expect(outra.host, 'raspberrypi.local');
  });

  test(
    'pronto respeita uma troca de endereço feita durante a carga inicial',
    () async {
      final leituraInicial = Completer<String>();
      final gravacao = Completer<void>();
      final base = BaseStatus(
        carregarHost: () => leituraInicial.future,
        salvarHost: (_) => gravacao.future,
        verificarHost: (_) async => true,
      );
      addTearDown(base.dispose);
      var pronto = false;
      final preparo = base.pronto.then((_) => pronto = true);
      await _pendencias();
      final salvar = base.salvarHost('nova-base.local');
      leituraInicial.complete('base-antiga.local');
      await _pendencias();
      expect(pronto, isFalse);
      gravacao.complete();
      await Future.wait([preparo, salvar]);
      expect(base.host, 'nova-base.local');
    },
  );

  test(
    'pausa solicitada pelo listener impede até o início da consulta',
    () async {
      var consultas = 0;
      final base = BaseStatus(
        carregarHost: () async => 'raspberrypi.local',
        verificarHost: (_) async {
          consultas++;
          return true;
        },
      );
      addTearDown(base.dispose);
      void pausarAoVerificar() {
        if (base.verificando) base.pausar();
      }

      base.addListener(pausarAoVerificar);
      await base.agora();
      expect(consultas, 0);
      base.removeListener(pausarAoVerificar);
      base.retomar();
      await _pendencias();
      expect(consultas, 1);
      expect(base.alcancavel, isTrue);
    },
  );
}
