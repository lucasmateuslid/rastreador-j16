"""Quadro de 'o que funciona agora' (verde / vermelho / amarelo / cinza). Sem Qt, para poder testar.

Regra: cinza = o aparelho não informou (nunca vira verde nem vermelho por chute).
Ignição e defesa são neutras: desligadas não são defeito.
"""
from __future__ import annotations

from dataclasses import dataclass

OK, BAD, WN, MU = "ok", "bad", "wn", "mu"


@dataclass
class Lampada:
    chave: str
    rotulo: str
    tom: str          # ok | bad | wn | mu
    texto: str        # frase curta ao lado da luz
    dica: str = ""


_ND = "não informado"


def _modo_jammer(n: int) -> str:
    from .catalogo import MODOS_JAMMER
    return f"{MODOS_JAMMER[n]} (modo {n})" if n in MODOS_JAMMER else f"modo {n}"


def sem_leitura() -> list[Lampada]:
    return [Lampada(c, r, MU, _ND) for c, r in (("chip", "Chip"), ("rede", "Rede"), ("dados", "Dados"), ("servidor", "Servidor"),
                                               ("gps", "GPS"), ("energia", "Alimentação"), ("acc", "Ignição"), ("defesa", "Defesa"), ("jammer", "Anti-jammer"))]


def lampadas_j16(e) -> list[Lampada]:
    st = e.status
    out: list[Lampada] = []
    out.append(Lampada("chip", "Chip", BAD, "sem chip", "ICCID:-1") if e.sem_chip else
               Lampada("chip", "Chip", OK, "lido", e.iccid or "") if e.chip_lido else Lampada("chip", "Chip", MU, _ND))
    nw = st.sinal_rede if st else None
    if nw is None:
        out.append(Lampada("rede", "Rede", MU, _ND))
    elif any(t in nw.lower() for t in ("no sim", "no signal", "none", "nosignal")):
        out.append(Lampada("rede", "Rede", BAD, nw))
    else:
        out.append(Lampada("rede", "Rede", OK, f"sinal {nw}"))
    gp = st.gprs if st else None
    out.append(Lampada("dados", "Dados", MU, _ND) if gp is None else
               Lampada("dados", "Dados", OK, "conectados", gp) if "up" in gp.lower() else Lampada("dados", "Dados", BAD, "desconectados", gp))
    sv = e.servidor
    out.append(Lampada("servidor", "Servidor", OK, "configurado") if sv and sv.host else
               Lampada("servidor", "Servidor", WN, "não gravado") if "servidor" not in e.falhas and e.brutos.get("servidor") else Lampada("servidor", "Servidor", MU, _ND))
    g = e.gps
    out.append(Lampada("gps", "GPS", MU, _ND) if g is None or g.fixado is None else
               Lampada("gps", "GPS", OK, "com fix") if g.fixado else Lampada("gps", "GPS", WN, "sem fix", "precisa de céu aberto"))
    if st and st.so_bateria:
        out.append(Lampada("energia", "Alimentação", WN, "só bateria", "sem alimentação externa"))
    elif st and (st.carregando or st.tensao_externa_v):
        out.append(Lampada("energia", "Alimentação", OK, "externa ligada"))
    else:
        out.append(Lampada("energia", "Alimentação", MU, _ND))
    acc = st.acc if st else None
    out.append(Lampada("acc", "Ignição", OK, "ligada") if acc == "ON" else Lampada("acc", "Ignição", MU, "desligada") if acc == "OFF" else Lampada("acc", "Ignição", MU, _ND))
    d = st.defesa if st else None
    out.append(Lampada("defesa", "Defesa", WN, "ativa") if d == "ON" else Lampada("defesa", "Defesa", MU, "desligada") if d == "OFF" else Lampada("defesa", "Defesa", MU, _ND))
    j = e.jammer
    if "anti_jammer" in e.nao_suportados:
        out.append(Lampada("jammer", "Anti-jammer", MU, "não suportado", "este firmware respondeu ERROR ao comando JAMMER"))
    elif j is None:
        out.append(Lampada("jammer", "Anti-jammer", MU, _ND))
    elif j[0] == "ON":
        out.append(Lampada("jammer", "Anti-jammer", OK, f"ligado · {_modo_jammer(j[1])}"))
    else:
        out.append(Lampada("jammer", "Anti-jammer", MU, "desligado", "desligado não é defeito: só mostra que a proteção não está ativa"))
    return out


def lampadas_atys(A) -> list[Lampada]:
    m = A.monitor
    if m is None:
        return sem_leitura()
    q = m.csq
    return [
        Lampada("chip", "Chip", OK, "presente") if m.sim else Lampada("chip", "Chip", BAD, "sem chip"),
        Lampada("rede", "Rede", BAD, "sem registro", m.estado) if not m.registrado else
        Lampada("rede", "Rede", OK if q is not None and q >= 10 else WN, f"sinal {q} de 31" if q is not None else "registrada"),
        Lampada("dados", "Dados", MU, _ND, "o monitor ATYS não separa a linha de dados"),
        Lampada("servidor", "Servidor", OK, "conectado", "estado interno: " + m.estado) if m.estado == "Normal Connect" else
        Lampada("servidor", "Servidor", WN, "conectando", "estado interno: " + m.estado),
        Lampada("gps", "GPS", MU, "n/d", "o monitor de GPS (0x0101) ainda não foi testado"),
        Lampada("energia", "Alimentação", OK, "externa ligada") if m.energia_externa else Lampada("energia", "Alimentação", WN, "só bateria"),
        Lampada("acc", "Ignição", OK, "ligada") if m.acc else Lampada("acc", "Ignição", MU, "desligada"),
        Lampada("defesa", "Defesa", WN, "ativa") if m.defesa else Lampada("defesa", "Defesa", MU, "desligada"),
        Lampada("jammer", "Anti-jammer", MU, "n/d", "o monitor ATYS não informa o anti-jammer"),
    ]


def lampadas_modem(L) -> list[Lampada]:
    reg = L.registrado
    base = sem_leitura()
    por = {x.chave: x for x in base}
    por["chip"] = Lampada("chip", "Chip", OK, "pronto") if L.pin == "READY" else Lampada("chip", "Chip", BAD, L.pin or "com problema") if L.pin else Lampada("chip", "Chip", MU, _ND)
    por["rede"] = Lampada("rede", "Rede", MU, _ND) if reg is None else Lampada("rede", "Rede", OK, f"registrada · {L.qualidade}" if L.qualidade else "registrada") if reg else Lampada("rede", "Rede", BAD, "sem registro")
    por["dados"] = Lampada("dados", "Dados", OK, "com IP") if L.ip else Lampada("dados", "Dados", WN, "sem IP")
    for c in ("servidor", "gps", "energia", "acc", "defesa", "jammer"):
        por[c] = Lampada(c, por[c].rotulo, MU, "n/d", "o modem não informa isto")
    return [por[x.chave] for x in base]
