"""Descoberta e classificação de portas seriais, igual em Linux, macOS e Windows.

Identifica por VID:PID + número da interface USB (estável) e confirma pelo
comportamento (a numeração ttyUSB/COM muda a cada conexão).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from serial.tools import list_ports

# VID -> fabricante do modem. Acrescente aqui para dar suporte a outros chips.
FABRICANTES = {
    "2c7c": "Quectel",
    "1e0e": "SIMCom",
    "2ecc": "ASR (boot ROM)",
    "1782": "Unisoc",
    "19d2": "ZTE",
    "12d1": "Huawei",
    "05c6": "Qualcomm",
    "1bc7": "Telit",
    "1546": "u-blox",
    "3563": "Aicxtek",
}

# (vid, pid, interface) -> papel provável. São DICAS de mapeamento observadas em
# aparelhos reais; o papel só é aceito depois da confirmação por sonda.
DICAS = {
    ("2c7c", "0901", 32): "app",   # EG915U com firmware J16 (QuecPython): AT^GT_CM
    ("3563", "2000", 4): "app",    # AICXTEK/guixin GX316 ("EC33"): AT^GT_CM na MESMA porta do AT
    ("1e0e", "9011", 2): "diag",   # SIMCom A76XX: interface de diagnóstico binária (não enviar texto)
    ("1e0e", "9011", 4): "atys",   # J16 com módulo SimCom: o rastreador fala ATYS (binário) aqui; ao texto fica mudo
}


def espera_app_j16(vid: str, pid: str) -> bool:
    """Esse VID:PID costuma rodar o app J16? Então um modem que já responde AT pode só estar esperando o app subir (~30 s)."""
    return any(k[0] == vid and k[1] == pid and v == "app" for k, v in DICAS.items())


@dataclass
class Porta:
    dispositivo: str
    vid: str
    pid: str
    interface: int | None
    fabricante: str
    descricao: str
    dica: str = ""
    papel: str = "desconhecida"   # preenchido pela sonda (probe.py)


def numero_interface(p) -> int | None:
    """Número da interface USB (bInterfaceNumber).

    Linux/macOS: location '1-2:1.32' -> 32.
    Windows: o pyserial monta location '1-2:x.NN', onde NN são os dois dígitos HEX de 'MI_NN' lidos como decimal
    (interface 32 aparece como 'MI_20' e vira 'x.20'), então aqui NN volta a ser lido em hexadecimal.
    """
    loc = p.location or ""
    m = re.search(r":x\.(\d+)$", loc)
    if m:
        return int(m.group(1), 16)
    m = re.search(r":\d+\.(\d+)$", loc)
    if m:
        return int(m.group(1))
    m = re.search(r"MI_([0-9A-Fa-f]{2})", p.hwid or "")
    return int(m.group(1), 16) if m else None


def listar() -> list[Porta]:
    saida = []
    for p in list_ports.comports():
        if p.vid is None:
            continue
        vid, pid = f"{p.vid:04x}", f"{p.pid:04x}"
        itf = numero_interface(p)
        saida.append(Porta(
            p.device, vid, pid, itf,
            FABRICANTES.get(vid, f"desconhecido ({vid})"),
            p.description or "",
            DICAS.get((vid, pid, itf), ""),
        ))
    return sorted(saida, key=lambda x: (x.vid, x.pid, x.interface if x.interface is not None else -1, x.dispositivo))
