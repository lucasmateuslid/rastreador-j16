"""Configurar: no estilo do configurador oficial. Abas por assunto, uma caixinha por item e dois botões fixos:
Ler marcados / Definir marcados. Só mexe no que está marcado; nada é lido ou apagado sozinho."""
from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
                               QTabWidget, QVBoxLayout, QWidget)

from ..catalogo import MODOS_JAMMER, montar_escrita
from . import widgets as W
from .widgets import NI, rotulo


@dataclass
class Item:
    chave: str
    titulo: str
    ids: list[str]                                  # o que ler no aparelho
    campos: list[tuple] = field(default_factory=list)   # (nome, dica | [opções])
    dica: str = ""
    grava: bool = True
    leitura_crua: bool = False                      # mostra a resposta bruta
    reinicia: bool = False


ABAS: list[tuple[str, list[tuple[str, list[Item]]]]] = [
    ("Básico", [
        ("Apenas leitura", [Item("r_imei", "IMEI", ["imei"], grava=False, leitura_crua=True), Item("r_versao", "Versão do firmware", ["versao"], grava=False, leitura_crua=True),
                            Item("r_iccid", "ICCID do chip", ["iccid"], grava=False, leitura_crua=True), Item("r_cxzt", "CXZT (resumo)", ["cxzt"], grava=False, leitura_crua=True),
                            Item("r_status", "STATUS", ["status"], grava=False, leitura_crua=True)]),
        ("Envio de dados", [Item("timer", "Intervalo de envio (GPS)", ["timer"], [("t1", "ignição ligada, s"), ("t2", "ignição desligada, s")],
                                 "Oficial: T1 5–60 s e T2 5–1800 s. Aqui vale até 18000: aparelhos já vieram com T2 de 3600 e 7200."),
                            Item("dormencia", "Intervalo na dormência", ["dormencia"], [("seg", "5 a 65535 s")], "Segundos entre posições com o veículo parado.")]),
        ("Economia de energia (depois de desligar a ignição)", [
            Item("sends", "Minutos até dormir", ["sends"], [("min_sleep", "minutos")], "Minutos sem ignição até o aparelho entrar em modo de economia (mínimo 1)."),
            Item("slpdisconnect", "Conexão durante o sono", ["slpdisconnect"], [("valor", ["0 — dorme e continua online", "1 — dorme offline, SMS ativo", "2 — dorme offline, sem SMS"])],
                 "Com 1 ou 2 a plataforma deixa de receber dados até a ignição voltar."),
            Item("mtk_disslp", "Baixa energia do módulo", ["mtk_disslp"], [("tipo", ["1 — continua online (TIMER e HBT)", "0 — fica offline depois do tempo de defesa"])],
                 "Com 0 o aparelho fica totalmente offline depois do tempo de defesa."),
            Item("gps_disslp", "GPS durante o sono", ["gps_disslp"], [("tipo", ["1 — GPS sempre ligado", "0 — desliga ao dormir (poupa bateria)"])], "Com 0 a primeira posição depois de ligar a ignição demora mais.")]),
        ("Ignição e vibração", [
            Item("a_accline", "Fonte da ignição (ACCLINE)", ["accline"], grava=False, leitura_crua=True,
                 dica="Somente leitura: as fontes se contradizem sobre o sentido do valor (1 = fio ACC ou acelerômetro), então o app não grava."),
            Item("vibl", "Sensibilidade da vibração", ["vibl"], [("nvib", "1 a 6")], "Nível 1 a 6 (padrão de fábrica 1; este aparelho já veio com 4)."),
            Item("a_vibchk", "Janela de vibrações (VIBCHK)", ["vibchk"], grava=False, leitura_crua=True,
                 dica="Somente leitura: janela em segundos e número de vibrações. O aparelho aceita a gravação ('set ok'), mas o valor não muda, então o app não grava.")]),
        ("Apenas configuração", [Item("reset", "Reiniciar aparelho (RESET)", [], [], "A USB cai por cerca de 30 s e o app reconecta sozinho.", reinicia=True)]),
    ]),
    ("Rede", [("", [
        Item("apn", "APN", ["apn"], [("apn", "nome da rede"), ("usuario", "usuário"), ("senha", "senha")], "Gravar reinicia o aparelho (~30 s).", reinicia=True),
        Item("servidor", "Servidor de monitoramento", ["servidor"], [("slot", ["Servidor 1", "Servidor 2"]), ("host", "nome do domínio ou IP"), ("porta", "porta")],
             "A leitura mostra só o servidor em uso. Aceita domínio ou IP. Gravar reinicia o aparelho.", reinicia=True),
        Item("fuso", "Fuso horário (GMT)", ["fuso"], [("ew", ["E", "W"]), ("h", [str(i) for i in range(15)]), ("m", ["0", "15", "30", "45"])], "Brasil (Brasília) = W 3 0. Gravar reinicia o aparelho.", reinicia=True),
        Item("protocolo", "Protocolo da plataforma (GT06)", ["protocolo"], [("valor", ["0 — GT06", "1 — v1.8 (ID de 12 bytes)", "2 — v3"])], "Se a plataforma não aceitar, o aparelho some até voltar ao anterior.")])]),
    ("Alarmes", [("Anti-jammer (detecta bloqueio de sinal)", [
        Item("jammer", "Anti-jammer", ["anti_jammer"], [("estado", ["OFF — desligado", "ON — ligado"]), ("modo", [f"{n} — {t}" for n, t in MODOS_JAMMER.items()])],
             "O modo diz por onde o aviso sai. Gravar ligar/desligar e trocar o modo foi testado neste aparelho; o envio do SMS e da ligação não. Ao desligar, o modo é ignorado."),
        Item("jamcfg", "Ajustes de detecção", ["jamcfg"], [("ciclo", "ciclo, s"), ("nivel", "nível de sinal"), ("pontos", "pontos de frequência")],
             "Padrão 30 / 17 / 5. As faixas aceitas não estão documentadas: só mexa se houver falso alarme ou se o bloqueio não for detectado."),
        Item("a_jamrelay", "Ação do relé (JAMRELAY)", ["jamrelay"], grava=False, leitura_crua=True,
             dica="Somente leitura: o aparelho não confirma a gravação e o comando age no relé do veículo. Ordem: modo do relé, tempo de bloqueio (s), velocidade (km/h), ligado (s), desligado (s), ciclos, fio amarelo (0 relé, 1 sirene).")]),
        ("Defesa (depois de desligar a ignição)", [
        Item("defense", "Tempo até o modo defesa", ["defense"], [("minutos", "minutos")],
             "Quanto o aparelho espera depois de desligar a ignição para entrar em modo defesa (economia). A unidade em minutos vem de fonte de mercado: confira o valor lido. Não existe comando de armar ou desarmar.")]),
        ("Somente leitura por enquanto", [
        Item("a_sos", "SOS (SOSALM)", ["sos_alarme"], grava=False, leitura_crua=True), Item("a_vel", "Velocidade (SPEED)", ["velocidade"], grava=False, leitura_crua=True),
        Item("a_energia", "Corte de energia (POWERALM)", ["energia"], grava=False, leitura_crua=True)])]),
    ("Números", [("Somente leitura por enquanto", [
        Item("n_sos", "Números de SOS", ["sos_numeros"], grava=False, leitura_crua=True), Item("n_central", "Número da central", ["central"], grava=False, leitura_crua=True)])]),
    ("Avançado", [("Muda o comportamento do veículo ou não foi confirmado", [
        Item("corte", "Modo de corte do relé", ["corte_modo"], [("tipo", ["0 — só abaixo de 20 km/h", "1 — na hora"])], "Define quando o relé corta. Informado por você, não testado no aparelho."),
        Item("heartbeat", "Heartbeat (não confirmado)", [], [("hb1", "parâmetro 1"), ("hb2", "parâmetro 2")], "Vem de um único post de fórum, sem leitura para conferir.")])]),
]
LARGURA = {"t1": 90, "t2": 90, "seg": 100, "porta": 90, "apn": 220, "usuario": 150, "senha": 150, "host": 260, "hb1": 120, "hb2": 120, "ciclo": 90, "nivel": 90, "pontos": 130, "minutos": 90, "min_sleep": 90, "nvib": 90}   # campos de texto: nunca esticam pela tela toda
# itens de um único campo: chave da tela -> (id no catálogo, nome do campo)
SIMPLES = {"sends": ("sends", "min_sleep"), "slpdisconnect": ("slpdisconnect", "valor"), "mtk_disslp": ("mtk_disslp", "tipo"),
           "gps_disslp": ("gps_disslp", "tipo"), "vibl": ("vibl", "nvib")}
AVISOS_AJUSTE = {("slpdisconnect", "1"): "O aparelho dorme offline: a plataforma não recebe dados até a ignição voltar (SMS continua).",
                 ("slpdisconnect", "2"): "O aparelho dorme offline e sem SMS: só volta a falar quando a ignição voltar.",
                 ("mtk_disslp", "0"): "O aparelho fica totalmente offline depois do tempo de defesa.",
                 ("gps_disslp", "0"): "O GPS desliga ao dormir: a primeira posição depois de ligar a ignição demora mais."}
ITENS = {i.chave: i for _a, grupos in ABAS for _g, itens in grupos for i in itens}


class PaginaConfig(QWidget):
    def __init__(self, jan) -> None:
        super().__init__()
        self.jan = jan
        self.chk: dict[str, QCheckBox] = {}
        self.w: dict[str, dict[str, QWidget]] = {}
        self.res: dict[str, QLabel] = {}
        self.atual: dict[str, QLabel] = {}          # "no aparelho: …" ao lado de cada item que tem campos
        self.linha_w: dict[str, QWidget] = {}
        self._lendo: set[str] = set()
        self._preencheu = False
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        self.abas = QTabWidget(); v.addWidget(self.abas, 1)
        for nome, grupos in ABAS:
            conteudo = QWidget(objectName="raiz"); cv = QVBoxLayout(conteudo); cv.setContentsMargins(12, 12, 12, 12); cv.setSpacing(14)
            for gtitulo, itens in grupos:
                cartao = QFrame(objectName="cartao"); gv = QVBoxLayout(cartao); gv.setContentsMargins(16, 12, 16, 12); gv.setSpacing(10)
                if gtitulo: gv.addWidget(rotulo(gtitulo, titulo=True))
                for it in itens: gv.addWidget(self._linha(it))
                cv.addWidget(cartao)
            cv.addStretch(1)
            rol = QScrollArea(); rol.setWidgetResizable(True); rol.setFrameShape(QFrame.Shape.NoFrame); rol.setWidget(conteudo)
            rol.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); self.abas.addTab(rol, nome)
        # rodapé fixo
        rod = QFrame(objectName="cabecalho"); h = QHBoxLayout(rod); h.setContentsMargins(16, 10, 16, 10); h.setSpacing(10)
        self.b_todos = QPushButton("Marcar todos"); self.b_todos.clicked.connect(self._marcar_todos)
        self.conferir = QCheckBox("Depois de gravar, ler de volta para conferir"); self.conferir.setToolTip("Lê só os itens gravados. Desligado por padrão: nada é lido sem você pedir.")
        self.b_ler = QPushButton("Ler marcados"); self.b_ler.clicked.connect(self._ler)
        self.b_def = QPushButton("Definir marcados"); self.b_def.setProperty("primario", True); self.b_def.clicked.connect(self._definir)
        self.l_marcados = rotulo("nada marcado", mu=True)
        h.addWidget(self.b_todos); h.addWidget(self.conferir); h.addWidget(self.l_marcados); h.addStretch(1); h.addWidget(self.b_ler); h.addWidget(self.b_def)
        for c in self.chk.values(): c.toggled.connect(lambda _on: self._marcas())
        self.b_ler.setToolTip("Lê todos os itens marcados, de qualquer aba"); self.b_def.setToolTip("Grava todos os itens marcados, de qualquer aba, de uma vez (em lote)")
        jan.exige_conexao(self.b_ler, self.b_def)
        v.addWidget(rod)

    # ---- linha
    def _linha(self, it: Item) -> QWidget:
        f = QWidget(); v = QVBoxLayout(f); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(2); self.linha_w[it.chave] = f
        h = QHBoxLayout(); h.setSpacing(10)
        c = QCheckBox(it.titulo); c.setMinimumWidth(230); self.chk[it.chave] = c; h.addWidget(c)
        self.w[it.chave] = {}
        if it.chave == "fuso":
            from .. import operadoras as _op
            self._op = _op
            a = QComboBox(); a.addItem("atalho…"); a.addItems([n for n, *_ in _op.FUSOS]); a.setToolTip("Preenche E/W, horas e minutos")
            a.activated.connect(self._aplicar_fuso); h.addWidget(a)
        for nome, dica in it.campos:
            if isinstance(dica, list):
                x = QComboBox(); x.addItems(dica); x.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
                x.activated.connect(lambda _i, k=it.chave: self._editou(k))
            else:
                x = QLineEdit(); x.setPlaceholderText(dica); x.setMaximumWidth(LARGURA.get(nome, 160))
                x.textEdited.connect(lambda _t, k=it.chave: self._editou(k))
            self.w[it.chave][nome] = x; h.addWidget(x)
        if it.campos:
            a = rotulo("", mu=True); a.setFont(__import__("rastreador.gui.tema", fromlist=["x"]).fonte_mono(9)); self.atual[it.chave] = a
            h.addWidget(a); h.addStretch(1)
        if it.leitura_crua:
            r = rotulo("", mu=True); r.setWordWrap(True); r.setFont(__import__("rastreador.gui.tema", fromlist=["x"]).fonte_mono(10)); r.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.res[it.chave] = r; h.addWidget(r, 1)
        if not it.campos and not it.leitura_crua: h.addStretch(1)
        v.addLayout(h)
        if it.chave == "apn":
            v.insertWidget(0, self._barra_operadora())
        if it.chave == "jammer":
            self.res["jammer_estado"] = rotulo("não lido (conecte e leia)", pill="mu"); self.res["jammer_estado"].setMinimumWidth(240)
            topo = QHBoxLayout(); topo.setContentsMargins(0, 0, 0, 4); topo.addWidget(rotulo("Estado no aparelho", titulo=True)); topo.addWidget(self.res["jammer_estado"]); topo.addStretch(1)
            v.insertLayout(0, topo)
            self.res["jammer_cmd"] = rotulo("", mu=True); self.res["jammer_cmd"].setWordWrap(True); self.res["jammer_cmd"].setContentsMargins(240, 0, 0, 0)
            self.res["jammer_cmd"].setFont(__import__("rastreador.gui.tema", fromlist=["x"]).fonte_mono(9)); self.res["jammer_cmd"].setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        if it.chave == "fuso":
            self.res["fuso_raw"] = rotulo("", mu=True); self.res["fuso_raw"].setContentsMargins(240, 0, 0, 0); self.res["fuso_raw"].setWordWrap(True); self.res["fuso_raw"].hide(); v.addWidget(self.res["fuso_raw"])
        if it.dica:
            d = rotulo(it.dica, mu=True); d.setWordWrap(True); d.setContentsMargins(240, 0, 0, 0); v.addWidget(d)
        if it.chave == "jammer": v.addWidget(self.res["jammer_cmd"])
        return f

    def _itens_todos(self) -> list[Item]:
        """Itens de todas as abas: ler e gravar valem para tudo que está marcado, em qualquer aba (lote)."""
        return [it for _a, grupos in ABAS for _g, itens in grupos for it in itens]

    def _marcas(self) -> None:
        n = sum(1 for i in self._itens_todos() if self.chk[i.chave].isChecked())
        self.l_marcados.setText(f"{n} marcado(s) em todas as abas" if n else "nada marcado")
        for k, (nome, grupos) in enumerate(ABAS):
            q = sum(1 for _g, itens in grupos for i in itens if self.chk[i.chave].isChecked())
            self.abas.setTabText(k, f"{nome} ({q})" if q else nome)

    def _itens_aba(self) -> list[Item]:
        i = self.abas.currentIndex()
        return [it for _g, itens in ABAS[i][1] for it in itens]

    def _marcar_todos(self) -> None:
        itens = self._itens_aba(); novo = not all(self.chk[i.chave].isChecked() for i in itens)
        for i in itens: self.chk[i.chave].setChecked(novo)
        self.b_todos.setText("Desmarcar todos" if novo else "Marcar todos")

    # ---- ler
    def _ler(self) -> None:
        marcados = [i for i in self._itens_todos() if self.chk[i.chave].isChecked() and i.ids]
        if not marcados: self.jan.mostrar_banner("Marque os itens que quer ler.", "wn"); return
        self._lendo = {i.chave for i in marcados}
        ids = list(dict.fromkeys(x for i in marcados for x in i.ids))
        self.jan.trab.pedir("ler_campos", ids)

    def ao_campos_lidos(self, ids: list) -> None:
        alvo = set(self._lendo)
        if not self._preencheu and len(ids) >= 6:        # primeira leitura completa depois de conectar: preenche tudo uma vez
            alvo = {k for k, i in ITENS.items() if i.campos or i.leitura_crua}; self._preencheu = True
        for k in alvo:
            if set(ITENS[k].ids) & set(ids): self._preencher(k)
        self._marcar_nao_suportados()
        self._lendo.clear()

    # ---- "no aparelho: …" e marcação automática ao editar
    def _atual_txt(self, k: str) -> str | None:
        e = self.jan.estado
        if not e: return None
        m = self.jan.m_host
        if k == "timer" and e.timer: return f"{e.timer[0]} / {e.timer[1]} s"
        if k == "dormencia" and e.dormencia is not None: return f"{e.dormencia} s"
        if k == "apn" and e.apn and e.apn.configurado: return f"{e.apn.configurado}" + (f" · {e.apn.cfg_usuario}" if e.apn.cfg_usuario else "")
        if k == "servidor" and e.servidor: return f"servidor {e.servidor.indice + 1}: {m(e.servidor.host)}:{e.servidor.porta}"
        if k == "fuso" and e.fuso: return f"{e.fuso[0]} {e.fuso[1]} {e.fuso[2]}"
        if k == "protocolo" and e.protocolo is not None: return {0: "GT06", 1: "v1.8", 2: "v3"}.get(e.protocolo, str(e.protocolo))
        if k == "corte" and e.corte_modo is not None: return {0: "só abaixo de 20 km/h", 1: "na hora"}.get(e.corte_modo, str(e.corte_modo))
        if k == "jammer" and e.jammer: return f"ligado, {MODOS_JAMMER.get(e.jammer[1], 'modo ' + str(e.jammer[1]))} (modo {e.jammer[1]})" if e.jammer[0] == "ON" else "desligado"
        if k == "jamcfg" and e.jamcfg: return f"{e.jamcfg[0]} s · nível {e.jamcfg[1]} · {e.jamcfg[2]} pontos"
        if k == "defense" and e.defense is not None: return f"{e.defense} min"
        if k in SIMPLES and SIMPLES[k][0] in e.ajustes:
            v = e.ajustes[SIMPLES[k][0]]; campo = ITENS[k].campos[0][1]
            return next((o.split(" — ", 1)[1] for o in campo if o.startswith(f"{v} — ")), str(v)) if isinstance(campo, list) else (f"{v} min" if k == "sends" else str(v))
        return None

    def _atualizar_atual(self, k: str) -> None:
        self._atualizar_atual_texto(k)
        if k == "jammer": self._atualizar_jammer()

    def _atualizar_jammer(self) -> None:
        """Cartão do anti-jammer: estado lido do aparelho em destaque e o comando exato que seria enviado agora."""
        est, cmd_l = self.res.get("jammer_estado"), self.res.get("jammer_cmd")
        if est is None or cmd_l is None: return
        e = self.jan.estado
        if e is None:
            W.set_pill(est, "mu", "não lido (conecte e leia)")
        elif "anti_jammer" in e.nao_suportados:
            W.set_pill(est, "mu", "este firmware não suporta")
        elif e.jammer is None:
            W.set_pill(est, "mu", "não lido: marque e use Ler marcados")
        elif e.jammer[0] == "ON":
            W.set_pill(est, "ok", f"LIGADO · {MODOS_JAMMER.get(e.jammer[1], 'modo ' + str(e.jammer[1]))} (modo {e.jammer[1]})")
        else:
            W.set_pill(est, "mu", "DESLIGADO")
        try: cmd, _l = self._montar("jammer")
        except (ValueError, KeyError): cmd = False
        if cmd is None: cmd_l.setText("Nada a enviar: o aparelho já está assim.")
        elif cmd is False: cmd_l.setText("")
        else: cmd_l.setText("Comando que será enviado ao gravar: " + cmd)

    def _atualizar_atual_texto(self, k: str) -> None:
        lab = self.atual.get(k)
        if lab is None: return
        e = self.jan.estado
        if e and k in ITENS and set(ITENS[k].ids) and set(ITENS[k].ids) <= e.nao_suportados:
            lab.setText("este firmware não suporta (respondeu ERROR)"); W.set_tom(lab, "mu"); return
        atual = self._atual_txt(k)
        if atual is None:
            lab.setText("no aparelho: " + (NI if ITENS[k].ids else "sem leitura")); W.set_tom(lab, "mu"); return
        try: cmd, _l = self._montar(k)
        except (ValueError, KeyError): cmd = False
        if cmd is None: lab.setText(f"no aparelho: {atual} · igual"); W.set_tom(lab, "ok")
        elif cmd is False: lab.setText(f"no aparelho: {atual}"); W.set_tom(lab, "mu")
        else: lab.setText(f"no aparelho: {atual} · vai mudar"); W.set_tom(lab, "wn")

    def _editou(self, k: str) -> None:
        """Quem edita um campo quer gravá-lo: marca o item sozinho (e mostra se difere do aparelho)."""
        if self.chk[k].isEnabled(): self.chk[k].setChecked(True)
        self._atualizar_atual(k)

    def _marcar_nao_suportados(self) -> None:
        """Descobre lendo: se o firmware respondeu só ERROR a um item, ele fica desabilitado e explicado (nada é suposto por modelo)."""
        e = self.jan.estado
        if not e: return
        for k, it in ITENS.items():
            if not it.ids: continue
            nao = set(it.ids) <= e.nao_suportados
            self.chk[k].setEnabled(not nao)
            if nao:
                self.chk[k].setChecked(False)
                self.chk[k].setToolTip("Este firmware respondeu ERROR a este comando: não é suportado aqui.")
                if k in self.res and it.leitura_crua: self.res[k].setText("não suportado neste firmware")
            else: self.chk[k].setToolTip("")
            self._atualizar_atual(k)

    def _preencher(self, k: str) -> None:
        e = self.jan.estado; it = ITENS[k]
        if not e: return
        if it.leitura_crua:
            bruto = e.brutos.get(it.ids[0])
            self.res[k].setText(self.jan.mascara(bruto.replace("\n", " ⏎ ")) if bruto else NI); return
        a, sv = e.apn, e.servidor
        val = {"timer": {"t1": str(e.timer[0]) if e.timer else "", "t2": str(e.timer[1]) if e.timer else ""},
               "dormencia": {"seg": str(e.dormencia) if e.dormencia is not None else ""},
               "apn": {"apn": a.configurado if a else "", "usuario": a.cfg_usuario if a else "", "senha": a.cfg_senha if a else ""},
               "servidor": {"host": sv.host if sv else "", "porta": str(sv.porta) if sv else ""}}.get(k)
        if k == "servidor" and sv: self.w[k]["slot"].setCurrentIndex(min(sv.indice, 1))
        if val:
            for n, t in val.items(): self.w[k][n].setText(t)
        elif k == "fuso" and not e.fuso:
            raw = e.brutos.get("fuso")
            self.res["fuso_raw"].setText("O aparelho respondeu, mas não reconheci o formato: " + self.jan.mascara(raw.replace(chr(10), " ⏎ ")) if raw else ""); self.res["fuso_raw"].setVisible(bool(raw))
        elif k == "fuso" and e.fuso:
            self.res["fuso_raw"].setText(""); self.res["fuso_raw"].hide()
            self.w[k]["ew"].setCurrentText(e.fuso[0]); self.w[k]["h"].setCurrentText(str(e.fuso[1])); self.w[k]["m"].setCurrentText(str(e.fuso[2]))
        elif k == "protocolo" and e.protocolo is not None: self.w[k]["valor"].setCurrentIndex(e.protocolo)
        elif k == "corte" and e.corte_modo in (0, 1): self.w[k]["tipo"].setCurrentIndex(e.corte_modo)
        elif k == "jammer" and e.jammer:
            self.w[k]["estado"].setCurrentIndex(1 if e.jammer[0] == "ON" else 0); self.w[k]["modo"].setCurrentIndex(min(max(e.jammer[1], 0), len(MODOS_JAMMER) - 1))
        elif k == "jamcfg" and e.jamcfg:
            for n, t in zip(("ciclo", "nivel", "pontos"), e.jamcfg): self.w[k][n].setText(str(t))
        elif k == "defense" and e.defense is not None:
            self.w[k]["minutos"].setText(str(e.defense))
        elif k in SIMPLES and SIMPLES[k][0] in e.ajustes:
            x = self.w[k][SIMPLES[k][1]]; v = e.ajustes[SIMPLES[k][0]]
            if isinstance(x, QComboBox):
                i = next((n for n in range(x.count()) if x.itemText(n).startswith(f"{v} — ")), -1)
                if i >= 0: x.setCurrentIndex(i)
            else: x.setText(str(v))

    # ---- definir
    def _txt(self, k: str, n: str) -> str:
        x = self.w[k][n]; return x.text().strip() if isinstance(x, QLineEdit) else x.currentText().split()[0].strip()

    # ---- perfis de operadora e atalhos de fuso
    def _barra_operadora(self) -> QWidget:
        from .. import operadoras as op
        self._op = op
        f = QWidget(); h = QHBoxLayout(f); h.setContentsMargins(0, 0, 0, 4); h.setSpacing(8)
        h.addWidget(rotulo("Operadora", titulo=True))
        self.c_op = QComboBox(); self.c_op.setMinimumWidth(200); h.addWidget(self.c_op)
        b_salvar = QPushButton("Salvar perfil"); b_salvar.setToolTip("Guarda o APN, usuário e senha dos campos abaixo com um nome")
        b_rem = QPushButton("Remover"); b_rem.setToolTip("Apaga o perfil selecionado da lista (não mexe no aparelho)")
        b_rest = QPushButton("Restaurar sugestões"); b_rest.setProperty("link", True)
        for b in (b_salvar, b_rem, b_rest): h.addWidget(b)
        self.l_perfis = rotulo("", mu=True); h.addWidget(self.l_perfis)
        h.addStretch(1)
        self._recarregar_op()
        self.c_op.activated.connect(self._aplicar_op)
        b_salvar.clicked.connect(self._salvar_op); b_rem.clicked.connect(self._remover_op); b_rest.clicked.connect(self._restaurar_op)
        return f

    def _recarregar_op(self, selecionar: str | None = None) -> None:
        self.perfis = self._op.carregar()
        self.c_op.blockSignals(True); self.c_op.clear()
        self.c_op.addItem("— escolha um perfil —")
        for p in self.perfis: self.c_op.addItem(p.nome)
        if selecionar: self.c_op.setCurrentText(selecionar)
        self.c_op.blockSignals(False)
        self.l_perfis.setText(f"{len(self.perfis)} de {self._op.MAXIMO} perfis")

    def _aplicar_op(self, i: int) -> None:
        if i <= 0: return
        p = self.perfis[i - 1]; w = self.w["apn"]
        w["apn"].setText(p.apn); w["usuario"].setText(p.usuario); w["senha"].setText(p.senha)
        self.chk["apn"].setChecked(True)
        self.jan.mostrar_banner(f"Perfil {p.nome} copiado para os campos. Nada foi enviado: clique em Definir marcados.", "inf")

    def _salvar_op(self) -> None:
        from PySide6.QtWidgets import QInputDialog
        w = self.w["apn"]
        atual = self.c_op.currentText() if self.c_op.currentIndex() > 0 else ""
        nome, ok = QInputDialog.getText(self, "Salvar perfil de operadora", "Nome do perfil (use o mesmo nome para substituir):", text=atual)
        if not ok: return
        try: self._op.salvar(self._op.Perfil(nome, w["apn"].text(), w["usuario"].text(), w["senha"].text()))
        except ValueError as ex: W.aviso(self, "Perfil", str(ex)); return
        self._recarregar_op(nome.strip()); self.jan.mostrar_banner(f"Perfil {nome.strip()} salvo.", "inf")

    def _remover_op(self) -> None:
        i = self.c_op.currentIndex()
        if i <= 0: self.jan.mostrar_banner("Escolha o perfil que quer remover.", "wn"); return
        nome = self.perfis[i - 1].nome
        if W.pergunta(self, "Remover perfil", f"Remover o perfil {nome} da lista?\nIsso não altera o aparelho."):
            self._op.remover(nome); self._recarregar_op()

    def _restaurar_op(self) -> None:
        self._op.restaurar(); self._recarregar_op(); self.jan.mostrar_banner("Sugestões restauradas (perfis seus com outros nomes foram mantidos).", "inf")

    def _aplicar_fuso(self, i: int) -> None:
        if i <= 0: return
        _n, ew, h, m = self._op.FUSOS[i - 1]; w = self.w["fuso"]
        w["ew"].setCurrentText(ew); w["h"].setCurrentText(str(h)); w["m"].setCurrentText(str(m)); self.chk["fuso"].setChecked(True)

    def _montar(self, k: str):
        """-> (cmd | None, linhas do resumo). Levanta ValueError se faltar ou for inválido."""
        e = self.jan.estado; T = lambda n: self._txt(k, n)
        de = lambda ant, novo: f"de {ant} para {novo}" if ant not in (None, "") else f"para {novo}"
        if k == "reset": return montar_escrita("reiniciar"), ["Reiniciar o aparelho (a USB cai por ~30 s)."]
        if k == "timer":
            if not T("t1") or not T("t2"): raise ValueError("Preencha os dois intervalos.")
            if e and e.timer and (T("t1"), T("t2")) == (str(e.timer[0]), str(e.timer[1])): return None, ["Os intervalos já estão assim no aparelho."]
            return montar_escrita("timer", t1=T("t1"), t2=T("t2")), [f"Ignição ligada: {T('t1')} s" + (f" (era {e.timer[0]} s)" if e and e.timer else ""), f"Ignição desligada: {T('t2')} s" + (f" (era {e.timer[1]} s)" if e and e.timer else "")]
        if k == "dormencia":
            if not T("seg"): raise ValueError("Preencha o intervalo da dormência.")
            if e and e.dormencia is not None and str(e.dormencia) == T("seg"): return None, ["A dormência já está assim."]
            return montar_escrita("dormencia", seg=T("seg")), [f"Intervalo na dormência {de(e.dormencia if e else None, T('seg') + ' s')}"]
        if k == "apn":
            if not T("apn"): raise ValueError("Preencha o APN da operadora.")
            a = e.apn if e else None
            if a and (T("apn"), T("usuario"), T("senha")) == (a.configurado, a.cfg_usuario, a.cfg_senha): return None, ["O APN já está assim."]
            return montar_escrita("apn", apn=T("apn"), usuario=T("usuario"), senha=T("senha")), [f"APN {de(a.configurado if a else None, T('apn'))}", "O aparelho vai reiniciar (~30 s)."]
        if k == "servidor":
            if not T("host") or not T("porta"): raise ValueError("Preencha o servidor e a porta.")
            s = e.servidor if e else None
            slot = self.w[k]["slot"].currentIndex()
            if s and s.indice == slot and (T("host"), T("porta")) == (s.host, str(s.porta)): return None, ["O servidor já está assim."]
            m = self.jan.m_host
            ant = m(s.host) + ":" + str(s.porta) if s and s.indice == slot else None
            return montar_escrita("servidor", indice=slot, host=T("host"), porta=T("porta"), flag=s.flag if s else 0), [f"Servidor {slot + 1} {de(ant, m(T('host')) + ':' + T('porta'))}", "O aparelho vai reiniciar (~30 s)."]
        if k == "fuso":
            novo = (T("ew"), int(T("h")), int(T("m")))
            if e and e.fuso == novo: return None, ["O fuso já está assim."]
            return montar_escrita("fuso", ew=T("ew"), h=T("h"), m=T("m")), [f"Fuso GMT {de('%s %d %d' % e.fuso if e and e.fuso else None, '%s %d %d' % novo)}", "O aparelho vai reiniciar (~30 s)."]
        if k == "protocolo":
            n = int(T("valor"))
            if e and e.protocolo == n: return None, ["O protocolo já está assim."]
            return montar_escrita("protocolo", valor=n), [f"Protocolo {de(e.protocolo if e else None, self.w[k]['valor'].currentText())}"]
        if k == "corte":
            n = int(T("tipo")); nomes = {0: "só abaixo de 20 km/h", 1: "na hora"}
            if e and e.corte_modo == n: return None, ["O modo de corte já está assim."]
            return montar_escrita("corte_modo", tipo=n), [f"Modo de corte do relé {de(nomes.get(e.corte_modo) if e else None, nomes[n])}", "Muda quando o veículo é bloqueado." + (" Valor 1: o relé corta imediatamente, em qualquer velocidade." if n == 1 else " Valor 0: só corta abaixo de 20 km/h.")]
        if k == "jammer":
            est, modo = T("estado"), int(T("modo")); atual = e.jammer if e else None
            nome = lambda j: f"{'ligado' if j[0] == 'ON' else 'desligado'}" + (f", {MODOS_JAMMER.get(j[1], 'modo ' + str(j[1]))}" if j[0] == "ON" else "")
            novo = (est, modo if est == "ON" else (atual[1] if atual else 0))
            if atual and atual[0] == est and (est == "OFF" or atual[1] == modo): return None, ["O anti-jammer já está assim."]
            cmd = montar_escrita("anti_jammer", modo=modo) if est == "ON" else montar_escrita("anti_jammer_off")
            return cmd, [f"Anti-jammer {de(nome(atual) if atual else None, nome(novo))}", "Confira depois com Ler marcados."]
        if k in SIMPLES:
            cid, campo = SIMPLES[k]; novo = T(campo)
            if not novo: raise ValueError(f"{ITENS[k].titulo}: preencha o valor.")
            ant = e.ajustes.get(cid) if e else None
            if ant is not None and str(ant) == novo: return None, [f"{ITENS[k].titulo} já está assim."]
            linhas = [f"{ITENS[k].titulo} {de(str(ant) if ant is not None else None, novo)}"]
            if (k, novo) in AVISOS_AJUSTE: linhas.append(AVISOS_AJUSTE[(k, novo)])
            return montar_escrita(cid, **{campo: novo}), linhas
        if k == "jamcfg":
            if not (T("ciclo") and T("nivel") and T("pontos")): raise ValueError("Ajustes de detecção: preencha os três campos.")
            novo = (T("ciclo"), T("nivel"), T("pontos"))
            if e and e.jamcfg and novo == tuple(str(x) for x in e.jamcfg): return None, ["Os ajustes de detecção já estão assim."]
            ant = f"{e.jamcfg[0]} / {e.jamcfg[1]} / {e.jamcfg[2]}" if e and e.jamcfg else None
            return montar_escrita("jamcfg", ciclo=novo[0], nivel=novo[1], pontos=novo[2]), [f"Ajustes de detecção do anti-jammer {de(ant, ' / '.join(novo))}", "Padrão de fábrica: 30 / 17 / 5."]
        if k == "defense":
            if not T("minutos"): raise ValueError("Defesa: preencha o tempo.")
            if e and e.defense is not None and str(e.defense) == T("minutos"): return None, ["O tempo de defesa já está assim."]
            return montar_escrita("defense", minutos=T("minutos")), [f"Tempo até o modo defesa {de(str(e.defense) if e and e.defense is not None else None, T('minutos'))}"]
        if k == "heartbeat":
            if not (T("hb1") and T("hb2")): raise ValueError("Heartbeat: preencha os dois parâmetros.")
            return montar_escrita("heartbeat", t1=T("hb1"), t2=T("hb2")), [f"Heartbeat {T('hb1')} / {T('hb2')} (comando não confirmado)"]
        raise ValueError("Este item é somente leitura.")

    def _definir(self) -> None:
        j = self.jan
        marcados = [i for i in self._itens_todos() if self.chk[i.chave].isChecked()]
        if not marcados: j.mostrar_banner("Marque os itens que quer gravar.", "wn"); return
        ignorados = [i.titulo for i in marcados if not i.grava]
        cmds: list[tuple[str, bool]] = []; resumo: list[str] = []; conferir: list[str] = []
        for it in [i for i in marcados if i.grava]:
            try: cmd, linhas = self._montar(it.chave)
            except (ValueError, KeyError) as ex: W.aviso(self, it.titulo, str(ex)); return
            if cmd is None: resumo += [f"{it.titulo}: " + linhas[0]]; continue
            cmds.append((cmd, it.reinicia)); resumo += [f"{it.titulo}:"] + ["   " + x for x in linhas]
            if self.conferir.isChecked(): conferir += it.ids
        if not cmds:
            j.mostrar_banner(" · ".join(resumo) or "Nada a gravar.", "inf"); return
        cmds.sort(key=lambda x: (x[1], "RESET" in x[0]))   # o que reinicia vai por último; RESET por último de todos
        if ignorados: resumo.append("Ignorados (somente leitura): " + ", ".join(ignorados))
        desc = ""
        if len(cmds) > 1:
            desc = f"Lote de {len(cmds)} comandos, enviados em sequência. " + ("O aparelho reinicia uma vez no fim (~30 s) e o app reconecta." if any(r for _c, r in cmds) else "")
        j.confirmar_e_gravar([c for c, _ in cmds], f"Gravar {len(cmds)} itens no aparelho" if len(cmds) > 1 else "Gravar no aparelho", desc, resumo, list(dict.fromkeys(conferir)))

    def atualizar(self) -> None:
        if not self.jan.conectado: self._preencheu = False

    def ao_tema(self) -> None:
        pass
