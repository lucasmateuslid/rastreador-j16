#!/usr/bin/env python3
"""Mapeia as portas seriais de um rastreador/modem e descobre qual fala o quê.

Só envia comandos de LEITURA (AT, ATI, AT+CGMM, AT+CGMR, AT^GT_CM=Version# ...).
Funciona em Linux (/dev/ttyUSB*), Windows (COMx) e macOS via pyserial.

Uso:
    python tools/probe_ports.py                 # todas as portas USB
    python tools/probe_ports.py --vid 2c7c      # só Quectel
    python tools/probe_ports.py --json mapa.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time

import serial
from serial.tools import list_ports

# Consultas só de leitura. Nada aqui grava configuração ou liga estado no aparelho.
BASICOS = ["AT", "ATI", "AT+CGMM", "AT+CGMR"]
J16_LEITURA = ["AT^GT_CM=Version#", "AT^GT_CM=IMEI#", "AT^GT_CM=ICCID#"]
# Consulta de leitura que só a porta do firmware J16 responde ("APN:..."). Terminador CRLF.
J16_SONDA = "AT^GT_CM=APN#"

VENDORS = {"2c7c": "Quectel", "1e0e": "SIMCom", "2ecc": "ASR (boot ROM)", "1782": "Unisoc"}


def trocar(porta: serial.Serial, cmd: str, espera: float = 1.0) -> str:
    """Manda um comando terminado em CR e devolve tudo que chegar em `espera` s."""
    porta.reset_input_buffer()
    porta.write(cmd.encode("ascii") + b"\r\n")
    fim = time.time() + espera
    buf = b""
    while time.time() < fim:
        chunk = porta.read(512)
        if chunk:
            buf += chunk
            fim = max(fim, time.time() + 0.25)  # estende enquanto chega dado
    return buf.decode("latin-1").replace("\r\n", " | ").replace("\r", " | ").strip(" |")


def classificar(r: dict[str, str], espontaneo: bytes) -> str:
    if espontaneo.startswith(b"$G") or b"$GN" in espontaneo:
        return "NMEA (GPS)"
    if espontaneo:
        return "binario/diag (fala sozinha)"
    if "APN:" in r.get(J16_SONDA, ""):
        return "J16 (AT^GT_CM)"
    if "OK" in r.get("AT", ""):
        return "AT padrao do modem"
    return "muda"


def sondar(dev: str, baud: int) -> dict:
    info: dict = {"porta": dev, "baud": baud, "respostas": {}}
    try:
        with serial.Serial(dev, baud, timeout=0.2, write_timeout=1) as p:
            time.sleep(0.4)  # escuta: porta NMEA/diag fala sozinha
            espontaneo = p.read(2048)
            info["espontaneo"] = espontaneo[:80].decode("latin-1", "replace")
            if not espontaneo:
                r = info["respostas"]
                r[J16_SONDA] = trocar(p, J16_SONDA, 1.5)
                if "APN:" in r[J16_SONDA]:
                    for c in J16_LEITURA:
                        r[c] = trocar(p, c, 1.5)
                else:
                    r["AT"] = trocar(p, "AT")
                    if "OK" in r["AT"]:
                        for c in BASICOS[1:]:
                            r[c] = trocar(p, c)
                        for c in J16_LEITURA:
                            r[c] = trocar(p, c, 1.5)
            info["tipo"] = classificar(info["respostas"], espontaneo)
    except (serial.SerialException, OSError) as e:
        info["erro"] = str(e)
        info["tipo"] = "erro"
    return info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vid", help="filtra por VID (hex), ex.: 2c7c")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--json", help="grava o mapa neste arquivo")
    args = ap.parse_args()

    portas = [p for p in list_ports.comports() if p.vid is not None]
    if args.vid:
        portas = [p for p in portas if f"{p.vid:04x}" == args.vid.lower()]
    if not portas:
        print("nenhuma porta USB serial encontrada", file=sys.stderr)
        return 1

    resultado = []
    for p in sorted(portas, key=lambda x: x.device):
        vid = f"{p.vid:04x}"
        print(f"\n== {p.device}  {vid}:{p.pid:04x} ({VENDORS.get(vid, '?')})  iface={p.location}")
        info = sondar(p.device, args.baud)
        info.update(vid=vid, pid=f"{p.pid:04x}", location=p.location)
        resultado.append(info)
        print(f"   tipo: {info.get('tipo')}")
        if info.get("erro"):
            print(f"   erro: {info['erro']}")
        for c, r in info["respostas"].items():
            print(f"   {c:<22} -> {r[:150]}")
        if info.get("espontaneo"):
            print(f"   (falou sozinha) {info['espontaneo']!r}")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(resultado, f, ensure_ascii=False, indent=2)
        print(f"\nmapa gravado em {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
