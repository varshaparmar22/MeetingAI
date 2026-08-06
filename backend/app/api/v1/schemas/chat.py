"""Pydantic schemas for the meeting transcript chat endpoint."""

from typing import List, Optional
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    """A single message in the conversation history."""
    role: str = Field(..., description="'user' or 'assistant'")
    content: str


class ChatRequest(BaseModel):
    """Request body for POST /meetings/{id}/chat."""
    question: str = Field(..., min_length=1, max_length=2000)
    history: Optional[List[ChatMessage]] = Field(
        default=None,
        description="Prior conversation turns for follow-up context",
    )


class SourceChunk(BaseModel):
    """A transcript chunk cited as evidence for an answer."""
    chunk_index: int
    text: str


class ChatResponse(BaseModel):
    """Response from the meeting chat endpoint."""
    answer: str
    sources: List[SourceChunk] = Field(default_factory=list)
