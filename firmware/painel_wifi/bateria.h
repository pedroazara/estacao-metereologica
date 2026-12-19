#pragma once

#include <Arduino.h>
#include <Wire.h>
#include <math.h>

/**
 * bateria.h - Nivel da celula 18650 pelo medidor de carga MAX17048.
 *
 * POR QUE UM MEDIDOR DE CARGA. O Wemos Battery Shield entrega 5 V regulados
 * ate a celula acabar; essa tensao nao diz nada sobre a carga. O MAX17048 fica
 * ligado direto na celula (pinos CELL+/CELL-) e estima a porcentagem pelo
 * algoritmo ModelGauge, que compensa a queda de tensao sob carga melhor do
 * que uma tabela de tensao lida no ADC.
 *
 * I2C 0x36, no mesmo barramento do BH1750 (0x23), ENS160 (0x52/0x53) e AHT21
 * (0x38): nao ha conflito de endereco. Consome ~23 uA.
 *
 * A porcentagem vai para o app no `status` do BLE e na rota /dados.
 */

struct BateriaLeitura {
  bool presente = false;     // MAX17048 respondeu na ultima tentativa
  bool valida = false;       // presente e com leitura recente (< 15 s)
  float tensaoV = NAN;       // tensao da celula
  float porcentagem = NAN;   // 0-100, limitada
  float taxaPctH = NAN;      // %/h; negativa = descarregando (registro CRATE)
  uint8_t versao = 0;        // registro VERSION, para diagnostico
  uint32_t atualizadoMs = 0;
};

class Bateria {
 public:
  void iniciar(TwoWire &barramento);
  // Chamar em cada loop: le o MAX17048 a cada 5 s, sem delay().
  void atualizar(uint32_t agoraMs);
  const BateriaLeitura &leitura() const { return _leitura; }
  // Trecho JSON sem chaves externas: "bat_pct":..,"bat_v":..,"bat_taxa":..
  String json() const;

 private:
  TwoWire *_wire = nullptr;
  BateriaLeitura _leitura;
  uint32_t _proximaLeituraMs = 0;

  bool lerRegistro(uint8_t registro, uint16_t &valor);
  void ler(uint32_t agoraMs);
};
