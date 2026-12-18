"""Testes guiados do J16 SimCom (ATYS): só leitura. Cada teste relê o monitor e avalia chip, rede, servidor, energia e ignição."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from . import widgets as W
from .widgets import NI, Cartao, icone_label, rotulo

SELOS = {"ok": ("passou", "ok"), "wn": ("atenção", "wn"), "bad": ("falhou", "bad"), "mu": ("não rodou", "mu")}


@dataclass
class Teste:
    chave: str
    titulo: str
    desc: str
    avalia: Callable[[object], tuple[str, str]]


def _chip(A) -> tuple[str, str]:
    m = A.monitor
    if m is None: return "mu", "O monitor do aparelho não respondeu."
    if not m.sim: return "bad", "Sem chip: o aparelho não reconhece o SIM. Insira um chip com plano de dados."
    if not m.registrado: return "bad", f"Chip presente, mas sem registro na rede (estado: {m.estado}). Confira cobertura e operadora."
    q = m.csq
    if q is None: return "wn", "Chip registrado, mas o sinal não foi medido agora."
    return ("ok" if q >= 10 else "wn"), f"Chip registrado, sinal {q} de 31" + ("." if q >= 10 else ". Cobertura fraca.")


def _servidor(A) -> tuple[str, str]:
    m = A.monitor
    if not A.servidor_ip or A.servidor_porta is None: return "bad", "Não consegui ler o servidor configurado."
    if not A.apn: return "wn", "Há servidor, mas o APN não está gravado."
    base = f"Servidor porta {A.servidor_porta} · APN {A.apn}"
    if m is None: return "mu", base + " · sem monitor para ver a conexão."
    if m.estado == "Normal Connect": return "ok", base + " · conectado ao servidor."
    return "wn", base + f" · estado interno: {m.estado}. O servidor pode não estar sendo alcançado."


def _energia(A) -> tuple[str, str]:
    m = A.monitor
    if m is None: return "mu", "O monitor do aparelho não respondeu."
    v = f"{m.bateria_v:.2f} V".replace(".", ",") if m.bateria_v else None
    if m.energia_externa: return "ok", "Alimentação externa presente" + (f", bateria {v}." if v else ".")
    return "wn", "Só bateria" + (f" ({v})" if v else "") + ". Sem alimentação externa."


TESTES = [Teste("chip", "Chip e rede", "Relê o monitor e confere o chip, o registro e o sinal.", _chip),
          Teste("servidor", "Servidor e APN", "Confere o servidor e o APN gravados e se o aparelho está conectado a ele.", _servidor),
          Teste("energia", "Energia", "Informa se está na bateria ou na alimentação externa.", _energia)]


class PaginaTestesAtys(QScrollArea):
    ETAPAS = ["Ligar a ignição", "Desligar a ignição"]

    def __init__(self, jan) -> None:
        super().__init__()
        self.jan = jan
        self.setWidgetResizable(True); self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        w = QWidget(objectName="raiz"); self.setWidget(w)
        v = QVBoxLayout(w); v.setContentsMargins(12, 12, 12, 12); v.setSpacing(14)
        self.linhas: dict[str, tuple] = {}
        self.pendentes: dict[str, Teste] = {}
        self._pedido = 0.0
        topo = QHBoxLayout()
        topo.addWidget(rotulo("Testes só de leitura", titulo=True)); topo.addStretch(1)
        self.b_todos = QPushButton("Rodar todos"); self.b_todos.setProperty("primario", True); self.b_todos.clicked.connect(self._todos)
        topo.addWidget(self.b_todos); jan.exige_conexao(self.b_todos); v.addLayout(topo)
        c = Cartao(); v.addWidget(c)
        for t in TESTES: c.corpo.addWidget(self._linha(t.chave, t.titulo, t.desc, lambda _=False, t=t: self._rodar(t)))
        c_acc = Cartao("Ignição (ACC) passo a passo", "power"); v.addWidget(c_acc)
        c_acc.corpo.addWidget(self._linha("acc", "Ligar e desligar a ignição",
                                          "Clique em Iniciar e mude a ignição (ou o fio ACC) quando o app pedir. Lê o monitor a cada 3 s, sem escrever nada.", self._acc_alternar))
        self.linhas["acc"][3].setText("Iniciar")
        self._acc: dict | None = None
        self.t_acc = QTimer(self); self.t_acc.setInterval(3000); self.t_acc.timeout.connect(self._acc_tic)
        nota = rotulo("GPS, gravação de teste e relé ficam de fora: este protocolo ainda não foi confirmado para eles. Para gravar, use Configurar SimCom.", mu=True)
        nota.setWordWrap(True); v.addWidget(nota); v.addStretch(1)

    def _linha(self, chave: str, titulo: str, desc: str, ao_rodar) -> QWidget:
        f = QWidget(); h = QHBoxLayout(f); h.setContentsMargins(0, 4, 0, 4); h.setSpacing(12)
        ico = icone_label("circle", "mu", 20); h.addWidget(ico, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout(); col.setSpacing(1)
        col.addWidget(rotulo(titulo, titulo=True)); d = rotulo(desc, mu=True); d.setWordWrap(True); col.addWidget(d)
        res = rotulo(""); res.setWordWrap(True); col.addWidget(res); h.addLayout(col, 1)
        pill = rotulo("não rodou", pill="mu"); h.addWidget(pill, 0, Qt.AlignmentFlag.AlignTop)
        b = QPushButton("Rodar"); b.clicked.connect(ao_rodar); h.addWidget(b, 0, Qt.AlignmentFlag.AlignTop); self.jan.exige_conexao(b)
        self.linhas[chave] = (ico, pill, res, b)
        return f

    def _mostrar(self, chave: str, tom: str, texto: str) -> None:
        ico, pill, res, _b = self.linhas[chave]
        W.mudar_icone(ico, {"ok": "ok", "wn": "warn", "bad": "bad"}.get(tom, "circle"), tom)
        W.set_pill(pill, SELOS[tom][1], SELOS[tom][0]); res.setText(texto)

    # ---- testes de leitura: pedem o monitor e avaliam quando a leitura nova chega
    def _rodar(self, t: Teste) -> None:
        self.pendentes[t.chave] = t; self._pedido = time.time(); self.jan.trab.pedir("monitor_atys")

    def _todos(self) -> None:
        for t in TESTES: self.pendentes[t.chave] = t
        self._pedido = time.time(); self.jan.trab.pedir("monitor_atys")

    # ---- ignição guiada
    def _acc_alternar(self) -> None:
        if self._acc is None:
            self._acc = {"etapa": 0, "fim": time.time() + 120, "ok": [False, False], "visto": 0.0}
            self.linhas["acc"][3].setText("Cancelar"); self.t_acc.start(); self._acc_pintar(); self._acc_tic()
        else: self._acc_fim("mu", "Teste cancelado.")

    def _acc_pintar(self) -> None:
        a = self._acc
        if a is None: return
        linhas = [("✓ " if a["ok"][i] else "▶ " if i == a["etapa"] else "○ ") + f"{i + 1}. {t}" for i, t in enumerate(self.ETAPAS)]
        ico, pill, res, _b = self.linhas["acc"]
        W.mudar_icone(ico, "info", "inf"); W.set_pill(pill, "inf", "rodando")
        res.setText("\n".join(linhas) + f"\nEsperando você… (até {int(max(0, a['fim'] - time.time()))} s)")

    def _acc_tic(self) -> None:
        a = self._acc
        if a is None: return
        if not self.jan.conectado: self._acc_fim("wn", "A conexão caiu durante o teste."); return
        if time.time() > a["fim"]:
            self._acc_fim("bad", f"Não vi a ignição mudar em 2 minutos (faltou: {self.ETAPAS[a['etapa']].lower()}). Confira o fio ACC."); return
        self._acc_pintar()
        if not self.jan.ocupado: self.jan.trab.pedir("monitor_atys")

    def _acc_ver(self, A) -> None:
        a = self._acc
        if a is None or A.monitor is None or A.lido_em <= a["visto"]: return
        a["visto"] = A.lido_em; acc = A.monitor.acc
        if a["etapa"] == 0 and acc: a["ok"][0] = True; a["etapa"] = 1
        elif a["etapa"] == 1 and not acc: a["ok"][1] = True
        if all(a["ok"]): self._acc_fim("ok", "A ignição respondeu: o app viu ligada e depois desligada."); return
        self._acc_pintar()

    def _acc_fim(self, tom: str, texto: str) -> None:
        self.t_acc.stop(); self._acc = None; self.linhas["acc"][3].setText("Iniciar"); self._mostrar("acc", tom, texto)

    def atualizar(self) -> None:
        A = self.jan.atys
        if self._acc is not None and not self.jan.conectado: self._acc_fim("wn", "A conexão caiu durante o teste.")
        if not A: return
        if self._acc is not None: self._acc_ver(A)
        if self.pendentes and A.lido_em >= self._pedido:
            for k, t in list(self.pendentes.items()):
                self._mostrar(k, *t.avalia(A)); del self.pendentes[k]
