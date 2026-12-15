# Segurança

## Relatar uma vulnerabilidade

Use **Security > Report a vulnerability** neste repositório (aviso privado do GitHub). Não abra uma issue pública
para falhas que permitam, por exemplo, enviar a um aparelho um comando que o app deveria bloquear.

Inclua: versão ou commit, sistema operacional, o que você fez e o que esperava. Tentamos responder em alguns dias.

## O que consideramos falha

- Um caminho que **grave ou execute algo no aparelho sem a confirmação** do usuário.
- Um comando perigoso (relé, reinício, formatação, restauração de fábrica) **classificado como leitura**.
- O app enviar dados do aparelho (IMEI, ICCID, APN, servidor) a qualquer serviço externo. Hoje ele não envia nada.
- Backups ou logs gravados em local inesperado.

## Fora do escopo

Vulnerabilidades no firmware dos rastreadores ou nos modems: fale com o fabricante.
