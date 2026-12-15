"""Configurar o J16 com módulo SimCom (protocolo ATYS). Só aparece quando o aparelho fala ATYS.

Nada sai sozinho: marque o que quer mudar, clique em Gravar marcados, confira o diálogo e confirme. Sem reinício e sem relé neste app."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .. import atys
from . import tema as T
from . import widgets as W
from .widgets import NI, Cartao, ConfirmarDialog, rotulo

# (chave da linha, título, [(chave ATYS, dica, largura, senha?)], texto de ajuda)
LINHAS = [
    ("freq", "Intervalo com ignição ligada", [("FREQ", "segundos", 90, False)], "De quantos em quantos segundos o aparelho envia a posição com a ignição ligada (5 a 3600)."),
    ("off", "Intervalo com ignição desligada", [("ACC_OFF_FREQ", "segundos", 90, False)], "Com a ignição desligada costuma ser bem maior, para poupar bateria (5 a 65535)."),
    ("apn", "APN da operadora", [("APN", "APN", 200, False), ("USERPPP", "usuário", 140, False), ("PWPPP", "senha (só se mudar)", 160, True)],
     "A senha do APN não pode ser lida do aparelho: ela só é enviada se você digitar uma."),
    ("srv", "Servidor de monitoramento", [("SERVIP", "domínio ou IP", 240, False), ("SERVPORT", "porta", 90, False)], "Para onde o aparelho envia a posição."),
]
ROTULO = {"FREQ": "Intervalo (ignição ligada)", "ACC_OFF_FREQ": "Intervalo (ignição desligada)", "APN": "APN", "USERPPP": "Usuário do APN",
          "PWPPP": "Senha do APN", "SERVIP": "Servidor", "SERVPORT": "Porta"}


class PaginaConfigAtys(QScrollArea):
    def __init__(self, jan) -> None:
        super().__init__()
        self.jan = jan
        self.setWidgetResizable(True); self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        w = QWidget(objectName="raiz"); self.setWidget(w)
        v = QVBoxLayout(w); v.setContentsMargins(12, 12, 12, 12); v.setSpacing(12)
        aviso = rotulo("Este J16 usa o módulo SimCom e o protocolo ATYS. A gravação sai por quadros binários, uma chave por vez, só depois do seu clique de "
                       "confirmação, e o app confere relendo. Aqui não há reinício nem relé. Um backup da leitura anterior é guardado antes de gravar.", mu=True)
        aviso.setWordWrap(True); v.addWidget(aviso)
        c = Cartao("Configuração do rastreador", "sliders"); v.addWidget(c)
        self.chk: dict[str, QCheckBox] = {}; self.w: dict[str, QLineEdit] = {}; self.atual: dict[str, QLabel] = {}
        for k, titulo, campos, ajuda in LINHAS:
            f = QWidget(); fv = QVBoxLayout(f); fv.setContentsMargins(0, 0, 0, 0); fv.setSpacing(2)
            h = QHBoxLayout(); h.setSpacing(10)
            cb = QCheckBox(titulo); cb.setMinimumWidth(230); self.chk[k] = cb; h.addWidget(cb)
            for chave, dica, larg, senha in campos:
                e = QLineEdit(); e.setPlaceholderText(dica); e.setMaximumWidth(larg)
                if senha: e.setEchoMode(QLineEdit.EchoMode.Password)
                e.textEdited.connect(lambda _t, k=k: self._editou(k))
                self.w[chave] = e; h.addWidget(e)
            a = rotulo("", mu=True); a.setFont(T.fonte_mono(9)); self.atual[k] = a; h.addWidget(a); h.addStretch(1)
            fv.addLayout(h)
            d = rotulo(ajuda, mu=True); d.setWordWrap(True); d.setContentsMargins(240, 0, 0, 0); fv.addWidget(d)
            c.corpo.addWidget(f)
        rod = QHBoxLayout(); self.l_marcados = rotulo("nada marcado", mu=True)
        self.b_ler = QPushButton("Ler agora"); self.b_ler.clicked.connect(lambda: jan.trab.pedir("ler"))
        self.b_gravar = QPushButton("Gravar marcados"); self.b_gravar.setProperty("primario", True); self.b_gravar.clicked.connect(self._gravar)
        rod.addWidget(self.l_marcados); rod.addStretch(1); rod.addWidget(self.b_ler); rod.addWidget(self.b_gravar); v.addLayout(rod); v.addStretch(1)
        for cb in self.chk.values(): cb.toggled.connect(lambda _on: self._marcas())
        jan.exige_conexao(self.b_ler, self.b_gravar)
        self._ult = 0.0

    # ---- leitura -> campos
    def _valor_atual(self, chave: str) -> str | None:
        A = self.jan.atys
        if not A: return None
        return {"FREQ": A.frequencia_s, "ACC_OFF_FREQ": A.frequencia_off_s, "APN": A.apn, "USERPPP": A.usuario_apn, "SERVIP": A.servidor_ip, "SERVPORT": A.servidor_porta}.get(chave) if chave != "PWPPP" else None

    def _texto_atual(self, k: str) -> str:
        campos = [c for kk, _t, cs, _a in LINHAS if kk == k for c, *_ in cs if c != "PWPPP"]
        vals = [self._valor_atual(c) for c in campos]
        if all(x is None for x in vals): return "no aparelho: " + NI
        m = self.jan.m_host
        if k == "srv": return f"no aparelho: {m(str(vals[0]))}:{vals[1]}" if vals[0] is not None else "no aparelho: " + NI
        return "no aparelho: " + " · ".join(str(x) for x in vals if x not in (None, ""))

    def _pares(self, so: list[str] | None = None) -> list[tuple[str, str]]:
        """Pares (chave, valor) das linhas marcadas (ou só de `so`) que DIFEREM do aparelho. Levanta ValueError com a linha que falhou."""
        out: list[tuple[str, str]] = []
        for k, titulo, campos, _a in LINHAS:
            if not (k in so if so is not None else self.chk[k].isChecked()): continue
            for chave, _d, _l, _s in campos:
                txt = self.w[chave].text().strip()
                if chave == "PWPPP":
                    if txt: atys.validar_valor(chave, txt); out.append((chave, txt))
                    continue
                if not txt: raise ValueError(f"{titulo}: preencha «{ROTULO[chave]}».")
                try: novo = atys.validar_valor(chave, txt)
                except ValueError as e: raise ValueError(f"{titulo} ({ROTULO[chave]}): {e}") from e
                if str(self._valor_atual(chave)) != novo: out.append((chave, novo))
        return out

    def _editou(self, k: str) -> None:
        self.chk[k].setChecked(True)
        lab = self.atual[k]; base = self._texto_atual(k)
        try: n = len(self._pares([k]))
        except ValueError as e: lab.setText(f"{base} · {e}"); W.set_tom(lab, "bad"); return
        lab.setText(base + (" · vai mudar" if n else " · igual")); W.set_tom(lab, "wn" if n else "ok")

    def _marcas(self) -> None:
        n = sum(1 for c in self.chk.values() if c.isChecked())
        self.l_marcados.setText(f"{n} marcado(s)" if n else "nada marcado")

    # ---- gravar
    def _gravar(self) -> None:
        j = self.jan
        if not any(c.isChecked() for c in self.chk.values()): j.mostrar_banner("Marque o que quer gravar.", "wn"); return
        try: pares = self._pares()
        except ValueError as e: QMessageBox.warning(self, "Configurar", str(e)); return
        if not pares: j.mostrar_banner("O que está marcado já é igual ao aparelho: nada a gravar.", "inf"); return
        resumo = []
        for k, v in pares:
            ant = self._valor_atual(k)
            nome = ROTULO[k]
            if k == "PWPPP": resumo.append(f"{nome}: nova senha (não pode ser conferida)")
            else: resumo.append(f"{nome}: " + (f"{j.m_host(str(ant))} → " if ant not in (None, "") and k == "SERVIP" else f"{ant} → " if ant not in (None, "") else "") + (j.m_host(v) if k == "SERVIP" else v))
        linhas = [("Gravar senha do APN (protocolo ATYS)" if k == "PWPPP" else f"Gravar {k}={j.m_host(v) if k == 'SERVIP' else v} (protocolo ATYS)") for k, v in pares]
        d = ConfirmarDialog(j, "Gravar no J16 SimCom", linhas, f"{len(pares)} gravação(ões) por ATYS, uma por vez, e depois o app relê para conferir. "
                            "Alguns parâmetros podem fazer o aparelho reiniciar sozinho: se a USB cair, espere uns 30 s e reconecte.", j.mascara, resumo)
        if d.exec() == ConfirmarDialog.DialogCode.Accepted:
            self.w["PWPPP"].clear()
            j.trab.pedir("gravar_atys", pares)

    def atualizar(self) -> None:
        j = self.jan; A = j.atys
        if A and A.lido_em != self._ult:
            self._ult = A.lido_em
            for k, _t, campos, _a in LINHAS:
                if not self.chk[k].isChecked():                  # não sobrescreve o que o usuário está editando
                    for chave, *_ in campos:
                        if chave == "PWPPP": continue
                        v = self._valor_atual(chave); self.w[chave].setText("" if v is None else str(v))
                self.atual[k].setText(self._texto_atual(k)); W.set_tom(self.atual[k], "mu")
