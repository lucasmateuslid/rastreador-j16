"""Trabalhador com enlace falso: ordem, só leitura, escrita barrada sem confirmação, estados da conexão."""
import threading
import time
import os
os.environ.setdefault("RASTREADOR_SEM_REGISTRO", "1")      # testes nunca escrevem no registro real do usuário
import unittest

try:
    from PySide6.QtCore import QCoreApplication, Qt
    from rastreador.gui.trabalhador import Trabalhador
    TEM_QT = True
except ImportError:  # pragma: no cover
    TEM_QT = False

from rastreador import demo, safety


@unittest.skipUnless(TEM_QT, "PySide6 não instalado")
class TrabalhadorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def esperar(self, ev, tempo=5.0):
        """Os sinais chegam pela fila de eventos da thread principal: é preciso bombeá-la."""
        import time
        fim = time.time() + tempo
        while time.time() < fim and not ev.is_set():
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        return ev.is_set()

    def novo(self):
        t = Trabalhador(demo.EnlaceDemo)
        self.estados, self.conex, self.resp, self.avisos = [], [], [], []
        self.pronto = threading.Event()
        t.estado.connect(lambda e: (self.estados.append(e), self.pronto.set()))
        t.conexao.connect(lambda s, d: self.conex.append(s))
        t.resposta.connect(lambda c, l: self.resp.append(c))
        t.aviso.connect(self.avisos.append)
        t.iniciar()
        return t

    def test_varrer_conecta_e_le_somente_leitura(self):
        t = self.novo()
        t.pedir("varrer")
        self.assertTrue(self.esperar(self.pronto))
        self.assertIn("conectado", self.conex)
        e = self.estados[0]
        self.assertEqual(e.imei, "111111111111119")
        self.assertTrue(all(safety.classificar(c).nivel == safety.LEITURA for c in t._enlace.enviados))
        t.parar()

    def test_escrita_sem_confirmacao_e_barrada(self):
        t = self.novo()
        t.pedir("varrer"); self.assertTrue(self.esperar(self.pronto))
        enlace = t._enlace
        self.pronto.clear()
        t.pedir("enviar", "AT^GT_CM=RELAY,1#", False)
        t.pedir("enviar", "AT+CFUN=0", False)
        t.pedir("ler")                      # o "ler" depois prova que as duas já foram processadas
        self.assertTrue(self.esperar(self.pronto))
        t.parar(); self.app.processEvents()
        self.assertFalse(any("RELAY" in c or "CFUN" in c for c in enlace.enviados))
        self.assertEqual(sum("Bloqueado" in a for a in self.avisos), 2)
        self.assertEqual(self.resp, [])

    def test_gravar_nao_rele_nada_sozinho(self):
        import tempfile, os
        os.environ["RASTREADOR_DADOS"] = tempfile.mkdtemp()
        t = self.novo()
        t.pedir("varrer"); self.assertTrue(self.esperar(self.pronto))
        enlace = t._enlace
        self.pronto.clear(); n0 = len(self.estados)
        t.pedir("gravar", ["AT^GT_CM=TIMER,50,3600#"], False, [])
        fim = threading.Event(); t.ocupado.connect(lambda o: None if o else fim.set())
        t.pedir("enviar", "AT^GT_CM=STATUS#", False)
        self.esperar(fim, 3)
        self.assertEqual(enlace.enviados[-2:], ["AT^GT_CM=TIMER,50,3600#", "AT^GT_CM=STATUS#"])   # nada de 8 leituras no meio
        self.assertEqual(len(self.estados), n0)                                                     # nenhuma releitura automática
        self.assertIn("AT^GT_CM=TIMER,50,3600#", self.resp)
        t.parar()

    def test_ler_campos_le_so_o_pedido_e_nao_polui_o_log(self):
        t = self.novo(); eventos = []
        t.evento.connect(eventos.append)
        t.pedir("varrer"); self.assertTrue(self.esperar(self.pronto))
        self.pronto.clear(); eventos.clear(); enlace = t._enlace; antes = len(enlace.enviados)
        t.pedir("ler_campos", ["timer"])
        self.assertTrue(self.esperar(self.pronto))
        self.assertEqual(enlace.enviados[antes:], ["AT^GT_CM=TIMER#"])
        self.assertEqual([e for e in eventos if e.tipo in ("tx", "rx")], [])   # leitura interna: silenciosa
        t.parar()

    def test_gravar_faz_backup_e_conferencia_opcional(self):
        import tempfile, os
        os.environ["RASTREADOR_DADOS"] = tempfile.mkdtemp()
        t = self.novo()
        t.pedir("varrer"); self.assertTrue(self.esperar(self.pronto))
        self.pronto.clear()
        t.pedir("gravar", ["AT^GT_CM=TIMER,50,3600#"], False, ["timer"])
        self.assertTrue(self.esperar(self.pronto))
        import glob
        self.assertTrue(glob.glob(os.environ["RASTREADOR_DADOS"] + "/backups/*/*.json"))
        self.assertIn("AT^GT_CM=TIMER,50,3600#", self.resp)
        t.parar()


@unittest.skipUnless(TEM_QT, "PySide6 não instalado")
class TesteDeGravacao(TrabalhadorTest):
    def test_timer_grava_confere_e_restaura(self):
        import tempfile, os
        os.environ["RASTREADOR_DADOS"] = tempfile.mkdtemp()
        t = self.novo(); res = []
        t.teste.connect(lambda k, ok, x: res.append((k, ok, x)))
        t.pedir("varrer"); self.assertTrue(self.esperar(self.pronto))
        enlace = t._enlace; antes = len(enlace.enviados)
        fim = threading.Event(); t.teste.connect(lambda *_: fim.set())
        t.pedir("teste_timer")
        self.assertTrue(self.esperar(fim))
        escritas = [c for c in enlace.enviados[antes:] if "TIMER," in c]
        self.assertEqual(escritas, ["AT^GT_CM=TIMER,50,3600#", "AT^GT_CM=TIMER,45,3600#"])      # muda +5 s e SEMPRE volta
        self.assertEqual(res[0][:2], ("timer", True))
        self.assertEqual(enlace.resp["AT^GT_CM=TIMER#"], ["TIMER:45,3600"])
        t.parar()

    test_varrer_conecta_e_le_somente_leitura = test_escrita_sem_confirmacao_e_barrada = None
    test_gravar_nao_rele_nada_sozinho = test_ler_campos_le_so_o_pedido_e_nao_polui_o_log = test_gravar_faz_backup_e_conferencia_opcional = None


@unittest.skipUnless(TEM_QT, "PySide6 não instalado")
class JanelaNaoLeSozinha(unittest.TestCase):
    def test_trocar_de_pagina_nao_envia_nada(self):
        import os, time
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PySide6.QtWidgets import QApplication
        from rastreador.gui.janela import Janela
        app = QApplication.instance() or QApplication([])
        t = Trabalhador(demo.EnlaceDemo); t.iniciar()
        jan = Janela(t, demo=True); jan.show()
        t.pedir("varrer")
        fim = time.time() + 8
        while time.time() < fim and jan.estado is None:
            app.processEvents(); time.sleep(0.01)
        self.assertIsNotNone(jan.estado)
        enlace = t._enlace; n = len(enlace.enviados)
        for chave in ("analise", "config", "testes", "avancado", "visao"):
            jan.ir(chave); app.processEvents()
        jan.paginas["config"].abas.setCurrentIndex(1); jan.aplicar_tema("dark"); app.processEvents(); time.sleep(0.3); app.processEvents()
        self.assertEqual(len(enlace.enviados), n)             # navegar, mudar aba ou tema nunca lê o aparelho
        # os campos digitados não são sobrescritos por uma releitura de outro assunto
        w = jan.paginas["config"].w["apn"]["apn"]; w.setText("meu.apn")
        t.pedir("ler_campos", ["timer"]); time.sleep(0.5); app.processEvents()
        self.assertEqual(w.text(), "meu.apn")
        jan.close()


@unittest.skipUnless(TEM_QT, "PySide6 não instalado")
class LoteDeGravacao(TrabalhadorTest):
    test_varrer_conecta_e_le_somente_leitura = test_escrita_sem_confirmacao_e_barrada = None
    test_gravar_nao_rele_nada_sozinho = test_ler_campos_le_so_o_pedido_e_nao_polui_o_log = test_gravar_faz_backup_e_conferencia_opcional = None

    def test_lote_com_varios_que_reiniciam_manda_tudo_e_reconecta_uma_vez(self):
        import tempfile, os
        os.environ["RASTREADOR_DADOS"] = tempfile.mkdtemp()
        t = self.novo()
        t.pedir("varrer"); self.assertTrue(self.esperar(self.pronto))
        enlace = t._enlace; antes = len(enlace.enviados)
        lote = ["AT^GT_CM=TIMER,50,3600#", "AT^GT_CM=APN,a.b,u,s#", "AT^GT_CM=SERVER,0,x.y,5023,0#", "AT^GT_CM=GMT,W,3,0#"]
        n0 = self.conex.count("conectado")
        fim = threading.Event(); t.ocupado.connect(lambda o: None if o else fim.set())
        self.avisos.clear()
        t.pedir("gravar", lote, True, [])
        self.assertTrue(self.esperar(fim, 15))
        self.assertEqual([c for c in enlace.enviados[antes:] if "GT_CM=" in c][:4], lote)     # os 4 chegaram, na ordem
        self.assertIn("reiniciando", self.conex)
        self.assertEqual(self.conex.count("conectado"), n0 + 1)                              # uma reconexão só
        self.assertTrue(any("Lote enviado: 4" in a for a in self.avisos))
        t.parar()


@unittest.skipUnless(TEM_QT, "PySide6 não instalado")
class CartoesNaoSeSobrepoem(unittest.TestCase):
    def test_altura_acompanha_o_conteudo_ao_expandir(self):
        import os, time
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PySide6.QtWidgets import QApplication
        from rastreador.gui.janela import Janela
        app = QApplication.instance() or QApplication([])
        antigo = dict(demo.EnlaceDemo.RESP)
        demo.EnlaceDemo.RESP["AT^GT_CM=STATUS#"] = ["Charging;GPRS:Link Up;NW Signal Level:middle;PPP_STATE:1;GPS:UNFIXED,SVS Used in fix:10,ACC:OFF;Defense:OFF;"]
        try:
            t = Trabalhador(demo.EnlaceDemo); t.iniciar()
            jan = Janela(t, demo=True); jan.resize(1500, 800); jan.show(); t.pedir("varrer")
            fim = time.time() + 8
            while time.time() < fim and jan.estado is None:
                app.processEvents(); time.sleep(0.01)
            jan.ir("analise")
            for sec in jan.paginas["analise"].s.values():
                sec.btn.click()
                for _ in range(10): app.processEvents(); time.sleep(0.01)
            t.pedir("ler_campos", ["status"])
            for _ in range(30): app.processEvents(); time.sleep(0.01)
            for k, sec in jan.paginas["analise"].s.items():
                self.assertGreaterEqual(sec.height(), sec.minimumSizeHint().height(), k)
            jan.close(); t.parar()
        finally:
            demo.EnlaceDemo.RESP.clear(); demo.EnlaceDemo.RESP.update(antigo)


class ModoModemAT(unittest.TestCase):
    """Um modem que só fala AT (SIMCom/Quectel sem firmware J16) é lido por consulta; abas de configuração do J16 ficam indisponíveis."""

    def test_modem_lido_e_abas_desativadas(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from rastreador import demo, safety
        from rastreador.gui.janela import Janela
        from rastreador.gui.trabalhador import Trabalhador
        app = QApplication.instance() or QApplication([])
        t = Trabalhador(demo.EnlaceDemoModem); t.iniciar()
        j = Janela(t, demo=True)
        try:
            j.conectar_auto()
            for _ in range(80):
                app.processEvents(); time.sleep(0.05)
                if j.linha is not None: break
            self.assertIsNotNone(j.linha)
            self.assertEqual(j.modo, "modem_at")
            self.assertEqual(j.linha.modelo, "A7665SA-LNXV")
            for k in ("analise", "config", "testes"):
                self.assertFalse(j.abas.isTabEnabled(j.abas.indexOf(j.paginas[k])), k)
            enlace = t._enlace
            for c in enlace.enviados:
                self.assertEqual(safety.classificar(c).nivel, safety.LEITURA, c)
            j.ir("config"); self.assertIs(j.abas.currentWidget(), j.paginas["visao"])
            n = len(enlace.enviados)                               # trocar de página não lê nada
            for k in j.paginas: j.ir(k); app.processEvents()
            self.assertEqual(len(enlace.enviados), n)
            t.pedir("desconectar")
            for _ in range(60):
                app.processEvents(); time.sleep(0.05)
                if j.modo == "j16": break
            self.assertEqual(j.modo, "j16")
            self.assertTrue(j.abas.isTabEnabled(j.abas.indexOf(j.paginas["config"])))
        finally:
            t.parar(); j.close()


class JVacilandoNaoViraModem(unittest.TestCase):
    """EG915U: o AT do modem responde em segundos, o app J16 só ~30 s depois. Não pode cair em 'modem AT'."""

    def _varrer(self, sondas):
        from unittest import mock
        from rastreador import deteccao
        from rastreador.transport import Enlace
        t = Trabalhador(Enlace)
        modos, conexoes = [], []
        t.modo.connect(modos.append, Qt.ConnectionType.DirectConnection)
        t.conexao.connect(lambda e, d: conexoes.append((e, d)), Qt.ConnectionType.DirectConnection)
        with mock.patch.object(deteccao, "varrer", return_value=sondas), mock.patch("time.sleep"):
            t._job_varrer()
        return modos, conexoes

    def test_quectel_com_so_at_espera_o_app(self):
        from rastreador import deteccao, ports
        quectel = ports.Porta("/dev/ttyUSB0", "2c7c", "0901", 2, "Quectel", "AT")
        modos, conexoes = self._varrer([deteccao.Sonda(quectel, "at")])
        self.assertEqual(modos, [])
        self.assertEqual(conexoes[-1][0], "desconectado")
        self.assertIn("ainda não", conexoes[-1][1])

    def test_diag_conhecida_nao_e_sondada(self):
        from rastreador import deteccao, ports
        diag = ports.Porta("/dev/ttyUSB0", "1e0e", "9011", 2, "SIMCom", "diag", dica="diag")
        s = deteccao.varrer([diag])
        self.assertEqual(s[0].papel, "diag")

    def test_resposta_real_do_j16_e_texto_limpo(self):
        from rastreador import deteccao
        self.assertTrue(deteccao.texto_limpo(b"APN:,,; SET APN:apn.exemplo,usuario,senha;IPv4\r\n"))


class LoteNaInterface(unittest.TestCase):
    def _janela(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from rastreador.gui.janela import Janela
        app = QApplication.instance() or QApplication([])
        t = Trabalhador(demo.EnlaceDemo); t.iniciar()
        return app, t, Janela(t, demo=True)

    def _esperar(self, app, cond, n=120):
        for _ in range(n):
            app.processEvents(); time.sleep(0.05)
            if cond(): return True
        return False

    def test_le_e_grava_modelo_e_confere(self):
        app, t, j = self._janela()
        try:
            j.conectar_auto()
            pl = j.paginas["lote"]
            self.assertTrue(self._esperar(app, lambda: len(pl.tabela.linhas) == 1))
            self.assertEqual(pl.tabela.linhas[0].situacao, "lido")            # ainda sem modelo
            pl.marcas["timer"].setChecked(True)
            pl.entradas[("timer", "t1")].setText("50"); pl._mudou("timer", True)
            self.assertEqual(pl.modelo.campos["timer"], {"t1": "50", "t2": "7200"})
            j.atualizar_tudo()
            self.assertTrue(pl.b_gravar.isEnabled())
            enlace = t._enlace; antes = len(enlace.enviados)
            pl.k_semperguntar.setChecked(True); pl._gravar()                  # sem janela de confirmação
            self.assertEqual(pl.tabela.linhas[0].situacao, "gravando")
            self.assertTrue(self._esperar(app, lambda: pl.tabela.linhas[0].situacao != "gravando"))
            self.assertEqual(pl.tabela.linhas[0].situacao, "conferido", pl.tabela.linhas[0].obs)
            enviados = enlace.enviados[antes:]
            self.assertIn("AT^GT_CM=TIMER,50,7200#", enviados)
            from rastreador import safety
            for c in enviados:                                                # só o comando do modelo é de escrita
                if safety.classificar(c).exige_confirmacao: self.assertEqual(c, "AT^GT_CM=TIMER,50,7200#")
            self.assertEqual(len(pl.tabela.linhas), 1)                        # mesmo IMEI = mesma linha
        finally:
            t.parar(); j.close()

    def test_navegar_nao_le_nada_e_modelo_invalido_bloqueia(self):
        app, t, j = self._janela()
        try:
            j.conectar_auto(); pl = j.paginas["lote"]
            self.assertTrue(self._esperar(app, lambda: j.estado is not None))
            n = len(t._enlace.enviados)
            for k in j.paginas: j.ir(k); app.processEvents()
            self.assertEqual(len(t._enlace.enviados), n)
            pl.marcas["timer"].setChecked(True); pl.entradas[("timer", "t1")].setText("2"); pl._mudou("timer", True)    # abaixo do mínimo (5 s)
            j.atualizar_tudo()
            self.assertFalse(pl.b_gravar.isEnabled())
            self.assertIn("Corrija", pl.previa.text())
        finally:
            t.parar(); j.close()

    def test_conexao_caiu_durante_gravacao_marca_interrompido(self):
        app, t, j = self._janela()
        try:
            j.conectar_auto(); pl = j.paginas["lote"]
            self.assertTrue(self._esperar(app, lambda: len(pl.tabela.linhas) == 1))
            pl.pend = pl.tabela.linhas[0].imei; pl.tabela.marcar(pl.pend, "gravando")
            pl.ao_desconectou()
            self.assertEqual(pl.tabela.linhas[0].situacao, "interrompido")
        finally:
            t.parar(); j.close()


class PlugarOProximo(unittest.TestCase):
    """O vigia só lista portas (nunca abre) e conecta uma vez por plugada, depois que a porta ficou estável."""

    def test_so_conecta_em_plugada_nova_e_estavel(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from unittest import mock
        from PySide6.QtWidgets import QApplication
        from rastreador import ports
        from rastreador.gui.janela import Janela
        app = QApplication.instance() or QApplication([])
        t = Trabalhador(demo.EnlaceDemo); t.iniciar()
        j = Janela(t, demo=True)
        try:
            pl = j.paginas["lote"]
            chamadas = []
            j.conectar_auto = lambda: chamadas.append(1)
            j.fase, j.ocupado = "desconectado", False
            j6 = ports.Porta("/dev/ttyUSB6", "2c7c", "0901", 32, "Quectel", "app", dica="app")
            estado = {"portas": []}
            with mock.patch.object(ports, "listar", side_effect=lambda: list(estado["portas"])):
                pl._vigiar(); pl._vigiar()
                self.assertEqual(chamadas, [])                               # nada plugado
                estado["portas"] = [j6]
                pl._vigiar(); self.assertEqual(chamadas, [])                 # acabou de aparecer: espera estabilizar
                pl._vigiar(); self.assertEqual(chamadas, [])
                pl._vigiar(); self.assertEqual(len(chamadas), 1)             # estável: conecta
                for _ in range(40): pl._vigiar()
                self.assertLessEqual(len(chamadas), 4)                       # não insiste para sempre
                n = len(chamadas)
                j.fase = "conectado"
                for _ in range(10): pl._vigiar()
                self.assertEqual(len(chamadas), n)                           # conectado: não faz nada
                j.fase = "desconectado"; estado["portas"] = []
                for _ in range(4): pl._vigiar()
                estado["portas"] = [j6]                                      # plugou o próximo
                pl._pausa = 0
                for _ in range(5): pl._vigiar()
                self.assertGreater(len(chamadas), n)
            with mock.patch.object(ports, "listar", side_effect=lambda: [ports.Porta("/dev/ttyUSB0", "1e0e", "9011", 5, "SIMCom", "AT")]):
                m = len(chamadas); pl._sig = None
                for _ in range(8): pl._vigiar()
                self.assertEqual(len(chamadas), m)                           # modem desconhecido não dispara
        finally:
            t.parar(); j.close()


class ConfigurarAoConectar(unittest.TestCase):
    def _janela(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from rastreador.gui.janela import Janela
        app = QApplication.instance() or QApplication([])
        t = Trabalhador(demo.EnlaceDemo); t.iniciar()
        return app, t, Janela(t, demo=True)

    def _esperar(self, app, cond, n=160):
        for _ in range(n):
            app.processEvents(); time.sleep(0.05)
            if cond(): return True
        return False

    def _padrao_timer(self, pl, t1="50"):
        pl.marcas["timer"].setChecked(True); pl.entradas[("timer", "t1")].setText(t1); pl._mudou("timer", True)

    def test_ligado_configura_ao_conectar_e_confere(self):
        app, t, j = self._janela()
        try:
            pl = j.paginas["lote"]; self._padrao_timer(pl)
            pl._confirmar_armar = lambda resumo: True
            pl.k_autocfg.setChecked(True); self.assertTrue(pl.k_autocfg.isChecked())
            j.conectar_auto()
            self.assertTrue(self._esperar(app, lambda: pl.tabela.linhas and pl.tabela.linhas[0].situacao == "conferido"), [l.situacao for l in pl.tabela.linhas])
            self.assertIn("AT^GT_CM=TIMER,50,7200#", t._enlace.enviados)
            antes = len(t._enlace.enviados)
            t.pedir("ler"); self._esperar(app, lambda: False, 30)
            self.assertEqual([c for c in t._enlace.enviados[antes:] if "TIMER," in c], [])       # reler não regrava
        finally:
            t.parar(); j.close()

    def test_desligado_so_lista_a_diferenca(self):
        app, t, j = self._janela()
        try:
            pl = j.paginas["lote"]; self._padrao_timer(pl)
            j.conectar_auto()
            self.assertTrue(self._esperar(app, lambda: pl.tabela.linhas))
            self.assertEqual(pl.tabela.linhas[0].situacao, "diferente")
            self.assertEqual([c for c in t._enlace.enviados if "TIMER," in c], [])
        finally:
            t.parar(); j.close()

    def test_cancelar_nao_liga_e_editar_desliga(self):
        app, t, j = self._janela()
        try:
            pl = j.paginas["lote"]
            pl.k_autocfg.setChecked(True); self.assertFalse(pl.k_autocfg.isChecked())            # sem padrão: não liga
            self._padrao_timer(pl)
            pl._confirmar_armar = lambda resumo: False
            pl.k_autocfg.setChecked(True); self.assertFalse(pl.k_autocfg.isChecked())            # cancelou
            pl._confirmar_armar = lambda resumo: True
            pl.k_autocfg.setChecked(True); self.assertTrue(pl.k_autocfg.isChecked())
            pl.entradas[("timer", "t1")].setText("60"); pl._mudou("timer", True)
            self.assertFalse(pl.k_autocfg.isChecked())                                           # mudou o padrão: precisa aprovar de novo
        finally:
            t.parar(); j.close()

    def test_firmware_que_so_le_e_repeticao_nao_gravam(self):
        from rastreador import parsers
        from rastreador.leitura import Estado
        app, t, j = self._janela()
        try:
            pl = j.paginas["lote"]; self._padrao_timer(pl)
            pl._confirmar_armar = lambda resumo: True
            pl.k_autocfg.setChecked(True)
            enviados = []; j.trab.pedir = lambda *a: enviados.append(a)
            ec = Estado(imei="333333333333338", lido_em=1.0, versao="EC33MX_TrackerKing_LA_2PRO2IP_ZKW_v01_Jan 13 2026_15:22:15", timer=(60, 7200), chip_lido=True, iccid="1")
            ec.firmware = parsers.parse_firmware(ec.versao)
            pl.modelos["EC33MX"] = pl.modelo.__class__("EC33MX", {"timer": {"t1": "50", "t2": "7200"}})
            pl.ao_conectou(); pl.registrar(ec)
            self.assertEqual(enviados, [])                                                       # EC33: nunca grava sozinho
            self.assertIn("NÃO configurado automaticamente", pl.tabela.linhas[0].obs)
            j16 = Estado(imei="444444444444443", lido_em=2.0, versao="TrackerKing_J16_EG915V3.0_20250517", timer=(45, 7200), chip_lido=True, iccid="1")
            j16.firmware = parsers.parse_firmware(j16.versao)
            pl.ao_conectou(); pl.registrar(j16)
            self.assertEqual(len(enviados), 1); self.assertEqual(enviados[0][0], "gravar")
            pl.pend = None                                                                       # a tentativa terminou mal; reconectou o mesmo aparelho
            pl.ao_conectou(); pl.registrar(j16)
            self.assertEqual(len(enviados), 1)                                                   # não repete em laço
            self.assertIn("já foi tentado", pl.tabela.achar("444444444444443").obs)
        finally:
            t.parar(); j.close()


class ModoATYS(unittest.TestCase):
    """J16 com módulo SimCom: fala ATYS, só lê; o Lote registra a linha mas não grava, e nada de texto/escrita é enviado."""

    def test_atys_lido_lote_so_leitura_e_nada_de_escrita(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from rastreador import atys, demo
        from rastreador.gui.janela import Janela
        from rastreador.gui.trabalhador import Trabalhador
        app = QApplication.instance() or QApplication([])
        t = Trabalhador(demo.EnlaceDemoAtys); t.iniciar()
        j = Janela(t, demo=True)
        try:
            j.conectar_auto()
            for _ in range(80):
                app.processEvents(); time.sleep(0.05)
                if j.atys is not None and j.estado is not None: break
            self.assertEqual(j.modo, "atys"); self.assertIsNotNone(j.atys)
            on = lambda k: j.abas.isTabEnabled(j.abas.indexOf(j.paginas[k]))
            self.assertTrue(on("lote")); self.assertFalse(on("config")); self.assertFalse(on("testes")); self.assertFalse(on("analise"))
            pl = j.paginas["lote"]
            self.assertEqual(len(pl.tabela.linhas), 1); self.assertTrue(pl.tabela.linhas[0].equipamento.startswith("J16-ATYS"))
            self.assertFalse(pl.b_gravar.isEnabled())
            enviados = list(t._enlace.enviados)
            for q in enviados: atys.verificar_saida(q)
            t.pedir("gravar", ["AT^GT_CM=TIMER,50,7200#"], False, [])         # mesmo que algo peça, o perfil ATYS não grava
            t.pedir("enviar", "AT^GT_CM=TIMER,50,7200#", True)
            for _ in range(20): app.processEvents(); time.sleep(0.05)
            self.assertEqual(t._enlace.enviados, enviados)
            j.ir("config"); self.assertIs(j.abas.currentWidget(), j.paginas["visao"])
            t.pedir("desconectar")
            for _ in range(60):
                app.processEvents(); time.sleep(0.05)
                if j.modo == "j16": break
            self.assertEqual((j.modo, j.atys), ("j16", None))
        finally:
            t.parar(); j.close()


@unittest.skipUnless(TEM_QT, "PySide6 não instalado")
class ConfigurarETestesGuiados(unittest.TestCase):
    def _abrir(self):
        import os
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PySide6.QtWidgets import QApplication
        from rastreador.gui.janela import Janela
        app = QApplication.instance() or QApplication([])
        t = Trabalhador(demo.EnlaceDemo); t.iniciar()
        j = Janela(t, demo=True); j.resize(1500, 800); j.show(); t.pedir("varrer")
        fim = time.time() + 8
        while time.time() < fim and j.estado is None:
            app.processEvents(); time.sleep(0.01)
        return app, t, j

    def _esperar(self, app, cond, s=6.0):
        fim = time.time() + s
        while time.time() < fim and not cond():
            app.processEvents(); time.sleep(0.02)
        return cond()

    def test_configurar_campos_curtos_marca_sozinho_e_mostra_valor_do_aparelho(self):
        app, t, j = self._abrir()
        try:
            c = j.paginas["config"]
            for k, n in (("timer", "t1"), ("apn", "apn"), ("servidor", "host")):
                self.assertLessEqual(c.w[k][n].maximumWidth(), 300, (k, n))
            self.assertFalse(c.chk["timer"].isChecked())
            c.chk["timer"].setChecked(True); t.pedir("ler_campos", ["timer"])
            self._esperar(app, lambda: "igual" in c.atual["timer"].text())
            self.assertIn("45 / 3600", c.atual["timer"].text()); self.assertIn("igual", c.atual["timer"].text())
            c.chk["timer"].setChecked(False)
            c.w["timer"]["t1"].setText("50"); c.w["timer"]["t1"].textEdited.emit("50")      # o usuário digitou
            self.assertTrue(c.chk["timer"].isChecked()); self.assertIn("vai mudar", c.atual["timer"].text())
            self.assertFalse(any("TIMER,50" in x for x in t._enlace.enviados))                   # editar não envia nada
        finally:
            j.close(); t.parar()

    def test_item_que_o_firmware_nao_suporta_fica_desabilitado(self):
        app, t, j = self._abrir()
        try:
            c = j.paginas["config"]
            c.chk["jammer"].setChecked(True); t.pedir("ler_campos", ["anti_jammer"])
            self._esperar(app, lambda: not c.chk["jammer"].isEnabled(), 4)
            # o demo responde a JAMMER; então simulamos a descoberta de ERROR
            j.estado.nao_suportados.add("anti_jammer"); c._marcar_nao_suportados()
            self.assertFalse(c.chk["jammer"].isEnabled()); self.assertFalse(c.chk["jammer"].isChecked())
            self.assertIn("não suporta", c.atual["jammer"].text())
        finally:
            j.close(); t.parar()

    def test_ignicao_guiada_ve_ligar_e_desligar_sem_escrever(self):
        app, t, j = self._abrir()
        try:
            p = j.paginas["testes"]; e = t._enlace
            e.resp["AT^GT_CM=STATUS#"] = ["Charging;NW:No Sim;GPS:UNFIXED,SVS Used in fix:03;ACC:OFF;Defense:OFF;"]
            p._acc_alternar()
            self._esperar(app, lambda: p._acc is not None and p._acc["etapa"] == 0 and "▶ 1." in p.linhas["acc"][2].text(), 3)
            e.resp["AT^GT_CM=STATUS#"] = ["Charging;NW:No Sim;GPS:UNFIXED,SVS Used in fix:03;ACC:ON;Defense:OFF;"]
            self._esperar(app, lambda: p._acc is not None and p._acc["etapa"] == 1, 6)
            self.assertTrue(p._acc["ok"][0])
            e.resp["AT^GT_CM=STATUS#"] = ["Charging;NW:No Sim;GPS:UNFIXED,SVS Used in fix:03;ACC:OFF;Defense:OFF;"]
            self._esperar(app, lambda: p._acc is None, 6)
            self.assertIn("A ignição respondeu", p.linhas["acc"][2].text())
            from rastreador import safety
            self.assertTrue(all(safety.classificar(x).nivel == safety.LEITURA for x in e.enviados), e.enviados)
        finally:
            j.close(); t.parar()

    def test_rele_so_pergunta_depois_do_envio_confirmado(self):
        app, t, j = self._abrir()
        try:
            p = j.paginas["testes"]
            self.assertTrue(p.f_obs.isHidden())
            self.assertFalse(p.b_bloq.isEnabled())                                    # exige marcar "veículo parado e seguro"
            self.assertFalse(any("RELAY" in x for x in t._enlace.enviados))
            p._ult_rele = "bloquear veículo"; p._obs(False)
            self.assertIn("nada aconteceu", p.l_rele.text()); self.assertFalse(any("RELAY" in x for x in t._enlace.enviados))
        finally:
            j.close(); t.parar()


class ConfigurarSimcomATYS(unittest.TestCase):
    def _abrir(self):
        import os, tempfile
        os.environ["RASTREADOR_DADOS"] = tempfile.mkdtemp()
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from rastreador.gui.janela import Janela
        app = QApplication.instance() or QApplication([])
        t = Trabalhador(demo.EnlaceDemoAtys); t.iniciar()
        j = Janela(t, demo=True); j.resize(1400, 800); j.show(); j.conectar_auto()
        fim = time.time() + 8
        while time.time() < fim and j.atys is None:
            app.processEvents(); time.sleep(0.02)
        return app, t, j

    def _esperar(self, app, cond, s=6.0):
        fim = time.time() + s
        while time.time() < fim and not cond():
            app.processEvents(); time.sleep(0.02)
        return cond()

    def test_aba_so_aparece_em_atys_e_grava_so_apos_confirmar(self):
        from PySide6.QtWidgets import QDialog
        from rastreador.gui import pag_config_atys as pc
        app, t, j = self._abrir()
        try:
            p = j.paginas["config_atys"]; i = j.abas.indexOf(p)
            self.assertTrue(j.abas.isTabVisible(i))
            self.assertFalse(j.abas.isTabVisible(j.abas.indexOf(j.paginas["config"])) and j.abas.isTabEnabled(j.abas.indexOf(j.paginas["config"])))
            j.ir("config_atys"); app.processEvents(); p.atualizar()
            self.assertEqual(p.w["FREQ"].text(), "60")
            p.w["FREQ"].setText("65"); p.w["FREQ"].textEdited.emit("65")
            self.assertTrue(p.chk["freq"].isChecked()); self.assertIn("vai mudar", p.atual["freq"].text())
            self.assertEqual(t._enlace.gravados, [])                                         # editar não grava
            # recusado no diálogo -> nada sai
            antigo = pc.ConfirmarDialog.exec
            pc.ConfirmarDialog.exec = lambda self_: QDialog.DialogCode.Rejected
            p._gravar(); self.assertEqual(t._enlace.gravados, [])
            pc.ConfirmarDialog.exec = lambda self_: pc.ConfirmarDialog.DialogCode.Accepted
            try: p._gravar()
            finally: pc.ConfirmarDialog.exec = antigo
            self._esperar(app, lambda: t._enlace.gravados)
            self.assertEqual(t._enlace.gravados, [[("FREQ", "65")]])
            self._esperar(app, lambda: j.atys.frequencia_s == 65)
            self.assertEqual(j.atys.frequencia_s, 65)
            self.assertIn("Gravado e conferido", j.banner_txt.text())
        finally:
            j.close(); t.parar()

    def test_valor_invalido_nao_envia_e_outros_perfis_nao_mostram_a_aba(self):
        app, t, j = self._abrir()
        try:
            p = j.paginas["config_atys"]; p.atualizar()
            p.w["FREQ"].setText("2"); p.w["FREQ"].textEdited.emit("2")
            self.assertIn("5 a 3600", p.atual["freq"].text())
            t.pedir("gravar_atys", [("FREQ", "2")])                                         # mesmo pedido direto ao trabalhador é barrado
            t.pedir("gravar_atys", [("RESET", "1")])
            for _ in range(20): app.processEvents(); time.sleep(0.03)
            self.assertEqual(t._enlace.gravados, [])
        finally:
            j.close(); t.parar()
        from PySide6.QtWidgets import QApplication
        t2 = Trabalhador(demo.EnlaceDemo); t2.iniciar(); j2 = Janela_(t2)
        try:
            self.assertFalse(j2.abas.isTabVisible(j2.abas.indexOf(j2.paginas["config_atys"])))
        finally:
            j2.close(); t2.parar()


def Janela_(t):
    from rastreador.gui.janela import Janela
    return Janela(t, demo=True)


@unittest.skipUnless(TEM_QT, "PySide6 não instalado")
class QuedaDeConexao(unittest.TestCase):
    """Aparelho que cai sozinho volta sozinho; Desconectar solta a porta na hora e ninguém religa depois."""

    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def esperar(self, cond, tempo=10.0):
        fim = time.time() + tempo
        while time.time() < fim and not cond():
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        return cond()

    def conectado(self):
        t = Trabalhador(demo.EnlaceDemo)
        self.conex = []
        t.conexao.connect(lambda s, d: self.conex.append(s))
        t.iniciar()
        t.pedir("varrer")
        self.assertTrue(self.esperar(lambda: "conectado" in self.conex))
        return t

    def test_queda_inesperada_reconecta_sozinha(self):
        t = self.conectado()
        t._enlace._aberta = False                         # o USB some no meio da conversa
        t.pedir("ler")
        self.assertTrue(self.esperar(lambda: self.conex.count("conectado") == 2, 15))
        self.assertIn("reconectando", self.conex)
        self.assertTrue(t._enlace.aberta)
        t.parar()

    def test_desconectar_solta_a_porta_antes_da_fila_e_nao_religa(self):
        t = self.conectado()
        enlace = t._enlace
        t.pedir("desconectar")
        self.assertFalse(enlace.aberta)                   # solta já no clique, sem esperar o trabalhador
        self.assertTrue(self.esperar(lambda: self.conex[-1] == "desconectado"))
        time.sleep(0.3); self.app.processEvents()
        self.assertEqual(self.conex.count("conectado"), 1)
        self.assertNotIn("reconectando", self.conex)
        t.parar()

    def test_quedas_demais_param_a_reconexao_automatica(self):
        from rastreador.gui import trabalhador as tb
        t = self.conectado()
        t._quedas = [time.time()] * tb.QUEDAS_MAX
        t._enlace._aberta = False
        t.pedir("ler")
        self.assertTrue(self.esperar(lambda: self.conex[-1] == "desconectado"))
        self.assertNotIn("reconectando", self.conex)
        t.parar()


class EnlaceSoltaAPorta(unittest.TestCase):
    def test_queda_do_aparelho_libera_a_porta_sem_esperar_o_fechar(self):
        import serial
        from rastreador import transport

        class Falsa:
            is_open = True; fd = None
            def __init__(self, *a, **k): self.fechada = False
            def read(self, n): raise OSError("device disconnected")
            def write(self, b): raise OSError("device disconnected")
            def close(self): self.fechada = True; self.is_open = False

        criadas = []
        original = transport.serial.Serial
        transport.serial.Serial = lambda *a, **k: criadas.append(Falsa()) or criadas[-1]
        try:
            e = transport.Enlace("/dev/ttyFALSA")
            e.abrir()
            fim = time.time() + 3
            while time.time() < fim and not criadas[0].fechada:
                time.sleep(0.01)
            self.assertTrue(criadas[0].fechada)           # o leitor soltou a porta sozinho
            self.assertFalse(e.aberta)
            e.fechar(); e.fechar()                        # fechar de novo não quebra
        finally:
            transport.serial.Serial = original


@unittest.skipUnless(TEM_QT, "PySide6 não instalado")
class EsperarOAparelhoSair(unittest.TestCase):
    """O J16 responde 'vai reiniciar em 1 minuto' e continua no ar: reconectar logo é reconectar no aparelho que ainda vai cair."""
    CHAVE = ("2c7c", "0901", 32)

    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def _porta(self, no_ar):
        from rastreador import ports
        return [ports.Porta("/dev/ttyUSB6", "2c7c", "0901", 32, "Quectel", "x", "app")] if no_ar else []

    def _trab(self):
        from rastreador.transport import Enlace
        t = Trabalhador(Enlace); t.registro.ativo = False
        return t

    def test_espera_a_porta_sumir_antes_de_reconectar(self):
        import time
        from unittest import mock
        t = self._trab(); presencas = iter([True, True, True, False])
        with mock.patch("rastreador.ports.listar", side_effect=lambda: self._porta(next(presencas))), mock.patch("time.sleep", lambda s: None):
            self.assertTrue(t._esperar_sumir(self.CHAVE))
        self.assertEqual(list(presencas), [])                       # consumiu todas: só voltou quando a porta sumiu

    def test_se_nunca_sumir_desiste_no_limite_e_segue_em_frente(self):
        from unittest import mock
        t = self._trab(); chamadas = []
        with mock.patch("rastreador.ports.listar", side_effect=lambda: chamadas.append(1) or self._porta(True)), \
             mock.patch("rastreador.gui.trabalhador.TEMPO_MAX_REINICIO", 0.05):
            self.assertTrue(t._esperar_sumir(self.CHAVE))
        self.assertGreaterEqual(len(chamadas), 1)

    def test_cancelar_interrompe_a_espera(self):
        from unittest import mock
        t = self._trab(); t._cancelar_religar = True
        with mock.patch("rastreador.ports.listar", side_effect=lambda: self._porta(True)):
            self.assertFalse(t._esperar_sumir(self.CHAVE))

    def test_outro_aparelho_na_mesma_hora_nao_conta(self):
        from unittest import mock
        from rastreador import ports
        outro = [ports.Porta("/dev/ttyUSB9", "1e0e", "9011", 5, "SIMCom", "x", "")]
        t = self._trab()
        with mock.patch("rastreador.ports.listar", return_value=outro), mock.patch("time.sleep", lambda s: None):
            self.assertTrue(t._esperar_sumir(self.CHAVE))           # a porta do nosso aparelho não está na lista: já saiu do ar


@unittest.skipUnless(TEM_QT, "PySide6 não instalado")
class AnaliseETestesSimcom(unittest.TestCase):
    """O J16 SimCom (ATYS) também tem Análise e Testes, só de leitura, alimentados pelo monitor do aparelho."""

    def test_abas_proprias_e_testes_de_leitura(self):
        import os
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PySide6.QtWidgets import QApplication
        from rastreador.gui.janela import Janela
        app = QApplication.instance() or QApplication([])

        def espera(cond, s=10):
            fim = time.time() + s
            while time.time() < fim and not cond():
                app.processEvents(); time.sleep(0.01)
            return cond()

        t = Trabalhador(demo.EnlaceDemoAtys); t.iniciar()
        jan = Janela(t, demo=True); jan.show(); t.pedir("varrer")
        self.assertTrue(espera(lambda: jan.atys is not None))
        aba = lambda c: jan.abas.isTabVisible(jan.abas.indexOf(jan.paginas[c]))
        self.assertTrue(aba("analise_atys") and aba("testes_atys"))
        self.assertFalse(aba("analise") or aba("testes"))           # as do J16 de texto saem de cena
        jan.ir("analise")
        self.assertIs(jan.abas.currentWidget(), jan.paginas["analise_atys"])
        # os testes pedem um monitor novo e avaliam quando ele chega
        pag = jan.paginas["testes_atys"]
        pag._todos()
        self.assertTrue(espera(lambda: not pag.pendentes))
        for k in ("chip", "servidor", "energia"):
            self.assertNotEqual(pag.linhas[k][1].text(), "não rodou", k)
        jan.close()
