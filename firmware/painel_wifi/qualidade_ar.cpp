#include "qualidade_ar.h"

#include <math.h>

// Referencias: ENS160 datasheet v1.3, secoes 16.2.1..16.2.10;
// AHT21 Product Manual v1.0, secao 5.4.
// https://www.sciosense.com/wp-content/uploads/2023/12/ENS160-Datasheet.pdf
// https://aosong.com/userfiles/files/media/AHT21%20%E8%8B%B1%E6%96%87%E7%89%88%E8%AF%B4%E6%98%8E%E4%B9%A6%20A1%2020201222.pdf
namespace {
constexpr uint8_t ENDERECO_AHT = 0x38;
constexpr uint32_t RETENTAR_MS = 5000;
constexpr uint32_t EXPIRAR_MS = 5000;
constexpr uint32_t INTERVALO_ENS_MS = 1000;
constexpr uint32_t INTERVALO_AHT_MS = 2000;

// Comparacao segura mesmo quando millis() passa de 0xFFFFFFFF para zero.
bool chegou(uint32_t agora, uint32_t prazo) {
  return static_cast<int32_t>(agora - prazo) >= 0;
}
}  // namespace

void QualidadeAr::iniciar(TwoWire &barramento) {
  _wire = &barramento;
  _wire->setTimeOut(25);
  _leitura = QualidadeArLeitura{};
  _faseEns = FaseEns::Buscar53;
  _faseAht = FaseAht::Conferir;
  _compensacaoPendente = false;
  // AHT21 exige pelo menos 40 ms apos energizacao.
  _proximoEnsMs = _proximoAhtMs = millis() + 50;
}

const char *QualidadeAr::nomeEstado(EstadoQualidadeAr estado) {
  switch (estado) {
    case EstadoQualidadeAr::Ausente: return "ausente";
    case EstadoQualidadeAr::Aquecimento: return "aquecimento";
    case EstadoQualidadeAr::Inicializando: return "inicializando";
    case EstadoQualidadeAr::Normal: return "normal";
    default: return "erro";
  }
}

void QualidadeAr::atualizar(uint32_t agoraMs) {
  if (!_wire) return;
  if (_leitura.temAmostra && agoraMs - _leitura.atualizadoMs >= EXPIRAR_MS) {
    _leitura.temAmostra = false;
    _leitura.valida = false;
  }
  if (_leitura.ahtValido && agoraMs - _leitura.ahtAtualizadoMs >= EXPIRAR_MS) {
    _leitura.ahtValido = false;
    _leitura.compensado = false;
  }
  atualizarAht(agoraMs);
  atualizarEns(agoraMs);
}

bool QualidadeAr::escrever(uint8_t endereco, const uint8_t *dados, size_t tamanho) {
  _wire->beginTransmission(endereco);
  size_t escritos = _wire->write(dados, tamanho);
  uint8_t resultado = _wire->endTransmission();
  return escritos == tamanho && resultado == 0;
}

bool QualidadeAr::receber(uint8_t endereco, uint8_t *dados, size_t tamanho) {
  size_t recebidos = _wire->requestFrom(endereco, tamanho);
  if (recebidos != tamanho) {
    while (_wire->available()) _wire->read();
    return false;
  }
  for (size_t i = 0; i < tamanho; i++) dados[i] = static_cast<uint8_t>(_wire->read());
  return true;
}

bool QualidadeAr::lerRegistro(uint8_t endereco, uint8_t registro,
                             uint8_t *dados, size_t tamanho) {
  _wire->beginTransmission(endereco);
  _wire->write(registro);
  if (_wire->endTransmission(false) != 0) return false;
  return receber(endereco, dados, tamanho);
}

bool QualidadeAr::escreverRegistro(uint8_t registro, uint8_t valor) {
  const uint8_t dados[] = {registro, valor};
  return escrever(_leitura.endereco, dados, sizeof(dados));
}

void QualidadeAr::falharEns(uint32_t agoraMs) {
  _leitura.estado = EstadoQualidadeAr::Erro;
  _leitura.valida = false;
  _leitura.temAmostra = false;
  _leitura.compensado = false;
  _faseEns = FaseEns::Retentar;
  _proximoEnsMs = agoraMs + RETENTAR_MS;
}

void QualidadeAr::atualizarEns(uint32_t agoraMs) {
  if (!chegou(agoraMs, _proximoEnsMs)) return;
  switch (_faseEns) {
    case FaseEns::Retentar:
      _faseEns = FaseEns::Buscar53;
      return;
    case FaseEns::Buscar53:
    case FaseEns::Buscar52: {
      const uint8_t endereco = _faseEns == FaseEns::Buscar53 ? 0x53 : 0x52;
      uint8_t id[2] = {};
      if (lerRegistro(endereco, 0x00, id, sizeof(id)) && id[0] == 0x60 && id[1] == 0x01) {
        _leitura.endereco = endereco;
        _leitura.estado = EstadoQualidadeAr::Inicializando;
        _leitura.valida = false;
        _leitura.temAmostra = false;
        _leitura.compensado = false;
        _faseEns = FaseEns::Idle;
      } else if (_faseEns == FaseEns::Buscar53) {
        _faseEns = FaseEns::Buscar52;
      } else {
        _leitura.endereco = 0;
        _leitura.estado = EstadoQualidadeAr::Ausente;
        _leitura.valida = false;
        _leitura.temAmostra = false;
        _faseEns = FaseEns::Retentar;
        _proximoEnsMs = agoraMs + RETENTAR_MS;
      }
      return;
    }
    case FaseEns::Idle:
      if (!escreverRegistro(0x10, 0x01)) return falharEns(agoraMs);
      _faseEns = FaseEns::Standard;
      _proximoEnsMs = agoraMs + 20;
      return;
    case FaseEns::Standard:
      if (!escreverRegistro(0x10, 0x02)) return falharEns(agoraMs);
      _faseEns = FaseEns::Conferir;
      _proximoEnsMs = agoraMs + 100;
      return;
    case FaseEns::Conferir: {
      uint8_t modo = 0;
      if (!lerRegistro(_leitura.endereco, 0x10, &modo, 1) || modo != 0x02) {
        return falharEns(agoraMs);
      }
      _faseEns = FaseEns::Medir;
      _ultimaAtividadeEnsMs = agoraMs;
      _compensacaoPendente = _leitura.ahtValido;
      return;
    }
    case FaseEns::Medir:
      break;
  }

  if (_compensacaoPendente && _leitura.ahtValido) {
    compensar();
    _compensacaoPendente = false;
    // Leitura do ENS fica para a proxima chamada, sem acumular transacoes.
    return;
  }

  _proximoEnsMs = agoraMs + INTERVALO_ENS_MS;
  uint8_t status = 0;
  if (!lerRegistro(_leitura.endereco, 0x20, &status, 1)) return falharEns(agoraMs);
  _leitura.status = status;
  _leitura.validade = (status >> 2) & 0x03;
  if ((status & 0x40) || !(status & 0x80)) return falharEns(agoraMs);

  switch (_leitura.validade) {
    case 0: _leitura.estado = EstadoQualidadeAr::Normal; break;
    case 1: _leitura.estado = EstadoQualidadeAr::Aquecimento; break;
    case 2: _leitura.estado = EstadoQualidadeAr::Inicializando; break;
    default:
      // Saida invalida nao deve reiniciar o aquecimento do chip.
      _leitura.estado = EstadoQualidadeAr::Erro;
      _leitura.valida = false;
      _leitura.temAmostra = false;
      return;
  }
  if (_leitura.validade != 0) _leitura.valida = false;
  if (!(status & 0x02)) {
    if (agoraMs - _ultimaAtividadeEnsMs >= EXPIRAR_MS) falharEns(agoraMs);
    return;
  }

  // Ler AQI/TVOC/eCO2 juntos: a primeira leitura DATA_x apaga NEWDAT.
  uint8_t dados[5] = {};
  if (!lerRegistro(_leitura.endereco, 0x21, dados, sizeof(dados))) return falharEns(agoraMs);
  const uint8_t aqi = dados[0] & 0x07;
  const uint16_t tvoc = dados[1] | (uint16_t(dados[2]) << 8);
  const uint16_t eco2 = dados[3] | (uint16_t(dados[4]) << 8);
  if (aqi < 1 || aqi > 5 || eco2 < 400 || eco2 > 65000 || tvoc > 65000) {
    _leitura.estado = EstadoQualidadeAr::Erro;
    _leitura.valida = false;
    _leitura.temAmostra = false;
    return;
  }
  _ultimaAtividadeEnsMs = agoraMs;
  _leitura.atualizadoMs = agoraMs;
  _leitura.temAmostra = true;
  _leitura.aqi = aqi;
  _leitura.tvocPpb = tvoc;
  _leitura.eco2Ppm = eco2;
  _leitura.valida = _leitura.validade == 0;
}

void QualidadeAr::falharAht(uint32_t agoraMs) {
  _leitura.ahtValido = false;
  _leitura.compensado = false;
  _compensacaoPendente = false;
  _faseAht = FaseAht::Retentar;
  _proximoAhtMs = agoraMs + RETENTAR_MS;
}

void QualidadeAr::atualizarAht(uint32_t agoraMs) {
  if (!chegou(agoraMs, _proximoAhtMs)) return;
  switch (_faseAht) {
    case FaseAht::Retentar:
      _faseAht = FaseAht::Conferir;
      return;
    case FaseAht::Conferir: {
      const uint8_t comando = 0x71;
      uint8_t status = 0;
      if (!escrever(ENDERECO_AHT, &comando, 1) || !receber(ENDERECO_AHT, &status, 1)) {
        return falharAht(agoraMs);
      }
      if (status & 0x80) return falharAht(agoraMs);
      if (status & 0x08) {
        _faseAht = FaseAht::Medir;
      } else {
        const uint8_t iniciar[] = {0xBE, 0x08, 0x00};
        if (!escrever(ENDERECO_AHT, iniciar, sizeof(iniciar))) return falharAht(agoraMs);
        _faseAht = FaseAht::Inicializar;
        _proximoAhtMs = agoraMs + 10;
        _limiteAhtMs = agoraMs + 100;
      }
      return;
    }
    case FaseAht::Inicializar: {
      uint8_t status = 0;
      if (!receber(ENDERECO_AHT, &status, 1)) return falharAht(agoraMs);
      if (status & 0x80) {
        if (chegou(agoraMs, _limiteAhtMs)) return falharAht(agoraMs);
        _proximoAhtMs = agoraMs + 10;
        return;
      }
      if (!(status & 0x08)) return falharAht(agoraMs);
      _faseAht = FaseAht::Medir;
      return;
    }
    case FaseAht::Medir: {
      const uint8_t comando[] = {0xAC, 0x33, 0x00};
      if (!escrever(ENDERECO_AHT, comando, sizeof(comando))) return falharAht(agoraMs);
      _faseAht = FaseAht::Aguardar;
      _proximoAhtMs = agoraMs + 80;
      _limiteAhtMs = agoraMs + 200;
      return;
    }
    case FaseAht::Aguardar:
      break;
  }

  uint8_t dados[7] = {};
  if (!receber(ENDERECO_AHT, dados, sizeof(dados))) return falharAht(agoraMs);
  if (dados[0] & 0x80) {
    if (chegou(agoraMs, _limiteAhtMs)) return falharAht(agoraMs);
    _proximoAhtMs = agoraMs + 10;
    return;
  }
  if (!(dados[0] & 0x08) || crcAht(dados, 6) != dados[6]) return falharAht(agoraMs);
  const uint32_t brutoRH = (uint32_t(dados[1]) << 12) | (uint32_t(dados[2]) << 4) | (dados[3] >> 4);
  const uint32_t brutoT = (uint32_t(dados[3] & 0x0F) << 16) | (uint32_t(dados[4]) << 8) | dados[5];
  const float rh = brutoRH * (100.0f / 1048576.0f);
  const float temp = brutoT * (200.0f / 1048576.0f) - 50.0f;
  if (!isfinite(temp) || !isfinite(rh) || temp < -40 || temp > 85 || rh < 0 || rh > 100) {
    return falharAht(agoraMs);
  }
  _leitura.temperaturaC = temp;
  _leitura.umidadeRH = rh;
  _leitura.ahtAtualizadoMs = agoraMs;
  _leitura.ahtValido = true;
  _compensacaoPendente = true;
  _faseAht = FaseAht::Medir;
  _proximoAhtMs = agoraMs + INTERVALO_AHT_MS;
}

void QualidadeAr::compensar() {
  const uint16_t temp = static_cast<uint16_t>((_leitura.temperaturaC + 273.15f) * 64.0f + 0.5f);
  const uint16_t rh = static_cast<uint16_t>(_leitura.umidadeRH * 512.0f + 0.5f);
  // TEMP_IN e RH_IN sao consecutivos e little-endian; cada MSB efetiva a escrita.
  const uint8_t dados[] = {0x13, uint8_t(temp), uint8_t(temp >> 8), uint8_t(rh), uint8_t(rh >> 8)};
  _leitura.compensado = escrever(_leitura.endereco, dados, sizeof(dados));
}

uint8_t QualidadeAr::crcAht(const uint8_t *dados, size_t tamanho) {
  uint8_t crc = 0xFF;
  for (size_t i = 0; i < tamanho; i++) {
    crc ^= dados[i];
    for (uint8_t bit = 0; bit < 8; bit++) {
      crc = (crc & 0x80) ? uint8_t((crc << 1) ^ 0x31) : uint8_t(crc << 1);
    }
  }
  return crc;
}
