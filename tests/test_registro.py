"""Registro em disco: nada sensível entra, texto externo não forja linha, tamanho limitado, só o dono lê."""
import os
os.environ.setdefault("RASTREADOR_SEM_REGISTRO", "1")           # o padrão fica desligado; os testes abaixo passam pasta própria
import stat
import tempfile
import unittest
from pathlib import Path

from rastreador.registro import MAX_LINHA, Registro, limpar


class Limpeza(unittest.TestCase):
    def test_senha_de_apn_some_nos_dois_formatos(self):
        self.assertNotIn("segredo", limpar("AT^GT_CM=APN,vivo.br,vivo,segredo#"))
        self.assertNotIn("segredo", limpar("APN:vivo.br,vivo,segredo; SET APN:vivo.br,vivo,segredo;IPv4"))
        self.assertNotIn("segredo", limpar("SZCS#SERVIP=1.2.3.4#SERVPORT=5#APN=x#USERPPP=u#PWPPP=segredo"))
        self.assertIn("vivo.br", limpar("APN,vivo.br,vivo,segredo#"))               # o resto continua útil

    def test_apn_sem_senha_fica_intacto(self):
        self.assertEqual(limpar("APN:1iot.net,,;"), "APN:1iot.net,,;")

    def test_identificadores_so_com_quatro_ultimos(self):
        t = limpar("IMEI:869731052597291;ICCID:89556800000004745250;IMSI:724680000474525")
        for inteiro in ("869731052597291", "89556800000004745250", "724680000474525"):
            self.assertNotIn(inteiro, t)
        self.assertIn("7291", t); self.assertIn("5250", t); self.assertIn("4525", t)

    def test_nao_forja_linha_nem_leva_controle(self):
        t = limpar("ok\n2026-01-01 00:00:00 estado conectado\r\x1b[31mfalso\x00")
        self.assertNotIn("\n", t); self.assertNotIn("\r", t); self.assertNotIn("\x1b", t); self.assertNotIn("\x00", t)

    def test_endereco_do_servidor_some_mas_a_porta_fica(self):
        for t in ("AT^GT_CM=SERVER,0,167.99.117.128,5023,0#", "Currently in use Server:0,167.99.117.128,5023,0;", "SZCS#SERVIP=167.99.117.128#SERVPORT=5023",
                  "TrackerKing_J16;IMEI:1;IP:167.99.117.128,5023;gps:0;"):
            with self.subTest(t):
                r = limpar(t); self.assertNotIn("167.99.117.128", r); self.assertIn("5023", r)

    def test_numero_longo_qualquer_e_mascarado(self):
        self.assertNotIn("8697310525972912", limpar("IMEISV:8697310525972912"))           # 16 dígitos
        self.assertNotIn("123456789012345678901", limpar("x 123456789012345678901 y"))    # 21 dígitos
        self.assertEqual(limpar("TIMER:60,14400"), "TIMER:60,14400")

    def test_padrao_desligado_nos_testes(self):
        self.assertFalse(Registro().ativo)                                                  # sem pasta: respeita RASTREADOR_SEM_REGISTRO

    def test_linha_longa_e_cortada(self):
        self.assertLessEqual(len(limpar("x" * 5000)), MAX_LINHA + 1)


class Arquivo(unittest.TestCase):
    def test_escreve_gira_e_so_o_dono(self):
        with tempfile.TemporaryDirectory() as d:
            r = Registro(Path(d) / "logs", max_bytes=300)
            for i in range(30): r.escrever("tx", f"AT^GT_CM=TIMER,{i},60#")
            self.assertTrue(r.arquivo.exists()); self.assertTrue(r.arquivo.with_name(r.arquivo.name + ".1").exists())
            self.assertLess(r.arquivo.stat().st_size, 600)
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(r.arquivo.stat().st_mode), 0o600)
                self.assertEqual(stat.S_IMODE(r.arquivo.parent.stat().st_mode), 0o700)

    def test_desligado_nao_cria_nada(self):
        with tempfile.TemporaryDirectory() as d:
            r = Registro(Path(d) / "logs", ativo=False); r.escrever("tx", "x")
            self.assertFalse((Path(d) / "logs").exists())

    def test_erro_de_disco_nao_derruba(self):
        with tempfile.TemporaryDirectory() as d:
            ocupado = Path(d) / "arquivo"; ocupado.write_text("x")
            Registro(ocupado / "logs").escrever("tx", "x")          # a 'pasta' é um arquivo: tem que ser engolido

    def test_worker_real_grava_eventos_mascarados_e_ignora_nmea(self):
        import time
        from rastreador.gui.trabalhador import Trabalhador
        from rastreador.transport import Enlace, Evento
        with tempfile.TemporaryDirectory() as d:
            t = Trabalhador(Enlace)                       # não inicia a thread nem abre porta
            t.registro = Registro(Path(d))
            self.assertTrue(t.registro.ativo)
            agora = time.time()
            t._ao_evento(Evento(agora, "tx", "AT^GT_CM=APN,vivo.br,vivo,segredo#"))
            t._ao_evento(Evento(agora, "rx", "IMEI:869731052597291"))
            t._ao_evento(Evento(agora, "nmea", "$GPGGA,123519,4807.038,N"))
            t._ao_evento(Evento(agora, "sistema", "porta desconectada (o aparelho pode estar reiniciando)"))
            t._perdeu("a porta foi fechada")
            txt = t.registro.arquivo.read_text(encoding="utf-8")
        self.assertIn("porta desconectada", txt); self.assertIn("queda", txt); self.assertIn("7291", txt)
        self.assertNotIn("segredo", txt); self.assertNotIn("869731052597291", txt); self.assertNotIn("GPGGA", txt)

    def test_worker_de_demonstracao_nao_grava(self):
        from rastreador.demo import EnlaceDemo
        from rastreador.gui.trabalhador import Trabalhador
        self.assertFalse(Trabalhador(EnlaceDemo).registro.ativo)


if __name__ == "__main__":
    unittest.main()
