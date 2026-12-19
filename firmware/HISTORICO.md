# Histórico do firmware

Registros da fase em que o WTGAHRS3 (GPS + IMU) dividia o barramento RS485 com
o sensor ambiental. O sensor saiu do projeto; o código Python citado aqui foi
apagado em 19/12/2026 e continua no histórico do git (commit `584f129`).
Este texto ajuda a entender o escalonador de slots que ainda existe em
`painel_wifi.ino`.

## Coleta e processamento (decisões de 10/2026)

Permanece a separação entre coleta e processamento: o ESP32 fornece os dados
ambientais e o telefone fornece posição e som; a análise roda na base e é
apresentada pelo site. A gravação no cartão SD do ESP32 pertence ao planejamento
histórico e não foi implementada; não é um requisito da coleta vigente,
cuja gravação fica a cargo do telefone.

O porte do filtro de Kalman para C++ foi cancelado na arquitetura anterior
([telemetria](../docs/04-telemetria.md)). O lado Python serviu de bancada de estudo,
processamento e validação até ser apagado em 19/12/2026.

---


## Dois sensores no mesmo barramento

Esta seção registra a bancada e o escalonador da configuração com WTGAHRS3 e
sensor ambiental. Na montagem vigente, **somente o sensor ambiental permanece
no RS485**; o escalonador e as consultas de GPS/IMU abaixo permanecem no código
como histórico e não definem a montagem da V1.

Ao pôr o WTGAHRS3 (`0x50`) e o sensor ambiental (`0x01`) no mesmo par A/B, o
GPS continuou perfeito e **o ambiental parou de responder quase sempre** —
chegava uma leitura de vez em quando. Duas causas somadas, as duas no driver
`ambiente_rs485.cpp`:

**1. Silêncio entre quadros (t3.5).** O Modbus RTU delimita um quadro pela
pausa de 3,5 caracteres antes dele: a 9600 8N1 são 3,65 ms. Enquanto o
ambiental era o único no barramento e lido a cada 2 s, essa pausa acontecia
sozinha. Com o WTGAHRS3 sendo lido a 10 Hz, o pedido ao ambiental passou a
sair na cola de uma resposta do GPS — e sem a pausa ele descarta o quadro
calado. O WTGAHRS3 tolera a falta dela, este sensor não. Corrigido com
`delay(SILENCIO_QUADRO_MS)` antes de cada transação.

**2. Recepção sem sincronismo.** O `receberQuadro()` aceitava como primeiro
byte o que estivesse na linha. Uma resposta do WTGAHRS3 que chegasse atrasada
— depois do timeout da própria leitura dele — entrava como byte inicial da
resposta do ambiental, deslocava o quadro inteiro e derrubava o CRC. Corrigido
sincronizando no endereço: byte que não for `0x01` seguido da função `0x03` é
lixo de outra transação e é descartado.

> **Sintoma característico:** o `dt` do lote de IMU alternava entre 0,0985 s
> (lote de 10 amostras) e 0,1229 s (lote de 8), num ciclo de exatamente 2 s —
> o `INTERVALO_AMBIENTE_MS`. Cada tentativa falha de ler o termômetro gastava
> os 200 ms inteiros de timeout e engolia 2 amostras do IMU. Foi esse padrão
> que apontou o culpado.

O mesmo par de problemas existe em tese no driver do WTGAHRS3, que só não
sofre porque o ambiental é lido 20× menos. Se leituras do GPS começarem a
falhar depois de acelerar o ambiental, é aqui que se olha.

**3. Orçamento do barramento.** Resolvido o protocolo, sobra a disputa por
tempo. A 9600 baud cada transação custa aproximadamente:

| Leitura | Bytes | Tempo |
|---|---|---|
| IMU (12 registradores) | 37 | ~38 ms |
| GPS (2 transações) | 50 | ~52 ms |
| ambiente (+ silêncio t3.5) | 17 | ~23 ms |

O IMU a 10 Hz sozinho consome 380 ms de cada segundo — cerca de 38% do segundo. Com
um temporizador independente por sensor, eles competem, e o mais raro é sempre
o prejudicado.

`painel_wifi.ino` fatia o tempo em **slots de 100 ms, ciclo de 20 slots (2 s)**,
cada slot com dono definido: slot 4 é do ambiente, slots 9 e 19 são do GPS, os
17 restantes são do IMU. Nunca há duas transações Modbus disputando a UART.

Taxas resultantes: **IMU 8,5 Hz, GPS 1 Hz, ambiente 0,5 Hz**, com o lote de IMU
alternando entre 8 e 9 amostras por segundo.

> A queda de 10 Hz para 8,5 Hz no IMU é o preço da vaga garantida dos outros
> dois. Ainda dá ~4,7 amostras por passada (cadência típica de 1,8 Hz), que é o
> mínimo confortável para o `DetectorPassos`. Se um dia o IMU precisar de mais
> taxa, o caminho não é apertar o escalonador e sim subir o baud do barramento —
> o WTGAHRS3 aceita até 230400 no registrador `0x04`.


## Conhecimento herdado do lado Python

As notas abaixo se aplicam ao driver legado do WTGAHRS3, preservado para
consulta; não definem o formato das posições fornecidas pelo telefone.

O mapa de registradores e as fórmulas de conversão vieram de
[`../docs/02-protocolo-modbus-wtgahrs3.md`](../docs/02-protocolo-modbus-wtgahrs3.md)
e do antigo `src/wtgahrs3.py` (apagado). O ponto mais importante: a
**fórmula de latitude/longitude do manual oficial está errada no hemisfério
sul/oeste**. A correção (usar `floor` na parte de graus) está replicada em
`ddmmParaGraus()` — não "simplificar" aquilo achando que é bug.
