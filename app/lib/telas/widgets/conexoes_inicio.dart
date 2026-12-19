import 'package:flutter/material.dart';

import '../../ble/estacao_ble.dart';
import '../../modelo/leituras.dart';
import '../../rede/base_status.dart';

/// As duas conexões são independentes: Bluetooth da estação e rede da base.
class ConexoesInicio extends StatelessWidget {
  final EstacaoBle ble;
  final BaseStatus? base;

  const ConexoesInicio({super.key, required this.ble, this.base});

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: Listenable.merge([ble, base]),
    builder: (context, _) {
      final cores = Theme.of(context).colorScheme;
      final (estadoEstacao, iconeEstacao) = switch (ble.estado) {
        EstadoLigacao.desligado => ('Desconectada', Icons.bluetooth_disabled),
        EstadoLigacao.procurando => ('Procurando…', Icons.bluetooth_searching),
        EstadoLigacao.conectando => ('Conectando…', Icons.bluetooth_searching),
        EstadoLigacao.ligado => ('Conectada', Icons.bluetooth_connected),
        EstadoLigacao.erro => ('Falha na conexão', Icons.error_outline),
      };
      final identidade = ble.status?.dev ?? ble.config?.dev;
      final detalheEstacao = ble.estado == EstadoLigacao.erro
          ? ble.mensagem
          : ble.conectado && identidade != null && identidade != '?'
          ? identidade
          : null;
      final estadoBase = base == null
          ? 'Aguardando verificação'
          : base!.pausado
          ? 'Verificação pausada durante a coleta'
          : base!.verificando
          ? 'Verificando…'
          : !base!.verificado
          ? 'Aguardando verificação'
          : base!.alcancavel
          ? 'Conectada'
          : 'Desconectada';
      final iconeBase = base?.pausado == true
          ? Icons.pause_circle_outline
          : base?.verificando == true || base?.verificado != true
          ? Icons.sync
          : base?.alcancavel == true
          ? Icons.cloud_done_outlined
          : Icons.cloud_off_outlined;
      final status = ble.status;
      final mostrarBateria =
          ble.conectado && status != null && status.informaBateria;
      return Card.outlined(
        margin: EdgeInsets.zero,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _Conexao(
              titulo: 'Estação · Bluetooth',
              estado: estadoEstacao,
              detalhe: detalheEstacao,
              icone: iconeEstacao,
              cor: ble.estado == EstadoLigacao.erro
                  ? cores.error
                  : ble.conectado
                  ? cores.primary
                  : cores.onSurfaceVariant,
            ),
            if (mostrarBateria) ...[
              const Divider(height: 1, indent: 16, endIndent: 16),
              _bateria(status!, cores),
            ],
            const Divider(height: 1, indent: 16, endIndent: 16),
            _Conexao(
              titulo: 'Base · Rede',
              estado: estadoBase,
              detalhe: base?.host,
              icone: iconeBase,
              cor: base?.alcancavel == true && base?.pausado == false
                  ? cores.primary
                  : cores.onSurfaceVariant,
            ),
          ],
        ),
      );
    },
  );
}

/// Abaixo disso a bateria aparece em destaque de alerta.
const bateriaBaixaPct = 15.0;

Widget _bateria(Status status, ColorScheme cores) {
  final pct = status.bateriaPct;
  if (pct == null) {
    return _Conexao(
      titulo: 'Bateria da estação',
      estado: 'Sem leitura',
      detalhe: 'Confira o medidor MAX17048 no I²C',
      icone: Icons.battery_unknown,
      cor: cores.onSurfaceVariant,
    );
  }
  final icone = pct < bateriaBaixaPct
      ? Icons.battery_alert
      : pct >= 95
      ? Icons.battery_full
      : const [
          Icons.battery_0_bar,
          Icons.battery_1_bar,
          Icons.battery_2_bar,
          Icons.battery_3_bar,
          Icons.battery_4_bar,
          Icons.battery_5_bar,
          Icons.battery_6_bar,
        ][(pct / 100 * 7).floor().clamp(0, 6)];
  final tensao = status.bateriaV;
  final taxa = status.bateriaTaxa;
  final partes = <String>[
    if (tensao != null) '${_decimal(tensao, 2)} V',
    // Taxas pequenas sao ruido da estimativa: so aparecem a partir de 0,5 %/h.
    if (taxa != null && taxa.abs() >= 0.5)
      taxa < 0 ? 'descarregando ${_decimal(-taxa, 1)} %/h' : 'carregando',
  ];
  return _Conexao(
    titulo: 'Bateria da estação',
    estado: pct < bateriaBaixaPct
        ? '${pct.round()} % · bateria baixa'
        : '${pct.round()} %',
    detalhe: partes.isEmpty ? null : partes.join(' · '),
    icone: icone,
    cor: pct < bateriaBaixaPct ? cores.error : cores.primary,
  );
}

String _decimal(double valor, int casas) =>
    valor.toStringAsFixed(casas).replaceAll('.', ',');

class _Conexao extends StatelessWidget {
  final String titulo;
  final String estado;
  final String? detalhe;
  final IconData icone;
  final Color cor;

  const _Conexao({
    required this.titulo,
    required this.estado,
    this.detalhe,
    required this.icone,
    required this.cor,
  });

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.only(top: 2),
            child: Icon(icone, color: cor, size: 22),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(titulo, style: tema.textTheme.titleSmall),
                Text(estado, style: tema.textTheme.bodyMedium),
                if (detalhe != null && detalhe!.isNotEmpty)
                  Text(
                    detalhe!,
                    style: tema.textTheme.bodySmall?.copyWith(
                      color: tema.colorScheme.onSurfaceVariant,
                    ),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
