"""Análise: equipamento, energia, linha e satélites. Cada área mostra uma frase; os detalhes técnicos ficam recolhidos."""
from __future__ import annotations

import time

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from .. import iccid as iccid_mod
from ..catalogo import POR_ID
from . import tema as T
from . import widgets as W
import re

from .widgets import NI, Ceu, FluxoEnergia, Grafico, GradeResponsiva, Secao, SnrBars, rotulo

PILL = {"confirmado": "ok", "confirmado neste aparelho": "ok", "inferido": "wn", "incerto": "inf"}


def selo(cid: str):
    return (POR_ID[cid].selo.split()[0], PILL.get(POR_ID[cid].selo, "mu"))


class PaginaAnalise(QScrollArea):
    def __init__(self, jan) -> None:
        super().__init__()
        self.jan = jan
        self.setWidgetResizable(True); self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        w = QWidget(objectName="raiz"); self.setWidget(w)
        v = QVBoxLayout(w); v.setContentsMargins(12, 12, 12, 12); v.setSpacing(14)

        barra = QHBoxLayout(); barra.setSpacing(10)
        self.b_atualizar = QPushButton("Atualizar agora"); self.b_atualizar.setToolTip("Lê só o STATUS (rápido)")
        self.b_atualizar.clicked.connect(lambda: jan.trab.pedir("ler_campos", ["status"]))
        self.b_tudo = QPushButton("Ler tudo"); self.b_tudo.clicked.connect(lambda: jan.trab.pedir("ler"))
        self.chk = QCheckBox("Monitorar a cada"); self.chk.setToolTip("Lê o STATUS sozinho enquanto estiver marcado. Não escreve no log.")
        self.combo = QComboBox(); self.combo.addItems(["5 s", "10 s", "30 s", "60 s"]); self.combo.setCurrentIndex(1)
        for x in (self.b_atualizar, self.b_tudo, self.chk, self.combo): barra.addWidget(x)
        barra.addStretch(1); v.addLayout(barra)
        jan.exige_conexao(self.b_atualizar, self.b_tudo, self.chk, self.combo)
        self.timer = QTimer(self); self.timer.timeout.connect(self._tic)
        self.chk.toggled.connect(self._monitor); self.combo.currentIndexChanged.connect(lambda _i: self._monitor(self.chk.isChecked()))

        self.grade = GradeResponsiva(480)
        self.s = {"equipamento": Secao("Equipamento", "cpu"), "energia": Secao("Energia e tensão", "battery"),
                  "linha": Secao("Linha, chip e servidor", "sim"), "gps": Secao("GPS e satélites", "gps")}
        for s in self.s.values(): self.grade.adicionar(s)
        v.addWidget(self.grade)
        # energia: gráfico de tensão
        self.fluxo = FluxoEnergia(); self.s["energia"].corpo.addWidget(self.fluxo)
        self.graf = Grafico("V", "Sem pontos de tensão ainda. Marque Monitorar para acompanhar."); self.s["energia"].corpo.addWidget(self.graf)
        # gps: barras, céu e botão
        g = self.s["gps"]
        self.snr = SnrBars(); g.corpo.addWidget(self.snr)
        self.ceu = Ceu(); g.corpo.addWidget(self.ceu, 0, Qt.AlignmentFlag.AlignHCenter)
        self.gps_pos = rotulo("", mu=True); self.gps_pos.setWordWrap(True); g.corpo.addWidget(self.gps_pos)
        self.b_nmea = QPushButton("Ligar NMEA ao vivo…"); self.b_nmea.setProperty("perigo", True); self.b_nmea.clicked.connect(self._nmea)
        g.corpo.addWidget(self.b_nmea, 0, Qt.AlignmentFlag.AlignLeft); jan.exige_conexao(self.b_nmea)
        v.addStretch(1)

    # ---- monitor
    def _monitor(self, on: bool) -> None:
        self.timer.stop()
        if on and self.jan.conectado:
            self.timer.start(int(self.combo.currentText().split()[0]) * 1000); self._tic()

    def _tic(self) -> None:
        if self.jan.conectado and not self.jan.ocupado: self.jan.trab.pedir("ler_campos", ["status"])

    def parar_monitor(self) -> None:
        self.timer.stop(); self.chk.blockSignals(True); self.chk.setChecked(False); self.chk.blockSignals(False)

    def abrir(self, chave: str) -> None:
        s = self.s.get(chave)
        if s: s.abrir(); QTimer.singleShot(50, lambda: self.ensureWidgetVisible(s))

    def _nmea(self) -> None:
        from .widgets import ConfirmarDialog
        d = ConfirmarDialog(self.jan, "Ligar NMEA ao vivo", ["AT^GT_CM=GPSTC#"], "O aparelho passa a enviar posição continuamente nesta porta e não existe comando para parar: só reiniciando.", self.jan.mascara)
        if d.exec() == ConfirmarDialog.DialogCode.Accepted: self.jan.trab.pedir("gpstc")

    def ao_tema(self) -> None:
        for w in (self.fluxo, self.graf, self.snr, self.ceu): w.update()

    # ---- conteúdo
    def atualizar(self) -> None:
        j, e, S = self.jan, self.jan.estado, self.s
        self.graf.definir([(t, v) for t, v in j.hist])
        live = j.gps_live
        if live and live.satelites:
            itens = [(f"PRN {q.prn}", q.snr) for q in live.satelites]; self.snr.definir(itens); self.ceu.definir(live.satelites); self.ceu.show()
        elif e and e.gps and e.gps.snr:
            self.snr.definir([(f"canal {i}", x) for i, x in enumerate(e.gps.snr, 1)]); self.ceu.hide()
        else:
            self.snr.definir([], "Sem leitura de sinal."); self.ceu.hide()
        if not e:
            for s in S.values(): s.definir("mu", "sem leitura", "Conecte o aparelho e atualize a leitura.", [])
            self.fluxo.definir([("ALIMENTAÇÃO", "mu", "—", NI), ("RASTREADOR", "mu", "—", NI), ("BATERIA", "mu", "—", NI)], ["mu", "mu"], ["ida", "ida"], None)
            self.gps_pos.setText(""); return
        st = e.status
        # equipamento
        proto = {0: "GT06", 1: "v1.8", 2: "v3"}.get(e.protocolo, NI) if e.protocolo is not None else "não suportado neste firmware" if "protocolo" in e.nao_suportados else NI
        port = j.sondas[0].porta if j.sondas else None
        S["equipamento"].definir("ok" if e.versao else "mu", ((getattr(e.firmware, "modelo", None) or "TrackerKing") if e.versao else NI), f"{e.versao or NI} · protocolo {proto}", [
            ("IMEI", j.m_imei(e.imei), selo("imei")), ("Firmware", e.versao or NI, selo("versao")),
            ("Modem (USB)", f"{port.fabricante} {port.vid}:{port.pid}" if port else NI, None),
            ("Protocolo da plataforma", f"{proto} (GT06SEL={e.protocolo})" if e.protocolo is not None else proto, selo("protocolo") if e.protocolo is not None else None),
            ("Ignição (ACC)", {"ON": "ligada", "OFF": "desligada"}.get(st.acc, NI) if st else NI, None),
            ("Defesa", {"ON": "ativa", "OFF": "desligada"}.get(st.defesa, NI) if st else NI, None),
            ("Intervalos de envio", f"{e.timer[0]} s ligada · {e.timer[1]} s desligada" if e.timer else NI, selo("timer"))])
        # energia
        vt = st.bateria_v if st else None
        modo = "Só bateria (sem alimentação externa)" if st and st.so_bateria else "Alimentação externa / carregando" if st and st.carregando else NI
        tom = "wn" if st and st.so_bateria else "ok" if st and st.carregando else "mu"
        S["energia"].definir(tom, "só bateria" if tom == "wn" else "alimentado" if tom == "ok" else NI,
                             (f"Bateria {vt:.2f} V".replace(".", ",") if vt else f"Alimentação {st.tensao_externa_v:.1f} V".replace(".", ",") if st and st.tensao_externa_v else "Tensão não informada") + (" · sem alimentação externa" if tom == "wn" else ""),
                             [x for x in [("Modo de alimentação", modo, None), ("Tensão da bateria", f"{vt:.2f} V".replace(".", ",") if vt else NI + " (só aparece quando o firmware informa)", None),
                              ("Tensão da alimentação", f"{st.tensao_externa_v:.1f} V".replace(".", ","), None) if st and st.tensao_externa_v else None,
                              ("Corrente / consumo", "não informado por este firmware (para medir mA use um medidor USB)", None)] if x])
        self._fluxo(e)
        # linha
        nw, gp = (st.sinal_rede if st else None), (st.gprs if st else None)
        online = bool(gp and "up" in gp.lower())
        chip = "sem chip" if e.sem_chip else "chip lido" if e.chip_lido else NI
        a = e.apn
        S["linha"].definir("bad" if e.sem_chip else "ok" if online else "wn" if e.chip_lido else "mu", "online" if online else "sem dados" if e.chip_lido else "sem chip" if e.sem_chip else NI,
                           f"{chip.capitalize()} · sinal {nw or NI} · dados {'conectados' if online else 'desconectados' if gp else NI}", [
            ("ICCID do chip", e.iccid if e.chip_lido else "sem chip (ICCID:-1)" if e.chip_lido is not None else NI, selo("iccid")),
            ("O que o ICCID revela", (iccid_mod.decodificar(e.iccid).resumo + "\nOperadora e plano: só consultando a operadora.") if e.chip_lido and e.iccid else "sem chip lido", None),
            ("Sinal da rede", nw or NI, None), ("Dados (GPRS)", gp or NI, None),
            ("APN gravado", f"{a.configurado or NI} · {a.cfg_usuario or '—'} / {'•••' if j.ocultar else a.cfg_senha or '—'} · {a.ip}" if a else NI, selo("apn")),
            ("Servidor", f"{j.m_host(e.servidor.host)}:{e.servidor.porta}" if e.servidor else NI, selo("servidor"))])
        # gps
        usados = e.gps.usados if e.gps and e.gps.usados is not None else None
        fix = e.gps.fixado if e.gps else None
        linhas = [("Posição", "fixada" if fix else "sem fix" if fix is not None else NI, None), ("Satélites usados", str(usados) if usados is not None else NI, None)]
        if live and live.satelites:
            linhas += [("Em vista (NMEA)", str(sum(live.em_vista.values())), None), ("Altitude", f"{live.altitude} m" if live.altitude is not None else NI, None),
                       ("HDOP", str(live.hdop) if live.hdop is not None else NI, None), ("Velocidade", f"{live.velocidade_kmh} km/h" if live.velocidade_kmh is not None else NI, None)]
        S["gps"].definir("ok" if fix else "wn" if fix is not None else "mu", "fixado" if fix else "sem fix" if fix is not None else NI,
                         ("GPS não informado no STATUS" if fix is None else ("Posição fixada" if fix else "Sem fix")) + (f" · {usados} satélites usados" if usados is not None else (" · este firmware não informa quantos satélites" if fix is not None else "")), linhas)
        if live and live.lat is not None: self.gps_pos.setText(f"Posição: {'oculta' if j.ocultar else f'{live.lat:.6f}, {live.lon:.6f}'}")
        elif live: self.gps_pos.setText("Posição: " + NI + " (NMEA ligado, ainda sem fix)")
        else: self.gps_pos.setText("Posição, PRN e o desenho do céu só aparecem depois de ligar o NMEA ao vivo. O STATUS informa só quantos satélites e o sinal de cada canal.")

    def _fluxo(self, e) -> None:
        """Alimentação → rastreador → bateria. Só o que o aparelho informou; a tensão do CXZT é interpretação (rotulada)."""
        st = e.status
        vt = st.bateria_v if st else None
        ve, origem = (st.tensao_externa_v, "informada pelo STATUS") if st and st.tensao_externa_v else (None, "")
        if ve is None and e.cxzt.get("Vol"):
            m = re.search(r"(\d+(?:\.\d+)?)\s*V", e.cxzt["Vol"])
            if m: ve, origem = float(m.group(1)), "CXZT (interpretação)"
        fmt = lambda v: f"{v:.1f} V".replace(".", ",")
        so_bat = bool(st and st.so_bateria); car = bool(st and st.carregando)
        if so_bat: fonte = ("ALIMENTAÇÃO", "wn", "ausente", "só bateria")
        elif ve is not None and ve > 1: fonte = ("ALIMENTAÇÃO", "ok", fmt(ve), origem)
        elif car: fonte = ("ALIMENTAÇÃO", "ok", "presente", ("carregando" + (f" · CXZT {fmt(ve)}" if ve is not None else "")))
        elif ve is not None: fonte = ("ALIMENTAÇÃO", "mu", fmt(ve), origem)
        else: fonte = ("ALIMENTAÇÃO", "mu", "—", NI)
        acc = st.acc if st else None
        centro = ("RASTREADOR", "ok" if st else "mu", "ligado" if st else "—", {"ON": "ignição ligada", "OFF": "ignição desligada"}.get(acc, "" if st else NI))
        if vt is not None:
            bat = ("BATERIA", "wn" if so_bat else "ok", f"{vt:.2f} V".replace(".", ","), "descarregando" if so_bat else "carregando" if car else "em uso")
        else: bat = ("BATERIA", "mu", "—", "este firmware não informa" if st else NI)
        self.fluxo.definir([fonte, centro, bat], ["ok" if fonte[1] == "ok" else "mu", "wn" if so_bat else "ok" if car else "mu"],
                           ["ida", "volta" if so_bat else "ida"], vt)
