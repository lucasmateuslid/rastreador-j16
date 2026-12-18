"""Leitura completa do aparelho (SÓ LEITURA) numa estrutura única.

Campo `None` = o aparelho não informou: a interface mostra "não informado",
nunca um valor inventado.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

from . import parsers
from .j16 import J16
from .transport import Desconectado

_AJUSTES = {"sends": r"SENDS\s*[:=]\s*(\d+)", "slpdisconnect": r"SLPDISCONNECT\s*[:=]\s*(\d+)", "mtk_disslp": r"MTK_DISSLP\s*[:=]\s*(\d+)",
            "gps_disslp": r"GPS_DISSLP\s*[:=]\s*(\d+)", "accline": r"ACCLINE\s*[:=]\s*(\d+)", "vibl": r"VIBL\s*[:=]\s*(\d+)", "vibchk": r"VIBCHK\s*[:=]\s*(\d+)\s*:\s*(\d+)"}
ORDEM = ["imei", "iccid", "versao", "apn", "servidor", "timer", "protocolo", "cxzt", "energia", "status"]
OPCIONAIS = {"cxzt", "energia"}   # se o firmware não responder, não é problema a ser mostrado ao usuário


@dataclass
class Estado:
    imei: str | None = None
    iccid: str | None = None
    chip_lido: bool | None = None
    versao: str | None = None
    apn: parsers.Apn | None = None
    servidor: parsers.Servidor | None = None
    timer: tuple[int, int] | None = None
    protocolo: int | None = None
    corte_modo: int | None = None   # SOURCE_OFF_TYPE (só lido a pedido)
    dormencia: int | None = None    # intervalo em segundos quando parado
    fuso: tuple[str, int, int] | None = None   # ('E'|'W', horas, minutos)
    jammer: tuple[str, int] | None = None      # ('ON'|'OFF', modo)
    jamcfg: tuple[int, int, int] | None = None     # (ciclo s, nível de sinal, pontos de frequência)
    jamrelay: tuple[int, ...] | None = None        # 7 números: modo, tempo, velocidade, ligado, desligado, ciclos, fio amarelo
    ajustes: dict = field(default_factory=dict)    # economia/vibração: id -> int ou tupla (sends, slpdisconnect, mtk_disslp, gps_disslp, accline, vibl, vibchk)
    defense: int | None = None                     # tempo até o modo defesa (unidade: minutos, segundo fontes)
    firmware: object | None = None             # parsers.FirmwareInfo
    cxzt: dict = field(default_factory=dict)   # resumo rápido (só apoio)
    alarme_energia: tuple | None = None        # ('ON'|'OFF', canal, t1, t2)
    status: parsers.Status | None = None
    gps: parsers.GpsDoStatus | None = None
    brutos: dict[str, str] = field(default_factory=dict)   # id do comando -> resposta crua
    falhas: dict[str, str] = field(default_factory=dict)   # id -> motivo (sem resposta etc.)
    nao_suportados: set = field(default_factory=set)       # ids a que ESTE firmware respondeu ERROR (descoberto lendo, não suposto)
    lido_em: float = 0.0

    @property
    def sem_chip(self) -> bool:
        return self.chip_lido is False or (self.status is not None and "no sim" in self.status.campos.get("NW", "").lower())


def ler_tudo(j16: J16, ao_passo: Callable[[str, int, int], None] | None = None,
             ids: list[str] | None = None, base: Estado | None = None) -> Estado:
    """Lê todos os campos (ou só `ids`). Com `base`, atualiza só esses campos e mantém o resto."""
    e = base if base is not None else Estado()
    ordem = list(ids) if ids is not None else ORDEM
    for n, cid in enumerate(ordem, 1):
        e.falhas.pop(cid, None)
        if ao_passo:
            ao_passo(cid, n, len(ordem))
        try:
            resp = j16.ler(cid, timeout=5.0 if cid == "status" else 3.0)
        except Desconectado:
            raise
        except Exception as ex:  # um campo ruim não derruba a leitura toda
            e.falhas[cid] = str(ex)
            continue
        if not resp.strip():
            e.falhas[cid] = "sem resposta"
            continue
        util = [l.strip() for l in resp.splitlines() if l.strip() and l.strip().upper() != "OK"]
        if util and all(l.upper().startswith(("ERROR", "+CME ERROR")) for l in util):
            e.falhas[cid] = "este firmware respondeu ERROR (comando não suportado)"
            e.nao_suportados.add(cid)
            continue
        e.nao_suportados.discard(cid)
        e.brutos[cid] = resp
        if cid == "imei":
            e.imei = parsers.parse_imei(resp)
        elif cid == "iccid":
            e.iccid, e.chip_lido = parsers.parse_iccid(resp)
        elif cid == "versao":
            e.versao = parsers.parse_versao(resp)
            e.firmware = parsers.parse_firmware(e.versao)
        elif cid == "apn":
            e.apn = parsers.parse_apn(resp)
        elif cid == "servidor":
            e.servidor = parsers.parse_servidor(resp)
        elif cid == "timer":
            e.timer = parsers.parse_timer(resp)
        elif cid == "protocolo":
            e.protocolo = parsers.parse_gt06sel(resp)
        elif cid == "dormencia":
            import re
            m = re.search(r"[:=,]\s*(\d+)", resp)
            e.dormencia = int(m.group(1)) if m else None
        elif cid == "fuso":
            import re
            m = re.search(r"([EW])\s*,?\s*(\d+)\s*,\s*(\d+)", resp)
            e.fuso = (m.group(1), int(m.group(2)), int(m.group(3))) if m else None
        elif cid == "cxzt":
            e.cxzt = parsers.parse_cxzt(resp)
        elif cid == "energia":
            e.alarme_energia = parsers.parse_alarme_energia(resp)
        elif cid == "anti_jammer":
            import re
            m = re.search(r"JAMMER\s*[:=]\s*(ON|OFF)\s*,\s*(\d)", resp, re.I)
            e.jammer = (m.group(1).upper(), int(m.group(2))) if m else None
        elif cid == "jamcfg":
            import re
            m = re.search(r"JAMCFG\s*:\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", resp, re.I)
            e.jamcfg = (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None
        elif cid == "jamrelay":
            import re
            m = re.search(r"JAMRELAY\s*:\s*((?:\d+[,.]\s*){6}\d+)", resp, re.I)
            e.jamrelay = tuple(int(x) for x in re.split(r"[,.]\s*", m.group(1))) if m else None
        elif cid == "defense":
            import re
            m = re.search(r"DEFENSE\s*:\s*(\d+)", resp, re.I)
            e.defense = int(m.group(1)) if m else None
        elif cid in _AJUSTES:
            import re
            m = re.search(_AJUSTES[cid], resp, re.I)
            if m: e.ajustes[cid] = tuple(int(x) for x in m.groups()) if len(m.groups()) > 1 else int(m.group(1))
            else: e.ajustes.pop(cid, None)
        elif cid == "corte_modo":
            import re
            m = re.search(r"(?:SOURCE_OFF_TYPE|oil)\s*[=:]\s*(\d)", resp, re.I)   # o J16 real responde "oil=1"
            e.corte_modo = int(m.group(1)) if m else None
        elif cid == "status":
            e.status = parsers.parse_status(resp)
            if "GPS" in e.status.campos:
                e.gps = parsers.parse_gps_do_status(e.status.campos["GPS"])
    e.lido_em = time.time()
    return e
