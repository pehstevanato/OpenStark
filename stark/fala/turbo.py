"""Whisper large-v3-turbo no próprio PC: entende bem mais que o "small" e é mais rápido para falas curtas.

O faster-whisper sempre processa uma janela de 30 s, mesmo numa fala de 2 s; num modelo grande, sem placa NVIDIA,
isso demora demais. Aqui o áudio entra só com o tamanho da fala (mais uma folga), direto no ONNX Runtime.
O modelo (~560 MB) é baixado uma vez para ~/.stark/modelos. Nenhum áudio sai do PC.
"""

from __future__ import annotations

import base64
import hashlib
import re
import shutil
import tarfile
import threading
import time

import numpy as np

from stark.nucleo.config import PASTA_STARK

TAXA = 16000
URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-turbo.tar.bz2"
SHA256 = "b11acbbcd660b44a8e0df33724feb5aaa709cf65668f2823d59f656312544f22"
PASTA = PASTA_STARK / "modelos" / "whisper-turbo"
ARQUIVOS = ("turbo-encoder.int8.onnx", "turbo-decoder.int8.onnx", "turbo-tokens.txt")

FOLGA = 5  # segundos de silêncio no fim: sem isso o modelo se confunde e repete a frase; mais do que isso só demora
MAXIMO = 30  # segundos que o Whisper aceita de uma vez
MAXIMO_DICA = 150  # tokens de contexto antes da fala
CONFIANCA_MINIMA = -1.1  # abaixo disso é barulho virando palavra

FIM, INICIO, PORTUGUES, TRANSCREVER, SEM_TEMPO, ANTES = 50257, 50258, 50267, 50360, 50364, 50362
ESPACO = 220


# No arquivo do modelo, a memória do decodificador tem tamanho fixo (448 posições) e é copiada inteira a cada
# palavra: era a maior parte do tempo. Estes bytes são a declaração "448 x 1280"; trocados por um tamanho livre "C"
# (com o mesmo comprimento, então o resto do arquivo não muda), a memória passa a ter só o tamanho da fala.
MEMORIA_FIXA = b"\x0a\x03\x08\xc0\x03" b"\x0a\x03\x08\x80\x0a"
MEMORIA_LIVRE = b"\x0a\x03\x12\x01C" b"\x0a\x03\x08\x80\x0a"


def pronto() -> bool:
    return all((PASTA / nome).exists() for nome in ARQUIVOS)


def baixar() -> None:
    """Baixa, confere e extrai. Só fica no lugar definitivo depois de completo."""
    import httpx

    temporaria = PASTA.with_name("whisper-turbo.baixando")
    shutil.rmtree(temporaria, ignore_errors=True)
    temporaria.mkdir(parents=True)
    pacote = temporaria / "modelo.tar.bz2"
    conta, avisado = hashlib.sha256(), 0
    try:
        with httpx.stream("GET", URL, follow_redirects=True, timeout=60) as resposta, open(pacote, "wb") as saida:
            resposta.raise_for_status()
            total = int(resposta.headers.get("content-length") or 0)
            for pedaco in resposta.iter_bytes(1 << 20):
                saida.write(pedaco)
                conta.update(pedaco)
                parte = saida.tell() * 4 // total if total else 0
                if parte > avisado:
                    avisado = parte
                    print(f"[ouvido] baixando o modelo melhor: {parte * 25}%")
        if conta.hexdigest() != SHA256:
            raise RuntimeError("o arquivo baixado veio diferente do esperado")
        with tarfile.open(pacote) as tar:
            for membro in tar:
                nome = membro.name.rsplit("/", 1)[-1]
                if nome in ARQUIVOS and membro.isfile():
                    with open(temporaria / nome, "wb") as saida:
                        shutil.copyfileobj(tar.extractfile(membro), saida)
        pacote.unlink()
        shutil.rmtree(PASTA, ignore_errors=True)
        temporaria.rename(PASTA)
    finally:
        shutil.rmtree(temporaria, ignore_errors=True)


def cortar_repeticao(tokens: list[int]) -> list[int] | None:
    """Se o fim repete o que veio logo antes (o Whisper às vezes entra em laço), devolve sem a repetição."""
    for tamanho in range(4, len(tokens) // 2 + 1):
        if tokens[-tamanho:] == tokens[-2 * tamanho:-tamanho]:
            return tokens[:-tamanho]
    return None


class WhisperTurbo:
    def __init__(self) -> None:
        import onnxruntime
        import psutil
        from faster_whisper.feature_extractor import FeatureExtractor

        opcoes = onnxruntime.SessionOptions()
        opcoes.intra_op_num_threads = min(6, psutil.cpu_count(logical=False) or 4)
        opcoes.log_severity_level = 3

        def abrir(modelo: str | bytes):
            return onnxruntime.InferenceSession(modelo, opcoes, providers=["CPUExecutionProvider"])

        self.codificador = abrir(str(PASTA / ARQUIVOS[0]))
        self.decodificador = abrir((PASTA / ARQUIVOS[1]).read_bytes().replace(MEMORIA_FIXA, MEMORIA_LIVRE))
        formato = self.decodificador.get_inputs()[1].shape
        self.memoria_fixa = formato[2] if isinstance(formato[2], int) else None
        dados = self.codificador.get_modelmeta().custom_metadata_map
        self.proibidos = [int(t) for t in dados["non_speech_tokens"].split(",") if t]  # colchetes, notas musicais...
        self.mel = FeatureExtractor(feature_size=128)
        self.numero: dict[bytes, int] = {}
        for linha in (PASTA / ARQUIVOS[2]).read_text(encoding="utf-8").splitlines():
            texto, numero = linha.split()
            self.numero[base64.b64decode(texto)] = int(numero)
        self.letras = {numero: texto for texto, numero in self.numero.items()}
        self._trava = threading.Lock()

    def tokens(self, texto: str) -> list[int]:
        """Texto para tokens (BPE): junta sempre o par de menor número, como o Whisper foi treinado."""
        saida: list[int] = []
        for palavra in re.findall(r" ?[^\W\d_]+| ?\d+| ?[^\w\s]+|\s+|_", texto):
            partes = [bytes([b]) for b in palavra.encode()]
            while len(partes) > 1:
                pares = [self.numero.get(a + b, 1 << 30) for a, b in zip(partes, partes[1:])]
                menor = min(pares)
                if menor == 1 << 30:
                    break
                i = pares.index(menor)
                partes[i:i + 2] = [partes[i] + partes[i + 1]]
            saida += [self.numero[p] for p in partes]
        return saida

    def transcrever(self, audio: np.ndarray, dica: str = "", trocas=None) -> str:
        """`dica` é o que veio antes na conversa: ajuda a acertar nomes e a grafia deles.

        `trocas(texto)` pode sugerir nomes para trechos do texto; fica o que combinar mais com o áudio.
        """
        audio = np.asarray(audio, dtype=np.float32)[:MAXIMO * TAXA]
        segundos = len(audio) / TAXA
        pico = float(np.abs(audio).max(initial=0))
        if pico < 1e-4:
            return ""
        audio = audio * min(0.7 / pico, 20)  # microfone baixo: sobe o volume antes de reconhecer
        audio = np.pad(audio, (0, min(FOLGA * TAXA, MAXIMO * TAXA - len(audio))))
        mel = self.mel(audio, padding=0)
        mel = mel[:, :mel.shape[1] // 2 * 2]
        with self._trava:
            inicio = time.time()
            texto, partes = self._decodificar(mel[None].astype(np.float32), dica, limite=int(segundos * 9) + 12, trocas=trocas)
        print(f"[tempo] turbo: {segundos:.1f} s de áudio em {time.time() - inicio:.1f} s ({partes})")
        return texto

    def _decodificar(self, mel: np.ndarray, dica: str, limite: int, trocas=None) -> tuple[str, str]:
        inicio = time.time()
        k, v = self.codificador.run(None, {"mel": mel})
        no_codificador = time.time() - inicio
        antes = [ANTES, *self.tokens(" " + dica.strip())[-MAXIMO_DICA:]] if dica.strip() else []
        entrada = [*antes, INICIO, PORTUGUES, TRANSCREVER, SEM_TEMPO]
        limite = min(limite, 440 - len(entrada))
        memoria_k = np.zeros((4, 1, self.memoria_fixa or len(entrada) + limite, 1280), np.float32)
        memoria_v = np.zeros_like(memoria_k)
        posicao, confianca = 0, 0.0
        saida: list[int] = []
        for passo in range(limite):
            notas, memoria_k, memoria_v = self.decodificador.run(None, {
                "tokens": np.array([entrada], dtype=np.int64),
                "in_n_layer_self_k_cache": memoria_k,
                "in_n_layer_self_v_cache": memoria_v,
                "n_layer_cross_k": k,
                "n_layer_cross_v": v,
                "offset": np.array([posicao], dtype=np.int64),
            })
            nota = notas[0, -1].astype(np.float64)
            nota[self.proibidos] = -np.inf
            nota[FIM + 1:] = -np.inf
            if passo == 0:
                nota[[ESPACO, FIM]] = -np.inf
            escolhido = int(nota.argmax())
            confianca -= float(np.log(np.exp(nota - nota[escolhido]).sum()))
            posicao += len(entrada)
            entrada = [escolhido]
            if escolhido == FIM:
                break
            saida.append(escolhido)
            if (cortada := cortar_repeticao(saida)) is not None:
                saida = cortada
                break
        if confianca / (len(saida) + 1) < CONFIANCA_MINIMA:
            saida = []
        texto = b"".join(self.letras[t] for t in saida).decode("utf-8", "ignore").strip()
        if texto and trocas:
            texto = self._conferir_nomes(texto, trocas(texto), dica, k, v)
        partes = f"{no_codificador:.1f} s no som, {len(saida)} pedaços de palavra"
        return texto, partes

    def _conferir_nomes(self, texto: str, sugestoes: list[tuple[int, int, str, float]], dica: str, k, v) -> str:
        if not sugestoes:
            return texto
        # As palavras entram na dica dos dois lados da comparação: muda a expectativa, não o áudio
        nomes = ", ".join(dict.fromkeys(nome for _, _, nome, _ in sugestoes))
        dica = f"{dica} Vocabulário: {nomes}."
        original = self._combina(texto, dica, k, v)
        notas = [(self._combina(texto[:c] + nome + texto[f:], dica, k, v) - original + vantagem, c, f, nome)
                 for c, f, nome, vantagem in sugestoes]
        aceitas: list[tuple[int, int, str]] = []
        for ganho, comeco, fim, nome in sorted(notas, reverse=True):
            if ganho < 0:
                break
            if all(fim <= c or comeco >= f for c, f, _ in aceitas):
                aceitas.append((comeco, fim, nome))
        for comeco, fim, nome in sorted(aceitas, reverse=True):
            print(f"[ouvido] pelo som, {texto[comeco:fim]!r} é {nome}")
            texto = texto[:comeco] + nome + texto[fim:]
        return texto

    def _combina(self, texto: str, dica: str, k, v) -> float:
        """Quanto este texto combina com o áudio (soma dos logaritmos das chances; maior é melhor)."""
        antes = [ANTES, *self.tokens(" " + dica)[-MAXIMO_DICA:], INICIO, PORTUGUES, TRANSCREVER, SEM_TEMPO]
        fala = [*self.tokens(" " + texto), FIM]
        entrada = [*antes, *fala[:-1]]
        memoria = np.zeros((4, 1, self.memoria_fixa or len(entrada), 1280), np.float32)
        notas = self.decodificador.run(["logits"], {
            "tokens": np.array([entrada], dtype=np.int64),
            "in_n_layer_self_k_cache": memoria,
            "in_n_layer_self_v_cache": memoria,
            "n_layer_cross_k": k,
            "n_layer_cross_v": v,
            "offset": np.array([0], dtype=np.int64),
        })[0][0, len(antes) - 1:]
        notas = notas - notas.max(axis=1, keepdims=True)
        notas -= np.log(np.exp(notas).sum(axis=1, keepdims=True))
        return float(notas[np.arange(len(fala)), fala].sum())
