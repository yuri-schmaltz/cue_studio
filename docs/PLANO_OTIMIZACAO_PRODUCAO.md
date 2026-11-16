# Plano de otimização da produção no Cue Studio

Base inspecionada: `44e9b15`. Escopo: as seis frentes da priorização de produção, com entregas independentes e critérios de aceite. Os percentuais abaixo são metas iniciais, a calibrar com as medições da primeira etapa.

## Ordem de execução

| Entrega | Frentes | Dependência | Resultado verificável |
|---|---|---|---|
| E0 | Medição e primeiro teste do Wizard | Nenhuma | Baseline reproduzível e teste de navegador executado em CI |
| E1 | Diagnóstico, validação de saída e recuperação | E0 | Falha identificada, reparo seletivo e aprovação anterior preservada |
| E2 | Planejamento local e gestão de modelos | E0 para medir, E1 para liberar | Ganho de tempo demonstrado com qualidade e estabilidade preservadas |
| E3 | Homologação e distribuição | E1 e E2 | Fluxo completo validado em pacote Linux atualizado |

E0 já deve exercitar a jornada feliz. Cada entrega acrescenta seus cenários de falha à mesma suíte. Os experimentos de desempenho de E2 podem começar após E0, usando projetos isolados.

## E0 — Medir o fluxo e iniciar F6, Wizard na CI

- Fixar três projetos de referência: tomada narrativa de 3 s, produção de três clipes com revisões manuais e roteiro musical com 22 cenas e 255 s. O terceiro serve para validar estrutura e sincronização com mídia de teste antes de custear uma geração integral.
- Registrar revisão, hardware, versões, modelo, resolução, seed, parâmetros, cache frio ou quente e tempos de fila, carregamento, planejamento, render e exportação. Medir pico de RAM/VRAM, tokens/s, tempo até primeiro token, quadros previstos e entregues, e número de jobs e arquivos reaproveitados. Usar recibos locais sem credenciais nem conteúdo do usuário.
- Usar a RTX 3060 de 12 GB como referência inicial. Fazer ao menos três repetições comparáveis por cenário de desempenho, com mediana e pior resultado. Medir p95 somente após coletar uma amostra suficiente.
- Adicionar um job de navegador à CI com backend real em diretório temporário e gerador determinístico. Exercitar criar projeto em Wizard, salvar, reiniciar com outra porta, retomar, aprovar, produzir com fixtures e abrir/exportar no Editor. Aplicar timeouts, guardar logs e capturas em falhas e tornar o teste obrigatório após estabilização. Usar os testes de `WizardPage` e os scripts de aceitação existentes como base.
- **Aceite E0.** Um comando local reproduz o smoke. A CI executa explicitamente o cenário de navegador e falha quando um checkpoint ou uma transição esperada é removida. Um recibo diferencia resultados medidos, estimativas e dados ausentes.

## E1 — Produção recuperável

### F3 · Diagnóstico acionável

- Revisar o caminho worker → job → pipeline → Wizard/Director. Preservar causa, categoria, etapa, ID do clipe/job e ação sugerida. Aproveitar `oom_info` e `OomRecoveryBanner`. O ramo de erro por mensagem do worker em `launch.py` é um ponto inicial de inspeção. Distinguir OOM de GPU/RAM, mídia inválida, disco, cancelamento e falha desconhecida.
- Exibir uma ação compatível com a causa e o estado. Em OOM, mostrar ajuste sugerido e permitir aplicá-lo com revisão dos parâmetros. Distinguir falha, cancelamento e interrupção. Registrar detalhes técnicos consultáveis sem vazar credenciais.
- **Aceite.** Falhas injetadas chegam à interface com clipe e causa corretos. Repetir uma operação recuperável funciona a partir do Wizard e do Director após reiniciar. OOM produz diagnóstico de memória e sugestões coerentes.

### F4 · Validar mídia antes de concluir

- Medir stream de vídeo, áudio, timestamps, resolução e quadros decodificados, além da duração do contêiner. Usar `ffprobe` para metadados e decodificação controlada para detectar truncamento. Persistir o recibo por take e por master antes de publicar saída pronta para montagem ou Editor.
- Comparar pedido, plano, frames enviados, frames decodificados e relógio de saída. Reproduzir o caso de 73 quadros enviados e 69 decodificados. Investigar agendamento, janelas, descarte de contexto, decodificação e mux em sequência. Corrigir na camada comprovada pela medição.
- Definir tolerância por fluxo. No smoke de 3 s, manter a referência existente de ±0,25 s em cada stream relevante. Para exportação com duração exata, testar contagem e duração com tolerância inicial de um quadro. Para música e diálogo, medir diferença A/V e deriva acumulada em vários cortes. Registrar limites por modelo antes de torná-los bloqueantes.
- **Aceite.** Arquivo corrompido ou fora do contrato fica retido com diagnóstico. O original é preservado para revisão. O teste de vários clipes detecta deriva acumulada. As medições demonstram onde surgem os quatro quadros de diferença ou registram evidência suficiente para uma limitação por perfil.

### F1 · Retomar e reparar seletivamente

- Estender `resume_pipeline`, `start_pipeline_repair` e os reruns existentes em `director_pipeline.py`. Reutilizar lookup aninhado, revisão aprovada e cópia de entradas já disponíveis. Tratar estado legado sem recibo como candidato a validação local antes de decidir refazer.
- Registrar identidade de cada resultado a partir de suas entradas efetivas e dependências. Uma alteração no prompt de vídeo afeta o vídeo correspondente e sua montagem. Mudanças em imagem ou referência propagam invalidação aos consumidores efetivos. Em continuidade entre clipes, mostrar quais sucessores precisam ser reavaliados.
- Persistir tentativa, progresso e resultado de forma atômica. Deduplicar cliques, serializar reparo e geração para o mesmo trabalho e manter o take aprovado até a substituição passar na validação. Exibir uma prévia do que será reaproveitado e do que entrará na fila.
- **Aceite.** Forçar falha no segundo de três clipes, reiniciar e retomar. Apenas o trabalho inválido e dependências justificadas entram na fila. Hashes dos aprovados independentes permanecem iguais. Duplo clique cria uma tentativa. Cancelamento e interrupção não deixam saída parcial como válida. Projetos anteriores abrem e podem ser reparados.

## E2 — Tempo de espera e memória

### F2 · Acelerar planejamento local

- Separar carregamento, avaliação do prompt, decodificação e tentativas de reparo. Confirmar offload pelos logs e amostras de uso de GPU. A observação de cerca de 4 tokens/s pertence a uma execução e precisa de baseline comparável.
- Em `llm_service.py` e nos planejadores, testar uma variável por vez. Primeiro, confirmar binário e camadas efetivamente aceleradas. Depois, avaliar contexto por tarefa, orçamento de saída e thinking, mantendo o contexto necessário a roteiros longos. Testar reutilização de prefixos estáveis somente com isolamento entre projetos. Preservar contratos de JSON e referências visuais.
- **Aceite.** Meta inicial de reduzir em 25% a mediana até o plano revisável no caso breve. Comparar frio/quente, tentativas, qualidade do roteiro, tempo, consumo e adesão à duração. Liberar perfil por tarefa e modelo somente se o ganho aparecer nas repetições sem degradar os casos longo, com diálogo ou guiado por áudio.

### F5 · Gerenciar modelos pela próxima etapa

- Instrumentar cargas e descargas de LLM, imagem e vídeo. Usar a fila e os mecanismos de ciclo de vida existentes para registrar quem detém o recurso. Definir política de manter modelo entre jobs compatíveis e liberar antes de etapas incompatíveis, respeitando orçamento de memória.
- Proteger jobs em uso com posse explícita e serializar transições. Tratar erro, cancelamento e morte do subprocesso com limpeza do recurso do próprio aplicativo. Mostrar espera por memória quando houver outro processo usando GPU.
- **Aceite.** Comparar sequência LLM → imagem → vídeo e dois clipes seguidos. Não descarregar modelo em uso. Eliminar recarga redundante quando a memória permite. Medir menos tempo de carga, sem novos OOM na bateria de referência. Exercitar concorrência, cancelamento e reinício com testes de ciclo de vida.

## E3 — Aceite integrado e liberação

- Completar F6 com cenários de retomada, falha de memória, mídia inválida, reparo seletivo e exportação. Separar CI determinística de homologação GPU real. Guardar evidência de ambos para a mesma revisão.
- Homologar a tomada breve e a produção de três clipes no pacote final, com as revisões manuais, uma interrupção controlada, reparo, importação no Editor e exportação. Conferir duração e integridade do master, além da preservação de aprovação e mídia.
- Gerar .deb e AppImage da mesma revisão e verificar hashes, atualização do motor, abertura de projetos existentes e preservação de pesos, configuração e histórico. Aplicar atualização com fila ociosa. Registrar procedimento de retorno ao pacote anterior e compatibilidade dos estados persistidos antes de alterar seu formato.
- Liberar perfis de desempenho de forma reversível. Se a qualidade, memória ou tempo regredir, retornar ao perfil anterior e preservar os recibos comparativos. Se a validação de mídia gerar falsos positivos, ajustar a política por modelo com evidência antes de torná-la bloqueante.

## Primeira entrega executável

1. Montar os três projetos de referência e capturar o baseline de E0.
2. Colocar na CI o percurso mínimo Wizard → retomada → Editor.
3. Reproduzir perda de diagnóstico e a diferença de quadros com fixtures. Implementar os contratos de erro e de mídia antes de conectar o reparo seletivo.
4. Validar a falha no segundo clipe e usar o resultado como referência para medir as otimizações de E2.

## Evidências de partida

- [Medições de duração e versões empacotadas](DURATION_BUDGET_2026-11-06.md)
- [Recibo com quadros e duração por stream](DURATION_VALIDATION_2026-11-06.json)
- [Diagnóstico histórico de falhas do Director](HANDOFF_DIRECTOR_FALHAS.md)
- [Validação anterior de produção e Editor](RELEASE_READINESS_2026-11-06.md)

## Evidências entregues (E0–E3, 16/11/2026)

- **E0:** [Recibo determinístico + navegador](E0_BASELINE_RECEIPT.json) e [Baseline GPU RTX 3060](E0_GPU_BASELINE_2026-11-16.json) (`5db2e20`, `714e9fc`, `4e75635`, `e2b14a1`, `d4f9314`).
- **E1 (F3 + F4 + F1):** diagnóstico estruturado (`app/services/error_diagnostics.py`), correção da perda de quadros no mux H.264/AAC (`apad` + preservação do frame 0 para `image_start` em `app/shared/utils/audio_video.py` e `app/wgp.py`), quarentena de mídia inválida e recibos `.validation.json` (`app/services/media_publication.py`), preview/reparo seletivo (`preview_pipeline_repair`, `/api/v1/director/pipelines/{pid}/repair/preview`) (`e0bfe29`).
- **E2 (F2 + F5):** auto-upgrade do `llama-server` Linux para CUDA 12.8 (`bin-ubuntu-cuda-12.8-x64.tar.gz` + `cudart`), offload GPU verificado (`34/34` camadas na RTX 3060, salto de `10,18 tok/s` em CPU para `56,55–73,47 tok/s` em CUDA e queda de planejamento 3s de `60,57 s` para `11,09 s`), cache KV isolado por projeto e ciclo de vida por etapa (`app/services/model_lifecycle.py`, `/api/v1/system/vram-lifecycle`) (`45f8314`).
- **E3 (F6 + homologação GPU + pacotes):** suíte E2E de navegador expandida (`tests/test_wizard_e2e_browser.py`) cobrindo OOM com recuperação em um clique, rejeição F4 preservando take aprovado, reparo seletivo e exportação; [Recibo de aceite integrado RTX 3060](E3_GPU_ACCEPTANCE_2026-11-16.json) (fluxo 3s com `73/73` quadros entregues e fluxo multi-clip de 3 cenas com `291/291` quadros, deriva A/V `0,000 s` e reparo seletivo de 1 clipe em `80,91 s`); pacotes `.deb` e `.AppImage` gerados e verificados na revisão final.
