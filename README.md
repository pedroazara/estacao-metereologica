# SkyLog — Estação Meteorológica Móvel

O SkyLog é uma estação meteorológica portátil, levada em caminhadas. Um ESP32
lê sensores de temperatura, umidade, qualidade do ar e luz e envia as leituras
por Bluetooth a um app Android. O celular acrescenta a posição (GPS) e o nível
de som, grava a coleta e depois a envia a um servidor, que mostra os dados num
mapa no site.

**Chegou agora? Leia [docs/COMECE-AQUI.md](docs/COMECE-AQUI.md).**

```text
Sensores ── ESP32 ──Bluetooth──► App Android ──► Servidor ──► Site (mapa e camadas)
                                 + GPS e som do celular
```

## Estrutura do repositório

| Pasta | Conteúdo |
|---|---|
| [`hardware/`](hardware/README.md) | Placa de circuito (KiCad 10), bibliotecas e arquivos de fabricação |
| [`firmware/`](firmware/README.md) | Programa do ESP32 (`painel_wifi/`), sketches de diagnóstico e teste do driver do ENS160 |
| [`software/`](software/README.md) | App Android (`app/`), servidor com o site (`servidor/`) e scripts de bancada (`bancada/`) |
| [`docs/`](docs/README.md) | Documentação: guia de entrada, sensores, arquitetura, glossário, roteiro, implantação |
| `data/` | Banco SQLite e coletas locais (quase tudo fora do git) |
| [`ferramentas/`](ferramentas/README.md) | Painel da CNC da oficina e verificação da estrutura do repositório |
| `bin/` | `implantar-alwaysdata`, que envia o servidor para a hospedagem |

## Sensores em uso

| Origem | Sensor | Mede |
|---|---|---|
| Estação | Sensor ambiental RS485 | Temperatura e umidade |
| Estação | KY-028 | Temperatura auxiliar |
| Estação | ENS160 + AHT21 | Qualidade do ar (TVOC, eCO₂ estimado, AQI) e temperatura/umidade |
| Estação | GY-302 / BH1750 | Luminosidade (lux) |
| Celular | GPS | Posição, trajeto, velocidade e rumo |
| Celular | Microfone | Nível sonoro, sem gravar áudio |

Como cada um funciona e o que ainda está no código sem uso:
[docs/sensores.md](docs/sensores.md).

## Rodar o servidor e o site

```bash
python3 software/servidor/servidor_telemetria.py --porta 8771
```

Abra <http://localhost:8771>. Testes e outros comandos:
[docs/COMECE-AQUI.md](docs/COMECE-AQUI.md#rodar-os-testes).

## Estado do projeto

O app, o servidor e o site funcionam e têm testes. O firmware lê os quatro
sensores da V1, mas ainda carrega rotinas de sensores retirados. A placa está
em desenho no KiCad e ainda não foi fabricada; a caixa vem depois da montagem.
O que falta está no [roteiro para o futuro](docs/roteiro-futuro.md).
