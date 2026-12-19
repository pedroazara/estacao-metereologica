import 'dart:io';

import 'package:flutter/material.dart';

import '../armazenamento/gravador.dart';
import '../rede/base_status.dart';
import '../rede/endereco_base.dart';
import '../rede/sincronizador.dart';

/// As coletas guardadas no celular, e o envio delas para a base.
///
/// Enquanto o ESP32 nao tem cartao SD, estes arquivos sao a unica copia do
/// dado cru. Nada aqui apaga nada: sincronizar marca, nao remove.
class TelaSessoes extends StatefulWidget {
  final BaseStatus? base;

  const TelaSessoes({super.key, this.base});

  @override
  State<TelaSessoes> createState() => _TelaSessoesState();
}

class _TelaSessoesState extends State<TelaSessoes> {
  final _sinc = Sincronizador();
  final _hostCtrl = TextEditingController();
  final _chaveCtrl = TextEditingController();
  List<File> _arquivos = [];
  final Set<String> _enviados = {};
  bool _carregando = true;
  bool _hostEditado = false;
  bool _salvandoHost = false;
  String? _hostErro;
  String? _ocupado; // caminho do arquivo em envio

  @override
  void initState() {
    super.initState();
    widget.base?.addListener(_aoBase);
    _iniciar();
  }

  @override
  void didUpdateWidget(TelaSessoes oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.base != widget.base) {
      oldWidget.base?.removeListener(_aoBase);
      widget.base?.addListener(_aoBase);
      _aoBase();
    }
  }

  @override
  void dispose() {
    widget.base?.removeListener(_aoBase);
    _hostCtrl.dispose();
    _chaveCtrl.dispose();
    super.dispose();
  }

  Future<void> _iniciar() async {
    await widget.base?.pronto;
    final host = widget.base?.host ?? await Sincronizador.carregarBase();
    if (!mounted) return;
    _sinc.base = host;
    if (!_hostEditado && _hostCtrl.text != host) _hostCtrl.text = host;
    await _carregar();
  }

  void _aoBase() {
    final host = widget.base?.host;
    if (host == null || !mounted) return;
    _sinc.base = host;
    // Uma verificação periódica não deve apagar o endereço que está sendo digitado.
    if (!_hostEditado && _hostCtrl.text != host) _hostCtrl.text = host;
  }

  Future<bool> _salvarHost({bool confirmar = true}) async {
    if (_salvandoHost) return false;
    setState(() {
      _salvandoHost = true;
      _hostErro = null;
    });
    try {
      final base = widget.base;
      if (base != null) {
        await base.salvarHost(_hostCtrl.text);
        _sinc.base = base.host;
      } else {
        await _sinc.salvarBase(BaseStatus.validarHost(_hostCtrl.text));
      }
      if (!mounted) return false;
      setState(() {
        _hostEditado = false;
        _hostCtrl.text = _sinc.base;
      });
      if (confirmar) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Endereço da base salvo.')),
        );
      }
      return true;
    } on FormatException catch (erro) {
      if (mounted) setState(() => _hostErro = erro.message);
      return false;
    } catch (_) {
      if (mounted) {
        setState(
          () => _hostErro =
              'Não foi possível salvar o endereço. Tente novamente.',
        );
      }
      return false;
    } finally {
      if (mounted) setState(() => _salvandoHost = false);
    }
  }

  /// A chave só existe na base hospedada; na rede local o campo fica vazio.
  Future<void> _editarChave() async {
    _chaveCtrl.text = await EnderecoBase.carregarChave();
    if (!mounted) return;
    final nova = await showDialog<String>(
      context: context,
      builder: (contexto) => AlertDialog(
        title: const Text('Chave de acesso'),
        content: TextField(
          controller: _chaveCtrl,
          autocorrect: false,
          enableSuggestions: false,
          decoration: const InputDecoration(
            helperText:
                'Exigida pela base hospedada. Deixe vazio na rede local.',
            helperMaxLines: 3,
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(contexto),
            child: const Text('Cancelar'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(contexto, _chaveCtrl.text),
            child: const Text('Salvar'),
          ),
        ],
      ),
    );
    if (nova == null || !mounted) return;
    var salva = true;
    try {
      await EnderecoBase.salvarChave(nova);
    } catch (_) {
      salva = false;
    }
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          salva
              ? 'Chave de acesso salva.'
              : 'Não foi possível salvar a chave. Tente novamente.',
        ),
      ),
    );
    if (salva) await widget.base?.agora();
  }

  Future<void> _carregar() async {
    final a = await Gravador.sessoes();
    final enviados = <String>{};
    for (final f in a) {
      if (await Sincronizador.jaEnviado(f)) enviados.add(f.path);
    }
    if (!mounted) return;
    setState(() {
      _arquivos = a;
      _enviados
        ..clear()
        ..addAll(enviados);
      _carregando = false;
    });
  }

  Future<void> _enviar(File f) async {
    setState(() => _ocupado = f.path);
    if (_hostEditado && !await _salvarHost(confirmar: false)) {
      if (mounted) setState(() => _ocupado = null);
      return;
    }
    if (!mounted) return;
    final r = await _sinc.enviar(f);
    if (!mounted) return;
    setState(() => _ocupado = null);
    if (r.ok) _enviados.add(f.path);
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text('${f.path.split('/').last}: ${r.mensagem}'),
        backgroundColor: r.ok ? null : Theme.of(context).colorScheme.error,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final fraco = Theme.of(context).colorScheme.onSurfaceVariant;
    if (_carregando) return const Center(child: CircularProgressIndicator());

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
          child: TextField(
            controller: _hostCtrl,
            enabled: !_salvandoHost && _ocupado == null,
            autocorrect: false,
            textInputAction: TextInputAction.done,
            decoration: InputDecoration(
              labelText: 'Endereço da base',
              helperText:
                  'Rede local: raspberrypi.local ou IP (porta 8771). '
                  'Hospedada: só o domínio, o app usa https.',
              helperMaxLines: 3,
              errorText: _hostErro,
              errorMaxLines: 4,
              isDense: true,
              prefixIcon: const Icon(Icons.dns_outlined),
            ),
            onChanged: (_) => setState(() {
              _hostEditado = true;
              _hostErro = null;
            }),
            onSubmitted: (_) => _salvarHost(),
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
          child: Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              TextButton.icon(
                onPressed: _salvandoHost || _ocupado != null
                    ? null
                    : _editarChave,
                icon: const Icon(Icons.key_outlined),
                label: const Text('Chave de acesso'),
              ),
              TextButton.icon(
                onPressed: _salvandoHost || _ocupado != null
                    ? null
                    : () => _salvarHost(),
                icon: const Icon(Icons.save_outlined),
                label: Text(_salvandoHost ? 'Salvando…' : 'Salvar endereço'),
              ),
            ],
          ),
        ),
        Expanded(
          child: RefreshIndicator(
            onRefresh: _carregar,
            child: _arquivos.isEmpty
                ? ListView(
                    children: [
                      const SizedBox(height: 100),
                      Icon(Icons.folder_open, size: 48, color: fraco),
                      const SizedBox(height: 14),
                      Center(
                        child: Text(
                          'Nenhuma coleta gravada',
                          style: TextStyle(color: fraco),
                        ),
                      ),
                    ],
                  )
                : ListView.builder(
                    padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                    itemCount: _arquivos.length + 1,
                    itemBuilder: (context, i) {
                      if (i == _arquivos.length) return _Rodape(fraco: fraco);
                      final f = _arquivos[i];
                      return _Item(
                        arquivo: f,
                        enviado: _enviados.contains(f.path),
                        ocupado: _ocupado == f.path,
                        onEnviar: _ocupado == null && !_salvandoHost
                            ? () => _enviar(f)
                            : null,
                      );
                    },
                  ),
          ),
        ),
      ],
    );
  }
}

class _Item extends StatelessWidget {
  final File arquivo;
  final bool enviado, ocupado;
  final VoidCallback? onEnviar;
  const _Item({
    required this.arquivo,
    required this.enviado,
    required this.ocupado,
    required this.onEnviar,
  });

  Future<void> _verConteudo(BuildContext context) async {
    int linhas = 0, gps = 0, amb = 0, som = 0;
    String trecho = '';
    try {
      final texto = await arquivo.readAsString();
      final ls = texto.split('\n').where((l) => l.trim().isNotEmpty).toList();
      linhas = ls.length;
      gps = ls.where((l) => l.contains('"gps"')).length;
      amb = ls.where((l) => l.contains('"amb"')).length;
      som = ls.where((l) => l.contains('"som_celular"')).length;
      trecho = ls.take(6).join('\n');
    } catch (_) {}
    if (!context.mounted) return;
    showDialog(
      context: context,
      builder: (_) => AlertDialog(
        title: Text(
          arquivo.path.split('/').last,
          style: const TextStyle(fontSize: 13),
        ),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                linhas == 0
                    ? 'ARQUIVO VAZIO — nada foi gravado nesta sessao.'
                    : '$linhas registros  ·  $gps pontos de GPS  ·  $amb leituras da estação  ·  $som níveis sonoros do celular',
              ),
              if (linhas == 0)
                const Padding(
                  padding: EdgeInsets.only(top: 8),
                  child: Text(
                    'A gravacao comecou mas nenhum dado chegou. Verifique se '
                    'o GPS pegou posicao (ponto amarelo no Mapa) e se a estacao '
                    'estava conectada, e grave de novo.',
                    style: TextStyle(fontSize: 12),
                  ),
                ),
              if (trecho.isNotEmpty) ...[
                const SizedBox(height: 12),
                Container(
                  padding: const EdgeInsets.all(8),
                  decoration: BoxDecoration(
                    color: Theme.of(context)
                        .colorScheme
                        .surfaceContainerHighest,
                    borderRadius: BorderRadius.circular(6),
                  ),
                  child: SelectableText(
                    trecho,
                    style: const TextStyle(
                      fontFamily: 'SpaceMono',
                      fontSize: 10,
                    ),
                  ),
                ),
              ],
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Fechar'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final fraco = Theme.of(context).colorScheme.onSurfaceVariant;
    final nome = arquivo.path.split('/').last;
    final tam = arquivo.existsSync() ? arquivo.lengthSync() : 0;

    return Card(
      child: ListTile(
        onTap: () => _verConteudo(context),
        leading: Icon(
          enviado ? Icons.cloud_done : Icons.description_outlined,
          color: enviado ? Theme.of(context).colorScheme.primary : null,
        ),
        title: Text(nome, style: const TextStyle(fontSize: 13)),
        subtitle: Text(
          '${_tamanho(tam)}${enviado ? "  ·  na base" : ""}  ·  toque para ver',
          style: TextStyle(fontSize: 12, color: fraco),
        ),
        trailing: ocupado
            ? const SizedBox(
                width: 20,
                height: 20,
                child: CircularProgressIndicator(strokeWidth: 2),
              )
            : IconButton(
                icon: Icon(
                  enviado ? Icons.refresh : Icons.cloud_upload_outlined,
                ),
                tooltip: enviado ? 'enviar de novo' : 'enviar para a base',
                onPressed: onEnviar,
              ),
      ),
    );
  }
}

class _Rodape extends StatelessWidget {
  final Color fraco;
  const _Rodape({required this.fraco});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 24),
      child: Text(
        'Os arquivos continuam salvos no celular após o envio.',
        textAlign: TextAlign.center,
        style: TextStyle(fontSize: 12, color: fraco),
      ),
    );
  }
}

String _tamanho(int b) {
  if (b < 1024) return '$b B';
  if (b < 1024 * 1024) return '${(b / 1024).toStringAsFixed(1)} KB';
  return '${(b / 1024 / 1024).toStringAsFixed(1)} MB';
}
