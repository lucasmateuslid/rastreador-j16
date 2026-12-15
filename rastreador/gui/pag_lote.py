"""Lote: configurar vários rastreadores em sequência. Uma linha na tabela por aparelho; o modelo diz o que gravar.

Nada é lido ou gravado sozinho: o app só lê quando você conecta ou clica em Ler, e só grava quando você clica em Gravar
(com a confirmação mostrando os comandos exatos, a menos que você marque para não perguntar de novo NESTA sessão)."""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLineEdit,
                               QMessageBox, QPushButton, QScrollArea, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import lote as L
from .. import ports
from ..armazenamento import pasta_dados
from . import tema as T
from . import widgets as W
from .widgets import Cartao, rotulo

COLUNAS = ["#", "Hora", "IMEI", "ICCID", "Equipamento", "APN", "Servidor", "Intervalos", "Situação", "Observação"]
TOM = {"lido": "mu", "igual": "ok", "conferido": "ok", "diferente": "wn", "divergiu": "bad", "interrompido": "bad", "falhou": "bad", "gravando": "wn"}
LARG = {"apn": 170, "usuario": 110, "senha": 110, "indice": 60, "host": 250, "porta": 80, "t1": 80, "t2": 80, "h": 56, "m": 56, "seg": 100}


class PaginaLote(QScrollArea):
    @property
    def modelo(self) -> L.Modelo:
        return self.modelos.setdefault(self.chave, L.Modelo(self.chave))

    def __init__(self, jan, arquivo_tabela: Path | None = None, pasta_modelo: Path | None = None) -> None:
        super().__init__()
        self.jan = jan
        if jan.demo and pasta_modelo is None:        # demonstração e testes nunca tocam nos dados reais do usuário
            import tempfile
            pasta_modelo = Path(tempfile.mkdtemp(prefix="rastreador-lote-demo-")); arquivo_tabela = pasta_modelo / "tabela.json"
        self.pasta_modelo = pasta_modelo
        self.tabela = L.Tabela(arquivo_tabela if arquivo_tabela is not None else pasta_dados() / "lote-tabela.json")
        self.modelos = L.carregar_modelos(pasta_modelo)        # um padrão por equipamento (J16, EC33MX...)
        self.chave = "J16"                                      # equipamento cujo padrão está na tela
        self.pend: str | None = None          # IMEI com gravação em andamento (esperando a conferência)
        self._inicial = False                 # a próxima leitura é a da conexão (única que pode disparar a configuração automática)
        self._auto_tentado: set[str] = set()  # IMEIs já configurados automaticamente nesta sessão: nunca em laço
        self.entradas: dict[tuple[str, str], QLineEdit | QComboBox] = {}
        self.marcas: dict[str, QCheckBox] = {}
        self.setWidgetResizable(True); self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        raiz = QWidget(objectName="raiz"); self.setWidget(raiz)
        v = QVBoxLayout(raiz); v.setContentsMargins(12, 12, 12, 12); v.setSpacing(10)

        # ---- ações (duas linhas: não estoura em janela estreita)
        barra = QHBoxLayout(); barra.setSpacing(8); opcoes = QHBoxLayout(); opcoes.setSpacing(16)
        self.b_ler = QPushButton("Ler este aparelho"); self.b_ler.clicked.connect(self._ler)
        self.b_gravar = QPushButton("Gravar modelo neste aparelho"); self.b_gravar.setProperty("primario", True); self.b_gravar.clicked.connect(self._gravar)
        self.k_semperguntar = QCheckBox("Não pedir confirmação de novo nesta sessão")
        self.k_semperguntar.setToolTip("Cada gravação continua sendo um clique seu, mas sem a janela de confirmação. Vale só até fechar o app.")
        self.k_autocfg = QCheckBox("Configurar automaticamente ao conectar")
        self.k_autocfg.setToolTip("Ao conectar um aparelho reconhecido que tenha padrão e esteja diferente dele, grava o padrão sem perguntar de novo. Vale até fechar o app.")
        self.k_autocfg.toggled.connect(self._armar)
        self.k_auto = QCheckBox("Conectar sozinho ao plugar o próximo"); self.k_auto.toggled.connect(self._auto)
        self.k_auto.setToolTip("Só procura a porta USB; não lê nem grava nada além de conectar e ler, como o botão Conectar.")
        for w in (self.b_ler, self.b_gravar): barra.addWidget(w)
        barra.addStretch(1)
        opcoes.addWidget(self.k_autocfg); opcoes.addWidget(self.k_semperguntar); opcoes.addWidget(self.k_auto); opcoes.addStretch(1)
        self.b_csv = QPushButton("Exportar CSV"); self.b_csv.clicked.connect(self._exportar)
        self.b_novo = QPushButton("Novo lote"); self.b_novo.clicked.connect(self._novo)
        barra.addWidget(self.b_csv); barra.addWidget(self.b_novo)
        v.addLayout(barra); v.addLayout(opcoes)
        self.aviso = rotulo("", tom="wn"); self.aviso.setWordWrap(True); self.aviso.hide(); v.addWidget(self.aviso)

        # ---- modelo
        self.c_modelo = Cartao("Modelo: o que gravar em cada aparelho", "sliders")
        topo_modelo = QHBoxLayout(); topo_modelo.setSpacing(8)
        self.b_editar = QPushButton(); self.b_editar.setCheckable(True); self.b_editar.toggled.connect(self._alternar_modelo)
        self.c_equip = QComboBox(); self.c_equip.setMinimumWidth(130); self.c_equip.activated.connect(lambda _i: self._trocar_equipamento(self.c_equip.currentText()))
        self.c_equip.setToolTip("Cada equipamento tem o seu padrão. Ao conectar um aparelho, vale o padrão do equipamento dele.")
        topo_modelo.addWidget(rotulo("Padrão do equipamento", mu=True)); topo_modelo.addWidget(self.c_equip); topo_modelo.addWidget(self.b_editar); topo_modelo.addStretch(1)
        self.c_modelo.corpo.addLayout(topo_modelo)
        self._listar_equipamentos()
        self.edicao = QWidget(); ev = QVBoxLayout(self.edicao); ev.setContentsMargins(0, 0, 0, 0); self.c_modelo.corpo.addWidget(self.edicao)
        self.grade = QGridLayout(); self.grade.setHorizontalSpacing(10); self.grade.setVerticalSpacing(6); ev.addLayout(self.grade)
        self._montar_modelo()
        self.previa = rotulo("", mu=True); self.previa.setWordWrap(True); self.previa.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.c_modelo.corpo.addWidget(self.previa)
        v.addWidget(self.c_modelo)

        # ---- tabela
        self.resumo = rotulo("", titulo=True); v.addWidget(self.resumo)
        self.t = QTableWidget(0, len(COLUNAS)); self.t.setHorizontalHeaderLabels(COLUNAS)
        self.t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.t.verticalHeader().setVisible(False); self.t.setAlternatingRowColors(True); self.t.setMinimumHeight(260)
        h = self.t.horizontalHeader(); h.setStretchLastSection(True); h.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for i, w in enumerate([44, 70, 140, 170, 130, 130, 190, 90, 150]): self.t.setColumnWidth(i, w)
        v.addWidget(self.t, 1)
        self.b_editar.setChecked(not self.modelo.campos)
        self._alternar_modelo(self.b_editar.isChecked())

        # vigia de USB (desligado por padrão e nunca em demonstração)
        self.vigia = QTimer(self); self.vigia.setInterval(2000); self.vigia.timeout.connect(self._vigiar)
        self._sig = None; self._estavel = 0; self._armado = False; self._tent = 0; self._pausa = 0
        self._refazer_tabela(); self._atualizar_previa()

    # ------------------------------------------------------------------ modelo
    def _montar_modelo(self) -> None:
        campos_ui = {"apn": [("apn", "APN"), ("usuario", "usuário"), ("senha", "senha")], "servidor": [("indice", "slot"), ("host", "servidor"), ("porta", "porta")],
                     "timer": [("t1", "ligada (s)"), ("t2", "desligada (s)")], "fuso": [("ew", "E/W"), ("h", "horas"), ("m", "min")], "dormencia": [("seg", "segundos")]}
        for lin, cid in enumerate(L.CAMPOS):
            k = QCheckBox(L.ROTULO[cid]); k.setChecked(cid in self.modelo.campos); k.toggled.connect(lambda _on, c=cid: self._mudou(c)); self.marcas[cid] = k
            self.grade.addWidget(k, lin, 0)
            caixa = QHBoxLayout(); caixa.setSpacing(6)
            atuais = self.modelo.campos.get(cid, L.PADRAO[cid])
            for campo, rot in campos_ui[cid]:
                caixa.addWidget(rotulo(rot, mu=True))
                if campo == "ew":
                    w = QComboBox(); w.addItems(["W", "E"]); w.setCurrentText(str(atuais.get("ew", "W"))); w.setFixedWidth(60); w.setMinimumHeight(28); w.activated.connect(lambda _i, c=cid: self._mudou(c, True))
                elif campo == "indice":
                    w = QComboBox(); w.addItems(["0", "1"]); w.setCurrentText(str(atuais.get("indice", "0"))); w.setFixedWidth(60); w.setMinimumHeight(28); w.activated.connect(lambda _i, c=cid: self._mudou(c, True))
                else:
                    w = QLineEdit(str(atuais.get(campo, ""))); w.setFixedWidth(LARG.get(campo, 110)); w.setMinimumHeight(28); w.textEdited.connect(lambda _t, c=cid: self._mudou(c, True))
                self.entradas[(cid, campo)] = w; caixa.addWidget(w)
            caixa.addStretch(1); self.grade.addLayout(caixa, lin, 1)
        self.grade.setColumnStretch(1, 1); self.grade.setColumnMinimumWidth(0, 230)

    def _aviso(self, txt: str) -> None:
        self.aviso.setText(txt); self.aviso.setVisible(bool(txt))

    def _alternar_modelo(self, aberto: bool) -> None:
        self.edicao.setVisible(aberto)
        self.b_editar.setText("Ocultar o modelo ▴" if aberto else "Editar o modelo ▾")

    def _ler_campos(self, cid: str) -> dict:
        out = {}
        for (c, campo), w in self.entradas.items():
            if c == cid: out[campo] = w.currentText() if isinstance(w, QComboBox) else w.text().strip()
        if cid == "servidor": out["flag"] = "0"
        return out

    def _mudou(self, cid: str, editou: bool = False) -> None:
        if editou and not self.marcas[cid].isChecked(): self.marcas[cid].setChecked(True); return   # editar um campo inclui o item
        if self.marcas[cid].isChecked(): self.modelo.campos[cid] = self._ler_campos(cid)
        else: self.modelo.campos.pop(cid, None)
        try: L.salvar_modelos(self.modelos, self.pasta_modelo)
        except OSError: pass
        if self.k_autocfg.isChecked():          # o que foi aprovado era o padrão anterior: desliga e pede para aprovar o novo
            self.k_autocfg.setChecked(False); self._aviso("Você mudou o padrão: a configuração automática foi desligada. Ative de novo para aprovar o novo padrão.")
        self._atualizar_previa(); self._sync_botoes()

    def _listar_equipamentos(self) -> None:
        chaves = sorted(set(self.modelos) | {"J16", self.chave})
        self.c_equip.blockSignals(True); self.c_equip.clear(); self.c_equip.addItems(chaves); self.c_equip.setCurrentText(self.chave); self.c_equip.blockSignals(False)

    def _trocar_equipamento(self, chave: str) -> None:
        if not chave or chave == self.chave and chave in self.modelos: return
        self.chave = chave; self.modelos.setdefault(chave, L.Modelo(chave)); self._listar_equipamentos()
        for cid in L.CAMPOS:                                  # recarrega os campos da tela com o padrão escolhido (sem disparar edição)
            vals = self.modelo.campos.get(cid, L.PADRAO[cid])
            self.marcas[cid].blockSignals(True); self.marcas[cid].setChecked(cid in self.modelo.campos); self.marcas[cid].blockSignals(False)
            for (c, campo), w in self.entradas.items():
                if c != cid: continue
                w.blockSignals(True)
                if isinstance(w, QComboBox): w.setCurrentText(str(vals.get(campo, w.currentText())))
                else: w.setText(str(vals.get(campo, "")))
                w.blockSignals(False)
        self._atualizar_previa(); self._sync_botoes()

    # ------------------------------------------------------------------ configurar sozinho ao conectar
    def _confirmar_armar(self, resumo: str) -> bool:
        return QMessageBox.question(self, "Configurar automaticamente ao conectar",
                                    "A partir de agora, cada aparelho reconhecido que tenha padrão e esteja DIFERENTE dele será gravado assim que conectar, "
                                    "sem perguntar de novo, e vai reiniciar.\n\nVale só até você fechar o app (ou mudar o padrão).\n\n" + resumo,
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel) == QMessageBox.StandardButton.Yes

    def _armar(self, on: bool) -> None:
        if not on: return
        partes = []
        for chave, m in sorted(self.modelos.items()):
            if not m.campos: continue
            erros = m.erros()
            if erros: partes.append(f"{chave}: padrão com problema ({'; '.join(erros)}): fora"); continue
            if chave != "J16": partes.append(f"{chave}: só lê (gravação não confirmada neste firmware): fora"); continue
            partes.append(f"{chave}:\n   " + "\n   ".join(self.jan.mascara(c) for _, c in m.comandos()))
        gravaveis = [c for c, m in self.modelos.items() if c == "J16" and m.campos and not m.erros()]
        if not gravaveis:
            self.k_autocfg.blockSignals(True); self.k_autocfg.setChecked(False); self.k_autocfg.blockSignals(False)
            self._aviso("Defina e marque o que gravar no padrão de um equipamento que o app saiba gravar (hoje: J16) antes de ligar a configuração automática."); return
        if not self._confirmar_armar("\n".join(partes)):
            self.k_autocfg.blockSignals(True); self.k_autocfg.setChecked(False); self.k_autocfg.blockSignals(False)
        else:
            self._aviso("")

    def ao_conectou(self) -> None:
        self._inicial = True

    def _atualizar_previa(self) -> None:
        if not self.modelo.campos:
            self.previa.setText("Marque o que deve ser gravado. O que não estiver marcado não é tocado."); return
        erros = self.modelo.erros()
        if erros: self.previa.setText("Corrija antes de gravar: " + " · ".join(erros)); W.set_tom(self.previa, "bad"); return
        W.set_tom(self.previa, "mu")
        self.previa.setText("Comandos que serão enviados (nesta ordem): " + "   ".join(self.jan.mascara(c) for _, c in self.modelo.comandos())
                            + ("   — o aparelho reinicia uma vez no fim (~30 s)." if self.modelo.reinicia else ""))

    # ------------------------------------------------------------------ ações
    def _sync_botoes(self) -> None:
        j = self.jan; ok = j.conectado and not j.ocupado
        self.b_ler.setEnabled(ok)
        pode, porque = L.pode_gravar(j.estado) if j.conectado else (False, "")
        self.b_gravar.setEnabled(ok and pode and bool(self.modelo.campos) and not self.modelo.erros())
        self.b_gravar.setToolTip("" if self.b_gravar.isEnabled() else (porque or "Conecte, leia o aparelho e marque algo no modelo."))
        self._aviso(porque if (j.conectado and j.estado is not None and not pode and porque) else "")

    def _ler(self) -> None:
        self.jan.trab.pedir("ler")

    def _gravar(self) -> None:
        j = self.jan; e = j.estado
        pode, porque = L.pode_gravar(e)
        if not pode: self._aviso(porque); return
        if not e.imei: self._aviso("Não li o IMEI deste aparelho; leia antes de gravar."); return
        if L.chave_equipamento(e) != self.chave:
            self._trocar_equipamento(L.chave_equipamento(e) or self.chave)
            self._aviso(f"A tela mostrava o padrão de outro equipamento; agora mostra o do aparelho conectado ({self.chave}). Confira e clique de novo."); return
        erros = self.modelo.erros()
        if erros: self._aviso("Modelo com problema: " + " · ".join(erros)); return
        cmds = [c for _, c in self.modelo.comandos()]; conferir = self.modelo.ids_para_conferir()
        if self.k_semperguntar.isChecked():
            ok = True; j.trab.pedir("gravar", cmds, self.modelo.reinicia, conferir)
        else:
            ok = j.confirmar_e_gravar(cmds, "Gravar o modelo neste aparelho", f"Aparelho IMEI {j.m_imei(e.imei)}. O aparelho recebe tudo e reinicia uma vez no fim.",
                                      [f"{L.ROTULO[c]}" for c in self.modelo.campos], conferir)
        if ok:
            self.pend = e.imei; self.tabela.marcar(e.imei, "gravando", "gravando e conferindo…"); self._refazer_tabela()

    def registrar(self, est) -> None:
        """Chamado pela janela a cada leitura concluída de um J16: cria/atualiza a linha do aparelho."""
        if not est.imei: return
        antiga = self.tabela.achar(est.imei)
        inicial, self._inicial = self._inicial, False
        chave = L.chave_equipamento(est)
        modelo = self.modelos.get(chave) if chave else None
        if chave and chave != self.chave and modelo is not None: self._trocar_equipamento(chave)     # a tela acompanha o aparelho conectado
        dif = L.divergencias(modelo, est) if modelo is not None and modelo.campos else None
        auto = False
        if self.pend == est.imei:
            sit, obs = ("conferido", "") if not dif else ("divergiu", " · ".join(dif)); self.pend = None
        elif dif is None: sit, obs = "lido", ""
        elif not dif: sit, obs = ("conferido" if antiga and antiga.situacao == "conferido" else "igual"), ""
        else:
            sit, obs = "diferente", " · ".join(dif)
            auto = inicial and self.k_autocfg.isChecked() and self._pode_auto(est, modelo)
        if auto:
            self._auto_tentado.add(est.imei); self.pend = est.imei
            self.tabela.registrar(est, "gravando", "configurando automaticamente: " + obs); self._refazer_tabela()
            self.jan.trab.pedir("gravar", [c for _, c in modelo.comandos()], modelo.reinicia, modelo.ids_para_conferir()); return
        if inicial and self.k_autocfg.isChecked() and dif and not auto:
            obs += " · NÃO configurado automaticamente: " + self._motivo_sem_auto(est, modelo)
        self.tabela.registrar(est, sit, obs); self._refazer_tabela()

    def _pode_auto(self, est, modelo) -> bool:
        return L.pode_gravar(est)[0] and not modelo.erros() and est.imei not in self._auto_tentado and L.chave_equipamento(est) == "J16"

    def _motivo_sem_auto(self, est, modelo) -> str:
        if not L.pode_gravar(est)[0]: return L.pode_gravar(est)[1]
        if modelo.erros(): return "o padrão tem problema"
        if est.imei in self._auto_tentado: return "já foi tentado neste aparelho nesta sessão (para não repetir em laço)"
        return "equipamento sem gravação automática"

    def ao_desconectou(self) -> None:
        if self.pend:
            self.tabela.marcar(self.pend, "interrompido", "a conexão caiu antes da conferência: leia o aparelho de novo"); self.pend = None; self._refazer_tabela()

    def _exportar(self) -> None:
        nome, _ = QFileDialog.getSaveFileName(self, "Exportar tabela do lote", time.strftime("lote-%Y%m%d-%H%M.csv"), "CSV (*.csv)")
        if nome:
            try: Path(nome).write_text(L.para_csv(self.tabela.linhas), encoding="utf-8-sig")
            except OSError as e: self._aviso(f"Não consegui salvar: {e}")

    def _novo(self) -> None:
        if not self.tabela.linhas: return
        if QMessageBox.question(self, "Novo lote", f"Apagar a tabela com {len(self.tabela.linhas)} aparelho(s)? Exporte o CSV antes se precisar dele.",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel) == QMessageBox.StandardButton.Yes:
            self.tabela.limpar(); self._refazer_tabela()

    # ------------------------------------------------------------------ tabela
    def _refazer_tabela(self) -> None:
        t = ATUAL_TEMA(); linhas = self.tabela.linhas
        self.t.setRowCount(len(linhas))
        atual = self.jan.estado.imei if self.jan.estado else None
        for r, l in enumerate(linhas):
            vals = [str(l.n), l.hora, self.jan.m_imei(l.imei), l.iccid, l.equipamento, l.apn, self.jan.m_host(l.servidor.split(":")[0]) + (":" + l.servidor.split(":")[1] if ":" in l.servidor else "") if l.servidor else "",
                    l.intervalos, L.SITUACOES.get(l.situacao, l.situacao), l.obs]
            for c, txt in enumerate(vals):
                it = QTableWidgetItem(txt); it.setToolTip(txt)
                if c == 8: it.setForeground(QColor(T.cor(t, TOM.get(l.situacao, "mu")))); f = it.font(); f.setBold(True); it.setFont(f)
                if l.imei == atual and self.jan.conectado: f = it.font(); f.setBold(True); it.setFont(f)
                self.t.setItem(r, c, it)
        self.t.scrollToBottom() if linhas else None
        r = self.tabela.resumo()
        n = r["total"]
        ok = r.get("conferido", 0) + r.get("igual", 0); dif = r.get("diferente", 0) + r.get("divergiu", 0) + r.get("interrompido", 0)
        self.resumo.setText(f"{n} aparelho(s) neste lote · {ok} no modelo · {dif} precisam de atenção" if n else "Nenhum aparelho ainda: conecte um e ele aparece aqui.")

    # ------------------------------------------------------------------ plugar o próximo
    def _auto(self, on: bool) -> None:
        if on and self.jan.demo: self.k_auto.blockSignals(True); self.k_auto.setChecked(False); self.k_auto.blockSignals(False); self._aviso("Indisponível na demonstração."); return
        self._sig, self._estavel, self._armado, self._tent, self._pausa = None, 0, False, 0, 0
        self.vigia.start() if on else self.vigia.stop()

    def _vigiar(self) -> None:
        j = self.jan
        if j.fase not in ("desconectado", "erro") or j.ocupado: return
        try:
            atual = frozenset((p.dispositivo, p.vid, p.pid, p.interface) for p in ports.listar() if p.dica == "app" or ports.espera_app_j16(p.vid, p.pid))
        except Exception:
            return
        if atual != self._sig:                       # algo foi plugado ou desplugado: novo evento
            self._sig, self._estavel, self._armado, self._tent, self._pausa = atual, 0, bool(atual), 0, 0
            return
        if self._pausa > 0: self._pausa -= 1; return
        self._estavel += 1
        if self._armado and atual and self._estavel >= 2:     # estável por ~4 s (o firmware ainda pode estar subindo)
            self._tent += 1; j.conectar_auto()
            if self._tent >= 4: self._armado = False          # não insiste para sempre; outro plug rearma
            else: self._pausa = 5

    def ao_tema(self) -> None: self._refazer_tabela()

    def atualizar(self) -> None:
        self._sync_botoes(); self._atualizar_previa(); self._refazer_tabela()


def ATUAL_TEMA() -> str:
    return W.ATUAL["tema"]
