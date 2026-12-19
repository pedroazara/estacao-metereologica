#pragma once
#include <cstdint>
#include <cstddef>
#include <cmath>
extern uint32_t fakeMillis;
inline uint32_t millis() { return fakeMillis; }
