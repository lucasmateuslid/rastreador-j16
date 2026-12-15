# Dispositivos a mapear

Todo chip/modem lido pelo projeto é registrado aqui (dados completos em
[`dispositivos_a_mapear.json`](dispositivos_a_mapear.json)). Apenas leitura;
sem IMEI/ICCID completos.

| Chip | VID:PID | Firmware | Porta AT | Porta J16 (`AT^GT_CM`) | Estado |
|---|---|---|---|---|---|
| Quectel **EG915U** (QuecPython) | 2c7c:0901 | EG915ULADCR06A01M08_CUG_OCPU_QPY | interface 2 | interface **32** | mapeado |
| SIMCom **A7665SA-LNXV** (CRANE CAT1) | 1e0e:9011 | 25156B01A7665M5A_SDK_251110 | interface **5** | não existe (só modem AT) | mapeado como modem AT |
| **EC33** = guixin **GX316** (AICXTEK) | 3563:2000 | EC33MX_TrackerKing_LA_2PRO2IP_ZKW_v01 | interface **4** (mesma) | interface **4** (mesma porta do AT) | mapeado (leitura) |

## Mesma caixa, módulo diferente (informação do usuário, 2026-12-15)

O rastreador "J16" é o **mesmo equipamento por fora** com dois módulos internos: **Quectel EG915U** (USB micro na tampa traseira) e **SimCom A76XX**
(USB em outro lugar da caixa, na lateral). Muda o módulo e, por isso, o protocolo/portas; o hardware do rastreador é basicamente o mesmo.
O app deve tratá-los como o mesmo produto com perfis de firmware diferentes.

## J16 com módulo SimCom A7670SA-LNXV — lido em 2026-12-15

- USB `1e0e:9011`, 3 portas: interface 2 = diag (não sondada), 4 = muda, 5 = AT padrão.
- **`AT^GT_CM=...#` responde `ERROR` em todos** (Version, IMEI, ICCID, APN, STATUS, CXZT, SERVER, TIMER, GMT, DORMANCY, POWERALM, GT06SEL, WHERE): o app do rastreador **não** está exposto por este protocolo na USB desta unidade.
- AT de modem funciona: ATI (A7670SA-LNXV, V11.0.01), CGMR `25156B01A7670M5A_SDK_251117`, CPIN READY, CSQ 20, CGDCONT com APN e IP.
- A 1ª tentativa de leitura caiu da USB (`error -71`, reinício em laço): ficou estável depois de replugar com a bateria ligada.
- **Confirmado (2026-12-15, aprovado pelo usuário, só quadros de leitura): o rastreador da versão SimCom fala o protocolo binário ATYS na interface 4 (`ttyUSB1`).**
  - Quadro: `ATYS` + hex(`YS`, 9 bytes, tipo, tamanho, texto, checksum, CRLF) + CRLF. Resposta: o mesmo payload em binário puro, tipo `0x8100` (monitor) ou `0x8202` (leitura).
  - Enviados e respondidos: monitor do sistema `0x0100` (114 bytes), leitura `#FREQ` → `FREQ=60`, leitura `#APN` → `APN=<apn>` (igual ao `AT+CGDCONT?`).
  - A interface 5 (AT) responde `ERROR` a quadros ATYS (inofensivo); a interface 4 não responde a texto, só a ATYS.
  - Nada que escreva ou acione o aparelho foi enviado.

- **Perfil ATYS no app (2026-12-15):** o app detecta a porta ATYS (interface 4 do `1e0e:9011`), lê só com quadros `0x0100` (monitor) e `0x0202` (chaves `IMEI`, `SOFTVERSION`, `FREQ`, `APN`, `SERVIP`, `SERVPORT`) e mostra tudo na aba Geral e no Lote (somente leitura).
  - Firmware lido (`SOFTVERSION`): `SBDK_J16 MX_XM(70SA_LNXV)_V_1.1 26/01/05`. O `IMEI` lido por ATYS é o mesmo do `AT+CGSN` do modem.
  - Monitor conferido no real: CSQ = `AT+CSQ`, AreaID = TAC do `CEREG`, bateria interna 4,20 V, tempo ligado bate com o relógio (17 min). Byte 94 (tensão) e odômetro/GPS ainda sem conferência independente.
  - **Ignição conferida no real (2026-12-15):** acompanhando o monitor `0x0100` por 130 s (62 leituras, sem queda), o byte 5 acompanhou a ignição que o usuário mudou: ligada → desligada (17 s) → ligada (53 s). O byte 94 ficou em 122 (provável 12,2 V de alimentação externa) o tempo todo; a alimentação externa nunca foi retirada, então ele ainda não foi visto mudando nem conferido com multímetro.
  - **Gravação ATYS confirmada no real (2026-12-15, aprovada pelo usuário comando a comando):** `#FREQ=65` (tipo `0x0201`) gravou e foi conferido relendo `FREQ=65`; `#FREQ=60` restaurou e foi conferido. A gravação de `FREQ` não reiniciou o aparelho (USB continuou, estado `Normal Connect`). `#ACC_OFF_FREQ=3605` e `#ACC_OFF_FREQ=3600` também gravaram e foram conferidos (sem reinício). `#SERVPORT=<valor atual>` (mesmo valor, sem mudar nada) foi aceito e conferido relendo. As demais chaves (`APN`, `USERPPP`, `PWPPP`, `SERVIP`, `SERVPORT`) estão implementadas mas ainda NÃO foram gravadas em aparelho real.
  - Não implementado de propósito: as demais escritas ATYS fora da lista acima, monitor de GPS `0x0101`, chaves de senha (`PWPPP`, `PSW`).

## EC33 / guixin GX316 (3563:2000) — lido em 2026-12-15

- É um rastreador **TrackerKing** (firmware de 13/01/2026) sobre o módulo guixin GX316. Fala `AT^GT_CM=...#` e AT padrão **na mesma porta** (interface 4).
- Linux: o kernel não conhece o ID; a regra `tools/udev/99-rastreador-j16.rules` liga o driver `option` e manda o ModemManager ignorar.
- Formatos diferentes do J16: `Version: ...`, `APN,apn,user,senha#`, `Timer:60,7200;`, `dormancy_time:300;`, `Charging:11.9V` no STATUS, `GPS:FIXED` sem contagem.
- Respondem `ERROR` (não suportados): `SZCS#GT06SEL`, `SZCS#SOURCE_OFF_TYPE`, `SOSALM`, `JAMMER`.
- O `AT+CGSN` devolve um IMEI de fábrica; o real vem de `AT^GT_CM=IMEI#`.
- Escrita: **nada enviado**; formatos de SET ainda não confirmados aqui.

## SIMCom A7665SA-LNXV — lido em 2026-12-14

- Interfaces USB: 2 = diag/log Crane (fala sozinha), 4 = muda, 5 = AT padrão.
- Protocolo: AT padrão SIMCom, CRLF, 115200 8N1. `AT^GT_CM=APN#` → `ERROR`.
- Sem SIM (`+CME ERROR: 10`), sem rede (`NO SERVICE`).
- GNSS: `AT+CGNSSPWR?`, `AT+CGPS?`, `AT+CGNSSINFO` → `ERROR`.

### Leitura de 2026-12-15 (outra unidade, com SIM)
- Interface 2 = diag binário (não enviar texto), 4 = muda em todos os bauds/terminadores, 5 = AT.
- Não responde a nenhum protocolo de rastreador (`AT^GT_CM`, `VERSION#`, `STATUS#`, `CXZT#`...): é só modem.
- Funcionam: `ATI`, `AT+CGMI/CGMM/CGMR/CGSN`, **`AT+CICCID`** (`AT+CCID` dá ERROR), `AT+CIMI`, `AT+CPIN?`, `AT+CSQ`, `AT+CREG?`, `AT+CEREG?`, `AT+COPS?`, `AT+CSPN?`, `AT+CGDCONT?`, `AT+CGPADDR`, `AT+CPSI?`, `AT+CCLK?`.
- Sem suporte (`ERROR`): `AT+CBC`, `AT+CADC`, GNSS (`CGNSSINFO`, `CGPSINFO`, `CGNSSPWR?`, `CGPS?`), `AT+CPMUTEMP`.
- Com SIM: chip READY, LTE banda 28 registrado, sinal 25 de 31, APN e IP atribuídos.
- O app agora lê esse modem sozinho (perfil "modem AT") e adapta o comando por fabricante.

### Pendente
- [ ] GNSS: nenhum comando válido nesta variante (provável módulo sem GNSS).
- [ ] Tensão/bateria: `AT+CBC` sem suporte; sem outro caminho por AT.
- [ ] Se existir rastreador SIMCom com firmware próprio, mapear o protocolo dele à parte.

## Quectel EG915U — lido de novo em 2026-12-14

- Firmware do modem EG915ULADCR06A01M08_CUG_OCPU_QPY; app J16 `TrackerKing_J16_EG915V3.0_20250517`.
- Estado: GT06SEL=0, timer 45/3600 s, fuso GMT W3, sem SIM, GPS sem fix, ACC off, carregando; APN da operadora configurado.
- Interfaces 5 e 6 = diag binário; 7 = ocupada (provável NMEA/ModemManager); 3 e 4 mudas.
- Interface 32 = app J16 (`AT^GT_CM=...#`); interface 2 = AT do modem (`+CME ERROR: 58` para `GT_CM`);
  demais: mudas ou diag binário.


## Manual do usuário EC33 / J16 / EC35 / EC08 / EC08B / DK22 (fornecido pelo usuário, 2026-12-15)

Manual de SMS (53 comandos, plataforma trackerking.net) para a família J16/EC33. Os comandos são os mesmos do envoltório `AT^GT_CM=...#` por USB (selo "inferido" até testar). Resumo do que muda para o app:

- **Restaurar padrões:** o comando é `FORMAT` (preserva IP, porta e APN), não `FACTORY`. Agora `FORMAT` é classificado como crítico; nunca testado.
- **Heartbeat:** consulta `HBT#`; T1 60–300 **segundos** (ignição ligada), T2 60–300 **minutos** (ignição desligada). A entrada do catálogo deixou de ser "incerta".
- **TIMER:** o manual diz T1 5–60 s e T2 5–1800 s; o firmware Quectel testado aceitou T2 = 7200 (gravado e lido), então o app mantém a faixa 5–18000 e avisa na nota.
- **Alarmes novos no catálogo (só dados, sem tela):** `SENALM` (vibração), `BATALM` (bateria baixa), `MOVING` (raio 100–1000 m), `ACCALM` e `ACCOFFALM` (ignição ligada/desligada, canal 0–3). Leituras (`SENALM#` etc.) são classificadas como leitura.
- **Divergências a verificar no aparelho:** `SPEED` canal 0–1 no manual (app usa 0–2); `GMT` com hora 0–12 e minuto 0/15/30/45 (app aceita 0–14 e 0–59; o aparelho real usa W3:00).
- **Consulta de relé:** o manual lista `RELAY#` como consulta (resposta `RELAY:0`). O app trata qualquer `RELAY` como crítico e este aparelho não reporta o relé nas leituras que fizemos; testar `RELAY#` só com aprovação explícita.
- **Chamadas:** `777#`/`888#` (atender automático ou só SOS/central) e `SZCS#CALL_FUN=0|1`; `CXCS#SLPDISCONNECT` consulta o modo de sono; `CENTER` aceita 3 números (A, A2, A3; excluir D, D2, D3 — o manual repete `D2` para o terceiro, provável erro de digitação).
- **Instalação:** chip antes de ligar a chave (chave pequena dentro do porta-chip), chip com GPRS e saldo; 9–80 V; LEDs: amarelo = GSM normal, azul = GPS normal, vermelho = energia. (Útil para o diagnóstico do chip do SimCom.)
