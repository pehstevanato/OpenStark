# Changelog

## v0.2.0 — em preparação

### Novidades

- **Escolha automática do modelo:** ao abrir, o Stark testa ao mesmo tempo os modelos candidatos da NVIDIA e fica com o mais rápido que respondeu em português. Se um modelo for aposentado (erro 410), ele passa para o próximo e nunca escolhe modelos que não conversam (tradução, embeddings etc.).
- **Personalidade:** jeito de gênio inventor, confiante e sarcástico; voz um pouco mais rápida e grave.
- **Voz:** reconhecimento de fala com o modelo `small` (entende bem mais), bipe ao dizer só "Stark", janela de conversa de 10 s sem repetir o nome e aviso na tela quando ele ouviu mas faltou dizer "Stark".
- **Ferramenta de som:** aumentar e diminuir o volume, silenciar, tocar/pausar, próxima e anterior.
- **Visual Núcleo:** cenário na janela inteira (anéis, partículas em órbita, raios de energia, ondas ao falar, piso em grade) e núcleo mais detalhado.
- **Respostas do chat digitado também são faladas.**

- **Sem dados inventados:** ele pesquisa na web (inclusive notícias) antes de afirmar qualquer fato atual, e o clima traz a chance de chuva hora a hora.
- **Google Agenda:** ler compromissos e criar eventos.
- **Gmail:** ler e-mails e criar rascunhos (nunca envia sozinho).
- **Controle do PC:** travar a tela, brilho, desligar/reiniciar/suspender e fechar programas, com confirmação.
- **Memória** sobre o usuário entre conversas.
- **Resumo da manhã** automático na primeira abertura do dia.
- **Modo overlay (HUD):** camada por cima da tela inteira, com Ctrl+Alt+H, botão, bandeja ou voz. Só os painéis aparecem (sistema, holograma, chat e microfone à esquerda; clima, agenda, lembretes e telemetria à direita); o resto da tela fica visível e clicável.
- **Janela:** redimensionar pelas bordas, maximizar (botão ou duplo clique na barra) e tela cheia (F11).
- **Energia da IA:** bateria de pedidos por minuto e tokens do dia na telemetria.
- **Ícone próprio** na barra de tarefas.
- **Testes automáticos** (`tests/`, `Testar Stark.cmd`), inclusive os do Windows e ao vivo na NVIDIA.

### Correções

- `Iniciar Stark.cmd` instala o que faltar sempre que abre e mostra uma janela de erro se algo der errado.
- Python fixado na 3.13.
- Trocar o visual pelo ícone dava erro ao salvar a escolha.
- O mudo não apaga mais o núcleo nem o holograma.
- Removido o feixe de radar do núcleo.
- Os modelos Llama e Qwen saíram do ar na NVIDIA (erro 410) e o Stark ficava sem responder.

## v0.1.0 — primeira versão

- **Base:** servidor local com o cérebro (Nemotron, NVIDIA), instância única e chaves fora do repositório.
- **Voz:** ativação por "Stark", reconhecimento de fala local e voz neural (edge-tts).
- **Ferramentas:** clima, lembretes, abrir apps e sites, pesquisa na web.
- **App:** janela própria com conversa, clima, lembretes, telemetria e configurações; visuais Núcleo e Holograma 3D em vermelho e dourado; mudo e ícone na bandeja.
