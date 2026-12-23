# InputTranslator para Windows

Barra flutuante para escrever no seu idioma e enviar em outro, em qualquer programa: Telegram, WhatsApp, Discord, navegador.

![Barra do InputTranslator sobre uma conversa, com a tradução no balão amarelo](docs/imagens/escrever-e-enviar.png)

**[Baixar a versão mais recente](https://github.com/tiagomatrixd/InputTranslator/releases/latest)** (Windows 10 e 11)

1. Pressione `Alt+T` na conversa.
2. Escreva. A tradução aparece no balão amarelo.
3. `Enter` cola a tradução na conversa e envia.

| Tecla | Ação |
| :--- | :--- |
| `Alt+T` | Abre ou fecha a barra (configurável) |
| `Enter` | Traduz, cola e envia |
| `Alt+Shift+T` | Traduz uma área da tela (configurável) |
| `Shift+Enter` | Quebra de linha |
| `Esc` | Fecha sem enviar |

## Traduzir uma área da tela

![Área da tela selecionada, com a tradução logo abaixo](docs/imagens/traduzir-area-da-tela.png)

Pressione `Alt+Shift+T` e arraste sobre o texto: imagem, vídeo pausado, jogo, PDF. O texto é lido pelo OCR do próprio Windows, no seu computador, e só o texto vai para o tradutor.

O OCR reconhece os idiomas instalados no Windows. Para japonês, russo, árabe etc., adicione o idioma em **Configurações do Windows > Hora e idioma > Idioma e região**.

## Tradução

Os serviços são tentados nesta ordem, sem chave de API:

1. **Google**, por dois endereços
2. **Microsoft** (Bing)
3. **Offline**, com [CTranslate2](https://github.com/OpenNMT/CTranslate2) e os modelos do [Argos Translate](https://github.com/argosopentech/argos-translate)

O pacote offline é opcional (cerca de 135 MB para português e inglês; ucraniano, polonês e indonésio ainda não têm): baixe em **Configurações > Tradução sem internet**. Google e Microsoft são usados por endereços não oficiais, que podem mudar ou limitar o acesso; por isso vale instalar o pacote offline.

Se nada responder, o app avisa e não envia nada.

## Atualizações

<img src="docs/imagens/atualizacao.png" width="420" alt="Aviso de versão nova com o botão Atualizar agora">

O app procura versões novas uma vez por dia e avisa pela bandeja. Nada é instalado sem você clicar em **Atualizar agora**, e o instalador só é aberto se o SHA-256 conferir com o publicado no GitHub.

Para procurar na hora, use o menu da bandeja. Para não receber avisos, desmarque a opção em Configurações.

## Configurações

<img src="docs/imagens/configuracoes.png" width="420" alt="Janela de configurações: atalhos, envio, tradução sem internet e sistema">

## Problemas

Os registros ficam em `%APPDATA%\InputTranslator\logs` (bandeja > **Ver registros de erro**). O texto das suas mensagens não é gravado.

- `app.log`: funcionamento e erros
- `crash.log`: falhas graves do processo

Para colar em um programa aberto como administrador, o InputTranslator também precisa estar como administrador.

## Desenvolvimento

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
run.bat --debug
.venv\Scripts\python -m pytest
build_exe.bat
build_installer.bat
```

O instalador é gerado em `dist\InputTranslator-Setup.exe` e requer o [Inno Setup 6](https://jrsoftware.org/isdl.php).
