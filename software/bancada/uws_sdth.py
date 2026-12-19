#!/usr/bin/env python3
"""
Leitor da mini estação ultrassônica Halisense UWS-SDTH* (RS485, Modbus RTU).

Ligação direta no PC por adaptador USB-RS485 (CH340, /dev/ttyUSB0):

    marrom  -> +10..30 VDC (fonte própria; 0,7 W em 12 V)
    preto   -> GND (comum com o adaptador)
    amarelo -> A+
    azul    -> B-

Parâmetros confirmados na bancada (23/11/2026): 4800 baud 8N1, endereço 1,
função 0x03. O manual do vendedor (docs/datasheets/UWS-SDTH Halisense - manual
do vendedor.pdf) só lista os nomes dos registradores; endereços e escalas
vêm do manual do Renke RS-FSXCS-N01-3, que usa o mesmo mapa (mesma ordem e
mesmos 15 itens), e foram conferidos contra leituras reais.

    0x01F4 (500) velocidade do vento     /100 m/s
    0x01F5 (501) força do vento          escala Beaufort
    0x01F6 (502) direção 0-7             0=N, 2=L, 4=S, 6=O
    0x01F7 (503) direção 0-359           graus, N=0, horário
    0x01F8 (504) umidade                 /10 %RH
    0x01F9 (505) temperatura             /10 °C, int16 com sinal
    0x01FA (506) ruído                   /10 dB
    0x01FB (507) PM2.5                   µg/m³
    0x01FC (508) PM10                    µg/m³
    0x01FD (509) pressão atmosférica     /10 kPa
    0x01FE (510) iluminância, 16 bits altos  (lux, 0..200000)
    0x01FF (511) iluminância, 16 bits baixos
    0x0200 (512) iluminância             centenas de lux
    0x0201 (513) chuva acumulada         /10 mm

Grandeza que a variante não tem continua respondendo com algum valor (no
exemplar testado, ruído/PM2.5/PM10 vieram preenchidos). Use só os campos da
sua variante — ver MEDIDAS_POR_PADRAO e a tabela do manual.

Este script só LÊ. Escrever endereço, baud ou os registradores 0x6000+
(zeragem de vento/chuva) muda o sensor permanentemente; não está aqui.

Uso:
    python3 software/bancada/uws_sdth.py                 # monitor a cada 2 s
    python3 software/bancada/uws_sdth.py --uma           # uma leitura e sai
    python3 software/bancada/uws_sdth.py --csv saida.csv # grava também em CSV
    python3 software/bancada/uws_sdth.py --bruto         # mostra os 14 registradores crus
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from dataclasses import asdict, dataclass, fields
from datetime import datetime

import serial

try:
    from termios import error as ErroTermios  # EIO ao desconectar o USB
except ImportError:  # Windows
    class ErroTermios(Exception):
        pass

PORTA_PADRAO = "/dev/ttyUSB0"
BAUD_PADRAO = 4800
ENDERECO_PADRAO = 1

REG_INICIO = 0x01F4
QTD_REGS = 14
BAUDS_VARREDURA = (4800, 9600, 2400, 19200)

# O manual pede pelo menos 200 ms entre consultas.
INTERVALO_MIN_S = 0.2

DIRECOES_8 = ("N", "NE", "L", "SE", "S", "SO", "O", "NO")


@dataclass
class LeituraUWS:
    vento_ms: float
    vento_beaufort: int
    direcao_setor: int
    direcao_graus: int
    umidade_rh: float
    temperatura_c: float
    ruido_db: float
    pm25_ugm3: int
    pm10_ugm3: int
    pressao_kpa: float
    luz_lux: int
    chuva_mm: float

    @property
    def direcao_nome(self) -> str:
        return DIRECOES_8[self.direcao_setor % 8]


def crc16(dados: bytes) -> int:
    crc = 0xFFFF
    for b in dados:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


class ErroModbus(Exception):
    pass


class UWS_SDTH:
    def __init__(self, porta: str = PORTA_PADRAO, baud: int = BAUD_PADRAO,
                 endereco: int = ENDERECO_PADRAO, timeout: float = 0.5):
        self.endereco = endereco
        self.ser = serial.Serial(porta, baud, bytesize=8, parity="N",
                                 stopbits=1, timeout=timeout)
        self._ultima = 0.0

    def fechar(self) -> None:
        self.ser.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.fechar()

    def ler_registradores(self, inicio: int, qtd: int) -> list[int]:
        espera = INTERVALO_MIN_S - (time.monotonic() - self._ultima)
        if espera > 0:
            time.sleep(espera)

        pedido = bytes([self.endereco, 0x03, inicio >> 8, inicio & 0xFF, 0, qtd])
        c = crc16(pedido)
        pedido += bytes([c & 0xFF, c >> 8])

        self.ser.reset_input_buffer()
        self.ser.write(pedido)
        self.ser.flush()
        esperado = 5 + 2 * qtd
        resp = self.ser.read(esperado)
        self._ultima = time.monotonic()

        if not resp:
            raise ErroModbus("sem resposta")
        if len(resp) >= 5 and resp[1] & 0x80:
            raise ErroModbus(f"exceção Modbus {resp[2]:#04x}")
        if len(resp) != esperado:
            raise ErroModbus(f"resposta curta ({len(resp)}/{esperado} bytes)")
        if crc16(resp[:-2]) != (resp[-2] | resp[-1] << 8):
            raise ErroModbus("CRC inválido")
        if resp[0] != self.endereco or resp[1] != 0x03 or resp[2] != 2 * qtd:
            raise ErroModbus("cabeçalho inesperado")
        return [(resp[3 + 2 * i] << 8) | resp[4 + 2 * i] for i in range(qtd)]

    def ler_bruto(self) -> list[int]:
        return self.ler_registradores(REG_INICIO, QTD_REGS)

    def ler(self) -> LeituraUWS:
        return decodificar(self.ler_bruto())


def _s16(v: int) -> int:
    return v - 0x10000 if v & 0x8000 else v


def decodificar(r: list[int]) -> LeituraUWS:
    return LeituraUWS(
        vento_ms=r[0] / 100,
        vento_beaufort=r[1],
        direcao_setor=r[2],
        direcao_graus=r[3],
        umidade_rh=r[4] / 10,
        temperatura_c=_s16(r[5]) / 10,
        ruido_db=r[6] / 10,
        pm25_ugm3=r[7],
        pm10_ugm3=r[8],
        pressao_kpa=r[9] / 10,
        luz_lux=(r[10] << 16) | r[11],
        chuva_mm=r[13] / 10,
    )


def procurar(porta: str = PORTA_PADRAO, enderecos=range(1, 11)) -> tuple[int, int] | None:
    """Varre baud e endereço só lendo. Devolve (baud, endereço) ou None."""
    for baud in BAUDS_VARREDURA:
        for end in enderecos:
            try:
                with UWS_SDTH(porta, baud, end, timeout=0.3) as s:
                    s.ler_registradores(REG_INICIO, 1)
                    return baud, end
            except (ErroModbus, serial.SerialException):
                continue
    return None


def formatar(l: LeituraUWS) -> str:
    return (f"vento {l.vento_ms:5.2f} m/s ({l.vento_beaufort} Bft) "
            f"de {l.direcao_graus:3d}° {l.direcao_nome:<2} | "
            f"T {l.temperatura_c:5.1f} °C  UR {l.umidade_rh:4.1f} % | "
            f"P {l.pressao_kpa:5.1f} kPa | luz {l.luz_lux:6d} lx | "
            f"chuva {l.chuva_mm:5.1f} mm | ruído {l.ruido_db:4.1f} dB "
            f"PM2.5 {l.pm25_ugm3} PM10 {l.pm10_ugm3}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--porta", default=PORTA_PADRAO)
    ap.add_argument("--baud", type=int, default=BAUD_PADRAO)
    ap.add_argument("--endereco", type=int, default=ENDERECO_PADRAO)
    ap.add_argument("--intervalo", type=float, default=2.0, help="segundos entre leituras")
    ap.add_argument("--uma", action="store_true", help="uma leitura e sai")
    ap.add_argument("--bruto", action="store_true", help="mostra os registradores crus")
    ap.add_argument("--csv", help="arquivo CSV para gravar as leituras")
    ap.add_argument("--procurar", action="store_true", help="varre baud/endereço antes")
    a = ap.parse_args()

    if a.procurar:
        achado = procurar(a.porta)
        if achado is None:
            print("Sensor não encontrado. Confira: fonte 10-30 V ligada, GND comum, "
                  "amarelo em A+ e azul em B- (tente inverter A/B).", file=sys.stderr)
            return 1
        a.baud, a.endereco = achado
        print(f"Encontrado: {a.baud} baud, endereço {a.endereco}")

    arq = escritor = None
    if a.csv:
        arq = open(a.csv, "a", newline="")
        nomes = ["hora"] + [f.name for f in fields(LeituraUWS)]
        escritor = csv.DictWriter(arq, fieldnames=nomes)
        if arq.tell() == 0:
            escritor.writeheader()

    sensor: UWS_SDTH | None = None
    avisou = False
    try:
        while True:
            agora = datetime.now()
            if sensor is None:
                # Adaptador ausente ou desconectado: espera ele voltar.
                try:
                    sensor = UWS_SDTH(a.porta, a.baud, a.endereco)
                    if avisou:
                        print(f"{agora:%H:%M:%S}  adaptador de volta em {a.porta}", file=sys.stderr, flush=True)
                    avisou = False
                except serial.SerialException:
                    if a.uma:
                        print(f"Porta {a.porta} indisponível: adaptador USB-RS485 desconectado "
                              "ou em uso por outro programa (o painel?).", file=sys.stderr)
                        return 1
                    if not avisou:
                        print(f"{agora:%H:%M:%S}  {a.porta} indisponível — aguardando o adaptador "
                              "(Ctrl+C para sair)", file=sys.stderr, flush=True)
                        avisou = True
                    time.sleep(2)
                    continue
            try:
                bruto = sensor.ler_bruto()
                l = decodificar(bruto)
                linha = f"{agora:%H:%M:%S}  {formatar(l)}"
                if a.bruto:
                    linha += "\n          bruto: " + " ".join(f"{v:5d}" for v in bruto)
                print(linha, flush=True)
                if escritor:
                    escritor.writerow({"hora": agora.isoformat(timespec="seconds"), **asdict(l)})
                    arq.flush()
            except ErroModbus as e:
                print(f"{agora:%H:%M:%S}  falha: {e}", file=sys.stderr, flush=True)
            except (serial.SerialException, OSError, ErroTermios) as e:
                # O USB caiu no meio da leitura (ex.: termios EIO ao desconectar).
                print(f"{agora:%H:%M:%S}  adaptador desconectado ({e})", file=sys.stderr, flush=True)
                try:
                    sensor.fechar()
                except Exception:
                    pass
                sensor = None
                avisou = False
                if a.uma:
                    return 1
                continue
            if a.uma:
                break
            time.sleep(max(a.intervalo, INTERVALO_MIN_S))
    except KeyboardInterrupt:
        pass
    finally:
        if sensor is not None:
            sensor.fechar()
        if arq:
            arq.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
