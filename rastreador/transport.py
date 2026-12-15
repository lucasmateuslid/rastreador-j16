"""Enlace serial com registro (log) de tudo que entra e sai.

Características que importam neste aparelho:
 * linhas NMEA ($G...) chegam sozinhas depois do GPSTC e se misturam às respostas
   de comando -> o leitor as separa e nunca as entrega ao `pedir()`;
 * gravações que reiniciam o aparelho derrubam a USB por ~30 s -> `Desconectado`
   é um estado normal, não um erro fatal.
"""
from __future__ import annotations

import os
import queue
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable

import serial

EOL = b"\r\n"


class Desconectado(Exception):
    pass


@dataclass
class Evento:
    t: float
    tipo: str      # tx | rx | nmea | sistema
    texto: str

    def formatado(self) -> str:
        hh = time.strftime("%H:%M:%S", time.localtime(self.t)) + f".{int(self.t * 1000) % 1000:03d}"
        seta = {"tx": "→", "rx": "←", "nmea": "≈", "sistema": "•"}.get(self.tipo, "?")
        return f"{hh} {seta} {self.texto}"


class Enlace:
    def __init__(self, dispositivo: str, baud: int = 115200,
                 ao_evento: Callable[[Evento], None] | None = None, max_log: int = 5000) -> None:
        self.dispositivo = dispositivo
        self.baud = baud
        self._ao_evento = ao_evento
        self.log: deque[Evento] = deque(maxlen=max_log)
        self._ser: serial.Serial | None = None
        self._fila: queue.Queue[str] = queue.Queue()
        self._trava = threading.Lock()
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None

    # ---- ciclo de vida
    def abrir(self) -> None:
        # exclusive=True (só POSIX): uma segunda janela/processo recebe EBUSY em vez de embaralhar as respostas
        extra = {"exclusive": True} if os.name == "posix" else {}
        self._ser = serial.Serial(self.dispositivo, self.baud, timeout=0.1, write_timeout=2, **extra)
        self._parar.clear()
        self._thread = threading.Thread(target=self._ler, name=f"leitor-{self.dispositivo}", daemon=True)
        self._thread.start()
        self._registra("sistema", f"aberta {self.dispositivo} a {self.baud} bps")

    def fechar(self) -> None:
        """Solta a porta já e de vez (vale também se o aparelho sumiu); pode ser chamado de qualquer thread e mais de uma vez."""
        self._parar.set()
        ser, self._ser = self._ser, None
        if ser is None:
            return
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1)
        self._soltar(ser)
        self._registra("sistema", "porta fechada")

    @staticmethod
    def _soltar(ser: serial.Serial) -> None:
        """Fecha o descritor e libera a trava exclusiva, mesmo se o close() do pyserial falhar."""
        try:
            ser.close()
        except Exception:
            pass
        fd = getattr(ser, "fd", None)
        if fd is not None and os.name == "posix":
            try:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_UN)
            except Exception:
                pass
            try:
                os.close(fd)
            except OSError:
                pass

    @property
    def aberta(self) -> bool:
        ser = self._ser
        return bool(ser and ser.is_open and self._thread and self._thread.is_alive())

    # ---- log
    def _registra(self, tipo: str, texto: str) -> None:
        ev = Evento(time.time(), tipo, texto)
        self.log.append(ev)
        if self._ao_evento:
            try:
                self._ao_evento(ev)
            except Exception:
                pass

    def exportar_log(self) -> str:
        return "\n".join(e.formatado() for e in self.log)

    # ---- leitura contínua
    def _ler(self) -> None:
        buf = b""
        while not self._parar.is_set():
            ser = self._ser
            try:
                dados = ser.read(512) if ser else b""
            except (serial.SerialException, OSError, TypeError, ValueError):
                if self._parar.is_set():          # fechada de propósito: não é queda
                    return
                self._registra("sistema", "porta desconectada (o aparelho pode estar reiniciando)")
                self._parar.set()
                if ser is not None and ser is self._ser:      # o aparelho sumiu: não deixa a porta presa até alguém mandar fechar
                    self._ser = None
                    self._soltar(ser)
                return
            if not dados:
                continue
            buf += dados
            while b"\n" in buf:
                linha, buf = buf.split(b"\n", 1)
                texto = linha.decode("latin-1").strip()
                if not texto:
                    continue
                if texto.startswith("$G") or texto.startswith("$B"):
                    self._registra("nmea", texto)
                else:
                    self._registra("rx", texto)
                    self._fila.put(texto)

    # ---- pedido/resposta
    def pedir(self, comando: str, timeout: float = 3.0, silencio: float = 0.35) -> list[str]:
        """Envia `comando` e devolve as linhas de resposta (sem NMEA espontânea).

        Termina quando passa `silencio` s sem linha nova (depois da 1ª) ou no `timeout`.
        """
        if not self.aberta:
            raise Desconectado(self.dispositivo)
        if "\r" in comando or "\n" in comando or not comando.isascii():
            raise ValueError("comando inválido: uma linha, só ASCII")
        with self._trava:
            while not self._fila.empty():
                self._fila.get_nowait()
            self._registra("tx", comando)
            ser = self._ser
            if ser is None:
                raise Desconectado(self.dispositivo)
            try:
                ser.write(comando.encode("ascii") + EOL)
            except (serial.SerialException, OSError, TypeError, ValueError) as e:
                raise Desconectado(str(e)) from e
            linhas: list[str] = []
            fim = time.time() + timeout
            ultimo = None
            while time.time() < fim:
                try:
                    linhas.append(self._fila.get(timeout=0.05))
                    ultimo = time.time()
                except queue.Empty:
                    if ultimo and time.time() - ultimo >= silencio:
                        break
                    if not self.aberta:
                        raise Desconectado(self.dispositivo)
            return linhas
