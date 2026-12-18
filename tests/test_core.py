"""Testes do núcleo. Rodar:  python -m unittest discover -s tests -v

As respostas de aparelho abaixo foram CAPTURADAS de um J16 real (EG915U,
firmware TrackerKing_J16_EG915V3.0_20250517), exceto IMEI, trocado por um valor fictício.
"""
import os
os.environ.setdefault("RASTREADOR_SEM_REGISTRO", "1")      # testes nunca escrevem no registro real do usuário
import unittest

from rastreador import parsers, safety
from rastreador.catalogo import montar_escrita
from rastreador.parsers import AcumuladorGps, nmea_checksum


def nmea(corpo: str) -> str:
    return f"${corpo}*{nmea_checksum(corpo)}"


class Respostas(unittest.TestCase):
    def test_apn_capturado(self):
        a = parsers.parse_apn("APN:,,; SET APN:ss.algar.br,algar,algar;IPv4")
        self.assertEqual((a.atual, a.configurado, a.cfg_usuario, a.cfg_senha, a.ip),
                         ("", "ss.algar.br", "algar", "algar", "IPv4"))

    def test_versao(self):
        self.assertEqual(parsers.parse_versao("VERSION:TrackerKing_J16_EG915V3.0_20250517"),
                         "TrackerKing_J16_EG915V3.0_20250517")

    def test_imei(self):
        self.assertEqual(parsers.parse_imei("IMEI:123456789012345"), "123456789012345")

    def test_iccid_sem_chip_nao_e_erro(self):
        self.assertEqual(parsers.parse_iccid("ICCID:-1"), (None, False))

    def test_iccid_com_chip(self):
        self.assertEqual(parsers.parse_iccid("ICCID:8955240000000000001"), ("8955240000000000001", True))

    def test_status_tolerante(self):
        s = parsers.parse_status("Charging;GPRS:Link Up;NW Signal Level:25;GPS:FIXED,8;ACC:ON;Defense:OFF;")
        self.assertEqual(s.campos["GPRS"], "Link Up")
        self.assertEqual(s.campos["ACC"], "ON")
        self.assertTrue(s.carregando)

    def test_status_real_sem_chip(self):
        s = parsers.parse_status("Charging;NW:No Sim;GPS:UNFIXED,SVS Used in fix:03,GPS Signal Level:29,27,20;ACC:ON;Defense:OFF;")
        self.assertEqual(s.campos["NW"], "No Sim")
        g = parsers.parse_gps_do_status(s.campos["GPS"])
        self.assertEqual((g.fixado, g.usados, g.snr), (False, 3, [29, 27, 20]))

    def test_servidor_e_timer(self):
        sv = parsers.parse_servidor("Currently in use Server:0,exemplo.com,5023,0;")
        self.assertEqual((sv.indice, sv.host, sv.porta), (0, "exemplo.com", 5023))
        self.assertEqual(parsers.parse_timer("TIMER:30,300"), (30, 300))


class Nmea(unittest.TestCase):
    def test_checksum_invalido_e_rejeitado(self):
        self.assertFalse(AcumuladorGps().alimentar("$GNGGA,1,2,3*00"))

    def test_gga_rmc_e_satelites(self):
        g = AcumuladorGps()
        self.assertTrue(g.alimentar(nmea("GNGGA,123519.00,2332.1234,S,04636.5678,W,1,08,0.9,545.4,M,46.9,M,,")))
        self.assertTrue(g.alimentar(nmea("GNRMC,123519.00,A,2332.1234,S,04636.5678,W,10.0,84.4,230394,,,A")))
        self.assertTrue(g.alimentar(nmea("GPGSV,2,1,07,01,40,083,46,02,17,308,41,12,07,344,39,14,22,228,45")))
        self.assertTrue(g.alimentar(nmea("GPGSV,2,2,07,17,05,200,,19,60,010,37,21,31,150,")))
        e = g.estado
        self.assertTrue(e.fix)
        self.assertEqual(e.usados, 8)
        self.assertAlmostEqual(e.lat, -(23 + 32.1234 / 60), places=5)
        self.assertAlmostEqual(e.lon, -(46 + 36.5678 / 60), places=5)
        self.assertAlmostEqual(e.velocidade_kmh, 18.5, places=1)
        self.assertEqual(e.em_vista["GPS"], 7)
        self.assertEqual(len(e.satelites), 7)
        self.assertEqual([s.snr for s in e.satelites if s.prn in (1, 17)], [46, None])

    def test_sem_fix(self):
        g = AcumuladorGps()
        g.alimentar(nmea("GNGGA,000000.00,,,,,0,00,99.99,,,,,,"))
        self.assertEqual(g.estado.qualidade, 0)
        self.assertIsNone(g.estado.lat)


class Seguranca(unittest.TestCase):
    def casos(self, esperado, *textos):
        for t in textos:
            with self.subTest(t):
                self.assertEqual(safety.classificar(t).nivel, esperado)

    def test_leituras(self):
        self.casos(safety.LEITURA, "AT^GT_CM=APN#", "AT^GT_CM=Version#", "AT^GT_CM=SERVER#", "AT^GT_CM=TIMER#",
                   "AT^GT_CM=SZCS#GT06SEL#", "AT^GT_CM=STATUS#", "AT^GT_CM=ICCID#")

    def test_escritas(self):
        self.casos(safety.ESCRITA, "AT^GT_CM=TIMER,30,60#", "AT^GT_CM=SZCS#GT06SEL=1#", "AT^GT_CM=GPSTC#")

    def test_reiniciam(self):
        self.casos(safety.REINICIA, "AT^GT_CM=APN,x,y,z#", "AT^GT_CM=SERVER,0,h,1,0#", "AT^GT_CM=GMT,W,3,0#",
                   "AT^GT_CM=RESET#")

    def test_criticos_mesmo_sem_envoltorio_e_em_minusculas(self):
        self.casos(safety.CRITICO, "AT^GT_CM=RELAY,1#", "AT^GT_CM=relay,0#", "RELAY,1#", "AT^GT_CM=FACTORY#")

    def test_modem_e_encadeados_sao_criticos(self):
        self.casos(safety.CRITICO, "AT+CFUN=0", "AT+QPOWD", "AT+QPOWD=1", "AT&F",
                   "AT^GT_CM=TIMER,30,60#AT^GT_CM=RELAY,1#", "AT^GT_CM=STATUS#\r\nAT^GT_CM=RELAY,1#",
                   "ATYS5953000000000000000102000A2352454C41592C3123", "AT+QFOTADL=\"x\"")

    def test_at_padrao_so_leituras_conhecidas(self):
        self.casos(safety.LEITURA, "AT", "ATI", "AT+CSQ", "AT+CGMM", "AT+CPIN?", "AT+CFUN?", "AT+CREG=?", "AT+QCCID")
        self.casos(safety.ESCRITA, "AT+CGDCONT=1,\"IP\",\"x\"", "ATZ", "AT+QCFG=\"nwscanmode\",3")

    def test_desconhecido_pede_confirmacao(self):
        self.casos(safety.ESCRITA, "AT^GT_CM=ALGUMACOISA#", "AT^GT_CM=XYZ#")

    def test_nao_ascii_e_rejeitado(self):
        self.casos(safety.CRITICO, "AT^GT_CM=APN,configuração,a,b#")

    def test_validacao_de_campos(self):
        for campos in ({"host": "a,b", "porta": 5023}, {"host": "ok.com", "porta": 70000}, {"host": "ç.com", "porta": 1},
                       {"host": "x#y", "porta": 1}):
            with self.subTest(campos):
                with self.assertRaises(ValueError):
                    montar_escrita("servidor", indice=0, flag=0, **campos)
        with self.assertRaises(ValueError):
            montar_escrita("timer", t1=1, t2=300)
        with self.assertRaises(ValueError):
            montar_escrita("apn", apn="a\nb", usuario="u", senha="s")
        self.assertEqual(montar_escrita("servidor", indice=0, host="exemplo.com", porta=5023, flag=0),
                         "AT^GT_CM=SERVER,0,exemplo.com,5023,0#")

    def test_montagem_de_escrita(self):
        self.assertEqual(montar_escrita("timer", t1=30, t2=300), "AT^GT_CM=TIMER,30,300#")
        self.assertEqual(montar_escrita("protocolo", valor=0), "AT^GT_CM=SZCS#GT06SEL=0#")
        self.assertEqual(safety.classificar(montar_escrita("relay_bloquear")).nivel, safety.CRITICO)
        self.assertEqual(safety.classificar(montar_escrita("apn", apn="a", usuario="b", senha="c")).nivel, safety.REINICIA)


if __name__ == "__main__":
    unittest.main()


from rastreador.demo import EnlaceDemo as FakeEnlace  # noqa: E402


class Leitura(unittest.TestCase):
    def test_ler_tudo_so_envia_leituras(self):
        from rastreador.j16 import J16
        from rastreador.leitura import ler_tudo
        from rastreador import safety
        f = FakeEnlace()
        f.abrir()
        est = ler_tudo(J16(f))
        self.assertEqual(est.imei, "111111111111119")
        self.assertTrue(est.sem_chip)
        self.assertEqual(est.protocolo, 0)
        self.assertEqual(est.timer, (45, 3600))
        self.assertEqual((est.gps.usados, est.gps.snr), (3, [29, 27, 20]))
        self.assertEqual(est.servidor.porta, 5023)
        from rastreador.leitura import ORDEM
        self.assertEqual(len(f.enviados), len(ORDEM))
        self.assertTrue(all(safety.classificar(c).nivel == safety.LEITURA for c in f.enviados))

    def test_campo_sem_resposta_nao_derruba(self):
        from rastreador.j16 import J16
        from rastreador.leitura import ler_tudo
        f = FakeEnlace()
        f.abrir()
        f.resp = {k: v for k, v in f.resp.items() if "TIMER" not in k}
        est = ler_tudo(J16(f))
        self.assertIsNone(est.timer)
        self.assertIn("timer", est.falhas)

    def test_j16_barra_escrita_sem_confirmacao(self):
        from rastreador.j16 import J16, ConfirmacaoNecessaria
        f = FakeEnlace()
        f.abrir()
        with self.assertRaises(ConfirmacaoNecessaria):
            J16(f).enviar("AT^GT_CM=RELAY,1#")
        self.assertEqual(f.enviados, [])


class StatusBateria(unittest.TestCase):
    def test_so_bateria_com_tensao(self):
        st = parsers.parse_status("Only battery supply.Battery:3.90V;NW:No Sim;GPS:UNFIXED,SVS Used in fix:03,GPS Signal Level:28,21,24;ACC:OFF;Defense:OFF;")
        self.assertTrue(st.so_bateria)
        self.assertEqual(st.bateria_v, 3.9)
        self.assertEqual(st.campos["ACC"], "OFF")
        self.assertEqual(parsers.parse_gps_do_status(st.campos["GPS"]).snr, [28, 21, 24])

    def test_carregando_sem_tensao(self):
        st = parsers.parse_status("Charging;NW:No Sim;ACC:ON;")
        self.assertTrue(st.carregando)
        self.assertIsNone(st.bateria_v)
        self.assertFalse(st.so_bateria)


    def test_status_formato_alternativo(self):
        st = parsers.parse_status("Charging;MAIN:GPRS:Link Down;NW Signal Level:low;PPP_STATE:0;GPS:UNFIXED,SVS Used in fix:00,ACC:OFF;Defense:OFF;")
        self.assertEqual(st.acc, "OFF")
        self.assertEqual(st.defesa, "OFF")
        self.assertEqual(st.sinal_rede, "low")
        self.assertIn("Link Down", st.gprs)
        sem_chip = parsers.parse_status("Charging;NW:No Sim;GPS:UNFIXED,SVS Used in fix:03,GPS Signal Level:29,27,20;ACC:ON;Defense:OFF;")
        self.assertEqual((sem_chip.sinal_rede, sem_chip.acc), ("No Sim", "ON"))


class IccidTest(unittest.TestCase):
    @staticmethod
    def com_luhn(base: str) -> str:
        from rastreador.iccid import luhn_ok
        return next(base + str(d) for d in range(10) if luhn_ok(base + str(d)))

    def test_decodifica_pais_e_luhn(self):
        from rastreador import iccid
        n = self.com_luhn("895512345678901234")      # número fictício
        i = iccid.decodificar(n)
        self.assertTrue(i.telecom and i.luhn_ok and i.valido_formato)
        self.assertEqual((i.codigo_pais, i.pais), ("55", "Brasil"))
        self.assertIn("válido", i.resumo)

    def test_luhn_invalido_e_formato(self):
        from rastreador import iccid
        n = self.com_luhn("895512345678901234")
        errado = n[:-1] + str((int(n[-1]) + 1) % 10)
        self.assertFalse(iccid.decodificar(errado).luhn_ok)
        self.assertFalse(iccid.decodificar("-1").valido_formato)
        self.assertIn("inesperado", iccid.decodificar("123").resumo)


class CorteModo(unittest.TestCase):
    def test_leitura_livre_escrita_critica(self):
        self.assertEqual(safety.classificar("AT^GT_CM=SZCS#SOURCE_OFF_TYPE#").nivel, safety.LEITURA)
        self.assertEqual(safety.classificar("AT^GT_CM=SZCS#SOURCE_OFF_TYPE=1#").nivel, safety.CRITICO)
        self.assertEqual(safety.classificar("AT^GT_CM=SZCS#SOURCE_OFF_TYPE=0#").nivel, safety.CRITICO)

    def test_montagem_e_validacao(self):
        self.assertEqual(montar_escrita("corte_modo", tipo=1), "AT^GT_CM=SZCS#SOURCE_OFF_TYPE=1#")
        with self.assertRaises(ValueError):
            montar_escrita("corte_modo", tipo=2)


class TestOperadoras(unittest.TestCase):
    def test_ida_e_volta(self):
        import tempfile
        from pathlib import Path
        from rastreador import operadoras as op
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            self.assertEqual([x.nome for x in op.carregar(p)], [x.nome for x in op.SUGESTOES])
            op.salvar(op.Perfil("Minha", "meu.apn", "u", "s"), p)
            self.assertIn("Minha", [x.nome for x in op.carregar(p)])
            op.salvar(op.Perfil("minha", "outro.apn"), p)          # mesmo nome: substitui
            self.assertEqual([x.apn for x in op.carregar(p) if x.nome.lower() == "minha"], ["outro.apn"])
            op.remover("Vivo", p)
            self.assertNotIn("Vivo", [x.nome for x in op.carregar(p)])
            op.restaurar(p)
            self.assertIn("Vivo", [x.nome for x in op.carregar(p)])
            self.assertIn("Minha", [x.nome.capitalize() for x in op.carregar(p)])

    def test_rejeita_invalidos(self):
        from rastreador import operadoras as op
        for ruim in (op.Perfil("", "a"), op.Perfil("x", ""), op.Perfil("x", "a,b"), op.Perfil("x", "apn", "u#")):
            with self.assertRaises(ValueError):
                op.validar(ruim)

    def test_fuso_monta_comando(self):
        from rastreador.catalogo import montar_escrita
        self.assertEqual(montar_escrita("fuso", ew="W", h=3, m=0), "AT^GT_CM=GMT,W,3,0#")
        with self.assertRaises(ValueError):
            montar_escrita("fuso", ew="X", h=3, m=0)
        with self.assertRaises(ValueError):
            montar_escrita("fuso", ew="W", h=15, m=0)


from rastreador.catalogo import POR_ID


class FormatosReais(unittest.TestCase):
    """Respostas vistas num J16 real (leitura em 2026-12-14)."""
    def _ler(self, cid, resp):
        from rastreador.j16 import J16
        from rastreador.leitura import ler_tudo
        f = FakeEnlace(); f.abrir(); f.resp["AT^GT_CM=" + POR_ID[cid].leitura + "#"] = [resp]
        return ler_tudo(J16(f), ids=[cid])

    def test_fuso_dormencia_corte(self):
        self.assertEqual(self._ler("fuso", "Currently Timezone(GMT):W,3,0").fuso, ("W", 3, 0))
        self.assertEqual(self._ler("dormencia", "DORMANCY:300;").dormencia, 300)
        self.assertEqual(self._ler("corte_modo", "oil=1").corte_modo, 1)
        self.assertEqual(self._ler("corte_modo", "oil=0").corte_modo, 0)


class Jammer(unittest.TestCase):
    def test_leitura_e_comandos(self):
        from rastreador.catalogo import montar_escrita
        from rastreador.j16 import J16
        from rastreador.leitura import ler_tudo
        f = FakeEnlace(); f.abrir(); f.resp["AT^GT_CM=JAMMER#"] = ["ACK:JAMMER:OFF,0"]
        self.assertEqual(ler_tudo(J16(f), ids=["anti_jammer"]).jammer, ("OFF", 0))
        self.assertEqual(montar_escrita("anti_jammer", modo=1), "AT^GT_CM=JAMMER,ON,1#")
        self.assertEqual(montar_escrita("anti_jammer_off"), "AT^GT_CM=JAMMER,OFF#")
        for c in ("AT^GT_CM=JAMMER,ON,1#", "AT^GT_CM=JAMMER,OFF#"):
            self.assertTrue(safety.classificar(c).exige_confirmacao)      # gravar sempre pede clique
        self.assertEqual(safety.classificar("AT^GT_CM=JAMMER#").nivel, safety.LEITURA)
        with self.assertRaises(ValueError):
            montar_escrita("anti_jammer", modo=7)


class JammerConsultasExtras(unittest.TestCase):
    def test_jamcfg_e_jamrelay_so_consulta_sem_confirmacao(self):
        for c in ("AT^GT_CM=JAMCFG#", "AT^GT_CM=JAMRELAY#"):
            with self.subTest(c):
                self.assertEqual(safety.classificar(c).nivel, safety.LEITURA)

    def test_jamrelay_gravar_continua_critico_e_jamcfg_gravar_pede_clique(self):
        self.assertEqual(safety.classificar("AT^GT_CM=JAMRELAY,1,180,80,5,5,20,0#").nivel, safety.CRITICO)
        self.assertEqual(safety.classificar("AT^GT_CM=JAMRELAY,0,0,0,0,0,0,0#").nivel, safety.CRITICO)
        self.assertEqual(safety.classificar("AT^GT_CM=JAMRELAY=1#").nivel, safety.CRITICO)
        self.assertTrue(safety.classificar("AT^GT_CM=JAMCFG,30,17,5#").exige_confirmacao)

    def test_relay_de_verdade_continua_critico(self):
        for c in ("AT^GT_CM=RELAY,1#", "AT^GT_CM=RELAY#", "AT^GT_CM=JAMRELAY#RELAY,1#"):
            with self.subTest(c):
                self.assertEqual(safety.classificar(c).nivel, safety.CRITICO)


class JammerDefenseReal(unittest.TestCase):
    """Formatos capturados de um J16 real em 2026-12-16 (com as linhas de GPS soltas que vêm misturadas)."""

    def test_leitura_com_lixo_de_nmea(self):
        from rastreador.j16 import J16
        from rastreador.leitura import ler_tudo
        f = FakeEnlace(); f.abrir()
        f.resp["AT^GT_CM=JAMCFG#"] = ["ACK:JAMCFG:30,17,5", ",,,,,,,,,,,25.5,25.5,25.5,4*04"]
        f.resp["AT^GT_CM=JAMRELAY#"] = ["ACK:JAMRELAY:1,180,80,5,5,20,0", ",,N*2E"]
        f.resp["AT^GT_CM=DEFENSE#"] = ["DEFENSE:10"]
        e = ler_tudo(J16(f), ids=["jamcfg", "jamrelay", "defense"])
        self.assertEqual((e.jamcfg, e.jamrelay, e.defense), ((30, 17, 5), (1, 180, 80, 5, 5, 20, 0), 10))

    def test_jamrelay_com_pontos_como_separador(self):
        from rastreador.j16 import J16
        from rastreador.leitura import ler_tudo
        f = FakeEnlace(); f.abrir(); f.resp["AT^GT_CM=JAMRELAY#"] = ["ACK:JAMRELAY:1.180.80.5.5.20.0"]
        self.assertEqual(ler_tudo(J16(f), ids=["jamrelay"]).jamrelay, (1, 180, 80, 5, 5, 20, 0))

    def test_montar_e_validar(self):
        self.assertEqual(montar_escrita("jamcfg", ciclo=31, nivel=17, pontos=5), "AT^GT_CM=JAMCFG,31,17,5#")
        self.assertEqual(montar_escrita("defense", minutos=11), "AT^GT_CM=DEFENSE,11#")
        for campos in ({"ciclo": 0, "nivel": 17, "pontos": 5}, {"ciclo": 30, "nivel": 999, "pontos": 5}, {"ciclo": "3,0", "nivel": 17, "pontos": 5}):
            with self.assertRaises(ValueError): montar_escrita("jamcfg", **campos)
        for m in (0, -1, 5000, "1#"):
            with self.assertRaises(ValueError): montar_escrita("defense", minutos=m)
        with self.assertRaises(ValueError): montar_escrita("jamrelay")          # JAMRELAY é só consulta no app

    def test_seguranca(self):
        self.assertEqual(safety.classificar("AT^GT_CM=DEFENSE#").nivel, safety.LEITURA)
        for c in ("AT^GT_CM=DEFENSE,11#", "AT^GT_CM=JAMCFG,31,17,5#", "AT^GT_CM=JAMMER,ON,2#"):
            self.assertTrue(safety.classificar(c).exige_confirmacao, c)

    def test_lampada_traz_o_nome_do_modo(self):
        from rastreador import saude
        from rastreador.leitura import Estado
        e = Estado(); e.jammer = ("ON", 1)
        L = {l.chave: l for l in saude.lampadas_j16(e)}
        self.assertEqual((L["jammer"].tom, "GPRS + SMS" in L["jammer"].texto), ("ok", True))

    def test_demo_grava_e_le_de_volta(self):
        from rastreador import demo
        from rastreador.j16 import J16
        from rastreador.leitura import ler_tudo
        d = demo.EnlaceDemo(); d.abrir(); j = J16(d)
        j.enviar(montar_escrita("anti_jammer", modo=2), confirmado=True)
        j.enviar(montar_escrita("jamcfg", ciclo=31, nivel=17, pontos=5), confirmado=True)
        j.enviar(montar_escrita("defense", minutos=12), confirmado=True)
        e = ler_tudo(j, ids=["anti_jammer", "jamcfg", "defense"])
        self.assertEqual((e.jammer, e.jamcfg, e.defense), (("ON", 2), (31, 17, 5), 12))


class EnergiaEVibracao(unittest.TestCase):
    """Respostas capturadas do J16 real em 2026-12-16."""
    REAIS = {"sends": "SENDS:3", "slpdisconnect": "READOK:SLPDISCONNECT=0", "mtk_disslp": "MTK_DISSLP=1", "gps_disslp": "GPS_DISSLP=1",
             "accline": "ACCLINE:1", "vibl": "VIBL:4", "vibchk": "VIBCHK=10:3"}

    def test_leitura(self):
        from rastreador.catalogo import POR_ID
        from rastreador.j16 import J16
        from rastreador.leitura import ler_tudo
        f = FakeEnlace(); f.abrir()
        for cid, r in self.REAIS.items(): f.resp[POR_ID[cid].texto_leitura()] = [r]
        e = ler_tudo(J16(f), ids=list(self.REAIS))
        self.assertEqual(e.ajustes, {"sends": 3, "slpdisconnect": 0, "mtk_disslp": 1, "gps_disslp": 1, "accline": 1, "vibl": 4, "vibchk": (10, 3)})

    def test_comandos_e_limites(self):
        self.assertEqual(montar_escrita("sends", min_sleep=5), "AT^GT_CM=SENDS,5#")
        self.assertEqual(montar_escrita("slpdisconnect", valor=2), "AT^GT_CM=SZCS#SLPDISCONNECT=2#")
        for cid, campos in (("sends", {"min_sleep": 0}), ("vibl", {"nvib": 7}), ("mtk_disslp", {"tipo": 2}), ("slpdisconnect", {"valor": 3}),
                            ):
            with self.subTest(f"{cid} {campos}"), self.assertRaises(ValueError): montar_escrita(cid, **campos)
        for so_leitura in ("accline", "vibchk"):                                   # accline: fontes se contradizem; vibchk: o aparelho ignora a gravação
            with self.assertRaises(ValueError): montar_escrita(so_leitura)

    def test_seguranca(self):
        for cid in self.REAIS:
            from rastreador.catalogo import POR_ID
            self.assertEqual(safety.classificar(POR_ID[cid].texto_leitura()).nivel, safety.LEITURA, cid)
        for c in ("AT^GT_CM=SENDS,5#", "AT^GT_CM=SZCS#VIBL=2#", "AT^GT_CM=SZCS#MTK_DISSLP=0#"):
            self.assertTrue(safety.classificar(c).exige_confirmacao, c)

    def test_demo_grava_e_le_de_volta(self):
        from rastreador import demo
        from rastreador.j16 import J16
        from rastreador.leitura import ler_tudo
        d = demo.EnlaceDemo(); d.abrir(); j = J16(d)
        for cid, campos in (("sends", {"min_sleep": 7}), ("vibl", {"nvib": 2}), ("gps_disslp", {"tipo": 0})):
            j.enviar(montar_escrita(cid, **campos), confirmado=True)
        e = ler_tudo(j, ids=["sends", "vibl", "gps_disslp"])
        self.assertEqual(e.ajustes, {"sends": 7, "vibl": 2, "gps_disslp": 0})


class TextoNaoEhHtml(unittest.TestCase):
    """Injeção por texto vindo do aparelho/USB/fonte externa: a tela nunca interpreta HTML."""

    @classmethod
    def setUpClass(cls):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_rotulos_sao_texto_puro(self):
        from PySide6.QtCore import Qt
        from rastreador.gui import widgets as W
        for l in (W.rotulo("<b>x</b><a href='http://e'>clique</a>"), W.icone_label("warn")):
            self.assertEqual(l.textFormat(), Qt.TextFormat.PlainText)
        l = W.rotulo(""); l.setText("<img src='http://e/x.png'>"); self.assertEqual(l.textFormat(), Qt.TextFormat.PlainText)

    def test_dica_segura_escapa_tags(self):
        from rastreador.gui import widgets as W
        d = W.dica_segura("<img src=x onerror=1> & <b>")
        self.assertNotIn("<img", d); self.assertNotIn("<b>", d); self.assertIn("&lt;img", d)

    def test_nenhum_qlabel_cru_com_texto_dinamico(self):
        """Todo QLabel criado nas telas passa por texto_puro/rotulo (QLabel(...) direto só dentro de texto_puro)."""
        import pathlib, re
        for f in pathlib.Path("rastreador/gui").glob("*.py"):
            for n, linha in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if re.search(r"(?<![\w.])QLabel\(", linha) and "texto_puro(" not in linha and "import" not in linha:
                    self.fail(f"{f}:{n} QLabel sem texto_puro: {linha.strip()[:80]}")


class LimiteDePerfis(unittest.TestCase):
    def test_maximo_de_10_e_remover_libera(self):
        import tempfile
        from pathlib import Path
        from rastreador import operadoras as op
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            for i in range(op.MAXIMO):                      # enche até o limite (as 5 sugestões contam)
                lista = op.salvar(op.Perfil(f"Meu {i}", f"apn{i}"), p) if len(op.carregar(p)) < op.MAXIMO else op.carregar(p)
            self.assertEqual(len(op.carregar(p)), op.MAXIMO)
            with self.assertRaises(ValueError):
                op.salvar(op.Perfil("Um a mais", "x"), p)
            op.salvar(op.Perfil("Meu 0", "novo.apn"), p)     # substituir um existente continua valendo
            self.assertEqual(len(op.carregar(p)), op.MAXIMO)
            op.remover("Meu 0", p)
            op.salvar(op.Perfil("Um a mais", "x"), p)        # remover libera uma vaga
            self.assertEqual(len(op.carregar(p)), op.MAXIMO)
            self.assertLessEqual(len(op.restaurar(p)), op.MAXIMO)


class FirmwareIdentidade(unittest.TestCase):
    def test_decompoe_versao_real(self):
        from rastreador.parsers import parse_firmware, parse_cxzt, parse_alarme_energia
        f = parse_firmware("TrackerKing_J16_EG915V3.0_20250517")
        self.assertEqual((f.marca, f.modelo, f.modulo, f.versao, f.data), ("TrackerKing", "J16", "EG915", "V3.0", "2025-05-17"))
        self.assertIn("EG915", f.resumo)
        estranha = parse_firmware("X-1.2")                       # formato desconhecido: só o texto bruto, sem inventar campos
        self.assertEqual((estranha.bruto, estranha.modelo), ("X-1.2", None))
        self.assertIsNone(parse_firmware(None))
        c = parse_cxzt("TrackerKing_J16_EG915V3.0_20250517;IMEI:1;IP:1.2.3.4,5023;Vol: 0.0V;Acc:OFF;GSM:LTE;")
        self.assertEqual((c["Vol"], c["GSM"]), ("0.0V", "LTE"))
        self.assertEqual(parse_alarme_energia("PowerAlm:ON,1,5,10;"), ("ON", 1, 5, 10))


class ModemATSimcom(unittest.TestCase):
    """Respostas copiadas de um SIMCom A7665SA real; IMEI/ICCID/IMSI trocados por valores fictícios."""
    RESP = {
        "ATI": ["Manufacturer: SIMCOM INCORPORATED", "Model: A7665SA-LNXV", "Revision: V11.0.01", "IMEI: 111111111111119", "", "OK"],
        "AT+CGSN": ['"111111111111119"', "", "OK"],
        "AT+CICCID": ["+ICCID: 89000000000000000001", "", "OK"],
        "AT+CIMI": ["000000000000001", "", "OK"],
        "AT+CPIN?": ["+CPIN: READY", "", "OK"],
        "AT+CSQ": ["+CSQ: 25,99", "", "OK"],
        "AT+CREG?": ["+CREG: 0,1", "", "OK"],
        "AT+CEREG?": ['+CEREG: 3,1,"9632","0845dc0e",7', "", "OK"],
        "AT+COPS?": ['+COPS: 0,2,"72402",7', "", "OK"],
        "AT+CSPN?": ['+CSPN: "Provedor X",0', "", "OK"],
        "AT+CPSI?": ["+CPSI: LTE,Online,724-02,0x9632,138796046,396,EUTRAN-BAND28,9410,3,3,8,45,47,-1", "", "OK"],
        "AT+CGDCONT?": ['+CGDCONT: 1,"IP","apn.exemplo","10.0.0.1",0,0,,,,', "", "OK"],
        "AT+CGPADDR": ['+CGPADDR: 1, "10.0.0.1"', "", "OK"],
        "AT+CCLK?": ['+CCLK: "70/01/01,00:07:33+00"', "", "OK"],
    }

    class Falso:
        def __init__(self, resp): self.resp, self.enviados = resp, []
        def pedir(self, cmd, timeout=3.0, silencio=0.35):
            self.enviados.append(cmd)
            return self.resp.get(cmd, ["ERROR"])

    def test_le_linha_e_so_envia_consultas(self):
        from rastreador import modem_at, safety
        f = self.Falso(self.RESP)
        L = modem_at.ler_linha(f)
        self.assertEqual((L.fabricante, L.modelo), ("SIMCOM INCORPORATED", "A7665SA-LNXV"))
        self.assertEqual((L.pin, L.csq, L.rssi_dbm, L.qualidade), ("READY", 25, -63, "ótimo"))
        self.assertEqual((L.plmn, L.operadora, L.tecnologia, L.banda, L.registrado), ("72402", "TIM", "LTE", "28", True))
        self.assertEqual((L.apn, L.ip, L.iccid, L.spn), ("apn.exemplo", "10.0.0.1", "89000000000000000001", "Provedor X"))
        for c in f.enviados:
            self.assertEqual(safety.classificar(c).nivel, safety.LEITURA, c)

    def test_comando_ausente_vira_nao_informado(self):
        from rastreador import modem_at
        L = modem_at.ler_linha(self.Falso({"ATI": ["Manufacturer: SIMCOM INCORPORATED", "Model: X", "OK"], "AT+CSQ": ["+CSQ: 99,99", "OK"]}))
        self.assertIsNone(L.csq); self.assertIsNone(L.qualidade)
        self.assertIsNone(L.apn); self.assertIsNone(L.registrado); self.assertIsNone(L.rssi_dbm)
        self.assertIn("AT+CGDCONT?", L.falhas)


class DeteccaoDePortaAT(unittest.TestCase):
    def test_lixo_binario_com_ok_nao_e_modem(self):
        from rastreador import deteccao
        lixo = bytes([0x7e, 0x00, 0x91, 0xff, 0x4f, 0x4b, 0x12, 0xc3, 0x80, 0x01] * 20) + b"AUXADC_CFG_ADR\x00\x80\xff"
        self.assertFalse(deteccao.texto_limpo(lixo))
        self.assertTrue(deteccao.texto_limpo(b"AT\r\r\nOK\r\n"))
        self.assertTrue(deteccao._OK_LIMPO.search(b"\r\nOK\r\n"))
        self.assertIsNone(deteccao._OK_LIMPO.search(b"BOOKS"))

    def test_linhas_nao_imprimiveis_nao_viram_dado(self):
        from rastreador import modem_at
        class F:
            def pedir(self, cmd, timeout=3.0, silencio=0.35): return ["\x7e\x00\x91\xffOK\x12", "AUXADC_CFG_ADR 0x00060454\x00"]
        L = modem_at.ler_linha(F())
        self.assertFalse(L.valida); self.assertIsNone(L.modelo); self.assertIsNone(L.fabricante)


class FirmwareEC33(unittest.TestCase):
    """Respostas copiadas de um EC33 (GX316 guixin, TrackerKing) real; identificadores trocados por fictícios."""
    RESP = {
        "AT^GT_CM=Version#": ["Version: EC33MX_TrackerKing_LA_2PRO2IP_ZKW_v01_Jan 13 2026_15:22:15", "OK"],
        "AT^GT_CM=IMEI#": ["IMEI:111111111111119", "OK"], "AT^GT_CM=ICCID#": ["ICCID:89000000000000000001", "OK"],
        "AT^GT_CM=APN#": ["APN,apn.exemplo,usuario,senha#", "OK"],
        "AT^GT_CM=SERVER#": ["Currently in use Server:0,servidor.exemplo,5023,0;", "OK"],
        "AT^GT_CM=SZCS#GT06SEL#": ["ERROR:100", "ERROR:100", "OK"],
        "AT^GT_CM=TIMER#": ["Timer:60,7200;", "OK"], "AT^GT_CM=DORMANCY#": ["dormancy_time:300;", "OK"],
        "AT^GT_CM=CXZT#": ["EC33MX_TrackerKing_LA_2PRO2IP_ZKW_v01; IMEI:111111111111119; Vol:11.9V; Apn:apn.exemplo,usuario,senha;"],
        "AT^GT_CM=POWERALM#": ["PowerAlm:ON,1,5,10;", "OK"], "AT^GT_CM=JAMMER#": ["ERROR"],
        "AT^GT_CM=STATUS#": ["Charging:11.9V;GPRS:Link Up;NW Signal Level:strong;PPP_STATE:1;GPS:FIXED; ACC:ON;Defense:OFF;PWRMD:3;", "+CFUN: 1", "OK"],
    }

    class Falso:
        def __init__(self, r): self.r = r; self.enviados = []
        def pedir(self, cmd, timeout=3.0, silencio=0.35): self.enviados.append(cmd); return self.r.get(cmd, ["ERROR"])

    def test_le_ec33_e_descobre_o_que_nao_suporta(self):
        from rastreador.j16 import J16
        from rastreador.leitura import ler_tudo
        e = ler_tudo(J16(self.Falso(self.RESP)), ids=["versao", "imei", "iccid", "apn", "servidor", "timer", "protocolo", "dormencia", "anti_jammer", "energia", "cxzt", "status"])
        self.assertEqual(e.versao, "EC33MX_TrackerKing_LA_2PRO2IP_ZKW_v01_Jan 13 2026_15:22:15")
        self.assertEqual((e.firmware.modelo, e.firmware.marca, e.firmware.versao, e.firmware.data), ("EC33MX", "TrackerKing", "v01", "2026-01-13"))
        self.assertEqual((e.apn.configurado, e.apn.cfg_usuario, e.apn.cfg_senha), ("apn.exemplo", "usuario", "senha"))
        self.assertEqual((e.timer, e.dormencia), ((60, 7200), 300))
        self.assertEqual(e.nao_suportados, {"protocolo", "anti_jammer"})        # descoberto pelo ERROR, não suposto
        self.assertIsNone(e.protocolo); self.assertIsNone(e.jammer)
        self.assertEqual((e.status.tensao_externa_v, e.status.acc, e.status.carregando), (11.9, "ON", True))
        self.assertIsNone(e.status.bateria_v)

    def test_j16_continua_igual(self):
        from rastreador.parsers import parse_versao, parse_apn, parse_timer
        self.assertEqual(parse_versao("VERSION:TrackerKing_J16_EG915V3.0_20250517"), "TrackerKing_J16_EG915V3.0_20250517")
        self.assertEqual(parse_apn("APN:,,; SET APN:apn.x,u,s;IPv4").configurado, "apn.x")
        self.assertEqual(parse_timer("TIMER:45,7200;"), (45, 7200))


class LoteCore(unittest.TestCase):
    def _estado(self, **kw):
        from rastreador import parsers
        from rastreador.leitura import Estado
        e = Estado(imei="111111111111119", iccid="89000000000000000001", chip_lido=True, versao="TrackerKing_J16_EG915V3.0_20250517", lido_em=1.0)
        e.firmware = parsers.parse_firmware(e.versao)
        e.apn = parsers.parse_apn("APN:,,; SET APN:apn.x,u,s;IPv4")
        e.servidor = parsers.parse_servidor("Currently in use Server:0,srv.exemplo,5023,0;")
        e.timer = (45, 7200)
        for k, v in kw.items(): setattr(e, k, v)
        return e

    def modelo(self):
        from rastreador.lote import Modelo
        return Modelo(campos={"apn": {"apn": "apn.x", "usuario": "u", "senha": "s"}, "servidor": {"indice": "0", "host": "srv.exemplo", "porta": "5023", "flag": "0"},
                              "timer": {"t1": "45", "t2": "7200"}})

    def test_comandos_validos_e_ordem(self):
        m = self.modelo()
        self.assertEqual(m.erros(), [])
        cmds = [c for _, c in m.comandos()]
        self.assertEqual(cmds[0], "AT^GT_CM=TIMER,45,7200#")               # o que não reinicia vai primeiro
        self.assertTrue(m.reinicia)
        from rastreador import safety
        self.assertTrue(all(safety.classificar(c).exige_confirmacao for c in cmds))

    def test_validacao_rejeita_lixo(self):
        from rastreador.lote import Modelo
        m = Modelo(campos={"timer": {"t1": "2", "t2": "7200"}, "servidor": {"indice": "0", "host": "a,b", "porta": "5023", "flag": "0"}, "apn": {"apn": "", "usuario": "", "senha": ""}})
        self.assertEqual(len(m.erros()), 3)

    def test_divergencias(self):
        from rastreador.lote import divergencias
        e = self._estado()
        self.assertEqual(divergencias(self.modelo(), e), [])
        e.timer = (60, 7200)
        self.assertEqual(len(divergencias(self.modelo(), e)), 1)
        e.nao_suportados = {"timer"}
        self.assertIn("não suporta", divergencias(self.modelo(), e)[0])

    def test_so_grava_em_j16(self):
        from rastreador import parsers
        from rastreador.lote import pode_gravar
        e = self._estado()
        self.assertTrue(pode_gravar(e)[0])
        e.firmware = parsers.parse_firmware("EC33MX_TrackerKing_LA_2PRO2IP_ZKW_v01_Jan 13 2026_15:22:15")
        ok, porque = pode_gravar(e)
        self.assertFalse(ok); self.assertIn("só lê", porque)

    def test_tabela_um_por_imei_persiste_e_csv_seguro(self):
        import tempfile
        from pathlib import Path
        from rastreador.lote import Tabela, para_csv
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "t.json"
            t = Tabela(arq)
            e = self._estado()
            t.registrar(e); t.registrar(e, "igual")
            self.assertEqual(len(t.linhas), 1)
            e2 = self._estado(imei="222222222222226"); e2.apn.configurado = "=cmd|x"
            t.registrar(e2)
            self.assertEqual([l.n for l in t.linhas], [1, 2])
            self.assertEqual(len(Tabela(arq).linhas), 2)                    # sobrevive a fechar o app
            self.assertIn("'=cmd|x", para_csv(t.linhas))
            self.assertEqual(t.resumo()["igual"], 1)

    def test_modelo_em_disco(self):
        import tempfile
        from pathlib import Path
        from rastreador.lote import carregar_modelo, salvar_modelo
        with tempfile.TemporaryDirectory() as d:
            salvar_modelo(self.modelo(), Path(d))
            self.assertEqual(carregar_modelo(Path(d)).campos, self.modelo().campos)


class AtysNucleo(unittest.TestCase):
    """Protocolo ATYS (J16 SimCom): só leitura, quadro conferido byte a byte com o que funcionou no aparelho real."""

    def _resposta(self, tipo, dados, cont=0):
        p = bytearray(b"YS") + b"\x00" * 8 + bytes([cont]) + bytes([tipo >> 8, tipo & 0xFF, len(dados) >> 8, len(dados) & 0xFF]) + dados
        p.append(sum(p) & 0xFF); p += b"\r\n"
        return bytes(p)

    def test_quadro_de_monitor_igual_ao_do_aparelho_real(self):
        from rastreador import atys
        self.assertEqual(atys.quadro_monitor(), b"ATYS595300000000000000000001000000AD0D0A\r\n")
        atys.verificar_saida(atys.quadro_monitor()); atys.verificar_saida(atys.quadro_leitura(["FREQ", "APN"]))

    def test_nao_monta_escrita_nem_acao(self):
        from rastreador import atys
        for tipo in (0x0201, 0x0300, 0x0301, 0x0340, 0x0341, 0x0370, 0x0373, 0x0101):
            with self.assertRaises(ValueError, msg=hex(tipo)):
                atys.quadro(tipo, "#FREQ")
        for ruim in ("#FREQ=5", "FREQ", "#", "#A#B=1", "#freq", "#FREQ\r\n"):
            with self.assertRaises(ValueError, msg=ruim):
                atys.quadro(atys.MSG_LER, ruim)

    def test_verificar_saida_barra_quadro_adulterado(self):
        from rastreador import atys
        for hexa in (atys.quadro(atys.MSG_LER, "#FREQ").replace(b"0202", b"0201"),     # tipo trocado para escrita
                     atys.quadro_monitor().replace(b"AD0D", b"AE0D")):                  # checksum errado
            with self.assertRaises(ValueError):
                atys.verificar_saida(hexa)

    def test_decodifica_resposta_com_0a_no_meio_e_ignora_checksum_ruim(self):
        from rastreador import atys
        dados = bytes([15, 1, 1, 0, 20]) + b"\x0a\x0d" + bytes(89)
        quadro = self._resposta(atys.ACK_MONITOR, dados, 7)
        r, sobra = atys.decodificar(b"lixo YS" + quadro[:30]); self.assertEqual(r, [])           # incompleto: espera
        r, sobra = atys.decodificar(b"lixo YS" + quadro + b"resto")
        self.assertEqual(len(r), 1); self.assertEqual(r[0].tipo, atys.ACK_MONITOR); self.assertEqual(r[0].dados, dados)
        ruim = bytearray(quadro); ruim[-3] ^= 0xFF
        self.assertEqual(atys.decodificar(bytes(ruim))[0], [])

    def test_leitura_de_parametros_e_valores(self):
        from rastreador import atys
        txt = b"FREQ=60"
        r, _ = atys.decodificar(self._resposta(atys.ACK_LER, len(txt).to_bytes(2, "big") + txt + b"\x00\x00"))
        self.assertEqual(r[0].texto, "FREQ=60")
        self.assertEqual(atys.parse_valores("FREQ=15,APN=x.br,IMSI=A\xf9Y"), {"FREQ": "15", "APN": "x.br"})

    def test_monitor_decodifica_campos_conferidos_no_real(self):
        from rastreador import atys
        p = bytearray(96); p[0], p[1], p[2], p[4], p[5], p[6] = 15, 1, 1, 20, 1, 1
        p[8:10] = (0x9632).to_bytes(2, "little"); p[12:14] = (4200).to_bytes(2, "little"); p[36:51] = b"724990000000001"
        m = atys.parse_monitor(bytes(p))
        self.assertEqual((m.estado, m.sim, m.registrado, m.csq, m.acc, m.energia_externa), ("Normal Connect", True, True, 20, True, True))
        self.assertEqual((m.area_id, m.bateria_v), (0x9632, 4.2)); self.assertIsNone(atys.parse_monitor(bytes(50)))

    def test_ler_rastreador_so_envia_leitura_e_lote_nao_grava(self):
        from rastreador import atys, demo, lote
        enlace = demo.EnlaceDemoAtys(); enlace.abrir()
        L = atys.ler_rastreador(enlace)
        self.assertTrue(L.valida); self.assertEqual((L.imei, L.frequencia_s, L.servidor_porta), ("111111111111119", 60, 5023))
        self.assertEqual(L.monitor.estado, "Normal Connect")
        for q in enlace.enviados:
            atys.verificar_saida(q)
            self.assertIn((bytes.fromhex(q[4:-2].decode())[11] << 8) | bytes.fromhex(q[4:-2].decode())[12], atys.TIPOS_LEITURA)
        est = atys.para_estado(L)
        self.assertEqual(lote.chave_equipamento(est), "J16-ATYS")
        pode, porque = lote.pode_gravar(est); self.assertFalse(pode); self.assertIn("só lê", porque)
        self.assertNotIn("PWPPP", atys.CHAVES_LEITURA); self.assertNotIn("PSW", atys.CHAVES_LEITURA)

    def test_console_continua_barrando_atys(self):
        self.assertEqual(safety.classificar("ATYS5953000000").nivel, safety.CRITICO)


class SaudeLampadas(unittest.TestCase):
    """Luzes de status: cinza quando o aparelho não informa; nunca verde/vermelho por chute."""

    def _por(self, ls):
        return {l.chave: l for l in ls}

    def test_vazio_tudo_cinza(self):
        from rastreador import saude
        self.assertTrue(all(l.tom == "mu" for l in saude.sem_leitura()))

    def test_j16_demo_sem_chip_e_so_bateria(self):
        from rastreador import saude
        from rastreador.leitura import Estado
        from rastreador import parsers
        e = Estado(); e.chip_lido = False
        e.status = parsers.parse_status("Only battery;NW:No Sim;GPS:UNFIXED,SVS Used in fix:03;ACC:OFF;Defense:OFF;")
        e.gps = parsers.parse_gps_do_status(e.status.campos["GPS"]) if "GPS" in e.status.campos else None
        L = self._por(saude.lampadas_j16(e))
        self.assertEqual((L["chip"].tom, L["rede"].tom, L["energia"].tom, L["acc"].tom, L["defesa"].tom), ("bad", "bad", "wn", "mu", "mu"))
        self.assertEqual(L["dados"].tom, "mu")          # GPRS ausente do STATUS: não informado, não 'desconectado'

    def test_atys_e_modem(self):
        from rastreador import atys, demo, saude, modem_at
        en = demo.EnlaceDemoAtys(); en.abrir()
        L = self._por(saude.lampadas_atys(atys.ler_rastreador(en)))
        self.assertEqual((L["chip"].tom, L["rede"].tom, L["servidor"].tom, L["energia"].tom, L["gps"].tom), ("ok", "ok", "ok", "ok", "mu"))
        self.assertEqual(len(saude.lampadas_modem(modem_at.Linha())), 9)


class AtysEscrita(unittest.TestCase):
    """Gravação ATYS: só pelo caminho confirmado, só chaves permitidas, nunca reinício/relé."""

    def test_quadro_de_escrita_so_com_chaves_e_valores_validos(self):
        from rastreador import atys
        q = atys.quadro_escrita([("FREQ", "65")])
        self.assertEqual(q, b"ATYS59530000000000000000000201000823465245513D3635B00D0A\r\n")
        atys.verificar_saida(q, escrita=True)
        with self.assertRaises(ValueError): atys.verificar_saida(q)                   # o caminho de leitura nunca aceita escrita
        for ruim in ([("FREQ", "2")], [("FREQ", "99999")], [("GMT_SET", "W0300")], [("RESET", "1")], [("APN", "a#b=c")], [("SERVIP", "1.2.3.4;x")],
                     [("SERVPORT", "0")], [], [("FREQ", "65"), ("SOURCE_OFF_TYPE", "1")]):
            with self.assertRaises(ValueError, msg=str(ruim)): atys.quadro_escrita(ruim)

    def test_tipos_perigosos_continuam_impossiveis(self):
        from rastreador import atys
        for tipo in (0x0300, 0x0301, 0x0340, 0x0341, 0x0370, 0x0373):
            with self.assertRaises(ValueError): atys.quadro(tipo, "#FREQ")
            fake = atys._montar(tipo, b"", 0)
            with self.assertRaises(ValueError): atys.verificar_saida(fake, escrita=True)

    def test_escrever_exige_confirmacao_e_confere_no_demo(self):
        from rastreador import atys, demo
        en = demo.EnlaceDemoAtys(); en.abrir()
        with self.assertRaises(atys.EscritaNaoConfirmada): en.escrever([("FREQ", "65")])
        self.assertEqual(en.gravados, [])
        en.escrever([("FREQ", "65")], confirmado=True)
        self.assertEqual(atys.ler_chave(en, "FREQ"), ("65", ""))
        self.assertEqual(atys.ler_chave(en, "NAOEXISTE"), (None, "este firmware não suporta essa chave"))


class ManualEC33(unittest.TestCase):
    """Comandos vindos do manual do EC33/J16: leituras livres, restauração de padrões sempre crítica."""

    def test_formato_e_critico_e_leituras_do_manual_sao_leitura(self):
        from rastreador import safety
        for t in ("AT^GT_CM=FORMAT#", "AT^GT_CM=SZCS#FORMAT#", "AT^GT_CM=FACTORY#", "AT^GT_CM=RELAY#"):
            self.assertEqual(safety.classificar(t).nivel, safety.CRITICO, t)
        for t in ("AT^GT_CM=HBT#", "AT^GT_CM=PARAM#", "AT^GT_CM=SENALM#", "AT^GT_CM=MOVING#", "AT^GT_CM=BATALM#", "AT^GT_CM=ACCALM#", "AT^GT_CM=ACCOFFALM#"):
            self.assertEqual(safety.classificar(t).nivel, safety.LEITURA, t)

    def test_escritas_de_alarme_validam_faixas(self):
        from rastreador.catalogo import montar_escrita
        self.assertEqual(montar_escrita("movimento", raio=500, canal=1), "AT^GT_CM=MOVING,ON,500,1#")
        for cid, kw in (("movimento", dict(raio=99, canal=1)), ("acc_liga_alarme", dict(canal3=4)), ("bateria_baixa", dict(canal01=2))):
            with self.assertRaises(ValueError): montar_escrita(cid, **kw)


class InterfaceNoWindows(unittest.TestCase):
    """O pyserial no Windows escreve a interface como 'x.NN' (NN = hex de MI_NN lido como decimal)."""

    class P:
        def __init__(self, location="", hwid=""):
            self.location, self.hwid = location, hwid

    def test_formatos_de_linux_e_windows(self):
        from rastreador.ports import numero_interface as n
        self.assertEqual(n(self.P("1-2:1.32")), 32)            # Linux: Quectel, interface do app
        self.assertEqual(n(self.P("3-1:1.4")), 4)
        self.assertEqual(n(self.P("1-2:x.20")), 32)            # Windows: MI_20 -> 'x.20' -> 0x20 = 32
        self.assertEqual(n(self.P("1-2:x.4")), 4)              # Windows: MI_04 -> 'x.4'
        self.assertEqual(n(self.P("1-2:x.10")), 16)
        self.assertEqual(n(self.P("", "USB\\VID_2C7C&PID_0901&MI_20\\7&1")), 32)
        self.assertIsNone(n(self.P("1-2", "USB VID:PID=2C7C:0901")))
