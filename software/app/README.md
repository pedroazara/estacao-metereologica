# SkyLog — aplicativo Android

Aplicativo Flutter da estação meteorológica: permite escolher e conferir os sensores antes de gravar uma coleta. Combina os sensores do telefone com as leituras recebidas do ESP32 por Bluetooth LE. O nome exibido no aplicativo e no Android é **SkyLog**; o pacote Flutter continua `estacao_movel`.

Versão do pacote: **1.0.0+1**, Dart `^3.13.1`. Estado local e evidências:
[documentação de 10/10/2026](../../docs/versoes/2026-10-10-2cd5977-local/documentacao-tecnica.md).

## Identidade visual

O app usa a mesma identidade do painel da base: azul profundo `#122B5C`,
amarelo-sol `#F7C948` e fundo claro `#EEF1F6`. O modo escuro usa `#0B1730`
e acompanha a configuração do Android, sem uma configuração separada no app.
A marca em S aparece no início, no ícone e na abertura do aplicativo.
Space Mono está incluída no pacote para a marca e os valores numéricos;
não é necessário buscar fontes na internet.

O tema fica em `lib/tema/tema_skylog.dart`; a geometria da marca é mantida
em `lib/tema/logo_skylog.dart`, seguindo o SVG de `assets/marca`.
Os mapas usam percurso azul e posição amarela. O zoom chega a 22;
as imagens do mapa têm detalhe nativo até 19 e são ampliadas acima disso.

## Sensores definidos para a V1

O aplicativo, a gravação das coletas e a sincronização com a base estão
funcionais. Na configuração final, o telefone fornece localização e nível
sonoro; o ESP32 reúne os quatro módulos ambientais abaixo e transmite suas
leituras por Bluetooth:

| Medição | Origem definida | Situação no aplicativo |
| --- | --- | --- |
| Localização e percurso | GPS do telefone | Captura e gravação disponíveis |
| Nível sonoro | Microfone do telefone | Captura e gravação de níveis disponíveis; calibração descrita abaixo |
| Temperatura e umidade | Sensor ambiental RS485, ligado ao ESP32 | Recebimento por Bluetooth disponível |
| Luminosidade | GY-302 / BH1750, ligado ao ESP32 | Recebimento por Bluetooth disponível |
| Temperatura auxiliar | KY-028, ligado ao ESP32 | Recebimento por Bluetooth disponível |
| Qualidade do ar | ENS160, ligado ao ESP32 | Seleção, prévia e gravação de eCO₂ estimado, TVOC e AQI disponíveis |
| Temperatura e umidade do módulo de ar | AHT21, ligado ao ESP32 | Seleção, prévia e gravação independentes do RS485 |

O **WTGAHRS3-485** (GPS e movimento/IMU), o **KY-038** (som) e o
**KY-013** (temperatura auxiliar) foram retirados da configuração do projeto.
Os sensores que permanecem são externos à placa; seus footprints na PCB
representam somente os conectores.

O valor de eCO₂ do ENS160 é uma estimativa baseada nos gases detectados, não
uma medição direta de CO₂. O firmware principal envia o estado do ENS160 e
as leituras válidas por Bluetooth. A tela atual ainda oferece
**KY-013 e KY-038**, pois percorre todos os valores de `SensorId`; para a montagem
V1, deixe essas opções desmarcadas. Elas não foram removidas da implementação.

## Pastas neste computador

| Conteúdo | Local |
| --- | --- |
| Android Studio | `/home/pedro-henrique/.local/opt/android-studio` |
| Flutter SDK | `/home/pedro-henrique/sdk/flutter` |
| Android SDK | `/home/pedro-henrique/Android/Sdk` |
| Projeto a abrir | `/home/pedro-henrique/Documentos/projetos/estacao-metereologica/software/app` |

O aplicativo continua dentro do repositório, junto dos componentes da estação. Não é necessário copiar o projeto para dentro da instalação do Android Studio.

## Abrir e executar

1. No menu de aplicativos do Linux, abra **Skylog — Android Studio**. Desde 19/12/2026 o app fica em `software/app`; se o atalho (ou o comando `skylog-studio`) ainda abrir a pasta antiga `app`, atualize o caminho nele. Também é possível usar **Android Studio > Open** e selecionar a pasta `software/app` indicada acima.
2. Na primeira abertura, conclua as telas de boas-vindas, se aparecerem. Se o assistente pedir o Android SDK, use `/home/pedro-henrique/Android/Sdk`; o SDK já está instalado. Aguarde o carregamento do projeto. Os plugins Flutter e Dart já foram instalados. Se aparecer **Pub get**, clique para obter as dependências.
3. Selecione a configuração **Skylog** e um celular no seletor de dispositivos.
4. Clique no triângulo verde **Run**. A configuração compartilhada em `.run/Skylog.run.xml` executa `lib/main.dart`.

Se o Studio pedir o SDK Flutter, informe `/home/pedro-henrique/sdk/flutter`. O caminho do Android SDK fica em **Tools > SDK Manager**. Se a configuração não aparecer, crie-a em **Run > Edit Configurations > + > Flutter**, usando o nome `Skylog` e a entrada `lib/main.dart`. Para o trabalho diário com Flutter, abra `software/app`; a subpasta `android` isolada serve para trabalhar na integração nativa. [Documentação oficial do editor Flutter](https://docs.flutter.dev/tools/android-studio).

## Usar um celular por USB

1. No celular, ative as **Opções do desenvolvedor** e a **Depuração USB**. Em muitos aparelhos, as opções aparecem depois de tocar sete vezes em **Número da versão**, em **Sobre o telefone**.
2. Conecte um cabo USB que transfira dados, desbloqueie o celular e aceite a autorização de depuração mostrada na tela.
3. Selecione o aparelho no Android Studio e clique em **Run**.
4. Ao abrir o app, permita acesso à localização e aos dispositivos próximos/Bluetooth quando solicitado. Ligue a localização e o Bluetooth para testar a coleta completa.

Se o aparelho aparecer como `unauthorized`, falta aceitar a autorização no celular. Se houver `no permissions` no Linux, verifique as regras USB e o grupo de acesso seguindo a [configuração oficial de aparelhos físicos](https://developer.android.com/studio/run/device).

Para conferir a conexão pelo terminal do Studio:

```bash
/home/pedro-henrique/Android/Sdk/platform-tools/adb devices
```

## Emulador e estação real

Nenhum emulador foi instalado nesta preparação. Comece pelo celular USB, que também exige menos memória do computador. Se quiser configurar um emulador depois, use **Tools > Device Manager > Create Virtual Device**, escolha um telefone e baixe uma imagem Android compatível. A virtualização também precisa estar disponível. [Preparação Android para Flutter](https://docs.flutter.dev/platform-integration/android/setup).

O emulador é útil para telas, navegação, permissões e posições simuladas. Para conferir GPS em campo, dados ambientais e conexão com o ESP32, use o celular real. Versões atuais do emulador oferecem recursos de Bluetooth virtual, mas isso não garante acesso à estação física pelo Bluetooth do computador. [Recursos de rede do emulador](https://developer.android.com/studio/run/emulator-networking).

Neste projeto, a posição e o som vêm do telefone; temperatura/umidade RS485,
luminosidade GY-302, temperatura auxiliar KY-028 e qualidade do ar ENS160+AHT21
vêm da estação. Sem o ESP32 conectado, as telas de ajustes da
estação e os dados desses módulos ficam indisponíveis.
A busca pela estação ocorre automaticamente por UUID de serviço; o nome
padrão do firmware é `esp32-01`.
O firmware principal mantém a aquisição e publicação por Bluetooth mesmo
quando está no portal de configuração Wi-Fi. Não é necessário conectar a
estação a uma rede para conferir e registrar esses sensores no celular.

## Editar e ver o resultado

- As telas ficam em `lib/telas`; `lib/main.dart` monta o aplicativo e as abas.
- Depois de alterar uma tela com o app executando em modo de depuração, use **Hot Reload**, o botão com um raio, para aplicar mudanças preservando o estado atual.
- Alterações em `main()` ou na inicialização podem exigir **Hot Restart**. Mudanças em código Android, permissões ou Gradle exigem parar e executar novamente.
- Encerre uma coleta antes de reiniciar ou parar o app durante o desenvolvimento.

O hot reload não executa novamente `main()` nem `initState()`. [Como funciona o hot reload](https://docs.flutter.dev/tools/hot-reload).

## Conectar à base

Na aba **Coletas**, o campo **Endereço da base** aceita somente o nome ou IPv4, sem `http://`, caminho ou porta. Para nome de rede local ou IP, o app usa `http` na porta `8771`; para um domínio público (base hospedada), usa `https`. O botão **Chave de acesso** guarda a chave exigida pela base hospedada; veja o [guia de hospedagem](../../docs/06-hospedagem.md).

| Onde a base está rodando | Valor no campo |
| --- | --- |
| Raspberry Pi na mesma rede | `raspberrypi.local` ou o IP real do Raspberry Pi |
| Neste computador, acessada pelo emulador Android | `10.0.2.2` |
| Neste computador, acessada pelo celular na mesma rede | IP local deste computador, por exemplo `192.168.1.50` |

O IP da última linha é apenas um exemplo. Confirme o endereço real e se o servidor da base está em execução. Se `raspberrypi.local` não resolver, use o IP da base. O endereço `10.0.2.2` é o acesso especial do emulador ao computador; `localhost` dentro do app aponta para o próprio dispositivo. [Endereços de rede do emulador](https://developer.android.com/studio/run/emulator-networking-address).

Toque em **Salvar endereço** ou confirme com Enter/Concluído no teclado. Enviar uma coleta também salva uma alteração ainda não confirmada. O endereço é compartilhado pelo indicador da base, pelos planos e pela sincronização; a mudança passa a valer sem reiniciar o aplicativo. O campo avisa quando o formato é inválido ou o endereço não pode ser salvo.

O **Início** mostra duas conexões independentes: **Estação · Bluetooth**, com o estado da ligação ao ESP32, e **Base · Rede**, com o endereço consultado e a disponibilidade do servidor. A base é verificada ao abrir/retomar o app e periodicamente. Durante uma coleta, o início informa **Verificação pausada durante a coleta**; encerrar a coleta retoma a consulta.

O código consulta `http://<host>:8771/sessoes`, envia coletas para `/sync` e consulta planos em `/planos` e `/plano`. A base estar inacessível não impede a gravação local. A sincronização preserva os arquivos originais no telefone.

## Consultar planos

A aba **Planos** lista as áreas da estação identificada por Bluetooth. O identificador vem do status ou da configuração lida na conexão; o app consulta `/planos?dev=<identificador>` e `/plano/ativo?dev=<identificador>`, sem misturar planos de outras estações.

A lista é consultada ao abrir a aba e quando muda a estação, o endereço da base ou a conexão com a base é recuperada. Use **Atualizar planos** ou puxe a lista para baixo para tentar novamente, inclusive quando ela estiver vazia. Falha de conexão aparece como erro; **Nenhum plano para esta estação** significa que a base respondeu sem áreas para aquele identificador. Se o endereço mudou de rede, corrija-o em **Coletas**.

Toque no nome para ver a área no mapa. **Usar este plano** registra a escolha na base, compartilhada com o painel do Raspberry Pi. Durante a coleta, a atualização e a escolha de planos ficam pausadas. Criar ou editar áreas continua sendo feito no painel da base.

## Seleção, conferência e coleta

A navegação é **Início → Sensores → Mapa → Planos → Coletas**. O início mostra
as conexões da estação e da base, a quantidade de sensores escolhidos/prontos e os controles da
coleta. O botão **Selecionar sensores** abre a aba de conferência. A engrenagem
em Sensores abre os ajustes existentes da estação.

1. Escolha os sensores disponíveis: GPS e som do celular;
   temperatura/umidade RS485, luminosidade GY-302, temperatura KY-028,
   **Qualidade do ar** (ENS160) e **Temperatura e umidade AHT21** da estação.
   A escolha é salva localmente para a próxima abertura.
   KY-013 e KY-038 continuam selecionáveis no código atual; deixe-os desmarcados
   na montagem V1. WTGAHRS3 não fornece a posição usada nessa coleta.
2. Confira valores e estado em cada cartão. **Testar microfone** inicia a prévia
   de som, sem gravar uma sessão; o decibelímetro completo compartilha essa
   captura. Desmarcar o som encerra seu teste. As demais leituras são recebidas
   pelos serviços de GPS/Bluetooth já existentes.
3. **Iniciar coleta** exige ao menos um sensor e leitura recente de todos os
   escolhidos. GPS tem prazo de 5 s; som, 2 s; estação, o maior entre 5 s e três
   intervalos de publicação. Ausência de campo, valor inválido e `lux = -1`
   não viram zero; `lux = 0` é uma leitura válida. O estado confirma chegada de
   dados, não a calibração ou precisão física do sensor.
4. Durante a coleta, a escolha fica bloqueada. Somente sensores escolhidos
   entram no arquivo: GPS controla também o traçado; campos ambientais são
   filtrados por sensor; som do celular registra níveis, nunca áudio. A prévia
   anterior não entra na coleta. Ao encerrar, veja o arquivo em **Coletas**.

O primeiro envelope JSONL tem `src = selecao` e a lista imutável de IDs.
Os níveis do microfone usam `src = som_celular`, com `nivel_dbfs`,
`nivel_db_spl_estimado` (nulo sem calibração), estado de saturação/silêncio e
identificação do microfone. Esses registros seguem no arquivo sincronizado e
são preservados pela base. O painel oferece camadas distintas para som do
celular em dBFS, dB SPL estimado (quando calibrado) e o ruído legado do KY-038.
Sessões sem GPS são recebidas, mas geram zero pontos de mapa.
A seleção controla o aplicativo e não desliga
fisicamente os sensores da estação.

O ajuste **Enviar sensores da estação** controla o envio ambiental do ESP32
(`cfg.amb`) e vem ligado por padrão. Se estiver desligado, os cartões mostram
**Envio desativado**; use a engrenagem em Sensores para reativá-lo.

O ENS160 mostra **Aquecendo** (cerca de 3 minutos) ou **Inicializando**
(condicionamento inicial de até 1 hora) enquanto os valores ainda não podem
ser usados na coleta. O AHT21 pode ter leitura válida durante esse período.
Depois, a conferência exibe eCO₂ em ppm, TVOC em ppb e AQI de 1 a 5.
Falhas e ausência do sensor aparecem no cartão. Se o AHT21 não fornecer
compensação, a conferência do ENS160 informa essa condição.

Os IDs de seleção são `qualidadeArEns160` e `ambienteAht21`. Em `src = amb`,
os campos são `ens160_eco2`, `ens160_tvoc`, `ens160_aqi`, `aht21_temp` e
`aht21_umid`; não são confundidos com `temp`/`umid` do RS485. O registro
preserva `ens160_estado`, `ens160_valido`, `ens160_compensado` e valores
nulos em aquecimento/falha, para a base interromper a validade da leitura
anterior. As cinco grandezas têm camadas próprias no painel da base.

Se a captura do microfone for interrompida durante uma coleta que o inclui,
a sessão inteira é encerrada e os registros recebidos são preservados. Isso
inclui colocar o app em segundo plano ou bloquear o telefone. A conferência
aponta perda de sinal dos outros sensores durante a coleta.

## Decibelímetro do celular

Em **Sensores**, selecione **Som do celular**, toque em **Testar microfone**
ou abra o **Decibelímetro**. A permissão
de microfone é solicitada somente nessa ação. Esta ferramenta funciona sem o
ESP32 e sem a base, usando o microfone interno do Android.

- Mostra nível RMS a cada 100 ms, gráfico dos últimos 30 segundos, duração,
  mínimo, máximo e média energética da medição inteira. Mínimo/máximo são dos
  blocos RMS, não picos instantâneos. **Nova medição** zera essas estatísticas.
- Sem calibração, a unidade é **dBFS**, relativa à escala digital do microfone;
  valores negativos são normais. Não há conversão universal de dBFS para dB SPL.
  O piso numérico de −120 dBFS representa zero/potência muito baixa e não é
  apresentado como nível acústico calibrado.
- **Calibrar com referência** fica disponível após pelo menos 2 segundos de
  sinal válido, sem saturação. Compare sob som estável com uma referência de
  dB SPL sem ponderação A/C (ou referência tonal compatível), na mesma posição
  acústica, e informe a leitura. O ajuste é calculado a partir da média
  energética dos últimos 3 segundos e salvo somente para aquela rota, modo de
  captura e taxa de amostragem. A unidade passa a **dB SPL estimado**. Uma
  calibração por um ponto não corrige a resposta em frequência nem estabelece
  precisão ou certificação. Não há ponderação A/C ou classificação de risco.
- O processamento é local e o áudio PCM nunca é salvo nem enviado. Na
  conferência, os níveis ficam somente em memória; após iniciar uma coleta,
  os níveis são registrados no JSONL. A calibração persiste. Voltar do
  decibelímetro à aba Sensores mantém a captura compartilhada; bloquear o
  telefone ou colocar o app em segundo plano encerra o microfone.

A integração usa `AudioRecord`, mono PCM16 a 48 kHz (alternativa: 44,1 kHz),
remove a componente DC por bloco e calcula `10*log10(E[x²] - E[x]²)` com
amostras normalizadas pela escala de 16 bits. A média é ponderada pela duração
real dos blocos em energia linear. Usa `UNPROCESSED` quando o aparelho declara
suporte, com alternativa `VOICE_RECOGNITION`, conforme a
[orientação oficial do Android](https://developer.android.com/media/platform/mediarecorder).
Uma mudança de microfone durante a medição interrompe a captura; acessórios
externos não são usados silenciosamente com a calibração do microfone interno.

A validação automatizada cobre cálculo, calibração, silêncio/saturação,
permissões, cancelamento de início, mudança de rota e layout. A confirmação de
permissão real, resposta acústica e precisão exige teste no aparelho físico e
comparação com uma referência.

## Comandos úteis

O comando `skylog-studio` também abre o projeto. Os comandos `flutter`, `dart` e `adb` estão disponíveis em `/home/pedro-henrique/.local/bin`; os caminhos completos abaixo funcionam mesmo se um terminal antigo ainda não tiver atualizado seu ambiente.

Execute no terminal com a pasta `software/app` aberta:

```bash
cd /home/pedro-henrique/Documentos/projetos/estacao-metereologica/software/app
/home/pedro-henrique/sdk/flutter/bin/flutter doctor -v
/home/pedro-henrique/sdk/flutter/bin/flutter pub get
/home/pedro-henrique/sdk/flutter/bin/flutter devices
/home/pedro-henrique/sdk/flutter/bin/flutter run -t lib/main.dart
```

Para verificar o código e os testes existentes:

```bash
/home/pedro-henrique/sdk/flutter/bin/flutter analyze
/home/pedro-henrique/sdk/flutter/bin/flutter test
```

Para gerar um APK de desenvolvimento:

```bash
/home/pedro-henrique/sdk/flutter/bin/flutter build apk --debug
```

O APK fica em `build/app/outputs/flutter-apk/app-debug.apk` e serve para instalação local durante o desenvolvimento. O projeto usa assinatura de desenvolvimento também na configuração `release`; publicar na loja exige preparar a assinatura de distribuição.
