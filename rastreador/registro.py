"""Registro em disco das quedas de conexão e dos comandos (para investigar aparelho que reinicia ou USB que some).

Regras (este arquivo é para o usuário mandar a quem for ajudar, então nada sensível entra):
 * senha de APN e endereço do servidor viram `***`; IMEI, IMSI e ICCID ficam só com os 4 últimos dígitos (tudo ANTES de gravar);
 * o ATYS (binário) só registra rótulos e nomes de chave, nunca bytes;
 * texto vindo do aparelho/USB nunca vira várias linhas nem leva caractere de controle (nada de forjar linha de log);
 * cada linha tem tamanho máximo; o arquivo tem tamanho máximo (gira para `.1`, um só backup);
 * no Linux/macOS o arquivo é criado só para o dono (0600) e a pasta também (0700);
 * gravar o registro NUNCA derruba o app: qualquer erro de disco é engolido;
 * desligado na demonstração, nas capturas de tela e nos testes (a menos que o teste peça pasta própria).
"""
from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path

MAX_LINHA = 400
MAX_BYTES = 1_000_000
NOME = "conexao.log"

_CONTROLE = re.compile(r"[\x00-\x1f\x7f-\x9f  ]")
_SENHA_APN = re.compile(r"(APN\s*[:,]\s*[^,;#\s]*,[^,;#\s]*,)[^;#\s]+", re.I)        # APN:nome,usuario,SENHA  ou  APN,nome,usuario,SENHA#
_SENHA_CHAVE = re.compile(r"((?:PWPPP|PASSWORD|SENHA)\s*[=:]\s*)[^;#\s&]+", re.I)
_LONGO = re.compile(r"(?<!\d)(\d{15,})(?!\d)")                                             # IMEI/IMSI (15), IMEISV (16), ICCID (18–20) e qualquer número longo
# endereço do servidor de monitoramento (a porta continua visível): comando SERVER,i,host,porta  |  resposta Server:i,host,porta  |  SERVIP=host  |  CXZT IP:host,porta
_SERVIDOR = [re.compile(p, re.I) for p in (r"(SERVER\s*,\s*\d\s*,)[^,;#\s]+", r"(SERVER\s*:\s*\d\s*,)[^,;#\s]+", r"(SERVIP\s*[=:]\s*)[^#;\s&]+", r"(?<![A-Za-z])(IP\s*:\s*)[^,;#\s]+")]


def limpar(texto: str) -> str:
    """Devolve uma linha segura para o registro: sem controle, sem senha, sem identificadores completos, com tamanho limitado."""
    t = _CONTROLE.sub(" ", str(texto))
    t = _SENHA_APN.sub(r"\1***", t)
    t = _SENHA_CHAVE.sub(r"\1***", t)
    for rx in _SERVIDOR:
        t = rx.sub(r"\1***", t)
    t = _LONGO.sub(lambda m: "*" * (len(m.group(1)) - 4) + m.group(1)[-4:], t)
    t = t.strip()
    return t if len(t) <= MAX_LINHA else t[:MAX_LINHA] + "…"


class Registro:
    def __init__(self, pasta: Path | None = None, ativo: bool = True, max_bytes: int = MAX_BYTES) -> None:
        # RASTREADOR_SEM_REGISTRO desliga só o registro padrão; quem passa uma pasta própria (testes do registro) o recebe ligado
        self.ativo = ativo and (pasta is not None or not os.environ.get("RASTREADOR_SEM_REGISTRO"))
        self.max_bytes = max_bytes
        self._pasta = pasta
        self._trava = threading.Lock()

    @property
    def arquivo(self) -> Path:
        base = self._pasta
        if base is None:
            from .armazenamento import pasta_dados
            base = pasta_dados() / "logs"
        return base / NOME

    def escrever(self, tipo: str, texto: str) -> None:
        if not self.ativo:
            return
        linha = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {limpar(tipo)[:12]:<8} {limpar(texto)}\n"
        try:
            with self._trava:
                arq = self.arquivo
                self._preparar(arq.parent)
                self._girar(arq)
                fd = os.open(arq, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                try:
                    os.write(fd, linha.encode("utf-8", "replace"))
                finally:
                    os.close(fd)
        except Exception:                      # registro nunca derruba o app
            pass

    @staticmethod
    def _preparar(pasta: Path) -> None:
        pasta.mkdir(parents=True, exist_ok=True)
        if os.name == "posix":
            try: os.chmod(pasta, 0o700)
            except OSError: pass

    def _girar(self, arq: Path) -> None:
        try:
            if arq.exists() and arq.stat().st_size >= self.max_bytes:
                os.replace(arq, arq.with_name(arq.name + ".1"))
        except OSError:
            pass
