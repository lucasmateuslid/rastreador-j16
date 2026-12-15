"""Acha qual porta serial é a do J16, por comportamento (vale em Linux, macOS e Windows)."""
from __future__ import annotations

import errno
import os
import re
import time
from dataclasses import dataclass

import serial

from . import atys, ports

CONSULTA_J16 = "AT^GT_CM=APN#"


@dataclass
class Sonda:
    porta: ports.Porta
    papel: str          # j16 | atys | at | diag | muda | erro
    erro: str = ""      # permissao | ocupada | outro
    detalhe: str = ""


def _ler(p: serial.Serial, espera: float) -> bytes:
    fim = time.time() + espera
    buf = b""
    while time.time() < fim:
        c = p.read(512)
        if c:
            buf += c
            fim = max(fim, time.time() + 0.25)
    return buf


_OK_LIMPO = re.compile(rb"(?:^|[\r\n])OK(?:[\r\n]|$)")


def texto_limpo(dados: bytes, minimo: float = 0.95) -> bool:
    """Resposta de modem é texto ASCII. Porta de diagnóstico despeja binário que, por acaso, contém 'OK'."""
    if not dados:
        return False
    legiveis = sum(1 for b in dados if b in (9, 10, 13) or 32 <= b < 127)
    return legiveis / len(dados) >= minimo


def sondar(porta: ports.Porta, baud: int = 115200) -> Sonda:
    if porta.dica == "atys" and atys.sondar_atys(porta.dispositivo, baud):
        return Sonda(porta, "atys", detalhe="rastreador com protocolo ATYS (binário)")
    try:
        extra = {"exclusive": True} if os.name == "posix" else {}
        with serial.Serial(porta.dispositivo, baud, timeout=0.2, write_timeout=1, **extra) as p:
            time.sleep(0.3)
            if p.read(1024):                       # fala sozinha: diagnóstico/log/NMEA
                return Sonda(porta, "diag")
            p.write(CONSULTA_J16.encode() + b"\r\n")
            r = _ler(p, 1.2)
            if re.search(rb"APN[:,]", r) and texto_limpo(r):      # J16: 'APN:...'; EC33: 'APN,...#'
                return Sonda(porta, "j16")
            p.reset_input_buffer()
            p.write(b"AT\r\n")
            r = _ler(p, 0.8)
            if _OK_LIMPO.search(r) and texto_limpo(r):
                return Sonda(porta, "at")
            if r and not texto_limpo(r):
                return Sonda(porta, "diag", detalhe="responde com dados binários (interface de diagnóstico)")
            return Sonda(porta, "muda")
    except PermissionError as e:
        return Sonda(porta, "erro", "permissao", str(e))
    except (serial.SerialException, OSError) as e:
        code = getattr(e, "errno", None)
        if code == errno.EACCES:
            return Sonda(porta, "erro", "permissao", str(e))
        if code in (errno.EBUSY, errno.EAGAIN) or any(t in str(e).lower() for t in ("busy", "ocupad", "exclusively lock")):
            return Sonda(porta, "erro", "ocupada", str(e))
        return Sonda(porta, "erro", "outro", str(e))


def varrer(portas: list[ports.Porta] | None = None) -> list[Sonda]:
    """Sonda todas as portas USB; as que a dica indica como J16 vão primeiro."""
    lista = portas if portas is not None else ports.listar()
    lista = sorted(lista, key=lambda p: (p.dica not in ("app", "atys"),))
    # interfaces de diagnóstico conhecidas não recebem texto (devolvem lixo binário)
    return [sondar(p) if p.dica != "diag" else Sonda(p, "diag", detalhe="interface de diagnóstico (não sondada)") for p in lista]
