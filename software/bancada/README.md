# Bancada

Scripts que rodam no PC, fora da estação.

| Arquivo | Para quê |
|---|---|
| `uws_sdth.py` | Lê a mini estação ultrassônica UWS-SDTH por um adaptador USB-RS485 |
| `painel_uws.py` + `uws.html` | Painel web local da UWS-SDTH, com gravação diária em CSV |
| `calibrar_ky028.py` | Calcula as constantes de calibração do KY-028 a partir de pontos medidos |

Instale a dependência na raiz do repositório:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Calibração do KY-028

Colete pares (leitura do ADC, temperatura de referência) com
`firmware/diagnosticos/teste_ky028/` e rode, por exemplo:

```bash
python3 software/bancada/calibrar_ky028.py --ponto 502 23.0 --ponto 1800 34.5
```

Copie as constantes geradas para `KY028_CAL_A/B` em `firmware/painel_wifi/painel_wifi.ino`.

## Mini estação ultrassônica (UWS-SDTH, RS485 direto no PC)

`uws_sdth.py` lê a estação Halisense UWS-SDTH* por um adaptador USB-RS485
(`/dev/ttyUSB0`). Confirmado na bancada em 23/11/2026: **4800 baud 8N1,
endereço 1**, registradores 0x01F4..0x0201 (mapa e escalas no cabeçalho do
script). Fios: marrom +10..30 V, preto GND, amarelo A+, azul B-.

```bash
python3 software/bancada/uws_sdth.py                 # monitor a cada 2 s
python3 software/bancada/uws_sdth.py --csv uws.csv   # grava em CSV
python3 software/bancada/uws_sdth.py --procurar      # se baud/endereço mudarem
python3 software/bancada/painel_uws.py               # painel em http://localhost:8950
```

O painel (`painel_uws.py` + `uws.html`) lê o sensor a cada segundo, grava
em `data/uws/AAAA-MM-DD.csv` (fora do git) e mostra valores ao vivo, bússola
do vento e gráficos de 5 min a 24 h, com download do CSV de cada dia. Como a
porta serial só abre em um programa por vez, feche o painel antes de usar o
`uws_sdth.py`. `--sem-sensor` mostra só o que já foi gravado.

Manuais em `docs/datasheets/`: o do vendedor (só nomes dos registradores) e o
do Renke RS-FSXCS-N01-3, de onde vêm endereços e escalas. O script só lê.
