"""Avançado / Técnico: console direto, log, lista de comandos conhecidos e portas. Escondido por padrão no menu, mas sempre à mão."""
from __future__ import annotations

import html
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLineEdit, QPlainTextEdit, QPushButton, QSplitter, QTabWidget,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import safety
from ..catalogo import CATALOGO, POR_ID
from ..transport import Evento
from . import tema as T
from . import widgets as W
from .portas_painel import PortasPainel
from .widgets import rotulo, set_pill


def montar_entrada(t: str) -> str:
    """Aceita `TIMER` ou `STATUS`: acrescenta AT^GT_CM=...# sozinho. Texto que já começa com AT vai como está."""
    t = t.strip()
    if not t or t.upper().startswith("AT"): return t
    return "AT^GT_CM=" + t.rstrip("#") + "#"


class PaginaAvancado(QWidget):
    def __init__(self, jan) -> None:
        super().__init__()
        self.jan = jan
        self.filtros = {"tx": True, "rx": True, "nmea": False, "sistema": True}   # NMEA desligado: GPSTC inunda o log
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0)
        abas = QTabWidget(); v.addWidget(abas)
        self.painel_console = self._aba_console()   # fica num painel embaixo da janela (Exibir > Mostrar console)
        abas.addTab(self._aba_comandos(), "Comandos conhecidos")
        p = QWidget(objectName="raiz"); pv = QVBoxLayout(p); pv.setContentsMargins(20, 16, 20, 16)
        self.portas = PortasPainel(jan); pv.addWidget(self.portas)
        pv.addWidget(self._faixa_registro()); pv.addStretch(1)
        abas.addTab(p, "Portas USB")

    def _faixa_registro(self) -> QWidget:
        """Onde fica o registro de quedas e comandos em disco (senha, IMEI e ICCID já saem mascarados)."""
        f = QFrame(objectName="cartao"); h = QHBoxLayout(f); h.setContentsMargins(16, 10, 16, 10); h.setSpacing(10)
        reg = self.jan.trab.registro
        h.addWidget(rotulo("Registro de quedas e comandos", titulo=True))
        txt = str(reg.arquivo) if reg.ativo else "desligado na demonstração"
        l = rotulo(txt, mu=True); l.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse); h.addWidget(l, 1)
        b = QPushButton("Abrir pasta"); b.setEnabled(reg.ativo); b.setToolTip("Senha de APN, endereço do servidor, IMEI e ICCID saem mascarados. Confira o arquivo antes de colar em público.")
        b.clicked.connect(lambda: __import__("PySide6.QtGui", fromlist=["x"]).QDesktopServices.openUrl(
            __import__("PySide6.QtCore", fromlist=["x"]).QUrl.fromLocalFile(str(reg.arquivo.parent))))
        h.addWidget(b)
        return f

    # ---- console
    def _aba_console(self) -> QWidget:
        w = QWidget(objectName="raiz"); v = QVBoxLayout(w); v.setContentsMargins(16, 12, 16, 12); v.setSpacing(8)
        topo = QHBoxLayout(); topo.setSpacing(6)
        self.b_filtros: dict[str, QPushButton] = {}
        for k, n in (("tx", "Enviado"), ("rx", "Recebido"), ("nmea", "NMEA"), ("sistema", "Sistema")):
            b = QPushButton(n); b.setCheckable(True); b.setChecked(self.filtros[k]); b.setProperty("filtro", True)
            b.toggled.connect(lambda on, k=k: self._filtro(k, on)); topo.addWidget(b); self.b_filtros[k] = b
        topo.addStretch(1)
        b = QPushButton("Limpar"); b.clicked.connect(self._limpar); topo.addWidget(b)
        b = QPushButton("Exportar .log"); b.clicked.connect(self.exportar); topo.addWidget(b)
        v.addLayout(topo)
        self.texto = QPlainTextEdit(); self.texto.setReadOnly(True); self.texto.setFont(T.fonte_mono(10)); self.texto.setMaximumBlockCount(3000)
        v.addWidget(self.texto, 1)
        ent = QHBoxLayout(); ent.addWidget(rotulo(">", titulo=True))
        self.entrada = QLineEdit(); self.entrada.setFont(T.fonte_mono(10)); self.entrada.setPlaceholderText("STATUS   ou   TIMER   ou   AT^GT_CM=STATUS#")
        self.risco = rotulo("digite um comando", pill="mu"); self.b_enviar = QPushButton("Enviar"); self.b_enviar.setProperty("primario", True)
        ent.addWidget(self.entrada, 1); ent.addWidget(self.risco); ent.addWidget(self.b_enviar); v.addLayout(ent)
        self.entrada.textChanged.connect(self._risco); self.entrada.returnPressed.connect(self._enviar); self.b_enviar.clicked.connect(self._enviar)
        dica = rotulo("Leituras vão direto. Comando que grava pede confirmação, com o comando exato.", mu=True); dica.setWordWrap(True); v.addWidget(dica)
        return w

    def _risco(self) -> None:
        t = montar_entrada(self.entrada.text())
        if not t: set_pill(self.risco, "mu", "digite um comando"); return
        r = safety.classificar(t)
        set_pill(self.risco, {0: "ok", 1: "wn", 2: "wn", 3: "bad"}[r.nivel], r.nome.upper()); self.risco.setToolTip(r.motivo)

    def _enviar(self) -> None:
        j = self.jan; t = montar_entrada(self.entrada.text())
        if not t: return
        if not j.conectado: j.mostrar_banner("Sem conexão com o aparelho. Clique em Procurar aparelho.", "wn"); return
        r = safety.classificar(t)
        if r.exige_confirmacao:
            if not j.confirmar_e_gravar([t], "Enviar comando digitado", "Este comando foi classificado como: " + r.motivo + "."): return
        else:
            j.trab.pedir("enviar", t, False)
        self.entrada.clear()

    def anexar(self, ev: Evento) -> None:
        if self.filtros.get(ev.tipo, True): self._linha(ev)

    def _linha(self, ev: Evento) -> None:
        j = self.jan
        cor = {"tx": "pr", "rx": "tx", "nmea": "mu", "sistema": "inf"}.get(ev.tipo, "tx")
        seta = {"tx": "→", "rx": "←", "nmea": "≈", "sistema": "•"}.get(ev.tipo, "?")
        hora = time.strftime("%H:%M:%S", time.localtime(ev.t)) + f".{int(ev.t * 1000) % 1000:03d}"
        c = T.cor(j.tema, cor)
        self.texto.appendHtml(f'<span style="color:{T.cor(j.tema, "mu")}">{hora}</span> <b style="color:{c}">{seta}</b> '
                              f'<span style="color:{c}">{html.escape(j.mascara(ev.texto))}</span>')

    def redesenhar_log(self) -> None:
        self.texto.clear()
        for ev in self.jan.eventos:
            if self.filtros.get(ev.tipo, True): self._linha(ev)

    def _filtro(self, k: str, on: bool) -> None:
        self.filtros[k] = on; self.redesenhar_log()

    def _limpar(self) -> None:
        self.jan.eventos.clear(); self.texto.clear()

    def exportar(self) -> None:
        nome, _ = QFileDialog.getSaveFileName(self, "Exportar log", f"bancada-j16-{time.strftime('%Y%m%d-%H%M%S')}.log", "Log (*.log *.txt)")
        if nome:
            with open(nome, "w", encoding="utf-8") as f: f.write("\n".join(self.jan.mascara(ev.formatado()) for ev in self.jan.eventos))

    # ---- comandos conhecidos
    def _aba_comandos(self) -> QWidget:
        w = QWidget(objectName="raiz"); v = QVBoxLayout(w); v.setContentsMargins(16, 12, 16, 12); v.setSpacing(8)
        v.addWidget(rotulo("Duplo clique executa um comando de leitura. Os que gravam ficam em Configurar.", mu=True))
        self.arvore = QTreeWidget(); self.arvore.setHeaderLabels(["Comando", "Confiança", "Risco", "Texto"]); self.arvore.setColumnWidth(0, 330); self.arvore.setColumnWidth(1, 150)
        grupos: dict[str, QTreeWidgetItem] = {}
        for c in CATALOGO:
            g = grupos.get(c.grupo)
            if g is None:
                g = QTreeWidgetItem([c.grupo]); g.setFlags(Qt.ItemFlag.ItemIsEnabled); self.arvore.addTopLevelItem(g); g.setExpanded(True); grupos[c.grupo] = g
            txt = c.texto_leitura() or (f"AT^GT_CM={c.escrita}#" if c.escrita and not c.escrita.endswith("#") else f"AT^GT_CM={c.escrita}")
            r = safety.classificar(txt)
            it = QTreeWidgetItem([c.titulo, c.selo, r.nome, txt]); it.setData(0, Qt.ItemDataRole.UserRole, c.id); it.setToolTip(0, c.nota or c.titulo); g.addChild(it)
        self.arvore.itemDoubleClicked.connect(self._clicou)
        v.addWidget(self.arvore, 1)
        return w

    def _clicou(self, item: QTreeWidgetItem) -> None:
        cid = item.data(0, Qt.ItemDataRole.UserRole)
        if not cid: return
        c = POR_ID[cid]
        if not self.jan.conectado: self.jan.mostrar_banner("Conecte o aparelho antes de executar comandos.", "wn"); return
        if c.leitura: self.jan.trab.pedir("enviar", c.texto_leitura(), False)
        else: self.jan.ir("config" if cid not in ("relay_bloquear", "relay_liberar", "reiniciar", "limpar_backup", "fabrica") else "testes")

    def atualizar(self) -> None:
        pass

    def ao_tema(self) -> None:
        self.redesenhar_log()
