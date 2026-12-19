#pragma once
#include "Arduino.h"
#include <vector>

class TwoWire {
public:
  bool ensPresent = true, ahtPresent = true, corruptCrc = false, ahtBusy = false;
  uint8_t ensAddress = 0x53, ensStatus = 0x82, mode = 1, aqi = 2;
  uint16_t eco2 = 600, tvoc = 123, timeout = 0;
  int compensationWrites = 0, transactions = 0;
  uint8_t address = 0, reg = 0;
  std::vector<uint8_t> tx, rx, lastCompensation;
  size_t cursor = 0;
  void setTimeOut(uint16_t ms) { timeout = ms; }
  void beginTransmission(uint8_t addr) { address = addr; tx.clear(); }
  size_t write(const uint8_t *data, size_t length) { tx.insert(tx.end(), data, data + length); return length; }
  size_t write(uint8_t value) { tx.push_back(value); return 1; }
  uint8_t endTransmission(bool = true) {
    transactions++;
    if (!present(address)) return 2;
    reg = tx.empty() ? 0 : tx[0];
    if (address == ensAddress && reg == 0x10 && tx.size() > 1) mode = tx[1];
    if (address == ensAddress && reg == 0x13 && tx.size() > 1) {
      compensationWrites++; lastCompensation = tx;
    }
    return 0;
  }
  bool present(uint8_t addr) const {
    return (addr == ensAddress && ensPresent) || (addr == 0x38 && ahtPresent);
  }
  size_t requestFrom(uint8_t addr, size_t length) {
    transactions++; rx.clear(); cursor = 0;
    if (!present(addr)) return 0;
    if (addr == ensAddress) {
      if (reg == 0x00) rx = {0x60, 0x01};
      if (reg == 0x10) rx = {mode};
      if (reg == 0x20) rx = {ensStatus};
      if (reg == 0x21) rx = {aqi, uint8_t(tvoc), uint8_t(tvoc >> 8), uint8_t(eco2), uint8_t(eco2 >> 8)};
    } else {
      if (length == 1) rx = {uint8_t(ahtBusy ? 0x88 : 0x08)};
      else {
        rx = {uint8_t(ahtBusy ? 0x88 : 0x08), 0x80, 0x00, 0x06, 0x00, 0x00};
        uint8_t crc = 0xff;
        for (auto v : rx) {
          crc ^= v;
          for (int i = 0; i < 8; i++) crc = crc & 0x80 ? uint8_t((crc << 1) ^ 0x31) : uint8_t(crc << 1);
        }
        rx.push_back(corruptCrc ? uint8_t(crc ^ 1) : crc);
      }
    }
    if (rx.size() > length) rx.resize(length);
    return rx.size();
  }
  int available() { return int(rx.size() - cursor); }
  int read() { return cursor < rx.size() ? rx[cursor++] : -1; }
};
