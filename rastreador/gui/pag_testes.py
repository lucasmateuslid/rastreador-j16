"""Testes guiados: cada um tem um botão Rodar e um resultado claro (passou / atenção / falhou).
Os de leitura não alteram nada. O de gravação (TIMER) restaura o valor original. O do relé exige confirmação."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ..catalogo import montar_escrita
from ..leitura import Estado
from . import widgets as W
from .widgets import NI, Cartao, ConfirmarDialog, icone_label, rotulo

SELOS = {"ok": ("passou", "ok"), "wn": ("atenção", "wn"), "bad": ("falhou", "bad"), "mu": ("não rodou", "mu")}


@dataclass
class Teste:
    chave: str
    titulo: str
    desc: str
    ids: list[str]
    avalia: Callable[[Estado], tuple[str, str]]


def _chip(e: Estado) -> tuple[str, str]:
    st = e.status
    if e.sem_chip: return "bad", "Sem chip: o aparelho não leu o SIM. Insira um chip com plano de dados."
    if e.chip_lido is None: return "mu", "O aparelho não informou o ICCID."
    gp = st.gprs if st else None
    if gp and "up" in gp.lower(): return "ok", f"Chip lido, rede {st.sinal_rede or NI}, dados conectados."
    return "wn", f"Chip lido ({e.iccid}), mas os dados estão {gp or NI}. Confira APN e cobertura."


def _gps(e: Estado) -> tuple[str, str]:
    g = e.gps
    if not g: return "mu", "O aparelho não informou o estado do GPS."
    n = g.usados if g.usados is not None else None
    if g.fixado: return "ok", f"Posição fixada com {n if n is not None else '?'} satélites."
    return "wn", f"Sem fix ({n if n is not None else '?'} satélites usados). Teste em local aberto, com o aparelho parado por alguns minutos."


def _servidor(e: Estado) -> tuple[str, str]:
    if not e.servidor: return "bad", "Não consegui ler o servidor configurado."
    a = e.apn
    if a is None or not a.configurado: return "wn", "Há servidor, mas o APN não está gravado."
    proto = {0: "GT06", 1: "v1.8", 2: "v3"}.get(e.protocolo, NI) if e.protocolo is not None else NI
    gp = e.status.gprs if e.status else None
    on = bool(gp and "up" in gp.lower())
    return ("ok" if on else "wn"), f"Servidor {e.servidor.porta} · protocolo {proto} · APN {a.configurado}" + ("" if on else " · dados caídos, o servidor não pode ser alcançado agora.")


def _energia(e: Estado) -> tuple[str, str]:
    st = e.status
    if not st: return "mu", "Sem STATUS."
    v = st.bateria_v
    if st.so_bateria: return "wn", f"Só bateria ({v:.2f} V). Sem alimentação externa.".replace(".", ",") if v else "Só bateria. Sem alimentação externa."
    if st.carregando: return "ok", "Alimentação externa presente" + (f", tensão {v:.2f} V." .replace(".", ",") if v else ".")
    return "mu", "O firmware não informou o modo de alimentação."


TESTES = [Teste("chip", "Chip e rede", "Lê ICCID e STATUS. Confere se o chip foi lido e se os dados estão conectados.", ["iccid", "status"], _chip),
          Teste("gps", "GPS", "Lê STATUS. Confere se há posição fixada e quantos satélites.", ["status"], _gps),
          Teste("servidor", "Servidor e protocolo", "Lê servidor, protocolo, APN e STATUS.", ["servidor", "protocolo", "apn", "status"], _servidor),
          Teste("energia", "Energia", "Lê STATUS. Informa se está na bateria ou na alimentação externa.", ["status"], _energia)]


class PaginaTestes(QScrollArea):
    def __init__(self, jan) -> None:
        super().__init__()
        self.jan = jan
        self.setWidgetResizable(True); self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        w = QWidget(objectName="raiz"); self.setWidget(w)
        v = QVBoxLayout(w); v.setContentsMargins(12, 12, 12, 12); v.setSpacing(14)
        self.linhas: dict[str, tuple] = {}
        self.pendentes: dict[str, Teste] = {}
        topo = QHBoxLayout()
        topo.addWidget(rotulo("Testes só de leitura", titulo=True)); topo.addStretch(1)
        self.b_todos = QPushButton("Rodar todos"); self.b_todos.setProperty("primario", True); self.b_todos.clicked.connect(self._todos)
        topo.addWidget(self.b_todos); jan.exige_conexao(self.b_todos); v.addLayout(topo)
        c = Cartao(); v.addWidget(c)
        for t in TESTES: c.corpo.addWidget(self._linha(t.chave, t.titulo, t.desc, lambda _=False, t=t: self._rodar(t)))
        # ignição: passo a passo, lendo o STATUS em silêncio
        c_acc = Cartao("Ignição (ACC) passo a passo", "power"); v.addWidget(c_acc)
        c_acc.corpo.addWidget(self._linha("acc", "Ligar e desligar a ignição",
                                          "Clique em Iniciar e mude a ignição (ou o fio ACC) quando o app pedir. Ele lê o STATUS sozinho a cada 2 s, sem escrever nada no aparelho.", self._acc_alternar))
        self.linhas["acc"][3].setText("Iniciar")
        self._acc: dict | None = None
        self.t_acc = QTimer(self); self.t_acc.setInterval(2000); self.t_acc.timeout.connect(self._acc_tic)
        # gravação
        c2 = Cartao("Teste de gravação", "bolt"); v.addWidget(c2)
        c2.corpo.addWidget(self._linha("timer", "Gravar e restaurar o intervalo de envio (TIMER)",
                                       "Grava um valor 5 s diferente, confere, e devolve o original conferindo de novo. Nada de relé nem de reinício.", self._timer))
        # relé
        c3 = Cartao("Relé (bloquear e liberar o veículo)", "lock"); v.addWidget(c3)
        aviso = rotulo("Isto corta o combustível ou a ignição do veículo. Só use com o veículo parado e em local seguro.", tom="bad"); aviso.setWordWrap(True); c3.corpo.addWidget(aviso)
        self.seguro = QCheckBox("Confirmo: o veículo está parado e em condição segura"); c3.corpo.addWidget(self.seguro)
        h = QHBoxLayout(); self.b_bloq = QPushButton("Bloquear veículo…"); self.b_bloq.setProperty("perigo", True); self.b_lib = QPushButton("Liberar veículo…")
        self.b_bloq.clicked.connect(lambda: self._rele("relay_bloquear", "Bloquear veículo", "O relé corta o veículo. Depende do modo de corte configurado (Configurar > Avançado)."))
        self.b_lib.clicked.connect(lambda: self._rele("relay_liberar", "Liberar veículo", "O relé volta a liberar o veículo."))
        h.addWidget(self.b_bloq); h.addWidget(self.b_lib); h.addStretch(1); c3.corpo.addLayout(h)
        jan.exige_conexao(self.b_bloq, self.b_lib)
        self.l_rele = rotulo("Estado do relé: o aparelho não informa. Depois de enviar um comando, confirme olhando o veículo ou a bancada.", mu=True); self.l_rele.setWordWrap(True); c3.corpo.addWidget(self.l_rele)
        self.f_obs = QWidget(); ho = QHBoxLayout(self.f_obs); ho.setContentsMargins(0, 0, 0, 0)
        self.l_obs = rotulo("", titulo=True); ho.addWidget(self.l_obs)
        b_sim = QPushButton("Sim, o relé respondeu"); b_nao = QPushButton("Não aconteceu nada")
        b_sim.clicked.connect(lambda: self._obs(True)); b_nao.clicked.connect(lambda: self._obs(False))
        ho.addWidget(b_sim); ho.addWidget(b_nao); ho.addStretch(1); c3.corpo.addWidget(self.f_obs); self.f_obs.hide(); self._ult_rele = ""
        self.seguro.toggled.connect(lambda _on: self._sync_rele())
        self._sync_rele(); v.addStretch(1)

    def _linha(self, chave: str, titulo: str, desc: str, ao_rodar) -> QWidget:
        f = QWidget(); h = QHBoxLayout(f); h.setContentsMargins(0, 4, 0, 4); h.setSpacing(12)
        ico = icone_label("circle", "mu", 20); h.addWidget(ico, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout(); col.setSpacing(1)
        col.addWidget(rotulo(titulo, titulo=True)); d = rotulo(desc, mu=True); d.setWordWrap(True); col.addWidget(d)
        res = rotulo("", ); res.setWordWrap(True); col.addWidget(res); h.addLayout(col, 1)
        pill = rotulo("não rodou", pill="mu"); h.addWidget(pill, 0, Qt.AlignmentFlag.AlignTop)
        b = QPushButton("Rodar"); b.clicked.connect(ao_rodar); h.addWidget(b, 0, Qt.AlignmentFlag.AlignTop); self.jan.exige_conexao(b)
        self.linhas[chave] = (ico, pill, res, b)
        return f

    def _mostrar(self, chave: str, tom: str, texto: str) -> None:
        ico, pill, res, _b = self.linhas[chave]
        W.mudar_icone(ico, {"ok": "ok", "wn": "warn", "bad": "bad"}.get(tom, "circle"), tom)
        W.set_pill(pill, SELOS[tom][1], SELOS[tom][0]); res.setText(texto)

    # ---- leitura
    def _rodar(self, t: Teste) -> None:
        self.pendentes[t.chave] = t
        self.jan.trab.pedir("ler_campos", t.ids)

    def _todos(self) -> None:
        ids = list(dict.fromkeys(i for t in TESTES for i in t.ids))
        for t in TESTES: self.pendentes[t.chave] = t
        self.jan.trab.pedir("ler_campos", ids)

    def ao_campos_lidos(self, ids: list) -> None:
        e = self.jan.estado
        if not e: return
        if self._acc is not None and "status" in ids: self._acc_ler(e)
        for k, t in list(self.pendentes.items()):
            if set(t.ids) <= set(ids):
                self._mostrar(k, *t.avalia(e)); del self.pendentes[k]

    # ---- gravação TIMER
    def _timer(self) -> None:
        e = self.jan.estado
        if not e or not e.timer:
            self.jan.mostrar_banner("Primeiro leia o TIMER: vá em Configurar, marque o intervalo de envio e clique em Ler marcados.", "wn"); return
        t1, t2 = e.timer; novo = t1 + 5 if t1 + 5 <= 18000 else t1 - 5
        cmds = [montar_escrita("timer", t1=novo, t2=t2), montar_escrita("timer", t1=t1, t2=t2)]
        d = ConfirmarDialog(self.jan, "Teste de gravação do TIMER", cmds, "Serão enviados dois comandos, nesta ordem: o primeiro muda o valor e o segundo devolve o original. "
                            "O app confere cada um e sempre tenta restaurar, mesmo se a conferência falhar.", self.jan.mascara,
                            [f"Intervalo com ignição ligada: {t1} s → {novo} s → {t1} s", f"Ignição desligada: {t2} s (não muda)"])
        if d.exec() == ConfirmarDialog.DialogCode.Accepted:
            self._mostrar("timer", "mu", "Rodando…"); self.jan.trab.pedir("teste_timer")

    def resultado(self, chave: str, ok: bool, texto: str) -> None:
        if chave in self.linhas: self._mostrar(chave, "ok" if ok else "bad", texto)

    # ---- relé
    def _sync_rele(self) -> None:
        for b in (self.b_bloq, self.b_lib): b.setEnabled(self.seguro.isChecked() and self.jan.conectado and not self.jan.ocupado)

    def _rele(self, cid: str, titulo: str, desc: str) -> None:
        # nunca sai sozinho: só depois do clique de confirmação com o comando exato (confirmar_e_gravar)
        if self.jan.confirmar_e_gravar([montar_escrita(cid)], titulo, desc, [titulo + " (relé)"]):
            self._ult_rele = titulo.lower()
            self.l_obs.setText(f"Enviei «{titulo}». O relé respondeu?"); self.f_obs.show()

    def _obs(self, sim: bool) -> None:
        self.f_obs.hide()
        W.set_tom(self.l_rele, "ok" if sim else "bad")
        self.l_rele.setText(f"Confirmado por você: {self._ult_rele} " + ("— o relé respondeu." if sim else "— nada aconteceu. Confira o modo de corte (Configurar > Avançado), a ligação do relé e se o comando é aceito por este firmware.")
                            + " (O aparelho não informa o estado do relé; isto é o que você viu.)")

    # ---- ignição guiada
    ETAPAS = ["Ligar a ignição", "Desligar a ignição"]

    def _acc_alternar(self) -> None:
        if self._acc is None:
            self._acc = {"etapa": 0, "fim": time.time() + 120, "ok": [False, False], "inicio": True}
            self.linhas["acc"][3].setText("Cancelar"); self.t_acc.start(); self._acc_pintar(); self._acc_tic()
        else: self._acc_fim("mu", "Teste cancelado.")

    def _acc_pintar(self) -> None:
        a = self._acc
        if a is None: return
        linhas = [("✓ " if a["ok"][i] else "▶ " if i == a["etapa"] else "○ ") + f"{i + 1}. {t}" for i, t in enumerate(self.ETAPAS)]
        _ico, pill, res, _b = self.linhas["acc"]
        W.mudar_icone(_ico, "info", "inf"); W.set_pill(pill, "inf", "rodando"); res.setText("\n".join(linhas) + f"\nEsperando você… (até {int(max(0, a['fim'] - time.time()))} s)")

    def _acc_tic(self) -> None:
        a = self._acc
        if a is None: return
        if not self.jan.conectado: self._acc_fim("wn", "A conexão caiu durante o teste."); return
        if time.time() > a["fim"]:
            faltou = self.ETAPAS[a["etapa"]].lower(); self._acc_fim("bad", f"Não vi a ignição mudar em 2 minutos (faltou: {faltou}). Confira o fio ACC e o STATUS."); return
        self._acc_pintar()
        if not self.jan.ocupado: self.jan.trab.pedir("ler_campos", ["status"])

    def _acc_ler(self, e) -> None:
        a = self._acc; acc = e.status.acc if e.status else None
        if acc is None: self._acc_fim("mu", "Este firmware não informa a ignição (ACC) no STATUS: não dá para testar assim."); return
        if a["etapa"] == 0 and acc == "ON": a["ok"][0] = True; a["etapa"] = 1
        elif a["etapa"] == 1 and acc == "OFF": a["ok"][1] = True
        if all(a["ok"]): self._acc_fim("ok", "A ignição respondeu: o app viu ligada e depois desligada."); return
        self._acc_pintar()

    def _acc_fim(self, tom: str, texto: str) -> None:
        self.t_acc.stop(); self._acc = None; self.linhas["acc"][3].setText("Iniciar"); self._mostrar("acc", tom, texto)

    def atualizar(self) -> None:
        if self._acc is not None and not self.jan.conectado: self._acc_fim("wn", "A conexão caiu durante o teste.")
        self._sync_rele()
