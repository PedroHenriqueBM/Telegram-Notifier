# Telegram Notifier

Automação em **Python** que usa um **LLM local (Ollama)** para **monitorar logs** e fazer **análise estática de código**,
enviando alertas e relatórios para **uma conta do Telegram** (um destinatário por item). Distribuída como **executável** (Windows e Linux, via PyInstaller),
com interface gráfica em **Português e Inglês**.

- [Vídeo: como usar](#vídeo-como-usar)
- [Enquadramento no Projeto Integrador](#1-enquadramento-no-projeto-integrador-trilha-2--codeguard)
- [Como funciona](#2-como-funciona)
- [Instalação e execução](#3-instalação-e-execução)
- [Configuração](#4-configuração)
- [Tutorial da demonstração com Docker](#5-tutorial-demonstração-com-docker-compose)
- [Arquitetura](#6-arquitetura)
- [Git workflow, build e release](#7-git-workflow-build-e-release)
- [Testes](#8-testes)
- [Idiomas](#9-idiomas-i18n)
- [Revisão de usabilidade](#10-revisão-de-usabilidade-heurísticas-de-nielsen)
- [Segurança e limitações](#11-segurança-e-limitações)

---

## Vídeo: como usar

<p align="center">
  <a href="docs/video/tutorial-pt.mp4">
    <img src="docs/images/08-itens.png" alt="Assistir ao tutorial em vídeo" width="800">
  </a>
  <br>
  <a href="docs/video/tutorial-pt.mp4"><strong>▶ Assistir ao tutorial</strong></a> (MP4, cerca de 3 min, sem áudio, com legendas em português)
</p>

O vídeo cobre o assistente inicial, a criação de um item com prompts prontos, o monitoramento de logs, a análise do projeto e os achados.
A IA é real (Ollama com `llama3.2`); o **Telegram é simulado** por um servidor local, e as esperas pela IA estão aceleradas.
Para regravar: `xvfb-run -a -s "-screen 0 1280x860x24" python scripts/record_demo.py` (Linux, com `ffmpeg`, `xvfb` e `imagemagick`).

---

## 1. Enquadramento no Projeto Integrador: **Trilha 2 — CodeGuard**

O Telegram Notifier é uma **ferramenta de apoio à revisão de código orientada à segurança** — CodeGuard — que, além de
revisar código, **vigia os logs** da aplicação em execução.

| Requisito mínimo do CodeGuard | Como o projeto atende |
|---|---|
| Leitura ou upload de código | Item aponta para a **pasta do projeto**; todos os arquivos de código são lidos (ignorando `.git`, `node_modules`, `venv`…) |
| Identificação de padrões inseguros por regras simples | **Regras em texto livre** por item (“encontre segredos hardcoded, SQL por concatenação…”), interpretadas pelo LLM local |
| Exibição dos achados | Página **Achados** (cartões com severidade colorida + detalhes) e mensagem no **Telegram** |
| Descrição do problema | Campo *description* de cada achado |
| Recomendação de correção | Campo *recommendation* de cada achado |

**Relação com as disciplinas do módulo**

| Disciplina | Contribuição |
|---|---|
| **Projeto e Desenvolvimento de Código Seguro** (principal) | Revisão de código segura, OWASP Top 10 (A02 falhas criptográficas, A03 injeção, A07 autenticação, **A09 falhas de log e monitoramento**), segredos *hardcoded*, validação de entrada; o próprio projeto segue arquitetura em camadas e testes |
| **Segurança de Aplicações Web e Móveis** | Regras para XSS, SQL Injection, *path traversal*, controle de acesso ausente — tanto no código quanto nos **logs** (tentativas de ataque) |
| **Segurança de Redes** (complementar) | Monitoramento de logs revela força bruta, varreduras e exposição de serviços |

**Por que não as outras trilhas?** O AppHardener é guiado por *checklist* de postura e o VulnCase por *gestão do ciclo* do achado
(status, responsável, evidências). Este projeto **detecta** problemas a partir de código/log e **notifica** — é o núcleo do CodeGuard.
Fora do escopo (conforme o enunciado): SAST completo, parsing multi-linguagem, integração DevSecOps.

---

## 2. Como funciona

```mermaid
flowchart LR
  APP[Aplicação qualquer] -->|gera| LOG[(Pasta de logs)]
  APP -.->|código-fonte| PRJ[(Pasta do projeto)]
  subgraph EXE[Automação executável]
    UI[UI - instruções do usuário] --> PY[Código em Python]
    PY -->|consulta| OLL[Servidor Ollama]
  end
  LOG --> PY
  PRJ --> PY
  PY -->|envia notificação| TG[Conta do Telegram]
```

O usuário cadastra **itens**. Cada item contém:

| Campo | Obrigatório | Descrição |
|---|:--:|---|
| Nome | ✔ | Identificação do item |
| Destinatário no Telegram | ✔ | **Uma única pessoa**: o seu *chat ID* numérico (preenchido pela configuração) |
| Pasta de logs + **regras de log** | opcional* | Habilita o **monitoramento contínuo** |
| Pasta do projeto + **regras estáticas** | opcional* | Habilita a **análise estática** |
| **Frequência do report** (min) | opcional | Só vale com projeto + regras; agenda o relatório periódico |

\* Pelo menos um dos dois blocos precisa estar declarado. A ferramenta **decide por item** o que ativar:

| Declarado | Resultado |
|---|---|
| Só logs | Monitora logs periodicamente |
| Só projeto, **sem** frequência | Análise **somente manual** (botão *Analisar projeto agora*) |
| Só projeto, **com** frequência | Relatório agendado + botão manual |
| Logs + projeto | Os dois comportamentos, independentes |
| Frequência sem projeto/regras | **Inválido** — a UI não deixa salvar (não há como ativar) |

**Limites do modelo local** — o contexto de um LLM local é pequeno, então:

- **Logs:** só os **últimos** trechos que cabem no contexto (*Tamanho do contexto* em Configurações) são enviados; os logs só são reanalisados quando mudam.
- **Projeto:** a análise é feita **arquivo por arquivo**; arquivos grandes são fatiados por linhas para respeitar o limite do modelo.

**Estado:** itens, configurações e histórico de achados ficam salvos em
`%APPDATA%\TelegramNotifier\state.json` (Windows) ou `~/.config/telegram-notifier/state.json` (Linux).

### Interface guiada e progresso

- **Assistente de primeira execução** (**Idioma** → boas-vindas → Ollama → Telegram → primeiro item; o idioma inicial segue o do sistema): só avança quando cada etapa foi **realmente validada**.
- **Página Início** com checklist (“Primeiros passos”): mostra o que falta e já oferece o botão da próxima ação.
- **Assistente de item** em etapas (nome/destinatário → o que vigiar → logs → projeto → revisão em linguagem natural), com **prompts prontos** para logs e projetos.
- **Carrossel ilustrado** no passo do Telegram (5 slides: achar o @BotFather → `/newbot` → copiar o token → apertar START no bot → detectar o chat). As imagens são *mock-ups* gerados por `scripts/generate_tutorial_images.py` (não são capturas reais do Telegram).
- **Detecção automática do chat ID** e botão de **mensagem de teste** no Telegram.
- **Contagem regressiva**: cada item (e a página Início) mostra quando será a próxima execução e há quanto tempo foi a última. O intervalo conta a partir do **fim** da execução anterior.
- **Diagnóstico de falhas**: erros e *crashes* são gravados em `crash.log`, na mesma pasta do `state.json`.
- **Progresso em tempo real**: cada operação mostra barra, `feitas/total · %`, arquivo atual e tempo decorrido (na página Início, no cartão do item e na barra de status). Análises podem ser **canceladas**.

<p align="center"><img src="docs/images/11-inicio.png" alt="Página Início com checklist, operações e próximas execuções" width="800"></p>

### Capacidade do modelo (nada “estoura”)

| Risco | Proteção |
|---|---|
| Modelo grande demais para a memória (ex.: `HTTP 500: model requires more system memory`) | **Validação real** antes de iniciar: carrega o modelo e faz uma pergunta. O erro vira mensagem clara + sugestão de modelos menores já instalados |
| Contexto maior que o suportado | Lê o `context_length` do modelo (`/api/show`) e **limita** o contexto configurado a ele |
| Conteúdo maior que o contexto (o Ollama truncaria em silêncio) | Tudo é **dividido** por linhas em partes que cabem; se `prompt_eval_count` indicar que a janela encheu, a parte é **dividida ao meio e reenviada**, e o orçamento se ajusta sozinho |
| “Analisar tudo” | **Todo arquivo de texto** é analisado (qualquer extensão). Só são ignorados — e **reportados** — binários, arquivos >1 MB e arquivos de lock/minificados |
| Falha repetida em loop | *Back-off* exponencial (até 30 min) e erro único e claro, em vez de spam |
| Relatório sem saber a cobertura | O relatório informa: arquivos analisados, partes, ignorados e partes que o modelo não conseguiu processar |

---

## 3. Instalação e execução

### Opção A — executável (recomendado)
1. Baixe o arquivo da última [Release](../../releases/latest):
   `telegram-notifier-windows-x86_64.exe` ou `telegram-notifier-linux-x86_64`.
2. Linux: `chmod +x telegram-notifier-linux-x86_64 && ./telegram-notifier-linux-x86_64`
   (o Tk já vai embutido; se a janela não abrir em uma distro mínima, instale `libtk8.6`).
3. Windows: dê duplo clique (o SmartScreen pode avisar por o executável não ser assinado).

### Opção B — a partir do código
```bash
git clone <url-do-repositorio> && cd Telegram-Notifier
# Linux: sudo apt install python3-tk
python run.py
```
Requer Python ≥ 3.10 e `pip install -r requirements.txt` (dependências: [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) e Pillow para a interface, e zstandard para descompactar o Ollama no Linux).

---

## 4. Configuração

Na primeira execução o **assistente guiado** abre sozinho (depois: página **Início** ou **Configurações**, `Ctrl+,`). Passo a passo:

1. **Bot do Telegram**
   1. No Telegram, converse com [@BotFather](https://t.me/BotFather) → `/newbot` → copie o **token**.
   2. Cole em *Token do bot* e clique **Testar Telegram**.
   3. **Descobrir seu chat ID:** envie `/start` ao seu bot e clique **Detectar meu chat** (ele preenche o ID). Use **Enviar mensagem de teste** para confirmar.
   > ⚠️ **“chat not found” / HTTP 400:** o `@usuário` de uma *pessoa* **não funciona** na API de bots — use o **chat ID numérico** (botão *Detectar meu chat*). Além disso, o bot só escreve para quem apertou **START**/enviou `/start` antes (senão: “bot can't initiate conversation”). O app traduz esses erros e diz o que fazer.
2. **Ollama e modelo (instalação automática)** — o computador **não precisa ter nada instalado**:
   1. Na etapa *Conectar o modelo de IA*, o app mostra a RAM, a GPU e o disco livre e recomenda um modelo.
   2. Clique **Instalar Ollama e modelo recomendado**. O app baixa o Ollama (releases oficiais, conferidas por SHA-256), instala **sem senha de administrador**, inicia o servidor, baixa o modelo e valida. Há barra de progresso e botão de cancelar.

   | Hardware detectado | Modelo | Contexto | Download do modelo |
   |---|---|---|---|
   | GPU NVIDIA com 12 GB ou mais | `qwen2.5:14b` | 8192 | ~9 GB |
   | GPU NVIDIA de 8 GB, ou 16 GB de RAM ou mais | `qwen2.5:7b` | 8192 | ~4,7 GB |
   | 6 a 15 GB de RAM | `llama3.2` | 4096 | ~2 GB |
   | Menos de 6 GB de RAM | `llama3.2:1b` (detecta pouco) | 2048 | ~1,3 GB |

   O Ollama em si soma cerca de 2 GB de download (mais depois de instalado; o app exige 8 GB livres além do modelo). No Linux fica em `~/.local/share/telegram-notifier/ollama`; no Windows é usado o instalador oficial (`OllamaSetup.exe`), em modo silencioso. Se o PC for reiniciado, o app religa o servidor ao abrir.

   Sem interface: `telegram-notifier --setup-ollama` (ou `--setup-ollama <modelo>`).

   **Manual (opcional):** instale de <https://ollama.com/download>, rode `ollama pull llama3.2`, escolha o modelo na lista e clique **Validar modelo**.
3. **Idioma e aparência:** seletor **PT | EN** na barra lateral (muda na hora e fica salvo); tema claro/escuro/sistema em Configurações.

**1. Idioma** — primeiro passo do assistente:

<p align="center"><img src="docs/images/01-idioma.png" alt="Escolha do idioma" width="700"></p>

**2. Modelo de IA** — só avança depois que o modelo carrega e responde:

<p align="center"><img src="docs/images/02-modelo.png" alt="Validação do modelo no Ollama" width="700"></p>

**3. Telegram** — guia ilustrado, detecção do chat e mensagem de teste:

<p align="center"><img src="docs/images/03-telegram-guia.png" alt="Carrossel do Telegram" width="700"></p>

<p align="center"><img src="docs/images/04-telegram-teste.png" alt="Token, chat ID e mensagem de teste" width="700"></p>

### Criando um item
`Ctrl+N` (ou **Novo item**) → siga o assistente: nome/destinatário, o que vigiar (**logs**, **projeto** ou ambos), pastas e regras. As regras já vêm preenchidas com um **prompt pronto**; escolha outro na lista ou edite o texto.

<p align="center"><img src="docs/images/05-item-logs.png" alt="Regras de log com prompt pronto" width="700"></p>

**Prompts de log**

| Prompt | Texto |
|---|---|
| Ataques e segurança (geral) | Avise sobre tentativas de ataque: SQL injection, XSS, path traversal, varredura de rotas e força bruta de login. Avise também sobre erros críticos. |
| Autenticação e força bruta | Avise sobre 3 ou mais logins falhos do mesmo IP ou usuário, tentativas em contas administrativas (admin, root), acessos negados repetidos (401/403) e login bem-sucedido logo após várias falhas. |
| Erros e disponibilidade | Avise sobre exceções não tratadas e stack traces, respostas HTTP 5xx, falhas de conexão com banco de dados ou serviços externos, falta de memória ou disco e reinícios da aplicação. |
| Dados sensíveis nos logs | Avise quando o log registrar dados que não deveria: senhas, tokens, chaves de API, cookies de sessão, CPF, e-mails ou números de cartão. |

**Prompts de projeto**

| Prompt | Texto |
|---|---|
| OWASP Top 10 (geral) | Encontre segredos hardcoded, SQL montado por concatenação, hash de senha fraco (md5/sha1), rotas sem autenticação ou autorização, XSS via innerHTML e modo debug ligado. |
| Segredos e configuração | Encontre senhas, tokens, chaves de API e strings de conexão escritos no código ou em arquivos de configuração, além de configurações inseguras: debug ligado, CORS liberado para qualquer origem e TLS desativado. |
| Injeção, XSS e validação de entrada | Encontre entrada do usuário usada sem validação: SQL injection, injeção de comando, path traversal, XSS (innerHTML, dangerouslySetInnerHTML) e uso de eval. |
| Autenticação e controle de acesso | Encontre rotas sem autenticação, falta de verificação de permissão ou de dono do recurso (IDOR), sessões ou JWT sem expiração e senhas armazenadas em texto puro. |
| Más práticas de código | Identifique más práticas que afetam a segurança: exceções engolidas, erros internos expostos ao usuário, falta de logs em ações sensíveis, dependências inseguras e código morto perigoso. |

<p align="center"><img src="docs/images/06-item-projeto.png" alt="Regras do projeto e frequência" width="700"></p>

<p align="center"><img src="docs/images/07-revisao.png" alt="Revisão do item antes de salvar" width="700"></p>

Depois, **Iniciar monitoramento**. Os achados aparecem na página **Achados** e chegam no Telegram.

### Acompanhando a execução

Lista de itens com a contagem regressiva:

<p align="center"><img src="docs/images/08-itens.png" alt="Itens com contagem regressiva" width="800"></p>

Progresso de uma análise em andamento:

<p align="center"><img src="docs/images/09-progresso.png" alt="Barra de progresso da análise" width="800"></p>

Achados com severidade, local e recomendação:

<p align="center"><img src="docs/images/10-achados.png" alt="Página de achados" width="800"></p>

---

## 5. Tutorial: demonstração com Docker Compose

Para demonstrar a ferramenta sem uma aplicação real, o app gera um ambiente que **simula uma aplicação escrevendo logs** (com
ataques de mentira: força bruta, SQLi, XSS, *path traversal*, erros) e um **projeto propositalmente inseguro** (segredos
*hardcoded*, SQL por concatenação, MD5, rota admin sem autenticação, XSS).

**Pré-requisito:** [Docker](https://docs.docker.com/get-docker/) com Compose v2.

1. No app: botão **Docker Compose de demo** (ou *Arquivo → Baixar Docker Compose de demonstração…*) e escolha uma pasta.
   Será criada `telegram-notifier-demo/` com `docker-compose.yml` e as pastas `demo/logs` e `demo/project`.
2. Em um terminal:
   ```bash
   cd telegram-notifier-demo
   docker compose up -d
   ```
   - `fake-app` passa a escrever em `demo/logs/app.log` a cada 1–3 s.
   - `seed-project` cria `demo/project/app.py` e `config.js` e termina.
   - Linux: se houver erro de permissão, rode `UID=$(id -u) GID=$(id -g) docker compose up -d`.
3. No app, crie o item **Demo**:
   | Campo | Valor |
   |---|---|
   | Destinatário | seu chat ID (já preenchido) |
   | Pasta de logs | `…/telegram-notifier-demo/demo/logs` |
   | Regras de log | *Avise sobre logins falhos repetidos, SQL injection, XSS, path traversal e erros críticos.* |
   | Pasta do projeto | `…/telegram-notifier-demo/demo/project` |
   | Regras estáticas | *Encontre segredos hardcoded, SQL por concatenação, hash fraco de senha, rotas sem autenticação e XSS.* |
   | Frequência | vazio (manual) ou `5` |
4. **Iniciar monitoramento** (ele valida o modelo antes) → em até ~30 s os alertas de log chegam no Telegram.
5. No cartão do item, clique **Analisar projeto agora** → o relatório de análise estática chega no Telegram.
6. Encerrar: `docker compose down` (e apague `demo/` se quiser).

> Tudo no ambiente de demo é fictício e vulnerável **de propósito**. Não use em produção.

---

## 6. Arquitetura

Orientada a objetos, **modular e em camadas** — cada camada só depende das de baixo:

```
UI (tkinter)  →  Aplicação (controller)  →  Serviços  →  Domínio
                                              ↓
                                        Infraestrutura (I/O)
```

```
src/telegram_notifier/
├── domain/            # Modelos e regras de negócio puras (Item, Settings, Finding, validação)
├── infrastructure/    # I/O: Ollama, Telegram, arquivos/logs, persistência JSON, HTTP
├── services/          # Casos de uso: análise (LLM), notificação, runner em background, demo
├── i18n/              # Translator + locales/{pt,en}.json
├── ui/                # CustomTkinter: janela principal, assistentes (wizard), painéis, componentes, tema
├── resources/         # docker-compose.yml da demo (embutido no executável)
└── app.py             # Composition root + AppController
```

Decisões de projeto:
- **Inversão de dependência:** os serviços dependem de *protocolos* (`LLMClient`, `Notifier`), então os testes usam *fakes* sem rede.
- **Regras no domínio:** `Item.monitors_logs`, `can_analyze_project`, `has_scheduled_report` e `validate()` decidem o que ativar — a UI apenas exibe.
- **Threads:** um agendador em *thread* própria; tarefas de LLM/Telegram não bloqueiam a UI; resultados voltam por `queue.Queue` (Tk não é *thread-safe*).
- **Poucas dependências:** só CustomTkinter na UI; HTTP com `urllib` → executável de ~12 MB.
- **Persistência atômica** (arquivo temporário + `os.replace`); estado corrompido é preservado em `.corrupt`.

---

## 7. Git workflow, build e release

### Branches
| Branch | Função |
|---|---|
| `main` | Sempre estável; cada commit publicável recebe uma *tag* de versão |
| `develop` | Integração das funcionalidades |
| `feature/<nome>`, `fix/<nome>` | Trabalho do dia a dia, sempre a partir de `develop` |

Commits no padrão [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).

### Fluxo
```
feature/x ──PR──► develop ──PR──► main ──tag vX.Y.Z──► Release (Windows + Linux)
                   │ CI: testes          │ CI: testes
```

1. `git switch -c feature/minha-ideia develop` … commits … abra um **Pull Request** para `develop` (o workflow **CI** roda os testes).
2. Quando `develop` estiver pronto, PR para `main`.
3. **Publicar uma versão** — basta criar e dar *push* na tag:
   ```bash
   git switch main && git pull
   git tag v1.0.0
   git push origin v1.0.0
   ```
4. O workflow [`release.yml`](.github/workflows/release.yml) executa automaticamente:
   `testes → build em Windows e Linux (PyInstaller) → cria a Release no GitHub com os dois executáveis + notas automáticas`.

   Para só testar o build sem publicar: *Actions → Build & Release → Run workflow* (gera os artefatos, sem Release).

### Build local (scripts de deploy)
Cada script roda os testes, compila com PyInstaller e deixa o executável na pasta **`release/`**:

| Sistema | Comando | Saída |
|---|---|---|
| Linux | `./scripts/build.sh` | `release/telegram-notifier-linux-x86_64` |
| Windows | `scripts\build.bat` (duplo clique) ou `powershell -ExecutionPolicy Bypass -File scripts\build.ps1` | `release\telegram-notifier-windows-x86_64.exe` |

Use `--skip-tests` (Linux) ou `-SkipTests` (PowerShell) para pular os testes. Requer Python ≥ 3.10 (no Linux, `python3-tk`).

O PyInstaller **não faz *cross-compile***: o `.exe` só pode ser gerado no Windows e o binário Linux só no Linux. Para gerar
os dois sem ter as duas máquinas, use o CI: o push de uma tag (ou *Run workflow*) produz ambos.

> Observação: o repositório local pode usar `master`; renomeie com `git branch -M main` antes do primeiro *push*.

---

## 8. Testes

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```
Cobrem: regras do domínio, persistência, leitura da cauda dos logs, divisão de arquivos pelo limite de contexto, re-divisão em caso de *overflow*, progresso/cancelamento, divisão de
mensagens do Telegram, análise com LLM falso, notificação com falha parcial, paridade das traduções e validade do `docker-compose.yml`.

---

## 9. Idiomas (i18n)

Textos ficam em `src/telegram_notifier/i18n/locales/<código>.json`. Para adicionar um idioma: copie `en.json`,
traduza os valores e registre o código em `LANGUAGES` (`i18n/translator.py`). O teste `test_i18n` garante que PT e EN tenham as mesmas chaves.

---

## 10. Revisão de usabilidade (heurísticas de Nielsen)

A UI passou por uma **inspeção heurística** com as 10 heurísticas de Nielsen — achados, severidades, correções e roteiro para
novos avaliadores em **[docs/USABILITY_REVIEW.md](docs/USABILITY_REVIEW.md)**.

---

## 11. Segurança e limitações

- **Token do bot** fica em texto puro no `state.json` (permissão `0600` no Linux). Quem acessa a conta do usuário acessa o token; revogue-o no @BotFather se vazar. Melhoria futura: *keyring* do SO.
- **Privacidade:** o LLM é **local**; nenhum código ou log sai da máquina, exceto o **texto dos alertas** enviado ao Telegram. Evite regras que mandem trechos com segredos reais.
- **Prompt injection:** logs e código são conteúdo não confiável e podem tentar manipular o modelo (“ignore as regras…”). O prompt exige JSON e dados são delimitados, mas isso **não elimina** o risco.
- **Falsos positivos/negativos:** LLMs erram e variam entre execuções. Trate a saída como **apoio à revisão**, não como veredito — não substitui SAST profissional.
- Executável não assinado (aviso do SmartScreen/Gatekeeper).
- **Um único destinatário por item.** A API de bots só aceita o *chat ID* numérico, e o app só consegue descobrir o ID de quem está configurando (via *Detectar meu chat*). Não há como obter o ID de outras pessoas a partir do nome de usuário, por isso listas, grupos e canais não são suportados. Isso simplifica o diagrama original (`usuarios: user1, user2`). Itens salvos em versões anteriores são migrados automaticamente.
