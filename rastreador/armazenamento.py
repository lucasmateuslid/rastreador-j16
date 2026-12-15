"""Pasta de dados do app e backups de configuração (por IMEI), iguais em Linux, macOS e Windows."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from .leitura import Estado


def pasta_dados() -> Path:
    if os.environ.get("RASTREADOR_DADOS"):          # pasta própria (versão portátil, demonstração, capturas de tela)
        p = Path(os.environ["RASTREADOR_DADOS"])
        p.mkdir(parents=True, exist_ok=True)
        return p
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    p = base / "rastreador-j16"
    p.mkdir(parents=True, exist_ok=True)
    return p


def salvar_backup(est: Estado, pasta: Path | None = None) -> Path:
    """Guarda as respostas cruas da configuração atual antes de qualquer gravação."""
    pasta = (pasta or pasta_dados()) / "backups" / (est.imei or "sem-imei")
    pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / (time.strftime("%Y%m%d-%H%M%S") + ".json")
    dados = {"imei": est.imei, "versao": est.versao, "respostas": est.brutos, "salvo_em": time.strftime("%Y-%m-%d %H:%M:%S")}
    arq.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    return arq
