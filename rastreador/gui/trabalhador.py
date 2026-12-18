"""Uma única thread dona do enlace serial. A interface só enfileira pedidos e recebe sinais.

Nunca toque em widgets aqui. `ao_evento` roda na thread leitora da serial: só emite sinal.
"""
from __future__ import annotations

import errno
import queue
import threading
import time
from typing import Callable

from PySide6.QtCore import QObject, Signal

from .. import atys, deteccao, modem_at, parsers, ports
from ..armazenamento import salvar_backup
from ..j16 import ConfirmacaoNecessaria, J16
from ..leitura import ORDEM, Estado, ler_tudo
from ..registro import Registro
from ..transport import Desconectado, Enlace, Evento

TEMPO_MAX_REINICIO = 90.0
QUEDAS_MAX = 4                  # quedas seguidas dentro da janela abaixo: depois disso a reconexão automática para
JANELA_QUEDAS = 300.0


class Trabalhador(QObject):
    evento = Signal(object)            # Evento (tx/rx/nmea/sistema)
    estado = Signal(object)            # Estado (após ler tudo)
    conexao = Signal(str, str)         # estado: desconectado|procurando|conectando|conectado|reiniciando|reconectando|erro ; detalhe
    resposta = Signal(str, list)       # texto enviado, linhas
    varredura = Signal(object)         # list[Sonda]
    progresso = Signal(str, int, int)
    aviso = Signal(str)
    gps = Signal(object)               # parsers.Gps (NMEA acumulado)
    ocupado = Signal(bool)
    teste = Signal(str, bool, str)     # chave do teste, passou?, explicação
    linha = Signal(object)             # modem_at.Linha (modo modem AT)
    modo = Signal(str)                 # j16 | atys | modem_at: o perfil do firmware encontrado
    gravacao = Signal(bool, str)       # (tudo certo?, resumo) depois de uma gravação ATYS
    atys = Signal(object)              # atys.Leitura (perfil ATYS: J16 com módulo SimCom, só leitura)
    campos_lidos = Signal(list)        # ids lidos a pedido do usuário (a janela preenche só esses campos)

    def __init__(self, fabrica_enlace: Callable[..., object] = Enlace) -> None:
        super().__init__()
        self._fabrica = fabrica_enlace
        self._fila: queue.Queue = queue.Queue()
        self._enlace = None
        self._j16: J16 | None = None
        self._ultimo: Estado | None = None
        self._chave: tuple[str, str, int | None] | None = None
        self._acum = parsers.AcumuladorGps()
        self._ultimo_gps = 0.0
        self._thread = threading.Thread(target=self._rodar, name="trabalhador", daemon=True)
        self._demo = fabrica_enlace is not Enlace
        self._perfil = "j16"
        self._ultima_atys = None
        self._mudo = False                 # leituras internas não vão para o log do usuário
        self._cancelar_religar = False     # o usuário mandou desconectar: nada de reconectar sozinho
        self._quedas: list[float] = []
        self.registro = Registro(ativo=not self._demo)      # quedas e comandos em disco (desligado na demonstração e nos testes)

    # ---- API usada pela interface (thread da GUI)
    def iniciar(self) -> None:
        self._thread.start()

    def pedir(self, *job) -> None:
        if job and job[0] == "desconectar":
            # Não espera a fila: um job longo (leitura, lote) seguraria a porta aberta depois do clique.
            self._cancelar_religar = True
            enlace = self._enlace
            if enlace is not None:
                try:
                    enlace.fechar()
                except Exception:
                    pass
        self._fila.put(job)

    def parar(self) -> None:
        self._fila.put(("sair",))
        self._thread.join(timeout=3)

    # ---- thread do trabalhador
    def _rodar(self) -> None:
        while True:
            job = self._fila.get()
            if job[0] == "sair":
                self._fechar()
                return
            self.ocupado.emit(True)
            try:
                getattr(self, "_job_" + job[0])(*job[1:])
            except Desconectado as e:
                self._perdeu(str(e))
            except ConfirmacaoNecessaria as e:  # defesa extra: a GUI deveria ter pedido antes
                self.aviso.emit(f"Bloqueado pela trava de segurança: {e}")
            except Exception as e:  # nunca matar a thread
                self.aviso.emit(f"Erro inesperado: {type(e).__name__}: {e}")
            finally:
                self.ocupado.emit(False)

    def _ao_evento(self, ev: Evento) -> None:
        if ev.tipo != "nmea": self.registro.escrever(ev.tipo, ev.texto)      # tudo vai ao disco, até o que o usuário não vê (leituras silenciosas)
        if not self._mudo or ev.tipo == "sistema":
            self.evento.emit(ev)
        if ev.tipo == "nmea" and self._acum.alimentar(ev.texto):
            agora = time.time()
            if agora - self._ultimo_gps > 0.5:
                self._ultimo_gps = agora
                self.gps.emit(self._acum.estado)

    def _perdeu(self, detalhe: str) -> None:
        self.registro.escrever("queda", detalhe)
        religar = self._perfil == "j16" and self._chave is not None and not self._cancelar_religar
        if self._cancelar_religar:             # a porta foi fechada pelo clique em Desconectar, não por queda
            self._fechar()
            self.conexao.emit("desconectado", "desconectado pelo usuário")
            return
        self._fechar()
        agora = time.time()
        self._quedas = [t for t in self._quedas if agora - t < JANELA_QUEDAS] + [agora]
        if not religar:
            self.conexao.emit("desconectado", f"conexão perdida: {detalhe}")
        elif len(self._quedas) > QUEDAS_MAX:
            self.conexao.emit("desconectado", f"A conexão caiu {len(self._quedas)} vezes em {int(JANELA_QUEDAS // 60)} minutos; a reconexão automática parou. "
                                              "Troque o cabo ou a porta USB e clique em Conectar.")
        else:
            try:
                self._reconectar([], queda=detalhe)
            except Desconectado:
                self._fechar()
                self.conexao.emit("desconectado", "a conexão caiu de novo durante a reconexão")
            except Exception as e:             # nunca matar a thread
                self._fechar()
                self.conexao.emit("desconectado", f"conexão perdida: {detalhe} ({type(e).__name__})")

    def _fechar(self) -> None:
        if self._enlace is not None:
            try:
                self._enlace.fechar()
            except Exception:
                pass
        self._enlace = self._j16 = None
        self._perfil = "j16"

    # ---- jobs
    def _job_varrer(self) -> None:
        self._cancelar_religar = False
        self.conexao.emit("procurando", "")
        for tentativa in range(4):
            if self._demo:
                papel = getattr(self._fabrica, "PAPEL", "j16")
                sondas = [deteccao.Sonda(ports.Porta("DEMO", "0000", "0000", None, "Demonstração", "aparelho de demonstração", "app"), papel)]
            else:
                sondas = deteccao.varrer()
            self.varredura.emit(sondas)
            j = next((s for s in sondas if s.papel == "j16"), None)
            if j:
                self._job_conectar(j.porta.dispositivo, (j.porta.vid, j.porta.pid, j.porta.interface))
                return
            a = next((s for s in sondas if s.papel == "atys"), None)
            if a:      # o rastreador fala ATYS (binário): vale mais que o AT de modem da porta vizinha
                self._job_conectar_atys(a.porta.dispositivo, (a.porta.vid, a.porta.pid, a.porta.interface))
                return
            ocupadas = any(s.papel == "erro" and s.erro == "ocupada" for s in sondas)
            if not ocupadas or tentativa == 3:
                break
            # O ModemManager costuma segurar as portas por alguns segundos depois que o aparelho é plugado.
            self.aviso.emit(f"Porta ocupada (provavelmente o ModemManager testando o aparelho). Tentando de novo… ({tentativa + 1}/3)")
            time.sleep(4.0)
        erros = {s.erro for s in sondas if s.papel == "erro"}
        modem = next((s for s in sondas if s.papel == "at"), None)
        if modem and not erros and any(ports.espera_app_j16(s.porta.vid, s.porta.pid) for s in sondas):
            # Este VID:PID costuma rodar o app J16, que leva ~30 s para subir depois do modem: não rotular como "sem J16".
            self.conexao.emit("desconectado", "O modem já responde, mas o app J16 ainda não (pode estar iniciando, cerca de 30 s). "
                                              "Espere um pouco e clique em Conectar de novo.")
            return
        if modem and not erros:
            # Não é firmware J16, mas é um modem AT: lê a identidade e a linha (só consultas) em vez de desistir.
            self._job_conectar_modem(modem.porta.dispositivo, (modem.porta.vid, modem.porta.pid, modem.porta.interface))
            return
        if "permissao" in erros:
            self.conexao.emit("erro", "permissao")
        elif "ocupada" in erros:
            self.conexao.emit("erro", "ocupada")
        elif modem:
            self.conexao.emit("desconectado", f"Achei um modem {modem.porta.fabricante} que responde a AT, mas nenhuma porta respondeu ao protocolo do J16 "
                                              "(AT^GT_CM). Este aparelho pode estar com outro firmware.")
        elif not sondas:
            self.conexao.emit("desconectado", "Nenhum modem USB encontrado. Confira o cabo (de dados) e se o aparelho está ligado.")
        else:
            self.conexao.emit("desconectado", "Nenhum J16 respondeu em nenhuma porta. Tente escolher a porta manualmente na lista.")

    def _job_porta(self, dispositivo: str) -> None:
        """Conecta numa porta escolhida pelo usuário (sem sondar as outras)."""
        chave = None
        self._cancelar_religar = False
        if not self._demo:
            for p in ports.listar():
                if p.dispositivo == dispositivo:
                    chave = (p.vid, p.pid, p.interface)
                    self._fechar()
                    papel = deteccao.sondar(p).papel
                    if papel == "atys":                        # a porta escolhida fala ATYS (J16 com módulo SimCom)
                        self._job_conectar_atys(dispositivo, chave); return
                    if papel == "at":                          # a porta escolhida fala AT padrão, não J16
                        self._job_conectar_modem(dispositivo, chave); return
        self._job_conectar(dispositivo, chave)

    def _job_conectar(self, dispositivo: str, chave: tuple | None = None, ler: bool = True) -> None:
        self._fechar()
        self.conexao.emit("conectando", dispositivo)
        enlace = self._fabrica(dispositivo, ao_evento=self._ao_evento)
        try:
            enlace.abrir()
        except PermissionError:
            self.conexao.emit("erro", "permissao"); return
        except OSError as e:
            self.conexao.emit("erro", "permissao" if e.errno == errno.EACCES else "ocupada" if e.errno in (errno.EBUSY, errno.EAGAIN) else f"outro:{e}"); return
        except Exception as e:  # SerialException
            txt = str(e).lower()
            self.conexao.emit("erro", "permissao" if "permission" in txt else "ocupada" if ("busy" in txt or "exclusively lock" in txt) else f"outro:{e}"); return
        self._enlace, self._j16, self._chave = enlace, J16(enlace), chave
        self._perfil = "j16"
        self.modo.emit("j16")
        self.conexao.emit("conectado", dispositivo)
        if ler:
            self._job_ler()

    def _job_conectar_modem(self, dispositivo: str, chave: tuple | None = None) -> None:
        """Perfil 'modem AT': a porta fala AT padrão (SIMCom, Quectel...) e não o protocolo J16. Só leitura da linha."""
        self._fechar()
        self.conexao.emit("conectando", dispositivo)
        enlace = self._fabrica(dispositivo, ao_evento=self._ao_evento)
        try:
            enlace.abrir()
        except PermissionError:
            self.conexao.emit("erro", "permissao"); return
        except Exception as e:
            txt = str(e).lower()
            self.conexao.emit("erro", "permissao" if "permission" in txt else "ocupada" if ("busy" in txt or "exclusively lock" in txt) else f"outro:{e}"); return
        self._enlace, self._j16, self._chave, self._perfil = enlace, J16(enlace), chave, "modem_at"
        self.modo.emit("modem_at")
        self.conexao.emit("conectado", dispositivo)
        if not self._job_ler_modem():
            self._fechar()
            self.conexao.emit("desconectado", f"A porta {dispositivo} não respondeu como um modem AT. Escolha outra porta na lista de dispositivos.")

    def _job_ler_modem(self) -> bool:
        if not self._enlace:
            self.conexao.emit("desconectado", "sem conexão"); return False
        self._mudo = True
        try:
            L = modem_at.ler_linha(self._enlace, lambda c, n, t: self.progresso.emit(c, n, t))
        finally:
            self._mudo = False
        if not L.valida:
            return False
        self.linha.emit(L)
        return True

    def _job_conectar_atys(self, dispositivo: str, chave: tuple | None = None) -> None:
        """Perfil ATYS (J16 com módulo SimCom): protocolo binário, SÓ LEITURA (nenhum quadro de escrita existe no app)."""
        self._fechar()
        self.conexao.emit("conectando", dispositivo)
        fabrica = self._fabrica if self._demo else atys.EnlaceAtys
        enlace = fabrica(dispositivo, ao_evento=self._ao_evento)
        try:
            enlace.abrir()
        except Exception as e:
            self.conexao.emit("erro", atys.erro_de_abertura(e)); return
        self._enlace, self._j16, self._chave, self._perfil = enlace, None, chave, "atys"
        self.modo.emit("atys")
        self.conexao.emit("conectado", dispositivo)
        if not self._job_ler_atys():
            self._fechar()
            self.conexao.emit("desconectado", f"A porta {dispositivo} não respondeu ao protocolo ATYS. Escolha outra porta na lista de dispositivos.")

    def _job_ler_atys(self) -> bool:
        if not self._enlace:
            self.conexao.emit("desconectado", "sem conexão"); return False
        self._mudo = True
        try:
            L = atys.ler_rastreador(self._enlace, lambda c, n, t: self.progresso.emit(c, n, t))
        finally:
            self._mudo = False
        if not L.valida:
            return False
        self._ultima_atys = L
        self.atys.emit(L)
        self.estado.emit(atys.para_estado(L))      # a tabela do Lote lê daqui (sempre somente leitura)
        return True

    def _job_monitor_atys(self) -> None:
        """Atualiza só o monitor do perfil ATYS (leitura rápida, usada pelo Monitorar e pelos testes)."""
        if self._perfil != "atys" or self._enlace is None:
            return
        self._mudo = True
        try:
            L = atys.atualizar_monitor(self._enlace, self._ultima_atys)
        finally:
            self._mudo = False
        if L is None:
            self.aviso.emit("O aparelho não respondeu ao monitor. Tente de novo.")
            return
        self._ultima_atys = L
        self.atys.emit(L)

    def _job_gravar_atys(self, pares: list) -> None:
        """Grava no perfil ATYS. SÓ chega aqui depois de a janela mostrar o diálogo e o usuário clicar em Gravar.
        Uma chave por quadro, valida tudo antes de enviar o primeiro, confere relendo e nunca reinicia nem aciona o relé."""
        if self._perfil != "atys" or self._enlace is None:
            self.aviso.emit("Gravação ATYS indisponível: não há rastreador ATYS conectado."); return
        pares = [(str(k), str(v)) for k, v in pares]
        try:
            for k, v in pares: atys.validar_valor(k, v)
        except ValueError as e:
            self.gravacao.emit(False, f"Nada foi enviado: {e}"); return
        if not pares:
            self.gravacao.emit(False, "Nada para gravar."); return
        if self._ultima_atys is not None:
            try: salvar_backup(atys.para_estado(self._ultima_atys))
            except OSError: pass
        falhas = []
        for k, v in pares:
            r = self._enlace.escrever([(k, v)], confirmado=True)
            if r is None: falhas.append(f"{k}: o aparelho não respondeu à gravação")
            elif r.tipo == atys.ACK_NAO_SUPORTADO: falhas.append(f"{k}: este firmware não aceita essa gravação")
        self._mudo = True
        try:
            conf = {}
            for k, v in pares:
                if k == "PWPPP": continue                      # a senha não tem leitura: não dá para conferir
                lido, motivo = atys.ler_chave(self._enlace, k)
                conf[k] = lido
                if lido is None: falhas.append(f"{k}: não consegui reler para conferir ({motivo})")
                elif lido != v: falhas.append(f"{k}: gravei {v}, mas o aparelho mostra {lido}")
        finally:
            self._mudo = False
        self._job_ler_atys()                                    # atualiza telas e a tabela do Lote
        ok = not falhas
        self.gravacao.emit(ok, ("Gravado e conferido: " + ", ".join(k for k, _ in pares) + ("." if not any(k == "PWPPP" for k, _ in pares) else " (a senha não pode ser conferida)."))
                           if ok else "Atenção: " + " · ".join(falhas))

    def _job_desconectar(self) -> None:
        self._fechar()
        self._quedas.clear()
        self.conexao.emit("desconectado", "desconectado pelo usuário")

    def _job_checar(self) -> None:
        """A janela chama quando o log avisa que a porta caiu."""
        if self._enlace is not None and not self._enlace.aberta:
            self._perdeu("a porta foi fechada (o aparelho pode ter reiniciado)")

    def _job_ler(self) -> None:
        if self._perfil == "atys":
            if not self._job_ler_atys():
                self.aviso.emit("O rastreador não respondeu à leitura agora. Tente de novo.")
            return
        if self._perfil == "modem_at":
            if not self._job_ler_modem():
                self.aviso.emit("O modem não respondeu à leitura agora. Tente de novo.")
            return
        self._job_ler_campos(list(ORDEM))

    def _job_ler_campos(self, ids: list[str]) -> None:
        """Lê só `ids`, em silêncio (não polui o log). A janela só preenche o que foi pedido."""
        if self._perfil == "atys":
            self.aviso.emit("Leitura por campos não se aplica ao perfil ATYS; use Ler tudo."); return
        if not self._j16:
            self.conexao.emit("desconectado", "sem conexão"); return
        self._mudo = True
        try:
            est = ler_tudo(self._j16, lambda c, n, t: self.progresso.emit(c, n, t), ids=ids, base=self._ultimo)
        finally:
            self._mudo = False
        if not est.brutos:
            self.aviso.emit("A porta abriu, mas o aparelho não respondeu ao protocolo do J16. Escolha outra porta na lista de dispositivos.")
        self._ultimo = est
        self.estado.emit(est)
        self.campos_lidos.emit(list(ids))

    def _job_enviar(self, texto: str, confirmado: bool) -> None:
        if self._perfil == "atys":
            self.aviso.emit("Este aparelho fala ATYS (binário): o console de texto e as gravações não se aplicam. O app só lê."); return
        if not self._j16:
            self.aviso.emit("Sem conexão com o aparelho."); return
        linhas = self._j16.enviar(texto, confirmado=confirmado, timeout=5.0)
        self.resposta.emit(texto, linhas)

    def _job_gpstc(self) -> None:
        """Arma o NMEA ao vivo. Só chamado depois de o usuário confirmar na janela."""
        self._job_enviar("AT^GT_CM=GPSTC#", True)

    def _job_gravar(self, comandos: list[str], reinicia: bool, conferir: list[str] | None = None) -> None:
        """Grava e PARA. Só relê o que for pedido em `conferir` (ids); reconecta se o aparelho reinicia."""
        if self._perfil != "j16":
            self.aviso.emit("Gravação indisponível: este perfil (" + self._perfil + ") é somente leitura."); return
        if not self._j16:
            self.aviso.emit("Sem conexão com o aparelho."); return
        if self._ultimo is not None and self._ultimo.brutos:
            salvar_backup(self._ultimo)
        enviados, faltaram = 0, []
        for n, c in enumerate(comandos):
            try:
                self.resposta.emit(c, self._j16.enviar(c, confirmado=True, timeout=5.0))
                enviados += 1
            except Desconectado:
                # o aparelho começou a reiniciar antes do fim do lote: não reenvia sozinho, só avisa o que faltou
                faltaram = comandos[n:]
                break
        if len(comandos) > 1:
            if faltaram:
                self.aviso.emit(f"Lote: {enviados} de {len(comandos)} comandos chegaram; o aparelho reiniciou antes de receber: " + " ; ".join(faltaram))
            else:
                self.aviso.emit(f"Lote enviado: {enviados} comandos recebidos pelo aparelho.")
        if reinicia or faltaram:
            self._reconectar(conferir or [])
        elif conferir:
            self._job_ler_campos(conferir)

    def _job_teste_timer(self) -> None:
        """Grava um TIMER diferente (+5 s no 1º valor), confere, e SEMPRE restaura o original e confere de novo."""
        if not self._j16:
            self.teste.emit("timer", False, "Sem conexão com o aparelho."); return
        self._job_ler_campos(["timer"])
        orig = self._ultimo.timer if self._ultimo else None
        if not orig:
            self.teste.emit("timer", False, "Não consegui ler o intervalo atual; nada foi gravado."); return
        novo = (orig[0] + 5 if orig[0] + 5 <= 18000 else orig[0] - 5, orig[1])
        cmd = f"AT^GT_CM=TIMER,{novo[0]},{novo[1]}#"
        volta = f"AT^GT_CM=TIMER,{orig[0]},{orig[1]}#"
        if self._ultimo.brutos:
            salvar_backup(self._ultimo)
        ok1 = ok2 = False
        try:
            self.resposta.emit(cmd, self._j16.enviar(cmd, confirmado=True, timeout=5.0))
            self._job_ler_campos(["timer"])
            ok1 = self._ultimo.timer == novo
        finally:
            self.resposta.emit(volta, self._j16.enviar(volta, confirmado=True, timeout=5.0))
            self._job_ler_campos(["timer"])
            ok2 = self._ultimo.timer == orig
        if ok1 and ok2:
            self.teste.emit("timer", True, f"Gravou {novo[0]} s, conferiu, voltou para {orig[0]} s e conferiu de novo.")
        else:
            self.teste.emit("timer", False, f"Gravação {'ok' if ok1 else 'NÃO confirmada'}; restauração {'ok' if ok2 else 'NÃO confirmada'}. Valor original era {orig[0]},{orig[1]}.")

    def _esperar_sumir(self, chave: tuple) -> bool:
        """Depois de gravar algo que reinicia, o J16 responde 'vai reiniciar em 1 minuto' e continua no ar. Reconectar já é reconectar no aparelho
        que ainda não caiu: a queda de verdade vem depois e parece defeito. Aqui espera a porta sumir (no máximo TEMPO_MAX_REINICIO).
        False = o usuário cancelou. Se o aparelho não sair do ar a tempo, segue em frente e conecta no que estiver lá."""
        t0 = time.time()
        while time.time() - t0 < TEMPO_MAX_REINICIO:
            if self._cancelar_religar:
                self.conexao.emit("desconectado", "desconectado pelo usuário"); return False
            try:
                no_ar = any((p.vid, p.pid, p.interface) == chave for p in ports.listar())
            except Exception:
                no_ar = True
            if not no_ar:
                self.registro.escrever("reinicio", f"o aparelho saiu do ar {time.time() - t0:.0f} s depois da gravação")
                return True
            time.sleep(1.0)
        self.registro.escrever("reinicio", f"o aparelho não saiu do ar em {TEMPO_MAX_REINICIO:.0f} s; conectando mesmo assim")
        return True

    def _reconectar(self, conferir: list[str], queda: str = "") -> None:
        """Depois de gravar algo que reinicia (ou de uma queda): espera a USB voltar (mesmo VID:PID/interface, não o mesmo nome de porta)."""
        imei = self._ultimo.imei if self._ultimo else None
        chave = self._chave
        self._fechar()
        if queda:
            self.conexao.emit("reconectando", f"a conexão caiu ({queda}); tentando reconectar")
        else:
            self.conexao.emit("reiniciando", "o aparelho reinicia em até 1 minuto; o app espera ele sair do ar e voltar")
            if not self._demo and chave and not self._esperar_sumir(chave):
                return                                           # o usuário mandou desconectar enquanto esperava
        fim = time.time() + TEMPO_MAX_REINICIO
        while time.time() < fim:
            if self._cancelar_religar:
                self.conexao.emit("desconectado", "desconectado pelo usuário")
                return
            time.sleep(2.0)
            if self._demo:
                self._job_conectar("DEMO", chave, ler=False)
                break
            achadas = [p for p in ports.listar() if chave and (p.vid, p.pid, p.interface) == chave]
            if not achadas:
                continue
            s = deteccao.sondar(achadas[0])
            if s.papel != "j16":
                continue
            self._job_conectar(s.porta.dispositivo, chave, ler=False)
            break
        else:
            self.conexao.emit("desconectado", "o aparelho não voltou em 90 s" if not queda else "o aparelho não voltou em 90 s. Confira o cabo e clique em Conectar.")
            return
        if not self._j16:
            return
        # confere em silêncio que é o mesmo aparelho (1 comando) e só lê o que foi pedido
        ids = ["imei"] + [c for c in conferir if c != "imei"]
        self._job_ler_campos(ids)
        if self._ultimo and imei and self._ultimo.imei and self._ultimo.imei != imei:
            self.aviso.emit("ATENÇÃO: o IMEI mudou depois do reinício; pode ser outro aparelho conectado.")
