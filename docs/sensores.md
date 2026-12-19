# Sensores do SkyLog

Este guia explica o que cada sensor mede, como ele funciona e se está em uso.
Termos técnicos estão explicados no [glossário](glossario.md).
Estado conferido em 19/12/2026 no firmware (`firmware/painel_wifi/`), no
esquemático da placa (`hardware/placa/projetos/desenvolvimento/`) e no app.

## Resumo

| Sensor | O que mede | Firmware lê? | Está na placa V1? | Situação |
|---|---|---|---|---|
| Sensor ambiental RS485 ("Type 2") | Temperatura e umidade | Sim | Sim | **Em uso** |
| KY-028 | Temperatura auxiliar | Sim | Sim | **Em uso** |
| ENS160 + AHT21 | Qualidade do ar (TVOC, eCO₂ estimado, AQI) + temperatura e umidade | Sim | Sim | **Em uso** |
| GY-302 / BH1750 | Luminosidade (lux) | Sim | Sim | **Em uso** |
| GPS do celular | Posição, velocidade, rumo | (no app) | — | **Em uso** |
| Microfone do celular | Nível sonoro (dBFS e dB SPL estimado) | (no app) | — | **Em uso** |
| MAX17048 | Carga da bateria | Sim (opcional) | Não | Não usado por enquanto |
| WTGAHRS3-485 | GPS + IMU | Sim, ainda | Não | Abandonado, ainda no código |
| KY-013 | Temperatura auxiliar | Sim, ainda | Não | Abandonado, ainda no código e no app |
| KY-038 | Ruído (microfone) | Sim, ainda | Não | Abandonado, ainda no código e no app |
| UWS-SDTH (Halisense) | Vento, temperatura, umidade, pressão e outros | Não (lida pelo PC) | Não | Bancada; papel a definir |
| WT901C485 | IMU com magnetômetro | Não | Não | Abandonado |
| BME280 | Pressão | Não | Não | Só estudado |

A retirada do que ainda está "no código" está no [roteiro para o futuro](roteiro-futuro.md).

## Ligações no ESP32

| Sensor | Ligação | Endereço / pino |
|---|---|---|
| Sensor ambiental RS485 | Conversor RS485/TTL: TXD ← GPIO17, RXD → GPIO16 | Modbus endereço 1, 9600 baud, 8N1 |
| KY-028 | AO → GPIO35 (DO sem ligação), 3V3 e GND | entrada analógica |
| ENS160 + AHT21 | SDA → GPIO21, SCL → GPIO22, 3V3 e GND | I²C `0x52`/`0x53` (ENS160), `0x38` (AHT21) |
| GY-302 / BH1750 | SDA → GPIO21, SCL → GPIO22, 3V3, GND; ADDR → GND | I²C `0x23` |

ENS160+AHT21 e BH1750 dividem o mesmo barramento I²C (os mesmos dois fios).

## Sensores em uso na estação

### Sensor ambiental RS485 (temperatura e umidade)

- **Mede:** temperatura do ar (°C) e umidade relativa (%RH).
- **Como funciona:** é um sensor industrial com eletrônica própria. Ele mede,
  converte para número e responde quando é perguntado, usando o protocolo
  **Modbus RTU** sobre **RS485**. O ESP32 não fala RS485 diretamente, então um
  conversor RS485/TTL faz a tradução para a serial do ESP32.
- **Registradores confirmados na bancada (14/08/2026):** `0x0000` = temperatura
  ÷10 (com sinal), `0x0001` = umidade ÷10. Esta unidade não mede pressão, TVOC
  nem CO₂, apesar do anúncio.
- **Código:** `firmware/painel_wifi/ambiente_rs485.h/.cpp`. Diagnóstico:
  `firmware/diagnosticos/teste_sensor_ambiental/`.
- **Atenção:** o firmware ainda usa `PINO_DE = 4`; o conversor automático pede `-1`.

### KY-028 (temperatura auxiliar)

- **Mede:** temperatura, como segunda referência.
- **Como funciona:** é um **termistor NTC**, um resistor cuja resistência cai
  quando esquenta. O módulo forma um divisor de tensão e o ESP32 lê essa tensão
  pela entrada analógica. O firmware converte tensão em temperatura com as
  constantes `KY028_CAL_A/B`, geradas por `software/bancada/calibrar_ky028.py`.
- **Limitação:** a entrada analógica do ESP32 tem ruído e não é linear; use o
  KY-028 como auxiliar, não como referência.
- **Diagnóstico:** `firmware/diagnosticos/teste_ky028/`.

### ENS160 + AHT21 (qualidade do ar)

Dois chips na mesma plaquinha.

- **ENS160:** sensor de gás do tipo **MOX** (óxido metálico). Pequenas placas
  aquecidas mudam de resistência na presença de gases orgânicos voláteis
  (álcool, solventes, respiração). O chip entrega:
  - **TVOC** em ppb (compostos orgânicos voláteis totais);
  - **eCO₂** em ppm, que é uma **estimativa** a partir dos gases detectados,
    não uma medição real de CO₂;
  - **AQI-UBA**, índice de 1 (bom) a 5 (ruim).

  Precisa de cerca de 3 minutos de aquecimento e até cerca de 1 hora de
  estabilização inicial. Enquanto o sensor diz que a leitura não vale, o
  firmware envia `null`.
- **AHT21:** sensor digital de temperatura e umidade. Compensa o ENS160, que
  é sensível ao clima, e também é gravado como leitura própria.
- **Código:** `firmware/painel_wifi/qualidade_ar.h/.cpp`, com teste em
  `firmware/testes/`. Diagnóstico: `firmware/diagnosticos/teste_ens160_aht21/`.

### GY-302 / BH1750 (luminosidade)

- **Mede:** iluminância em lux.
- **Como funciona:** um fotodiodo com resposta parecida com a do olho humano e
  um conversor digital no próprio chip, que já entrega o valor em lux.
- **Atenção em campo:** no modo usado, o BH1750 satura por volta de 55 mil a
  65 mil lux. Sol direto passa de 100 mil lux, então em dia de sol forte a
  leitura pode "bater no teto". `lux = -1` significa sem leitura; `lux = 0` é
  escuro de verdade.

## Recursos do celular

- **GPS:** posição, trajeto, velocidade e rumo.
- **Microfone:** o app calcula o nível sonoro sem gravar áudio. Gera **dBFS**
  (nível digital relativo ao máximo do microfone) e **dB SPL estimado**, este
  só quando há calibração registrada.

## Bateria

O **MAX17048** é um medidor de carga que lê a célula 18650 e estima a carga
(%) e a taxa de descarga (%/h). O driver está em
`firmware/painel_wifi/bateria.h/.cpp` e, sem o módulo, os campos saem `null`.
Ele não está na placa e não está sendo usado por enquanto.

## Abandonados, mas ainda no código

- **WTGAHRS3-485 (WitMotion):** GPS + IMU no barramento RS485 (endereço
  `0x50`). Foi a base da fase com filtro de Kalman. O GPS do celular o
  substituiu. O escalonador de "slots" de 100 ms do firmware existe por causa
  dele. O histórico está em [firmware/HISTORICO.md](../firmware/HISTORICO.md).
- **KY-013:** termistor NTC analógico, igual em princípio ao KY-028 (GPIO39).
- **KY-038:** microfone de eletreto com amplificador (GPIO32, via divisor
  10k/10k). O microfone do celular o substituiu.

## Sensores de bancada (fora da estação)

- **UWS-SDTH (Halisense):** mini estação meteorológica ultrassônica. Mede o
  vento pelo tempo que pulsos de ultrassom levam entre transdutores, sem partes
  móveis, e informa também temperatura, umidade e pressão (e, conforme a
  variante, ruído, PM2.5/PM10, luz e chuva). Fala Modbus RTU em RS485 a 4800
  baud, com alimentação de 10 a 30 V, e é lida direto no PC por um adaptador
  USB-RS485. Scripts em [software/bancada/](../software/bancada/README.md);
  gravações em `data/uws/` (fora do git). Papel no projeto ainda a definir.
- **WT901C485:** IMU da WitMotion com magnetômetro, testada em 08/2026. Abandonada.
- **BME280:** sensor de pressão estudado como expansão; não integrado.

## Datasheets

PDFs em `docs/datasheets/` (fora do git, baixados localmente).
