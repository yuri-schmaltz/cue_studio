# Cue Studio Changelog

- 05/12 (acessibilidade do fluxo principal, g5 / P2·8): a regra `label-has-associated-control` do `eslint-plugin-jsx-a11y` acusou **153 violações reais** em 40 arquivos de `ui/src` — bem menos que os 276 do grep, que conta também os `<label>` que envolve o próprio controle (válidos). O número antigo do handoff (509 botões sem `aria-label`) contava qualquer botão, inclusive os que têm texto visível: os botões somente-ícone sem nome acessível eram 22 candidatos, dos quais 13 eram falsos positivos.
  - `eslint-plugin-jsx-a11y` entrou no lint com `label-has-associated-control`, o que torna a regra um gate de CI em vez de uma convenção. A regra aceita `htmlFor` mesmo sem controle correspondente, então `ui/src/test/labelAssociation.test.ts` varre o JSX e falha quando um `htmlFor` não tem `id` correspondente no mesmo arquivo — é o que impede um "conserto" que só cala o linter.
  - Os labels passaram a apontar para o controle real (`id`/`htmlFor` com `useId`) e os que eram títulos de seção viraram `span`/`div`; os botões somente-ícone ganharam nome acessível, e a zona de upload de arquivo virou um `<button>` real (antes era um `div` clicável, inalcançável por teclado).
  - Novo teste de regressão de teclado e foco na fila: a reordenação mantém o foco no controle e anuncia a nova posição.

- 06/12 (P2·7, musical integral): a rodada completa das 88 janelas terminou e passou em todos os critérios de aceite.
  - Master com **6.375 quadros a 25 fps, 255,0 s de vídeo e 255,0 s de áudio**, cobrindo a faixa inteira; as 22 cenas estão no plano.
  - Os **87 cortes** caem exatamente nos quadros previstos por `anchored_clip_frame_schedule` — nenhuma divergência — e os **21 cortes entre cenas** são todos distinguíveis, sem nenhum exigindo confirmação visual. Erro máximo de correspondência 1,756 contra limite de 4,0. Três folhas de contato cobrem os 21 cortes de cena.
  - A rodada foi **retomada**: o primeiro run morreu com 50 de 88 clipes, e o novo `--resume-pid` do runner reaproveitou plano, as 88 imagens de partida e a faixa. Os 50 vídeos anteriores não ficaram associados aos clipes no checkpoint, então foram refeitos.
  - Pico de 4.941 MiB de VRAM e 35.734,6 MiB de RSS; render de 7.299 s (~2 h 02 min). Recibo em `docs/MUSICAL_GPU_FULL_2026-12-06.json`, `source_commit` `762b87c`, `resumed: true`.
  - A faixa é sintética: a rodada valida quadros, cortes e deriva A/V, não o musical como obra. E1/E2/E4 continuam dependendo de outras placas.

- 06/12 (P2·7, musical): `scripts/musical_gpu_acceptance.py` passou a produzir o recibo que `check_musical_master.py` consome — antes nada no repositório o gerava, e a sentinela de 25/11 tinha sido montada à mão.
  - O runner envia `prepared_planned_clips` com `scene_index`: o `planned_clip` do checkpoint só é semeado dali, e sem isso nem o contrato de master com tempo de cena nem o verificador têm janela para ancorar.
  - A sentinela (`--mode tail`, 2 janelas finais) no SHA `762b87c` reproduz a de 25/11: **137 quadros, 5,480 s em ambas as faixas, corte no quadro 68**, nenhum corte exigindo confirmação visual, erro máximo de correspondência 0,938 contra limite de 4,0.
  - A faixa é sintética (tons de referência de 1.020 e 1.030 Hz alternando por janela): a rodada valida quadros, cortes e deriva A/V, não o musical como obra.
  - O plano integral fechou em **88 shots, 255,0 s** — as 22 cenas com quatro janelas cada, cobrindo a faixa inteira.

- 05/12 (P1·5, homologação E3 em SHA único): rodada real na RTX 3060 12 GB com o lock E3 (CUDA 13, Python 3.11) e os modelos quantizados, emitindo `docs/E3_GPU_ACCEPTANCE_2026-12-05.json` a partir do commit `4281717`.
  - Critérios de aceite batem: **73/73 quadros** no fluxo de 3 s (2,920 s de vídeo, 2,901 s de áudio) e **291/291 quadros** no master de três clipes (11,640 s em cada faixa), com reparo seletivo regenerando só o clipe invalidado (`[0, 2]` reutilizados com SHA-256 intacto) em 74,9 s.
  - O recibo é reproduzível: `git_commit` `4281717`, `git_dirty: false`, `stage: E3` — a guarda de proveniência o aceita sem isenção.
  - Ressalva da medição: `planning_ms` do fluxo de 3 s marca 105,7 s porque o runner baixou o GGUF (5,3 GB) e o `mmproj` (1 GB) do LLM dentro do fluxo. O planejamento real foram 217 tokens a 60,06 tok/s, TTFT 668 ms, offload 34/34 — a velocidade do E2 está preservada.
  - O runtime reporta FlashAttention, SageAttention e Lightx2v NVFP4 ausentes e "H3 Sol Engine unavailable"; os tempos não devem ser comparados com os recibos históricos sem considerar isso.

- 05/12 (monitor H3): `tests/test_h3_turbo_upstream_monitor.py` cobre os três casos que o plano de 25/11 pedia — revisão idêntica, nova revisão e upstream indisponível, sendo que este último falha alto em vez de parecer "sem mudança". Antes só havia teste de existência do script e do manifesto, então um monitor que reportasse "nada mudou" por motivo errado passaria na CI para sempre.

- 05/12 (P1·4, CLI no wheel): `cue-studio` e `cue` agora funcionam fora do checkout. O wheel declarava só o pacote `cli`, que importava `app.cli`, e não declarava dependência alguma: instalado em venv vazio, `import click` falhava e, com o Click instalado à parte, os dois aliases morriam com `ModuleNotFoundError: No module named 'app'`. Os testes de CLI não pegavam isso porque rodavam in-process, dentro do checkout.
  - `pyproject.toml` passou a declarar `click>=8.1`, a embarcar `app/cli.py` (via `py-modules`) e a folha `app/services/style_bible/`, e os entry points apontam para `app.cli:main`. O wheel continua sem levar `app/` — 15k+ LOC de código de modelo, licença mista.
  - Fora do checkout não existe raiz de repositório nem `VERSION`: a versão vem de `importlib.metadata`, e `APP_ROOT`/`REPO_ROOT` caem para `CUE_APP_ROOT`, `CUE_DATA_DIR` ou `~/.cue-studio` em vez de apontar para dentro do `site-packages`. O mesmo vale para o diretório de Style Bibles (`CUE_STYLE_BIBLE_DIR`).
  - `--offline-strict` falha fechado no wheel: sem `app.services.offline_strict` ele recusa o comando em vez de prometer bloqueio de egress que não consegue aplicar.
  - Novo `tests/test_cli_wheel.py` (marcado `smoke`) constrói o wheel de um `git archive` limpo, instala em venv vazio e roda os dois aliases fora do repositório; novo job `cli-wheel` na CI.

- 05/12 (YuE na UI): o YuE não tem duração nativa e os dois knobs que a decidem (`yue_run_n_segments`, `yue_segment_duration`) estavam presos no catálogo.
  - O def do handler declara `music_segment_controls` (limites e padrões do catálogo) e o Studio passou a mostrar **Segments** e **Seconds per segment** com a duração derivada, no lugar de um slider que o pipeline ignoraria.
  - A submissão envia os dois knobs e a duração que eles produzem, em vez do `duration_seconds` inventado pelo fallback dos modelos de áudio; `Load Settings` restaura os dois.
  - O `yue_max_new_tokens` cresce junto com o segmento pedido: o Stage 2 renderiza segmentos inteiros e precisa de `segment_duration × codec_fps × 2` tokens do Stage 1, e falharia com um erro sobre um knob que a UI não expõe.

- 05/12 (CI e rastreabilidade): a CI do `66ab73d` estava vermelha em dois jobs desde 28/11.
  - **Job `runtime-locks`:** `scripts/verify_runtime_locks.py` precisa de `packaging` e o job não instalava dependências (`ModuleNotFoundError`). `packaging==26.3` — mesmo pino dos locks de runtime — foi declarado em `app/requirements-ci.txt` e o job passou a instalar o arquivo canônico.
  - **Job `guard` (8 testes):** o JSON do `loudnorm` era lido com `json.loads(stderr[stderr.rfind('{'):])`, o que quebra com `JSONDecodeError: Extra data` em builds de FFmpeg que imprimem o trailer de muxing depois do bloco. O novo `parse_loudnorm_payload` (`app/services/reference_acceptance.py`) decodifica a partir de um `{` candidato e ignora o texto seguinte, preservando a rejeição de stems sem nível mensurável.
  - **Rastreabilidade:** os recibos de 25/11 citam commits de checkouts de validação nunca publicados; `tests/test_release_receipt_provenance.py` falha se um recibo novo citar commit ausente do repositório. O job `guard` passou a fazer checkout com `fetch-depth: 0`, porque no clone raso padrão os commits citados pelos recibos históricos não existem e a guarda acusava todos eles; em clone raso a guarda pula com motivo explícito em vez de reprovar evidência que existe.
- 25/11 (estabilização): sentinela GPU do musical, unificação das dependências de CI em `app/requirements-ci.txt`, monitor de upstream do H3 Turbo e correções de remontagem/reparo do Director. Evidências em `docs/CURRENT_STATE.md`.
- 28/11: dados e verificador da sentinela do musical (`scripts/check_musical_master.py`).

- 16/11 (E1–E3): concluídas as entregas E1, E2 e E3 de `docs/PLANO_OTIMIZACAO_PRODUCAO.md`:
  - **E1 (F3, F4, F1):** diagnóstico acionável com sanitização de credenciais e distinção GPU VRAM OOM vs Host RAM OOM (`app/services/error_diagnostics.py`, `DirectorErrorBanner.tsx`, `WizardPage.tsx`); correção raiz da perda de quadros 73→69/71 no mux H.264/AAC (`apad` em `app/shared/utils/audio_video.py` e preservação do frame 0 para `image_start` em `app/wgp.py`), recibos `.validation.json` e quarentena `.failed.*.mp4` preservando takes aprovados (`app/services/media_publication.py`); retomada e reparo seletivo com assinaturas de insumos e endpoint `/api/v1/director/pipelines/{pid}/repair/preview` (`app/services/director_pipeline.py`).
  - **E2 (F2, F5):** detecção de GPU NVIDIA no Linux e auto-instalação da build CUDA 12.8 do `llama-server` (`b12359` + `cudart`), elevando o Gemma 4 E4B na RTX 3060 de `10,18 tok/s` (CPU) para `56,55–73,47 tok/s` (CUDA, `34/34` camadas) e reduzindo o planejamento de 3s de `60,57 s` para `11,09 s` (-81,7%); isolamento de prefix cache por projeto e gestor de ciclo de vida de VRAM por etapa (`app/services/model_lifecycle.py`, `/api/v1/system/vram-lifecycle`).
  - **E3 (F6, homologação GPU e pacotes):** suíte Playwright `tests/test_wizard_e2e_browser.py` expandida com recuperação de CUDA OOM em 1 clique no Wizard, rejeição de mídia inválida preservando take aprovado, preview/execução de reparo seletivo e exportação no Editor; homologação real na RTX 3060 registrada em `docs/E3_GPU_ACCEPTANCE_2026-11-16.json` (`73/73` quadros no fluxo 3s e `291/291` quadros + reparo seletivo no fluxo de 3 clipes); pacotes `.deb` e `.AppImage` 2.5.2 gerados e verificados.
- 16/11: fechadas as falhas de erro/OOM e retry por clip do Director (`launch.py`, `wgp.py`, `oom_detect.py`, `director_pipeline.py`, `directorPlanningSlice.ts`, `DirectorBriefingColumn.tsx`) e concluída a entrega E0 de `docs/PLANO_OTIMIZACAO_PRODUCAO.md` (projetos de referência, recibos estruturados `docs/E0_BASELINE_RECEIPT.json` e `docs/E0_GPU_BASELINE_2026-11-16.json`, telemetria LLM `tok_s`/`ttft_ms` e job `wizard-browser` na CI).
- 06/11: planejamento de vídeos breves e geração respeitam a duração aproximada solicitada; removido piso artificial de cinco segundos. Evidências em `docs/DURATION_BUDGET_2026-11-06.md`.

## Em desenvolvimento, 05/11/2026

- Wizard com seis etapas, revisões de produção, retomada pelo rascunho do projeto e interface em inglês.
- Leitura de cenas no formato `Cena 01 | 00:00–00:10`, com limites de atos independentes das cenas.
- Atualização automática do código Python por manifesto de hashes, independente do lock, preservando arquivos pessoais e modelos.
- Seletores HTML de anexos no Linux restauram a última pasta confirmada; regressão em GTK/WebKit real.
- Exclusão de uploads no Editor, correção dos aliases Linux de bibliotecas do llama-server e melhorias dos controles/referências do Director.
- Novos pacotes .deb e AppImage sujeitos aos recibos da rodada em `docs/RELEASE_VALIDATION_2026-11-06.json`.

## Em desenvolvimento — 04/11/2026

- **O Director agora diz o preço do projeto antes de gastar GPU.** Uma faixa de 4:15 vira uma dúzia de renders — e, numa GPU modesta, isso são horas de computação ou uma queda por falta de memória no meio do caminho, com a conta já cobrada. O novo cartão *Pre-flight*, encaixado logo acima dos controles de ação, responde três perguntas antes do botão *Generate Videos*: quantos clipes o plano virou, quanto tempo o render vai levar **nesta máquina** e se o clip mais longo cabe na VRAM deste GPU. A estimativa sai do histórico local de tempos da própria máquina (mediana de segundos por unidade de trabalho), não de uma constante genérica; e o aviso de memória usa a mesma política de VRAM e o mesmo perfil de execução que o pipeline vai usar. Sem histórico para o modelo, o cartão diz *"Not available yet"* em vez de inventar um número. Detalhes em `docs/HANDOFF.md`.

- **A aritmética de duração de clipe deixou de existir em dois lugares.** O pipeline e o pré-flight precisam concordar sobre quantos quadros um plano de N segundos vira, ou a estimativa descreve um render que nunca acontece. A regra dos segundos como verdade independente de fps e o arredondamento com resíduo acumulado para a treliça `latent * n + 1` passaram para `app/services/director/clip_schedule.py`, e o pipeline passou a delegar. Foi o que impediu o preflight de reproduzir o bug antigo em que uma música de 4:15 era encurtada silenciosamente na proporção 16/25.

- **O histórico de tempos aprendeu a casar por modelo e resolução.** A chave de família do ETA também fixa as imagens de entrada/saída e os guias de áudio de cada clipe — e um clipe de videoclip sempre carrega o áudio, então o padrão nunca casava com as amostras de um render comum. Um casamento mais grosso (modelo + resolução) recupera a taxa local de segundos por trabalho, e o histórico passa a expor também a maior passagem que esta máquina já renderizou para aquele modelo, que serve de teto de memória comprovado.

## Em desenvolvimento — 30/10/2026

- **O YuE entrou como modelo de música.** O código do YuE estava no repositório desde o começo, mas nunca funcionou: o import do `LlamaForCausalLM` apontava para um módulo que não existe (`shared.llama_3_2`), não havia definição de catálogo — então o modelo não aparecia em lugar nenhum da UI — e a lista de download trazia só `config.json`, ou seja, os pesos de 18 GB nunca eram baixados. Agora há duas variantes no catálogo (`yue`, com o planejador de 7B "chain of thought", e `yue_icl`, que se condiciona a uma gravação de referência), o Stage 1 fragmentado é montado a partir dos três shards e o Stage 2 e o codec xcodec entram pelo fluxo de download padrão. O modelo também ganhou guia de songwriting próprio — o YuE pede **letra no prompt e tags de estilo no alt_prompt** (`pop, dreamy, warm vocal, female`), não uma caption como o MiniMax-Music3 —, badge na UI e entrada na matriz de capacidades. Detalhes em `docs/YUE_MUSIC_MODEL.md`.

- **O campo de upload da capa do projeto agora é 16:9.** A área de arrastar-e-soltar tinha altura fixa de 96px — uma faixa 5:1 que não dizia nada sobre a proporção do resultado. Como a capa aparece no card do projeto e define a "cara" do trabalho, o campo agora respeita a proporção do vídeo (16:9 por padrão) e o preview da imagem enviada usa o mesmo formato, então o que se arrasta já aparece no formato em que vai ser exibido.

- **A auditoria de UI virou plano de ação, e o plano foi executado.** O relatório `docs/UI_AUDIT_2026-11-03.md` listava 24 achados; este ciclo fecha os 8 lotes planejados, do layout de 3 colunas do Editor à nomenclatura dos filtros da aba Medias.

- **O Editor voltou a ser de 3 colunas no desktop.** A "Media bin" que existia no código era desligada: cada seleção de mídia forçava `mobilePanel:'inspector'`, e o painel esquerdo passava `compact` incondicionalmente — matando o layout de 3 colunas que já estava implementado. Agora o desktop mostra *Media bin | Preview+Timeline | Inspector*, e o painel esquerdo virou o drawer móvel (`≤767px`), onde ele de fato pertence.

- **O rodapé do Director ganhou hierarquia.** "Send" continua sendo a ação primária (`bg-accent-blue`), mas "Queue" usava a mesma cor com semântica oposta — enfileirar não é executar. "Queue" virou botão neutro (`bg-bg-tertiary` + borda).

- **As abas do app, do Studio e do Director compartilham um componente.** Três linguagens visuais diferentes (caps com sublinhado, pílula arredondada, pill segmentado) viraram uma primitiva só, `TabStrip`, com navegação por teclado (Arrow/Home/End) e `aria` completo — inclusive no container, sem o que o teste existente exigia.

- **Os rodapés do Director têm uma altura só (54px).** Antes eram três alturas diferentes (38/44/variável). As mensagens transitórias ("script error", "draft enfileirado") deixaram de empurrar o rodapé e passaram a flutuar acima dele (`absolute bottom-full`), então a coluna não "pula" quando algo muda.

- **A coluna direita do Director tem o preview sempre visível.** "Generation Options" virou uma seção com botão expansível que abre um drawer (`max-h-[42vh]`), e o preview embaixo deixou de sumir. "Basic mode active…" virou "Advanced parameters run on the model's recommended values."

- **Modelo e VRAM aparecem uma vez só.** O widget de modelo e VRAM (com barra de pressão, âmbar acima de 90%) foi extraído para `DirectorStatusFooter` e compartilhado entre as colunas — a informação aparecia replicada.

- **As abas do briefing renomeadas.** "References" → **Visuals**, "Description" → **Story**. O botão Send agora diz o alvo no `title`/`aria-label`, e a aba Visuals explica por que o Send está desabilitado.

- **O Director fala inglês de ponta a ponta** (rótulos, mensagens, estados vazios) e o vocabulário ficou consistente: "clip" no videoclipe, "scene" no curta-metragem.

- **O Advanced Settings do Studio deixou de ser uma parede.** As 1300+ linhas atrás de um único acordeão foram agrupadas em 8 seções colapsáveis (Output & Resolution, Presets & Adapters, Model Loading, Sampling & Guidance, Audio & Speech, Output & Post-processing, Pipeline & Sampling, Conditioning & Prompt, Soundtrack & Output) — o custo de leitura acompanha o que a pessoa realmente toca.

- **A barra de status e as abas do Studio não mentem mais.** O mesmo estado (`activeTab`) controlava duas telas no mobile e duas colunas no desktop, e no desktop o clique na aba não mudava nada na tela. Agora o estado é do mobile (`mobileTab`) e o desktop decide pelo próprio layout.

- **Os filtros da aba Medias têm nomes coerentes.** "Edits" (para `avatars`, que também traz avatares) virou "Avatars & Edits", e "MC" (para "Multi-clip") virou "Multi".

- **A aba Queue não muda de layout quando o primeiro item chega.** A barra de ações (Start all / Start Director) agora é sempre renderizada — desabilitada quando não há nada para iniciar — em vez de sumir e deixar os botões saltarem de posição.

- **As ações de cada item da fila foram agrupadas.** As setas de reordenar compartilham um grupo, e a ação destrutiva ("Remove from queue") fica separada por um divisor — as duas não leem mais como o mesmo tipo de controle.

- **Os rótulos das abas de Configurations cabem.** "General, Theme & Alerts" / "Hardware, AI & Performance" / "Storage & Workspaces" viraram "General" / "Hardware" / "Storage"; o conteúdo de cada painel já lista o que tem dentro.

- **O contador de clipes tem um formato só.** "25 clips", "1 / 25", "Clip #1", "3/25 approved" eram quatro formatos para o mesmo número. Agora o total usa "N clips" (ou "N scenes") e a posição usa "Clip 3 of 25" — com um módulo único (`director/clipNoun.ts`) como fonte da terminologia.

- **No Studio, o tile "Control video" duplicado foi desambiguado.** O segundo tile (motion source) agora se chama **"Guide video"**, e os presets de posição de frame ficaram explícitos ("0%" / "25%" / "50%" / "75%" / "100%") em vez de "Start / Mid / End", que pareciam duração.

- **Os cards do Director respiram dentro do bubble.** As margens negativas (`-mb-5`) que compensavam um rodapé que não existe mais foram removidas — o card não encosta mais na borda do bubble.

- **Os cards de projeto têm um menu de ações.** Com Open/Edit/Browse visíveis e o resto (Duplicate, Pin, Settings, Delete) num menu "⋯", a ação destrutiva deixou de dividir a mesma fileira das ações inócuas.

- **A barra de status do Director virou um card.** Ela era uma tira crua colada na borda inferior do stage (`border-top` + fundo translúcido), e lia como sobras das colunas. Agora usa a mesma casca da faixa de abas da aplicação — mesma borda, mesmo raio de 12px, mesmo fundo — para que a barra e a navegação do topo se leiam como peças do mesmo sistema.

- **A revisão das cenas voltou a ter barra de rolagem.** O card "Review scene plan" não tinha área rolável própria e a coluna do stage corta o que passa da altura dela (`overflow:hidden`): com 25 cenas o card crescia para fora e as cenas do fim ficavam inalcançáveis — sem scrollbar para chegar lá. Agora o card é a área rolável (o mesmo padrão da coluna de cenas) e as ações de aprovação — "Approve all scenes" e o botão de continuar — ficam fixas no rodapé, porque são necessárias enquanto se lê a última cena também.

- **O pipeline ganhou uma barra de status própria.** Os dez passos viviam num rodapé *dentro* da coluna central, então o progresso só aparecia enquanto aquela coluna estava na tela — lendo o briefing à esquerda ou as opções técnicas à direita, não havia ideia de onde a execução tinha chegado. Como os passos descrevem a execução inteira, e não uma coluna, agora ficam numa barra dedicada sob as três colunas, visível de qualquer painel. O painel antigo foi removido e a barra cabota em uma linha de 38px: estado do pipeline à esquerda, tracker segmentado no meio, etapa atual e contador `X/10` à direita (antes eram duas linhas empilhadas de 54px).
- **O botão "Generate Start Images" ficou no lugar do pipeline.** Com o tracker para fora da coluna, o rodapé dela ficou livre — e é lá que a ação agora vive, no ponto exato onde o progresso aparecia antes. O botão saiu do fim da lista de prompts, onde ficava escondido depois de uma rolagem longa.
- **O "Regenerate" ficou ao lado do contador de cenas.** Ele estava no fim da lista de prompts, abaixo da última cena — longe do contador "N cenas" que dá a escala do trabalho. Agora encosta no badge, à esquerda, e reinicia o planejamento sem que a lista precise ser rolada até o fim.
- **O navegador de clipes e o timecode desceram para o prompt de vídeo.** O seletor `‹ 1 / 25 ›` e a faixa `0.0s – 5.0s (5.0s)` ficavam no topo do preview, enquanto o prompt que eles controlavam estava dois blocos abaixo, e o header do prompt mostrava um "1 de 25" redundante com o próprio contador do seletor. A navegação e o timecode passaram para o header do "Prompt de Vídeo (Cena #N)", e o "1 de 25" saiu — trocar de cena e ler o prompt dela agora acontecem no mesmo lugar.

- **O texto de "Saved per project…" saiu do Negative prompt.** A frase explicativa repetia o óbvio logo abaixo de um campo que já diz "Negative prompt" e que todo mundo reconhece — e ocupava espaço no card. O campo ficou só com o rótulo, o botão "Auto from scene" e a área de texto.
- **Modelos, LoRAs e Negative prompt vivem num card só.** Antes eram três caixas empilhadas (modelos, Image LoRAs, Video LoRAs) e o Negative prompt era um quarto painel solto logo abaixo. Agora é um único bloco com divisores internos: os modelos no topo, as listas de LoRA no meio e o Negative prompt fechando a base do card — que é onde ele realmente está no fluxo, já que é a última coisa que se configura antes de gerar.
- **A taxa de quadros é mostrada, não escolhida.** O FPS não é um parâmetro do render: o backend lê o valor da definição do modelo (`director_pipeline.py` — *"Get FPS from model definition (reliable)"*), ignorando o que o navegador envia. A UI agora diz isso explicitamente sob o seletor de modelo de vídeo ("25 fps — defined by the model…"), em vez de deixar o autor procurar um controle que não existe nem alteraria o resultado.
- **O card de vozes ficou mais amigável e duas vezes mais alto.** "IDENTIFIED VOICES & CHARACTERS" virou "Who we found in the track", e o card de cada voz passou de 78px para 156px: a foto de referência (agora 48×48) e os trechos de letra são justamente as duas coisas que o autor lê, e estavam espremidas num card de uma linha.
- **O card CLIP STRUCTURE tem 1/3 a mais de altura — e usa o espaço.** A faixa proporcional de clipes continua legível em 48px, mas o espaço extra não ficou vazio: o card passou a listar o **resumo por seção** (quantos clipes cada parte da música recebeu e quanto tempo ela ocupa), que é a informação que responde "como a música foi dividida?" antes de gerar.

- **A foto de referência cabe inteira no card.** O preview da referência usava `object-cover`, que recorta a imagem até o formato do card — e uma foto de retrato ou quadrada perdia justamente o assunto que o Director deveria copiar. O card de referência (192px), o preview de 80px do painel Director e os avatares dos personagens passam a conter a imagem, com o fundo do próprio card servindo de moldura.
- **Os rótulos "Image model" e "Video model" não são mais comprimidos.** Os rótulos da coluna Generation Options tinham largura fixa de 68px, menor que o próprio texto em caixa alta (≈77px medidos), e quebravam em duas linhas ("IMAGE / MODEL"). O rótulo agora tem largura suficiente e nunca quebra; o combobox ao lado encolhe para abrir espaço.

- **O roteiro passa a comandar os cortes do clipe.** Até aqui o clip structure saía exclusivamente da análise do áudio (seções e energia), produzindo um corte a cada ~20s — lento demais para um videoclipe — e o roteiro apenas decorava os clipes depois, colando cenas sobre uma estrutura já decidida. Agora o roteiro é a autoridade sobre os pontos de corte. Novo `app/services/director/script_structure.py` converte os timecodes do roteiro em clipes, com duas granularidades: **Cenas** (uma por cabeçalho de cena) e **Passos** (uma por sub-beat ancorado no tempo). O áudio continua anotando cada clipe — seção, energia, speaker dominante, frames — mas não dita mais onde cortar. Um toggle visível "Cortes: Áudio | Roteiro" aparece no card CLIP STRUCTURE, e a escolha (e a granularidade) é persistida no draft do workspace. Na faixa real de 4:15 com 12 cenas e 25 beats, a escolha passa de 13 clipes (áudio) para 14 (cenas) ou **25 (passos)**.
- **Cenas longas são divididas de forma equilibrada e com os tempos do autor.** Uma cena de 27s não é mais quebrada por um resto arbitrário de 1,1s: o corte usa os timecodes que o autor escreveu dentro da cena e, na falta deles, divide em partes de duração parecida. Unidades curtas demais são absorvidas pela vizinha em vez de serem anexadas a ela. Roteiros degenerados são limitados a 200 clipes (o mesmo teto do editor de timeline), com agrupamento balanceado. Roteiros sem timecode preservam o plano por áudio anterior.
- **Corrigido o fallback que classificava todo clipe como "verse".** O planner de music video lia `clip.get("label")`, mas o planejador de áudio emite `section_label` — o campo sempre vinha vazio e todo clipe caía no fallback. a estratégia visual por seção (intro de estabelecimento, chorus dinâmico, outro pull-back) nunca era aplicada. Passa a existir `_clip_section()` como fonte única da seção do clipe.
- **A foto do personagem não se quebra mais ao reabrir o projeto.** A imagem do speaker era escolhida no navegador e guardada no draft como uma URL `blob:` — que só existe enquanto a aba estiver aberta. Ao recarregar, o Director pintava o ícone de imagem quebrada no card IDENTIFIED VOICES, em References › Characters e no painel Director; e o `File` virava `{}` no JSON, sumindo também da referência enviada ao pipeline. Agora a foto é enviada ao servidor assim que é escolhida e o draft guarda o caminho (`imagePath`), que vira a URL servida (`/api/v1/uploads/…`); o `blob:` fica só como preview transitório. O draft nunca mais grava `File` nem `blob:` — inclusive ao ser restaurado, onde prévias mortas são descartadas.
- **O autosave do draft passou a enxergar os personagens.** O efeito que persiste o briefing no workspace observava o áudio, a análise, os clipes planejados e a descrição, mas **não** os mapeamentos de speaker. Renomear um personagem, trocar seu papel ou escolher a foto alterava a tela e sumia no reload — era o que fazia a foto parecer "perdida" mesmo com a mídia salva no servidor. O autosave agora observa `directorSpeakerMappings`, e um briefing que só tem personagens (sem áudio nem descrição) também é salvo.
- **A foto do personagem chega ao pipeline.** Corrigir a exibição não bastava: a foto aparecia na interface mas não era enviada ao renderizador. O upload das referências reunia o caminho do servidor do speaker, porém quem consumia esse mapa exigia o `File` em memória — que não existe mais depois de um reload —, então toda referência restaurada de um draft era descartada silenciosamente. O caminho do servidor passou a ser a única chave, e a foto do speaker entra como referência de personagem (com o rótulo do nome alinhado ao índice) tanto no planejamento quanto na submissão do pipeline.
- **O polish conhece o nome do cantor.** Um videoclipe não tem uma lista de personagens — as pessoas são as vozes identificadas, com nome e papel vocal. O planejador já transformava essas vozes em perfis de personagem, mas a camada de polish recebia uma lista vazia: o mapa de nomes ficava vazio e o nome do intérprete podia ser trocado por um "the man" genérico ou descartado como nome inventado. Os perfis agora são derivados das vozes quando a lista de personagens não existe, e chegam ao polish com nome, descrição e papel vocal.
- **O plano finished não se perde mais no reload.** O endpoint de planejamento v2 registra um pipeline para que um refresh possa reanexar a ele, mas esse registro não tem worker: nada nunca o tirava de "running". Como o frontend trata um pipeline ativo como "não salve o draft", o resultado do planejamento nunca chegava ao disco — as 25 cenas e seus prompts desapareciam a cada recarga. O pipeline registrado agora é finalizado quando o plano volta, e o guard do autosave deixou de tratar um pipeline que só passou pela fase de planejamento como ativo.
- **A foto do personagem chega ao LLM.** O endpoint v2 repassava ao planejador apenas um subconjunto das chaves do pedido — as referências de personagem e seus rótulos ficavam de fora. A foto aparecia na interface e na interface de revisão, mas o modelo nunca a via: escrevia prompts para um personagem que nunca tinha visto. As chaves de referência agora são repassadas, e a foto é anexada à mensagem do LLM.
- **O prompt técnico deixou de ser um acordeão.** A direção técnica do filme inteiro — taxa de quadros, material, iluminação, técnica de câmera, fade final — valia para todos os clipes, mas ficava escondida atrás de um chevron enquanto o autor escrevia as cenas, e o bloco crescia com o texto empurrando o roteiro para baixo a cada tecla. Agora o campo está sempre aberto, com altura fixa, e a única interação é escrever nele.
- **Reabrir um projeto volta a reconciliar o roteiro.** Ao carregar o draft, a reconciliação contra o áudio não era refeita, então o controle de origem afirmava falsamente que o roteiro não tinha timecodes — mesmo com a Description cheia deles. Agora `loadDirectorDraft` dispara a reconciliação, e a escolha de origem/granularidade é restaurada do draft.

- **Roteiro ancorado no tempo no Director.** A Description agora é interpretada como roteiro: `CENA 2: Entrada de Gary (0:11 - 0:28)` passa a produzir cenas ancoradas no tempo, em vez de virar uma única string "Scene Concept". Novo `app/services/director/scene_script.py` faz o parsing (cabeçalhos de cena, faixas `0:11 - 0:28`, trechos de letra entre aspas) e a reconciliação contra a duração real do áudio. `plan_clip_structure` aceita `window_start`/`window_end` para restringir o plano de clipes a um trecho da faixa (mantendo tempos absolutos, que o pipeline de áudio já consome). O planner de music video associa cada clipe à cena que cobre seu intervalo. Novo `POST /api/v1/director/script-reconcile` e um banner na UI avisam "seu roteiro cobre 0:45 de 4:15" e oferecem limitar o plano ao trecho roteirizado. Briefings sem timecode preservam o comportamento anterior (roteiro inteiro como conceito global).
- **Roteiro em formato de screenplay.** O parser passou a aceitar o formato que os roteiros realmente usam: cabeçalhos markdown (`### **CENA 1: ...**`), a linha `Visual:` de cada cena como plano de shot, sub-beats ancorados no tempo (`- **0:00 - 0:05:** ...`) e um bloco final de prompt técnico consolidado. O prompt técnico (fps, material, iluminação, fade-out) descreve o filme inteiro e passou a ser global, em vez de ficar grudado na última cena. Cada clipe recebe agora a linha de `Visual:` da cena e os sub-beats que ele cobre, e não só o bloco de texto da cena. O bloco técnico também é reconhecido quando é colado sem cabeçalho, como um parágrafo longo entre aspas no fim do roteiro.
- **Prompt técnico em campo próprio.** A Description passou a ter dois campos: as cenas (roteiro com timecodes) e o prompt técnico consolidado (fps, material, iluminação, técnica de câmera, fade final). O campo técnico é colapsado por padrão e viaja para todos os clipes, separado das cenas — que continuam vinculadas ao trecho da música que descrevem. O prompt técnico escrito no campo próprio tem precedência sobre um bloco técnico colado dentro do roteiro. O valor é persistido no draft do workspace, nos snapshots e no estado do pipeline, e chega ao planner tanto no caminho v2 quanto no legado.
- Corrigidos bootstrap de testes sem PyTorch, preservação de CUDA funcional, boot com configuração parcial e respostas tardias de rascunho que apagavam defaults do projeto.
- Removidas montagem duplicada de capacidades e inicialização do launcher como efeito da importação do router de cinema; contrato HTTP agora verifica duplicatas com prefixos reais.
- Extraídos defaults/schema do runtime, rotas de documentos/mídia do editor e biblioteca de outputs. Restauração e Director carregam sob demanda; submissão Studio usa slice síncrono que preserva o estado no clique.
- Chunks abaixo de 220 kB com gate obrigatório; Node compatível declarado e CI atualizado para Node 22.
- Instalados locks E0–E4 com hashes em ambientes independentes; CPU com 282 pacotes e GPU/CUDA 13 com 300. Rebuild explícito do decord preserva código/biblioteca. Benchmarks nos demais hardwares seguem pendentes.
- Corrigida perda do último quadro no export Editor e preservação de parâmetros de janela em pedidos atuais sem versão.
- Validação real admite keyframes finais, snapshots imutáveis de receita e medição de duração nativa; a margem de trim é gerada pelo modelo, sem completar o filme com quadros repetidos.
- Consolidados estado atual, handoff e pendências; históricos preservados em `docs/history/`. Nova produção real em andamento, sem declaração antecipada de aprovação artística.

## Em desenvolvimento — 19/10/2026

- Corrigida a ativação offline da CLI, a auditoria persistente do bloqueio HTTP e a função usada pelo Web Push.
- Extraídas as rotas de preferências do Studio e as regras de apresentação de atividade do Director; contratos preservados.
- Junção de vídeos publica somente após codificação e validação em arquivo temporário; falha ou cancelamento preservam o destino anterior. Referências removidas impedem retomada antes do despacho.
- F2 agora usa jobs reais do Studio, sem substituições sintéticas, e separa medição técnica de revisão artística vinculada ao hash do master. F3 cobre falhas de processo, cancelamento concorrente e replay de retake.
- Corrigida a montagem das rotas de capacidades e proveniência; bundles preservam caminhos relativos e rejeitam travessia. Metadados legados ou checkpoint desconhecido permanecem `needs_review`.
- Lockfile preserva extras e hashes de requirements, valida faixas de versão e marcadores, e rejeita declarações não suportadas sem descartá-las silenciosamente.
- Testes isolam também `wgp_config.json`. CI inclui Vitest e dependências HTTP/CLI explícitas. Documentação histórica foi identificada como tal.


## v2.5.2 — 2026-09-29 (housekeeping — UI bulk actions + fixture isolation)

- **Media gallery bulk actions** (`ui/src/components/MainContent/MainContent.tsx`,
  `MediaGallery.tsx`, `MediaInspector.tsx`, `useStore.ts`):
  - New `MediaGallery`/`MediaInspector` split replaces the old
    `ThumbnailGallery`/`MediaFeedItem`/`VideoInfoBar`/`VideoPlayer`
    quartet. The gallery owns click-to-inspect; the inspector renders
    the currently selected asset's metadata. Selection state is
    independent so the user can tick a batch without losing focus.
  - New `bulkDeleteSelectedOutputs()` action wires select-all,
    shift-range, and bulk-delete into the store. Sequential deletes
    for now (cheap for tens of items); can swap to a `/bulk` endpoint
    later without changing call sites.
  - `webWorker.ts`/`layout.worker.ts` deleted — gallery no longer uses
    a web worker for layout.
- **`_friendly_pipeline_name` hardening** (`app/services/director_pipeline.py`,
  `ui/src/components/DirectorDashboard/DirectorDashboard.tsx`):
  - Falls back to `Workflow: run <stamp>` (single colon) instead of
    stacking two `·` separators back to back when the scene description
    is empty. Mirrored on the frontend fallback so the dropdown stays
    consistent.
  - `display_name` is now derived on read instead of stored in the
    pipeline state, so helper improvements (stopwords, truncation,
    fallback format) propagate to old pipelines without a migration.
- **`list_pipeline_states` recursion** (`app/services/director_pipeline.py`):
  - The dashboard scan now descends one extra level into
    `<out>/.director/<pid>/` so pipelines registered via the v2 plan
    `register_only=True` path become discoverable from the Dashboard,
    fixing browser-refresh recovery for that flow.
- **Fixture isolation fix** (`tests/test_dashboard_friendly_name.py`):
  - The helper that re-execs `_friendly_pipeline_name` from source
    used to install `services`/`models` stubs into `sys.modules`
    **without rolling them back**. Subsequent test modules doing
    `from services.X import ...` received the empty stub instead of
    the real package, surfacing as `AttributeError: module 'services'
    has no attribute 'director'` in adjacent suites. The helper now
    tracks which stubs it installed and removes them in a `finally`
    block, restoring anything that was there before.
- **`test_standalone_launch` bit-rot fixes**:
  - `test_ensure_service_skips_when_version_matches` now accepts
    either the legacy `(skipped)` phrasing or the current
    "já está rodando na porta X" banner.
  - `test_fallback_preserves_env_and_managed_restart` uses the
    em-dash (`\u2014`) in its fake `launch.py` output so it matches
    the `start.sh` log-scanner regex.
  - Timeout raised from 20s to 120s for the `start.sh` real-process
    bring-up (some CI environments need >60s to bind).
- **Tests**: full repo gauntlet is now **605 passed, 0 failed**
  (was 559 passed + 36 failed from fixture isolation + 2 from
  bit-rot). 12 tests previously failing in
  `test_dashboard_friendly_name` adjacent cascade are now green.

## v2.5.1 — 2026-09-29 (Video Editor — security hardening)

- **Path-traversal guard** on `VideoEditor.export(output_path=...)`:
  rejects any path that does not resolve inside the editor root.
  Prevents the HTTP `/api/v1/editor/projects/{id}/export` endpoint
  from being used to make ffmpeg write to `/tmp`, `/etc`, or any
  arbitrary filesystem location. Raises `EditorError` (mapped to
  HTTP 400).
- **Editor root resolution** now follows the Cue Studio workspace
  layout: `CUE_EDITOR_DIR` env var → `wgp.server_config["services"]
  ["projects_root_path"]` (if it exists) → `wgp.server_config["save_path"]`
  → `~/.cue_studio/editor`. Projects now live next to the rest of the
  workspace tree instead of in a separate shadow directory.
- **Router `Body(default=None)`** instead of `default_factory=ExportIn`
  so `POST /export` with an empty body uses the default path (no
  spurious `null` payload from pydantic).
- **7 new tests** (path-traversal rejection x3, root-follows-save-path,
  router 400 on bad path, MCP 400 on bad path, empty-body default).
  Total migration test surface: **254 passing**.

## v2.5.0 — 2026-09-29 (Video Editor — backend preview)

- **Video Editor (backend).** Durable per-workspace timeline of clips
  with CRUD + export. New module `services.video_editor` (≈400 LOC) with:
    - project create/list/get/delete
    - clip add / remove / reorder / trim / split
    - export via the existing `wgp.concatenate_multi_clip_videos`
      ffmpeg concat-FILTER pipeline
    - atomic JSON persistence (`tmp + fsync + os.replace`)
    - sanitization on load (state whitelist, label cap, clip-end
      coercion, NaN/negative guard)
- **HTTP API** at `/api/v1/editor`:
    - `GET  /api/v1/editor/projects` list
    - `POST /api/v1/editor/projects` create
    - `GET  /api/v1/editor/projects/{id}` get
    - `DELETE /api/v1/editor/projects/{id}` delete
    - `POST /api/v1/editor/projects/{id}/clips` add
    - `DELETE /api/v1/editor/projects/{id}/clips/{clip_id}` remove
    - `POST /api/v1/editor/projects/{id}/clips/reorder` reorder
    - `POST /api/v1/editor/projects/{id}/clips/{clip_id}/trim` trim
    - `POST /api/v1/editor/projects/{id}/clips/{clip_id}/split` split
    - `POST /api/v1/editor/projects/{id}/export` export to mp4
- **Two new MCP tools** (`editor_list_projects`, `editor_export`).
  Surface is now 12 read-mostly entries.
- **57 new pytest tests** across 3 files (service 33, router 17, MCP 7).
  0 regressions. `ffmpeg_available()` and `ffprobe_duration()` helpers
  ship alongside the service.
- The timeline UI is deferred to a follow-up effort (Phase D-full)
  because the original HocusPocus editor is a 4-5 sprint undertaking;
  the HTTP/MCP surface is stable and ready to drive a custom UI today.
- See `docs/VIDEO_EDITOR.md` for the full reference.

## v2.4.0 — 2026-09-28 (Wizard in-app LLM agent)

- **Wizard agent.** Durable per-workspace orchestration checkpoints
  driven by the local LLM. Two new modules:
    - `services.wizard_workflows` — atomic JSON store with revision
      counter, sanitization (sensitive key redaction, depth limits,
      null byte stripping), 0o600 POSIX, 100 workflows cap.
    - `services.wizard_supervisor` — deterministic FSM that calls
      `llm_router.generate_for_role` for each pending step. Validates
      LLM output against the step's `required` keys; retries up to
      `max_attempts` before marking the step `failed`.
- **HTTP API** at `/api/v1/wizard`:
    - `GET  /api/v1/wizard/workflows` list (limit)
    - `GET  /api/v1/wizard/workflows/{id}` one
    - `POST /api/v1/wizard/workflows` create
    - `POST /api/v1/wizard/workflows/{id}/steps` add step
    - `POST /api/v1/wizard/workflows/{id}/run` run one step
    - `POST /api/v1/wizard/workflows/{id}/run-all` run pending steps
    - `DELETE /api/v1/wizard/workflows/{id}` delete
- **Three new MCP tools** (`wizard_list_workflows`, `wizard_get_workflow`,
  `wizard_run_step`). The tool surface is now 10 read-mostly entries.
- **56 new pytest tests** across 3 files (workflows 27, supervisor 15,
  router 14). 0 regressions.
- **Dual-module singleton fix** also applied to `routers/wizard.py`
  using the same `importlib.find_spec` pattern as routers/mcp.py and
  routers/productions.py.

See [docs/WIZARD.md](docs/WIZARD.md) for the API + state machine +
sanitization rules + operational notes.

Part of the HocusPocus migration plan; see
[docs/MIGRATION_HOCUSPOCUS.md](docs/MIGRATION_HOCUSPOCUS.md). Phase D
(Video Editor) is the next item but is recommended as a future
release — see MIGRATION_HOCUSPOCUS.md for rationale.

## v2.3.0 — 2026-09-28 (Production Run state machine)

- **Production Run persistence.** Director pipelines now persist to SQLite
  via a new `services.production_store.ProductionStore` (WAL mode,
  foreign keys ON, thread-safe). Three tables: `productions`, `runs`,
  `production_events`. A pipeline that crashes mid-stage can be resumed
  after restart; retries create new Run rows with `attempt += 1` so the
  catalog keeps the full retry history.
- **HTTP API** at `/api/v1/productions`:
    - `GET  /api/v1/productions` list (filter by status, limit)
    - `GET  /api/v1/productions/{id}` one production + its runs
    - `GET  /api/v1/productions/{id}/runs`
    - `GET  /api/v1/productions/{id}/events` audit log
    - `POST /api/v1/productions/{id}/resume` resume from last completed
    - `POST /api/v1/productions/{id}/retake` retake one stage
- **Two new MCP tools** added to the v2.2.0 server: `productions_list`
  and `production_get`. The tool surface is now 7 read-mostly entries.
- **Facade module** `services.production_resume.ProductionResume` glues
  the store with the existing `director_pipeline.resume_pipeline` so the
  audit + retry semantics live in one place.
- **Read-model shaper** `services.production_adapter` (port from
  HocusPocus production_run.py) with deterministic stable ids: production
  id is keyed on `pipeline_id`, run id on `(pipeline_id, attempt)` so
  retries create distinct rows.
- **80 new pytest tests** across 4 files (adapter 24, store 22, resume
  13, router 13, MCP tools 8). 0 regressions.
- **Dual-module singleton fix** also applied to `production_resume` so
  launch.py and pytest share the same `ProductionStore` instance.

See [docs/PRODUCTION_RUN.md](docs/PRODUCTION_RUN.md) for the API +
schema + retention policy.

Part of the HocusPocus migration plan; see
[docs/MIGRATION_HOCUSPOCUS.md](docs/MIGRATION_HOCUSPOCUS.md). Next:
Phase C — Wizard in-app agent.

## v2.2.0 — 2026-09-28 (MCP server preview)

- **MCP server.** External agents (Cursor, Cline, Claude Code, custom scripts)
  can now drive Cue Studio through `POST /api/v1/mcp` using the Model Context
  Protocol over streamable-HTTP (JSON-RPC 2.0). Five read-mostly tools exposed:
  `system_capabilities`, `llm_status`, `llm_test_connection`,
  `director_list_pipelines`, `director_get_pipeline`. Disabled by default;
  enable via `CUE_MCP_TOKEN` env var, persistent file at
  `~/.cue_studio/mcp.json`, or follow-up UI toggle. See
  [docs/MCP_SERVER.md](docs/MCP_SERVER.md) for client examples and the full
  error model.
- **54 new pytest tests** covering the token store (17), the JSON-RPC
  dispatcher (24), and the FastAPI router (13). No regressions in other
  test modules.
- **Dual-module singleton fix.** The router imports the shared `McpAccess`
  singleton via `importlib` resolution so `launch.py` (cwd=`app/`) and
  pytest (cwd=repo root) share the same instance.

Part of the HocusPocus migration plan; see
[docs/MIGRATION_HOCUSPOCUS.md](docs/MIGRATION_HOCUSPOCUS.md). Mutations
(start/cancel pipeline, install LoRA, etc.) land in v2.3.0 with capability
gating and an SQLite request journal.

> **Rebrand — 2026-09-15.** Maestro is now **Cue Studio**. The product
> identity, feature set, theme family, and backend pipeline are
> unchanged. The rebrand refreshes the visual identity (warm-cinematic
> monogram with a "take marker" glyph, amber-on-charcoal default
> palette) and updates the public-facing name from "Maestro" to "Cue
> Studio" to better signal the cinematography-first positioning. The
> `maestro` console command and `maestro-*` legacy localStorage keys
> remain as compatibility shims; new installs use `cue-studio` and
> `cue-*`. See [docs/RELEASE_NOTES_V2.1.md](docs/RELEASE_NOTES_V2.1.md)
> for the full rebrand notes.

## Refactor — 2026-09-14 (configurations layout primitives)

- **Shared `.settings-panel` primitives.** Five Configurations panels
  (Performance, Integrations, Storage, Notifications, Style Bibles)
  previously reinvented their own typography, spacing and colors,
  and Storage had a visible CSS bug where the input and Save button
  rendered unstyled. Added a unified primitive set in `index.css`:
  `.settings-panel`, `.settings-panel-header`, `.settings-group`,
  `.settings-group-header`, `.settings-card` (+ `-muted`),
  `.settings-grid` (2-col responsive), `.settings-row`,
  `.settings-row-label/control/actions/hint`, `.settings-text-input`,
  `.settings-feedback` (error/success), `.settings-definitions`
  (definition list), and `.settings-button` (-primary/-ghost).
  Two media queries collapse the 2-col grid under 1100px and the
  row layout under 720px so the drawer stays usable on tablets and
  small windows.
- **Performance reorganized into 7 named groups** with descriptions:
  Appearance, Storage (Storage Manager entry), Enabled Models,
  Linked Model Folders, Hardware & Auto-Tune, Advanced (collapsed
  by default when Auto is on), and Output Codecs. Each group
  carries the shared header pattern with icon + title + 1-line
  hint.
- **Integrations reorganized** with the same shared header pattern
  (Cable icon + title + descriptive paragraph). LLM Configuration,
  Studio Prompt Enhancer, Director Architecture, FlashVSR Upscaling
  and API Keys now sit inside their own `.settings-card`.
- **Notifications** keeps its 1-col flow (the content is intrinsically
  sequential: alerts → sound → push). Cards now share the panel
  chrome, so the Browser / Host / Push sections look like peers.
- **Style Bibles** header now matches the other panels. Action
  buttons (Refresh / New Bible) routed through `.settings-button`.
- **Storage bug fixed.** The `settings-row` / `settings-text-input`
  classes that the Storage panel shipped with now have actual CSS,
  so the input has its bordered card surface and the Save button
  has its accent-blue primary style instead of naked labels.
- Sidebar counter option was deliberately skipped per the user's
  preference for a clean look.
- Tests unchanged: 6 store suites, 2 control phases, 188 pytest.

## Feature — 2026-09-14 (configurable projects folder)

- **Configurable projects folder.** New `GET/PUT /api/v1/settings/projects-root`
  endpoint lets the user pick where Maestro creates new project
  folders. The default is the OS-native user Videos folder
  (`~/Videos` on Linux and macOS, `%USERPROFILE%\Videos` on Windows),
  with `~/Movies` as a macOS-style fallback and `~/MaestroProjects`
  as a last resort when neither Videos folder exists. Empty string
  reverts to the default.
- **Backend migration.** On boot, if `services.projects_root_path`
  is unset and `save_path` still holds the legacy default `outputs`,
  Maestro now writes the resolved OS-default into
  `services.projects_root_path`. Existing users who customized
  `save_path` keep their layout verbatim.
- **Workspace helpers re-routed.** `_projects_root()` resolves the
  effective root with precedence: configured path → `save_path`.
  `_workspace_dir()` consumes it so new workspaces land under the
  configured root while existing workspaces remain accessible via
  their original paths.
- **UI: Configurations > Storage.** New tab with a path input,
  validation (exists + writable), reset-to-default button, and a
  status panel showing the effective path and existence flags.
  Wired into `workspaceSlice` via `loadProjectsRoot` / `setProjectsRoot`
  actions; the setter refreshes the workspace list on save so the
  gallery picks up the new layout.
- **Tests.** 14 new pytest cases cover the helper precedence
  matrix, the validation contract, the persistence path and the
  one-shot migration. 1 new contract suite in `test:store`
  exercises `loadProjectsRoot` / `setProjectsRoot` against a
  stubbed api client. Suite totals: 188 pytest passed (was 174),
  6 `test:store` suites.

## Retomada de estabilização — 2026-09-14 (continuação)

- **Director finishing extraído para slice.** Os 8 campos + 8 setters
  de pós-processamento do Director (image/video spatial upsampling,
  film grain intensity/saturation, H3 self-refiner, audio scale) que
  ainda viviam no root do `useStore.ts` foram movidos para
  `ui/src/stores/directorFinishingSlice.ts`. Composto via
  `createDirectorFinishingSlice(set)` no root, preservando os nomes
  públicos em `AppState`. Quinto suíte de contratos no `test:store`:
  forma da superfície, valores default e independência entre setters.
- **Director HTTP extraction — primeiro corte.** O endpoint
  `GET /api/v1/director/skills` foi extraído para
  `app/services/director/http.py` como um sub-router montado via
  `api.include_router(build_skills_router())` em `launch.py`. Wire
  contract preservado (verificado contra as duas instâncias de backend
  ativas). Coberto por 3 testes novos em
  `tests/test_director_http_extraction.py`. Os outros ~39 endpoints
  Director continuam no `launch.py` por dependerem de estado per-
  request (registry `_jobs`, `_ensure_llm_loaded`, cancellation event
  bus) — extração incremental conforme documentado em §P2 do TODO.
- **Suite Python: 174 passed (171 → 174).** 3 novos testes do contrato
  do sub-router. Build/lint/test:store/test:control todos verdes.

## Retomada de estabilização — 2026-09-14 (working tree)

- **Cancel actions para os três fluxos do Director.** Implementadas as
  ações `cancelDirectorAnalyze`, `cancelDirectorTrackGen` e
  `cancelDirectorImageGen` no store (`useStore.ts`). Cada uma aborta a
  requisição HTTP em curso via `AbortController`, dispara a sequência
  invalidadora para descartar respostas tardias e fecha o estado de UI
  para o passo correto (`upload` para analyze e track-gen, `review` para
  image-gen). `cancelDirectorImageGen` também chama `api.cancelJob` no
  job server-side e marca `directorImageGenProgress.status` como
  `'cancelled'`. `cancelPlan()` (já existente) agora invoca as três ações
  e devolve `{ cancelledV2Plan, cancelledPipeline, cancelledJobs,
  cancelledAnalyze, cancelledTrackGen, cancelledImageGen }` numa única
  chamada — Strategy B do Director-as-Stage fica completo.
- **Novos contratos no `test:store` para o ciclo de cancel.** Quatro
  cenários adicionados: idempotência quando nada está em curso, forma
  do retorno de `cancelPlan`, cancel da análise com `AbortController`
  honrado, cancel da geração de faixa e cancel da geração de imagem
  incluindo a chamada `api.cancelJob`. Total de quatro suítes no
  `test:store`: store, persistência, slices e cancel.
- **Build oficial TypeScript e ESLint restaurados.** O patch parcial em
  `useStore.ts` que adicionava as assinaturas de cancel sem a
  implementação foi completado; `npm run build` e `npm run lint` passam
  sem erro. `DirectorImageGenProgress.status` ganhou o valor literal
  `'cancelled'`.
- **API client com AbortSignal para os três endpoints longos.**
  `analyzeAudio`, `generateMusic` e `uploadAudio` agora aceitam
  `signal?: AbortSignal` opcional e plugam o `AbortController` quando
  presente.

## Retomada de estabilização — 2026-09-13 (working tree)

- Contratos de comportamento para `studioModelSlice` e `studioModeSlice` no
  `test:store` (store composta real + catálogo determinístico): hidratação de
  visibilidade acontece uma vez por boot, upgrade determinístico de defaults
  curados (v1→v11) mescla adições uma vez, toggle/all/bulk/reset persistem via
  localStorage, `selectModel` reseta o estado de LoRA, lifecycle LoRA persiste
  por modo, receitas SCAIL-2 trocam/restauram o modelo de avatar, mappings de
  edição clampam e o roteamento de criação segue as mídias (generate→guided)
  rejeitando modelos omni-only.
- Extraída a camada de persistência do Studio para `ui/src/stores/studioPersistence.ts`
  (localStorage per-modo + espelho de preferências no servidor): `saveModeSettings`,
  `loadModeSettings`, tradução lora_id/filename, strip de campos efêmeros e a fila
  serializada de `persistStickyStudioPreferences`. A store raiz conserva wrappers
  compatíveis; os contratos agora exercitam o módulo isolado no `test:store`.
- Corrigido build oficial TypeScript, incluindo inicialização do DirectorChat,
  contratos de preferências, composição dos slices e um import morto deixado pela
  extração do `studioModelSlice`.
- Coleta pytest e smoke do CI corrigidos; lint e contratos UI adicionados ao CI.
- Launcher preserva processos alheios, interpreta fallback numérico e mantém
  outras configurações de `.env.local`; Vite lê a porta efetiva com `loadEnv`.
- Progresso de análise conectado ao polling e protegido contra respostas antigas.
- Defaults avançados hidratam controles reais; setup ignora cargas/saves atrasados.
- Adicionados contratos do store e teste Chromium para abertura do Director.
- Validação visual completa e refatoração restante continuam no TODO de retomada.


All notable changes to Maestro are documented here. The upstream WanGP
pipeline's own history lives in [app/docs/CHANGELOG.md](app/docs/CHANGELOG.md).

- Criação de projeto aplica imediatamente o setup; edição atualiza o cartão e
  a reabertura do formulário sem reutilizar defaults antigos.
- Aba Dashboard renderizada e revisão de produção pausada acessível no Director.
- Skills locais chegam ao orquestrador por resolução dinâmica de registry.
- Shell Chromium validado em sete abas/cinco larguras e teste de setup adicionado.

## [Unreleased]

### Stabilization round (post-2.0.1 review)

Restores the frontend build, completes the Project Setup defaults pipeline,
preserves plugin-contributed Director skills through the canonicalizer, and
realigns the local launcher / Vite proxy / CI runner with the actual backend
bind.

- **Frontend build restored.** `DirectorStage` now reads a dedicated
  `directorAnalyzeProgress` slice (mirrors the shape of
  `DirectorImageGenProgress`) so the analyze phase can render a precise
  "Step N / M" sub-bar instead of an indeterminate spinner.
- **Project Setup defaults fully wired.** `applyWorkspaceSetup` now applies
  `music_source`, `music_model`, the per-mode LoRA bundle (image + video,
  via the existing `directorSetLora` action), and the free-form
  `advanced` blob (film grain, spatial upsampling, etc.) onto the
  Director runtime. Previously only aspect/resolution/seamless/auto and
  the image/video model pickers were applied, leaving audio source,
  music model, default LoRAs, and advanced knobs effectively dead
  config.
- **Plugin Director skills keep their identity.** `canonicalDirectorSkill`
  now passes plugin-contributed skill ids through unchanged instead of
  collapsing any unknown id into `music_video`. The `DirectorSkill`
  union was widened to `(string & {})` so locally installed skills
  (e.g. `demo_local_skill`) type-check cleanly without losing the
  built-in narrowing for the in-stage chooser.
- **Clean-repo guard restored.** The CI step that referenced
  `scripts/verify_clean_repo.py` previously failed at collection
  because the script did not exist. Added a stdlib-only guard that
  flags model weight / dataset / oversize leaks and embedded
  credentials (HuggingFace, OpenAI, Anthropic, GitHub, CivitAI, PEM
  private keys) on every tracked file. Audits 2053 tracked files in
  well under a second.
- **JSON-grammar regression coverage added.** CI also referenced a
  missing `tests/test_call_llm_json_grammar.py`. Added 23 tests
  covering `repair_text`, `repair_payload`, and the
  `BasePlanner._parse_json_response` chain (markdown fences,
  thinking-tag stripping, mojibake recovery, embedded-in-prose
  extraction, the `shots`-key wrapper shape, and the documented
  "unclosed thinking tag ⇒ None" contract).
- **Pytest opt-in / collection discipline.** `pyproject.toml` now
  configures `addopts = -m 'not browser and not smoke'` and registers
  the corresponding markers. `test_application_shell.py` (Playwright)
  is auto-skipped at collection when `playwright` is not installed
  (`collect_ignore` in the root `conftest.py`), so `pytest tests/`
  works on a minimal install. `test_smoke_imports.py` opts in with
  `pytest -m smoke`. Default gauntlet: 157 passed, 2 skipped, 1
  deselected.
- **Port resolution end-to-end.** `vite.config.ts` reads
  `MAESTRO_BACKEND_PORT` (falling back to `VITE_BACKEND_PORT` and
  `7860`). `start.sh` writes `ui/.env.local` before the
  Vite build, and detects launch.py's "Port N was busy — using M"
  auto-fallback in the log so a future rebuild tracks the real
  bind (instead of silently proxying to the preferred-but-busy
  port).
- **ESLint clean.** The TypeScript store + UI components carried
  one `prefer-const`, one `react-hooks/set-state-in-effect`, two
  `exhaustive-deps` warnings, and one unused-imports lint into the
  stabilization round. All resolved (state-mirror pattern gets an
  inline justification + eslint-disable block; the props-bag
  fingerprint uses `useMemo`; chat handlers move into `useCallback`).
- **First modularization pass.** Workspace setup persistence now lives in
  `app/services/workspace_setup.py`, while `launch.py` keeps compatibility
  wrappers at the HTTP boundary. The Zustand root composes a real
  `workspaceSlice`; Director, Workspace and Studio read-only namespaces are
  available through selector facades, and the Editor remains correctly
  isolated in its existing `useEditorStore`. This reduces the first two
  monoliths without changing public state/action names.
- **Studio preference boundary.** Pure normalization and API-payload
  construction moved to `ui/src/stores/studioPreferences.ts`; persistence
  side effects remain in the root store while model/LoRA invariants are
  extracted in later slices.
- **Model catalog boundary.** API model normalization and composition with
  virtual SFX models moved to `ui/src/stores/modelCatalog.ts`; `loadModels`
  retains remote hydration and migration side effects while preserving all
  Director capability metadata through the pure catalog helper.
- **LoRA state boundary.** Phase counting, activation toggles, multiplier
  serialization and per-phase weight updates moved to `ui/src/stores/loraState.ts`;
  persistence, H3 turbo rules and download effects remain in the root store.
- **Studio workflow slice.** Video/Image workflow routing moved to the real
  `studioWorkflowSlice.ts` StateCreator with injected persistence; mode
  snapshot restoration remains in the root store until its dependencies are
  extracted as a separate contract.

### Application interface overhaul

- Added centered Projects, Director, Editor, Medias and Configurations tabs
  in a shared responsive header; Projects is the initial page.
- Added project cards and workspace management, full-page configurations,
  and Planning / Studio navigation inside Director.
- Moved workspace selection, media counts and hardware telemetry to a single
  full-width status footer. Queue access stays in the global header.
- Preserved Director review/progress, workflow shortcuts and Editor history
  across sections; pending Editor changes save when leaving the section.


- Removed Tailscale integration, remote-access endpoints, setup UI and QR-code dependency. Notifications remain available.

### Earlier Director-as-Stage rollout (superseded navigation)

The three-mode toggle (`Director | Studio | Editor`) has been collapsed
into two (`Workspace | Editor`). Director now lives inside the Workspace
as an in-place Stage, gated by the `workspaceUnifiedDirector` feature
flag. The flag defaults to on and `workspaceStage` defaults to `director`,
so a fresh session opens the skill chooser. The "Studio" button closes the
Stage; "Director" reopens it. An explicit `0` in
`maestro.workspaceUnifiedDirector` in localStorage opts out.

- The gallery and Maestro headers now both use `h-14` and `px-4`.
- Explicit `SERVER_NAME` takes precedence over the legacy
  `PINOKIO_SHARE_LOCAL` variable, including when using `start.sh`.
- Standalone installation and update instructions replace
  references to removed launcher actions.

- New `useStore.cancelPlan()` unifies the four parallel cancel surfaces
  (`stopPipeline`, `cancelDirectorV2Plan`, `cancelJob`, repair-cancel)
  into a single entry point. Server-side behaviour is unchanged — the
  Python primitives (`v2_plan_cancel.request_cancel`, `request_cancel`,
  `_abort_pipeline_jobs`) all flow through their original registries.
- New `useStore.openDirectorStage()` / `closeDirectorStage()` /
  `setWorkspaceUnifiedDirector(enabled)` actions. The flag persists in
  `localStorage` so a refresh keeps the choice.
- New `<DirectorStage>` component at
  `ui/src/components/Stages/DirectorStage.tsx` renders the existing
  `<DirectorChat/>` inside a Studio-styled shell. Header shows
  "Director — Planning" + "● Live" indicator when a pipeline is running,
  with a "Continue in Studio" button that calls `directorApplyToClips`
  + closes the Stage (replaces the legacy `sidebarMode: 'director'`
  redirect that lost the Studio queue context).
- New `ui/src/stores/directorSelectors.ts` exposes the 35 Director
  slices under a `workspace.director.*` namespace (`useDirectorSlice`,
  `readDirectorNamespace`). Migration shim only — the underlying
  top-level state is unchanged, so existing call sites keep working.
- `AppMode = 'workspace' | 'editor'` (was `'director' | 'studio' |
  'editor'`). The legacy values are still accepted by `setSidebarMode`
  and translated to the new mode + `workspaceStage` combination; the
  storage type accepts them as a compat shim too so persisted UI state
  with the old values loads without crashing.
- `cancelDirectorV2Plan` exposed on `AppState` so the DirectorStage
  X-button can call it directly without going through the legacy
  sidebar toggle.

Historical tests (removed in `2f96b76`; not present in this checkout):

- `tests/test_workspace_unified_stage.py` (new) — 7 cases locking in
  the rollout invariants (no new Python routes, no parallel pipeline,
  `_abort_pipeline_jobs` scoped to one pipeline).
- `tests/test_workspace_unified_cancel_plan.py` (new) — 9 cases
  covering `cancelPlan`'s v2-plan and pipeline branches, double-cancel
  safety, and thread-safe `request_cancel`.

Historical validation before removal of the Python test suite:

- `tsc --noEmit`: 0 errors.
- `vite build`: ✓ 1845 modules · 6.05s · 1.4 MB JS · 374 KB gz.
- `pytest tests/test_director_v2_plan_cancel.py
  tests/test_director_prompt_integrity.py tests/test_director_cancellation.py
  tests/test_director_pipeline_status.py tests/test_director_projects_queue.py
  tests/test_workspace_unified_stage.py
  tests/test_workspace_unified_cancel_plan.py tests/test_llm_provider_api_key.py
  tests/test_classic_ui_status.py`: **129/129 pass in 2.34s**.

Current control checks: `cd ui && npm run test:control`.

## [2.0.1] - 2026-09-04

Startup and duration planning: fixed the post-v2.0 black-screen regression
reported in GitHub issue #97. LTX Auto duration could synchronously feed its
recommended duration back into native window sizing until React reached its
maximum update depth. Single-window Auto plans now remain stable, while a real
long-form request moves directly to the model's safe long-window ceiling.
Frames and References still retain their efficient multi-window behavior.

Video Extend: duration, window-count, prompt-count, and runtime routing now use
one continuation-aware calculation. The source-tail overlap is treated as
context instead of new footage, so selecting one window produces one extension
rather than a full pass plus a tiny accidental second pass. The UI reports the
fresh footage contributed by the first pass and the stride of later passes.
The gallery's **Extend this video** action now opens the named Studio Extend
workflow and reliably populates its source-video tile instead of uploading the
clip behind a still-visible Frames panel.

H3 prompt integrity: AI Faithful extension no longer mistakes instructional
text containing a bare opening dialogue marker for one enormous spoken line.
Nested/malformed dialogue tags are bounded safely, Context-IR field names are
never inferred as speakers, and the actual user-authored source prompt—not a
previous enhanced Context-IR document—is used if Auto duration later expands a
single prompt into multiple windows.

Load Settings is now a complete workflow round trip rather than a prompt-only
shortcut. Studio restores Frames, References, Extend, Blend, Retake, Prompt
Edit, Inpaint, Outpaint, Repaint, Recast, image workflows, Music, Speech, Sound
Effects, Revoice, Mixer, Upscale, Film Grain, and their source assets and
controls. Director revisions reopen in Director and Editor exports reopen the
saved timeline project. Restoring one output also clears incompatible state
from the previously open recipe instead of silently carrying it forward.

Output metadata now retains the filenames and settings needed for those
round trips, including multi-file references, voice slots, masks, anchors,
blend controls, outpaint geometry, and post-processing parameters. Mixer
outputs receive their own restorable sidecars and appear in the gallery as soon
as they finish.

Gallery details now show active generation time for ordinary single-window
clips as well as multi-window sequences, excluding queue wait and model-load
time when that timing basis is available. Original Prompt has its own Copy
button alongside the generated/effective prompt.

Background Web Push now loads Maestro's persisted VAPID PEM as an explicit
signer instead of misreading the PEM text as raw DER. Completion, failure, and
queue alerts use an Apple-compatible public-domain subject and can once again reach
enrolled iPhone, iPad, and desktop devices; existing subscriptions remain
valid.

Release validation was expanded so the complete model/UI test suite runs in a
portable CPU CI environment. CUDA capability probing now also returns a safe
CPU sentinel instead of importing attention support through a nonexistent GPU.

## [2.0.0] - 2026-09-03

Editor: added a third top-level Maestro workspace beside Director and Studio.
The new non-destructive editor supports layered video, audio, and title tracks;
trim, split, duplicate, copy/paste, markers, undo/redo, snapping, track mute and
lock, clip speed/volume/opacity, fades and dissolves, title fonts, and draggable
canvas transforms. Projects save atomically per workspace and preserve export
history. The responsive layout moves its media browser and inspector into a
mobile-friendly panel without changing the desktop timeline. Export supports
project and delivery resolutions, configurable frame rates, H.264/H.265/AV1,
automatic hardware-encoder selection, audio mixing, and Maestro's universal
held/running queue.

Editor integration: media can be browsed across every Maestro workspace,
uploads, and favorites. Complete Director outputs can be expanded into their
individual generated shots on the timeline, with a Music Video's source song
placed on its own audio layer. A selected clip can be sent to the appropriate
Maestro Studio AI workflow and the finished result returns as a selectable take
at the same timeline position. Clip overlap is prevented within one track,
new visual layers stack in compositing order, removable tracks are supported,
and the preview uses source-sized transform bounds, alignment guides, and a
lightweight mobile playback path. Director productions now use their actual
first generated frame in the Editor media browser, 21:9 is available as an
Editor canvas, and iOS playback starts its media elements directly from the
user gesture so preview no longer degrades into low-frame-rate playback.

Studio navigation: replaced the crowded legacy mode bars with a compact
hierarchical workflow selector. Video now groups Create/Frames/Extend/Blend,
Retake/Edit Anything/Outpaint/Repaint/Recast, Upscale, and Finish without using
the reserved top-level Editor name. Image adds explicit New, Edit, Upscale, and
Outpaint workflows with model-aware inputs. Audio owns Music, Speech, Sound
Effects, and Revoice. Film Grain is available as a reusable Finish workflow for
any saved video, including Editor clips. The Director / Studio / Editor header,
version label, app icon, and responsive behavior are now shared consistently.

Long-form planning: Studio and Director now share one-window, Duration,
Windows, and Auto planning rather than requiring a separate multi-window
toggle. Duration presets cover 30 seconds through 60 minutes, exact timecodes
remain editable, and window-count controls expose the frequently used 1/2/3/4
pass cases directly. Presets are translated through the active model's real
window, overlap, and discard geometry, so the UI reports both the actual
runtime and pass count. Auto follows timed source media or explicit requested
lengths and otherwise estimates a bounded story duration from visible beats
and exact dialogue. Faithful and Creative AI planning let users either preserve
their authored event ledger or ask the LLM to expand a concept with new action
and dialogue. Long-form controls also cover compatible audio generation, while
individual music-model limits remain enforced.

Studio state now survives refreshes and restarts for the selected media mode,
workflow, model, prompt-planning mode, H3 optimizations, and Characters/H3
optimization disclosure panels. Video is explicitly separated into Frames for
text, first/last, keyframe, control-video, and soundtrack-driven workflows, and
References for H3 Omni identity/performance conditioning. Image Generate,
Transform, and Finish similarly narrow their model choices from the media the
user supplies.

MiniMax H3: added the native 768p tier, 21:9 canvases, and the Regenerate 2K
workflow. FL2VA and Ref2VA expose their corresponding Alibaba PAI eight-step
acceleration presets, including native PDD parallel-head loading and sampling.
Two optional experimental H3 Fused 4-Step entries bring Frames and References
workflows to one shared, revision-pinned 21 GB INT8 ConvRot checkpoint with its
Turbo, Mystic, and Ref2VA delta already baked in. The published four-evaluation
recipe is the default, Advanced can test 4-8 total steps, and the integrated SLA
sparse-attention path falls back safely to dense SDPA when its CUDA/Triton
kernel is unavailable. These entries appear in the model lists but never
replace a user's active model automatically.
Reference conditioning no longer promotes an Omni identity reference into an
implicit first frame. A new character library stores named image + voice pairs
or video references, recalls them into Studio and Director Omni jobs, and
automatically prepares reference videos within H3's per-clip and combined
duration limits. Named Omni characters now receive immutable Subject/Speaker
IDs with their own visual and voice media. Enhancement rejects placeholder,
duplicate, or phantom subjects and repairs dialogue back onto its explicitly
named speaker, preventing two-character voices and lines from being reversed.
The same binding now runs at generation time for manual prompts as well as
enhanced prompts: natural cues such as `Yoda says, "..."` are resolved against
the saved-character manifest, incorrect structured `(S#)` tags are repaired,
and ambiguous or phantom speakers stop with an actionable error instead of
silently swapping identities or voices. Manually authored Context-IR can also
place a `<d>...</d>` line after an adjacent, unambiguous named performance cue;
the runtime follows that short discourse chain without reverting to quote-order
guessing. Optional per-character background removal reduces identity-image
scene leakage without forcing the processed look on every reference. Improved
memory and reference preparation avoids needless high-resolution decoding
while retaining full-quality identity conditioning.

Long H3 Director casts now treat sequence-local `char_N` values as local slots
rather than project-global identities. The final compiler rebinds those slots
from each shot's actual visual identity, corrects evident screenplay-heading
typos before dialogue lock, and repairs the same defect in resumable legacy
plans. Synthetic dialogue-only duplicates are merged into the explicitly
attributed visible actor. Ref2VA identity-image contracts also require exactly
one physical instance unless the user requests clones, reject literal source-
image cutaways/backgrounds/reflections, and let the target shot control
wardrobe and lighting.

H3 planning and Director: long-form plans now use a causal story architecture,
character voice bibles, dialogue table reads, exact locked dialogue manifests,
conversation-aware shot packing, concrete opening/closing state, and official
MiniMax Context-IR conventions. Prompt enhancement uses structure-aware token
estimates instead of a false 512-token rejection, preserves visible quoted text
without treating it as speech, and compacts only prose that can be shortened
without losing dialogue or timing. Faithful Studio planning keeps the user's
event and dialogue schedule application-owned while the LLM supplies a bounded
cinematic treatment, preventing previous enhanced prompts, duplicate entrances,
or an uncertain model-authored schedule from replacing the source story.
Director and Studio report per-clip,
multi-window, and project ETAs with observed cache acceleration folded into
later estimates. A private local SQLite timing history learns from completed
runs with the same hardware, model, resolution, steps, LoRAs, and optimization
profile, improving future estimates without storing prompts or media paths.

Local LLMs: added Qwen3.8 27B Uncensored Q4_K_M with its vision projector,
model-aware reasoning tiers, quantized KV planning for 24 GB systems, and
separate thinking policies for creative work versus grammar-constrained
structured output. Prompt enhancement can use bounded deep thinking and records
reasoning/answer telemetry, while JSON and deterministic repair passes disable
thinking. The llama.cpp compatibility floor was raised for Qwen3.8's corrected
DeltaNet CUDA path without regressing v1.9.1's semantic-release to binary-
nightly resolution and cached-runtime reuse.

Notifications and remote access: added in-app completion alerts, optional
browser and host chimes, event preferences, an installable PWA, and encrypted
closed-app Web Push.

Gallery workflow: the active card now follows the media being viewed or played,
and starting playback activates and unmutes that item. Expandable generation
details show model, resolution, seed, LoRAs, H3 optimization chips, effective
prompts, total scene duration, window count, per-window render times, and total
generation time. Search indexes these generation parameters, making queries
such as `Omni`, `Turbo`, `PDD`, or a LoRA name useful filters rather than merely
filename searches.

Launcher and polish: adopted the new orange Maestro icon, simplified Start and
LoRA-folder actions, removed the normal Classic UI entry points, and kept the
the launcher launcher schema version independent from Maestro's application version.
The release also includes H3 continuation diagnostics, reference manifest and
Turbo update coverage, expanded Editor,
Studio image, film-grain, character-library, and PDD regression tests. Final
hardening cleared the frontend lint backlog, fixed a hidden invalid image-hook
call and incomplete Director v2 clip metadata, and repaired a shipped LongCat
block-sparse attention indentation error found by the first-party compile pass.

## [1.9.1] - 2026-08-25

Local LLM hotfix: fixed fresh Windows installations failing prompt enhancement
when llama.cpp's latest semantic release contains a `nightly-tag.txt` pointer
instead of platform binaries. Maestro now follows that pointer to the referenced
binary nightly, verifies the required llama-server and CUDA runtime archives,
and falls back to a known-good binary build if current-release resolution is
unavailable. Existing cached llama-server installations remain untouched.

## [1.9.0] - 2026-08-19

Universal queue and Director recovery: Studio and Director now share a compact
top-bar queue with a live count, ordering, removal, pause, and start controls.
Studio's split Generate control can freeze a complete job in a held state
without immediately starting the GPU. Director saves a complete project
revision before rendering, restores it through Load Settings, and can place it
in a persistent asset-owning queue that survives restarts and executes projects
sequentially. Held, queued, running, cancelled, and resumed work use one
lifecycle contract, and queued work no longer creates blank gallery cards.

Director and MiniMax-Music3 reliability: soundtrack creation now reports live
progress inside Director. Music3 uses an optimized Qwen semantic path, reusable
non-growing KV caches, accelerated RVQ depth decoding, and capability-aware GPU
fallbacks. Its song writer follows the checkpoint's canonical bare section-tag
format and adapts lyric density and arrangement to the requested duration.
Director recursively repairs legacy mojibake while preserving valid Unicode;
MiniMax H3 enhancement retains requested spoken languages and grounds prompts
in attached frames. Duplicate nested H3 dialogue fields are normalized before
canonical validation instead of rejecting an otherwise valid project.

Checkpoint, LLM, and GPU compatibility: CivitAI checkpoint downloads are now
restricted to explicit supported base-model/architecture mappings and their
safetensors tensor layouts are verified before a model definition is
published. Existing incompatible registrations are quarantined without
deleting weights. Remote OpenAI-compatible LLMs have a separate credential,
receive standards-compliant model-aware payloads, preserve multimodal content,
and surface the endpoint's rejection detail. Cached llama.cpp runtimes remain
installed even when a binary reports build zero, preventing repeated llama and
CUDA archive downloads. The local server's output pipe is continuously drained
and its non-fatal Gemma 4 compatibility warning is not reported as a crash.
SCAIL-2 now uses Maestro's shared attention dispatcher, validates kernel
support at runtime, and falls back safely when a FlashAttention wheel does not
cover the active GPU.

Studio and interface polish: LoRA selection moved near the top of Advanced and
the CivitAI update tracker now follows the installed variant rather than the
first item in a release. The prompt editor grows with its content and supports
browser spellcheck. The gallery toolbar compacts and scrolls cleanly on narrow
screens. The footer uses an icon-only Advanced control plus separate Generate
and Queue actions. Fresh defaults exclude unreachable and mature-only models,
and disconnected file streams stop immediately instead of flooding the console
with repeated socket-send exceptions.

## [1.8.7.1] - 2026-08-17

MiniMax-Music3 GPU compatibility: Windows runtimes now probe whether an
importable FlashAttention wheel actually includes a kernel for the active GPU
before selecting it. Unsupported architectures automatically use SDPA instead,
and Update removes the known incompatible architecture-specific package from
affected legacy runtimes without disabling acceleration on supported cards.

## [1.8.7] - 2026-08-16

MiniMax H3 soundtrack workflows: Studio Omni now treats Music / Performance
timeline audio as an exact target soundtrack instead of a generative reference,
preserving its waveform while advancing the correct segment through every
sequence window. Selecting that intent adopts the source duration and enables
multi-window generation when needed without changing Voice or Style references.
Prompt-reference numbering is repaired after the target soundtrack is routed
out of the Omni manifest, and runtime logs show the exact audio window in use.

H3 continuation and model sharing: Studio Video Extend now preserves the
original clip, uses its audiovisual tail as native continuation context, and
generates the requested amount of new material instead of starting an unrelated
shot. All four Pruned and Full First / Last and Omni variants now select WanGP's
INT8 ConvRot or BF16 checkpoints consistently. Linked checkpoint aliases and
Qwen encoder layouts participate in readiness, download, storage, and deletion
accounting, while startup diagnostics report each component's source and the
transformer's actual quantization format.

Music-video synchronization: vocal-performance LTX-2.5 Director plans are
divided into native independent shots before prompt generation, and every
window receives its exact soundtrack segment and lip-sync contract. When Audio
Analysis provides a separated vocal stem, Maestro uses it only to condition
mouth motion while retaining the untouched song in the published video; the
same behavior applies to Dashboard regeneration. LTX-2.3 also restores its
audio-driven mode when a soundtrack survives a model switch or saved-settings
load, preventing it from silently generating unrelated audio.

## [1.8.6] - 2026-08-15

Director music-video reliability: MiniMax H3 Omni batches now use a
no-progress timeout instead of a fixed total-runtime limit, allowing long
soundtracks and large shot counts to continue as long as generation is still
advancing. LTX-2.5 music-video prompts now explicitly bind visible vocal
performance to the exact supplied soundtrack segment, including normal,
Seamless, and Dashboard-regenerated clips, improving lyric and mouth timing
without changing the proven LTX-2.3 path.

## [1.8.5.1] - 2026-08-15

Linux performance runtime: fixed the H3 high-performance upgrade repeatedly
restarting on Linux Mint and Ubuntu when SageAttention was compiled with a
CUDA 12.x host toolkit against Maestro's PyTorch CUDA 13 runtime. Linux now
installs pinned, prebuilt CUDA 13 SageAttention and FlashAttention wheels
without invoking the host CUDA compiler. These optional accelerators can fall
back to Sol/SDPA without blocking installation, while Maestro verifies the
required Python, PyTorch, CUDA, Triton, GPU-access, and compute-capability
contract before publishing the runtime-complete marker.

## [1.8.5] - 2026-08-14

MiniMax-Music3: added native local long-form stereo music generation from a
structured caption and section-tagged lyrics, with selectable 5-second to
5-minute runtimes and a two-minute default. The model uses staged single-GPU
offloading, pinned component downloads, complete-asset validation, and a
model-aware Studio editor. Its AI song writer now treats the selected duration
as a hard creative constraint, scaling lyric density, song structure,
arrangement, transitions, and instrumental space accordingly. Director Music
Video projects can generate their soundtrack with MiniMax-Music3 or ACE-Step.

Director flexibility: the image-model selector now includes an explicit
`None — no generated images` choice for every compatible video model. Auto
projects skip image planning and generation when it is selected, while Manual
projects can attach an optional image to any individual scene. A user-uploaded
main image remains the first-frame anchor for Seamless generation even without
an image generator, and H3 Omni continues to receive the supplied character,
location, image, and voice references for its clips. Director's aspect ratio,
resolution, workflow, and video/image model controls now appear before media
inputs and remain visible after audio analysis. The music and image upload
areas retain a consistent full-size presentation throughout setup instead of
collapsing after soundtrack analysis. Setup controls lock when prompt planning
begins; a pre-planning video-model change rebuilds clip timing while preserving
uploaded media and analysis. MiniMax H3 First / Last can now run as one native Seamless
Director timeline with motion and synchronized-audio overlap, exact H3 window
geometry, and one local prompt assigned to each actual generation pass.
MiniMax H3 Omni music videos now use the exact source-song timeline as target
audio conditioning for each native shot and preserve the pristine continuous
track in the joined result. Director status also replaces draft screenplay
durations with the model-adapted H3 clip schedule, preventing stale 20-second
estimates from appearing after the plan has been split below H3's native cap.
The persistent Director Advanced drawer now exposes Director-owned H3 Turbo,
Sol Engine, and First Block Cache controls, including managed Turbo checkpoint
selection and cache threshold/warmup tuning; it no longer displays unrelated
Studio-owned controls while Director mode is active. Director also hides the
inapplicable image/audio strength controls for MiniMax H3 and LTX-2.5 and
normalizes both conditioning strengths to their supported value of 1.0.

LTX long-form generation: increasing total duration once again expands the
native window toward the model ceiling before adding additional passes, unless
the user deliberately locks a shorter window. AI-planned LTX sequences now
treat every pass as an isolated generation request: Maestro repeats persistent
camera, speed, style, identity, location, lighting, audio, and continuity rules
while keeping each window's action local. Deterministic reinforcement protects
seamless one-take and open-ended motion requests from resets, invented cuts,
premature slowdown, or an unwanted ending.

Generation reliability: corrected LTX-2.5 continuation audio when a generated
tail is sample-major rather than channel-major, fixing failures after the first
window and malformed carried audio. Shared attention now normalizes an
otherwise-invalid BF16 mask / FP32 query combination, fixing LTX-2.5 jobs that
combine multiple reference images with reference audio. Component-folder
models verify every required asset before reporting that installation is
complete. MiniMax H3 Music Video planning now treats source-song vocals as
mapped driving audio instead of copying transcriptions into scripted dialogue;
pathological repeated refrains are bounded before LLM planning, and a truncated
generated dialogue tag can no longer prevent video jobs from being queued.
Regression coverage now spans the new music, Director, H3, LTX, and mixed-dtype
reference paths.

## [1.8.1] - 2026-08-13

MiniMax H3 model sharing: linked WanGP installations can now supply their
pruned FL2VA and Ref2VA rank-8 INT8 ConvRot transformers as load-compatible
alternatives to Maestro's scaled-FP8 exports. Maestro also resolves the shared
Qwen3-VL encoder variants from WanGP's folder layout, prefers an exact Maestro
asset when both exist, detects the checkpoint's QKV layout before loading, and
prints the source of every H3 component. Differently published VAE artifacts
remain separate rather than being treated as unsafe duplicates.

Account-free installation: Install no longer starts the launcher's Hugging Face
device-login flow. Maestro's default managed models download anonymously from
public sources. A clearly labeled optional menu action remains available for
custom gated assets or higher download limits, and missing LTX-2.5 components
now report the relevant public-download checks instead of incorrectly telling
users that an account is required.

## [1.8.0] - 2026-08-13

LTX-2.5: added native local support for the official Distilled workflow with
synchronized audio and WanGP/MMGP memory management. The recommended model
runs the official eight-step base pass, learned latent upscaling, and
three-step full-resolution refinement, with persistent model reuse for faster
follow-up jobs. Optional Dev and NVFP4 variants are available through Settings
without crowding the default model list, and Advanced offers the fast video
decoder or optional NAD diffusion decoder.

Complete LTX workflows: LTX-2.5 supports text and image generation, first and
last frames, timed frame injection, soundtrack and control-video audio
conditioning, sliding-window continuation, synchronized native audio, and
compatible LTX-2/2.3 LoRAs from the existing shared LoRA library. The model is
available to compatible Music Video, Short Film, and seamless Director paths.
INT8 ConvRot LoRA application now preserves the native linear forwards instead
of producing noise, and loaded LTX-2.5 profiles remain resident between jobs.

LTX long-form generation: every LTX video family now shares an explicit
Multi-window Sequence workflow with single-pass, AI-planned, and exact manual
prompt modes. Maestro computes the real overlap/discard geometry, validates one
manual prompt per window before loading a model, expands an overall idea into
chronological window-local prompts, and displays the reviewed prompts in the
main editor. Full temporal prefix frames and matching audio history now carry
across LTX-2.5 windows without the distorted seam or motion stall seen in the
initial implementation.

Audio and saved-settings reliability: corrected generated-audio sample-rate
handling that could make H3 and LTX sound slowed down, repaired standalone
soundtrack routing for loaded sidecars, and made audio strength use the actual
backend parameter. Load Settings now restores LTX window mode and geometry,
LTX-2.5 decoder choice, H3 Turbo preset, Sol Engine, First Block Cache, text
encoder, and their associated tuning values instead of leaking the prior
clip's state.

Runtime and interface polish: compatible RTX 40- and 50-series systems now
receive the tested Python 3.11 / PyTorch 2.10 / CUDA 13 Sol-capable runtime
through the normal Install, Update, and Start actions. The Studio sidecar is
ordered as Duration, inputs or Omni references, H3 Optimizations, then
Multi-window Sequence. Install, update, reset, recovery, and startup checks
cover the new runtime and LTX-2.5 assets while retaining safe compatibility
fallbacks.

## [1.7.5] - 2026-08-11

MiniMax H3 performance controls: added an optional experimental Sol Engine
sparse-attention path for supported RTX 40- and 50-series GPUs. Studio now
groups Turbo, Sol Engine, and First Block Cache in one collapsible H3
Optimizations panel and allows the three accelerators to be used independently
or together. Unsupported Sol calls fail safely to the normal attention path,
the startup audit reports runtime readiness, and the first compilation is
cached for later generations.

Director optimization parity: H3 Director projects now expose the same Turbo
preset, Sol Engine, and First Block Cache controls as Studio. The selected
recipe and cache tuning are persisted with the project and applied consistently
to initial shots, Dashboard regeneration, repair, and resume. Projects saved by
older Maestro versions remain compatible and default the new options off.

Managed H3 Turbo presets: updated the default to the upstream v4-600 EMA LoRA
at six steps and strength 1.0, while retaining the earlier v1-500 preset as a
rollback choice. Managed assets are revision-pinned, size- and SHA-256-verified,
published atomically, and recorded with local receipts. A scheduled GitHub
workflow detects upstream repository changes and opens a review issue rather
than silently replacing a validated adapter.

Runtime and update reliability: the tested Python 3.11 / PyTorch 2.10 / CUDA
13 runtime is now the standard Install, Update, and Start path on compatible
RTX 40- and 50-series systems. Existing RTX 40 installs migrate automatically
to `env-sol` while retaining `env` as an emergency compatibility fallback; the
separate Sol Start and installer choices are no longer required. Interrupted
runtime and FlashAttention installs remain resumable, NVIDIA drivers older
than 580 are handled safely, and RTX 20/30 systems continue to use the existing
SageAttention path. Bundled Sol sources include pinned upstream provenance and
Apache-2.0 notices.

## [1.7.2] - 2026-08-11

H3 compatibility fixes: repaired legacy Director and uploaded-media frame
counts onto H3's native frame lattice without timeline drift. Fixed manual
First / Last multi-window prompts being repeated wholesale in every window,
and corrected mixed FP16/FP32 visual conditioning for H3 GGUF text encoders.

## [1.7.1] - 2026-08-10

MiniMax H3 memory stability: fixed a workload inversion where a full-duration
540p generation could retain too many transformer weights, use oversized
projection chunks, spill into Windows shared GPU memory, and eventually run
out of VRAM even though the corresponding 720p job completed normally. H3 now
blends its measured runtime-workspace requirement smoothly into the residency
budget as clip load approaches a full native window and uses allocation-safe
chunks for long sequences. The corrected policy was validated with Full and
Pruned checkpoints in First / Last and Omni workflows.

## [1.7.0] - 2026-08-10

MiniMax H3 native continuation: First / Last and Omni can now build long
multi-window sequences while carrying a configurable span of recent video
motion and matching stereo audio into the next window. Shared Studio controls
support total duration, one editable prompt per window, optional AI planning,
and independent hard-cut sequences. The sequence planner now uses a persistent
story ledger to assign actions, dialogue, camera coverage, sound, and concrete
handoffs once across the timeline instead of repeating or prematurely
completing them. Exact-duration assembly and saved runtime prompts keep the
result reproducible.

H3 source-media workflows: added multiple timed frame injection for FL2VA,
soundtrack- and control-audio-driven video, video-to-audio generation that
preserves the source pictures, and video-to-video editing over the whole frame,
inside a white mask, or outside a white mask with denoise and masking controls.
Ref2VA music and performance references now advance through the source timeline
across sequence clips instead of replaying the first segment, while reusable
voice references retain their intended behavior.

H3 memory and hardware support: window recommendations now account for the
checkpoint family, output resolution, and detected VRAM, expose the native
14.4-second ceiling, and allow durable per-combination overrides. Transformer
residency, activation workspace, streaming VAE decoding, system-RAM ceilings,
and pageable LoRA fallback were refined for Full and Pruned checkpoints. RTX 50
/ Blackwell systems now use a dedicated Python 3.11, PyTorch 2.10, CUDA 13
runtime with compatible acceleration kernels, automatic Update migration,
startup compatibility diagnostics, and a launcher repair action; earlier RTX
families retain the established runtime.

Interface and reliability: invalid H3 media, prompt counts, durations, and
sequence combinations fail before expensive model loading. Omni's mixed-media
picker no longer prevents valid audio selection on iOS, and file extensions are
used when mobile document providers report ambiguous MIME types. Output cards
now report active generation time in minutes and seconds without including
queue or model-loading time. Regression coverage was expanded across native
continuation, reference packing, audio offsets, frame injection, video editing,
memory policy, RTX 50 setup, and the shared multi-window interface.

## [1.6.5] - 2026-08-08

MiniMax H3 performance and memory: rebalanced transformer residency and
activation workspace, added bounded QKV/MLP processing, and made Studio and
Director choose native H3 window lengths from the selected resolution, model,
and detected GPU memory. The main resolution menu now uses an aligned
1280x704 consumer 720p tier, exposes 1080p as an experimental option with
shorter hardware-aware windows, and keeps the former 768p tier available for
saved settings and API compatibility without presenting it as the default.
Users can lock a manual window override, and an optional experimental First
Block Cache offers selectable speed/quality thresholds.

H3 Turbo and LoRAs: Turbo now runs on both Pruned 20B and Full 33B checkpoints
through automatic AdaLN adapter conversion. The managed preset uses six steps
and a default strength of 0.50 while remaining editable in Advanced and
Director settings. Full-model jobs that are unnecessarily expensive receive a
Pruned recommendation instead of a hard failure. The CivitAI browser now has
an H3 filter, and both CivitAI downloads and pasted Hugging Face H3 LoRA URLs
route to the shared MiniMax H3 LoRA folder. Required conversion support assets
are revision-pinned, verified, and atomically published before generation.

H3 long-form prompting: Studio can turn one long-video idea into a structured,
window-local storyboard. Each continuation receives its own complete
Context-IR prompt with stable subject and setting continuity but distinct
actions, dialogue, camera coverage, ambience, effects, and music. This keeps a
multi-window story from finishing and repeating in its first pass. Exact
generated prompts are saved with the job, remain editable before submission,
show the currently generating window, and expand to their full content without
nested scrollbars.

Director H3 execution: Director now uses the same model-specific resolution,
frame-grid, VRAM, and Turbo rules as Studio. It divides long scenes into valid
native shots before queueing, rejects unsafe runtime shrinkage, preserves one
native pass for Turbo shots, and supports per-LoRA strength controls. Prompt-
only independent shots receive self-contained world, cast, wardrobe, blocking,
dialogue, sound, and continuity anchors rather than rolling-window commands.

## [1.6.1] - 2026-08-06

MiniMax H3 Turbo: added the pinned Turbo adapter to the Full FL2VA and Ref2VA
LoRA catalogs as a managed first-use download. Full H3 models now expose an
experimental one-click Turbo mode that selects the adapter, sets six inference
steps, and starts at strength 0.70. The adapter remains visible in Advanced so
its strength can be tuned per generation, and the backend preserves that
user-selected value while preventing duplicate Turbo adapters. Turbo remains
hidden and rejected for incompatible Pruned H3 checkpoints.

## [1.6.0] - 2026-08-06

MiniMax H3 in Director: added model-aware bounded-shot workflows for both H3
families. FL2VA now powers story-generated short films with native 5-15 second
shot planning and start/end continuity when a scene is divided into multiple
parts. Ref2VA now supports music videos, uploaded-dialogue films, and
story-generated films using per-shot composition, character, location,
soundtrack, and voice-reference manifests. Dashboard repair and regeneration
rebuild the same inputs, while audio-driven projects condition each shot on its
exact source segment and retain one clean continuous soundtrack for the final
join.

MiniMax H3 Omni Reference: added the separate H3 Base Ref2VA checkpoint and an
ordered Studio reference workflow for images, videos, embedded video audio,
and standalone audio. References receive exact Picture/Video/Audio labels,
can be reordered by drag and drop, and retain optional role notes for Prompt
Enhance. The runtime follows the official reference packing, VAE conditioning,
shared audio/video timing, and target-only denoising path while sharing the
existing H3 conditioner and VAEs. Output-matched reference detail is the
consumer-GPU default, with the official maximum-detail preparation available.

H3 Omni prompting: added a dedicated six-section Prompt Enhance guide that
maps ordered reference labels to subjects, motion, voices, retained details,
dialogue, soundscape, and music without changing the working FL2VA Context-IR
workflow. Standalone audio can be explicitly used as a voice reference,
performance-driving/reused audio, or a sound and music style reference. Raw
prompts now receive automatic media relationships, voice references no longer
copy source speech by default, scene ambience and effects begin at the first
frame, and malformed local-LLM enhancements retry or fall back safely instead
of being truncated into an unusable prompt. Standard H3 and Omni Prompt
Enhance now validate that every user-written line survives verbatim inside an
H3 dialogue block and that vague discussion requests receive actual scripted
dialogue. Raw Omni prompts are compiled into full six-field Context-IR and
identity pictures are prevented from introducing their source background,
framing, pose, or an opening still. Both H3 enhancers now allocate short
dialogue inside duration-aware speech intervals, fill the opening and remainder
with active nonverbal action, and explicitly suppress voices, grunts, breathing,
and speech-like filler outside dialogue tags. Dialogue is no longer duplicated
as ordinary quoted text, and visual terms such as cinematic or epic no longer
cause an unrequested musical score.

MiniMax H3 model and memory options: the existing FL2VA and Ref2VA entries are
now clearly labeled as the recommended Pruned 20B variants, with optional Full
33B entries for both workflows. Advanced settings can select the recommended
NVFP4-AWQ Qwen3-VL encoder or lower-RAM GGUF Q2/Q4, Quanto INT8, and BF16
alternatives. H3 now probes full versus pruned checkpoints at load time,
restores ConvRot layouts where needed, splits fused Q/K/V projections for
streaming, and profiles the Qwen language and vision towers independently.

MiniMax H3 Turbo LoRA: added the optional LarryVRH low-step adapter for Full
33B FL2VA/Ref2VA models with true 4/6/8-evaluation sampling and independent
video/audio schedules. Fixed active LoRAs bypassing the Full model's ConvRot
activation math and corrected fused-QKV adapter splitting, which previously
produced colorful tiled noise even though the same Full model worked without
the adapter. Incompatible Pruned 20B selections are rejected before loading.

H3 Omni video-reference memory: fixed Match Output references being silently
expanded to a 768-pixel short edge even for 480p/544p output. Reference video
area is now bounded to the requested canvas, long packed projections are
chunked, and video-reference jobs reserve dedicated attention workspace and
reload an already-resident profile when it was loaded with too much transformer
weight on the GPU. This substantially reduces first-denoise VRAM peaks while
keeping Maximum Detail available as an explicit high-memory option.

H3 Studio timing and continuation: Ref2VA/Omni is now limited to its native
single-shot maximum of 345 frames (14.375 seconds at 24 FPS), with incompatible
sliding-window controls hidden and rejected by the backend. FL2VA/First & Last
uses the same 345-frame native window but can continue longer Studio timelines
by feeding each completed window's final frame into the next. One-frame overlap
is removed during assembly, the optional end image is reserved for the final
window, and joined video and audio are trimmed to the exact requested duration.
Portrait, landscape, square, and automatic aspect-ratio selections now remain
native throughout the H3 pipeline.

Director planning and dialogue reliability: model selection is now filtered by
the capabilities required by each Director workflow, preventing image-only,
control-only, fixed-length, or native-audio-output models from being routed into
incompatible jobs. H3 story planning can omit unnecessary image generation,
retains project/world, wardrobe, blocking, and location context in every
independent shot, and compiles locked screenplay dialogue into stable speaker
IDs and native H3 dialogue blocks. Duration-aware shot coalescing permits
multi-speaker exchanges and internal camera changes while preserving complete
lines, and deterministic repair paths recover incomplete local-LLM plans without
silently changing, moving, duplicating, or truncating scripted dialogue.

Interface and diagnostics: simplified H3 model names distinguish First & Last
from Omni while explaining recommended Pruned 20B versus optional Full 33B
weights. Native audio-output badges are no longer presented as audio-input
support, Turbo LoRA compatibility is identified before generation, and
successful high-frequency system-stat polling is filtered from the console
without hiding errors or meaningful API activity. Saved Director jobs whose
process disappeared are now reported as interrupted instead of missing.

## [1.5.5] - 2026-08-04

MiniMax H3: added native local H3 Base FL2VA generation for text, first-frame,
and first/last-frame video with synchronized 32 kHz stereo audio. The initial
integration supports approximately 5-15 second output at 24 FPS across native,
portrait, square, and lower-VRAM resolutions, with revision-pinned automatic
provisioning of the compact scaled-FP8 transformer, NVFP4 Qwen3-VL conditioner,
video/audio VAEs, tokenizer, and processor assets. Ref2VA reference-video/audio
conditioning and hosted 2K regeneration remain outside this initial release.

H3 prompting: added a model-specific local Context-IR Prompt Enhance workflow
with the required multimodal-description, soundscape, music, stable speaker-ID,
and dialogue-tag syntax. Vague discussion requests can be converted into short,
duration-aware scripts; supplied dialogue remains verbatim; and unused time is
assigned to silent visible action to reduce invented speech. H3 enhancement now
bypasses the generic cinematic enhancer and remains one native timeline rather
than receiving sliding-window paragraph instructions.

H3 runtime reliability: corrected compact Qwen3-VL prompt conditioning,
row-scaled INT8 embedding loading, NVFP4 scale application, and causal attention.
Fixed mixed-dtype MMGP profiling and start-frame CPU/CUDA mismatches. Added
bounded activation chunking, explicit transformer working-memory reservation,
and dtype locks so the large packed audio/video sequence can stream on consumer
GPUs without exhausting memory before denoising. Expanded model-free and runtime
regressions for prompt conditioning, quantization, keyframes, scheduling, native
audio, activation memory, and Context-IR formatting.

SCAIL-2 Recast: improved continuous multi-character shots by detecting cast
transitions and supplying late-arriving identities through hidden pre-roll
conditioning instead of publishing artificial visible cuts. Recast assembly
now verifies every generation segment and preserves the exact source timeline.

## [1.5.0] - 2026-08-02

SCAIL-2 editing: rebuilt Recast around native replacement conditioning with
automatic reference isolation, face-detail conditioning, optional official
relighting, bystander preservation, and VRAM-aware 480p/512p/704p profiles.
Added stable color-mapped replacement for up to five people and shot-aware
SAM3 tracking so identities are reacquired and correctly routed across camera
cuts, close-ups, wide shots, and group shots. Added Repaint as a first-class,
shot-aware Edit mode that preserves the source timeline and audio while
changing characters, objects, or scene styling.

LTX-2.3 editing: rebuilt Outpaint around the official In/Outpainting IC-LoRA
and mask-preserving source conditioning, including bounded seam blending,
marker-spill cleanup, accurate canvas geometry, and model-correct sampling.
Multi-scene sources are now split at camera cuts, processed independently,
and reassembled at the exact original length with source audio. Retake now
supports distilled and two-stage LTX-2.3 pipelines. This resolves #28 and #37.

Krea 2: added RAW and Turbo Identity Edit v1.2 models with Qwen3-VL vision
conditioning, instruction editing, inpainting/outpainting, background removal,
and multi-reference support. Added current Diffusers/Kohya LoRA and GGUF
compatibility, a dedicated CivitAI/My LoRAs Krea 2 filter, accurate companion-
weight readiness checks, and default visibility for all four Krea 2 models.
This resolves #35 and #43.

Studio and reliability: model visibility now persists server-side across
the launcher ports and restarts; newly installed CivitAI checkpoints appear without
a restart; control-video motion is independent of generated, uploaded, or
source audio; Temporal Depth assets are provisioned and verified on demand;
and Voice Reference is enabled independently of experimental features.
Director no longer duplicates single-clip outputs, SCAIL-2 LoRA phases are
normalized correctly, and installed apps survive early GPU-detection failures.
This resolves #19, #36, and #40.

## [1.4.0] - 2026-07-20

Storage and library management: added the Storage Manager with usage
analytics, safe workspace/pipeline/LoRA deletion, duplicate detection and
reclamation across linked installs, and opt-in linked-copy removal through the
Windows Recycle Bin. LoRA views now show sizes, download/release dates, age
chips, and newest-first sorting; CivitAI browsing is cached to reduce repeated
requests and rate-limit pressure.

Director workflow: reference-free runs now create and persist a shared visual
anchor before generating shot images. The Dashboard gained a server-owned,
cancelable repair workflow that skips valid work, survives browser reloads,
resumes interrupted batches, and rejoins completed clips. Fixed missing
thumbnails and clip mappings, generated start images not reaching video jobs,
repairs stopping after one item, and unsafe rejoin of missing or stale media.

Music-video timing: Dashboard reruns now use the same model FPS, frame lattice,
carried frame schedule, and audio window as the original Director run. Rejoin
also preserves the planned source-audio origin while retaining one continuous
soundtrack, fixing shortened replacement clips, cumulative lip-sync drift, and
leading-silence offsets without reintroducing audible clip-boundary artifacts.

Reliability and safety: job cancellation is terminal and race-safe, pipeline
state writes and output ownership are deterministic, and failed media joins
clean up partial files. Model/LoRA downloads now validate complete payloads and
archives before atomic publication, prevent concurrent destination writes, and
offer clearer progress and retry states. Restored expanded Director minor-
content scanning, fixed conditional React hook crashes, tightened NVIDIA-only
launcher gating, and enabled Python regression tests on both public branches.

## [1.3.3] - 2026-07-17

Recast tracking resilience (cocktailpeanut's second report). When the
replace target left the scene mid-clip, or was absent from frame 0,
SAM3's propagation crashed the whole job with "No points are provided".
The mask driver now anchors on a frame where the keyword actually
detects, propagates both directions, and re-anchors past a mid-video
tracking collapse, keeping all masks produced so far; absent-target
frames get empty masks (original footage passes through). Also clamps
the batched grounding chunk window to the video length (latent upstream
IndexError exposed by re-anchored propagation). Both root bugs are
inherited from upstream WanGP's SAM3 tree.

## [1.3.2] - 2026-07-17

Community-report round. Fixed: the first Recast on a fresh install
crashed with "SAM3.1 checkpoint not found" (the masking pre-step runs
before the model download that carries the detector; it now fetches it
on first use); downloaded badges lied for weight-aliased models
(SCAIL-2 Fast, Z-Image ControlNets) because the checker iterated the
alias string character by character - resolution is now recursive and
also counts weight modules and bundled LoRAs; deleting a finetune
leaves shared base weights in place for its siblings; SCAIL-2's
image-reference mask falls back to broader keywords when the configured
phrase matches nothing. New: the download icon in Settings -> System ->
Enabled Models is a real button that pre-downloads everything a model
needs (GPU-free, progress in the banner) via the new
/api/v1/models/{type}/download endpoint.

## [1.3.1] - 2026-07-17

Fix #20: a stale local Hugging Face token made HF reject public files
with 401 ("OAuth token signature verification failed"), surfacing as
"Repository Not Found" for the SCAIL-2 checkpoint. All model-download
paths now retry anonymously when the token is rejected; valid tokens
are still tried first so gated repos keep working. Also hides Recast's
inert resolution/window controls (the endpoint pins SCAIL-2's native
operating point).

## [1.3.0] - 2026-07-17

SCAIL-2 character animation, ported from upstream WanGP v12.3 onto
Maestro's engine with the SAM3 "Magic Mask" stack. Added: SCAIL-2 14B
and SCAIL-2 14B Fast (bundled lightx2v distill, 6 steps, ~13x faster)
as default-enabled Video models; the Recast sub-mode in the Edit tab
(replace a person in a video with a reference character, automatic
keyword-driven masking, preview, scene and audio preserved); a Control
Video input tile for guide-driven models; and a "use current frame as
reference" button on gallery videos. Hardened through field testing:
model-default hydration plus server-side operating guards (sliding
windows, source-fps follow capped at 30, audio remux, true duration
math), a SCAIL-2-aware VRAM budget (in-context tokens), GPU-serialized
Recast detection, and mode-scoped model selection and validation. See
the [README Updates section](README.md#updates).

## [1.2.8] - 2026-07-16

Fix #16: the My LoRAs library view only walked Maestro's own loras
folder while the guide scan and Studio selectors already enumerated
Linked Model Folders. The installed-LoRAs endpoint now uses the scan's
enumeration (primary + linked roots, deduped, mirror-joined sidecars/
guides) and entries carry a Linked badge in the browser.

## [1.2.7] - 2026-07-16

Fix #17, the second domino behind #15 on Linked Model Folder installs:
the internal gemma folder v1.2.6 creates for the text-encoder weight
shadowed the linked install's complete folder for locate_folder, so
the tokenizer load crashed (sentencepiece 'not a string'). The
downloader now completes a partial target folder even when a linked
root holds the full set (self-healing, ~40MB once), and locate_folder
gained required_files so the gemma tokenizer lookups skip folders
without an actual tokenizer inside.

## [1.2.6] - 2026-07-16

Fix #15: on Linked Model Folder installs, text encoders (Gemma 13GB,
Qwen 8B) re-downloaded on EVERY generation and then crashed the load.
download_file moved the weight toward a folder that was never created
(the linked install had satisfied the tokenizer download read-only),
and shutil.move to a nonexistent directory renames the file to the
folder's own name - invisible to the locator forever after. The folder
is now created before the move, the misnamed leftover is cleaned up
automatically (existing victims self-heal), and a missing text encoder
raises a clear error instead of 'Loading Text Encoder None' plus a
TypeError two layers deeper.

## [1.2.5] - 2026-07-16

UI delivery hardening after a community black-screen report: MIME
types for the module bundle are forced server-side (Python reads them
from the Windows registry, which some machines have hijacked to
text/plain - browsers silently refuse module scripts served that way);
a boot watchdog replaces any silent load failure with a diagnostic
page after 10 seconds; and the /classic link works with or without
the trailing slash (the printed banner URL was a 404).

## [1.2.4] - 2026-07-15

Director art-style lock: a vision pass names the reference's medium
once per run and the validated lead sentence ("Maintain the same ...
art style.") is prepended to every image prompt deterministically at
generation time - trailing "preserve the art style" anchors provably
did nothing. Photographic references skip the prefix. Also: motion-
blur/speed-line language is stripped from start-frame prompts in code
(planner energy language leaked into stills), and the performer is
anchored to the reference image so the image model stops inventing a
new design for the star. See the
[README Updates section](README.md#updates).

## [1.2.3] - 2026-07-15

Community-driven round. Added: an Uploads view in the workspace
switcher (browse + reuse uploaded media), a manual model-unload button
in the System panel, and collapsible model families with whole-family
toggles (#14). Fixed: Director Stop aborts the in-flight clip instead
of letting it finish (#12); the Director composer auto-grows upward
(#11); stylized reference images keep their art style; instruction-
example content no longer bleeds into prompts (the dragon) and
user-specified locations are binding; speaker identification actually
runs now (checkpoints auto-download ungated) with music-tuned
clustering; the music Load Settings pencil restores caption, song
description, and the correct audio sub-tab. Changed: a page refresh
starts clean instead of restoring every edit (reverses v1.2.0
save-as-you-type restore; in-session mode-switch persistence stays).
See the [README Updates section](README.md#updates).

## [1.2.2] - 2026-07-14

Director "Analyzing" hang fix for smaller GPUs: the generation model's
VRAM is released before audio analysis loads the vocal separator and
Whisper (Windows' CUDA sysmem fallback made the overflow look like a
silent hang rather than an OOM). Also ships an int8 quanto variant of
the ACE-Step XL SFT transformer (5.5 GB vs 10 GB) so int8-quantized
installs download and load half the model.

## [1.2.1] - 2026-07-14

Fix for existing installs updating to v1.2.0: the enabled-models
whitelist stored in the browser never re-read the shipped defaults, so
the new ACE-Step XL SFT entries stayed hidden and the music default
stayed on Turbo. The curated defaults list is now versioned - new
entries merge into existing installs exactly once - and installs still
on the old music default follow it to XL SFT LM_4B with the model's
recommended settings applied.

## [1.2.0] - 2026-07-14

Two features: light themes (Ivory / Daylight / Pearl as daylight
variants of the three theme families) behind a Dark / Light / Auto
appearance mode that follows the OS, with a large legibility pass so
every status color works on paper; and ACE-Step v1.5 XL SFT, the
premium CFG music model, first shipped anywhere - consolidated weights
hosted at Blizaine/Maestro-Models, a new APG classifier-free guidance
sampling path, and set as the default music model.

Fixes: the vllm LM engine was silently disabled on Windows by a faulty
triton probe (song planning now dramatically faster); LM sampling
defaults now hydrate into the UI (temperature was stuck at 1.0);
Director planning crash on same-sized reference images + false OOM
popup; truncated song durations in the gallery (atomic audio writes);
edits persist as you type and the lyrics prompt survives refresh; new
ACE-Step models classify under Music. See the
[README Updates section](README.md#updates).

## [1.1.3] - 2026-07-12

Fixes: Director-mode start-image thumbnails no longer broken (uploads
endpoint falls back to output-workspace resolution, repairing existing
sidecars too); two-phase "a;b" LoRA multipliers accepted for
user-selected LoRAs on LTX-2 two-stage models (validation now uses the
model's phase capability instead of the request's guidance_phases);
Director LoRA selector uses theme-stable indicator colors so CivitAI
recommendations read green instead of amber on Golden Hour.

## [1.1.2] - 2026-07-12

Director dashboard repair arc: Re-join uses the real concat API with the
source song overlaid; clip reruns generate as a single window at full
planned length (a legacy 129-frame sliding-window default fragmented them
and kept only the first ~5s, breaking rejoin alignment and lip sync);
reruns record the final cumulative save; gallery refreshes after
dashboard actions. Verified end to end on a real 10-clip music video
(rejoined output sample-exact at 150.00s against the 150.00s song).

## [1.1.1] - 2026-07-12

Fixes: Director clip reruns keep the music video's soundtrack (sliced to
the clip's window); dashboard missing-count and Re-join repaired for
multi-clip runs (existing pipeline files backfilled on load); ACE-Step LM
runaway progress display corrected (generation was fine, the counter was
not); Auto-Tune now assigns audio its own memory profile so 12 GB+ cards
get the fast LM decoder instead of the legacy fallback. See the
[README Updates section](README.md#updates).

## [1.1.0] - 2026-07-10

See the [Updates section of the README](README.md#updates) for the
user-facing summary. Highlights: Linked Model Folders (reuse checkpoints
and LoRAs from other installs, read-only), Krea 2 models (Raw + Turbo),
10Eros v1.4 + Reference Pipeline toggle, the LTX-2 Dev quality fix
(leaked euler_ancestral sampler), working STG slider, Load Settings
pencil fix, theme contrast fix (#7), sticky NSFW toggles, and the UI
version badge backed by the repo-root VERSION file.

## [1.0.0] - 2026-07-08 - first public release

Initial public release of Maestro: a local AI video, image, and music studio
built on the [Wan2GP](https://github.com/deepbeepmeep/Wan2GP) pipeline.

### Highlights

- **Studio mode** — manual generation across Video (Frames / Multi-Shot /
  Extend / Blend sub-modes, each with its own isolated working set), Image,
  and Audio. Unified media-driven Inputs panel: drop images/audio/video onto
  tiles and the pipeline (start/end frame, injected keyframes, soundtrack,
  control video, references) is selected automatically.
- **Director mode** — describe a music video or short film and a local LLM
  plans it end-to-end: writes the song (ACE-Step 1.5), analyzes the audio,
  plans per-clip prompts, and renders the full video. Multi-pass planning
  with JSON-grammar-constrained output for reliability on small local LLMs.
- **Music mode** — ACE-Step v1.5 XL music generation with an LLM song-writer
  (describe → Style + Lyrics, editable guide).
- **Edit modes** — Retake (regenerate a time region), Inpaint (SAM 3.1
  text-driven segmentation), Restyle, and Edit Anything (IC-LoRA).
- **Tools** — FlashVSR DiT video upscaling (2x/3x/4x, chunked for long
  videos) and SeedVC revoice with background preservation, usable on any
  gallery or uploaded clip.
- **Voice** — TTS voice cloning, per-speaker voice references, ID-LoRA voice
  identity preservation (experimental), cross-clip voice consistency.
- **Hardware auto-tune** — detects GPU/VRAM/RAM on first launch and picks a
  performance profile; OOM recovery banner with one-click fix.
- **LoRA management** — CivitAI browser with per-LoRA auto-generated prompt
  guides, weight recommendations, and per-checkpoint enhance guides.
- **100% local** — no telemetry, no accounts, no cloud dependency. Optional
  external LLM APIs are opt-in and off by default.

### Requirements

NVIDIA GPU (6GB+ VRAM; 24GB recommended for the full experience), Windows or
Linux, installed via `git clone` (or equivalent) and `start.sh`. Models download on
first use per model (the default set is ~30GB; the full collection exceeds
300GB).
