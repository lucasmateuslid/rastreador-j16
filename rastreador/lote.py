"""Configuração em lote: um modelo (o que gravar), a comparação com o que o aparelho tem e a tabela de aparelhos processados.

Sem Qt. O modelo só monta comandos pelo catálogo (mesma validação da aba Configurar); a gravação em si passa
pela trava de segurança e pela confirmação da interface. Nada aqui fala com a porta serial.
"""
from __future__ import annotations

import csv
import io
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .catalogo import POR_ID, montar_escrita, validar_campos
from .leitura import Estado

# Campos que o modelo pode conter, na ordem em que aparecem na tela, e os campos de cada um.
CAMPOS = {
    "apn": ("apn", "usuario", "senha"),
    "servidor": ("indice", "host", "porta", "flag"),
    "timer": ("t1", "t2"),
    "fuso": ("ew", "h", "m"),
    "dormencia": ("seg",),
}
ROTULO = {"apn": "APN da operadora", "servidor": "Servidor de monitoramento", "timer": "Intervalos de envio",
          "fuso": "Fuso horário (GMT)", "dormencia": "Intervalo parado (dormência)"}
PADRAO = {"apn": {"apn": "", "usuario": "", "senha": ""}, "servidor": {"indice": "0", "host": "", "porta": "5023", "flag": "0"},
          "timer": {"t1": "45", "t2": "7200"}, "fuso": {"ew": "W", "h": "3", "m": "0"}, "dormencia": {"seg": "300"}}


@dataclass
class Modelo:
    """`campos[id]` só existe para o que o usuário marcou para gravar."""
    nome: str = "Modelo do lote"
    campos: dict = field(default_factory=dict)

    def erros(self) -> list[str]:
        """Problemas que impedem montar os comandos (vazio = pronto). Usa a mesma validação do catálogo."""
        out = []
        for cid, vals in self.campos.items():
            try:
                if cid in ("apn",) and not str(vals.get("apn", "")).strip():
                    raise ValueError("'apn': preencha o nome do APN")
                if cid == "servidor" and not str(vals.get("host", "")).strip():
                    raise ValueError("'host': preencha o servidor")
                validar_campos({k: v for k, v in vals.items() if str(v) != "" or k == "senha" or k == "usuario"})
                montar_escrita(cid, **vals)
            except (ValueError, KeyError) as e:
                out.append(f"{ROTULO.get(cid, cid)}: {e}")
        return out

    def comandos(self) -> list[tuple[str, str]]:
        """[(id, texto)] — os que não reiniciam primeiro, os que reiniciam por último (o aparelho recebe tudo antes de reiniciar)."""
        pares = [(cid, montar_escrita(cid, **vals)) for cid, vals in self.campos.items() if cid in CAMPOS]
        return sorted(pares, key=lambda p: POR_ID[p[0]].reinicia)

    @property
    def reinicia(self) -> bool:
        return any(POR_ID[c].reinicia for c in self.campos if c in CAMPOS)

    def ids_para_conferir(self) -> list[str]:
        return list(self.campos)


def divergencias(m: Modelo, e: Estado) -> list[str]:
    """O que no aparelho NÃO bate com o modelo. Vazio = igual. Só compara o que o aparelho informou."""
    out: list[str] = []
    for cid, v in m.campos.items():
        if cid in e.nao_suportados:
            out.append(f"{ROTULO[cid]}: este firmware não suporta")
        elif cid == "apn":
            a = e.apn
            if a is None: out.append("APN: não consegui ler")
            elif (a.configurado, a.cfg_usuario, a.cfg_senha) != (v["apn"], v["usuario"], v["senha"]):
                out.append(f"APN: tem '{a.configurado}', modelo '{v['apn']}'" if a.configurado != v["apn"] else "APN: usuário/senha diferentes")
        elif cid == "servidor":
            s = e.servidor
            if s is None: out.append("Servidor: não consegui ler")
            elif str(s.indice) != str(v["indice"]): out.append(f"Servidor: o slot em uso é {s.indice}, o modelo grava o {v['indice']} (não dá para conferir)")
            elif (s.host, str(s.porta)) != (v["host"], str(v["porta"])): out.append(f"Servidor: tem {s.host}:{s.porta}")
        elif cid == "timer":
            if e.timer is None: out.append("Intervalos: não consegui ler")
            elif e.timer != (int(v["t1"]), int(v["t2"])): out.append(f"Intervalos: tem {e.timer[0]}/{e.timer[1]}, modelo {v['t1']}/{v['t2']}")
        elif cid == "fuso":
            if e.fuso is None: out.append("Fuso: não consegui ler")
            elif e.fuso != (str(v["ew"]).upper(), int(v["h"]), int(v["m"])): out.append(f"Fuso: tem {e.fuso[0]}{e.fuso[1]}:{e.fuso[2]:02d}")
        elif cid == "dormencia":
            if e.dormencia is None: out.append("Dormência: não consegui ler")
            elif e.dormencia != int(v["seg"]): out.append(f"Dormência: tem {e.dormencia} s, modelo {v['seg']} s")
    return out


def pode_gravar(e: Estado | None) -> tuple[bool, str]:
    """Os formatos de GRAVAÇÃO só foram confirmados no firmware J16. Em outros, o lote só lê."""
    fw = getattr(e, "firmware", None) if e else None
    if e is None or fw is None: return False, "Leia o aparelho primeiro."
    if (fw.modelo or "").upper() != "J16":
        return False, f"Este firmware ({fw.modelo or 'desconhecido'}) ainda não teve os comandos de gravação confirmados: o lote só lê."
    return True, ""


# ------------------------------------------------------------------ tabela de aparelhos
SITUACOES = {"lido": "Lido", "igual": "Igual ao modelo", "diferente": "Diferente do modelo", "gravando": "Gravando…", "conferido": "Gravado e conferido",
             "divergiu": "Gravado, mas diferente", "interrompido": "Interrompido", "falhou": "Falhou"}


@dataclass
class Linha:
    n: int
    hora: str
    imei: str
    iccid: str = ""
    equipamento: str = ""
    apn: str = ""
    servidor: str = ""
    intervalos: str = ""
    situacao: str = "lido"
    obs: str = ""


def linha_de(e: Estado, n: int) -> Linha:
    fw = getattr(e, "firmware", None)
    equip = (" ".join(x for x in (fw.modelo, fw.versao) if x) if fw else "") or (e.versao or "")
    return Linha(n=n, hora=time.strftime("%H:%M:%S", time.localtime(e.lido_em or time.time())), imei=e.imei or "",
                 iccid=(e.iccid or "") if e.chip_lido else ("sem chip" if e.chip_lido is False else ""), equipamento=equip,
                 apn=e.apn.configurado if e.apn else "", servidor=f"{e.servidor.host}:{e.servidor.porta}" if e.servidor else "",
                 intervalos=f"{e.timer[0]}/{e.timer[1]}" if e.timer else "")


class Tabela:
    """Aparelhos já vistos neste lote (um por IMEI), com gravação automática em disco para não perder o andamento."""

    def __init__(self, arquivo: Path | None = None) -> None:
        self.arquivo = arquivo
        self.linhas: list[Linha] = []
        if arquivo and arquivo.exists():
            try:
                self.linhas = [Linha(**d) for d in json.loads(arquivo.read_text(encoding="utf-8"))]
            except (OSError, ValueError, TypeError):
                self.linhas = []

    def achar(self, imei: str) -> Linha | None:
        return next((l for l in self.linhas if l.imei and l.imei == imei), None)

    def registrar(self, e: Estado, situacao: str | None = None, obs: str = "") -> Linha:
        """Atualiza a linha do IMEI (mantém o número) ou cria uma nova. Aparelho sem IMEI lido não entra na tabela."""
        if not e.imei:
            raise ValueError("sem IMEI lido")
        antiga = self.achar(e.imei)
        nova = linha_de(e, antiga.n if antiga else len(self.linhas) + 1)
        nova.situacao, nova.obs = situacao or (antiga.situacao if antiga and not situacao else "lido"), obs
        if antiga: self.linhas[self.linhas.index(antiga)] = nova
        else: self.linhas.append(nova)
        self.salvar()
        return nova

    def marcar(self, imei: str, situacao: str, obs: str = "") -> None:
        l = self.achar(imei)
        if l: l.situacao, l.obs = situacao, obs; self.salvar()

    def limpar(self) -> None:
        self.linhas = []; self.salvar()

    def salvar(self) -> None:
        if self.arquivo:
            try:
                self.arquivo.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.arquivo.with_suffix(".tmp")
                tmp.write_text(json.dumps([asdict(l) for l in self.linhas], ensure_ascii=False, indent=1), encoding="utf-8")
                tmp.replace(self.arquivo)
            except OSError:
                pass

    def resumo(self) -> dict[str, int]:
        c = {"total": len(self.linhas)}
        for l in self.linhas: c[l.situacao] = c.get(l.situacao, 0) + 1
        return c


def _celula(v: object) -> str:
    t = str(v)
    return "'" + t if t[:1] in ("=", "+", "-", "@") else t       # evita que a planilha execute o texto como fórmula


def para_csv(linhas: list[Linha]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["n", "hora", "imei", "iccid", "equipamento", "apn", "servidor", "intervalos", "situacao", "observacao"])
    for l in linhas:
        w.writerow([l.n, l.hora, _celula(l.imei), _celula(l.iccid), _celula(l.equipamento), _celula(l.apn), _celula(l.servidor), _celula(l.intervalos),
                    SITUACOES.get(l.situacao, l.situacao), _celula(l.obs)])
    return buf.getvalue()


# ------------------------------------------------------------------ modelos em disco (um por equipamento)
def chave_equipamento(e: Estado | None) -> str | None:
    """Qual padrão vale para este aparelho: o modelo lido do firmware (J16, EC33MX...). None = não reconhecido."""
    fw = getattr(e, "firmware", None) if e else None
    return (fw.modelo or "").upper() or None if fw else None


def _pasta(pasta: Path | None) -> Path:
    if pasta is None:
        from .armazenamento import pasta_dados
        pasta = pasta_dados()
    return pasta


def carregar_modelos(pasta: Path | None = None) -> dict[str, Modelo]:
    pasta = _pasta(pasta)
    out: dict[str, Modelo] = {}
    try:
        d = json.loads((pasta / "lote-modelos.json").read_text(encoding="utf-8"))
        for chave, m in d.items():
            out[str(chave).upper()] = Modelo(str(m.get("nome", chave)), {k: dict(v) for k, v in m.get("campos", {}).items() if k in CAMPOS})
    except (OSError, ValueError, AttributeError):
        pass
    if "J16" not in out:                                  # versão anterior guardava um único modelo, que era do J16
        try:
            d = json.loads((pasta / "lote-modelo.json").read_text(encoding="utf-8"))
            out["J16"] = Modelo(str(d.get("nome", "J16")), {k: dict(v) for k, v in d.get("campos", {}).items() if k in CAMPOS})
        except (OSError, ValueError, AttributeError):
            pass
    return out


def salvar_modelos(modelos: dict[str, Modelo], pasta: Path | None = None) -> None:
    pasta = _pasta(pasta); pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "lote-modelos.json").write_text(json.dumps({k: {"nome": m.nome, "campos": m.campos} for k, m in modelos.items()}, ensure_ascii=False, indent=1), encoding="utf-8")


def carregar_modelo(pasta: Path | None = None, chave: str = "J16") -> Modelo:
    return carregar_modelos(pasta).get(chave.upper(), Modelo(chave.upper()))


def salvar_modelo(m: Modelo, pasta: Path | None = None, chave: str = "J16") -> None:
    todos = carregar_modelos(pasta); todos[chave.upper()] = m; salvar_modelos(todos, pasta)
