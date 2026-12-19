import 'dart:io';

import 'package:path_provider/path_provider.dart';

/// Traduz o host salvo no endereço real da base e guarda a chave de acesso.
///
/// O campo "Endereço da base" continua recebendo só um nome ou IP. Um nome de
/// rede local ou um IP é a base do Raspberry: http na porta 8771. Qualquer
/// outro nome é um domínio público, ou seja, a base hospedada: https na
/// porta padrão. Ver docs/06-hospedagem.md.
class EnderecoBase {
  static const portaLocal = 8771;

  static bool ehLocal(String host) {
    final h = host.trim().toLowerCase();
    if (InternetAddress.tryParse(h) != null) return true;
    if (!h.contains('.')) return true;
    return h.endsWith('.local') ||
        h.endsWith('.lan') ||
        h.endsWith('.internal') ||
        h.endsWith('.home.arpa');
  }

  /// `caminho` começa com '/' e pode trazer a consulta ('/planos?dev=x').
  static Uri uri(String host, String caminho, {int porta = portaLocal}) {
    final h = host.trim();
    return Uri.parse(
      ehLocal(h) ? 'http://$h:$porta$caminho' : 'https://$h$caminho',
    );
  }

  static String? _chave;

  static Future<File> _arquivo() async {
    final dir = await getApplicationDocumentsDirectory();
    return File('${dir.path}/chave_base.txt');
  }

  /// Chave que a base hospedada exige (SKYLOG_TOKEN). Vazia na rede local.
  static Future<String> carregarChave() async {
    final atual = _chave;
    if (atual != null) return atual;
    var lida = '';
    try {
      final f = await _arquivo();
      if (await f.exists()) lida = (await f.readAsString()).trim();
    } catch (_) {}
    return _chave = lida;
  }

  static Future<void> salvarChave(String chave) async {
    final nova = chave.trim();
    await (await _arquivo()).writeAsString(nova);
    _chave = nova;
  }

  /// Sem chave salva, o pedido segue como sempre foi.
  static void autorizar(HttpClientRequest req, String chave) {
    if (chave.isEmpty) return;
    req.headers.set(HttpHeaders.authorizationHeader, 'Bearer $chave');
  }
}
