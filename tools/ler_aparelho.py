#!/usr/bin/env python3
"""Lê o J16 conectado usando o núcleo (SÓ LEITURA) e imprime um resumo + log."""
import sys
from rastreador import parsers, ports
from rastreador.j16 import J16
from rastreador.transport import Enlace

alvo = [p for p in ports.listar() if p.dica == "app"]
if len(sys.argv) > 1:
    disp = sys.argv[1]
elif alvo:
    disp = alvo[0].dispositivo
else:
    sys.exit("nenhuma porta com dica de J16; passe a porta como argumento")

enl = Enlace(disp)
enl.abrir()
try:
    j = J16(enl)
    print("identidade:", j.identidade())
    print("apn       :", parsers.parse_apn(j.ler("apn")))
    print("servidor  :", j.ler("servidor"))
    print("timer     :", j.ler("timer"))
    print("protocolo :", j.ler("protocolo"))
    print("status    :", parsers.parse_status(j.ler("status")))
finally:
    enl.fechar()
print("\n--- log ---\n" + enl.exportar_log())
