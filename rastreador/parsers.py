"""Interpretação das respostas do rastreador. Funções puras, sem I/O: fáceis de testar.

Nada aqui inventa campo: o que não é reconhecido fica em `bruto`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


def _limpa(linhas: list[str] | str) -> str:
    if isinstance(linhas, str):
        return linhas.strip()
    return "\n".join(l.strip() for l in linhas if l.strip())


# ---------------------------------------------------------------- J16 texto
def chave_valor(texto: str) -> dict[str, str]:
    """`A:1;B:2;` e `A=1,B=2` -> dict. Tolerante: ignora o que não casa."""
    out: dict[str, str] = {}
    for parte in re.split(r"[;\n]", texto):
        m = re.match(r"\s*([A-Za-z_][\w ]*?)\s*[:=]\s*(.*?)\s*$", parte)
        if m:
            out[m.group(1)] = m.group(2)
    return out


@dataclass
class Identidade:
    imei: str | None = None
    iccid: str | None = None
    versao: str | None = None
    chip_presente: bool | None = None  # None = não sei


def parse_imei(resp: str) -> str | None:
    m = re.search(r"IMEI:\s*(\d{14,16})", resp)
    return m.group(1) if m else None


def parse_iccid(resp: str) -> tuple[str | None, bool]:
    """-> (iccid, chip_lido). `ICCID:-1` = sem chip / chip não lido (não é erro)."""
    m = re.search(r"ICCID:\s*(\S+)", resp)
    if not m:
        return None, False
    v = m.group(1).strip(";")
    if v in ("-1", "") or not re.fullmatch(r"\d{18,22}", v):
        return None, False
    return v, True


def parse_versao(resp: str) -> str | None:
    """J16: `VERSION:TrackerKing_J16_...`. EC33: `Version: EC33MX_TrackerKing_..._Jan 13 2026_15:22:15` (com espaços)."""
    m = re.search(r"(?im)^\s*version\s*:\s*(\S.*?)\s*$", resp)
    return m.group(1) if m else None


@dataclass
class FirmwareInfo:
    """O que dá para ler da string de versão (ex.: TrackerKing_J16_EG915V3.0_20250517). Campos ausentes ficam None."""
    bruto: str
    marca: str | None = None      # TrackerKing
    modelo: str | None = None     # J16
    modulo: str | None = None     # EG915
    versao: str | None = None     # V3.0
    data: str | None = None       # 2025-05-17

    @property
    def resumo(self) -> str:
        partes = [x for x in (self.modelo, ("módulo " + self.modulo) if self.modulo else None, ("firmware " + self.versao) if self.versao else None, self.data) if x]
        return " · ".join(partes) if partes else self.bruto


def parse_firmware(versao: str | None) -> FirmwareInfo | None:
    """Decompõe a versão. Se o formato for outro, devolve só o texto bruto (o app então usa o perfil genérico)."""
    if not versao:
        return None
    m = re.match(r"^([A-Za-z]+)_([A-Za-z0-9]+)_([A-Za-z]+\d+[A-Za-z]*)(V[\d.]+)_(\d{8})$", versao)
    if not m:
        # EC33: <modelo>_TrackerKing_<região>_<variante>_v01_Jan 13 2026_15:22:15
        e = re.match(r"^([A-Za-z0-9]+)_(TrackerKing)_.*?_(v\d+)_([A-Z][a-z]{2}) (\d{1,2}) (\d{4})", versao)
        if e:
            mes = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"].index(e.group(4)) + 1 if e.group(4) in (
                "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec") else None
            data = f"{e.group(6)}-{mes:02d}-{int(e.group(5)):02d}" if mes else None
            return FirmwareInfo(versao, e.group(2), e.group(1), None, e.group(3), data)
        t = re.match(r"^(TrackerKing)_([A-Za-z0-9]+)(?:_|$)", versao)       # só marca e modelo (outras variações da versão)
        if t:
            return FirmwareInfo(versao, t.group(1), t.group(2))
        return FirmwareInfo(versao)
    d = m.group(5)
    return FirmwareInfo(versao, m.group(1), m.group(2), m.group(3), m.group(4), f"{d[:4]}-{d[4:6]}-{d[6:]}")


def parse_cxzt(resp: str) -> dict[str, str]:
    """CXZT é um resumo rápido, NÃO a fonte da verdade: serve de apoio (tensão externa, tecnologia de rede). Campos 'Chave:valor;'."""
    campos: dict[str, str] = {}
    for parte in resp.replace("\r", "").replace("\n", ";").split(";"):
        if ":" in parte:
            k, v = parte.split(":", 1)
            campos.setdefault(k.strip(), v.strip())
    return campos


def parse_alarme_energia(resp: str) -> tuple[str, int, int, int] | None:
    m = re.search(r"PowerAlm\s*:\s*(ON|OFF)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", resp, re.I)
    return (m.group(1).upper(), int(m.group(2)), int(m.group(3)), int(m.group(4))) if m else None


@dataclass
class Apn:
    atual: str = ""
    usuario: str = ""
    senha: str = ""
    configurado: str = ""   # o que está gravado (SET APN)
    cfg_usuario: str = ""
    cfg_senha: str = ""
    ip: str = ""


def parse_apn(resp: str) -> Apn | None:
    """J16: `APN:<atual>,<u>,<s>; SET APN:<apn>,<u>,<s>;IPv4`. EC33: `APN,<apn>,<u>,<s>#` (só o gravado)."""
    m = re.search(r"APN:([^;]*);\s*SET APN:([^;]*);?\s*(IPv\d\w*)?", resp)
    if not m:
        e = re.search(r"(?m)^\s*APN,([^,#\n]*),([^,#\n]*),([^,#\n]*)#", resp)
        return Apn("", "", "", e.group(1), e.group(2), e.group(3), "") if e else None
    a = (m.group(1).split(",") + ["", "", ""])[:3]
    c = (m.group(2).split(",") + ["", "", ""])[:3]
    return Apn(a[0], a[1], a[2], c[0], c[1], c[2], m.group(3) or "")


@dataclass
class Servidor:
    indice: int
    host: str
    porta: int
    flag: str


def parse_servidor(resp: str) -> Servidor | None:
    m = re.search(r"Server:\s*(\d+),([^,;]+),(\d+),(\d+)", resp)
    return Servidor(int(m.group(1)), m.group(2), int(m.group(3)), m.group(4)) if m else None


def parse_timer(resp: str) -> tuple[int, int] | None:
    m = re.search(r"(?i)TIMER:\s*(\d+),(\d+)", resp)
    return (int(m.group(1)), int(m.group(2))) if m else None


@dataclass
class Status:
    campos: dict[str, str] = field(default_factory=dict)
    bruto: str = ""

    @property
    def bateria_v(self) -> float | None:
        """Tensão da bateria, quando o firmware informa (ex.: `Battery:3.90V`)."""
        m = re.search(r"Battery:\s*(\d+(?:\.\d+)?)\s*V", self.bruto)
        return float(m.group(1)) if m else None

    def _campo(self, padrao: str) -> str | None:
        m = re.search(padrao, self.bruto)
        return m.group(1).strip() if m else None

    @property
    def tensao_externa_v(self) -> float | None:
        """EC33 informa a tensão junto de 'Charging' (ex.: `Charging:11.9V`): alimentação externa/veículo."""
        m = re.search(r"Charging:\s*(\d+(?:\.\d+)?)\s*V", self.bruto)
        return float(m.group(1)) if m else None

    @property
    def acc(self) -> str | None:
        """ON/OFF. Em alguns firmwares vem colado ao campo GPS (`...Used in fix:00,ACC:OFF`)."""
        return self._campo(r"ACC:\s*(ON|OFF)")

    @property
    def defesa(self) -> str | None:
        return self._campo(r"Defense:\s*(ON|OFF)")

    @property
    def sinal_rede(self) -> str | None:
        """`NW:No Sim` (sem chip) ou `NW Signal Level:low`."""
        return self._campo(r"NW(?: Signal Level)?:\s*([^;,]+)")

    @property
    def gprs(self) -> str | None:
        return self._campo(r"GPRS:\s*([^;]+)")

    @property
    def so_bateria(self) -> bool:
        return "only battery" in self.bruto.lower()

    @property
    def carregando(self) -> bool | None:
        b = self.bruto.lower()
        if "charging" in b and "not charging" not in b:
            return True
        return False if "not charging" in b else None


def parse_status(resp: str) -> Status:
    """`Charging;GPRS:Link Up;NW Signal Level:..;GPS:FIXED,..;ACC:ON;Defense:OFF;`
    Itens sem ':' (ex. `Charging`) entram como flag em campos['_flags']."""
    bruto = _limpa(resp)
    campos: dict[str, str] = {}
    flags = []
    for parte in bruto.replace("\n", ";").split(";"):
        parte = parte.strip()
        if not parte:
            continue
        if ":" in parte:
            k, v = parte.split(":", 1)
            campos[k.strip()] = v.strip()
        else:
            flags.append(parte)
    if flags:
        campos["_flags"] = ",".join(flags)
    return Status(campos, bruto)


# --------------------------------------------------------------------- NMEA
def nmea_checksum(corpo: str) -> str:
    c = 0
    for ch in corpo:
        c ^= ord(ch)
    return f"{c:02X}"


def nmea_valida(linha: str) -> bool:
    m = re.fullmatch(r"\$([^*]+)\*([0-9A-Fa-f]{2})", linha.strip())
    return bool(m) and nmea_checksum(m.group(1)) == m.group(2).upper()


def _graus(valor: str, hemi: str) -> float | None:
    if not valor or not hemi:
        return None
    try:
        ponto = valor.index(".")
        g = int(valor[: ponto - 2])
        mnt = float(valor[ponto - 2:])
    except ValueError:
        return None
    d = g + mnt / 60.0
    return -d if hemi in ("S", "W") else d


@dataclass
class Satelite:
    constelacao: str
    prn: int
    elevacao: int | None
    azimute: int | None
    snr: int | None   # None = não rastreado


@dataclass
class Gps:
    fix: bool = False
    qualidade: int = 0            # GGA: 0 sem fix, 1 GPS, 2 DGPS...
    lat: float | None = None
    lon: float | None = None
    altitude: float | None = None
    usados: int = 0
    hdop: float | None = None
    velocidade_kmh: float | None = None
    rumo: float | None = None
    hora_utc: str = ""
    satelites: list[Satelite] = field(default_factory=list)
    em_vista: dict[str, int] = field(default_factory=dict)


_PREFIXO = {"GP": "GPS", "GL": "GLONASS", "GA": "Galileo", "GB": "BeiDou", "BD": "BeiDou", "GQ": "QZSS", "GN": "Multi"}


def _f(x: str) -> float | None:
    try:
        return float(x)
    except ValueError:
        return None


def _i(x: str) -> int | None:
    try:
        return int(x)
    except ValueError:
        return None


class AcumuladorGps:
    """Junta as sentenças NMEA ($GNGGA, $GNRMC, $xxGSV...) num estado único.

    GSV chega em várias linhas por constelação; o ciclo é fechado quando a
    última mensagem (n == total) chega.
    """

    def __init__(self) -> None:
        self.estado = Gps()
        self._gsv: dict[str, list[Satelite]] = {}

    def alimentar(self, linha: str) -> bool:
        """Devolve True se a linha era NMEA válida e foi usada."""
        linha = linha.strip()
        if not linha.startswith("$") or not nmea_valida(linha):
            return False
        corpo = linha[1: linha.index("*")]
        f = corpo.split(",")
        tipo = f[0][-3:]
        pref = f[0][:2]
        e = self.estado
        if tipo == "GGA" and len(f) >= 10:
            e.hora_utc = f[1]
            e.qualidade = _i(f[6]) or 0
            e.usados = _i(f[7]) or 0
            e.hdop = _f(f[8])
            e.altitude = _f(f[9])
            if e.qualidade > 0:
                e.lat, e.lon = _graus(f[2], f[3]), _graus(f[4], f[5])
        elif tipo == "RMC" and len(f) >= 9:
            e.fix = f[2] == "A"
            kn, rumo = _f(f[7]), _f(f[8])
            e.velocidade_kmh = None if kn is None else round(kn * 1.852, 1)
            e.rumo = rumo
            if e.fix:
                e.lat, e.lon = _graus(f[3], f[4]), _graus(f[5], f[6])
        elif tipo == "GSV" and len(f) >= 4:
            nome = _PREFIXO.get(pref, pref)
            total, atual, em_vista = _i(f[1]) or 0, _i(f[2]) or 0, _i(f[3]) or 0
            if atual == 1:
                self._gsv[nome] = []
            lista = self._gsv.setdefault(nome, [])
            for k in range(4, len(f) - 3, 4):
                prn = _i(f[k])
                if prn is None:
                    continue
                lista.append(Satelite(nome, prn, _i(f[k + 1]), _i(f[k + 2]), _i(f[k + 3])))
            e.em_vista[nome] = em_vista
            if atual == total:
                e.satelites = [s for sats in self._gsv.values() for s in sats]
        return True


@dataclass
class GpsDoStatus:
    fixado: bool
    usados: int | None
    snr: list[int]


def parse_gps_do_status(valor: str) -> GpsDoStatus:
    """Campo GPS do STATUS: `UNFIXED,SVS Used in fix:03,GPS Signal Level:29,27,20`.
    Dá satélites usados e SNR sem precisar ligar o GPSTC (que não desliga)."""
    fixado = valor.strip().upper().startswith("FIXED")
    m = re.search(r"Used in fix:\s*(\d+)", valor)
    s = re.search(r"Signal Level:\s*([\d,\s]+)", valor)
    snr = [int(x) for x in re.findall(r"\d+", s.group(1))] if s else []
    return GpsDoStatus(fixado, int(m.group(1)) if m else None, snr)


def parse_gt06sel(resp: str) -> int | None:
    m = re.search(r"GT06SEL=\s*(\d)", resp)
    return int(m.group(1)) if m else None
