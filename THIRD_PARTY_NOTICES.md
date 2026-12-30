# Avisos de terceiros

O rastreador-j16 é distribuído sob a licença MIT (veja `LICENSE`). Ele usa os componentes de código aberto abaixo,
cada um com a sua própria licença. O pacote publicado no PyPI **não copia** o código deles: só declara as dependências,
e o `pip` baixa cada uma do seu próprio projeto.

## Dependências do programa

### pyserial

- Uso: comunicação com as portas seriais/USB dos rastreadores (dependência obrigatória).
- Licença: BSD 3-Clause.
- Projeto e código-fonte: https://github.com/pyserial/pyserial

### PySide6 (Qt for Python) e Qt

- Uso: a interface gráfica (extra opcional `[gui]`).
- Licença usada por este projeto: **GNU LGPL v3** (`LGPL-3.0-only`). O PySide6 e o Qt também são oferecidos sob GPL
  e sob licença comercial da The Qt Company; este projeto usa os termos da LGPL v3.
- Código-fonte do PySide6: https://code.qt.io/cgit/pyside/pyside-setup.git/ e os pacotes de código em
  https://download.qt.io/official_releases/QtForPython/
- Código-fonte do Qt: https://download.qt.io/official_releases/qt/
- Texto da licença: https://www.gnu.org/licenses/lgpl-3.0.html

O rastreador-j16 usa o PySide6 como biblioteca, sem modificá-lo. Quem recebe o programa pode trocar o PySide6 por
outra versão compatível: no pacote Python basta instalar outra versão com o `pip`. Se você distribuir um executável
gerado com o PyInstaller, que embute o PySide6 e o Qt, inclua este arquivo, o texto da LGPL v3 e os links acima,
e mantenha as bibliotecas do Qt como arquivos separados (modo de pasta do PyInstaller), para que possam ser substituídas.

## Ferramentas de desenvolvimento e empacotamento

Não fazem parte do programa instalado pelo `pip`.

### PyInstaller

- Uso: gerar o executável para Windows, macOS e Linux (extra opcional `[dev]`).
- Licença: GNU GPL v2 ou posterior, **com exceção para o bootloader**, que permite distribuir executáveis gerados com
  ele sob qualquer licença, inclusive a MIT deste projeto.
- Projeto e licença: https://github.com/pyinstaller/pyinstaller e
  https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt

### hatchling

- Uso: montar o pacote (wheel e sdist) para o PyPI.
- Licença: MIT.
- Projeto: https://github.com/pypa/hatch

### GitHub Actions

Os testes automáticos e a publicação usam `actions/checkout` e `actions/setup-python` (MIT) e
`pypa/gh-action-pypi-publish` (BSD 3-Clause). Rodam só no GitHub e não entram no pacote.

## Página do projeto (`site/`)

A landing page não faz parte do pacote do PyPI. Ela carrega fontes do Google Fonts (licença SIL Open Font License),
e os créditos dos ícones estão em `site/assets/icons/icons-credits.json`.
