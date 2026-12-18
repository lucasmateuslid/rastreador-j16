"""Protocolo binário ATYS (J16 com módulo SimCom): SÓ LEITURA.

Formato do pedido (confirmado num aparelho real; descrito também pelo projeto de
referência MIT `j16-protocolo`, de onde veio a ideia do enquadramento)::

    "ATYS" + HEX_MAIÚSCULO(payload) + CRLF
    payload = 'YS' + 9 bytes (o último é um número de sequência) + tipo(2, big endian)
              + tamanho do texto(2) + texto + checksum(soma dos bytes anteriores & 0xFF) + CR LF

A resposta vem como o payload em binário puro (sem 'ATYS' e sem hex). O número de
sequência da resposta é um contador do aparelho, NÃO um eco: casar pelo TIPO.

Trava de segurança: este módulo NÃO sabe montar quadros de escrita nem de ação.
`quadro()` só aceita os tipos de `TIPOS_LEITURA`; o resto levanta `ValueError`.
A escrita por ATYS continua desligada até o usuário aprovar cada comando.
"""
from __future__ import annotations

import errno
import os
import re
import time
import dataclasses
from dataclasses import dataclass, field
from typing import Callable

import serial

from .transport import Desconectado, Evento

CABECALHO = b"ATYS"
MARCA = b"YS"
MSG_MONITOR = 0x0100          # monitor do sistema (leitura)
MSG_LER = 0x0202              # leitura de parâmetros '#CHAVE#CHAVE'
ACK_MONITOR = 0x8100
ACK_LER = 0x8202
ACK_NAO_SUPORTADO = 0xF002    # o firmware devolve o código que não implementa
TIPOS_LEITURA = frozenset({MSG_MONITOR, MSG_LER})
TIPOS_RESPOSTA = frozenset({ACK_MONITOR, ACK_LER, ACK_NAO_SUPORTADO, 0xF000, 0xF001, 0x8201, 0x8101})
CABECA, CAUDA = 15, 3         # bytes antes do texto / checksum+CRLF

# Chaves lidas pelo app. SENHAS (PWPPP, PSW) ficam de fora de propósito.
CHAVES_LEITURA = ("IMEI", "SOFTVERSION", "FREQ", "ACC_OFF_FREQ", "APN", "USERPPP", "SERVIP", "SERVPORT")
MSG_ESCREVER = 0x0201         # gravação '#CHAVE=valor': SÓ por quadro_escrita() e só com confirmação explícita do usuário
ACK_ESCREVER = 0x8201
_CHAVE = re.compile(r"[A-Z0-9_]{1,24}")

ESTADOS = [
    "Init", "Wait Reg Net", "Begin PPP", "Wait PPP", "Call Deal Begin", "Call Deal Wait", "DNS Begin", "DNS Wait",
    "Socket Begin", "Socket Wait", "Reg Server Begin", "Reg Server Wait", "Login Server Begin", "Login Server Wait",
    "Goto Idle", "Normal Connect", "Re Connect Begin", "Re Connect Wait", "Deep Sleep Begin", "Deep Sleep Wait",
    "Wait Active", "Reset Delay", "Reset Doing", "Goto Fly Mode", "Fly Mode", "Attach Begin",
]


_TEXTO_APN = re.compile(r"[\x20-\x7e]{0,40}")
_HOST = re.compile(r"[A-Za-z0-9]([A-Za-z0-9.\-]{0,60}[A-Za-z0-9])?")


def _inteiro(minimo: int, maximo: int):
    def v(x: str) -> str:
        if not re.fullmatch(r"\d{1,6}", x) or not minimo <= int(x) <= maximo:
            raise ValueError(f"precisa ser um número de {minimo} a {maximo}")
        return str(int(x))
    return v


def _texto(x: str) -> str:
    if not _TEXTO_APN.fullmatch(x) or any(c in x for c in "#=,;"):
        raise ValueError("só texto simples (até 40 caracteres), sem # = , ;")
    return x


def _host(x: str) -> str:
    if not _HOST.fullmatch(x):
        raise ValueError("endereço inválido (use um domínio ou IP, sem espaços)")
    return x


# Chaves que o app aceita GRAVAR por ATYS. Pequena de propósito; cada acréscimo é uma decisão.
VALIDADORES = {"FREQ": _inteiro(5, 3600), "ACC_OFF_FREQ": _inteiro(5, 65535), "SERVPORT": _inteiro(1, 65535),
               "SERVIP": _host, "APN": _texto, "USERPPP": _texto, "PWPPP": _texto}


def validar_valor(chave: str, valor: str) -> str:
    if chave not in VALIDADORES:
        raise ValueError(f"a chave {chave} não é gravável por este app")
    return VALIDADORES[chave](valor)


class EscritaNaoConfirmada(Exception):
    pass


def _montar(tipo: int, dados: bytes, seq: int) -> bytes:
    p = bytearray(MARCA) + b"\x00" * 8 + bytes([seq & 0xFF])
    p += bytes([tipo >> 8, tipo & 0xFF, len(dados) >> 8, len(dados) & 0xFF]) + dados
    p.append(sum(p) & 0xFF)
    p += b"\r\n"
    return CABECALHO + p.hex().upper().encode() + b"\r\n"


def quadro_escrita(pares: list[tuple[str, str]], seq: int = 0) -> bytes:
    """Gravação '#CHAVE=valor': só chaves de VALIDADORES, valores validados. Quem envia precisa confirmar (EnlaceAtys.escrever)."""
    if not pares:
        raise ValueError("nada para gravar")
    texto = "".join(f"#{k}={validar_valor(k, str(v))}" for k, v in pares)
    return _montar(MSG_ESCREVER, texto.encode("ascii"), seq)


def quadro(tipo: int, texto: str | bytes = b"", seq: int = 0) -> bytes:
    """Monta o pedido. Só tipos de LEITURA; leitura com '=' no texto é recusada (seria uma gravação disfarçada)."""
    if tipo not in TIPOS_LEITURA:
        raise ValueError(f"tipo {tipo:#06x} não é de leitura: o app não monta quadros ATYS de escrita/ação")
    dados = texto.encode("ascii") if isinstance(texto, str) else bytes(texto)
    if tipo == MSG_MONITOR and dados:
        raise ValueError("o monitor não leva texto")
    if tipo == MSG_LER:
        t = dados.decode("ascii")
        chaves = t.split("#")
        if not t.startswith("#") or not all(_CHAVE.fullmatch(c) for c in chaves[1:]) or len(chaves) < 2:
            raise ValueError(f"leitura inválida (esperado '#CHAVE#CHAVE', sem '='): {t!r}")
    return _montar(tipo, dados, seq)


def quadro_leitura(chaves: list[str] | tuple[str, ...], seq: int = 0) -> bytes:
    return quadro(MSG_LER, "".join(f"#{c}" for c in chaves), seq)


def quadro_monitor(seq: int = 0) -> bytes:
    return quadro(MSG_MONITOR, b"", seq)


def verificar_saida(dados: bytes, escrita: bool = False) -> None:
    """Segunda trava, na hora de enviar: re-lê o hex do quadro e confere tipo, tamanho e checksum.
    `escrita=True` (só EnlaceAtys.escrever) aceita ALÉM disso o tipo 0x0201 com chaves e valores permitidos."""
    if not (dados.startswith(CABECALHO) and dados.endswith(b"\r\n")):
        raise ValueError("quadro ATYS malformado")
    corpo = bytes.fromhex(dados[len(CABECALHO):-2].decode("ascii"))
    if corpo[:2] != MARCA or len(corpo) < CABECA + CAUDA:
        raise ValueError("quadro ATYS malformado")
    tipo = (corpo[11] << 8) | corpo[12]
    n = (corpo[13] << 8) | corpo[14]
    if tipo not in TIPOS_LEITURA and not (escrita and tipo == MSG_ESCREVER):
        raise ValueError(f"bloqueado: tipo {tipo:#06x} não é permitido aqui")
    if len(corpo) != CABECA + n + CAUDA or corpo[-2:] != b"\r\n" or (sum(corpo[:-3]) & 0xFF) != corpo[-3]:
        raise ValueError("quadro ATYS com tamanho/checksum errado")
    if tipo == MSG_ESCREVER:
        txt = corpo[CABECA:CABECA + n].decode("ascii", "replace")
        partes = txt.split("#")
        if partes[0] != "" or len(partes) < 2:
            raise ValueError("bloqueado: gravação malformada")
        for parte in partes[1:]:
            k, sep, v = parte.partition("=")
            if not sep:
                raise ValueError("bloqueado: gravação sem valor")
            validar_valor(k, v)
        return
    if b"=" in corpo[CABECA:CABECA + n]:
        raise ValueError("bloqueado: '=' no texto de um quadro de leitura")


@dataclass
class Resposta:
    tipo: int
    contador: int        # contador do aparelho (não é eco do pedido)
    dados: bytes

    @property
    def texto(self) -> str:
        """Respostas de parâmetro: 16 bits de tamanho + texto + zeros."""
        d = self.dados
        if len(d) < 2:
            return ""
        n = (d[0] << 8) | d[1]
        return d[2:2 + n].decode("latin-1", "replace").rstrip("\x00")


def decodificar(buf: bytes) -> tuple[list[Resposta], bytes]:
    """Tira respostas completas de um fluxo de bytes. Devolve (respostas, sobra).

    Um 0x0A dentro do payload NÃO corta o quadro: o tamanho vem do cabeçalho.
    Lixo antes da marca é descartado; uma 'YS' solta dentro de preenchimento é ignorada (tipo desconhecido).
    """
    saida: list[Resposta] = []
    i = 0
    while True:
        ini = buf.find(MARCA, i)
        if ini < 0:
            return saida, buf[-CABECA:] if len(buf) - i > CABECA else buf[i:]
        if len(buf) < ini + CABECA:
            return saida, buf[ini:]
        tipo = (buf[ini + 11] << 8) | buf[ini + 12]
        if tipo not in TIPOS_RESPOSTA:
            i = ini + 2
            continue
        n = (buf[ini + 13] << 8) | buf[ini + 14]
        fim = ini + CABECA + n + CAUDA
        if len(buf) < fim:
            return saida, buf[ini:]
        if (sum(buf[ini:fim - 3]) & 0xFF) != buf[fim - 3]:      # checksum errado: não é um quadro de verdade
            i = ini + 2
            continue
        saida.append(Resposta(tipo, buf[ini + 10], bytes(buf[ini + CABECA:ini + CABECA + n])))
        i = fim


def parse_valores(texto: str) -> dict[str, str]:
    """'FREQ=60,APN=x.br' -> {'FREQ': '60', 'APN': 'x.br'}; descarta valor com byte estranho (quadro mal fatiado)."""
    out: dict[str, str] = {}
    for parte in texto.split(","):
        chave, sep, valor = parte.partition("=")
        chave, valor = chave.strip(), valor.strip()
        if not (sep and chave) or any(not (32 <= ord(c) < 127) for c in valor):
            continue
        out[chave] = valor
    return out


def _u(p: bytes, off: int, n: int) -> int:
    return int.from_bytes(p[off:off + n], "little") if len(p) >= off + n else 0


@dataclass
class Monitor:
    """Quadro 0x8100 (96 bytes). Campos conferidos num aparelho real: estado, SIM, registro, CSQ, ACC, AreaID, bateria, IMSI."""
    estado: str = ""
    sim: bool = False
    registrado: bool = False
    defesa: bool = False
    csq: int | None = None
    acc: bool = False
    energia_externa: bool = False
    dormindo: bool = False
    area_id: int = 0
    cell_id: int = 0
    bateria_v: float | None = None
    odometro_km: float = 0.0
    tempo_ligado_s: int = 0
    imsi: str = ""
    mcc_mnc: str = ""
    vibracao: bool = False
    tensao_v: float | None = None        # byte 94 / 10: ainda não conferido contra um multímetro neste aparelho
    contadores: dict = field(default_factory=dict)


def parse_monitor(p: bytes) -> Monitor | None:
    if len(p) < 96:
        return None
    est = p[0]
    csq = p[4]
    bat = _u(p, 12, 2)
    seg = _u(p, 32, 4)
    return Monitor(
        estado=ESTADOS[est] if est < len(ESTADOS) else f"código {est}",
        sim=bool(p[1]), registrado=bool(p[2]), defesa=bool(p[3]),
        csq=None if csq >= 99 else csq,
        acc=bool(p[5]), energia_externa=bool(p[6]), dormindo=bool(p[7]),
        area_id=_u(p, 8, 2), cell_id=_u(p, 10, 2),
        bateria_v=round(bat / 1000, 2) if 2000 < bat < 5000 else None,
        odometro_km=_u(p, 28, 4) / 1000, tempo_ligado_s=seg,
        imsi=p[36:52].split(b"\x00")[0].decode("latin-1", "replace"),
        mcc_mnc=f"{_u(p, 54, 2)}-{_u(p, 52, 2):02d}",
        vibracao=bool(p[59]),
        tensao_v=round(p[94] / 10, 1) if p[94] else None,
        contadores={"sms_env": _u(p, 16, 2), "sms_rec": _u(p, 18, 2), "socket_env": _u(p, 20, 2), "socket_rec": _u(p, 22, 2)},
    )


@dataclass
class Leitura:
    """Tudo que o perfil ATYS leu. `None`/vazio = o aparelho não informou."""
    imei: str | None = None
    versao: str | None = None
    frequencia_s: int | None = None
    frequencia_off_s: int | None = None
    usuario_apn: str | None = None
    apn: str | None = None
    servidor_ip: str | None = None
    servidor_porta: int | None = None
    monitor: Monitor | None = None
    parametros: dict = field(default_factory=dict)
    falhas: dict = field(default_factory=dict)
    lido_em: float = 0.0

    @property
    def valida(self) -> bool:
        return self.monitor is not None or bool(self.parametros)


class EnlaceAtys:
    """Porta serial em modo binário: manda quadros de leitura e junta a resposta por TIPO (não por linha)."""

    def __init__(self, dispositivo: str, baud: int = 115200, ao_evento: Callable[[Evento], None] | None = None) -> None:
        self.dispositivo, self.baud, self._ao_evento = dispositivo, baud, ao_evento
        self._ser: serial.Serial | None = None
        self._seq = 0

    def abrir(self) -> None:
        extra = {"exclusive": True} if os.name == "posix" else {}
        self._ser = serial.Serial(self.dispositivo, self.baud, timeout=0.1, write_timeout=2, **extra)
        self._log("sistema", f"aberta {self.dispositivo} a {self.baud} bps (protocolo ATYS, só leitura)")

    def fechar(self) -> None:
        if self._ser:
            try:
                self._ser.close()
            except Exception:
                pass
        self._ser = None
        self._log("sistema", "porta fechada")

    @property
    def aberta(self) -> bool:
        return bool(self._ser and self._ser.is_open)

    def _log(self, tipo: str, texto: str) -> None:
        if self._ao_evento:
            try:
                self._ao_evento(Evento(time.time(), tipo, texto))
            except Exception:
                pass

    def pedir(self, dados: bytes, esperado: int, timeout: float = 3.0) -> Resposta | None:
        """Envia um quadro de LEITURA (já validado) e devolve a 1ª resposta do tipo `esperado` (ou 0xF002), ou None."""
        verificar_saida(dados)
        return self._trocar(dados, esperado, timeout)

    def escrever(self, pares: list[tuple[str, str]], *, confirmado: bool = False, timeout: float = 4.0) -> Resposta | None:
        """Única porta de saída de GRAVAÇÃO ATYS. A interface só passa confirmado=True depois do clique do usuário naquele lote."""
        if not confirmado:
            raise EscritaNaoConfirmada(", ".join(f"{k}=…" for k, _ in pares))
        dados = quadro_escrita(pares)
        verificar_saida(dados, escrita=True)
        return self._trocar(dados, ACK_ESCREVER, timeout, rotulo="ATYS gravar " + ", ".join(k for k, _ in pares))

    def _trocar(self, dados: bytes, esperado: int, timeout: float, rotulo: str | None = None) -> Resposta | None:
        if not self.aberta:
            raise Desconectado(self.dispositivo)
        corpo = bytes.fromhex(dados[len(CABECALHO):-2].decode("ascii"))
        monitor = ((corpo[11] << 8) | corpo[12]) == MSG_MONITOR
        rotulo = rotulo or ("ATYS monitor" if monitor else "ATYS ler " + corpo[CABECA:-3].decode("ascii"))
        try:
            self._ser.reset_input_buffer()
            self._log("tx", rotulo)
            self._ser.write(dados)
            buf = b""
            fim = time.time() + timeout
            while time.time() < fim:
                c = self._ser.read(512)
                if not c:
                    continue
                buf += c
                resp, buf = decodificar(buf)
                for r in resp:
                    if r.tipo in (esperado, ACK_NAO_SUPORTADO):
                        self._log("rx", f"ATYS resposta {r.tipo:#06x}, {len(r.dados)} bytes")
                        return r
        except (serial.SerialException, OSError) as e:
            raise Desconectado(str(e)) from e
        self._log("rx", "ATYS sem resposta")
        return None


def ler_chave(enlace, chave: str) -> tuple[str | None, str]:
    """Lê UMA chave: (valor, '') ou (None, motivo)."""
    r = enlace.pedir(quadro_leitura([chave]), ACK_LER)
    if r is None:
        return None, "sem resposta"
    if r.tipo == ACK_NAO_SUPORTADO:
        return None, "este firmware não suporta essa chave"
    v = parse_valores(r.texto).get(chave)
    return (v, "") if v else (None, "valor vazio")


def ler_rastreador(enlace, ao_passo: Callable[[str, int, int], None] | None = None) -> Leitura:
    """Lê parâmetros e o monitor (SÓ LEITURA). Uma consulta por chave, para uma chave sem suporte não esconder as outras."""
    L = Leitura()
    passos = [*CHAVES_LEITURA, "monitor"]
    for n, chave in enumerate(passos, 1):
        if ao_passo:
            ao_passo(chave, n, len(passos))
        if chave == "monitor":
            r = enlace.pedir(quadro_monitor(), ACK_MONITOR)
            if r is None:
                L.falhas["monitor"] = "sem resposta"
            elif r.tipo == ACK_NAO_SUPORTADO:
                L.falhas["monitor"] = "este firmware não implementa o monitor"
            else:
                L.monitor = parse_monitor(r.dados)
                if L.monitor is None:
                    L.falhas["monitor"] = "quadro de monitor curto demais"
            continue
        r = enlace.pedir(quadro_leitura([chave]), ACK_LER)
        if r is None:
            L.falhas[chave] = "sem resposta"
        elif r.tipo == ACK_NAO_SUPORTADO:
            L.falhas[chave] = "este firmware não suporta essa chave"
        else:
            v = parse_valores(r.texto).get(chave)
            if v:
                L.parametros[chave] = v
            else:
                L.falhas[chave] = "valor vazio"
    P = L.parametros
    L.imei = P.get("IMEI") if re.fullmatch(r"\d{15}", P.get("IMEI", "")) else None
    L.versao = P.get("SOFTVERSION")
    L.frequencia_s = int(P["FREQ"]) if P.get("FREQ", "").isdigit() else None
    L.frequencia_off_s = int(P["ACC_OFF_FREQ"]) if P.get("ACC_OFF_FREQ", "").isdigit() else None
    L.usuario_apn = P.get("USERPPP")
    L.apn = P.get("APN")
    L.servidor_ip = P.get("SERVIP")
    L.servidor_porta = int(P["SERVPORT"]) if P.get("SERVPORT", "").isdigit() else None
    L.lido_em = time.time()
    return L


def atualizar_monitor(enlace, anterior: Leitura | None) -> Leitura | None:
    """Relê SÓ o monitor (um quadro, rápido) e devolve a leitura anterior com o monitor novo. None se o aparelho não respondeu."""
    r = enlace.pedir(quadro_monitor(), ACK_MONITOR)
    if r is None or r.tipo == ACK_NAO_SUPORTADO:
        return None
    m = parse_monitor(r.dados)
    if m is None:
        return None
    base = anterior or Leitura()
    return dataclasses.replace(base, monitor=m, lido_em=time.time())


def sondar_atys(dispositivo: str, baud: int = 115200) -> bool:
    """A porta responde ao monitor ATYS? (1 quadro de LEITURA; qualquer erro de porta = não)."""
    try:
        extra = {"exclusive": True} if os.name == "posix" else {}
        with serial.Serial(dispositivo, baud, timeout=0.2, write_timeout=1, **extra) as p:
            q = quadro_monitor()
            verificar_saida(q)
            p.reset_input_buffer()
            p.write(q)
            buf, fim = b"", time.time() + 1.8
            while time.time() < fim:
                c = p.read(512)
                if c:
                    buf += c
                    resp, buf = decodificar(buf)
                    if any(r.tipo == ACK_MONITOR for r in resp):
                        return True
    except (serial.SerialException, OSError):
        pass
    return False


def erro_de_abertura(e: Exception) -> str:
    """Traduz erro de abertura para o vocabulário da interface: permissao | ocupada | outro:<texto>."""
    txt = str(e).lower()
    if isinstance(e, PermissionError) or getattr(e, "errno", None) == errno.EACCES or "permission" in txt:
        return "permissao"
    if getattr(e, "errno", None) in (errno.EBUSY, errno.EAGAIN) or "busy" in txt or "exclusively lock" in txt:
        return "ocupada"
    return f"outro:{e}"


MODELO_ATYS = "J16-ATYS"     # chave de equipamento própria: o padrão do J16 (texto) NUNCA vale para este perfil


def para_estado(L: Leitura):
    """Resumo SOMENTE-LEITURA no formato do lote (`Estado`), sem 'comandos de gravação confirmados' (lote.pode_gravar = False)."""
    from . import parsers
    from .leitura import Estado
    e = Estado()
    e.imei = L.imei
    e.versao = L.versao
    e.firmware = parsers.FirmwareInfo(bruto=L.versao or "", modelo=MODELO_ATYS, versao=L.versao)
    if L.apn is not None:
        e.apn = parsers.Apn(configurado=L.apn)
    if L.servidor_ip and L.servidor_porta is not None:
        e.servidor = parsers.Servidor(0, L.servidor_ip, L.servidor_porta, "0")
    if L.monitor is not None:
        e.chip_lido = L.monitor.sim
    e.brutos = {k: v for k, v in L.parametros.items()}
    e.falhas = dict(L.falhas)
    e.lido_em = L.lido_em
    return e
