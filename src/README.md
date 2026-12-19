# Base e utilitários Python

O caminho atual da coleta utiliza estes módulos e arquivos:

| Módulo | Responsabilidade |
|---|---|
| `servidor_telemetria.py` | HTTP, recepção de sessões e site |
| `processar_sessao.py` | JSONL para SQLite, seleção de sensores e associação temporal com GPS |
| `camadas.py` | Catálogo de grandezas, unidades, validação e estatísticas por camada |
| `planejamento.py` | Planos e cruzamento espacial com medições |
| `web/` | Interface do painel: sessões, camadas e planejamento de área |

Na raiz do projeto: `python3 src/servidor_telemetria.py --porta 8771`.
Para rodar fora da rede local, com chave de acesso e HTTPS, veja o
[guia de hospedagem](../docs/06-hospedagem.md).
A base atual não depende de MQTT nem executa Kalman. O
[guia da base](../docs/05-base-raspberry-pi.md#painel-multicamadas--14102026)
descreve a operação atual; o
[documento técnico de 10/10/2026](../docs/versoes/2026-10-10-2cd5977-local/documentacao-tecnica.md)
preserva o estado daquela revisão.
`calibrar_ky028.py` atende a temperatura auxiliar da montagem prevista.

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
ENS160+AHT21 ainda depende de integração no firmware principal e no aplicativo:
o catálogo da base reconhece campos explícitos futuros, sem fabricar leituras
ou atribuir a eles a temperatura/umidade do RS485.

O processador mantém a leitura anterior por até **5 segundos** ao associá-la
a um fix GPS. Sessões sem GPS conservam seleção, amostras e estatísticas,
mas não recebem pontos artificiais. As áreas planejadas cruzam os pontos do
mesmo dispositivo e oferecem as mesmas camadas presentes na coleta.

Ao iniciar, o servidor atualiza o esquema SQLite e reprocessa arquivos novos,
alterados ou de uma versão anterior do processador. A reconstrução cria uma
cópia do banco existente; os JSONL não são modificados pelo processador.
Também é possível executar na raiz:

```bash
python3 src/processar_sessao.py --reprocessar-pendentes data/sincronizadas
python3 -m unittest discover -s tests -v
node --test tests/test_painel.js
```

O conjunto sintético em `tests/fixtures/multicamadas.jsonl` cobre os sensores
do contrato atual, GPS, calibração sonora e valores ausentes. Ele serve para
testes; não corresponde a uma coleta real.

Os demais utilitários WTG/painéis antigos e `filtro_kalman.py` permanecem por
suas dependências entre módulos e atalhos em `bin/`; não são o servidor atual.
A limpeza removeu exercícios e testes obsoletos, sem desmontar esses utilitários
ou alterar o comportamento do servidor. Dados de medição foram preservados.

## Mini estação ultrassônica (UWS-SDTH, RS485 direto no PC)

`uws_sdth.py` lê a estação Halisense UWS-SDTH* por um adaptador USB-RS485
(`/dev/ttyUSB0`). Confirmado na bancada em 23/11/2026: **4800 baud 8N1,
endereço 1**, registradores 0x01F4..0x0201 (mapa e escalas no cabeçalho do
script). Fios: marrom +10..30 V, preto GND, amarelo A+, azul B-.

```bash
python3 src/uws_sdth.py                 # monitor a cada 2 s
python3 src/uws_sdth.py --csv uws.csv   # grava em CSV
python3 src/uws_sdth.py --procurar      # se baud/endereço mudarem
python3 src/painel_uws.py               # painel em http://localhost:8950
```

O painel (`painel_uws.py` + `web/uws.html`) lê o sensor a cada segundo, grava
em `data/uws/AAAA-MM-DD.csv` (fora do git) e mostra valores ao vivo, bússola
do vento e gráficos de 5 min a 24 h, com download do CSV de cada dia. Como a
porta serial só abre em um programa por vez, feche o painel antes de usar o
`uws_sdth.py`. `--sem-sensor` mostra só o que já foi gravado.

Manuais em `docs/datasheets/`: o do vendedor (só nomes dos registradores) e o
do Renke RS-FSXCS-N01-3, de onde vêm endereços e escalas. O script só lê.
