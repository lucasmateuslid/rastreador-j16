"""Classificação de risco de um comando ANTES de ele sair pela serial.

Regra geral: NEGAR POR PADRÃO. Só é "leitura" o que está numa lista conhecida;
todo o resto pede confirmação. A análise é feita sobre o texto cru inteiro
(nunca só sobre o primeiro termo e nunca sobre o rótulo da tela), porque
comandos perigosos moram ao lado de inofensivos no mesmo protocolo.

Níveis:
  0 LEITURA     só consulta
  1 ESCRITA     muda configuração, reversível (ou comando desconhecido)
  2 REINICIA    muda configuração e reinicia/tira o aparelho do ar (~30 s sem USB)
  3 CRITICO     age no veículo, apaga configuração, desliga o modem ou é perigoso por natureza
"""
from __future__ import annotations

import re
from dataclasses import dataclass

LEITURA, ESCRITA, REINICIA, CRITICO = 0, 1, 2, 3
NOMES = {LEITURA: "leitura", ESCRITA: "escrita", REINICIA: "reinicia o aparelho", CRITICO: "crítico"}

_ENVOLTORIO = re.compile(r"^\s*AT\^GT_CM=(.*?)\s*$", re.I | re.S)

# Tokens que tornam o comando CRÍTICO onde quer que apareçam no texto.
_CRITICOS = re.compile(
    r"RELAY|FACTORY|CFUN|QPOWD|CPOWD|CPWROFF|AT&F|AT&W|FUMO|QFOTA|QFUPL|QFDEL|QFOTADL|FOTA|"
    r"ENGMODE|QDLMODE|QLINKDOWN|(?<![A-Z0-9])FORMAT(?![A-Z0-9])|SZCS#?FORMAT|SOURCE_OFF", re.I)
# Tokens que reiniciam o aparelho (com argumentos) ou o tiram do ar.
_REINICIA = re.compile(r"(?<![A-Z0-9])RESET(?![A-Z0-9])|(?<![A-Z0-9])(APN|SERVER|GMT|GPRSON)\s*,", re.I)

# Leituras AT padrão de modem (3GPP) aceitas sem confirmação.
_AT_LEITURA = re.compile(
    r"^AT$|^ATI\d?$|^AT\+[A-Z0-9]+\?$|^AT\+[A-Z0-9]+=\?$|"
    r"^AT\+(CSQ|CGMM|CGMR|CGMI|CGSN|CCID|CICCID|QCCID|CIMI|GMR|GSN|CGPADDR|SIMCOMATI|CREG\?|COPS\?)$", re.I)


def _leituras_conhecidas() -> frozenset[str]:
    from .catalogo import CATALOGO  # import tardio: evita ciclo
    base = {c.leitura.upper() for c in CATALOGO if c.leitura}
    return frozenset(base | {"POSITION", "URL", "PARAM", "SCXSZ", "GPRSSET", "BLINDINFO"})


@dataclass(frozen=True)
class Risco:
    nivel: int
    motivo: str

    @property
    def nome(self) -> str:
        return NOMES[self.nivel]

    @property
    def exige_confirmacao(self) -> bool:
        return self.nivel >= ESCRITA



def corpo(texto: str) -> str:
    m = _ENVOLTORIO.match(texto)
    return (m.group(1) if m else texto).strip()


def classificar(texto: str) -> Risco:
    t = (texto or "").strip()
    if not t:
        return Risco(LEITURA, "vazio")
    if "\r" in texto.strip("\r\n ") or "\n" in texto.strip("\r\n "):
        return Risco(CRITICO, "mais de uma linha")
    if not texto.isascii():
        return Risco(CRITICO, "caracteres fora de ASCII")
    if re.match(r"(?i)^ATYS", t):
        return Risco(CRITICO, "quadro binário ATYS: pode apagar servidor/APN ou acionar o relé")
    if len(re.findall(r"(?i)AT\^GT_CM=", t)) > 1 or len(re.findall(r"(?i)(?:^|[;#])\s*AT[\^+&]", t)) > 1:
        return Risco(CRITICO, "mais de um comando na mesma linha")
    if _CRIT := _CRITICOS.search(t):
        # consultas de leitura (AT+CFUN? e SZCS#SOURCE_OFF_TYPE# sem '=') continuam sendo leitura
        so_leitura = (re.fullmatch(r"(?i)AT\+[A-Z0-9]+\?", t) or (_CRIT.group(0).upper() == "SOURCE_OFF" and "=" not in corpo(t))
                      or re.fullmatch(r"(?i)JAMRELAY#?", corpo(t)))       # só a consulta bare `JAMRELAY#`; com vírgula/valor continua CRÍTICO
        if not so_leitura:
            return Risco(CRITICO, f"contém {_CRIT.group(0).upper()}")

    eh_gt = bool(_ENVOLTORIO.match(t)) or not re.match(r"(?i)^AT", t)
    if not eh_gt:  # AT padrão de modem
        if ";" in t:
            return Risco(CRITICO, "mais de um comando AT")
        if _AT_LEITURA.match(t):
            return Risco(LEITURA, "consulta AT padrão")
        return Risco(ESCRITA, "comando AT fora da lista de leitura")

    c = corpo(t).rstrip("#").strip()
    up = c.upper()
    cabeca = re.split(r"[,#=]", up, maxsplit=1)[0]
    if cabeca == "GPSTC":
        return Risco(ESCRITA, "liga o GPS contínuo; só desliga ao reiniciar o aparelho")
    if _REINICIA.search(up):
        return Risco(REINICIA, "reinicia o aparelho")
    if cabeca == "SZCS":  # SZCS#CHAVE# lê, SZCS#CHAVE=valor# grava
        return Risco(ESCRITA, "grava parâmetro SZCS") if "=" in up else Risco(LEITURA, "lê parâmetro SZCS")
    if "," in up or "=" in up:
        return Risco(ESCRITA, "comando com argumentos grava configuração")
    if c.upper() in _leituras_conhecidas() or cabeca in _leituras_conhecidas():
        return Risco(LEITURA, "consulta conhecida")
    return Risco(ESCRITA, "comando desconhecido: tratado como escrita")
