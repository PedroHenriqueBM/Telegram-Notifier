# Revisão de usabilidade — Inspeção heurística (Nielsen)

Método: **avaliação heurística** das 10 heurísticas de Jakob Nielsen sobre a UI do Telegram Notifier v0.1.0
(página Início, assistente de configuração, assistente de item, Configurações, fluxo de download do Docker Compose).

Escala de severidade (Nielsen): 0 = não é problema · 1 = cosmético · 2 = menor · 3 = maior · 4 = catástrofe.

> **Limitação honesta:** esta rodada foi feita por **um único avaliador** (o desenvolvedor, com apoio de IA), a partir
> do código e de capturas de tela. Nielsen recomenda 3–5 avaliadores independentes. Use a seção
> [“Rodada adicional”](#rodada-adicional-para-a-equipe) para que colegas repitam a inspeção e consolidem os achados.

## 1. Achados e ações

| # | Heurística | Achado | Sev. | Ação | Status |
|---|-----------|--------|:----:|------|:------:|
| 1 | H4 Consistência e padrões | Emojis nos botões da barra renderizavam de forma diferente (ou sumiam) conforme o SO/fonte | 2 | Removidos os emojis; rótulos só com texto | ✅ corrigido |
| 2 | H6 Reconhecimento em vez de memorização | Cabeçalhos das colunas “Monitoramento de log” e “Frequência do report” ficavam truncados | 2 | Larguras de coluna ajustadas | ✅ corrigido |
| 3 | H1 Visibilidade do status | Sem feedback de que o monitoramento estava ativo / que um item estava processando | 3 | Barra de status (“Monitoramento ativo — a cada Ns”, “Em execução: item”), coluna *Situação* e aba *Atividade* | ✅ implementado |
| 4 | H1 Visibilidade do status | Testes de conexão (Telegram/Ollama) podem demorar; a janela congelaria | 3 | Testes em *thread* separada, com “Testando…” e resultado colorido | ✅ implementado |
| 5 | H2 Correspondência com o mundo real | O campo “usuários” poderia ser lido como `@username`, mas a API de bots exige *chat ID* | 3 | Campo de **um único** chat ID numérico, preenchido pela configuração e validado (ver #34) | ✅ mitigado |
| 6 | H3 Controle e liberdade | Exclusão de item é irreversível | 3 | Confirmação com nome do item; `Esc` cancela qualquer diálogo | ✅ implementado |
| 7 | H3 Controle e liberdade | Uma análise manual em andamento não pode ser cancelada individualmente (só “Parar monitoramento”) | 2 | Registrado no *backlog* | ⏳ pendente |
| 8 | H4 Consistência | Todas as telas usam os mesmos rótulos Salvar/Cancelar, mesma ordem de botões e mesma cor para erros | 0 | — | ✅ ok |
| 9 | H5 Prevenção de erros | Combinações inválidas (frequência sem projeto, pasta sem regra, nada declarado) | 4 | Validação no modelo de domínio (`Item.validate`) com mensagem por campo; pasta inexistente bloqueada; botão “Analisar agora” desabilitado sem projeto+regras; token exigido antes de iniciar | ✅ implementado |
| 10 | H6 Reconhecimento | Funções só por ícone/atalho obrigariam a decorar | 2 | *Tooltips* em todos os botões, com o atalho; dicas e exemplos sob cada campo | ✅ implementado |
| 11 | H7 Flexibilidade e eficiência | Usuários frequentes precisam de atalhos | 2 | `Ctrl+N`, `Enter`, `Del`, `F5`, `Ctrl+,`; duplo clique edita | ✅ implementado |
| 12 | H8 Design estético e minimalista | Formulário do item tem muitos campos | 2 | Agrupado em 2 seções opcionais (log / projeto); frequência dentro da seção do projeto; texto de ajuda curto | ✅ mitigado |
| 13 | H9 Ajudar a reconhecer e corrigir erros | Erros técnicos crus (HTTP/Telegram) e risco de vazar o token na mensagem | 3 | Mensagem de contexto (“Falhou: …”, “Configure o token…”) seguida da causa técnica; o token é mascarado (`***`) nas mensagens; erros em vermelho na aba Atividade. A causa técnica ainda é crua (ex.: `HTTP 401`) — melhoria futura: traduzir códigos comuns | ✅ implementado |
| 14 | H9 | Falha de entrega no Telegram precisa ser visível | 2 | Erro com destinatário e orientação na Atividade; confirmação quando enviado | ✅ implementado |
| 15 | H10 Ajuda e documentação | Usuário novo não sabe a ordem dos passos | 2 | *Ajuda → Como usar* (5 passos), estado vazio (“Clique em Novo item”), README com tutorial | ✅ implementado |
| 16 | H2 / i18n | Idioma precisa mudar sem reiniciar | 2 | Menu *Idioma* redesenha a UI na hora; escolha persistida | ✅ implementado |
| 17 | H6 | Descobrir o *chat ID* ainda exige sair do app | 2 | Botão “Detectar meu chat” via `getUpdates` (ver #24) | ✅ resolvido |
| 18 | H5 | Token do bot fica visível ao digitar | 2 | Campo mascarado, com opção “Mostrar token” | ✅ implementado |

**Resumo:** 18 registros — 1 de severidade 4 (prevenção de erros) e 6 de severidade 3 tratados; os 2 itens então pendentes (#7 e #17) foram resolvidos na segunda rodada.


## 1.1 Segunda rodada — feedback de uso real (v0.2.0)

Um teste real do usuário revelou problemas que a primeira inspeção não pegou:

| # | Heurística | Achado | Sev. | Ação | Status |
|---|-----------|--------|:----:|------|:------:|
| 19 | H4 / H8 | Interface “pouco intuitiva” e com aparência datada (widgets ttk padrão, tabela única) | 3 | Migração para CustomTkinter: barra lateral, cartões, badges, tema claro/escuro | ✅ |
| 20 | H6 / H10 | Configuração exigia saber a ordem certa e dados técnicos | 4 | Assistente em etapas com validação real em cada passo, checklist na página Início, regras sugeridas, detecção do chat ID | ✅ |
| 21 | H9 | Erro cru `HTTP 500: model requires more system memory` repetido a cada minuto | 4 | Erro classificado → mensagem clara + sugestão de modelo menor; validação do modelo **antes** de iniciar; *back-off* | ✅ |
| 22 | H1 | Sem saber o progresso das operações | 4 | Barra, `n/total · %`, arquivo atual e tempo, na Início, no item e na barra de status | ✅ |
| 23 | H3 | Análise longa não podia ser cancelada (#7 da rodada 1) | 3 | Botão **Cancelar análise** | ✅ |
| 24 | H6 | Descobrir o chat ID exigia sair do app (#17 da rodada 1) | 2 | Botão **Detectar meu chat** + mensagem de teste | ✅ |
| 25 | H5 | Modelo podia receber mais texto que o contexto e truncar em silêncio | 3 | Divisão por contexto + re-divisão em *overflow* + relatório de cobertura | ✅ |
| 26 | H4 | Emojis fora do BMP derrubavam o Tk no Linux (*segfault*) | 4 | Removidos da UI (mantidos só nas mensagens do Telegram) | ✅ |

| 27 | H9 | `HTTP 400 chat not found` ao testar o chat usando `@usuario` (a API exige ID numérico) | 4 | Erros do Telegram classificados (token inválido, chat não encontrado, bot não iniciado, bloqueado) com instrução de correção; dica do campo e README reforçam “ID numérico” | ✅ |
| 28 | H2 | Idioma só era escolhido depois de começar; passo lógico é o primeiro | 3 | Idioma é o **primeiro passo** do assistente (padrão = idioma do sistema) e a UI muda na hora | ✅ |
| 29 | H10 | Usuário não sabia o que fazer *dentro do Telegram* | 4 | Carrossel ilustrado de 5 passos no passo do Telegram | ✅ |

| 30 | H1 / H9 | “Detectar meu chat” consultava uma vez e ficava sem feedback se o usuário ainda não tinha enviado `/start`; erro `403 bot can't send messages to bots` por usar o ID do próprio bot (dígitos do token) como chat | 4 | Detecção agora **espera até 90 s** com contagem regressiva e instrução, cancelável; o app reconhece o ID do bot e explica; mensagens para webhook ativo | ✅ |

| 31 | H1 | Não se sabia quando seria a próxima execução | 3 | Contagem regressiva por item e na Início, e tempo desde a última | ✅ |
| 32 | H3 / H7 | Fim do assistente inicial não levava aos itens; verificações de log redesenhavam as páginas (perdia a rolagem) | 2 | Vai para **Itens**; verificações de log atualizam no lugar | ✅ |
| 33 | H9 | App fechava sozinho (*segfault*) sem deixar rastro | 4 | Coleta de lixo restrita à thread do Tk, fontes compartilhadas, `crash.log`. Causa provável, não reproduzida: **monitorar** | ⚠️ |

| 34 | H2 / H5 | O campo aceitava uma lista de usuários, mas não há como descobrir o chat ID de outras pessoas; `@usuario` falhava só no envio | 3 | **Um destinatário por item**, rotulado como tal, preenchido automaticamente e validado como número; itens antigos migrados | ✅ |

Pendências (sev. ≤ 2): traduzir códigos HTTP restantes em mensagens amigáveis; sugerir tamanho de contexto conforme a RAM livre.

## 2. Matriz heurística × evidência na UI

| Heurística | Onde aparece |
|-----------|--------------|
| H1 Visibilidade do status do sistema | Barra de status, coluna *Situação*, aba *Atividade*, “Testando…” |
| H2 Correspondência com o mundo real | Vocabulário do domínio (“Pasta de logs”, “Regras”), regras em texto livre, exemplos em linguagem natural |
| H3 Controle e liberdade do usuário | Parar monitoramento, `Esc`, confirmação de exclusão, cancelar em todos os diálogos |
| H4 Consistência e padrões | Mesma estrutura de assistentes e botões; widgets nativos ttk |
| H5 Prevenção de erros | Validação, botões desabilitados, campo mascarado, confirmação |
| H6 Reconhecimento em vez de memorização | Tooltips, dicas sob campos, estado vazio |
| H7 Flexibilidade e eficiência | Atalhos de teclado, duplo clique, ação manual vs. agendada |
| H8 Design estético e minimalista | Seções opcionais, tabela enxuta, detalhes só ao selecionar um achado |
| H9 Reconhecer, diagnosticar e corrigir erros | Mensagens claras e específicas por campo; erros de entrega com orientação |
| H10 Ajuda e documentação | *Ajuda → Como usar*, README, este documento |

## 3. Rodada adicional (para a equipe)

1. Cada avaliador percorre sozinho, **antes** de comparar notas, estes cenários:
   - configurar o bot e o Ollama e testar as conexões;
   - criar um item só com logs, um só com projeto e um com os dois;
   - tentar salvar combinações inválidas;
   - baixar o Docker Compose de demonstração e rodar a demo completa;
   - trocar o idioma para inglês e voltar;
   - excluir um item.
2. Registrar cada problema na tabela acima (heurística violada, onde, severidade 0–4).
3. Consolidar duplicatas, calcular a severidade média e priorizar (sev. ≥ 3 primeiro).
4. Reavaliar após as correções e atualizar a coluna *Status*.
