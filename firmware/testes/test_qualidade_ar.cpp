#include <cassert>
#include <iostream>
#include "qualidade_ar.h"
uint32_t fakeMillis = 0;
void advance(QualidadeAr &driver, uint32_t duration) {
  for (uint32_t i = 0; i < duration; i += 10) {
    fakeMillis += 10;
    driver.atualizar(fakeMillis);
  }
}
int main() {
  {
    TwoWire wire; QualidadeAr sensor; sensor.iniciar(wire); advance(sensor, 500);
    const auto &q = sensor.leitura();
    assert(wire.timeout == 25);
    assert(q.valida && q.temAmostra && q.estado == EstadoQualidadeAr::Normal);
    assert(q.eco2Ppm == 600 && q.tvocPpb == 123 && q.aqi == 2);
    assert(q.ahtValido && q.compensado && fabs(q.temperaturaC - 25) < .001 && fabs(q.umidadeRH - 50) < .001);
    assert(wire.lastCompensation == std::vector<uint8_t>({0x13, 0x8a, 0x4a, 0x00, 0x64}));
    wire.ensStatus = 0x86; advance(sensor, 1100);
    assert(!q.valida && q.temAmostra && q.estado == EstadoQualidadeAr::Aquecimento);
    wire.ensStatus = 0x8a; advance(sensor, 1100);
    assert(!q.valida && q.temAmostra && q.estado == EstadoQualidadeAr::Inicializando);
    wire.ensStatus = 0x8e; advance(sensor, 1100);
    assert(!q.valida && !q.temAmostra && q.estado == EstadoQualidadeAr::Erro);
    wire.ensStatus = 0x82; wire.eco2 = 65535; advance(sensor, 1100);
    assert(!q.valida && !q.temAmostra);
    wire.eco2 = 600; advance(sensor, 1100);
    assert(q.valida);
    wire.ensStatus = 0x80; advance(sensor, 5000);
    assert(!q.valida && !q.temAmostra);
  }
  {
    TwoWire wire; wire.ensPresent = false; QualidadeAr sensor; sensor.iniciar(wire); advance(sensor, 500);
    assert(sensor.leitura().estado == EstadoQualidadeAr::Ausente);
    assert(!sensor.leitura().valida && sensor.leitura().ahtValido);
    int afterDiscovery = wire.transactions; advance(sensor, 500);
    assert(wire.transactions == afterDiscovery); // no tight retry loop
    wire.ensPresent = true; advance(sensor, 5500);
    assert(sensor.leitura().valida);
  }
  {
    TwoWire wire; wire.ensAddress = 0x52; QualidadeAr sensor; sensor.iniciar(wire); advance(sensor, 500);
    assert(sensor.leitura().endereco == 0x52 && sensor.leitura().valida);
    wire.ensPresent = false; advance(sensor, 1100);
    assert(!sensor.leitura().valida && !sensor.leitura().temAmostra && sensor.leitura().estado == EstadoQualidadeAr::Erro);
  }
  {
    TwoWire wire; wire.corruptCrc = true; QualidadeAr sensor; sensor.iniciar(wire); advance(sensor, 500);
    assert(!sensor.leitura().ahtValido && !sensor.leitura().compensado && sensor.leitura().valida);
    assert(wire.compensationWrites == 0);
  }
  {
    TwoWire wire; QualidadeAr sensor; sensor.iniciar(wire); advance(sensor, 500);
    assert(sensor.leitura().ahtValido);
    wire.ahtBusy = true; advance(sensor, 2300);
    assert(!sensor.leitura().ahtValido && !sensor.leitura().compensado && sensor.leitura().valida);
  }
  {
    fakeMillis = 0xfffffff0; TwoWire wire; QualidadeAr sensor; sensor.iniciar(wire); advance(sensor, 1500);
    assert(sensor.leitura().valida && sensor.leitura().ahtValido);
  }
  std::cout << "PASS: normal/provisional/invalid states, range, stale expiration, absent/recovery, address fallback, I2C failure, CRC, busy deadline, millis rollover\n";
}
