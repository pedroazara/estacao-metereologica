# Arquitetura: o caminho do dado

O SkyLog tem quatro partes: a **estação** (ESP32 com sensores), o **app**
Android, o **servidor** e o **site**. A estação mede o ambiente, o celular
acrescenta posição e som, e o servidor organiza tudo para o site mostrar.

```text
 Sensores ── ESP32 (firmware) ──Bluetooth BLE──► App Android ──HTTP POST /sync──► Servidor ──► data/estacao.db
                                                  + GPS do celular                   │
                                                  + microfone                        ▼
                                                  grava JSONL no celular        Site (mapa, camadas,
                                                                                 planejamento de área)
```

| Parte | Onde está | Faz o quê |
|---|---|---|
| Estação | `firmware/painel_wifi/` + `hardware/placa/` | Lê os sensores e publica por Bluetooth |
| App | `software/app/` | Conecta na estação, junta GPS e som, grava a coleta e sincroniza |
| Servidor | `software/servidor/` | Recebe as coletas, processa e guarda no SQLite |
| Site | `software/servidor/web/` | Mostra sessões, trajetos, camadas por sensor e planos de área |

## 1. Estação → app (Bluetooth)

O ESP32 anuncia o serviço BLE `e5710000-b100-4a1e-9d2f-7c3a5b8e1f40`. As
características principais são:

| Característica | Conteúdo |
|---|---|
| `status` | Estado da estação (inclui bateria, quando houver) |
| `amb` | Leituras ambientais, cerca de 1 vez por segundo |
| `cfg` | Ajustes enviados pelo app (por exemplo, ligar ou desligar o envio ambiental) |
| `loc` | O app escreve aqui a própria posição GPS |
| `pos`, `imu` | Legados da fase WTGAHRS3 |

Os UUIDs ficam em dois lugares que precisam ser iguais:
`firmware/painel_wifi/ble_estacao.h` e `software/app/lib/ble/contrato.dart`.
O app pede MTU de 517 bytes logo ao conectar; sem isso as mensagens chegam cortadas.

Exemplo de pacote `amb` (JSON):

```json
{"seq":800,"temp":24.2,"umid":64.0,"t28":24.8,"lux":720.0,
 "ens160_estado":"normal","ens160_valido":true,"ens160_compensado":true,
 "ens160_eco2":612,"ens160_tvoc":95,"ens160_aqi":2,
 "aht21_temp":24.6,"aht21_umid":61.8}
```

`temp`/`umid` são do sensor RS485, `t28` do KY-028, `lux` do BH1750.
`null` significa leitura inválida ou ausente; nunca vira zero.
(`db` e `t13` ainda aparecem, vindos do KY-038 e KY-013, até a limpeza prevista no
[roteiro](roteiro-futuro.md).)

## 2. App → arquivo JSONL

Cada coleta vira um arquivo `.jsonl` no celular, uma linha por registro:

```json
{"src":"selecao","ts_app":"2026-10-14T09:10:00.000","m":{"sensores":["gpsCelular","somCelular","ambienteRs485"]}}
{"src":"gps","ts_app":"2026-10-14T09:10:00.000","m":{"lat":-23.587175,"lon":-46.65768,"precisao":4.1,"vel":0.0,"rumo":90.0}}
{"src":"amb","ts_app":"2026-10-14T09:10:00.050","m":{"seq":800,"temp":24.2,"umid":64.0,"lux":720.0}}
{"src":"som_celular","ts_app":"2026-10-14T09:10:00.100","m":{"nivel_dbfs":-37.76,"nivel_db_spl_estimado":null}}
```

- `src`: de onde veio o registro (`selecao`, `gps`, `amb`, `som_celular`).
- `ts_app`: horário do celular no momento do registro.
- `m`: os valores.
- A primeira linha (`selecao`) diz quais sensores a pessoa escolheu.

A coleta não depende de internet: o arquivo fica no celular até ser enviado.

## 3. App → servidor

O app envia o arquivo com `POST /sync`. O servidor guarda o JSONL original em
`data/sincronizadas/<dispositivo>/` e processa as linhas para o banco
`data/estacao.db` (SQLite). Fora da rede local, o servidor exige uma chave de
acesso (`SKYLOG_TOKEN`); ver [hospedagem](06-hospedagem.md).

O processamento (`processar_sessao.py` e `camadas.py`):

- cria uma **camada por grandeza** (temperatura RS485, umidade RS485, lux, eCO₂...);
- associa cada leitura ao ponto de GPS mais próximo no tempo, até 5 segundos;
- nunca inventa valores: campo ausente continua ausente.

## 4. Servidor → site

O site (`software/servidor/web/`) é servido pelo próprio servidor. Ele mostra:

- a lista de sessões e o trajeto de cada uma no mapa (Leaflet);
- uma camada por sensor, com unidade e estatísticas;
- planos de área: desenhar uma área e cruzar com as medições feitas dentro dela.

## Onde o servidor roda

- **No seu PC**, para desenvolver: `python3 software/servidor/servidor_telemetria.py --porta 8771`.
- **No Raspberry Pi**, como serviço: ver [base Raspberry Pi](05-base-raspberry-pi.md).
- **Na internet (alwaysdata)**: ver [hospedagem](06-hospedagem.md).

O documento [04-telemetria.md](04-telemetria.md) guarda o histórico das
decisões, incluindo a fase com MQTT e Kalman.
