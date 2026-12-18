"""Lista de portas USB com explicação em português e botões de conexão (usada na Visão geral e no Avançado)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget

from .. import ports
from . import tema as T
from . import widgets as W
from .widgets import rotulo


class PortasPainel(QWidget):
    def __init__(self, jan) -> None:
        super().__init__()
        self.jan = jan
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        self.resumo = rotulo("", mu=True); self.resumo.setWordWrap(True); v.addWidget(self.resumo)
        self.lista = QListWidget(); self.lista.setMinimumHeight(150); self.lista.setWordWrap(True)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.lista.itemDoubleClicked.connect(lambda _i: self._usar())
        v.addWidget(self.lista)
        h = QHBoxLayout()
        self.b_procurar = QPushButton("Procurar aparelho"); self.b_procurar.setProperty("primario", True)
        self.b_procurar.clicked.connect(jan.conectar_auto)
        self.b_porta = QPushButton("Usar porta selecionada"); self.b_porta.setToolTip("Tenta falar com o J16 na porta marcada (também vale duplo clique)")
        self.b_porta.clicked.connect(self._usar)
        h.addWidget(self.b_procurar); h.addWidget(self.b_porta); h.addStretch(1); v.addLayout(h)
        jan.paineis_portas.append(self)
        self.listar_sem_sondar()

    def _item(self, porta, texto: str, tom: str, icone: str) -> None:
        it = QListWidgetItem(f"{porta.dispositivo.split('/')[-1]}  ·  {texto}")
        it.setData(Qt.ItemDataRole.UserRole, porta.dispositivo)
        it.setIcon(T.icone(icone, T.cor(self.jan.tema, tom)))
        it.setToolTip(W.dica_segura(f"{porta.fabricante} {porta.vid}:{porta.pid} · interface {porta.interface}"))
        self.lista.addItem(it)

    def listar_sem_sondar(self) -> None:
        try: lista = ports.listar()
        except Exception: lista = []
        self.lista.clear()
        if not lista:
            self.resumo.setText("Nenhum modem USB encontrado. Use um cabo de dados e clique em Procurar aparelho."); return
        for p in lista: self._item(p, "ainda não testada", "mu", "info")
        self.resumo.setText(f"{lista[0].fabricante} ({lista[0].vid}:{lista[0].pid}) encontrado com {len(lista)} portas. Clique em Procurar aparelho.")

    def mostrar_sondas(self, sondas: list) -> None:
        self.lista.clear()
        if not sondas:
            self.resumo.setText("Nenhum modem USB encontrado. Confira o cabo (de dados) e se o aparelho está ligado."); return
        papeis = {"j16": ("✔ Porta do J16 — é esta que o app usa", "pr", "ok"), "at": ("Comandos AT do modem (não é a do J16)", "mu", "term"),
                  "diag": ("Diagnóstico do fabricante (ignorada)", "mu", "list"), "muda": ("Não respondeu (ignorada)", "mu", "circle")}
        ordem = {"j16": 0, "erro": 1, "at": 2, "muda": 3, "diag": 4}
        for s in sorted(sondas, key=lambda x: ordem.get(x.papel, 9)):
            if s.papel == "erro":
                txt, tom, ic = {"permissao": ("Sem permissão de acesso", "bad", "bad"), "ocupada": ("Em uso por outro programa", "wn", "warn")}.get(s.erro, ("Erro ao abrir", "bad", "bad"))
            else: txt, tom, ic = papeis.get(s.papel, (s.papel, "mu", "info"))
            self._item(s.porta, txt, tom, ic)
        j = next((x for x in sondas if x.papel == "j16"), None); f = sondas[0].porta
        self.resumo.setText(f"{f.fabricante} {f.vid}:{f.pid} · J16 respondeu em {j.porta.dispositivo.split('/')[-1]}" if j else
                            f"{f.fabricante} {f.vid}:{f.pid} encontrado, mas nenhuma porta respondeu como J16. Selecione uma porta e clique em Usar porta selecionada.")

    def _usar(self) -> None:
        it = self.lista.currentItem()
        if not it or not it.data(Qt.ItemDataRole.UserRole):
            self.jan.mostrar_banner("Clique primeiro numa porta da lista.", "wn"); return
        self.jan.trab.pedir("porta", it.data(Qt.ItemDataRole.UserRole))
