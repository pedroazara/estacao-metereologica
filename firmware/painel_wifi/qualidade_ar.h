#pragma once

#include <Arduino.h>
#include <Wire.h>
#include <math.h>

enum class EstadoQualidadeAr : uint8_t {
  Ausente,
  Aquecimento,
  Inicializando,
  Normal,
  Erro,
};

struct QualidadeArLeitura {
  EstadoQualidadeAr estado = EstadoQualidadeAr::Ausente;
  // Somente publique as tres medidas abaixo quando valida for true.
  // Durante aquecimento/inicializacao os valores do ENS160 sao provisorios.
  bool valida = false;
  bool temAmostra = false; // inclui provisorias, expira em 5 s; somente para diagnostico
  uint16_t eco2Ppm = 0;  // estimativa de CO2 a partir de gases, nao CO2 direto
  uint16_t tvocPpb = 0;
  uint8_t aqi = 0;      // AQI-UBA, de 1 a 5
  uint8_t validade = 3; // flag do ENS160: 0 normal, 1 warm-up, 2 startup, 3 invalido
  uint8_t status = 0;
  uint8_t endereco = 0;
  uint32_t atualizadoMs = 0;

  // O AHT21 tem validade independente do ENS160.
  bool ahtValido = false;
  float temperaturaC = NAN;
  float umidadeRH = NAN;
  uint32_t ahtAtualizadoMs = 0;
  bool compensado = false; // compensacao escrita com leitura recente do AHT21
};

// ENS160 em 0x53/0x52 e AHT21 em 0x38. Compartilha o Wire ja iniciado com
// o BH1750; nao altera pinos ou clock e nao exige bibliotecas externas.
class QualidadeAr {
 public:
  void iniciar(TwoWire &barramento);
  // Chamar em cada loop: conversoes e esperas sao agendadas, sem delay().
  // Cada transacao I2C tem timeout de 25 ms. Tentativas novas a cada 5 s.
  void atualizar(uint32_t agoraMs);
  const QualidadeArLeitura &leitura() const { return _leitura; }
  static const char *nomeEstado(EstadoQualidadeAr estado);

 private:
  enum class FaseEns : uint8_t { Buscar53, Buscar52, Idle, Standard, Conferir, Medir, Retentar };
  enum class FaseAht : uint8_t { Conferir, Inicializar, Medir, Aguardar, Retentar };

  TwoWire *_wire = nullptr;
  QualidadeArLeitura _leitura;
  FaseEns _faseEns = FaseEns::Buscar53;
  FaseAht _faseAht = FaseAht::Conferir;
  uint32_t _proximoEnsMs = 0;
  uint32_t _proximoAhtMs = 0;
  uint32_t _limiteAhtMs = 0;
  uint32_t _ultimaAtividadeEnsMs = 0;
  bool _compensacaoPendente = false;

  bool escrever(uint8_t endereco, const uint8_t *dados, size_t tamanho);
  bool receber(uint8_t endereco, uint8_t *dados, size_t tamanho);
  bool lerRegistro(uint8_t endereco, uint8_t registro, uint8_t *dados, size_t tamanho);
  bool escreverRegistro(uint8_t registro, uint8_t valor);
  void atualizarEns(uint32_t agoraMs);
  void atualizarAht(uint32_t agoraMs);
  void falharEns(uint32_t agoraMs);
  void falharAht(uint32_t agoraMs);
  void compensar();
  static uint8_t crcAht(const uint8_t *dados, size_t tamanho);
};
