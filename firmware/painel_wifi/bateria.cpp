#include "bateria.h"

namespace {
const uint8_t MAX17048_ENDERECO = 0x36;
const uint8_t REG_VCELL   = 0x02;  // 78,125 uV/LSB
const uint8_t REG_SOC     = 0x04;  // 1/256 %/LSB
const uint8_t REG_VERSION = 0x08;
const uint8_t REG_CRATE   = 0x16;  // 0,208 %/h/LSB, com sinal

const uint32_t INTERVALO_LEITURA_MS = 5000;
const uint32_t VALIDADE_MS = 15000;
}  // namespace

void Bateria::iniciar(TwoWire &barramento) {
  _wire = &barramento;
  _proximaLeituraMs = 0;
}

bool Bateria::lerRegistro(uint8_t registro, uint16_t &valor) {
  _wire->beginTransmission(MAX17048_ENDERECO);
  _wire->write(registro);
  if (_wire->endTransmission(false) != 0) return false;
  if (_wire->requestFrom(MAX17048_ENDERECO, (uint8_t)2) != 2) return false;
  uint8_t msb = _wire->read();
  uint8_t lsb = _wire->read();
  valor = ((uint16_t)msb << 8) | lsb;
  return true;
}

void Bateria::ler(uint32_t agoraMs) {
  uint16_t vcell, soc, versao, crate;
  if (!lerRegistro(REG_VERSION, versao) || !lerRegistro(REG_VCELL, vcell) ||
      !lerRegistro(REG_SOC, soc)) {
    _leitura.presente = false;
    return;
  }
  _leitura.presente = true;
  _leitura.versao = (uint8_t)versao;
  _leitura.tensaoV = vcell * 78.125e-6f;
  float pct = soc / 256.0f;
  _leitura.porcentagem = constrain(pct, 0.0f, 100.0f);
  _leitura.taxaPctH = lerRegistro(REG_CRATE, crate) ? (int16_t)crate * 0.208f : NAN;
  _leitura.atualizadoMs = agoraMs;
}

void Bateria::atualizar(uint32_t agoraMs) {
  if (_wire && (int32_t)(agoraMs - _proximaLeituraMs) >= 0) {
    _proximaLeituraMs = agoraMs + INTERVALO_LEITURA_MS;
    ler(agoraMs);
  }
  _leitura.valida = _leitura.presente && _leitura.atualizadoMs != 0 &&
                    agoraMs - _leitura.atualizadoMs < VALIDADE_MS;
}

String Bateria::json() const {
  const BateriaLeitura &b = _leitura;
  String s;
  s.reserve(64);
  s = "\"bat_pct\":";
  s += b.valida ? String(b.porcentagem, 1) : String("null");
  s += ",\"bat_v\":";
  s += b.valida ? String(b.tensaoV, 3) : String("null");
  s += ",\"bat_taxa\":";
  s += b.valida && isfinite(b.taxaPctH) ? String(b.taxaPctH, 1) : String("null");
  return s;
}
