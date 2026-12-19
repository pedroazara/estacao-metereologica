# Firmware ESP32 — SkyLog

O firmware principal fica em [`painel_wifi/`](painel_wifi/). Ele lê os sensores
da estação e envia as leituras ao app pelo Bluetooth (BLE). Também mantém um
painel web próprio e um portal para configurar o Wi-Fi.

Para entender o projeto inteiro, comece por
[docs/COMECE-AQUI.md](../docs/COMECE-AQUI.md). O que cada sensor faz está em
[docs/sensores.md](../docs/sensores.md).

## Sensores lidos hoje

Em uso na montagem V1: **sensor ambiental RS485** (temperatura e umidade),
**KY-028** (temperatura auxiliar), **ENS160+AHT21** (qualidade do ar) e
**GY-302/BH1750** (luz). GPS e som vêm do celular.

O firmware **ainda lê** WTGAHRS3, KY-013 e KY-038, que saíram do projeto, e
ainda usa `PINO_DE = 4` (o conversor automático pede `-1`). A limpeza está no
[roteiro para o futuro](../docs/roteiro-futuro.md).

## Arquivos do firmware principal

| Arquivo | Para quê |
|---|---|
| `painel_wifi.ino` | Programa principal: leitura dos sensores, BLE, portal Wi-Fi, painel web e MQTT |
| `ambiente_rs485.h/.cpp` | Driver Modbus do sensor ambiental RS485 |
| `qualidade_ar.h/.cpp` | Driver do ENS160 + AHT21 (I²C) |
| `bateria.h/.cpp` | Driver do MAX17048 (opcional, não usado por enquanto) |
| `ble_estacao.h/.cpp` | Serviço Bluetooth; os UUIDs têm espelho em `software/app/lib/ble/contrato.dart` |
| `wtgahrs3.h/.cpp` | Driver do WTGAHRS3 (legado; sai junto com a limpeza do roteiro) |

## Pastas

| Pasta | Para quê |
|---|---|
| [`painel_wifi/`](painel_wifi/) | Firmware principal |
| [`diagnosticos/`](diagnosticos/README.md) | Sketches para testar um sensor de cada vez na bancada |
| [`testes/`](testes/) | Teste automático do driver do ENS160, compilado no PC com `g++` |

O histórico da fase WTGAHRS3 (barramento compartilhado, escalonador, notas do
lado Python) está em [HISTORICO.md](HISTORICO.md).


## Ligações no ESP32

| Item | Função / ligação ao ESP32 |
|---|---|
| ESP32 DevKit (WROOM-32) | controlador dos quatro módulos externos |
| GY-302 / BH1750 | 3V3 e GND; SDA → GPIO21; SCL → GPIO22; ADDR → GND (I²C `0x23`) |
| KY-028 | 3V3 e GND; AO → GPIO35; DO sem ligação |
| ENS160 + AHT21 | 3V3 e GND; SDA → GPIO21; SCL → GPIO22; ENS160 em `0x52` ou `0x53`, AHT21 em `0x38` |
| Sensor ambiental RS485 | A/B → conversor RS485/TTL; endereço Modbus `0x01`, 9600 baud, 8N1 |
| MAX17048 (medidor de carga, opcional) | 3V3 e GND; SDA → GPIO21; SCL → GPIO22 (I²C `0x36`); CELL+/CELL− direto nos polos da 18650 do Wemos Battery Shield |
| Conversor RS485 / TTL V2 automático | entrada TXD ← GPIO17; saída RXD → GPIO16; alimentação de 5 V e GND comum, conforme o [módulo documentado](../hardware/placa/documentacao/conversor-rs485.md) |

```text
GY-302         ESP32                 KY-028
 VCC ───────── 3V3 ────────────────── VCC
 GND ───────── GND ────────────────── GND
 SDA ───────── GPIO21         GPIO35 ─ AO
 SCL ───────── GPIO22                  DO (sem ligação)
 ADDR ──────── GND

ENS160+AHT21
 VCC ───────── 3V3
 GND ───────── GND
 SDA ───────── GPIO21  (I²C compartilhado com o GY-302)
 SCL ───────── GPIO22

Sensor ambiental       Conversor RS485/TTL automático       ESP32
 A ─────────────────── A
 B ─────────────────── B
                       RXD (saída) ──────────────────────── GPIO16 (RX2)
                       TXD (entrada) ────────────────────── GPIO17 (TX2)
                       +5V / GND ────────────────────────── 5 V / GND
 VCC ───────────────── fonte do sensor, conforme sua especificação
 GND ───────────────── terra comum
```

O conversor automático documentado não expõe DE/RE: a configuração esperada
é **`PINO_DE = -1`**. O firmware ainda traz **`PINO_DE = 4`**, próprio da
configuração anterior com controle manual, e precisa ser alinhado ao módulo
usado. A compatibilidade elétrica do exemplar físico do conversor continua
sujeita às verificações registradas na sua documentação.

Os sensores ficam fora da placa. A placa de interface recebe as conexões do
GY-302, do KY-028, do sensor ambiental RS485 e do ENS160+AHT21. O conector do
KY-028 preserva DO mesmo sem uso no firmware. O módulo ENS160+AHT21 compartilha
SDA e SCL com o GY-302 e deve ser ligado conforme os rótulos do próprio módulo.

O divisor externo de **10 kΩ / 10 kΩ** pertencia à entrada do KY-038 e **não é
necessário na nova montagem**, pois esse módulo foi retirado. A configuração
vigente não especifica divisor externo para GY-302 ou KY-028, alimentados em
3,3 V. Isso não remove os resistores presentes nos próprios módulos: a
terminação e a polarização do conversor RS485 devem ser consideradas conforme
a [documentação do conversor](../hardware/placa/documentacao/conversor-rs485.md).


## Como abrir

Arduino IDE → *Arquivo ▸ Abrir* → o `.ino` dentro da pasta do sketch desejado.
Cada pasta tem o mesmo nome do seu sketch, como a IDE exige; arquivos `.h`/`.cpp`
ao lado são compilados junto automaticamente.

- Placa: **ESP32 Dev Module** (pacote *esp32* da Espressif, em *Gerenciador de Placas*)
- Monitor serial: **115200 baud**
- Para o `painel_wifi`: **Partition Scheme → "Huge APP (3MB No OTA/1MB SPIFFS)"**

O Modbus RTU (função 0x03, CRC16) está implementado no próprio driver. O
`painel_wifi` precisa de uma biblioteca externa: **PubSubClient**, pelo
Gerenciador de Bibliotecas. O BLE já vem no core da Espressif.

### Testar ENS160 + AHT21 no firmware principal

O driver `painel_wifi/qualidade_ar.h/.cpp` usa o `Wire` do ESP32 e compartilha
GPIO21 (SDA) / GPIO22 (SCL) com o BH1750. Ele procura o ENS160 em `0x53` e
`0x52`, e o AHT21 em `0x38`; não precisa instalar bibliotecas adicionais.
Use a alimentação indicada no próprio módulo e níveis I²C de 3,3 V.

1. Conecte o módulo com a placa desligada e grave `painel_wifi` com a partição
   **Huge APP**. Abra o monitor serial a **115200 baud**.
2. A saída identifica `ausente`, `aquecimento`, `inicializando`, `normal` ou
   `erro`, além de eCO₂ estimado (ppm), TVOC (ppb) e AQI-UBA (1–5).
3. No aplicativo, selecione **Qualidade do ar (ENS160)** e, se desejar,
   **Temperatura e umidade (AHT21)** antes de iniciar a coleta.

O ENS160 sinaliza aquecimento de cerca de 3 minutos e inicialização de até
cerca de 1 hora. Use o estado informado pelo sensor, sem presumir prontidão
pelo tempo decorrido. A serial mostra medidas provisórias identificadas;
BLE, MQTT e `/dados` enviam as três medidas como `null` enquanto não são
válidas. Leituras param de valer após 5 s sem atualização ou imediatamente
em erro. O AHT21 tem validade independente e atualiza a compensação de
umidade/temperatura do ENS160.

O pacote `amb` acrescenta `ens160_eco2`, `ens160_tvoc`, `ens160_aqi`,
`ens160_estado`, `ens160_valido`, `ens160_compensado`, `aht21_temp` e
`aht21_umid`. A seleção no app e as camadas da base distinguem esses sensores
do ambiental RS485. eCO₂ continua sendo uma **estimativa**, não uma leitura
direta de CO₂.

O teste do driver com barramento simulado pode ser executado a partir da raiz:

```bash
g++ -std=c++11 -Wall -Wextra -Werror -I firmware/testes/fakes -I firmware/painel_wifi firmware/testes/test_qualidade_ar.cpp firmware/painel_wifi/qualidade_ar.cpp -o /tmp/test_qualidade_ar
/tmp/test_qualidade_ar
```

Ele cobre estados, faixas, expiração, recuperação, CRC, prazo de conversão e
transbordamento de `millis()`. A comunicação física deve ser conferida na serial.

### O esquema de partição não é opcional no `painel_wifi`

Medido com `arduino-cli` no core esp32 3.3.11:

| | flash | do limite padrão |
|---|---|---|
| sem BLE | 999.808 B | 76% |
| **com BLE** | **1.751.199 B** | **134% — não cabe** |

A pilha BLE custa ~730 KB. Com a partição padrão (1.310.720 B para a aplicação)
o upload **falha**; com `huge_app` (3.145.728 B) o sketch fica em 55%. A RAM não
é problema: 20%, com 261 KB livres, mesmo com Wi-Fi e BLE no ar juntos.

O custo de `huge_app` é ficar sem partição de OTA — que este projeto não usa.

Pela linha de comando:

```bash
arduino-cli compile --fqbn esp32:esp32:esp32:PartitionScheme=huge_app firmware/painel_wifi
```


## Painel Wi-Fi e portal de configuração

As funções abaixo descrevem recursos preservados da bancada anterior. O GPS
mostrado nesse painel e as rotinas de GPS/IMU estão ligados ao WTGAHRS3 e não
representam a coleta da V1 pelo telefone.

O ESP32 conecta na sua rede (roteador ou hotspot do celular) e serve o painel
nela. Na primeira vez — ou se a rede salva não for encontrada — ele sobe um
ponto de acesso temporário só para configuração:

| | |
|---|---|
| rede | `EstacaoMeteorologica-Config` |
| senha | consulte `AP_CONFIG_SENHA` no sketch; não confundir com a senha da rede salva |
| página | `http://192.168.4.1` |

Conecte nessa rede, escolha o Wi-Fi de verdade numa lista (varredura ao vivo)
ou digite o nome manualmente, informe a senha e salve. O ESP32 grava a
credencial em memória não volátil (`Preferences`, sobrevive a queda de
energia) e reinicia direto na rede escolhida. Se a conexão falhar — rede fora
do ar, senha errada —, ele volta sozinho para o modo de configuração, então
não fica inacessível.

Depois de configurado, o painel fica em `http://estacao.local` (mDNS) ou no IP
que aparece no monitor serial. Um botão "trocar rede Wi-Fi" no rodapé da
própria página apaga a credencial salva e reinicia no modo de configuração,
sem precisar regravar o firmware.

Um servidor DNS responde tudo para o próprio ESP32 **só durante a
configuração**, então na maioria dos celulares a página do portal abre sozinha
ao conectar (o aviso de "faça login na rede"). Até 8 aparelhos ao mesmo tempo
no portal.

A página do painel busca `/dados` (JSON) a cada 2 s e mostra temperatura,
umidade (mínimo/máximo da sessão, gráfico dos últimos 6 minutos) e posição GPS
(fix, lat/lon, altitude, velocidade, satélites, HDOP) com um rastro relativo
em metros desde o primeiro fix — não é um mapa de ruas, só um canvas com o
trajeto. Um mapa de verdade fica viável agora que o ESP32 tem internet via
roteador (o navegador busca os tiles direto, sem o ESP32 mediar), mas ainda
não está implementado — ver `docs/04-telemetria.md`.

O escalonador distribui as leituras Modbus em slots, e o servidor entrega o
último valor em cache. As transações incluem esperas e timeout; portanto não há
garantia de `loop()` sem bloqueio. A aquisição e a publicação BLE também rodam no modo de configuração Wi-Fi.
A ausência de resposta do RS485 não impede o envio dos demais sensores;
temperatura e umidade RS485 ficam `null` nesse caso. No portal, `/painel`
e `/dados` permitem acompanhar o sensor sem configurar uma rede.

Ajuste rede e senha no topo de
[`painel_wifi.ino`](painel_wifi/painel_wifi.ino) — a senha precisa ter no mínimo
8 caracteres.

O sketch de diagnóstico compila tanto em **ESP32** (usa `Serial2`, pinos 16/17)
quanto em **Arduino Uno/Nano** (usa `SoftwareSerial` nos pinos 10/11) — ele
detecta a placa sozinho pelo `#if defined(ESP32)`.


## Sensor ambiental RS485: mapa de registradores

### Temperatura e umidade confirmadas

O anúncio não publica o mapa de registradores e o produto vem em 4 variantes
("Type 1–4") com conjuntos de sensores diferentes, então o sketch **descobre**
em vez de supor. Ele imprime cada registrador como bruto, ÷10, ÷100 e na
codificação de negativo por offset 10000, para você identificar visualmente qual
coluna é temperatura.

### Mapa confirmado na bancada (14/08/2026, unidade "Type 2")

Endereço Modbus **1**, **9600 8N1**, função **`0x03`** (holding registers):

| Registrador | Grandeza | Conversão |
|---|---|---|
| `0x0000` | temperatura | ÷10 → °C (int16 com sinal) |
| `0x0001` | umidade | ÷10 → %RH |
| `0x0002`–`0x000F` | existem, leem sempre 0 | — |
| `0x0010` em diante | não respondem | — |

A função `0x04` (input registers) não devolve nada neste sensor.

Primeira leitura real: **23,0 °C** e **55,7 %RH**, estáveis por ~70 s com deriva
fisicamente coerente (23,2 → 22,9 °C enquanto a umidade caía de 58,6 % para
56,0 %).

> A hipótese inicial vinha do protocolo da família "N em 1"
> ([modbus.cn](https://www.modbus.cn/25909.html)), que põe eCO2 em `0x0000`,
> TVOC em `0x0001` e temperatura ÷100 em `0x0005`. **O despejo bruto derrubou
> ela**: os dois únicos registradores com dado são temperatura e umidade, em
> décimos. Foi exatamente para isso que o despejo existia.

### Varredura larga: não há pressão neste sensor

O sketch [`varredura_registradores/`](diagnosticos/varredura_registradores/) percorreu
`0x0000`–`0x01FF` registrador a registrador, nas funções `0x03` e `0x04`
(14/08/2026):

| Faixa | Resultado |
|---|---|
| `0x0000`–`0x000F` | existem; só `0x0000` (temperatura) e `0x0001` (umidade) têm dado |
| `0x0060`–`0x006F`, `0x00C0`–`0x00DF`, `0x0100`–`0x010F` | existem, com valores não-zero em alguns |
| todo o resto até `0x01FF` | mudo |
| função `0x04`, faixa inteira | mudo nos 512 endereços |

Os valores fora de `0x0000`/`0x0001` **não são medições**: os blocos `0x0160` e
`0x01C0` espelham `0x0060` e `0x00C0`, e nas duas leituras — separadas por ~28 s
dentro da mesma varredura — os sete valores vieram **byte a byte idênticos**
(`31, 17952, 1539, 19957, 20224, 50, 19789`). Grandeza física medida flutua;
configuração não. `0x0064 = 1` e `0x0065 = 3` casam com endereço Modbus 1 e o
índice de 9600 baud, o que reforça a leitura de que é o bloco de configuração.

> **Conclusão: esta unidade mede apenas temperatura e umidade.** Não há pressão,
> TVOC nem eCO2 em lugar nenhum do espaço de endereços. O anúncio lista as cinco
> grandezas para a família; o "Type 2" é a variante de dois sensores.
>
> **Consequência para o projeto:** a pressão atmosférica não integra a V1.
> O **BME280** foi uma possibilidade de expansão estudada; não integra a
> configuração vigente de quatro módulos. O WTGAHRS3 retirado também não
> fornecia essa medição (`0x45` lia 0 Pa).


## Nível da bateria (MAX17048)

> O MAX17048 não está na placa V1 e não está sendo usado por enquanto. O driver
> continua no firmware; ver [roteiro para o futuro](../docs/roteiro-futuro.md).

Adicionado em **01/11/2026**. O driver fica em `painel_wifi/bateria.h/.cpp` e
não exige bibliotecas externas. O módulo lê a célula a cada 5 s e informa
`bat_pct` (0–100 %), `bat_v` (V da célula) e `bat_taxa` (%/h; negativa ao
descarregar) no `status` do BLE e na rota `/dados`. O aplicativo mostra a carga
no início, junto da conexão da estação, e destaca a bateria baixa abaixo de 15 %.
Sem o módulo, os campos saem como `null` e o restante do firmware segue normal.
O GND do MAX17048 deve ser comum ao do ESP32. Logo após conectar a célula, a
estimativa pode levar alguns minutos para se estabilizar.
