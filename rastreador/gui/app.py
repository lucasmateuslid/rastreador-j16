"""Ponto de entrada: `rastreador-j16` (ou `python -m rastreador.gui`)."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="rastreador-j16", description="Bancada de testes e configurador de rastreadores J16")
    ap.add_argument("--demo", action="store_true", help="usa um aparelho fictício (sem serial)")
    ap.add_argument("--demo-atys", action="store_true", help="usa um rastreador fictício com protocolo ATYS (J16 SimCom), sem serial")
    ap.add_argument("--demo-modem", action="store_true", help="usa um modem AT fictício (parecido com um SIMCom), sem serial")
    ap.add_argument("--smoke", metavar="PASTA", help="modo de verificação: conecta (somente leitura), tira capturas de todas as abas e sai")
    a = ap.parse_args(argv)
    if a.smoke or a.demo or a.demo_modem or a.demo_atys:               # capturas e demonstração não gravam nos dados reais
        import tempfile
        os.environ.setdefault("RASTREADOR_DADOS", tempfile.mkdtemp(prefix="rastreador-demo-"))
    if a.smoke:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from .. import demo
    from ..transport import Enlace
    from .janela import Janela
    from .trabalhador import Trabalhador

    app = QApplication(sys.argv[:1])
    app.setApplicationName("Bancada J16")
    a.demo = a.demo or a.demo_modem or a.demo_atys
    trab = Trabalhador(demo.EnlaceDemoAtys if a.demo_atys else demo.EnlaceDemoModem if a.demo_modem else demo.EnlaceDemo if a.demo else Enlace)
    trab.iniciar()
    jan = Janela(trab, demo=a.demo)
    jan.show()
    if a.smoke:
        return _smoke(app, jan, trab, Path(a.smoke))
    jan.conectar_auto()
    return app.exec()


def _smoke(app, jan, trab, pasta: Path) -> int:
    from PySide6.QtCore import QEventLoop, QTimer
    pasta.mkdir(parents=True, exist_ok=True)
    loop = QEventLoop()
    trab.estado.connect(lambda _e: loop.quit())
    trab.conexao.connect(lambda est, _d: loop.quit() if est in ("erro", "desconectado") else None)
    QTimer.singleShot(45000, loop.quit)
    jan.conectar_auto()
    loop.exec()
    ok = jan.estado is not None or jan.linha is not None or jan.atys is not None
    print("leitura:", "OK" if ok else "sem estado", "| conexão:", jan.s_conexao.text())
    from PySide6.QtCore import QSize
    if jan.modo != "j16":
        return _smoke_modem(app, jan, pasta)
    # preenche a Configuração como se o usuário tivesse clicado em "Ler marcados" (só leituras)
    for k, c in jan.paginas["config"].chk.items(): c.setChecked(True)
    for aba in range(jan.paginas["config"].abas.count()):
        jan.paginas["config"].abas.setCurrentIndex(aba)
        jan.paginas["config"]._ler()
        QTimer.singleShot(2500, loop.quit); loop.exec()
    for c in jan.paginas["config"].chk.values(): c.setChecked(False)
    jan.paginas["analise"].grade  # noqa
    for sec in jan.paginas["analise"].s.values(): sec.abrir()
    jan.mostrar_console(True)
    if jan.demo:                                      # tabela de exemplo para a captura do Lote (só em demonstração, dados fictícios)
        import copy
        pl = jan.paginas["lote"]
        for cid in ("timer", "apn"): pl.marcas[cid].setChecked(True)
        pl.entradas[("apn", "apn")].setText("apn.exemplo"); pl._mudou("apn", True)
        for i, (sit, obs) in enumerate([("conferido", ""), ("diferente", "APN: tem 'outro.apn', modelo 'apn.exemplo'"), ("igual", ""), ("interrompido", "a conexão caiu antes da conferência: leia o aparelho de novo")], 1):
            e2 = copy.deepcopy(jan.estado); e2.imei = f"11111111111{i:04d}"; e2.iccid = f"8900000000000000{i:04d}"
            pl.tabela.registrar(e2, sit, obs)
        pl._refazer_tabela()
    for tam in ((1024, 640), (1600, 900)):
        jan.resize(QSize(*tam)); app.processEvents()
        for tema in ("light", "dark"):
            jan.aplicar_tema(tema)
            paginas = [("visao", None), ("analise", None), ("lote", None), ("testes", None), ("avancado", None)]
            for chave, _x in paginas:
                jan.ir(chave); app.processEvents()
                f = pasta / f"{tam[0]}-{tema}-{chave}.png"; jan.grab().save(str(f)); print("salvo", f)
            jan.ir("config")
            for aba in range(jan.paginas["config"].abas.count()):
                jan.paginas["config"].abas.setCurrentIndex(aba); app.processEvents()
                f = pasta / f"{tam[0]}-{tema}-config{aba}.png"; jan.grab().save(str(f)); print("salvo", f)
    jan.close()
    return 0 if ok else 1


def _smoke_modem(app, jan, pasta: Path) -> int:
    from PySide6.QtCore import QSize
    for tam in ((1024, 640), (1600, 900)):
        jan.resize(QSize(*tam)); app.processEvents()
        for tema in ("light", "dark"):
            jan.aplicar_tema(tema); jan.ir("visao"); app.processEvents()
            f = pasta / f"modem-{tam[0]}-{tema}.png"; jan.grab().save(str(f)); print("salvo", f)
            if jan.modo == "atys":
                jan.ir("lote"); app.processEvents()
                f = pasta / f"atys-lote-{tam[0]}-{tema}.png"; jan.grab().save(str(f)); print("salvo", f)
    jan.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
