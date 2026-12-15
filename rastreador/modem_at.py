"""Leitura da LINHA (chip, rede, operadora, sinal, APN, IP) pela porta AT padrão do modem.

Serve para qualquer módulo que fale AT 3GPP, com adaptação por fabricante onde o comando muda
(ex.: ICCID é AT+CICCID na SIMCom e AT+QCCID na Quectel). Só envia consultas; passa pela trava de segurança.
O que o módulo não suporta vira 'não informado', nunca um valor inventado.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from . import safety
from .transport import Desconectado

# MCC-MNC do Brasil (rede visitada/atual). Lista curta e conhecida; o resto aparece só como número.
OPERADORAS_BR = {"72402": "TIM", "72403": "TIM", "72404": "TIM", "72405": "Claro", "72406": "Vivo", "72410": "Vivo", "72411": "Vivo",
                 "72423": "Vivo", "72416": "Oi", "72431": "Oi", "72432": "Algar", "72433": "Algar", "72434": "Algar"}
REGISTRO = {"0": "não registrado", "1": "registrado (rede própria)", "2": "procurando rede", "3": "registro negado", "4": "desconhecido",
            "5": "registrado (roaming)"}


@dataclass
class Linha:
    fabricante: str | None = None
    modelo: str | None = None
    revisao: str | None = None
    imei: str | None = None
    iccid: str | None = None
    imsi: str | None = None
    pin: str | None = None            # READY | SIM PIN | ...
    csq: int | None = None            # 0-31; 99 = desconhecido
    registro_cs: str | None = None
    registro_eps: str | None = None   # LTE
    plmn: str | None = None           # MCC+MNC da rede atual
    spn: str | None = None            # nome do provedor gravado no chip (ex.: MVNO)
    tecnologia: str | None = None     # LTE, GSM, ...
    estado_rede: str | None = None    # Online/Offline
    banda: str | None = None
    apn: str | None = None
    ip: str | None = None
    relogio: str | None = None
    brutos: dict[str, str] = field(default_factory=dict)
    falhas: dict[str, str] = field(default_factory=dict)
    lido_em: float = 0.0

    @property
    def valida(self) -> bool:
        """Só vale como leitura de modem se o ATI/CGMI/CGMM trouxe algo reconhecível."""
        return bool(self.fabricante or self.modelo) and bool(self.imei or self.pin or self.registro_eps or self.registro_cs)

    @property
    def rssi_dbm(self) -> int | None:
        return -113 + 2 * self.csq if self.csq is not None and 0 <= self.csq <= 30 else None

    @property
    def qualidade(self) -> str | None:
        if self.csq is None or self.csq == 99:
            return None
        return "ótimo" if self.csq >= 20 else "bom" if self.csq >= 15 else "fraco" if self.csq >= 10 else "muito fraco"

    @property
    def operadora(self) -> str | None:
        return OPERADORAS_BR.get(self.plmn or "")

    @property
    def registrado(self) -> bool | None:
        for st in (self.registro_eps, self.registro_cs):
            if st is not None and st[:1] in "15":
                return True
        return False if (self.registro_eps or self.registro_cs) else None

    @property
    def em_roaming(self) -> bool | None:
        st = self.registro_eps or self.registro_cs
        return None if st is None else st[:1] == "5"


def classificar_fabricante(texto: str | None) -> str:
    t = (texto or "").lower()
    return "simcom" if "simcom" in t else "quectel" if "quectel" in t else "generico"


def _imprimivel(l: str) -> bool:
    return len(l) < 300 and all(32 <= ord(c) < 127 or c in "\t" for c in l)


def _sem_eco(resp: list[str], cmd: str) -> list[str]:
    """Tira eco, 'OK' e qualquer linha com bytes não imprimíveis (lixo de porta errada nunca vira dado)."""
    return [l.strip() for l in resp if l.strip() and l.strip() != cmd and l.strip() not in ("OK",) and _imprimivel(l.strip())]


def _valor(linhas: list[str], prefixo: str | None = None) -> str | None:
    for l in linhas:
        if prefixo is None:
            if not l.upper().startswith(("+CME", "ERROR", "+CMS")):
                return l
        elif l.startswith(prefixo):
            return l[len(prefixo):].strip()
    return None


def parse_ati(linhas: list[str]) -> tuple[str | None, str | None, str | None]:
    """'Manufacturer: X | Model: Y | Revision: Z' -> (X, Y, Z)."""
    def pega(rot: str) -> str | None:
        for l in linhas:
            m = re.match(rf"\s*{rot}\s*:\s*(.+)", l, re.I)
            if m:
                return m.group(1).strip()
        return None
    return pega("Manufacturer"), pega("Model"), pega("Revision")


def parse_cpsi(linha: str) -> dict[str, str | None]:
    """SIMCom: +CPSI: LTE,Online,724-02,0x9632,138796046,396,EUTRAN-BAND28,... (só o que tem posição estável)."""
    m = re.match(r"\+CPSI:\s*([^,]+),([^,]+),(\d{3})-(\d{2,3}),[^,]*,[^,]*,[^,]*,(EUTRAN-BAND\d+|[^,]*)", linha)
    if not m:
        return {}
    banda = re.sub(r"\D", "", m.group(5)) if "BAND" in m.group(5) else None
    return {"tecnologia": m.group(1).strip(), "estado": m.group(2).strip(), "plmn": m.group(3) + m.group(4), "banda": banda}


def _reg(resp: list[str], tag: str) -> str | None:
    for l in resp:
        m = re.match(rf"\+{tag}:\s*\d+,(\d)", l) or re.match(rf"\+{tag}:\s*(\d)\s*$", l)
        if m:
            return m.group(1)
    return None


def ler_linha(enlace, ao_passo=None) -> Linha:
    """`enlace` precisa de `.pedir(cmd, timeout, silencio)` (Enlace ou EnlaceDemo). Cada comando passa pela trava."""
    L = Linha()

    def q(cmd: str, timeout: float = 3.0, silencio: float = 0.5) -> list[str]:
        if safety.classificar(cmd).nivel != safety.LEITURA:        # nada que não seja consulta sai por aqui
            raise ValueError(f"comando não é de leitura: {cmd}")
        try:
            r = _sem_eco(enlace.pedir(cmd, timeout=timeout, silencio=silencio), cmd)
        except Desconectado:
            raise
        L.brutos[cmd] = " | ".join(r)
        if not r or any(l.upper().startswith(("ERROR", "+CME ERROR", "+CMS ERROR")) for l in r):
            L.falhas[cmd] = r[0] if r else "sem resposta"
            return []
        return r

    ati = q("ATI")
    L.fabricante, L.modelo, L.revisao = parse_ati(ati)
    # alguns firmwares não respondem ao ATI no formato 'Chave: valor': complementa com os comandos curtos
    if not L.fabricante:
        L.fabricante = _valor(q("AT+CGMI"))
    if not L.modelo:
        L.modelo = _valor(q("AT+CGMM"))
    marca = classificar_fabricante(L.fabricante)
    m = re.fullmatch(r'"?(\d{15})"?', _valor(q("AT+CGSN")) or "")      # IMEI tem exatamente 15 dígitos
    L.imei = m.group(1) if m else None
    if ao_passo: ao_passo("modem", 1, 4)
    # ICCID: o comando muda por fabricante
    ordem_iccid = {"simcom": ["AT+CICCID", "AT+CCID"], "quectel": ["AT+QCCID", "AT+CCID"]}.get(marca, ["AT+CCID", "AT+CICCID", "AT+QCCID"])
    for cmd in ordem_iccid:
        r = q(cmd)
        v = _valor(r, "+ICCID:") or _valor(r, "+QCCID:") or _valor(r, "+CCID:")
        if v:
            L.iccid = re.sub(r"\D", "", v) or None
            break
    L.imsi = _valor(q("AT+CIMI"))
    L.pin = _valor(q("AT+CPIN?"), "+CPIN:")
    if ao_passo: ao_passo("chip", 2, 4)
    m = re.match(r"\s*(\d+)", _valor(q("AT+CSQ"), "+CSQ:") or "")
    L.csq = int(m.group(1)) if m and int(m.group(1)) != 99 else None     # 99 = o módulo não sabe medir
    L.registro_cs = _reg(q("AT+CREG?"), "CREG")
    L.registro_eps = _reg(q("AT+CEREG?"), "CEREG")
    cops = _valor(q("AT+COPS?"), "+COPS:") or ""
    m = re.search(r'"(\d{5,6})"', cops)
    L.plmn = m.group(1) if m else None
    spn = _valor(q("AT+CSPN?"), "+CSPN:") or ""
    m = re.search(r'"([^"]+)"', spn)
    L.spn = m.group(1) if m else None
    if marca == "simcom":
        p = parse_cpsi(_valor(q("AT+CPSI?", timeout=6.0, silencio=1.5), "") or "")
        if p:
            L.tecnologia, L.estado_rede, L.banda = p.get("tecnologia"), p.get("estado"), p.get("banda")
            L.plmn = L.plmn or p.get("plmn")
    if ao_passo: ao_passo("rede", 3, 4)
    m = re.search(r'\+CGDCONT:\s*\d+,"[^"]*","([^"]*)"', " ".join(q("AT+CGDCONT?")))
    L.apn = m.group(1) if m else None
    m = re.search(r'\+CGPADDR:\s*\d+,\s*"?([0-9a-fA-F.:]+)"?', " ".join(q("AT+CGPADDR")))
    L.ip = m.group(1) if m else None
    L.relogio = _valor(q("AT+CCLK?"), "+CCLK:")
    L.lido_em = time.time()
    if ao_passo: ao_passo("dados", 4, 4)
    return L
