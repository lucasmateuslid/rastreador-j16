"""Geral: situação do aparelho em poucas linhas, o que fazer agora e a identidade. Sem detalhe técnico."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .. import iccid as iccid_mod
from .. import saude
from ..catalogo import POR_ID
from . import widgets as W
from .portas_painel import PortasPainel
from .widgets import NI, Cartao, FaixaLampadas, GradeResponsiva, icone_label, preencher_grade, rotulo

PILL = {"confirmado": "ok", "confirmado neste aparelho": "ok", "inferido": "wn", "incerto": "inf"}


def selo(cid: str):
    return (POR_ID[cid].selo.split()[0], PILL.get(POR_ID[cid].selo, "mu"))


class PaginaVisao(QScrollArea):
    def __init__(self, jan) -> None:
        super().__init__()
        self.jan = jan
        self.setWidgetResizable(True); self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        w = QWidget(objectName="raiz"); self.setWidget(w)
        v = QVBoxLayout(w); v.setContentsMargins(12, 12, 12, 12); v.setSpacing(10)
        # luzes de status: verde funciona, vermelho falhou, amarelo atenção, cinza o aparelho não informou
        self.c_saude = Cartao("O que está funcionando agora", "ok")
        self.faixa = FaixaLampadas(3); self.c_saude.corpo.addWidget(self.faixa)
        self.faixa.definir(saude.sem_leitura()); v.addWidget(self.c_saude)
        self.grade = GradeResponsiva(420, 10, max_cols=2); v.addWidget(self.grade)

        # situação + o que fazer
        self.c_fazer = Cartao("O que fazer agora", "warn")
        self.vered = rotulo("", titulo=True); self.vered.setWordWrap(True); self.c_fazer.corpo.addWidget(self.vered)
        self.lista = QVBoxLayout(); self.lista.setSpacing(8); self.c_fazer.corpo.addLayout(self.lista)
        self.grade.adicionar(self.c_fazer)

        # identidade
        self.c_id = Cartao("Identidade e configuração atual", "list")
        self.g_id = W.QGridLayout(); self.c_id.corpo.addLayout(self.g_id)
        self.grade.adicionar(self.c_id)

        # modem AT (SimCom/Quectel sem firmware J16): identidade e linha lidas só por consulta
        self.c_modem = Cartao("Modem encontrado", "cpu")
        self.g_modem = W.QGridLayout(); self.c_modem.corpo.addLayout(self.g_modem)
        self.grade.adicionar(self.c_modem)

        # rastreador ATYS (J16 com módulo SimCom): protocolo binário, só leitura
        self.c_atys = Cartao("Rastreador encontrado (protocolo ATYS)", "cpu")
        self.g_atys = W.QGridLayout(); self.c_atys.corpo.addLayout(self.g_atys)
        self.grade.adicionar(self.c_atys)

        # como conectar (só sem aparelho)
        self.c_conectar = Cartao("Como conectar", "plug")
        for i, (t, d) in enumerate([("Plugue o aparelho", "Use um cabo USB de dados e espere cerca de 30 s para ele ligar."),
                                    ("Clique em Conectar", "O app testa cada porta USB e escolhe a do J16 sozinho."),
                                    ("Se não achar", "Escolha a porta na lista abaixo e clique em Usar porta selecionada.")], 1):
            self.c_conectar.corpo.addWidget(rotulo(f"{i}. {t}", titulo=True)); l = rotulo(d, mu=True); l.setWordWrap(True); self.c_conectar.corpo.addWidget(l)
        self.motivo = rotulo("", tom="wn"); self.motivo.setWordWrap(True); self.c_conectar.corpo.addWidget(self.motivo)
        self.portas = PortasPainel(jan); self.c_conectar.corpo.addWidget(self.portas)
        v.addWidget(self.c_conectar); v.addStretch(1)

    def _fazer(self, itens: list) -> None:
        W.limpar(self.lista)
        for tom, titulo, det, acao, dest in itens:
            linha = QWidget(); h = QHBoxLayout(linha); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(10)
            h.addWidget(icone_label({"ok": "ok", "wn": "warn", "bad": "bad"}.get(tom, "info"), tom, 18), 0, Qt.AlignmentFlag.AlignTop)
            c = QVBoxLayout(); c.setSpacing(0); c.addWidget(rotulo(titulo, titulo=True)); d = rotulo(det, mu=True); d.setWordWrap(True); c.addWidget(d); h.addLayout(c, 1)
            if acao and dest:
                b = QPushButton(acao); b.clicked.connect(lambda _=False, d=dest: self.jan.ir(d[0], d[1])); h.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
            self.lista.addWidget(linha)

    def _atualizar_modem(self) -> None:
        j = self.jan; L = j.linha
        self.c_fazer.setVisible(True); self.c_id.setVisible(False); self.c_modem.setVisible(True)
        if not L:
            self.vered.setText("Modem conectado: clique em Ler tudo."); self._fazer([]); preencher_grade(self.g_modem, [("Sem leitura", "Use Ler tudo.", None)]); return
        self.vered.setText(f"{L.modelo or 'Modem'}: nenhuma porta respondeu ao protocolo J16, então a configuração do J16 não se aplica. Mostro só o que o modem informa.")
        W.set_tom(self.vered, "wn")
        sem = lambda v: v if v else NI
        chip = {"READY": ("ok", "Chip pronto", "O chip foi reconhecido e está liberado (sem PIN)."), "SIM PIN": ("bad", "Chip pede PIN", "Desative o PIN do chip antes de usar.")}.get(L.pin or "")
        itens = [(*chip, None, None) if chip else ("wn", "Chip não informado", "O modem não respondeu sobre o chip.", None, None)]
        reg = L.registrado
        itens.append(("ok" if reg else "bad" if reg is False else "wn", "Registrado na rede" if reg else "Sem registro na rede" if reg is False else "Registro não informado",
                      ("Em roaming." if L.em_roaming else "Rede própria.") if reg else "Confira antena, chip e cobertura.", None, None))
        q = L.qualidade
        itens.append(("ok" if q in ("ótimo", "bom") else "wn" if q else "wn", f"Sinal {q}" if q else "Sinal não informado",
                      f"{L.csq} de 31 (cerca de {L.rssi_dbm} dBm)" if q else "O modem não soube medir agora.", None, None))
        itens.append(("ok" if L.ip else "wn", "Dados com endereço IP" if L.ip else "Sem endereço IP", "A linha de dados está ativa." if L.ip else "A conexão de dados não está ativa agora.", None, None))
        self._fazer(itens)
        op = " · ".join(x for x in (L.operadora, L.spn and f"chip: {L.spn}") if x)
        rede = " ".join(x for x in (L.tecnologia, f"banda {L.banda}" if L.banda else None) if x)
        info = iccid_mod.decodificar(L.iccid).resumo if L.iccid else None
        preencher_grade(self.g_modem, [
            ("Fabricante / modelo", sem(" ".join(x for x in (L.fabricante, L.modelo) if x)), None), ("Firmware do modem", sem(L.revisao), None),
            ("IMEI", j.m_imei(L.imei), None), ("ICCID do chip", sem(L.iccid), None), ("O que o ICCID revela", sem(info), None),
            ("Operadora", sem(op), None), ("Rede", sem(rede), None), ("APN em uso", sem(L.apn), None),
            ("Endereço IP", j.m_host(L.ip) if L.ip else NI, None)])

    def _atualizar_atys(self) -> None:
        j = self.jan; A = j.atys; m = A.monitor if A else None
        self.c_fazer.setVisible(True); self.c_id.setVisible(False); self.c_modem.setVisible(False); self.c_atys.setVisible(True)
        if not A:
            self.vered.setText("Rastreador conectado: clique em Ler tudo."); self._fazer([]); preencher_grade(self.g_atys, [("Sem leitura", "Use Ler tudo.", None)]); return
        self.vered.setText("Este J16 usa o módulo SimCom e fala o protocolo ATYS (binário), não o de texto do J16 Quectel. "
                           "O app mostra o que ele informa; gravação e testes ficam desligados até esse protocolo ser confirmado.")
        W.set_tom(self.vered, "wn")
        itens = []
        if m is None:
            itens.append(("wn", "Monitor sem resposta", "O rastreador respondeu às consultas, mas não ao quadro de monitor. Tente Ler tudo de novo.", None, None))
        else:
            itens.append(("ok" if m.sim else "bad", "Chip presente" if m.sim else "Sem chip", "O rastreador reconhece o SIM." if m.sim else "Insira um SIM com plano de dados.", None, None))
            itens.append(("ok" if m.registrado else "bad", "Registrado na rede" if m.registrado else "Sem registro na rede", m.estado, None, None))
            q = m.csq
            itens.append(("ok" if q is not None and q >= 15 else "wn", f"Sinal {q} de 31" if q is not None else "Sinal não informado",
                          "Boa cobertura." if q is not None and q >= 15 else "Cobertura fraca ou não medida.", None, None))
            itens.append(("ok" if m.energia_externa else "wn", "Alimentação externa ligada" if m.energia_externa else "Funcionando só na bateria",
                          f"Bateria interna {m.bateria_v:.2f} V".replace(".", ",") if m.bateria_v else "Tensão da bateria não informada.", None, None))
        self._fazer(itens)
        sem = lambda v: v if v else NI
        hh = lambda seg: f"{seg // 3600} h {seg % 3600 // 60} min"
        linhas = [("IMEI", j.m_imei(A.imei), None), ("Firmware (SOFTVERSION)", sem(A.versao), None), ("APN gravado", sem(A.apn), None),
                  ("Servidor", f"{j.m_host(A.servidor_ip)}:{A.servidor_porta}" if A.servidor_ip and A.servidor_porta is not None else NI, None),
                  ("Intervalo de envio (FREQ)", f"{A.frequencia_s} s" if A.frequencia_s is not None else NI, None)]
        if m is not None:
            linhas += [("Estado interno", m.estado, None), ("Ligado há", hh(m.tempo_ligado_s), None), ("Odômetro", f"{m.odometro_km:.1f} km".replace(".", ","), None)]
        preencher_grade(self.g_atys, linhas)

    def _lampadas(self) -> list:
        j = self.jan
        if not j.conectado: return saude.sem_leitura()
        if j.modo == "atys" and j.atys: return saude.lampadas_atys(j.atys)
        if j.modo == "modem_at" and j.linha: return saude.lampadas_modem(j.linha)
        if j.modo == "j16" and j.estado: return saude.lampadas_j16(j.estado)
        return saude.sem_leitura()

    def atualizar(self) -> None:
        j = self.jan; e = j.estado
        self.faixa.definir(self._lampadas())
        self.c_atys.setVisible(False)
        if j.modo == "atys" and j.conectado:
            self.c_conectar.setVisible(False); self._atualizar_atys(); return
        if j.modo == "modem_at" and j.conectado:
            self.c_conectar.setVisible(False); self._atualizar_modem(); return
        self.c_modem.setVisible(False); self.c_id.setVisible(True)
        self.c_conectar.setVisible(not j.conectado)
        self.motivo.setText(("Última tentativa: " + j.motivo) if j.motivo else "")
        if not e:
            self.vered.setText("Aparelho conectado: clique em Ler tudo." if j.conectado else "Nenhum aparelho conectado.")
            self._fazer([]); preencher_grade(self.g_id, [("Sem leitura", "Conecte o aparelho e use Ler tudo.", None)]); return
        itens = j.diagnosticos(); ruins = [i for i in itens if i[0] == "bad"]; avisos = [i for i in itens if i[0] == "wn"]
        if ruins: self.vered.setText(f"Precisa de atenção: {len(ruins)} problema(s), {len(avisos)} aviso(s)."); W.set_tom(self.vered, "bad")
        elif avisos: self.vered.setText(f"Funcionando, com {len(avisos)} aviso(s)."); W.set_tom(self.vered, "wn")
        else: self.vered.setText("Tudo certo nesta leitura."); W.set_tom(self.vered, "ok")
        self._fazer(itens)
        a = e.apn; porta = j.sondas[0].porta if j.sondas else None
        info = iccid_mod.decodificar(e.iccid).resumo if e.chip_lido and e.iccid else "sem chip lido"
        proto = {0: "GT06 (GT06SEL=0)", 1: "v1.8 (GT06SEL=1)", 2: "v3 (GT06SEL=2)"}.get(e.protocolo, NI) if e.protocolo is not None else "não suportado neste firmware" if "protocolo" in e.nao_suportados else NI
        preencher_grade(self.g_id, [
            ("IMEI", j.m_imei(e.imei), selo("imei")), ("Firmware", e.versao or NI, selo("versao")),
            ("ICCID do chip", (e.iccid if e.chip_lido else "sem chip (ICCID:-1)") if e.chip_lido is not None else NI, selo("iccid")),
            ("O que o ICCID revela", info, None),
            ("APN gravado", f"{a.configurado or NI} · {a.cfg_usuario or '—'} / {'•••' if j.ocultar else a.cfg_senha or '—'}" if a else NI, selo("apn")),
            ("Servidor", f"{j.m_host(e.servidor.host)}:{e.servidor.porta}" if e.servidor else NI, selo("servidor")),
            ("Protocolo", proto, selo("protocolo") if e.protocolo is not None else None),
            ("Intervalos de envio", f"{e.timer[0]} s ligada · {e.timer[1]} s desligada" if e.timer else NI, selo("timer"))])
