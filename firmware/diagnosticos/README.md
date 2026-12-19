# Diagnósticos de bancada

Sketches pequenos para testar **um sensor de cada vez**, antes de ligar tudo
no firmware principal. Cada pasta tem o mesmo nome do seu `.ino`, como a
Arduino IDE exige. Abra o `.ino` pela IDE (*Arquivo ▸ Abrir*), escolha a placa
*ESP32 Dev Module* e use o monitor serial a 115200 baud.

| Sketch | Quando usar |
|---|---|
| [`teste_ens160_aht21/`](teste_ens160_aht21/) | Conferir o módulo de qualidade do ar: varredura I²C, temperatura, umidade, eCO₂, TVOC e AQI. Instruções no início do sketch. |
| [`teste_ky028/`](teste_ky028/) | Ler o termistor KY-028 sozinho e coletar pontos para a calibração (`software/bancada/calibrar_ky028.py`). |
| [`teste_sensor_ambiental/`](teste_sensor_ambiental/) | O sensor RS485 não responde? Varre baud e endereço, despeja os registradores e mostra as escalas possíveis. Compila também em Arduino Uno/Nano. |
| [`varredura_registradores/`](varredura_registradores/) | Procura grandezas escondidas num sensor Modbus, de `0x0000` a `0x01FF`, nas funções `0x03` e `0x04`. |

O que foi descoberto com eles está em [firmware/README.md](../README.md) e em
[docs/sensores.md](../../docs/sensores.md).
