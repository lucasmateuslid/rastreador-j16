# Como contribuir

Obrigado por querer ajudar. O projeto é pequeno e aceita desde correção de texto até suporte a um aparelho novo.

## Começando

```bash
git clone https://github.com/lucasmateuslid/rastreador-j16.git
cd rastreador-j16
python -m venv .venv
.venv/bin/pip install -e ".[gui]"          # no Windows: .venv\Scripts\pip install -e ".[gui]"
.venv/bin/rastreador-j16 --demo            # abre o app com um aparelho fictício, sem serial
```

Rodar os testes (nenhum abre porta serial real):

```bash
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
```

## Onde mexer

| Quero... | Arquivo |
|---|---|
| Dar suporte a um modem novo (VID:PID) | `rastreador/ports.py` |
| Documentar ou liberar um comando | `rastreador/catalogo.py` |
| Mudar a classificação de risco de um comando | `rastreador/safety.py` (e testes em `tests/`) |
| Protocolo ATYS (J16 SimCom) | `rastreador/atys.py` |
| Interface | `rastreador/gui/` |

## Regras que não mudam

1. **Nada grava no aparelho sem confirmação.** Todo caminho de escrita passa pelo diálogo que mostra o comando exato.
2. **Classificação nega por padrão.** Um comando novo só vira "leitura" se for provado somente de leitura.
3. **Relé, reinício, formatação e restauração de fábrica** ficam sempre como crítico. Não os esconda atrás de um botão simples.
4. **Marque o que é hipótese.** Comando visto só em manual ou em engenharia reversa entra como "inferido"; só vira "confirmado" depois de testado em hardware real, com a data e o modelo na nota.
5. **Nenhum dado real em lugar público.** Não publique IMEI, ICCID, IMSI, APN, servidor, IP, número de telefone nem capturas de tela com isso. Em testes e exemplos use valores fictícios (`111111111111119`, `apn.exemplo`).
6. **Não inclua drivers, firmware ou arquivos de terceiros** sem licença compatível com MIT.

## Pull requests

- Um assunto por PR, com teste quando houver lógica nova.
- Texto da interface e documentação em português do Brasil.
- O CI roda em Linux, macOS e Windows; ele precisa ficar verde.
- Contribuições são licenciadas sob a MIT do projeto.

## Relatar um aparelho novo

Use o modelo "Aparelho novo" em Issues. Rode `python tools/probe_ports.py` (só leitura) e cole a saída **sem** IMEI, ICCID ou IMSI.
