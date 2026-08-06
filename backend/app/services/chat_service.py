"""
RAG Chat Service — Meeting Transcript Q&A

Stateless pipeline:
1. Chunk the transcript (word-boundary, overlapping)
2. Embed chunks + query via Ollama (nomic-embed-text)
3. Cosine-similarity retrieval of top-K chunks
4. Generate answer via Ollama (llama3.1) with retrieved context
"""

import logging
import re
from typing import List, Dict, Optional, Tuple

import httpx
import numpy as np

from app.core.config import settings

logger = logging.getLogger(__name__)

# ── Chunking ──────────────────────────────────────────────────────────────────

CHUNK_SIZE_WORDS = 300
CHUNK_OVERLAP_WORDS = 50


def _chunk_transcript(transcript: str) -> List[str]:
    """Split transcript into overlapping word-level chunks.

    Preserves speaker-label boundaries when possible: if a chunk boundary
    falls inside a speaker block, the split moves to the nearest speaker
    label boundary so no speaker turn is arbitrarily cut in half.
    """
    # Fast path: very short transcripts → single chunk
    words = transcript.split()
    if len(words) <= CHUNK_SIZE_WORDS:
        return [transcript.strip()]

    # Detect speaker-labelled paragraphs (double-newline separated)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", transcript) if p.strip()]

    if len(paragraphs) > 1:
        # Group paragraphs into chunks that stay close to CHUNK_SIZE_WORDS
        chunks: List[str] = []
        current_words: List[str] = []
        current_paras: List[str] = []

        for para in paragraphs:
            para_words = para.split()
            if current_words and len(current_words) + len(para_words) > CHUNK_SIZE_WORDS:
                # Flush current chunk
                chunks.append("\n\n".join(current_paras))
                # Overlap: keep last paragraph as start of next chunk
                if current_paras:
                    overlap_para = current_paras[-1]
                    current_paras = [overlap_para]
                    current_words = overlap_para.split()
                else:
                    current_paras = []
                    current_words = []
            current_paras.append(para)
            current_words.extend(para_words)

        if current_paras:
            chunks.append("\n\n".join(current_paras))

        return chunks if chunks else [transcript.strip()]

    # Fallback: no paragraph structure → sliding window over words
    chunks = []
    step = CHUNK_SIZE_WORDS - CHUNK_OVERLAP_WORDS
    for start in range(0, len(words), step):
        chunk_words = words[start : start + CHUNK_SIZE_WORDS]
        chunks.append(" ".join(chunk_words))
        if start + CHUNK_SIZE_WORDS >= len(words):
            break

    return chunks


# ── Ollama API helpers ────────────────────────────────────────────────────────


def _ollama_url(path: str) -> str:
    base = settings.OLLAMA_BASE_URL.rstrip("/")
    return f"{base}{path}"


async def _embed_texts(texts: List[str]) -> np.ndarray:
    """Embed a list of texts via Ollama's /api/embed endpoint.

    Returns an (N, D) numpy array of embeddings.
    """
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(
            _ollama_url("/api/embed"),
            json={
                "model": settings.CHAT_EMBEDDING_MODEL,
                "input": texts,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    embeddings = data.get("embeddings", [])
    if not embeddings:
        raise ValueError("Ollama returned empty embeddings")

    return np.array(embeddings, dtype=np.float32)


async def _chat_completion(
    system_prompt: str,
    messages: List[Dict[str, str]],
) -> str:
    """Generate a chat completion via Ollama's OpenAI-compatible endpoint."""
    all_messages = [{"role": "system", "content": system_prompt}] + messages

    async with httpx.AsyncClient(timeout=180.0) as client:
        resp = await client.post(
            _ollama_url("/v1/chat/completions"),
            json={
                "model": settings.CHAT_LLM_MODEL,
                "messages": all_messages,
                "temperature": 0.3,
                "max_tokens": 1024,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    return data["choices"][0]["message"]["content"]


# ── Retrieval ─────────────────────────────────────────────────────────────────


def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Compute cosine similarity between vector `a` (1, D) and matrix `b` (N, D)."""
    a_norm = a / (np.linalg.norm(a, axis=-1, keepdims=True) + 1e-9)
    b_norm = b / (np.linalg.norm(b, axis=-1, keepdims=True) + 1e-9)
    return (a_norm @ b_norm.T).flatten()


async def _retrieve_top_k(
    query_embedding: np.ndarray,
    chunk_embeddings: np.ndarray,
    chunks: List[str],
    k: int = 5,
) -> List[Tuple[int, str, float]]:
    """Return the top-K chunks most similar to the query, with scores."""
    scores = _cosine_similarity(query_embedding, chunk_embeddings)
    top_indices = np.argsort(scores)[::-1][:k]
    return [(int(idx), chunks[idx], float(scores[idx])) for idx in top_indices]


# ── Public API ────────────────────────────────────────────────────────────────


SYSTEM_PROMPT = """You are MeetingMind AI, an assistant that answers questions about a meeting transcript.

RULES:
- Answer ONLY based on the provided transcript excerpts below. Do NOT make up information.
- If the answer is not in the provided excerpts, say "I couldn't find that information in the transcript."
- Be concise and specific. Quote the transcript when relevant.
- If the transcript contains speaker labels (e.g., "Speaker 1"), reference them in your answer.
- Format your answer in clear, readable paragraphs. Use bullet points for lists.

TRANSCRIPT EXCERPTS:
{context}"""


async def chat_with_transcript(
    transcript: str,
    question: str,
    history: Optional[List[Dict[str, str]]] = None,
) -> Dict:
    """Run the full RAG pipeline: chunk → embed → retrieve → generate.

    Args:
        transcript: The full meeting transcript text.
        question: The user's question.
        history: Optional prior conversation turns [{"role": ..., "content": ...}].

    Returns:
        {"answer": str, "sources": [{"chunk_index": int, "text": str}]}
    """
    # 1. Chunk the transcript
    chunks = _chunk_transcript(transcript)
    logger.info(f"RAG: chunked transcript into {len(chunks)} chunks")

    # 2. Embed all chunks + the query in one batch
    all_texts = chunks + [question]
    all_embeddings = await _embed_texts(all_texts)

    chunk_embeddings = all_embeddings[:-1]  # (N, D)
    query_embedding = all_embeddings[-1:]   # (1, D)

    # 3. Retrieve top-K relevant chunks
    k = min(5, len(chunks))
    top_results = await _retrieve_top_k(query_embedding, chunk_embeddings, chunks, k=k)

    # Build context string from retrieved chunks
    context_parts = []
    sources = []
    for idx, text, score in top_results:
        if score < 0.1:
            continue  # skip very low-relevance chunks
        context_parts.append(f"[Excerpt {idx + 1}]:\n{text}")
        sources.append({"chunk_index": idx, "text": text[:500]})  # truncate for response

    context = "\n\n---\n\n".join(context_parts) if context_parts else "No relevant excerpts found."

    # 4. Build conversation messages
    system = SYSTEM_PROMPT.replace("{context}", context)
    messages: List[Dict[str, str]] = []

    # Add history (if any)
    if history:
        for msg in history[-10:]:  # keep last 10 turns to avoid token overflow
            messages.append({"role": msg["role"], "content": msg["content"]})

    # Add current question
    messages.append({"role": "user", "content": question})

    # 5. Generate answer
    answer = await _chat_completion(system, messages)

    logger.info(f"RAG: generated answer ({len(answer)} chars) from {len(sources)} sources")

    return {"answer": answer, "sources": sources}
