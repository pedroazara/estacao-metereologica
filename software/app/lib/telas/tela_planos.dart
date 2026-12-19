import 'package:flutter/material.dart';

import '../rede/plano_atual.dart';
import 'tela_plano_mapa.dart';

/// Áreas planejadas para a estação identificada pelo aplicativo.
class TelaPlanos extends StatefulWidget {
  final PlanoAtual planos;
  const TelaPlanos({super.key, required this.planos});

  @override
  State<TelaPlanos> createState() => _TelaPlanosState();
}

class _TelaPlanosState extends State<TelaPlanos> {
  @override
  void initState() {
    super.initState();
    widget.planos.addListener(_aoAtualizar);
    // Abrir a aba também busca planos criados desde a última visita.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) widget.planos.carregar();
    });
  }

  @override
  void dispose() {
    widget.planos.removeListener(_aoAtualizar);
    super.dispose();
  }

  void _aoAtualizar() {
    if (mounted) setState(() {});
  }

  Future<void> _atualizar() async {
    await widget.planos.base.agora();
    if (mounted) await widget.planos.carregar();
  }

  Future<void> _escolher(int id, String nome) async {
    final ok = await widget.planos.escolher(id);
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          ok ? 'Plano "$nome" ativado.' : 'Não foi possível ativar o plano. Confira a conexão com a base.',
        ),
        backgroundColor: ok ? null : Theme.of(context).colorScheme.error,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final tema = Theme.of(context);
    final fraco = tema.colorScheme.onSurfaceVariant;
    final p = widget.planos;
    final dev = p.dev;
    final ocupado = p.carregando || p.escolhendo != null;

    return RefreshIndicator(
      onRefresh: _atualizar,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(20, 24, 20, 24),
        children: [
          Row(
            children: [
              Expanded(
                child: Text('Planos', style: tema.textTheme.headlineMedium),
              ),
              IconButton(
                tooltip: 'Atualizar planos',
                onPressed: ocupado || p.base.pausado ? null : _atualizar,
                icon: const Icon(Icons.refresh),
              ),
            ],
          ),
          const SizedBox(height: 8),
          if (dev != null) Text('Estação $dev', style: TextStyle(color: fraco)),
          const SizedBox(height: 16),
          if (p.carregando) const LinearProgressIndicator(minHeight: 2),
          if (p.base.pausado)
            const Padding(
              padding: EdgeInsets.only(bottom: 16),
              child: Text(
                'A atualização dos planos fica pausada durante a coleta.',
              ),
            )
          else if (p.erro != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 16),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(Icons.cloud_off_outlined, size: 22, color: fraco),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(p.erro!, style: TextStyle(color: fraco)),
                  ),
                ],
              ),
            ),
          if (dev == null)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 40),
              child: Text(
                p.ble.conectado ? 'Aguardando identificação da estação…' : 'Conecte a estação por Bluetooth para ver os planos dela.',
                textAlign: TextAlign.center,
                style: TextStyle(color: fraco),
              ),
            )
          else if (!p.carregando &&
              p.erro == null &&
              p.lista.isEmpty &&
              !p.base.pausado)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 40),
              child: Text(
                'Nenhum plano para esta estação.\nCrie uma área no painel da base.',
                textAlign: TextAlign.center,
                style: TextStyle(color: fraco),
              ),
            ),
          for (final plano in p.lista)
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    InkWell(
                      onTap: () => Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => TelaPlanoMapa(
                            planoId: plano.id,
                            nomeInicial: plano.nome,
                            planos: p,
                          ),
                        ),
                      ),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(vertical: 4),
                        child: Row(
                          children: [
                            Expanded(
                              child: Text(
                                plano.nome,
                                style: tema.textTheme.titleMedium,
                              ),
                            ),
                            const Icon(Icons.chevron_right),
                          ],
                        ),
                      ),
                    ),
                    Text(
                      _fmtData(plano.criadoEm),
                      style: TextStyle(fontSize: 12, color: fraco),
                    ),
                    const SizedBox(height: 12),
                    if (plano.ativo)
                      Row(
                        children: [
                          Icon(
                            Icons.check_circle_outline,
                            size: 20,
                            color: tema.colorScheme.primary,
                          ),
                          const SizedBox(width: 8),
                          const Expanded(child: Text('Plano ativo')),
                        ],
                      )
                    else
                      OutlinedButton(
                        onPressed: ocupado || p.base.pausado
                            ? null
                            : () => _escolher(plano.id, plano.nome),
                        child: Text(
                          p.escolhendo == plano.id
                              ? 'Ativando…'
                              : 'Usar este plano',
                        ),
                      ),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }
}

String _fmtData(String iso) => iso.replaceFirst('T', ' ').split('.').first;
