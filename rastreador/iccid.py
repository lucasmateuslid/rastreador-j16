"""Decodifica o que o próprio número do ICCID revela (sem internet e sem consultar operadora).

ICCID = 89 (telecom) + código do país (1 a 3 dígitos) + emissor + conta + dígito verificador (Luhn).
O NOME da operadora e o plano não estão no número: só a operadora (portal/API) sabe.
"""
from __future__ import annotations

from dataclasses import dataclass

PAISES = {
    "1": "EUA/Canadá", "7": "Rússia/Cazaquistão", "27": "África do Sul", "33": "França", "34": "Espanha", "39": "Itália",
    "44": "Reino Unido", "49": "Alemanha", "51": "Peru", "52": "México", "54": "Argentina", "55": "Brasil", "56": "Chile",
    "57": "Colômbia", "58": "Venezuela", "61": "Austrália", "81": "Japão", "82": "Coreia do Sul", "86": "China", "91": "Índia",
    "351": "Portugal", "353": "Irlanda", "591": "Bolívia", "593": "Equador", "595": "Paraguai", "598": "Uruguai",
}


@dataclass
class IccidInfo:
    numero: str
    valido_formato: bool        # só dígitos, 18 a 22
    telecom: bool               # começa com 89
    codigo_pais: str | None
    pais: str | None
    emissor_e_conta: str        # o que sobra depois do país, sem o dígito verificador
    luhn_ok: bool

    @property
    def resumo(self) -> str:
        if not self.valido_formato:
            return "ICCID com formato inesperado"
        partes = ["cartão de telecom" if self.telecom else "prefixo diferente de 89"]
        partes.append(f"país {self.pais} (+{self.codigo_pais})" if self.pais else "país não reconhecido")
        partes.append("dígito verificador válido" if self.luhn_ok else "dígito verificador INVÁLIDO (leitura pode estar errada)")
        return " · ".join(partes)


def luhn_ok(numero: str) -> bool:
    if not numero.isdigit():
        return False
    soma = 0
    for i, ch in enumerate(reversed(numero)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            d -= 9 if d > 9 else 0
        soma += d
    return soma % 10 == 0


def decodificar(iccid: str) -> IccidInfo:
    n = (iccid or "").strip()
    ok = n.isdigit() and 18 <= len(n) <= 22
    cod = pais = None
    resto = ""
    if ok and n.startswith("89"):
        for k in (1, 2, 3):
            if n[2:2 + k] in PAISES:
                cod, pais = n[2:2 + k], PAISES[n[2:2 + k]]
                resto = n[2 + k:-1]
                break
    return IccidInfo(n, ok, n.startswith("89"), cod, pais, resto, luhn_ok(n) if ok else False)
