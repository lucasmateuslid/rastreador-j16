# rastreador-j16

Configurador e bancada de testes **open-source (MIT)** para rastreadores GPS 4G da família **J16** e parentes
(EC33, EC35, EC08, DK22...), sobre modems **Quectel**, **SIMCom** e outros. Uma base de código para
**Linux, macOS e Windows**: Python + pyserial no núcleo e interface em PySide6.

> **Estado:** em desenvolvimento ativo, testado em aparelhos reais só no Linux. Windows e macOS são alvo do projeto,
> cobertos por testes automáticos (veja `.github/workflows/testes.yml`), mas ainda não foram validados com um rastreador plugado.

## O que faz

- **Descobre o aparelho sozinho** pelas portas USB (VID:PID + número da interface), sem depender de `COM3` ou `ttyUSB0`.
- **Lê** identidade, chip, rede, alimentação, GPS, ignição, servidor e APN, e mostra tudo numa interface por abas.
  Valor que o aparelho não informa aparece como "não informado": nada é inventado.
- **Configura**: intervalos de envio, APN, servidor, fuso e alarmes (J16 Quectel), com backup antes de gravar e conferência depois.
- **Lote**: lê e configura vários aparelhos em sequência, um por vez.
- **Testes guiados**: ignição e relé, sempre com confirmação sua.
- **Dois protocolos do mesmo J16:** texto `AT^GT_CM=...#` (módulo Quectel EG915U) e binário **ATYS** (módulo SimCom A7670SA).
  Veja `Dispositivos a mapear.md` para o que já foi confirmado em hardware real e o que ainda é hipótese.
- **Modo demonstração** (`--demo`) com aparelho fictício: dá para conhecer o app sem nenhum rastreador.

## Como é

Capturas do modo demonstração (`--demo`), com um aparelho fictício. Nenhum dado real aparece nelas.

**Geral:** o que está funcionando agora, o que fazer e a identidade do aparelho.

![Aba Geral](https://raw.githubusercontent.com/lucasmateuslid/rastreador-j16/main/docs/img/geral.png)

**Análise:** equipamento, energia, linha, chip e servidor, cada um com o que o aparelho informou.

![Aba Análise](https://raw.githubusercontent.com/lucasmateuslid/rastreador-j16/main/docs/img/analise.png)

**Configurar:** cada campo mostra o valor que está no aparelho e se vai mudar. Gravar pede um clique de confirmação com o comando exato.

![Aba Configurar, seção Rede](https://raw.githubusercontent.com/lucasmateuslid/rastreador-j16/main/docs/img/configurar-rede.png)

**Lote:** um modelo de configuração aplicado a vários aparelhos, um por vez, com a situação de cada um.

![Aba Lote](https://raw.githubusercontent.com/lucasmateuslid/rastreador-j16/main/docs/img/lote.png)

**Configurar SimCom (protocolo ATYS), tema escuro:** gravação por quadros binários, uma chave por vez, só depois da sua confirmação e com conferência por releitura.

![Configurar SimCom no tema escuro](https://raw.githubusercontent.com/lucasmateuslid/rastreador-j16/main/docs/img/simcom-configurar.png)

**Testes só de leitura**, também no tema escuro:

![Aba Testes](https://raw.githubusercontent.com/lucasmateuslid/rastreador-j16/main/docs/img/testes-tema-escuro.png)

## Instalar e rodar

Precisa de Python 3.10 ou mais novo.

**Pelo PyPI** (o extra `[gui]` instala a interface em PySide6):

```bash
pip install "rastreador-j16[gui]"
rastreador-j16 --demo
```

**A partir do código-fonte**

**Linux e macOS**

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[gui]"
rastreador-j16
```

**Windows (PowerShell)**

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[gui]"
rastreador-j16
```

Opções: `--demo` (aparelho fictício), `--demo-modem`, `--demo-atys`, `--smoke PASTA` (capturas de tela sem janela).

### Windows: driver e portas

- Instale o **driver USB do fabricante do modem** (Quectel, SIMCom ou Unisoc). Este repositório não distribui drivers.
- Depois de instalado, o Gerenciador de Dispositivos mostra várias portas COM por aparelho. O app identifica cada uma
  pelo número da interface; você não precisa saber qual é qual.
- Não é preciso ser administrador nem mexer em grupos de usuário.

### Linux: permissão e ModemManager

- Seu usuário precisa estar no grupo `dialout` (saia e entre na sessão depois de adicionar).
- O ModemManager pode disputar as portas. A regra sugerida está em `tools/udev/99-rastreador-j16.rules`;
  o app avisa o que fazer e **não** altera o sistema sozinho.

### macOS

- Em geral funciona sem driver. Se o modem não aparecer como porta serial, instale o driver do fabricante.

## Segurança

- **Leituras são livres. Toda gravação** mostra o comando exato, salva um backup (por IMEI) e pede um clique de
  confirmação (o botão padrão é Cancelar).
- O classificador de risco (`rastreador/safety.py`) **nega por padrão**: só consultas conhecidas são "leitura".
  Comandos que acionam o relé, apagam a configuração ou reiniciam o aparelho nunca saem sem confirmação explícita.
- No protocolo ATYS só existem as gravações que o app conhece (poucas chaves, valores validados); reinício, corte de
  combustível e modo avião não podem ser montados.
- Nada é enviado a servidor externo. Os backups ficam na pasta de dados do app (`RASTREADOR_DADOS` muda o local).

## Núcleo (`rastreador/`, sem Qt)

| Módulo | O quê |
|---|---|
| `ports.py`, `deteccao.py` | descobre e confirma portas por VID:PID, interface e comportamento |
| `transport.py`, `atys.py` | enlaces seriais (texto e binário ATYS) com log de tudo o que trafega |
| `catalogo.py` | comandos como **dados**: selo de confiança, se reinicia, notas |
| `safety.py` | classifica cada comando (leitura / escrita / reinicia / crítico) |
| `j16.py`, `modem_at.py` | drivers: toda saída passa pela trava de segurança |
| `parsers.py`, `leitura.py`, `saude.py` | respostas e NMEA em estruturas; estado e lâmpadas de saúde |
| `lote.py`, `armazenamento.py` | configuração em lote e backups |

## Testes

```bash
python -m unittest discover -s tests -v
```

Nenhum teste abre porta serial real: usam aparelhos de mentira (`rastreador/demo.py`). A interface roda sem janela
(`QT_QPA_PLATFORM=offscreen`).

## Página do projeto

A landing page está em `site/` (HTML estático, sem build de framework). Para publicar no Netlify: conecte este repositório e deixe as configurações do `netlify.toml`, que já define a pasta `site` e troca o endereço do site nos links de compartilhamento. Para ver localmente: `python3 -m http.server --directory site`.

## Contribuir com um aparelho novo

Rode `python tools/probe_ports.py` (só leitura) e veja `Dispositivos a mapear.md`. Para dar suporte a outro modem,
acrescente o VID/PID em `rastreador/ports.py` e os comandos confirmados em `rastreador/catalogo.py`.
**Não publique IMEI, ICCID, IMSI, APN, servidor ou IP reais** em issues, testes ou capturas de tela.

## Créditos e licença

Protocolo documentado a partir de engenharia reversa de terceiros (iambot1193/j16-protocolo, MIT;
ulissesr523-dotcom/j16-configurador) e de captura própria; o código aqui é reimplementado.
Licença MIT, veja `LICENSE`. As bibliotecas de terceiros usadas (pyserial, PySide6/Qt, PyInstaller, hatchling) e as
licenças de cada uma estão em [`THIRD_PARTY_NOTICES.md`](https://github.com/lucasmateuslid/rastreador-j16/blob/main/THIRD_PARTY_NOTICES.md).
