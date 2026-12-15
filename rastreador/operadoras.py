"""Perfis de operadora (APN, usuário, senha) e de fuso horário. Ficam num JSON na pasta de dados do app.

Os perfis de fábrica são SUGESTÕES de APNs públicos; confirme com a sua operadora/plano antes de gravar.
O usuário pode adicionar, trocar e remover qualquer perfil; "restaurar sugestões" devolve os de fábrica.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from .catalogo import validar_campos


MAXIMO = 10   # perfis guardados ao mesmo tempo


@dataclass(frozen=True)
class Perfil:
    nome: str
    apn: str
    usuario: str = ""
    senha: str = ""


SUGESTOES: tuple[Perfil, ...] = (
    Perfil("Vivo", "zap.vivo.com.br", "vivo", "vivo"),
    Perfil("Claro", "claro.com.br", "claro", "claro"),
    Perfil("TIM", "timbrasil.br", "tim", "tim"),
    Perfil("Oi", "gprs.oi.com.br", "oi", "oi"),
    Perfil("1NCE (chip IoT)", "iot.1nce.net"),
)

# (nome, E/W, horas, minutos)
FUSOS: tuple[tuple[str, str, int, int], ...] = (
    ("Brasília (GMT-3)", "W", 3, 0), ("Manaus / Cuiabá (GMT-4)", "W", 4, 0), ("Acre (GMT-5)", "W", 5, 0),
    ("Fernando de Noronha (GMT-2)", "W", 2, 0), ("Portugal / UTC (GMT 0)", "E", 0, 0), ("China (GMT+8)", "E", 8, 0),
)


def _arquivo(pasta: Path | None = None) -> Path:
    if pasta is None:
        from .armazenamento import pasta_dados
        pasta = pasta_dados()
    return pasta / "operadoras.json"


def validar(p: Perfil) -> None:
    if not p.nome.strip():
        raise ValueError("Dê um nome ao perfil.")
    if not p.apn.strip():
        raise ValueError("O APN não pode ficar vazio.")
    validar_campos({"apn": p.apn, "usuario": p.usuario, "senha": p.senha})


def carregar(pasta: Path | None = None) -> list[Perfil]:
    arq = _arquivo(pasta)
    if not arq.exists():
        return list(SUGESTOES)
    try:
        dados = json.loads(arq.read_text(encoding="utf-8"))
        return [Perfil(str(d["nome"]), str(d["apn"]), str(d.get("usuario", "")), str(d.get("senha", ""))) for d in dados]
    except (OSError, ValueError, KeyError, TypeError):
        return list(SUGESTOES)


def _gravar(lista: list[Perfil], pasta: Path | None) -> None:
    arq = _arquivo(pasta)
    arq.write_text(json.dumps([asdict(p) for p in lista], ensure_ascii=False, indent=2), encoding="utf-8")


def salvar(p: Perfil, pasta: Path | None = None) -> list[Perfil]:
    """Adiciona o perfil ou substitui o de mesmo nome."""
    validar(p)
    atuais = carregar(pasta)
    lista = [x for x in atuais if x.nome.lower() != p.nome.strip().lower()]
    if len(lista) == len(atuais) and len(atuais) >= MAXIMO:
        raise ValueError(f"Limite de {MAXIMO} perfis. Remova um perfil para salvar outro, ou use o nome de um existente para substituí-lo.")
    lista.append(Perfil(p.nome.strip(), p.apn.strip(), p.usuario.strip(), p.senha.strip()))
    lista.sort(key=lambda x: x.nome.lower())
    _gravar(lista, pasta)
    return lista


def remover(nome: str, pasta: Path | None = None) -> list[Perfil]:
    lista = [x for x in carregar(pasta) if x.nome != nome]
    _gravar(lista, pasta)
    return lista


def restaurar(pasta: Path | None = None) -> list[Perfil]:
    """Devolve as sugestões sem apagar perfis seus de outro nome; respeita o limite de perfis."""
    atual = {p.nome.lower(): p for p in carregar(pasta)}
    for s in SUGESTOES:
        if s.nome.lower() in atual or len(atual) < MAXIMO:
            atual[s.nome.lower()] = s
    lista = sorted(atual.values(), key=lambda x: x.nome.lower())
    _gravar(lista, pasta)
    return lista
