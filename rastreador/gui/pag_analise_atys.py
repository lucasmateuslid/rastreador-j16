"""Análise do J16 SimCom (protocolo ATYS): equipamento, energia, linha e chip, lidos do monitor do aparelho. Só leitura."""
from __future__ import annotations

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QFrame, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .widgets import NI, FluxoEnergia, GradeResponsiva, Grafico, Secao, rotulo


def _qualidade(csq: int | None) -> str:
    if csq is None: return ""
    return "ótimo" if csq >= 20 else "bom" if csq >= 15 else "fraco" if csq >= 10 else "muito fraco"


def _tempo(seg: int) -> str:
    return f"{seg // 3600} h {seg % 3600 // 60} min"


class PaginaAnaliseAtys(QScrollArea):
    def __init__(self, jan) -> None:
        super().__init__()
        self.jan = jan
        self.setWidgetResizable(True); self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        w = QWidget(objectName="raiz"); self.setWidget(w)
        v = QVBoxLayout(w); v.setContentsMargins(12, 12, 12, 12); v.setSpacing(14)

        barra = QHBoxLayout(); barra.setSpacing(10)
        self.b_atualizar = QPushButton("Atualizar agora"); self.b_atualizar.setToolTip("Lê só o monitor do aparelho (rápido)")
        self.b_atualizar.clicked.connect(lambda: jan.trab.pedir("monitor_atys"))
        self.b_tudo = QPushButton("Ler tudo"); self.b_tudo.clicked.connect(lambda: jan.trab.pedir("ler"))
        self.chk = QCheckBox("Monitorar a cada"); self.chk.setToolTip("Atualiza o monitor sozinho enquanto estiver marcado. Não escreve no log.")
        self.combo = QComboBox(); self.combo.addItems(["5 s", "10 s", "30 s", "60 s"]); self.combo.setCurrentIndex(1)
        for x in (self.b_atualizar, self.b_tudo, self.chk, self.combo): barra.addWidget(x)
        barra.addStretch(1); v.addLayout(barra)
        jan.exige_conexao(self.b_atualizar, self.b_tudo, self.chk, self.combo)
        self.timer = QTimer(self); self.timer.timeout.connect(self._tic)
        self.chk.toggled.connect(self._monitor); self.combo.currentIndexChanged.connect(lambda _i: self._monitor(self.chk.isChecked()))

        self.grade = GradeResponsiva(480)
        self.s = {"equipamento": Secao("Equipamento", "cpu"), "energia": Secao("Energia e tensão", "battery"),
                  "linha": Secao("Chip e rede", "sim"), "gps": Secao("GPS e satélites", "gps")}
        for s in self.s.values(): self.grade.adicionar(s)
        v.addWidget(self.grade)
        self.fluxo = FluxoEnergia(); self.s["energia"].corpo.addWidget(self.fluxo)
        self.graf = Grafico("V", "Sem pontos de tensão ainda. Marque Monitorar para acompanhar."); self.s["energia"].corpo.addWidget(self.graf)
        v.addStretch(1)

    # ---- monitor
    def _monitor(self, on: bool) -> None:
        self.timer.stop()
        if on and self.jan.conectado:
            self.timer.start(int(self.combo.currentText().split()[0]) * 1000); self._tic()

    def _tic(self) -> None:
        if self.jan.conectado and not self.jan.ocupado: self.jan.trab.pedir("monitor_atys")

    def parar_monitor(self) -> None:
        self.timer.stop(); self.chk.blockSignals(True); self.chk.setChecked(False); self.chk.blockSignals(False)

    def abrir(self, chave: str) -> None:
        s = self.s.get(chave)
        if s: s.abrir(); QTimer.singleShot(50, lambda: self.ensureWidgetVisible(s))

    def ao_tema(self) -> None:
        for w in (self.fluxo, self.graf): w.update()

    # ---- conteúdo
    def atualizar(self) -> None:
        j, A, S = self.jan, self.jan.atys, self.s
        self.graf.definir([(t, v) for t, v in j.hist])
        m = A.monitor if A else None
        if not A or m is None:
            msg = "Conecte o aparelho e clique em Ler tudo." if not A else "O monitor do aparelho não respondeu. Tente Atualizar agora."
            for s in S.values(): s.definir("mu", "sem leitura", msg, [])
            self.fluxo.definir([("ALIMENTAÇÃO", "mu", "—", NI), ("RASTREADOR", "mu", "—", NI), ("BATERIA", "mu", "—", NI)], ["mu", "mu"], ["ida", "ida"], None)
            return
        virg = lambda x, n=2: f"{x:.{n}f}".replace(".", ",")
        # equipamento
        S["equipamento"].definir("ok" if A.versao else "mu", "J16 SimCom", f"{A.versao or NI} · protocolo ATYS", [
            ("IMEI", j.m_imei(A.imei), None), ("Firmware (SOFTVERSION)", A.versao or NI, None),
            ("Servidor", f"{j.m_host(A.servidor_ip)}:{A.servidor_porta}" if A.servidor_ip and A.servidor_porta is not None else NI, None),
            ("APN gravado", A.apn or NI, None),
            ("Intervalo de envio", (f"{A.frequencia_s} s ligada" if A.frequencia_s is not None else NI) + (f" · {A.frequencia_off_s} s desligada" if A.frequencia_off_s is not None else ""), None),
            ("Ignição (ACC)", "ligada" if m.acc else "desligada", None), ("Defesa", "ativa" if m.defesa else "desligada", None),
            ("Dormindo", "sim" if m.dormindo else "não", None), ("Vibração", "detectada" if m.vibracao else "não detectada", None),
            ("Estado interno", m.estado, None), ("Ligado há", _tempo(m.tempo_ligado_s), None), ("Odômetro", f"{virg(m.odometro_km, 1)} km", None)])
        # energia
        so_bat = not m.energia_externa
        S["energia"].definir("wn" if so_bat else "ok", "só bateria" if so_bat else "alimentado",
                             (f"Bateria {virg(m.bateria_v)} V" if m.bateria_v else "Tensão da bateria não informada") + (" · sem alimentação externa" if so_bat else ""), [
            ("Modo de alimentação", "Só bateria (sem alimentação externa)" if so_bat else "Alimentação externa ligada", None),
            ("Tensão da bateria", f"{virg(m.bateria_v)} V" if m.bateria_v else NI, None),
            ("Tensão da alimentação", f"{virg(m.tensao_v, 1)} V (leitura do byte 94, ainda não conferida com multímetro)" if m.tensao_v else NI, None)])
        fonte = ("ALIMENTAÇÃO", "wn", "ausente", "só bateria") if so_bat else ("ALIMENTAÇÃO", "ok", f"{virg(m.tensao_v, 1)} V" if m.tensao_v else "presente", "alimentação externa")
        centro = ("RASTREADOR", "ok", "ligado", "ignição ligada" if m.acc else "ignição desligada")
        bat = ("BATERIA", "wn" if so_bat else "ok", f"{virg(m.bateria_v)} V", "descarregando" if so_bat else "em uso") if m.bateria_v else ("BATERIA", "mu", "—", "não informada")
        self.fluxo.definir([fonte, centro, bat], ["mu" if so_bat else "ok", "wn" if so_bat else "ok"], ["ida", "volta" if so_bat else "ida"], m.bateria_v)
        # chip e rede
        q = m.csq
        dbm = f"{-113 + 2 * q} dBm" if q is not None else NI
        tom = "bad" if not m.sim or not m.registrado else "ok" if q is not None and q >= 10 else "wn"
        S["linha"].definir(tom, "sem chip" if not m.sim else "sem registro" if not m.registrado else "registrado",
                           ("Chip presente" if m.sim else "Sem chip") + (" · registrado na rede" if m.registrado else " · sem registro") + (f" · sinal {_qualidade(q)}" if q is not None and m.registrado else ""), [
            ("Chip", "presente" if m.sim else "não lido", None), ("Registro na rede", "registrado" if m.registrado else "sem registro", None),
            ("Sinal (CSQ)", f"{q} de 31 · cerca de {dbm}" if q is not None else NI, None),
            ("IMSI", ("•" * 15) if j.ocultar and m.imsi else m.imsi or NI, None),
            ("Operadora (MCC-MNC)", m.mcc_mnc if m.mcc_mnc and m.mcc_mnc != "0-00" else NI, None),
            ("Área / célula", f"{m.area_id} / {m.cell_id}" if m.area_id or m.cell_id else NI, None),
            ("Mensagens e conexões", f"SMS {m.contadores.get('sms_env', 0)} enviados, {m.contadores.get('sms_rec', 0)} recebidos · servidor {m.contadores.get('socket_env', 0)} enviados, {m.contadores.get('socket_rec', 0)} recebidos", None)])
        # gps: o quadro de GPS (0x0101) deste protocolo ainda não foi testado num aparelho real
        S["gps"].definir("mu", "n/d", "Este protocolo ainda não informa o GPS", [
            ("Posição e satélites", "o monitor de GPS (0x0101) ainda não foi testado neste aparelho", None)])
