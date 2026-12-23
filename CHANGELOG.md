# Changelog

## Próxima versão

- **Entende muito melhor o que você fala:** o reconhecimento passou do Whisper small para o large-v3-turbo, que continua de graça e no próprio PC. Ele baixa sozinho na primeira abertura (~560 MB) e, enquanto isso, o small segue ouvindo. O Stark também leva em conta o assunto da conversa, sabe que o reconhecimento pode errar e junta letras soletradas ("L, O, C, K, E" vira "Locke").
- **Acerta nomes, gírias e termos de jogos:** quando uma palavra comum soa parecida com um nome ou uma gíria ("vários" e "Varus"), ele compara as duas com o som da sua voz antes de decidir. As palavras vêm do assunto da conversa, qualquer que seja, e ele guarda as que aprende.
- **Espera você terminar:** se a frase para no meio ("o nome dele é...") ou você está soletrando, ele espera o resto antes de responder.
- **Separa voz de barulho:** quem decide se alguém falou é um detector de voz, não mais só o volume.
- **Interromper só falando:** fale por cima e ele se cala na hora, escuta e atende a correção, sem precisar do nome. Se foi só um "aham" ou barulho, continua de onde parou. Use fone de ouvido.
- **Versões:** o botão de setas no topo (ou Configurações) troca entre o Stark e a nova versão Rubro, em rosa e branco. Cada uma tem visual, jeito de falar, nome e voz próprios. A voz escolhida numa versão não mexe na outra, e "Voltar à voz padrão" desfaz a troca. O nome é seu: é por ele que ela atende.
- **BolsoDroid e LulaDroid:** duas paródias de robô, no mesmo busto de luz das outras versões, com as cores ao meio (verde e amarelo; vermelho e cinza) e símbolo, bolinha e jeito de falar próprios. O botão de setas agora abre a lista de versões para escolher pelo nome.
- **Cada personagem sabe quem é:** Stark, Rubro, BolsoDroid e LulaDroid são personagens separados. Nenhum se apresenta mais como o Stark por causa do que está na memória. Cada um também tem o próprio vocabulário, com gírias, bordões e jeito de montar a frase.
- **Chat novo ao trocar de versão:** cada troca abre um chat vazio e a conversa anterior fica guardada na lista. Entrando nela, o assunto continua de onde parou, com a personalidade da versão em uso, e cada resposta mostra quem falou.
- **Imagem no centro:** na versão Rubro dá para pôr uma imagem sua no meio da energia (Configurações). Ela fica só no PC, em `~/.stark/imagens`.
- **Continua a conversa:** ao fechar e abrir, o Stark lembra do que vocês falaram, mostra as últimas mensagens e sabe procurar conversas de outros dias.
- **Chats separados:** crie um chat novo para outro assunto, volte para os antigos, renomeie e apague, pela tela ou por voz. O que ele sabe sobre você vale em todos. "Apagar conversa" virou "Apagar este chat" e apaga de vez só o chat aberto.
- **Memória dividida com o Claude (opcional):** `Configurar memoria.cmd` cria uma memória central na sua conta gratuita da Cloudflare; o que um aprende o outro fica sabendo.
- **Memória maior:** até 150 lembranças vão em cada conversa (antes 40), e dá para procurar nelas.
- **Bolinha no canto da tela:** uma bolinha redonda, sempre no topo, no canto inferior direito, que muda conforme o Stark: espera (cor escolhida, respirando), ouve você falar (azul), pensa (arco girando), fala (pulsando), voz desligada (apagada) ou microfone no mudo (cinza). **Um clique** silencia ou volta o microfone, **dois cliques** abrem o Stark, **arrastar** muda de lugar e o **botão direito** abre um menu (abrir, silenciar, voltar para o canto, esconder). A cor é à escolha em Configurações: **misto** (padrão: dourado na espera, vermelho quando pensa e fala), só dourado ou só vermelho. Não aparece na barra de tarefas, nasce junto com o Stark (também no início com o Windows) e liga/desliga em Configurações ou no menu da bandeja; esconder pelo menu guarda a escolha.

### Correções

- O Stark dizia "pesquisei e não achei" sem ter pesquisado, e até negava coisas que existem. Agora o app confere: se ele for negar, disser que pesquisou ou prometer pesquisar sem ter usado uma ferramenta, a pesquisa é feita antes da resposta. Se o buscador falhar, ele diz que falhou. Vale para todas as versões.
- O primeiro pedido depois de abrir podia ficar 45 segundos parado e falhar, porque ia para um modelo da NVIDIA travado enquanto o Stark ainda testava qual usar. Agora ele espera a escolha, que termina assim que o primeiro modelo responde.
- "Starki", como o reconhecimento de fala às vezes escreve, também chama o Stark.

## v0.3.0 — 2026-12-21

### Novidades

- **Personalidade de resenha:** conversa de amigo, zoeiro, e só chama de "chefe" bem de vez em quando.
- **Pesquisa por conta própria:** se você citar algo que ele não conhece, ele procura na web antes de comentar, sem você pedir.
- **Mover a janela:** é só arrastar pela barra de cima (antes só dava para maximizar e redimensionar).
- **Iniciar com o Windows:** caixa nas configurações. Ao ligar o PC o Stark abre só na bandeja, perto do relógio, sem janela por cima do que você está fazendo.
- **Tela 100% offline:** as fontes, o three.js e o modelo 3D do holograma agora ficam em `stark/interface/vendor/` (antes vinham do Google Fonts e do jsDelivr). Teste automático garante que a tela não chama a internet.
- **Painel VOZ mostra a voz do motor ativo** (antes mostrava sempre a do Edge) e dá para dar um nome a ela (ex.: Tony).
- **Motores de voz separados:** `stark/fala/motores/` tem um arquivo para cada (Edge, Piper, XTTS, Fish); o `voz.py` só escolhe o motor e toca.
- **Código organizado em pastas:** `nucleo/`, `fala/`, `ferramentas/` e `desktop/` dentro de `stark/`. Os comandos mudaram: `python -m stark.fala.voz`, `stark.fala.ouvido` e `stark.fala.comparar_vozes`.
- **Ativação por "Hey Stark"** (continua valendo só "Stark").
- **Fala em streaming:** a resposta é falada frase por frase; a primeira toca enquanto as outras são geradas.
- **Interromper a fala:** dizendo "Stark" no meio (melhor com fone), com Esc ou com o botão de parar, na janela e no HUD. Dá para já emendar um pedido novo: "Stark, para e me diz as horas".
- **Botão de som**, separado do microfone, na janela, no HUD e na bandeja: desligado, ele responde só por texto.
- **Voz local (Piper)**, sem internet, com quatro vozes masculinas em português do Brasil. Se o Edge falhar, ele usa a voz local sozinho.
- **Motor XTTS-v2 (opcional, local):** vozes do próprio modelo ou uma gravação sua em `~/.stark/referencias`. Só baixa depois de você aceitar a licença (uso não comercial). Instalação: `uv sync --extra xtts`.
- **Motor Fish Audio (opcional, online):** só o modelo gratuito `s3-pro-free`, recusa modelos pagos, chave só no `chaves.env`, cai no Piper se falhar. Entra no Comparar vozes quando você pede.
- **Comparar vozes:** `Comparar vozes.cmd` gera as mesmas 5 frases em cada voz e abre uma página para ouvir lado a lado, com o tempo de geração de cada uma.
- Testes novos de voz, interrupção e "Hey Stark".

### Correções

- Salvar uma configuração falhava se a pasta `~/.stark` ainda não existisse.

## v0.2.0 — 19/12/2026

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
