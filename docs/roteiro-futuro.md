# Roteiro para o futuro

Trabalho conhecido que ainda não foi feito. Atualizado em 19/12/2026.

## Alinhar firmware, app e placa

1. Tirar do firmware as leituras de WTGAHRS3, KY-013 e KY-038, junto com o
   escalonador de slots de 100 ms que existe por causa do WTGAHRS3. Isso inclui
   apagar `firmware/painel_wifi/wtgahrs3.h/.cpp`.
2. Tirar KY-013 e KY-038 da seleção de sensores do app. O servidor continua
   reconhecendo esses campos para abrir sessões antigas.
3. Trocar `PINO_DE = 4` por `PINO_DE = -1` no firmware, para o conversor RS485
   automático.
4. Bateria: hoje não é medida. Quando voltar ao projeto, decidir entre colocar
   o MAX17048 na placa ou usar um divisor no ADC com LEDs.
5. Definir o papel da UWS-SDTH: referência de bancada lida pelo PC ou parte da estação.
6. Conferir se o BH1750 satura em sol forte nos dados de caminhada. Se saturar,
   ajustar o modo de leitura do sensor ou usar um difusor.
7. Decidir o que fazer com o MQTT, que o firmware ainda publica, mas o servidor
   não usa mais.

## Organização

8. Pensar se o site deve virar uma pasta separada do servidor
   (hoje fica em `software/servidor/web/`).
9. Opcional: renomear o firmware principal de `painel_wifi` para `estacao`
   (a pasta e o `.ino` precisam ter o mesmo nome).

## Placa e montagem (V1)

- Finalizar o esquemático e o leiaute da PCB e conferir footprints e tensões
  com os módulos reais.
- Fabricar a placa (as exportações para laser de fibra estão em
  `hardware/placa/fabricacao/laser-fibra-2026-12-04/`), montar e testar
  alimentação, RS485, I²C, entrada analógica e Bluetooth.
- Fazer uma coleta completa com o hardware definitivo.
- Projetar e imprimir a caixa depois de fixar as dimensões.

## Análises e funcionalidades (lista de 07/12/2026)

1. Comparar a temperatura dentro e fora da caixa com sensores externos
   (análise à parte, sem integrar no software).
2. Corrigir falhas de GPS interpolando pelo trajeto.
3. Tratar outliers dos outros sensores.
4. Análise de conforto térmico com `pythermalcomfort`, depois das correções.
5. Botão de anotação no app durante a caminhada.
6. Mostrar as anotações no mapa do site.
7. Envio direto do app ao servidor online.
