"""Janela principal: cabeçalho enxuto + navegação lateral + páginas (uma área por vez, resumo primeiro)."""
from __future__ import annotations

import html
import re
import sys
import time
from collections import deque

from PySide6.QtCore import QSettings, QTimer, Qt
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QProgressBar, QPushButton,
                               QSizePolicy, QSplitter, QTabWidget, QToolBar, QToolButton, QVBoxLayout, QWidget)

from .. import iccid as iccid_mod
from .. import ports, safety
from ..leitura import OPCIONAIS, ORDEM, Estado
from ..transport import Evento
from . import tema as T
from . import widgets as W
from .widgets import NI, ConfirmarDialog, icone_label, rotulo
from .trabalhador import Trabalhador

NAV = [("visao", "home", "Geral"), ("analise", "gps", "Análise"), ("analise_atys", "gps", "Análise"), ("config", "sliders", "Configurar"),
       ("config_atys", "sliders", "Configurar SimCom"), ("lote", "layers", "Lote"), ("testes", "bolt", "Testes"), ("testes_atys", "bolt", "Testes"),
       ("avancado", "term", "Avançado")]
# cada indicador da faixa leva à seção de Análise que o explica
KPIS = [("chip", "sim", "Chip", "linha"), ("rede", "signal", "Rede", "linha"), ("bateria", "battery", "Alimentação", "energia"),
        ("gps", "gps", "GPS", "gps"), ("acc", "power", "Ignição", "equipamento"), ("defesa", "shield", "Defesa", "equipamento"),
        ("proto", "flag", "Protocolo", "equipamento")]


class Janela(QMainWindow):
    def __init__(self, trab: Trabalhador, demo: bool = False) -> None:
        super().__init__()
        self.trab, self.demo = trab, demo
        self.cfg = QSettings("rastreador-j16", "bancada")
        t = self.cfg.value("tema", "light")
        self.tema = t if t in T.PALETAS else "light"
        self.ocultar = str(self.cfg.value("ocultar", "false")).lower() == "true"
        self.estado: Estado | None = None
        self.fase = "desconectado"   # último estado de conexão informado pelo trabalhador
        self.linha = None            # modem_at.Linha (perfil 'modem AT')
        self.atys = None             # atys.Leitura (perfil ATYS: J16 com módulo SimCom)
        self.modo = "j16"
        self.gps_live = None
        self.sondas: list = []
        self.eventos: deque[Evento] = deque(maxlen=4000)
        self.conectado = False
        self.ocupado = False
        self.motivo = ""
        self.hist: list[tuple[float, float]] = []   # (instante, tensão) só de leituras reais
        self._ult_lido_atys = 0.0
        self._ult_lido = 0.0
        self._icones: list = []
        self.b_conectado: list[QPushButton] = []    # só funcionam com o aparelho conectado
        self.paineis_portas: list = []
        self.setWindowTitle("Bancada J16" + (" — DEMONSTRAÇÃO" if demo else ""))
        self.setMinimumSize(900, 580)
        self._montar()
        self._ligar()
        self._tamanho_inicial()
        self.aplicar_tema(self.tema)
        self.atualizar_tudo()

    def _tamanho_inicial(self) -> None:
        tela = self.screen().availableGeometry() if self.screen() else None
        if tela:
            self.resize(min(1240, int(tela.width() * 0.92)), min(800, int(tela.height() * 0.92)))
        else:
            self.resize(1200, 760)

    # ------------------------------------------------------------------ montagem
    def ic(self, setter, nome: str, chave: str = "tx") -> None:
        self._icones.append((setter, nome, chave))
        setter(T.icone(nome, T.cor(self.tema, chave)))

    def exige_conexao(self, *botoes: QPushButton) -> None:
        for b in botoes:
            b.setEnabled(self.conectado and not self.ocupado)
            self.b_conectado.append(b)

    def _montar(self) -> None:
        from .pag_analise import PaginaAnalise
        from .pag_analise_atys import PaginaAnaliseAtys
        from .pag_testes_atys import PaginaTestesAtys
        from .pag_avancado import PaginaAvancado
        from .pag_config import PaginaConfig
        from .pag_lote import PaginaLote
        from .pag_testes import PaginaTestes
        from .pag_config_atys import PaginaConfigAtys
        from .pag_visao import PaginaVisao
        raiz = QWidget(objectName="raiz")
        self.setCentralWidget(raiz)
        col = QVBoxLayout(raiz); col.setContentsMargins(0, 0, 0, 0); col.setSpacing(0)

        # menu
        mb = self.menuBar()
        m = mb.addMenu("&Arquivo")
        self.a_conectar = m.addAction("Procurar e conectar")
        self.a_desconectar = m.addAction("Desconectar")
        m.addSeparator(); self.a_exportar = m.addAction("Exportar log…"); m.addSeparator(); m.addAction("Sair", self.close)
        m = mb.addMenu("&Dispositivo")
        self.a_ler = m.addAction("Ler tudo")
        m = mb.addMenu("E&xibir")
        self.a_ocultar = m.addAction("Ocultar IMEI e servidor"); self.a_ocultar.setCheckable(True)
        self.a_tema = m.addAction("Alternar tema claro/escuro")
        self.a_console = m.addAction("Mostrar console"); self.a_console.setCheckable(True)
        m = mb.addMenu("A&juda")
        m.addAction("Sobre", self._sobre)

        # barra de ferramentas
        self.barra = QToolBar(); self.barra.setMovable(False); self.addToolBar(self.barra)
        self.b_conectar = QToolButton(); self.b_ler = QToolButton(); self.b_ocultar = QToolButton(); self.b_ocultar.setCheckable(True)
        self.b_tema = QToolButton(); self.b_console = QToolButton(); self.b_console.setCheckable(True); self.b_console.setText(" Console")
        self.b_ler.setText(" Ler tudo"); self.b_conectar.setText(" Conectar")
        self.b_conectar.setProperty("primario", True)
        for b in (self.b_conectar, self.b_ler): b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon); self.barra.addWidget(b)
        self.barra.addSeparator()
        for b in (self.b_ocultar, self.b_tema, self.b_console): b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon); self.barra.addWidget(b)
        esp = QWidget(); esp.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred); self.barra.addWidget(esp)
        self.chip_seguro = rotulo("MODO SEGURO: só leitura", pill="ok"); self.barra.addWidget(self.chip_seguro)
        self.ic(lambda i: self.b_conectar.setIcon(i), "plug", "prx"); self.ic(lambda i: self.b_ler.setIcon(i), "refresh", "pr")
        self.ic(lambda i: self.b_console.setIcon(i), "term", "tx")
        self.b_ler.setEnabled(False)

        # aviso temporário
        self.banner = QFrame(objectName="cartao"); bl = QHBoxLayout(self.banner)
        self.banner_ico = icone_label("warn", "wn", 18); self.banner_txt = W.texto_puro(QLabel()); self.banner_txt.setWordWrap(True)
        fechar = QPushButton("OK"); fechar.clicked.connect(self.banner.hide)
        bl.addWidget(self.banner_ico); bl.addWidget(self.banner_txt, 1); bl.addWidget(fechar); self.banner.hide()
        self._banner_timer = QTimer(self); self._banner_timer.setSingleShot(True); self._banner_timer.timeout.connect(self.banner.hide)
        self._usb_vistos: set | None = None          # (vid, pid) já vistos; None = ainda não olhei
        self._t_usb = QTimer(self); self._t_usb.setInterval(2500); self._t_usb.timeout.connect(self._vigiar_usb)
        if not self.demo: self._t_usb.start()
        col.addWidget(self.banner)

        # faixa de indicadores: cada um é um resumo de uma linha e leva à análise
        faixa = QFrame(objectName="faixa"); fl = QHBoxLayout(faixa); fl.setContentsMargins(0, 0, 0, 0); fl.setSpacing(0)
        self.kpis: dict[str, W.KpiLink] = {}
        for k, i, t, dest in KPIS:
            kp = W.KpiLink(i, t); kp.clicado.connect(lambda d=dest: self.ir("analise", d)); self.kpis[k] = kp; fl.addWidget(kp)
        self.lido_em = rotulo("", mu=True); fl.addWidget(self.lido_em); fl.addSpacing(12)
        col.addWidget(faixa)

        # abas (em cima) e console (embaixo, a pedido)
        self.divisor = QSplitter(Qt.Orientation.Vertical); self.divisor.setChildrenCollapsible(False)
        self.abas = QTabWidget()
        self.paginas = {"visao": PaginaVisao(self), "analise": PaginaAnalise(self), "config": PaginaConfig(self), "config_atys": PaginaConfigAtys(self),
                        "testes": PaginaTestes(self), "analise_atys": PaginaAnaliseAtys(self), "testes_atys": PaginaTestesAtys(self), "lote": PaginaLote(self), "avancado": PaginaAvancado(self)}
        for chave, ico, texto in NAV:
            self.abas.addTab(self.paginas[chave], texto)
            self.ic(lambda i, n=self.abas.count() - 1: self.abas.setTabIcon(n, i), ico, "mu")
        self.abas.setTabVisible(self.abas.indexOf(self.paginas["config_atys"]), False)      # só aparece quando o aparelho fala ATYS
        self.divisor.addWidget(self.abas)
        self.painel_console = self.paginas["avancado"].painel_console; self.painel_console.hide()
        self.divisor.addWidget(self.painel_console)
        self.divisor.setStretchFactor(0, 1)
        col.addWidget(self.divisor, 1)

        sb = self.statusBar()
        self.s_conexao = W.texto_puro(QLabel("○ Desconectado")); self.s_msg = W.texto_puro(QLabel("")); self.s_prog = QProgressBar()
        self.s_prog.setMaximumWidth(140); self.s_prog.setTextVisible(False); self.s_prog.hide()
        self.s_dir = W.texto_puro(QLabel("Somente leitura"))
        sb.addWidget(self.s_conexao); sb.addWidget(self.s_msg, 1); sb.addPermanentWidget(self.s_prog); sb.addPermanentWidget(self.s_dir)

    def ir(self, chave: str, secao: str | None = None) -> None:
        if self.modo == "atys" and chave in ("analise", "testes"): chave += "_atys"
        if chave in self._abas_bloqueadas(): chave, secao = "visao", None
        self.abas.setCurrentWidget(self.paginas[chave])
        if secao and hasattr(self.paginas[chave], "abrir"): self.paginas[chave].abrir(secao)

    def mostrar_console(self, on: bool) -> None:
        self.painel_console.setVisible(on)
        if on: self.divisor.setSizes([max(300, self.height() - 330), 170])
        for w in (self.b_console, self.a_console):
            w.blockSignals(True); w.setChecked(on); w.blockSignals(False)

    def _sobre(self) -> None:
        QMessageBox.about(self, "Sobre", "Bancada J16 — configurador e bancada de testes de rastreadores J16.\nCódigo aberto (MIT). Linux, macOS e Windows.\n\n"
                                         "Segurança: leituras livres; qualquer gravação mostra o comando exato e salva backup antes.")

    # ------------------------------------------------------------------ ligações
    def _ligar(self) -> None:
        t = self.trab
        t.evento.connect(self._ao_evento); t.estado.connect(self._ao_estado); t.conexao.connect(self._ao_conexao)
        t.varredura.connect(self._ao_varredura); t.aviso.connect(lambda m: self.mostrar_banner(m, "inf"))
        t.progresso.connect(self._ao_progresso); t.gps.connect(self._ao_gps); t.ocupado.connect(self._ao_ocupado)
        t.resposta.connect(self._ao_resposta); t.campos_lidos.connect(self._ao_campos_lidos)
        t.linha.connect(self._ao_linha); t.modo.connect(self._ao_modo); t.atys.connect(self._ao_atys); t.gravacao.connect(self._ao_gravacao)
        t.teste.connect(lambda k, ok, x: self.paginas['testes'].resultado(k, ok, x))
        self.b_conectar.clicked.connect(self._acao_principal); self.a_conectar.triggered.connect(lambda: self.conectar_auto())
        self.a_desconectar.triggered.connect(lambda: self.trab.pedir("desconectar"))
        self.b_ler.clicked.connect(lambda: self.trab.pedir("ler")); self.a_ler.triggered.connect(lambda: self.trab.pedir("ler"))
        self.b_ocultar.toggled.connect(self.definir_ocultar); self.a_ocultar.toggled.connect(self.definir_ocultar)
        troca = lambda: self.aplicar_tema("dark" if self.tema == "light" else "light")
        self.b_tema.clicked.connect(troca); self.a_tema.triggered.connect(troca)
        self.b_console.toggled.connect(self.mostrar_console); self.a_console.toggled.connect(self.mostrar_console)
        self.a_exportar.triggered.connect(self.paginas["avancado"].exportar)

    def _vigiar_usb(self) -> None:
        """Avisa quando um aparelho conhecido é plugado. Só LISTA as portas (não abre nenhuma) e não conecta sozinho."""
        try: achadas = [p for p in ports.listar() if p.vid in ports.FABRICANTES]
        except Exception: return
        self._registrar_usb(achadas)
        if self.conectado or self.ocupado:
            self._usb_vistos = None; return
        agora = {(p.vid, p.pid) for p in achadas}
        antes, self._usb_vistos = self._usb_vistos, agora
        novos = agora - antes if antes is not None else set()
        if novos:
            nome = next(f"{p.fabricante} {p.vid}:{p.pid}" for p in achadas if (p.vid, p.pid) in novos)
            self.mostrar_banner(f"Aparelho USB detectado ({nome}). Se acabou de ligar, espere uns 30 s e clique em Conectar: o app testa as portas sozinho.", "inf")

    def _registrar_usb(self, achadas) -> None:
        """Anota no registro quando uma porta de aparelho conhecido aparece ou some (mesmo conectado): mostra reinício e USB instável. Não abre porta."""
        agora = {f"{p.vid}:{p.pid} if{p.interface} {p.dispositivo}" for p in achadas}
        antes = getattr(self, "_usb_log", None); self._usb_log = agora
        if antes is None:
            for x in sorted(agora): self.trab.registro.escrever("usb", "presente " + x)
            return
        for x in sorted(agora - antes): self.trab.registro.escrever("usb", "apareceu " + x)
        for x in sorted(antes - agora): self.trab.registro.escrever("usb", "sumiu " + x)

    def conectar_auto(self) -> None:
        self.trab.pedir("varrer")

    def _acao_principal(self) -> None:
        if self.conectado: self.trab.pedir("desconectar")
        else: self.conectar_auto()

    # ------------------------------------------------------------------ tema e privacidade
    def aplicar_tema(self, nome: str) -> None:
        self.tema = nome; W.ATUAL["tema"] = nome; self.cfg.setValue("tema", nome)
        app = QApplication.instance(); app.setStyle('Fusion'); app.setPalette(T.paleta_qt(nome)); app.setStyleSheet(T.qss(nome))
        for setter, n, chave in self._icones: setter(T.icone(n, T.cor(nome, chave)))
        for lab in self.findChildren(QLabel):
            if lab.property("_ic"): W.recolorir(lab)
        self.b_tema.setText(" Tema claro" if nome == "dark" else " Tema escuro")
        self.b_tema.setIcon(T.icone("sun" if nome == "dark" else "moon", T.cor(nome, "tx")))
        for k in self.kpis.values():
            if k.property("_ic"): pass
        self._sync_ocultar()
        for p in self.paginas.values():
            if hasattr(p, "ao_tema"): p.ao_tema()
        self.s_conexao.setStyleSheet(f"font-weight:600;color:{T.cor(nome, 'ok' if self.conectado else 'mu')}")

    def _sync_ocultar(self) -> None:
        for w in (self.b_ocultar, self.a_ocultar):
            w.blockSignals(True); w.setChecked(self.ocultar); w.blockSignals(False)
        self.b_ocultar.setText(" Mostrar IMEI" if self.ocultar else " Ocultar IMEI")
        self.b_ocultar.setIcon(T.icone("eyeoff" if self.ocultar else "eye", T.cor(self.tema, "tx")))

    def definir_ocultar(self, on: bool) -> None:
        self.ocultar = bool(on); self.cfg.setValue("ocultar", str(self.ocultar).lower())
        self._sync_ocultar(); self.atualizar_tudo(); self.paginas["avancado"].redesenhar_log()

    def m_imei(self, v: str | None) -> str:
        if not v: return NI
        return f"{v[:2]}{'•' * (len(v) - 5)}{v[-3:]}" if self.ocultar and len(v) > 6 else v

    def m_host(self, v: str | None) -> str:
        return NI if not v else ("•••.•••.•••.•••" if self.ocultar else v)

    def mascara(self, txt: str) -> str:
        if not self.ocultar: return txt
        txt = re.sub(r"\b\d{15}\b", lambda m: self.m_imei(m.group(0)), txt)
        if self.estado and self.estado.servidor: txt = txt.replace(self.estado.servidor.host, "•••.•••.•••.•••")
        return txt

    # ------------------------------------------------------------------ sinais do trabalhador
    def _ao_evento(self, ev: Evento) -> None:
        if ev.tipo == "sistema" and "desconectada" in ev.texto: self.trab.pedir("checar")
        self.eventos.append(ev); self.paginas["avancado"].anexar(ev)

    def _ao_estado(self, est: Estado) -> None:
        self.estado = est; self.s_prog.hide(); self.s_msg.setText("")
        if est.lido_em != self._ult_lido:
            self._ult_lido = est.lido_em
            v = est.status.bateria_v if est.status else None
            if v: self.hist.append((est.lido_em, v))
            if self.modo in ("j16", "atys"): self.paginas["lote"].registrar(est)
        self.atualizar_tudo()

    def _ao_modo(self, modo: str) -> None:
        """O perfil é escolhido pelo que o aparelho respondeu: no modo 'modem AT' as abas de configuração do J16 não se aplicam."""
        self.modo = modo
        bloq = self._abas_bloqueadas()
        self.abas.setTabVisible(self.abas.indexOf(self.paginas["config_atys"]), modo == "atys")
        for chave in ("analise_atys", "testes_atys"): self.abas.setTabVisible(self.abas.indexOf(self.paginas[chave]), modo == "atys")
        for chave in ("analise", "config", "testes"): self.abas.setTabVisible(self.abas.indexOf(self.paginas[chave]), modo != "atys")
        for chave in ("analise", "config", "lote", "testes"):
            i = self.abas.indexOf(self.paginas[chave]); livre = chave not in bloq
            self.abas.setTabEnabled(i, livre)
            self.abas.setTabToolTip(i, "" if livre else "Este aparelho não fala o protocolo J16 de texto: aba indisponível.")
        if self.abas.currentWidget() in [self.paginas[c] for c in bloq] or not self.abas.isTabVisible(self.abas.currentIndex()): self.abas.setCurrentWidget(self.paginas["visao"])

    def _abas_bloqueadas(self) -> set:
        """j16: nada bloqueado. atys (J16 SimCom, só leitura): o Lote só lê e as demais abas dependem do protocolo de texto."""
        if self.modo == "j16": return {"config_atys", "analise_atys", "testes_atys"}
        if self.modo == "atys": return {"analise", "config", "testes"}
        return {"analise", "config", "testes", "analise_atys", "testes_atys"} | ({"lote", "config_atys"} if self.modo != "atys" else set())

    def _ao_gravacao(self, ok: bool, texto: str) -> None:
        self.s_prog.hide(); self.mostrar_banner(texto, "inf" if ok else "wn")

    def _ao_atys(self, leitura) -> None:
        self.atys = leitura; self.s_prog.hide(); self.s_msg.setText("")
        m = leitura.monitor
        if m is not None and m.bateria_v and leitura.lido_em != self._ult_lido_atys:
            self._ult_lido_atys = leitura.lido_em; self.hist.append((leitura.lido_em, m.bateria_v))
        self.atualizar_tudo()

    def _ao_linha(self, linha) -> None:
        self.linha = linha; self.s_prog.hide(); self.s_msg.setText("")
        self.atualizar_tudo()

    def _ao_campos_lidos(self, ids: list) -> None:
        for p in self.paginas.values():
            if hasattr(p, "ao_campos_lidos"): p.ao_campos_lidos(ids)

    def _ao_gps(self, gps) -> None:
        self.gps_live = gps; self.paginas["analise"].atualizar()

    def _ao_ocupado(self, on: bool) -> None:
        self.ocupado = on
        for b in self.b_conectado: b.setEnabled(self.conectado and not on)
        self.b_ler.setEnabled(self.conectado and not on)
        if 'testes' in self.paginas: self.paginas['testes']._sync_rele()

    def _ao_progresso(self, cid: str, n: int, total: int) -> None:
        self.s_prog.show(); self.s_prog.setRange(0, max(total, 1)); self.s_prog.setValue(n); self.s_msg.setText("lendo o aparelho…")

    def _ao_resposta(self, cmd: str, linhas: list) -> None:
        txt = " ".join(linhas) if linhas else "sem resposta"
        self.s_msg.setText(f"{self.mascara(cmd)}  →  {self.mascara(txt)}")
        if safety.classificar(cmd).exige_confirmacao: self.mostrar_banner(f"Enviado. O aparelho respondeu: {self.mascara(txt)}", "inf")

    def _ao_varredura(self, sondas: list) -> None:
        self.sondas = sondas
        for p in self.paineis_portas: p.mostrar_sondas(sondas)

    def _ao_conexao(self, estado: str, detalhe: str) -> None:
        self.trab.registro.escrever("estado", f"{estado} {detalhe}".strip())
        self.conectado = estado == "conectado"; self.fase = estado
        if estado == "conectado" and "lote" in self.paginas: self.paginas["lote"].ao_conectou()
        if estado in ("desconectado", "erro") and "lote" in self.paginas: self.paginas["lote"].ao_desconectou()
        rot = {"desconectado": ("○ Desconectado", "mu"), "procurando": ("◌ Procurando aparelho…", "wn"), "conectando": ("◌ Conectando…", "wn"),
               "conectado": ("● Conectado", "ok"), "reiniciando": ("◌ Reiniciando…", "wn"), "reconectando": ("◌ Reconectando…", "wn"), "erro": ("● Erro de conexão", "bad")}[estado]
        self.s_conexao.setText(rot[0]); self.s_conexao.setStyleSheet(f"color:{T.cor(self.tema, rot[1])};font-weight:600")
        if estado == "conectado":
            self.banner.hide(); self.motivo = ""; self.s_msg.setText(f"{detalhe} · 115200 8N1")
        elif estado == "erro": self._erro_conexao(detalhe)
        elif estado == "reconectando": self.mostrar_banner(f"A conexão caiu. Tentando reconectar sozinho por até 90 s ({self.mascara(detalhe)}).", "wn")
        elif estado == "reiniciando": self.mostrar_banner("O aparelho está reiniciando (cerca de 30 s). O app reconecta sozinho e confere o IMEI.", "inf")
        elif estado == "desconectado" and detalhe: self.motivo = detalhe; self.mostrar_banner(detalhe, "wn")
        for b in self.b_conectado: b.setEnabled(self.conectado and not self.ocupado)
        self.b_ler.setEnabled(self.conectado and not self.ocupado)
        self.b_conectar.setText(" Desconectar" if self.conectado else " Conectar")
        if not self.conectado and estado in ("desconectado", "erro"):
            self.estado = None; self.linha = None; self.atys = None; self._ao_modo("j16"); self.paginas["analise"].parar_monitor(); self.paginas["analise_atys"].parar_monitor()
        self.atualizar_tudo()

    def _erro_conexao(self, tipo: str) -> None:
        if tipo == "permissao":
            msg = ("Sem permissão para abrir a porta serial. No Linux seu usuário precisa estar no grupo dialout: sudo usermod -aG dialout $USER — "
                   "depois SAIA e ENTRE de novo na sessão e abra o app outra vez." if sys.platform.startswith("linux")
                   else "Sem permissão para abrir a porta serial. Feche outros programas que usem o aparelho e confira o driver USB do fabricante.")
        elif tipo == "ocupada":
            msg = ("A porta está em uso por outro programa (pode ser outra janela deste app, ou o ModemManager). Feche a outra janela primeiro. "
                   "Se for o ModemManager: sudo cp tools/udev/99-rastreador-j16.rules /etc/udev/rules.d/ && sudo udevadm control --reload && sudo udevadm trigger"
                   if sys.platform.startswith("linux") else "A porta está em uso por outro programa. Feche-o e tente de novo.")
        else:
            msg = f"Não foi possível abrir a porta: {tipo}"
        self.motivo = msg; self.mostrar_banner(msg, "bad")

    def mostrar_banner(self, msg: str, tom: str = "wn") -> None:
        W.mudar_icone(self.banner_ico, {"bad": "bad", "inf": "info"}.get(tom, "warn"), tom)
        self.banner_txt.setText(msg); self.banner.show()
        if tom == "inf": self._banner_timer.start(9000)
        else: self._banner_timer.stop()

    # ------------------------------------------------------------------ estado derivado
    def atualizar_tudo(self) -> None:
        e = self.estado
        L = self.linha
        self.setWindowTitle(("J16 " + self.m_imei(e.imei) + " — " if e and e.imei else f"{L.modelo} — " if L and L.modelo else "") + "Bancada J16" + (" — DEMONSTRAÇÃO" if self.demo else ""))
        self._atualizar_kpis()
        for p in self.paginas.values(): p.atualizar()

    def _atualizar_kpis(self) -> None:
        e = self.estado; K = self.kpis
        L = self.linha
        if self.modo == "atys" and self.atys:
            self._kpis_atys(self.atys); return
        if self.modo == "modem_at" and L:
            if L.pin == "READY": K["chip"].definir("Chip pronto", "ok", L.iccid or "")
            elif L.pin: K["chip"].definir(L.pin, "bad", "o chip não está liberado")
            else: K["chip"].definir(NI, "mu")
            reg = L.registrado
            if reg is None: K["rede"].definir(NI, "mu")
            else:
                K["rede"].definir(((L.operadora + " · " if L.operadora else "") + (L.qualidade or "registrada")) if reg else "Sem registro",
                                  "ok" if reg and L.ip else "wn", " · ".join(x for x in (L.tecnologia, f"banda {L.banda}" if L.banda else None, "com IP" if L.ip else "sem IP") if x))
            for k in ("bateria", "gps", "acc", "defesa", "proto"): K[k].definir("n/d", "mu", "O modem não informa isto (nenhuma porta respondeu ao protocolo J16).")
            self.lido_em.setText("lido " + time.strftime("%H:%M:%S", time.localtime(L.lido_em))); self.s_dir.setText("Somente leitura · modem AT"); return
        if not e:
            for k in K.values(): k.definir(NI, "mu")
            self.lido_em.setText(""); self.s_dir.setText("Somente leitura"); return
        if e.sem_chip: K["chip"].definir("Sem chip", "bad", "ICCID:-1: o aparelho não leu nenhum SIM")
        elif e.chip_lido: K["chip"].definir("Chip lido", "ok", e.iccid or "")
        else: K["chip"].definir(NI, "mu")
        nw = e.status.sinal_rede if e.status else None; gp = e.status.gprs if e.status else None
        if nw and "no sim" in nw.lower(): K["rede"].definir("Sem chip", "bad", "NW: No Sim")
        elif nw or gp:
            texto = ("Sinal " + nw if nw else "") + (" · " if nw and gp else "") + (("dados " + ("conectados" if "up" in gp.lower() else "desconectados")) if gp else "")
            K["rede"].definir(texto, "ok" if gp and "up" in gp.lower() else "wn", f"GPRS: {gp}" if gp else "")
        else: K["rede"].definir(NI, "mu")
        car = e.status.carregando if e.status else None; v = e.status.bateria_v if e.status else None
        if e.status and e.status.so_bateria: K["bateria"].definir(f"Só bateria · {v:.2f} V".replace(".", ",") if v else "Só bateria", "wn", "sem alimentação externa")
        elif car:
            ve = e.status.tensao_externa_v if e.status else None
            K["bateria"].definir("Carregando" + (f" · {(v or ve):.1f} V".replace(".", ",") if (v or ve) else ""), "ok", "tensão informada pelo STATUS" if ve else "")
        else: K["bateria"].definir("Não carregando" if car is False else NI, "wn" if car is False else "mu")
        if e.gps: K["gps"].definir(("Fix" if e.gps.fixado else "Sem fix") + (f" · {e.gps.usados} sat" if e.gps.usados is not None else ""), "ok" if e.gps.fixado else "wn")
        else: K["gps"].definir(NI, "mu")
        acc = e.status.acc if e.status else None; K["acc"].definir("Ligada" if acc == "ON" else "Desligada" if acc == "OFF" else NI, "ok" if acc == "ON" else "mu")
        d = e.status.defesa if e.status else None; K["defesa"].definir("Ativa" if d == "ON" else "Desligada" if d == "OFF" else NI, "wn" if d == "ON" else "mu")
        K["proto"].definir({0: "GT06", 1: "v1.8", 2: "v3"}.get(e.protocolo, NI) if e.protocolo is not None else "n/d" if "protocolo" in e.nao_suportados else NI, "ok" if e.protocolo is not None else "mu",
                           f"GT06SEL={e.protocolo}" if e.protocolo is not None else "")
        hora = time.strftime("%H:%M:%S", time.localtime(e.lido_em))
        self.lido_em.setText("lido " + hora); self.s_dir.setText("Somente leitura · última leitura " + hora)

    def _kpis_atys(self, A) -> None:
        K = self.kpis; m = A.monitor
        if m is None:
            for k in K.values(): k.definir(NI, "mu", "O monitor do aparelho não respondeu.")
        else:
            K["chip"].definir("Chip presente" if m.sim else "Sem chip", "ok" if m.sim else "bad", f"rede {m.mcc_mnc}" if m.mcc_mnc and m.mcc_mnc != "0-00" else "")
            if not m.registrado: K["rede"].definir("Sem registro", "bad", m.estado)
            else:
                q = "ótimo" if (m.csq or 0) >= 20 else "bom" if (m.csq or 0) >= 15 else "fraco" if (m.csq or 0) >= 10 else "muito fraco"
                K["rede"].definir(q.capitalize() if m.csq is not None else "Registrada", "ok", (f"Registrada · CSQ {m.csq} de 31 · " if m.csq is not None else "Registrada · ") + m.estado)
            bat = f"bateria interna {m.bateria_v:.2f} V".replace(".", ",") if m.bateria_v else "tensão da bateria não informada"
            K["bateria"].definir("Externa ligada" if m.energia_externa else (f"Só bateria · {m.bateria_v:.2f} V".replace(".", ",") if m.bateria_v else "Só bateria"),
                                 "ok" if m.energia_externa else "wn", ("Alimentação externa presente · " if m.energia_externa else "Sem alimentação externa · ") + bat)
            K["acc"].definir("Ligada" if m.acc else "Desligada", "ok" if m.acc else "mu")
            K["defesa"].definir("Ativa" if m.defesa else "Desligada", "wn" if m.defesa else "mu")
            K["gps"].definir("n/d", "mu", "O monitor de GPS (0x0101) ainda não foi testado neste aparelho.")
        K["proto"].definir("ATYS", "ok", "protocolo binário, somente leitura")
        self.lido_em.setText("lido " + time.strftime("%H:%M:%S", time.localtime(A.lido_em))); self.s_dir.setText("Protocolo ATYS · gravação só com confirmação")

    def diagnosticos(self) -> list[tuple]:
        """[(tom, título, detalhe, texto do botão | None, destino | None)] — usado na Visão geral."""
        e = self.estado
        if not e: return []
        out: list[tuple] = []
        if e.sem_chip: out.append(("bad", "Sem chip lido", "Insira um SIM com plano de dados e atualize. Sem chip o aparelho não se registra na rede.", "Ver a linha", ("analise", "linha")))
        elif e.status and e.status.gprs and "down" in e.status.gprs.lower(): out.append(("wn", "Chip lido, mas sem dados", "O chip foi lido, porém a conexão de dados está caída. Confira o APN e a cobertura.", "Ver APN", ("config", None)))
        if e.apn and not e.apn.configurado: out.append(("wn", "APN não gravado", "Grave o APN da operadora na página Configurar.", "Configurar", ("config", None)))
        if e.status and e.status.so_bateria: out.append(("wn", "Funcionando só na bateria", "Sem alimentação externa. Se a tensão cair o aparelho reinicia.", "Ver energia", ("analise", "energia")))
        if e.gps and not e.gps.fixado: out.append(("wn", f"GPS sem fix ({e.gps.usados if e.gps.usados is not None else '?'} satélites usados)", "Precisa de pelo menos 4 com bom sinal. Leve o aparelho para perto de uma janela ou céu aberto.", "Ver satélites", ("analise", "gps")))
        for k, why in e.falhas.items():
            if k in ORDEM and k not in OPCIONAIS and k not in e.nao_suportados: out.append(("wn", f"Não consegui ler: {k}", why, None, None))
        return out

    def confirmar_e_gravar(self, comandos: list[str], titulo: str, desc: str = "", resumo: list[str] | None = None, conferir: list[str] | None = None) -> bool:
        dlg = ConfirmarDialog(self, titulo, comandos, desc, self.mascara, resumo)
        if dlg.exec() != ConfirmarDialog.DialogCode.Accepted: return False
        reinicia = any(safety.classificar(c).nivel == safety.REINICIA or re.search(r"RESET|FACTORY", c, re.I) for c in comandos)
        self.trab.pedir("gravar", comandos, bool(reinicia), conferir or [])
        return True

    def closeEvent(self, ev) -> None:
        self.trab.parar(); super().closeEvent(ev)
