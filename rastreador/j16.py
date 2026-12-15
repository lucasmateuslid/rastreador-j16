"""Driver do firmware J16: junta Enlace + catálogo + parsers + trava de segurança."""
from __future__ import annotations

from . import parsers, safety
from .catalogo import POR_ID, montar_escrita
from .transport import Enlace


class ConfirmacaoNecessaria(Exception):
    def __init__(self, risco: safety.Risco, texto: str) -> None:
        super().__init__(f"{risco.nome}: {risco.motivo} -> {texto}")
        self.risco, self.texto = risco, texto


class J16:
    def __init__(self, enlace: Enlace) -> None:
        self.e = enlace

    def enviar(self, texto: str, *, confirmado: bool = False, timeout: float = 3.0) -> list[str]:
        """Única porta de saída de comandos. Escritas exigem `confirmado=True`
        (a interface só passa isso depois de o usuário aprovar aquele comando)."""
        risco = safety.classificar(texto)
        if risco.exige_confirmacao and not confirmado:
            raise ConfirmacaoNecessaria(risco, texto)
        return self.e.pedir(texto, timeout=timeout)

    def ler(self, cmd_id: str, timeout: float = 3.0) -> str:
        c = POR_ID[cmd_id]
        if not c.leitura:
            raise ValueError(f"{cmd_id} não tem leitura")
        return "\n".join(self.enviar(c.texto_leitura(), timeout=timeout))

    def gravar(self, cmd_id: str, *, confirmado: bool = False, **campos: object) -> list[str]:
        return self.enviar(montar_escrita(cmd_id, **campos), confirmado=confirmado, timeout=5.0)

    def identidade(self) -> parsers.Identidade:
        iccid, lido = parsers.parse_iccid(self.ler("iccid"))
        return parsers.Identidade(
            imei=parsers.parse_imei(self.ler("imei")),
            iccid=iccid,
            versao=parsers.parse_versao(self.ler("versao")),
            chip_presente=lido,
        )
