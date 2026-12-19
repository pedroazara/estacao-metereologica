# Glossário

Termos usados no SkyLog, em linguagem simples.

| Termo | O que é |
|---|---|
| **ADC** (conversor analógico-digital) | Parte do ESP32 que transforma uma tensão (por exemplo, 1,7 V) em um número. É assim que o KY-028 é lido. |
| **AQI** | Índice de qualidade do ar. No ENS160 vai de 1 (bom) a 5 (ruim). |
| **Baud** | Velocidade de uma ligação serial, em símbolos por segundo. 9600 baud ≈ 960 bytes por segundo. |
| **BLE** (Bluetooth Low Energy) | Bluetooth de baixo consumo. O ESP32 manda as leituras ao celular por BLE. |
| **Barramento** | Fios compartilhados por vários dispositivos, cada um com seu endereço. |
| **dBFS** | Nível sonoro digital, relativo ao máximo que o microfone registra. 0 dBFS é o máximo; valores normais são negativos. |
| **dB SPL** | Nível de pressão sonora, a unidade "de verdade" do som. Só é estimado quando o microfone foi calibrado. |
| **eCO₂** | CO₂ "equivalente": estimativa calculada pelo ENS160 a partir de outros gases. Não é medição real de CO₂. |
| **ESP32** | Microcontrolador com Wi-Fi e Bluetooth que lê os sensores da estação. |
| **Firmware** | Programa gravado no ESP32. No SkyLog fica em `firmware/painel_wifi/`. |
| **Footprint** | Desenho, no KiCad, das ilhas de cobre e furos onde um componente é soldado. |
| **GPIO** | Pino de uso geral do ESP32 (GPIO21, GPIO35...). |
| **I²C** | Ligação de dois fios (SDA e SCL) em que vários sensores dividem o mesmo par, cada um com seu endereço (ex.: `0x23`). |
| **JSONL** | Arquivo de texto com um registro JSON por linha. O app grava as coletas assim; se a coleta cair, as linhas já gravadas ficam salvas. |
| **KiCad** | Programa usado para desenhar o esquemático e a placa. |
| **Lux** | Unidade de iluminância. Sala iluminada ≈ 500 lux; sol direto > 100 000 lux. |
| **Modbus RTU** | Protocolo de pergunta e resposta usado por sensores industriais: o ESP32 pede "registrador X do endereço 1" e o sensor responde. |
| **MOX** | Sensor de gás de óxido metálico: placas aquecidas mudam de resistência na presença de gases. É o caso do ENS160. |
| **NTC** (termistor) | Resistor que diminui de resistência quando esquenta. Usado no KY-028. |
| **PCB** | Placa de circuito impresso. A do SkyLog está em `hardware/placa/`. |
| **ppb / ppm** | Partes por bilhão / por milhão: concentração de um gás no ar. |
| **Registrador** | "Gaveta" numerada dentro de um sensor Modbus onde fica um valor (ex.: `0x0000` = temperatura). |
| **RS485** | Ligação serial por dois fios (A e B) que manda o sinal como diferença de tensão entre eles. Aguenta cabos longos e ruído. |
| **SQLite** | Banco de dados num único arquivo. O servidor guarda tudo em `data/estacao.db`. |
| **TTL** | Nível de sinal serial "direto" do microcontrolador (3,3 V no ESP32). O conversor RS485/TTL traduz entre os dois. |
| **TVOC** | Total de compostos orgânicos voláteis no ar (álcool, solventes, etc.), em ppb. |
| **UART** | A porta serial do ESP32. O conversor RS485 usa a UART2 (GPIO16/17). |
