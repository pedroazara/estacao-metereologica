# Servidor e site

O servidor recebe as coletas do app, processa e guarda no banco
`data/estacao.db`. Ele também serve o **site** (pasta `web/`), onde ficam o mapa,
as camadas por sensor e o planejamento de área. Usa só a biblioteca padrão do
Python e SQLite; não precisa de MQTT.

Visão geral do caminho do dado: [docs/arquitetura.md](../../docs/arquitetura.md).

## Arquivos

| Arquivo ou pasta | Responsabilidade |
|---|---|
| `servidor_telemetria.py` | HTTP: recebe sessões (`POST /sync`), planos de área e serve o site |
| `processar_sessao.py` | JSONL para SQLite, seleção de sensores e associação com o GPS |
| `camadas.py` | Catálogo de grandezas, unidades, validação e estatísticas por camada |
| `planejamento.py` | Planos de área e cruzamento espacial com as medições |
| `web/` | O site: `index.html`, `painel.js`, `painel.css` e `assets/` (Leaflet, fontes, logos) |
| `testes/` | Testes do servidor (Python) e do site (`test_painel.js`), com dados sintéticos em `fixtures/` |
| `implantacao/` | `telemetria.service` (systemd no Raspberry) e `mosquitto-estacao.conf` (MQTT legado) |

## Rodar

Na raiz do repositório:

```bash
python3 software/servidor/servidor_telemetria.py --porta 8771
```

Abra <http://localhost:8771>. Os dados ficam em `data/` na raiz do repositório
(o servidor acha essa pasta sozinho, subindo dois níveis a partir deste arquivo).

Onde mais ele roda:

- Raspberry Pi como serviço: [docs/05-base-raspberry-pi.md](../../docs/05-base-raspberry-pi.md).
- Internet (alwaysdata), com HTTPS e chave `SKYLOG_TOKEN`: [docs/06-hospedagem.md](../../docs/06-hospedagem.md).
  O envio é feito com `bin/implantar-alwaysdata CONTA`.

## Testar

```bash
python3 -m unittest discover -s software/servidor/testes -v
node --test software/servidor/testes/test_painel.js
```

## Multicamadas

Cada grandeza tem uma camada própria no mapa, com origem e unidade explícitas.
A seleção vem do aplicativo do celular: o primeiro envelope `src=selecao`
registra `m.sensores`. Um sensor como o RS485 produz duas camadas, temperatura
e umidade. As sessões antigas sem essa seleção usam os campos presentes no
arquivo para identificar suas camadas. Valores ausentes não viram zero.

O som do celular possui camadas separadas em **dBFS** e **dB SPL estimado**;
a segunda exige calibração registrada. O ruído KY-038 continua identificado
como outra fonte, para compatibilidade com coletas antigas. As estatísticas
são médias aritméticas das leituras, não um cálculo acústico de Leq.
ENS160+AHT21 tem camadas próprias (eCO₂, TVOC, AQI, temperatura e umidade do
AHT21), separadas da temperatura e umidade do RS485.

O processador mantém a leitura anterior por até **5 segundos** ao associá-la
a um fix GPS. Sessões sem GPS conservam seleção, amostras e estatísticas,
mas não recebem pontos artificiais. As áreas planejadas cruzam os pontos do
mesmo dispositivo e oferecem as mesmas camadas presentes na coleta.

Ao iniciar, o servidor atualiza o esquema SQLite e reprocessa arquivos novos,
alterados ou de uma versão anterior do processador. A reconstrução cria uma
cópia do banco existente; os JSONL não são modificados pelo processador.
Também é possível executar na raiz:

```bash
python3 software/servidor/processar_sessao.py --reprocessar-pendentes data/sincronizadas
python3 -m unittest discover -s software/servidor/testes -v
node --test software/servidor/testes/test_painel.js
```

O conjunto sintético em `testes/fixtures/multicamadas.jsonl` cobre os sensores
do contrato atual, GPS, calibração sonora e valores ausentes. Ele serve para
testes; não corresponde a uma coleta real.
