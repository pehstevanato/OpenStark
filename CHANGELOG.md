# Changelog

## v0.2.0 — em preparação

### Novidades

- **Cérebro mais rápido e em português:** troca do Nemotron Lightning (que não fala português e "pensava" antes de responder) pelo Llama 4 Maverick, com troca automática para o Llama 3.3 70B se sair do ar.
- **Personalidade:** jeito de gênio inventor, confiante e sarcástico; voz um pouco mais rápida e grave.
- **Voz:** reconhecimento de fala com o modelo `small` (entende bem mais), bipe ao dizer só "Stark", janela de conversa de 10 s sem repetir o nome e aviso na tela quando ele ouviu mas faltou dizer "Stark".
- **Ferramenta de som:** aumentar e diminuir o volume, silenciar, tocar/pausar, próxima e anterior.
- **Visual Núcleo:** cenário na janela inteira (anéis, partículas em órbita, raios de energia, ondas ao falar, piso em grade) e núcleo mais detalhado.
- **Respostas do chat digitado também são faladas.**

### Correções

- `Iniciar Stark.cmd` instala o que faltar sempre que abre e mostra uma janela de erro se algo der errado.
- Python fixado na 3.13.
- Trocar o visual pelo ícone dava erro ao salvar a escolha.
- O mudo não apaga mais o núcleo nem o holograma.
- Removido o feixe de radar do núcleo.

## v0.1.0 — primeira versão

- **Base:** servidor local com o cérebro (Nemotron, NVIDIA), instância única e chaves fora do repositório.
- **Voz:** ativação por "Stark", reconhecimento de fala local e voz neural (edge-tts).
- **Ferramentas:** clima, lembretes, abrir apps e sites, pesquisa na web.
- **App:** janela própria com conversa, clima, lembretes, telemetria e configurações; visuais Núcleo e Holograma 3D em vermelho e dourado; mudo e ícone na bandeja.
