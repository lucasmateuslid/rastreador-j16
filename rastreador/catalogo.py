"""Catálogo de comandos do firmware J16 (AT^GT_CM=...#) como DADOS.

Cada entrada diz o que é, quão confiável é e o quanto é perigosa. A interface
lê este catálogo para montar telas, avisos e a ajuda; ninguém digita comando
solto sem passar por `safety.classificar`.

Selos de confiança (herdados de docs/COMANDOS_AT.md do projeto de referência):
  CONFIRMADO  testado em hardware real por AT/USB
  INFERIDO    veio de manual de SMS, convertido para o envoltório AT, não testado assim
  INCERTO     comando confirmado mas algum parâmetro é palpite
  NESTE_J16   confirmado NESTE projeto, neste hardware (EG915U / TrackerKing_J16)
"""
from __future__ import annotations

import re
from dataclasses import dataclass

CONFIRMADO, INFERIDO, INCERTO, NESTE_J16 = "confirmado", "inferido", "incerto", "confirmado neste aparelho"
ENVOLTORIO = "AT^GT_CM={}#"


@dataclass(frozen=True)
class Comando:
    id: str
    grupo: str
    titulo: str
    leitura: str | None          # corpo para consultar (sem envoltório) ou None
    escrita: str | None = None   # modelo com {campos}; None = só leitura
    selo: str = INFERIDO
    reinicia: bool = False
    nota: str = ""

    def texto_leitura(self) -> str:
        return ENVOLTORIO.format(self.leitura) if self.leitura else ""


def _c(*a, **k):  # atalho
    return Comando(*a, **k)


# Como o anti-jammer avisa (parâmetro M de JAMMER,ON,M#). Texto de fontes de mercado (Segmaps, Viggo); o canal SMS/ligação não pôde ser testado por USB.
MODOS_JAMMER = {0: "só GPRS (plataforma)", 1: "GPRS + SMS", 2: "GPRS + SMS + ligação"}

CATALOGO: tuple[Comando, ...] = (
    # --- identificação / chip
    _c("versao", "Aparelho", "Versão do firmware", "Version", selo=NESTE_J16,
       nota="Depois da versão pode vir 'ERROR:CMD is not compared.' — comportamento de fábrica."),
    _c("imei", "Aparelho", "IMEI do módulo", "IMEI", selo=NESTE_J16),
    _c("iccid", "Chip", "ICCID do chip (SIM)", "ICCID", selo=NESTE_J16,
       nota="ICCID:-1 significa sem chip ou chip não lido."),
    _c("apn", "Chip", "APN da operadora", "APN", "APN,{apn},{usuario},{senha}", NESTE_J16, reinicia=True,
       nota="Gravar reinicia o aparelho (~30 s sem USB)."),
    _c("status", "Aparelho", "Status em tempo real", "STATUS", selo=CONFIRMADO,
       nota="Carga, sinal GSM, GPRS, GPS, ACC, defesa."),
    _c("cxzt", "Aparelho", "Resumo completo", "CXZT", selo=CONFIRMADO),
    # --- servidor / protocolo
    _c("servidor", "Rede", "Servidor de monitoramento", "SERVER", "SERVER,{indice},{host},{porta},{flag}",
       CONFIRMADO, reinicia=True, nota="Dois slots (0 e 1); a leitura só mostra o ativo. Flag: 0 sempre visto, 1=UDP é hipótese."),
    _c("protocolo", "Rede", "Protocolo da plataforma (GT06SEL)", "SZCS#GT06SEL", "SZCS#GT06SEL={valor}#", CONFIRMADO,
       nota="0 = GT06, 1 = v1.8, 2 = v3. Os três foram vistos logando em servidor GT06."),
    _c("fuso", "Rede", "Fuso horário (GMT)", "GMT", "GMT,{ew},{h},{m}", CONFIRMADO, reinicia=True),
    # --- tempos / energia
    _c("timer", "Tempos", "Intervalo de envio (ignição ligada / desligada)", "TIMER", "TIMER,{t1},{t2}", CONFIRMADO,
       nota="Faixa aceita 5–18000 s (7200 gravado e lido neste aparelho). O manual do EC33/J16 diz T1 5–60 s e T2 5–1800 s: é a faixa recomendada, "
            "mas o firmware testado aceita mais."),
    _c("dormencia", "Tempos", "Intervalo parado (dormência)", "DORMANCY", "DORMANCY,{seg}", CONFIRMADO),
    _c("heartbeat", "Tempos", "Heartbeat (pacote de vida)", "HBT", "HBT,{t1},{t2}", INFERIDO,
       nota="Manual do EC33/J16: consulta HBT# (resposta 'HBT ACC ON:180s,ACC OFF:180s'). T1 = 60–300 SEGUNDOS com ignição ligada; "
            "T2 = 60–300 MINUTOS com ignição desligada (unidades diferentes). Ainda não testado por AT neste aparelho."),
    # --- alarmes
    _c("sos_alarme", "Alarmes", "Alarme SOS", "SOSALM", "SOSALM,ON,{canal}", CONFIRMADO),
    _c("velocidade", "Alarmes", "Alarme de velocidade", "SPEED", "SPEED,ON,{limite},{tempo},{canal}", CONFIRMADO),
    _c("energia", "Alarmes", "Corte da alimentação (POWERALM)", "POWERALM", "POWERALM,ON,{canal},{t1},{t2}", CONFIRMADO),
    _c("sos_numeros", "Alarmes", "Números de SOS", "SOS", "SOS,A,{n1},{n2},{n3}", CONFIRMADO),
    _c("central", "Alarmes", "Números de central", "CENTER", "CENTER,A,{num}", CONFIRMADO),
    _c("vibracao", "Alarmes", "Alarme de vibração", "SENALM", "SENALM,ON,{canal}", INFERIDO,
       nota="Manual do EC33/J16. Canal: 0 só GPRS, 1 SMS+GPRS, 2 GPRS+SMS+ligação. Desligar: SENALM,OFF."),
    _c("bateria_baixa", "Alarmes", "Alarme de bateria baixa", "BATALM", "BATALM,ON,{canal01}", INFERIDO,
       nota="Manual do EC33/J16. Canal: 0 só GPRS, 1 SMS+GPRS. Desligar: BATALM,OFF."),
    _c("movimento", "Alarmes", "Alarme de movimento (raio)", "MOVING", "MOVING,ON,{raio},{canal}", INFERIDO,
       nota="Manual do EC33/J16. Raio 100–1000 m; canal 0–2. Desligar: MOVING,OFF."),
    _c("acc_liga_alarme", "Alarmes", "Alarme de ignição ligada", "ACCALM", "ACCALM,ON,{canal3}", INFERIDO,
       nota="Manual do EC33/J16. Canal: 0 só GPRS, 1 GPRS+SMS, 2 GPRS+ligação, 3 os três. Desligar: ACCALM,OFF."),
    _c("acc_desliga_alarme", "Alarmes", "Alarme de ignição desligada", "ACCOFFALM", "ACCOFFALM,ON,{canal3}", INFERIDO,
       nota="Manual do EC33/J16, mesmos canais do alarme de ignição ligada. Desligar: ACCOFFALM,OFF."),
    _c("anti_jammer", "Alarmes", "Anti-jammer (ligar)", "JAMMER", "JAMMER,ON,{modo}", CONFIRMADO,
       nota="Ligar/desligar e trocar o modo CONFIRMADOS neste aparelho (resposta ACK:JAMMER:ON,1 OK; sem reinício). O significado dos modos vem de fontes de mercado, "
            "não do manual oficial: 0 só GPRS, 1 GPRS+SMS, 2 GPRS+SMS+ligação. O envio de SMS/ligação não foi testado."),
    _c("anti_jammer_off", "Alarmes", "Anti-jammer (desligar)", None, "JAMMER,OFF", CONFIRMADO,
       nota="Confirmado neste aparelho: responde ACK:JAMMER:OFF OK e a consulta volta a mostrar OFF,0."),
    _c("jamcfg", "Alarmes", "Anti-jammer: ajustes de detecção", "JAMCFG", "JAMCFG,{ciclo},{nivel},{pontos}", CONFIRMADO,
       nota="Confirmado neste aparelho: ACK:JAMCFG:30,17,5 e gravar responde '... OK'. Ciclo de detecção em segundos (padrão 30), nível de sinal (17) e pontos de frequência (5). "
            "As faixas aceitas não estão documentadas: só mexa se houver falso alarme ou o bloqueio não for detectado."),
    _c("jamrelay", "Alarmes", "Anti-jammer: ação do relé (só consulta)", "JAMRELAY", selo=CONFIRMADO,
       nota="Leitura confirmada neste aparelho: ACK:JAMRELAY:1,180,80,5,5,20,0 (modo do relé, tempo de bloqueio s, velocidade km/h, ligado s, desligado s, ciclos, fio amarelo). "
            "GRAVAR fica bloqueado: o aparelho não responde à gravação (não dá para confirmar) e o comando age no relé do veículo."),
    _c("defense", "Alarmes", "Defesa: tempo até entrar em modo defesa", "DEFENSE", "DEFENSE,{minutos}", CONFIRMADO,
       nota="Confirmado neste aparelho: DEFENSE:10 e gravar responde DEFENSE_OK. É um tempo (o PARAM# mostra 'Defense time:10'); a unidade em minutos vem de fonte de mercado. "
            "Não existe comando de armar/desarmar."),
    # --- economia de energia, ignição e vibração (leituras confirmadas no J16 real em 2026-12-16; gravações vêm de fontes de mercado)
    _c("sends", "Energia", "Minutos sem ignição até dormir (SENDS)", "SENDS", "SENDS,{min_sleep}", CONFIRMADO,
       nota="Confirmado neste aparelho: lê SENDS:3 e gravar responde SENDS_OK (leitura seguinte mostra o novo valor), sem reinício. Minutos sem ignição até o modo de economia (mínimo 1)."),
    _c("slpdisconnect", "Energia", "Conexão durante o sono (SLPDISCONNECT)", "SZCS#SLPDISCONNECT", "SZCS#SLPDISCONNECT={valor}#", CONFIRMADO,
       nota="Gravação confirmada neste aparelho (SETOK, sem reinício). O significado vem de fontes de mercado: 0 dorme e continua online; 1 dorme offline com SMS ativo; 2 dorme offline sem SMS (fontes de mercado). "
            "Com 1 ou 2 a plataforma deixa de receber dados até a ignição voltar."),
    _c("mtk_disslp", "Energia", "Modo de baixa energia (MTK_DISSLP)", "SZCS#MTK_DISSLP", "SZCS#MTK_DISSLP={tipo}#", CONFIRMADO,
       nota="Gravação confirmada neste aparelho (sem reinício). O significado vem de fontes de mercado: 1 continua online obedecendo TIMER e HBT; 0 fica totalmente offline depois do tempo de defesa (fontes de mercado)."),
    _c("gps_disslp", "Energia", "GPS durante o sono (GPS_DISSLP)", "SZCS#GPS_DISSLP", "SZCS#GPS_DISSLP={tipo}#", CONFIRMADO,
       nota="Gravação confirmada neste aparelho (sem reinício). O significado vem de fontes de mercado: 1 GPS sempre ligado; 0 desliga o GPS ao dormir para poupar bateria (fontes de mercado)."),
    _c("accline", "Ignição", "Fonte da ignição (ACCLINE, só consulta)", "SZCS#ACCLINE", selo=INFERIDO,
       nota="Leitura confirmada (ACCLINE:1). As fontes se contradizem sobre o sentido (uma diz 1 = fio ACC, outra diz 1 = acelerômetro), por isso o app só lê."),
    _c("vibl", "Vibração", "Sensibilidade da vibração (VIBL)", "SZCS#VIBL", "SZCS#VIBL={nvib}#", CONFIRMADO,
       nota="Gravação confirmada neste aparelho (VIBL:4 → 3 → 4, sem reinício). Nível 1 a 6, padrão 1 (fontes de mercado)."),
    _c("vibchk", "Vibração", "Janela de vibrações (VIBCHK, só consulta)", "SZCS#VIBCHK", selo=INFERIDO,
       nota="Leitura confirmada (VIBCHK=10:3): janela em segundos e número de vibrações dentro dela. Gravar responde 'set ok', mas o valor NÃO muda (testado com 10:4 e 10:5, "
            "com e sem esperar), por isso o app só lê."),
    # --- GPS
    _c("gps_ao_vivo", "GPS", "NMEA ao vivo (GPSTC)", "GPSTC", selo=CONFIRMADO,
       nota="Não existe comando para desarmar: depois da 1ª chamada o GPS só para ao reiniciar o aparelho."),
    _c("posicao", "GPS", "Última posição", "WHERE", selo=INFERIDO, nota="WHERE / POSITION / URL aparecem em fontes diferentes. O manual do EC33/J16 usa URL# (link do Google Maps)."),
    _c("parametros", "Aparelho", "Resumo dos parâmetros (PARAM)", "PARAM", selo=INFERIDO,
       nota="Manual do EC33/J16: devolve IMEI, TIMER, SENDS, HBT e Defense numa linha só."),
    # --- ações no veículo / manutenção (todas travadas)
    _c("corte_modo", "Relé", "Modo de corte do relé (SOURCE_OFF_TYPE)", "SZCS#SOURCE_OFF_TYPE", "SZCS#SOURCE_OFF_TYPE={tipo}#", INFERIDO,
       nota="Informado pelo usuário, ainda não testado aqui. Valor 1 = corta o relé NA HORA; valor 0 = só corta com o veículo abaixo de 20 km/h. "
            "Altera o comportamento de segurança do veículo."),
    _c("relay_bloquear", "Ações", "Bloquear veículo (relé)", None, "RELAY,1", INFERIDO,
       nota="IMOBILIZA O VEÍCULO. Nunca testado por AT/USB nos projetos de referência."),
    _c("relay_liberar", "Ações", "Liberar veículo (relé)", None, "RELAY,0", INFERIDO),
    _c("reiniciar", "Ações", "Reiniciar aparelho", None, "RESET", CONFIRMADO, reinicia=True),
    _c("limpar_backup", "Ações", "Limpar backup de posições", None, "CLEAR", INFERIDO),
    _c("fabrica", "Ações", "Restaurar de fábrica", None, "FACTORY", INFERIDO,
       nota="Nome de comando não confirmado. O manual do EC33/J16 chama a restauração de FORMAT (preserva IP, porta e APN); veja 'formato'."),
    _c("formato", "Ações", "Restaurar padrões (FORMAT)", None, "FORMAT", INFERIDO,
       nota="Manual do EC33/J16: restaura as configurações iniciais, exceto IP, porta e APN. APAGA seus ajustes (tempos, alarmes, fuso). Nunca testado aqui."),
)

POR_ID = {c.id: c for c in CATALOGO}


_HOST = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.\-]{0,251}[A-Za-z0-9])?$")
_LIMITES = {"t1": (5, 18000), "t2": (5, 18000), "porta": (1, 65535), "indice": (0, 1), "canal": (0, 2),
            "valor": (0, 2), "canal01": (0, 1), "canal3": (0, 3), "raio": (100, 1000), "tipo": (0, 1), "modo": (0, 2), "flag": (0, 1), "seg": (5, 65535), "h": (0, 14), "m": (0, 59),
            "ciclo": (1, 3600), "nivel": (0, 255), "pontos": (0, 255), "minutos": (1, 1440),
            "min_sleep": (1, 1440), "nvib": (1, 6)}


def validar_campos(campos: dict) -> None:
    """Rejeita o que quebraria o comando ou o protocolo. Levanta ValueError (PT-BR)."""
    for k, v in campos.items():
        txt = str(v)
        if not txt.isascii():
            raise ValueError(f"'{k}': use apenas caracteres ASCII (sem acentos)")
        if any(ch in txt for ch in ",#\r\n"):
            raise ValueError(f"'{k}': não pode conter vírgula, # ou quebra de linha")
        if k in _LIMITES:
            try:
                n = int(txt)
            except ValueError:
                raise ValueError(f"'{k}': precisa ser um número inteiro") from None
            lo, hi = _LIMITES[k]
            if not lo <= n <= hi:
                raise ValueError(f"'{k}': deve estar entre {lo} e {hi}")
        if k == "host" and not _HOST.match(txt):
            raise ValueError("'host': use um nome de domínio ou IP válido")
        if k == "ew" and txt.upper() not in ("E", "W"):
            raise ValueError("'ew': use E ou W")


def montar_escrita(cmd_id: str, **campos: object) -> str:
    c = POR_ID[cmd_id]
    if not c.escrita:
        raise ValueError(f"{cmd_id} é só leitura")
    validar_campos(campos)
    corpo = c.escrita.format(**campos)
    return ENVOLTORIO.format(corpo.rstrip("#")) if not corpo.endswith("#") else f"AT^GT_CM={corpo}"
