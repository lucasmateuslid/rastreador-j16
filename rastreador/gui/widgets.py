"""Peças visuais reutilizáveis: indicador, cartão, céu, barras de sinal e janela de confirmação."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from .. import safety
from . import tema as T

ATUAL = {"tema": "light"}           # tema em uso (para recolorir ícones e desenhos)
NI = "não informado"


def repolish(w: QWidget) -> None:
    w.style().unpolish(w)
    w.style().polish(w)


def texto_puro(l: QLabel) -> QLabel:
    """Texto do aparelho ou de fonte externa nunca é interpretado como HTML (o QLabel adivinha 'rich text' sozinho)."""
    l.setTextFormat(Qt.TextFormat.PlainText)
    return l


def dica_segura(texto: str) -> str:
    """Tooltip do Qt também adivinha HTML: escapa o texto e marca como rich text de propósito, para nenhuma tag de fora valer."""
    import html
    return "<p style='white-space:pre'>" + html.escape(str(texto)) + "</p>"


def aviso(pai, titulo: str, texto: str) -> None:
    """Caixa de aviso em texto puro (QMessageBox.warning interpretaria HTML que viesse num valor digitado ou lido)."""
    from PySide6.QtWidgets import QMessageBox
    m = QMessageBox(QMessageBox.Icon.Warning, titulo, str(texto), QMessageBox.StandardButton.Ok, pai)
    m.setTextFormat(Qt.TextFormat.PlainText); m.exec()


def pergunta(pai, titulo: str, texto: str, padrao_sim: bool = False) -> bool:
    """Pergunta Sim/Cancelar em texto puro. O padrão é Cancelar, a menos que `padrao_sim`."""
    from PySide6.QtWidgets import QMessageBox
    B = QMessageBox.StandardButton
    m = QMessageBox(QMessageBox.Icon.Question, titulo, str(texto), B.Yes | B.Cancel, pai)
    m.setTextFormat(Qt.TextFormat.PlainText); m.setDefaultButton(B.Yes if padrao_sim else B.Cancel)
    return m.exec() == B.Yes


def rotulo(texto: str = "", **props) -> QLabel:
    l = texto_puro(QLabel(texto))
    for k, v in props.items():
        l.setProperty(k, v)
    return l


def set_tom(l: QLabel, tom: str) -> None:
    l.setProperty("tom", tom)
    repolish(l)


def set_pill(l: QLabel, tom: str, texto: str) -> None:
    l.setText(texto)
    l.setProperty("pill", tom)
    repolish(l)


def icone_label(nome: str, tom: str = "mu", tam: int = 16) -> QLabel:
    l = texto_puro(QLabel())
    l.setFixedSize(tam + 4, tam + 4)
    l.setProperty("_ic", (nome, tom, tam))
    recolorir(l)
    return l


def recolorir(l: QLabel) -> None:
    nome, tom, tam = l.property("_ic")
    chave = {"mu": "mu", "ok": "ok", "wn": "wn", "bad": "bad", "inf": "inf", "pr": "pr", "tx": "tx"}.get(tom, "mu")
    l.setPixmap(T.icone(nome, T.cor(ATUAL["tema"], chave), tam).pixmap(tam, tam))


def mudar_icone(l: QLabel, nome: str, tom: str) -> None:
    l.setProperty("_ic", (nome, tom, l.property("_ic")[2]))
    recolorir(l)


class Cartao(QFrame):
    def __init__(self, titulo: str = "", icone: str | None = None) -> None:
        super().__init__()
        self.setObjectName("cartao")
        self.corpo = QVBoxLayout(self)
        self.corpo.setContentsMargins(14, 12, 14, 12)
        self.corpo.setSpacing(8)
        if titulo:
            topo = QHBoxLayout()
            topo.setSpacing(8)
            if icone:
                topo.addWidget(icone_label(icone, "pr"))
            topo.addWidget(rotulo(titulo, titulo=True))
            topo.addStretch(1)
            self.topo = topo
            self.corpo.addLayout(topo)


class Kpi(QFrame):
    def __init__(self, icone: str, titulo: str) -> None:
        super().__init__()
        self.setObjectName("kpi")
        self._nome = icone
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 8, 14, 8)
        h.setSpacing(10)
        self.ico = icone_label(icone, "mu", 18)
        h.addWidget(self.ico)
        v = QVBoxLayout()
        v.setSpacing(0)
        self.titulo = rotulo(titulo.upper(), secao=True)
        self.valor = rotulo(NI, titulo=True)
        v.addWidget(self.titulo)
        v.addWidget(self.valor)
        h.addLayout(v, 1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def definir(self, valor: str, tom: str, dica: str = "") -> None:
        self.valor.setText(valor)
        set_tom(self.valor, tom)
        mudar_icone(self.ico, self._nome, tom)
        self.setToolTip(dica)


class LampadaW(Kpi):
    """Uma luz de status: ícone verde (ok), vermelho (falha), amarelo (atenção) ou cinza (não informado) + frase curta."""
    _ICONE = {"ok": "ok", "bad": "bad", "wn": "warn", "mu": "circle"}

    def __init__(self, titulo: str) -> None:
        super().__init__("circle", titulo)
        self.setObjectName("lamp")

    def definir(self, valor: str, tom: str, dica: str = "") -> None:
        self._nome = self._ICONE.get(tom, "circle")
        super().definir(valor, tom, dica)

    def sizeHint(self):
        s = super().sizeHint(); s.setWidth(max(s.width(), 150)); return s


class FaixaLampadas(QWidget):
    """Grade de luzes de status (saude.Lampada). Cinza = o aparelho não informou."""

    def __init__(self, colunas: int = 4) -> None:
        super().__init__()
        from PySide6.QtWidgets import QGridLayout
        self.colunas = colunas
        self.g = QGridLayout(self); self.g.setContentsMargins(0, 0, 0, 0); self.g.setHorizontalSpacing(6); self.g.setVerticalSpacing(4)
        self.luzes: dict[str, LampadaW] = {}

    def definir(self, lampadas: list) -> None:
        for n, l in enumerate(lampadas):
            w = self.luzes.get(l.chave)
            if w is None:
                w = self.luzes[l.chave] = LampadaW(l.rotulo); self.g.addWidget(w, n // self.colunas, n % self.colunas)
            w.definir(l.texto, l.tom, l.dica)
        for c in range(self.colunas): self.g.setColumnStretch(c, 1)


class FluxoEnergia(QWidget):
    """Alimentação externa → rastreador → bateria, com as tensões que o aparelho informou. Nada informado = cinza, sem valor inventado."""
    ALTURA = 168

    def __init__(self) -> None:
        super().__init__()
        self.nos = [("ALIMENTAÇÃO", "mu", "—", "não informado"), ("RASTREADOR", "mu", "—", "não informado"), ("BATERIA", "mu", "—", "não informado")]
        self.setas = ["mu", "mu"]          # tom de cada seta; sentido pela chave 'sentido'
        self.sentido = ["ida", "ida"]      # ida: esquerda→direita; volta: direita→esquerda
        self.bateria_v: float | None = None
        self.setMinimumHeight(self.ALTURA); self.setMinimumWidth(420)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(520, self.ALTURA)

    def minimumSizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(420, self.ALTURA)

    def definir(self, nos: list, setas: list, sentido: list, bateria_v: float | None) -> None:
        self.nos, self.setas, self.sentido, self.bateria_v = nos, setas, sentido, bateria_v
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = ATUAL["tema"]; larg = self.width(); folga = 44
        w = (larg - 2 * folga) / 3; h = 88
        fonte = self.font()
        base = fonte.pointSizeF() if fonte.pointSizeF() > 0 else 10.0      # fonte em pixels (QSS) devolve -1
        for i, (tit, tom, valor, legenda) in enumerate(self.nos):
            x = i * (w + folga); r = QRectF(x, 2, w, h)
            c = QColor(T.cor(t, tom))
            p.setPen(QPen(c, 2)); p.setBrush(QColor(T.cor(t, "sf")))
            p.drawRoundedRect(r, 8, 8)
            f = QFont(fonte); f.setPointSizeF(max(7.0, base - 1.5)); f.setBold(True); p.setFont(f)
            p.setPen(QColor(T.cor(t, "mu"))); p.drawText(r.adjusted(10, 6, -6, 0), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft, tit)
            f = QFont(fonte); f.setPointSizeF(base + 4); f.setBold(True); p.setFont(f)
            p.setPen(c if tom != "mu" else QColor(T.cor(t, "mu")))
            p.drawText(r.adjusted(10, 22, -6, -22), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       p.fontMetrics().elidedText(valor, Qt.TextElideMode.ElideRight, int(w - 16)))
            f = QFont(fonte); f.setPointSizeF(max(7.0, base - 1)); p.setFont(f)
            p.setPen(QColor(T.cor(t, "mu")))
            p.drawText(r.adjusted(10, 0, -6, -6), Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft,
                       p.fontMetrics().elidedText(legenda, Qt.TextElideMode.ElideRight, int(w - 16)))
        for i in range(2):                                           # setas entre os cartões
            x0 = i * (w + folga) + w + 4; x1 = x0 + folga - 8; y = 2 + h / 2
            tom = self.setas[i]; c = QColor(T.cor(t, tom))
            pen = QPen(c, 2.5); 
            if tom == "mu": pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(pen); p.drawLine(QPointF(x0, y), QPointF(x1, y))
            a, b = (x1, x0) if self.sentido[i] == "volta" else (x0, x1)
            d = -1 if self.sentido[i] == "volta" else 1
            p.setBrush(c); p.setPen(Qt.PenStyle.NoPen)
            from PySide6.QtGui import QPolygonF
            p.drawPolygon(QPolygonF([QPointF(b, y), QPointF(b - 7 * d, y - 5), QPointF(b - 7 * d, y + 5)]))
        # escala da bateria (só com tensão informada). Faixa típica de lítio: estimativa, não medida.
        y0 = 2 + h + 22
        p.setPen(QColor(T.cor(t, "mu"))); f = QFont(fonte); f.setPointSizeF(max(7.0, base - 1)); p.setFont(f)
        if self.bateria_v is None:
            p.drawText(QRectF(0, y0 - 6, larg, 30), Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, "Sem tensão da bateria para desenhar a escala: este firmware não a informou.")
            return
        v = self.bateria_v; lo, hi = 3.3, 4.2
        frac = max(0.0, min(1.0, (v - lo) / (hi - lo)))
        p.drawText(QRectF(0, y0 - 14, larg, 14), Qt.AlignmentFlag.AlignVCenter, f"Nível estimado pela tensão (bateria de lítio, escala {lo:.1f}–{hi:.1f} V)")
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(T.cor(t, "bd"))); p.drawRoundedRect(QRectF(0, y0 + 4, larg, 10), 5, 5)
        c = "bad" if frac < 0.2 else "wn" if frac < 0.5 else "ok"
        p.setBrush(QColor(T.cor(t, c))); p.drawRoundedRect(QRectF(0, y0 + 4, max(8.0, larg * frac), 10), 5, 5)


class SnrBars(QWidget):
    """Barras de sinal (dB-Hz). Sem satélite informado, mostra uma explicação em vez de inventar."""

    def __init__(self) -> None:
        super().__init__()
        self.itens: list[tuple[str, int | None]] = []
        self.vazio = "Sem leitura de sinal."
        self.setMinimumHeight(40)

    def definir(self, itens: list[tuple[str, int | None]], vazio: str = "") -> None:
        self.itens = itens
        if vazio:
            self.vazio = vazio
        self.setMinimumHeight(max(40, 22 * len(itens) + 6) if itens else 28)
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = ATUAL["tema"]
        if not self.itens:
            p.setPen(QColor(T.cor(t, "mu")))
            p.drawText(self.rect().adjusted(2, 2, -2, -2), Qt.TextFlag.TextWordWrap, self.vazio)
            return
        for i, (nome, snr) in enumerate(self.itens):
            y = 4 + i * 22
            p.setPen(QColor(T.cor(t, "mu")))
            p.setFont(T.fonte_mono(9))
            p.drawText(QRectF(0, y, 70, 16), Qt.AlignmentFlag.AlignVCenter, nome)
            larg = max(10, self.width() - 70 - 40)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(T.cor(t, "bd")))
            p.drawRoundedRect(QRectF(72, y + 4, larg, 8), 4, 4)
            if snr:
                c = "ok" if snr >= 40 else "wn" if snr >= 30 else "bad"
                p.setBrush(QColor(T.cor(t, c)))
                p.drawRoundedRect(QRectF(72, y + 4, larg * min(snr, 50) / 50, 8), 4, 4)
            p.setPen(QColor(T.cor(t, "tx")))
            p.drawText(QRectF(self.width() - 36, y, 36, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       "—" if snr is None else str(snr))


class Ceu(QWidget):
    """Vista de céu. Só desenha satélites que o aparelho informou (NMEA/GSV); sem dados mostra aviso."""

    def __init__(self) -> None:
        super().__init__()
        self.sats: list = []
        self.setFixedSize(250, 210)

    def definir(self, sats: list) -> None:
        self.sats = [s for s in sats if s.elevacao is not None and s.azimute is not None]
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = ATUAL["tema"]
        lado = min(self.width(), self.height()) - 8
        cx, cy, r = self.width() / 2, self.height() / 2, lado / 2
        p.setPen(QPen(QColor(T.cor(t, "bd2")), 1))
        p.setBrush(QColor(T.cor(t, "code")))
        p.drawEllipse(QPointF(cx, cy), r, r)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(T.cor(t, "bd")), 1))
        p.drawEllipse(QPointF(cx, cy), r * 2 / 3, r * 2 / 3)
        p.drawEllipse(QPointF(cx, cy), r / 3, r / 3)
        p.drawLine(QPointF(cx, cy - r), QPointF(cx, cy + r))
        p.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))
        p.setPen(QColor(T.cor(t, "mu")))
        p.drawText(QRectF(cx - 8, cy - r - 2, 16, 14), Qt.AlignmentFlag.AlignCenter, "N")
        if not self.sats:
            p.drawText(QRectF(cx - r * 0.7, cy - 28, r * 1.4, 56), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                       "sem posição\ndos satélites")
            return
        p.setFont(QFont(self.font().family(), 8, QFont.Weight.Bold))
        for s in self.sats:
            raio = (90 - s.elevacao) / 90 * r
            a = math.radians(s.azimute)
            x, y = cx + raio * math.sin(a), cy - raio * math.cos(a)
            c = "mu" if not s.snr else "ok" if s.snr >= 40 else "wn" if s.snr >= 30 else "bad"
            p.setPen(QPen(QColor(T.cor(t, "sf")), 2))
            p.setBrush(QColor(T.cor(t, c)))
            p.drawEllipse(QPointF(x, y), 11, 11)
            p.setPen(QColor("#000000"))
            p.drawText(QRectF(x - 11, y - 11, 22, 22), Qt.AlignmentFlag.AlignCenter, str(s.prn))


class ConfirmarDialog(QDialog):
    """Mostra o que será enviado e pede um clique de confirmação (sem digitar nada). Cancelar é o botão padrão."""

    def __init__(self, pai: QWidget, titulo: str, comandos: list[str], descricao: str = "", mascara=lambda x: x, resumo: list[str] | None = None) -> None:
        super().__init__(pai)
        self.setWindowTitle(titulo)
        self.setModal(True)
        self.setMinimumWidth(580)
        riscos = [safety.classificar(c) for c in comandos]
        self.nivel = max((r.nivel for r in riscos), default=safety.ESCRITA)
        self.nivel = max(self.nivel, safety.ESCRITA)
        v = QVBoxLayout(self)
        v.setSpacing(10)
        tom = {safety.ESCRITA: "wn", safety.REINICIA: "wn", safety.CRITICO: "bad"}[self.nivel]
        topo = QHBoxLayout()
        topo.addWidget(rotulo(titulo, titulo=True))
        topo.addStretch(1)
        pill = rotulo("", pill=tom)
        set_pill(pill, tom, safety.NOMES[self.nivel].upper())
        topo.addWidget(pill)
        v.addLayout(topo)
        if descricao:
            d = rotulo(descricao)
            d.setWordWrap(True)
            v.addWidget(d)
        caixa = QPlainTextEdit("\n".join(mascara(c) for c in comandos))
        caixa.setReadOnly(True)
        caixa.setFont(T.fonte_mono(10))
        caixa.setFixedHeight(min(160, 30 + 20 * len(comandos)))
        if resumo:
            v.addWidget(rotulo("O que vai mudar:", titulo=True))
            for linha in resumo:
                l = rotulo("• " + linha)
                l.setWordWrap(True)
                v.addWidget(l)
            ver = QPushButton("Ver comandos técnicos")
            ver.setCheckable(True)
            caixa.hide()
            ver.toggled.connect(caixa.setVisible)
            v.addWidget(ver, 0, Qt.AlignmentFlag.AlignLeft)
        else:
            ex = rotulo("Comandos que serão enviados, exatamente assim:", mu=True)
            ex.setWordWrap(True)
            v.addWidget(ex)
        v.addWidget(caixa)
        for c, r in zip(comandos, riscos):
            if r.nivel >= safety.REINICIA:
                m = rotulo(f"• {r.motivo}", tom="wn")
                m.setWordWrap(True)
                v.addWidget(m)
        aviso = rotulo("Uma cópia da configuração atual é salva em backup antes de gravar.", mu=True)
        aviso.setWordWrap(True)
        v.addWidget(aviso)
        botoes = QHBoxLayout()
        botoes.addStretch(1)
        cancelar = QPushButton("Cancelar")
        cancelar.clicked.connect(self.reject)
        self.ok = QPushButton("Enviar ao aparelho" if self.nivel >= safety.CRITICO else "Gravar no aparelho")
        self.ok.setProperty("perigo" if self.nivel >= safety.CRITICO else "primario", True)
        cancelar.setDefault(True)
        cancelar.setFocus()
        self.ok.clicked.connect(self.accept)
        botoes.addWidget(cancelar)
        botoes.addWidget(self.ok)
        v.addLayout(botoes)


# ---------------------------------------------------------------- componentes da interface em páginas
from PySide6.QtCore import Signal  # noqa: E402
from PySide6.QtWidgets import QGridLayout, QLayout  # noqa: E402


def limpar(layout: QLayout) -> None:
    while layout.count():
        it = layout.takeAt(0)
        w = it.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
        elif it.layout() is not None:
            limpar(it.layout())


def preencher_grade(grade: QGridLayout, linhas: list, mono: bool = True) -> None:
    """linhas = [(rótulo, valor, (selo, tom) | None)]. Chave e selo à esquerda, valor à direita."""
    limpar(grade)
    for i, (k, v, selo) in enumerate(linhas):
        esq = QVBoxLayout()
        esq.setSpacing(2)
        esq.addWidget(rotulo(k, mu=True))
        if selo:
            p = rotulo("", pill=selo[1])
            set_pill(p, selo[1], selo[0])
            esq.addWidget(p, 0, Qt.AlignmentFlag.AlignLeft)
        vl = texto_puro(QLabel(v))
        if mono:
            vl.setFont(T.fonte_mono(10))
        vl.setWordWrap(True)
        vl.setMinimumWidth(80)
        vl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        grade.addLayout(esq, i, 0, Qt.AlignmentFlag.AlignTop)
        grade.addWidget(vl, i, 1)
    grade.setColumnStretch(1, 1)
    grade.setHorizontalSpacing(14)
    grade.setVerticalSpacing(8)


class Secao(QFrame):
    """Cartão com: título + selo de situação, UMA linha de resumo, corpo opcional e 'Ver detalhes' recolhido."""

    def __init__(self, titulo: str, icone: str) -> None:
        super().__init__()
        self.setObjectName("cartao")
        self._ic = icone
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 10, 14, 10)
        v.setSpacing(6)
        topo = QHBoxLayout()
        topo.setSpacing(8)
        self.ico = icone_label(icone, "pr", 16)
        topo.addWidget(self.ico)
        topo.addWidget(rotulo(titulo, titulo=True))
        topo.addStretch(1)
        self.selo = rotulo("", pill="mu")
        topo.addWidget(self.selo)
        v.addLayout(topo)
        self.resumo = rotulo("")
        self.resumo.setWordWrap(True)
        f = self.resumo.font()
        f.setPointSize(f.pointSize() + 1)
        self.resumo.setFont(f)
        v.addWidget(self.resumo)
        self.corpo = QVBoxLayout()
        self.corpo.setSpacing(8)
        v.addLayout(self.corpo)
        self.btn = QPushButton("Ver detalhes  ▾")
        self.btn.setCheckable(True)
        self.btn.setProperty("link", True)
        self.btn.setCursor(Qt.CursorShape.PointingHandCursor)
        v.addWidget(self.btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.det = QWidget()
        self.grade = QGridLayout(self.det)
        self.grade.setContentsMargins(0, 4, 0, 0)
        self.det.hide()
        v.addWidget(self.det)
        self.btn.toggled.connect(self._alternar)

    def _alternar(self, on: bool) -> None:
        self.det.setVisible(on)
        self.btn.setText("Esconder detalhes  ▴" if on else "Ver detalhes  ▾")
        self._refazer()

    def _refazer(self) -> None:
        """Invalida o cache de tamanho de todos os pais: sem isso a coluna mantém a altura antiga e os textos se sobrepõem."""
        def passo() -> None:
            w = self
            while w is not None:
                if w.layout() is not None:
                    w.layout().invalidate()
                w.updateGeometry()
                w = w.parentWidget()
            if self.window().layout() is not None:
                self.window().layout().activate()
        passo()
        QTimer.singleShot(0, passo)

    def abrir(self) -> None:
        self.btn.setChecked(True)

    def definir(self, tom: str, selo: str, resumo: str, linhas: list | None = None) -> None:
        mudar_icone(self.ico, self._ic, tom if tom != "mu" else "pr")
        set_pill(self.selo, tom, selo)
        self.resumo.setText(resumo)
        if linhas is not None:
            preencher_grade(self.grade, linhas)
        self._refazer()


class Tile(QFrame):
    """Cartão-resumo clicável da Visão geral."""
    clicado = Signal()

    def __init__(self, icone: str, titulo: str) -> None:
        super().__init__()
        self.setObjectName("tile")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._nome = icone
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(4)
        topo = QHBoxLayout()
        self.ico = icone_label(icone, "mu", 22)
        topo.addWidget(self.ico)
        topo.addWidget(rotulo(titulo.upper(), secao=True))
        topo.addStretch(1)
        v.addLayout(topo)
        self.valor = rotulo(NI, titulo=True)
        f = self.valor.font()
        f.setPointSize(f.pointSize() + 4)
        self.valor.setFont(f)
        self.valor.setWordWrap(True)
        self.sub = rotulo("", mu=True)
        self.sub.setWordWrap(True)
        v.addWidget(self.valor)
        v.addWidget(self.sub)

    def definir(self, valor: str, tom: str, sub: str = "") -> None:
        self.valor.setText(valor)
        set_tom(self.valor, tom)
        mudar_icone(self.ico, self._nome, tom)
        self.sub.setText(sub)

    def mousePressEvent(self, e) -> None:
        self.clicado.emit()
        super().mousePressEvent(e)


class GradeResponsiva(QWidget):
    """Distribui os itens em N colunas conforme a largura (reorganiza ao redimensionar). Cada coluna é uma pilha vertical,
    então a altura de textos que quebram linha é calculada certo e cartões curtos não esticam."""

    def __init__(self, largura_min: int = 300, gap: int = 12, max_cols: int = 4) -> None:
        super().__init__()
        self.itens: list[QWidget] = []
        self.lm, self.gap, self._cols, self.max_cols = largura_min, gap, 0, max_cols
        self.h = QHBoxLayout(self)
        self.h.setContentsMargins(0, 0, 0, 0)
        self.h.setSpacing(gap)

    def adicionar(self, w: QWidget) -> None:
        self.itens.append(w)
        self._relayout(True)

    def _relayout(self, forcar: bool = False) -> None:
        cols = max(1, (self.width() + self.gap) // (self.lm + self.gap)) if self.width() > 10 else 1
        cols = min(cols, self.max_cols, max(1, len(self.itens)))
        if cols == self._cols and not forcar:
            return
        self._cols = cols
        for w in self.itens:
            w.setParent(self)
        while self.h.count():
            it = self.h.takeAt(0)
            antiga = it.widget()
            if antiga is not None:
                antiga.setParent(None)
                antiga.deleteLater()
        colunas = []
        for _ in range(cols):
            col = QWidget()                      # coluna = widget (e não layout aninhado): assim a invalidação de tamanho chega até ela
            v = QVBoxLayout(col)
            v.setSpacing(self.gap)
            v.setContentsMargins(0, 0, 0, 0)
            colunas.append(v)
            self.h.addWidget(col, 1)
        for i, w in enumerate(self.itens):
            colunas[i % cols].addWidget(w)
            w.show()
        for v in colunas:
            v.addStretch(1)

    def resizeEvent(self, e) -> None:
        self._relayout()
        super().resizeEvent(e)


class Grafico(QWidget):
    """Linha simples de valores no tempo (ex.: tensão da bateria). Só desenha pontos realmente lidos."""

    def __init__(self, unidade: str = "V", vazio: str = "Sem pontos ainda.") -> None:
        super().__init__()
        self.pontos: list[tuple[float, float]] = []
        self.unidade, self.vazio = unidade, vazio
        self.setMinimumHeight(110)

    def definir(self, pontos: list[tuple[float, float]]) -> None:
        self.pontos = pontos[-120:]
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = ATUAL["tema"]
        r = self.rect().adjusted(40, 8, -8, -18)
        p.setPen(QPen(QColor(T.cor(t, "bd")), 1))
        p.drawRect(r)
        p.setPen(QColor(T.cor(t, "mu")))
        if len(self.pontos) < 2:
            p.drawText(r, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.vazio)
            return
        ys = [v for _, v in self.pontos]
        lo, hi = min(ys) - 0.05, max(ys) + 0.05
        t0, t1 = self.pontos[0][0], self.pontos[-1][0]
        span = max(t1 - t0, 1e-6)
        p.drawText(2, r.top() + 10, f"{hi:.2f}{self.unidade}")
        p.drawText(2, r.bottom(), f"{lo:.2f}{self.unidade}")
        p.drawText(r.left(), self.height() - 3, f"últimos {int(span)} s · {len(self.pontos)} leituras")
        p.setPen(QPen(QColor(T.cor(t, "pr")), 2))
        ant = None
        for x, y in self.pontos:
            pt = QPointF(r.left() + (x - t0) / span * r.width(), r.bottom() - (y - lo) / (hi - lo) * r.height())
            if ant is not None:
                p.drawLine(ant, pt)
            ant = pt


class KpiLink(Kpi):
    """Indicador da faixa superior; clicar leva à análise detalhada."""
    clicado = Signal()

    def __init__(self, icone: str, titulo: str) -> None:
        super().__init__(icone, titulo)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, e) -> None:
        self.clicado.emit()
        super().mousePressEvent(e)
