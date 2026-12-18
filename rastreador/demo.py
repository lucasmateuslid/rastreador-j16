"""Enlace de DEMONSTRAÇÃO (sem serial, sem Qt). Usado em testes e em `--demo`.

Os valores abaixo são fictícios de propósito: nada aqui vem de um aparelho real.
"""
from __future__ import annotations

import time
from collections import deque
from typing import Callable

from .transport import Desconectado, Evento


class EnlaceDemoModem:
    """Modem AT fictício (parecido com um SIMCom A76xx) para testar o modo 'modem' sem hardware. Dados inventados."""
    PAPEL = "at"
    RESP = {
        "ATI": ["Manufacturer: SIMCOM INCORPORATED", "Model: A7665SA-LNXV", "Revision: V11.0.01", "IMEI: 111111111111119", "", "OK"],
        "AT+CGSN": ['"111111111111119"', "", "OK"], "AT+CICCID": ["+ICCID: 89000000000000000001", "", "OK"], "AT+CIMI": ["000000000000001", "", "OK"],
        "AT+CPIN?": ["+CPIN: READY", "", "OK"], "AT+CSQ": ["+CSQ: 21,99", "", "OK"], "AT+CREG?": ["+CREG: 0,1", "", "OK"],
        "AT+CEREG?": ['+CEREG: 3,1,"9632","0845dc0e",7', "", "OK"], "AT+COPS?": ['+COPS: 0,2,"72402",7', "", "OK"],
        "AT+CSPN?": ['+CSPN: "Provedor Exemplo",0', "", "OK"],
        "AT+CPSI?": ["+CPSI: LTE,Online,724-02,0x9632,138796046,396,EUTRAN-BAND28,9410,3,3,8,45,47,-1", "", "OK"],
        "AT+CGDCONT?": ['+CGDCONT: 1,"IP","apn.exemplo","10.0.0.1",0,0,,,,', "", "OK"], "AT+CGPADDR": ['+CGPADDR: 1, "10.0.0.1"', "", "OK"],
        "AT+CCLK?": ['+CCLK: "26/12/15,10:07:33-12"', "", "OK"],
    }

    def __init__(self, dispositivo: str = "DEMO-AT", baud: int = 115200, ao_evento: Callable[[Evento], None] | None = None, **_kw) -> None:
        self.dispositivo, self.baud, self._ao = dispositivo, baud, ao_evento
        self.enviados: list[str] = []
        self.log: deque[Evento] = deque(maxlen=5000)
        self._aberta = False

    def _reg(self, tipo: str, texto: str) -> None:
        ev = Evento(time.time(), tipo, texto)
        self.log.append(ev)
        if self._ao:
            self._ao(ev)

    def abrir(self) -> None:
        self._aberta = True; self._reg("sistema", f"(demonstração) aberta {self.dispositivo}")

    def fechar(self) -> None:
        self._aberta = False; self._reg("sistema", "porta fechada")

    @property
    def aberta(self) -> bool:
        return self._aberta

    def exportar_log(self) -> str:
        return "\n".join(e.formatado() for e in self.log)

    def pedir(self, comando: str, timeout: float = 3.0, silencio: float = 0.35) -> list[str]:
        if not self._aberta:
            raise Desconectado(self.dispositivo)
        self.enviados.append(comando); self._reg("tx", comando)
        linhas = self.RESP.get(comando, ["ERROR"])
        for l in linhas:
            self._reg("rx", l)
        return linhas


class EnlaceDemo:
    RESP = {
        "AT^GT_CM=IMEI#": ["IMEI:111111111111119"], "AT^GT_CM=ICCID#": ["ICCID:-1"],
        "AT^GT_CM=Version#": ["VERSION:TrackerKing_J16_DEMO"],
        "AT^GT_CM=APN#": ["APN:,,; SET APN:apn.exemplo,usuario,senha;IPv4"],
        "AT^GT_CM=SERVER#": ["Currently in use Server:0,servidor.exemplo,5023,0;"], "AT^GT_CM=TIMER#": ["TIMER:45,3600"],
        "AT^GT_CM=SZCS#GT06SEL#": ["READOK:GT06SEL=0"],
        "AT^GT_CM=STATUS#": ["Charging;NW:No Sim;GPS:UNFIXED,SVS Used in fix:03,GPS Signal Level:29,27,20;ACC:ON;Defense:OFF;"],
    }

    def __init__(self, dispositivo: str = "DEMO", baud: int = 115200,
                 ao_evento: Callable[[Evento], None] | None = None, **_kw) -> None:
        self.dispositivo, self.baud, self._ao = dispositivo, baud, ao_evento
        self.enviados: list[str] = []
        self.log: deque[Evento] = deque(maxlen=5000)
        self._aberta = False
        # estado mutável do aparelho fictício (formatos de GMT/DORMANCY são só ilustrativos)
        self.resp = {k: list(v) for k, v in self.RESP.items()}
        self.resp.update({"AT^GT_CM=GMT#": ["GMT:W,3,0"], "AT^GT_CM=DORMANCY#": ["DORMANCY:7200"], "AT^GT_CM=JAMMER#": ["ACK:JAMMER:OFF,0"],
                          "AT^GT_CM=JAMCFG#": ["ACK:JAMCFG:30,17,5"], "AT^GT_CM=JAMRELAY#": ["ACK:JAMRELAY:1,180,80,5,5,20,0"], "AT^GT_CM=DEFENSE#": ["DEFENSE:10"],
                          "AT^GT_CM=SENDS#": ["SENDS:3"], "AT^GT_CM=SZCS#SLPDISCONNECT#": ["READOK:SLPDISCONNECT=0"], "AT^GT_CM=SZCS#MTK_DISSLP#": ["MTK_DISSLP=1"],
                          "AT^GT_CM=SZCS#GPS_DISSLP#": ["GPS_DISSLP=1"], "AT^GT_CM=SZCS#ACCLINE#": ["ACCLINE:1"], "AT^GT_CM=SZCS#VIBL#": ["VIBL:4"], "AT^GT_CM=SZCS#VIBCHK#": ["VIBCHK=10:3"],
                          "AT^GT_CM=CXZT#": ["TrackerKing_J16_DEMO;IMEI:111111111111119;Vol: 0.0V;GSM:LTE;Acc:ON;"], "AT^GT_CM=POWERALM#": ["PowerAlm:ON,1,5,10;"]})

    def _reg(self, tipo: str, texto: str) -> None:
        ev = Evento(time.time(), tipo, texto)
        self.log.append(ev)
        if self._ao:
            self._ao(ev)

    def abrir(self) -> None:
        self._aberta = True
        self._reg("sistema", f"(demonstração) aberta {self.dispositivo}")

    def fechar(self) -> None:
        self._aberta = False
        self._reg("sistema", "porta fechada")

    @property
    def aberta(self) -> bool:
        return self._aberta

    def exportar_log(self) -> str:
        return "\n".join(e.formatado() for e in self.log)

    def pedir(self, comando: str, timeout: float = 3.0, silencio: float = 0.35) -> list[str]:
        if not self._aberta:
            raise Desconectado(self.dispositivo)
        self.enviados.append(comando)
        self._reg("tx", comando)
        import re
        m = re.fullmatch(r"AT\^GT_CM=TIMER,(\d+),(\d+)#", comando)
        if m:
            self.resp["AT^GT_CM=TIMER#"] = [f"TIMER:{m.group(1)},{m.group(2)}"]
            linhas = ["TIMER_OK"]
        elif (m := re.fullmatch(r"AT\^GT_CM=JAMMER,ON,(\d)#", comando)):
            self.resp["AT^GT_CM=JAMMER#"] = [f"ACK:JAMMER:ON,{m.group(1)}"]; linhas = [f"ACK:JAMMER:ON,{m.group(1)} OK"]
        elif comando == "AT^GT_CM=JAMMER,OFF#":
            self.resp["AT^GT_CM=JAMMER#"] = ["ACK:JAMMER:OFF,0"]; linhas = ["ACK:JAMMER:OFF OK"]
        elif (m := re.fullmatch(r"AT\^GT_CM=JAMCFG,(\d+),(\d+),(\d+)#", comando)):
            v = ",".join(m.groups()); self.resp["AT^GT_CM=JAMCFG#"] = [f"ACK:JAMCFG:{v}"]; linhas = [f"ACK:JAMCFG:{v} OK"]
        elif (m := re.fullmatch(r"AT\^GT_CM=SENDS,(\d+)#", comando)):
            self.resp["AT^GT_CM=SENDS#"] = [f"SENDS:{m.group(1)}"]; linhas = ["SENDS_OK"]
        elif (m := re.fullmatch(r"AT\^GT_CM=SZCS#(SLPDISCONNECT|MTK_DISSLP|GPS_DISSLP|VIBL)=(\d+)#", comando)):
            k, v = m.groups(); self.resp[f"AT^GT_CM=SZCS#{k}#"] = [f"{k}={v}"]; linhas = [f"SETOK: {k}={v}"]
        elif (m := re.fullmatch(r"AT\^GT_CM=DEFENSE,(\d+)#", comando)):
            self.resp["AT^GT_CM=DEFENSE#"] = [f"DEFENSE:{m.group(1)}"]; linhas = ["DEFENSE_OK"]
        else:
            linhas = self.resp.get(comando, [])
        for l in linhas:
            self._reg("rx", l)
        return linhas


class EnlaceDemoAtys:
    """Rastreador fictício que fala ATYS (J16 com módulo SimCom). Só responde a quadros de LEITURA."""
    PAPEL = "atys"
    VALORES = {"IMEI": "111111111111119", "SOFTVERSION": "DEMO_ATYS_V1.0", "FREQ": "60", "ACC_OFF_FREQ": "3600", "APN": "apn.exemplo",
               "USERPPP": "usuario", "SERVIP": "servidor.exemplo", "SERVPORT": "5023"}

    def __init__(self, dispositivo: str = "DEMO", baud: int = 115200,
                 ao_evento: Callable[[Evento], None] | None = None, **_kw) -> None:
        self.dispositivo, self._ao, self._aberta = dispositivo, ao_evento, False
        self.enviados: list[bytes] = []
        self.gravados: list[list] = []          # lotes gravados (só com confirmado=True)
        self.valores = dict(self.VALORES)
        self._cont = 0

    def _reg(self, tipo: str, texto: str) -> None:
        if self._ao:
            self._ao(Evento(time.time(), tipo, texto))

    def escrever(self, pares, *, confirmado: bool = False, timeout: float = 4.0):
        from . import atys
        if not confirmado:
            raise atys.EscritaNaoConfirmada(", ".join(k for k, _ in pares))
        dados = atys.quadro_escrita(pares)
        atys.verificar_saida(dados, escrita=True)
        if not self._aberta:
            raise Desconectado(self.dispositivo)
        self.enviados.append(dados); self.gravados.append(list(pares)); self._cont += 1
        self._reg("tx", "ATYS gravar " + ", ".join(k for k, _ in pares))
        for k, v in pares:
            self.valores[k] = v
        return atys.Resposta(atys.ACK_ESCREVER, self._cont, b"\x00\x02OK")

    def abrir(self) -> None:
        self._aberta = True
        self._reg("sistema", f"(demonstração ATYS) aberta {self.dispositivo}")

    def fechar(self) -> None:
        self._aberta = False
        self._reg("sistema", "porta fechada")

    @property
    def aberta(self) -> bool:
        return self._aberta

    def _monitor(self) -> bytes:
        p = bytearray(96)
        p[0], p[1], p[2], p[4], p[5], p[6] = 15, 1, 1, 20, 1, 1
        p[8:10] = (0x1234).to_bytes(2, "little"); p[12:14] = (4150).to_bytes(2, "little")
        p[32:36] = (7384).to_bytes(4, "little"); p[36:51] = b"724990000000001"
        p[52:54] = (99).to_bytes(2, "little"); p[54:56] = (724).to_bytes(2, "little"); p[94] = 123
        return bytes(p)

    def pedir(self, dados: bytes, esperado: int, timeout: float = 3.0):
        from . import atys
        atys.verificar_saida(dados)
        if not self._aberta:
            raise Desconectado(self.dispositivo)
        self.enviados.append(dados)
        self._cont += 1
        corpo = bytes.fromhex(dados[4:-2].decode())
        self._reg("tx", "ATYS monitor" if esperado == atys.ACK_MONITOR else "ATYS ler " + corpo[15:-3].decode())
        if esperado == atys.ACK_MONITOR:
            return atys.Resposta(atys.ACK_MONITOR, self._cont, self._monitor())
        chave = corpo[15:-3].decode().lstrip("#")
        if chave not in self.valores:
            return atys.Resposta(atys.ACK_NAO_SUPORTADO, self._cont, b"")
        txt = f"{chave}={self.valores[chave]}".encode()
        return atys.Resposta(atys.ACK_LER, self._cont, len(txt).to_bytes(2, "big") + txt + b"\x00\x00")
