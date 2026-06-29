"""
LLM Provider Abstraction Layer
Supports: Claude, OpenAI (GPT-4/3.5), AWS Bedrock
Easy to switch providers without changing business logic
"""

import logging
from abc import ABC, abstractmethod
from typing import Optional, Dict, List
from enum import Enum

logger = logging.getLogger(__name__)


class LLMProvider(str, Enum):
    """Available LLM providers"""
    CLAUDE = "claude"
    OPENAI = "openai"
    BEDROCK = "bedrock"
    OLLAMA = "ollama"  # local models via OpenAI-compatible endpoint (free)


class Message:
    """Standardized message format"""
    def __init__(self, role: str, content: str):
        self.role = role  # "system", "user", "assistant"
        self.content = content

    def to_claude_format(self) -> Dict:
        """Convert to Claude API format"""
        return {"role": self.role, "content": self.content}

    def to_openai_format(self) -> Dict:
        """Convert to OpenAI API format"""
        return {"role": self.role, "content": self.content}

    def to_bedrock_format(self) -> Dict:
        """Convert to Bedrock API format"""
        # Bedrock uses similar format but may need adjustments
        return {"role": self.role, "content": self.content}


class LLMResponse:
    """Standardized response format from any LLM"""
    def __init__(
        self,
        text: str,
        model: str,
        provider: LLMProvider,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost: float = 0.0,
    ):
        self.text = text
        self.model = model
        self.provider = provider
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.cost = cost  # in USD

    def __str__(self):
        return self.text


class BaseLLMProvider(ABC):
    """Abstract base class for all LLM providers"""

    @abstractmethod
    def complete(
        self,
        messages: List[Message],
        max_tokens: int = 1000,
        temperature: float = 0.5,
    ) -> LLMResponse:
        """
        Send messages to LLM and get response.

        Args:
            messages: List of Message objects
            max_tokens: Maximum tokens in response
            temperature: Temperature for creativity (0-1)

        Returns:
            LLMResponse with text, model, provider, and cost
        """
        pass

    @abstractmethod
    async def acomplete(
        self,
        messages: List[Message],
        max_tokens: int = 1000,
        temperature: float = 0.5,
    ) -> LLMResponse:
        """Async version of complete"""
        pass


class ClaudeLLMProvider(BaseLLMProvider):
    """Claude API provider (cost-optimized, default)"""

    def __init__(self, api_key: str, model: str = "claude-3-sonnet-20240229"):
        try:
            import anthropic
            self.client = anthropic.Anthropic(api_key=api_key)
        except ImportError:
            raise ImportError("anthropic package required. Install: pip install anthropic")

        self.model = model
        self.provider = LLMProvider.CLAUDE

        # Pricing (as of June 2026)
        self.input_price = 0.000003  # $3 per 1M input tokens
        self.output_price = 0.000015  # $15 per 1M output tokens

    def complete(
        self,
        messages: List[Message],
        max_tokens: int = 1000,
        temperature: float = 0.5,
    ) -> LLMResponse:
        """Call Claude API"""
        try:
            # Convert messages to Claude format
            formatted_messages = [m.to_claude_format() for m in messages]

            response = self.client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                temperature=temperature,
                messages=formatted_messages,
            )

            text = response.content[0].text

            # Extract token usage
            input_tokens = response.usage.input_tokens
            output_tokens = response.usage.output_tokens

            # Calculate cost
            input_cost = (input_tokens / 1_000_000) * self.input_price
            output_cost = (output_tokens / 1_000_000) * self.output_price
            total_cost = input_cost + output_cost

            logger.info(
                f"Claude API call: {input_tokens} input, {output_tokens} output, "
                f"cost: ${total_cost:.6f}"
            )

            return LLMResponse(
                text=text,
                model=self.model,
                provider=self.provider,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost=total_cost,
            )

        except Exception as e:
            logger.error(f"Claude API error: {str(e)}")
            raise

    async def acomplete(
        self,
        messages: List[Message],
        max_tokens: int = 1000,
        temperature: float = 0.5,
    ) -> LLMResponse:
        """Async Claude API call"""
        try:
            import anthropic

            # Use async client
            async_client = anthropic.AsyncAnthropic(api_key=self.client.api_key)

            formatted_messages = [m.to_claude_format() for m in messages]

            response = await async_client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                temperature=temperature,
                messages=formatted_messages,
            )

            text = response.content[0].text
            input_tokens = response.usage.input_tokens
            output_tokens = response.usage.output_tokens

            input_cost = (input_tokens / 1_000_000) * self.input_price
            output_cost = (output_tokens / 1_000_000) * self.output_price
            total_cost = input_cost + output_cost

            return LLMResponse(
                text=text,
                model=self.model,
                provider=self.provider,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost=total_cost,
            )

        except Exception as e:
            logger.error(f"Claude async API error: {str(e)}")
            raise


class OpenAILLMProvider(BaseLLMProvider):
    """OpenAI-compatible provider.

    Drives OpenAI (GPT-4/3.5) and, via `base_url`, any OpenAI-compatible server
    such as a local Ollama instance (http://localhost:11434/v1). For local
    backends pass `free=True` so cost is reported as $0.
    """

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4",
        base_url: Optional[str] = None,
        provider: LLMProvider = LLMProvider.OPENAI,
        free: bool = False,
    ):
        try:
            import openai
            # base_url=None falls back to OpenAI's default endpoint.
            self.client = openai.OpenAI(api_key=api_key or "not-needed", base_url=base_url)
        except ImportError:
            raise ImportError("openai package required. Install: pip install openai")

        self.model = model
        self.provider = provider
        self.base_url = base_url

        # Pricing (as of June 2026)
        if free:
            self.input_price = 0.0  # local model — no API cost
            self.output_price = 0.0
        elif "gpt-4" in model:
            self.input_price = 0.00003  # $30 per 1M input tokens
            self.output_price = 0.00006  # $60 per 1M output tokens
        elif "gpt-3.5" in model:
            self.input_price = 0.0000005  # $0.50 per 1M input tokens
            self.output_price = 0.0000015  # $1.50 per 1M output tokens
        else:
            self.input_price = 0.00003
            self.output_price = 0.00006

    def complete(
        self,
        messages: List[Message],
        max_tokens: int = 1000,
        temperature: float = 0.5,
    ) -> LLMResponse:
        """Call OpenAI API"""
        try:
            formatted_messages = [m.to_openai_format() for m in messages]

            response = self.client.chat.completions.create(
                model=self.model,
                max_tokens=max_tokens,
                temperature=temperature,
                messages=formatted_messages,
            )

            text = response.choices[0].message.content

            # Extract token usage
            input_tokens = response.usage.prompt_tokens
            output_tokens = response.usage.completion_tokens

            # Calculate cost
            input_cost = (input_tokens / 1_000_000) * self.input_price
            output_cost = (output_tokens / 1_000_000) * self.output_price
            total_cost = input_cost + output_cost

            logger.info(
                f"OpenAI API call ({self.model}): {input_tokens} input, "
                f"{output_tokens} output, cost: ${total_cost:.6f}"
            )

            return LLMResponse(
                text=text,
                model=self.model,
                provider=self.provider,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost=total_cost,
            )

        except Exception as e:
            logger.error(f"OpenAI API error: {str(e)}")
            raise

    async def acomplete(
        self,
        messages: List[Message],
        max_tokens: int = 1000,
        temperature: float = 0.5,
    ) -> LLMResponse:
        """Async OpenAI API call"""
        try:
            import openai

            async_client = openai.AsyncOpenAI(api_key=self.client.api_key, base_url=self.base_url)
            formatted_messages = [m.to_openai_format() for m in messages]

            response = await async_client.chat.completions.create(
                model=self.model,
                max_tokens=max_tokens,
                temperature=temperature,
                messages=formatted_messages,
            )

            text = response.choices[0].message.content
            input_tokens = response.usage.prompt_tokens
            output_tokens = response.usage.completion_tokens

            input_cost = (input_tokens / 1_000_000) * self.input_price
            output_cost = (output_tokens / 1_000_000) * self.output_price
            total_cost = input_cost + output_cost

            return LLMResponse(
                text=text,
                model=self.model,
                provider=self.provider,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost=total_cost,
            )

        except Exception as e:
            logger.error(f"OpenAI async API error: {str(e)}")
            raise


class BedrockLLMProvider(BaseLLMProvider):
    """AWS Bedrock provider (Claude, Llama, etc via AWS)"""

    def __init__(
        self,
        region: str = "us-east-1",
        model: str = "anthropic.claude-3-sonnet-20240229-v1:0",
    ):
        try:
            import boto3
            self.client = boto3.client("bedrock-runtime", region_name=region)
        except ImportError:
            raise ImportError("boto3 package required. Install: pip install boto3")

        self.model = model
        self.provider = LLMProvider.BEDROCK
        self.region = region

        # Bedrock pricing varies by model
        # Assuming Claude model
        self.input_price = 0.000003
        self.output_price = 0.000015

    def complete(
        self,
        messages: List[Message],
        max_tokens: int = 1000,
        temperature: float = 0.5,
    ) -> LLMResponse:
        """Call Bedrock API"""
        try:
            formatted_messages = [m.to_bedrock_format() for m in messages]

            # Bedrock request format
            request_body = {
                "anthropic_version": "bedrock-2023-06-01",
                "max_tokens": max_tokens,
                "temperature": temperature,
                "messages": formatted_messages,
            }

            response = self.client.invoke_model(
                modelId=self.model,
                body=str(request_body).encode("utf-8"),
            )

            # Parse response
            import json
            response_body = json.loads(response["body"].read())

            text = response_body["content"][0]["text"]

            # Extract token usage (Bedrock returns usage info)
            usage = response_body.get("usage", {})
            input_tokens = usage.get("input_tokens", 0)
            output_tokens = usage.get("output_tokens", 0)

            # Calculate cost
            input_cost = (input_tokens / 1_000_000) * self.input_price
            output_cost = (output_tokens / 1_000_000) * self.output_price
            total_cost = input_cost + output_cost

            logger.info(
                f"Bedrock API call ({self.model}): {input_tokens} input, "
                f"{output_tokens} output, cost: ${total_cost:.6f}"
            )

            return LLMResponse(
                text=text,
                model=self.model,
                provider=self.provider,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost=total_cost,
            )

        except Exception as e:
            logger.error(f"Bedrock API error: {str(e)}")
            raise

    async def acomplete(
        self,
        messages: List[Message],
        max_tokens: int = 1000,
        temperature: float = 0.5,
    ) -> LLMResponse:
        """Async Bedrock call (uses thread pool)"""
        # Bedrock doesn't have native async, so we use thread pool
        import asyncio
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None,
            self.complete,
            messages,
            max_tokens,
            temperature,
        )


class LLMFactory:
    """Factory for creating LLM providers"""

    _providers = {
        LLMProvider.CLAUDE: ClaudeLLMProvider,
        LLMProvider.OPENAI: OpenAILLMProvider,
        LLMProvider.BEDROCK: BedrockLLMProvider,
        LLMProvider.OLLAMA: OpenAILLMProvider,  # OpenAI-compatible
    }

    @classmethod
    def create(
        cls,
        provider: str,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        **kwargs,
    ) -> BaseLLMProvider:
        """
        Create an LLM provider instance.

        Args:
            provider: Provider name ("claude", "openai", "bedrock")
            api_key: API key (not needed for Bedrock)
            model: Model name
            **kwargs: Additional provider-specific arguments

        Returns:
            Initialized provider instance
        """
        provider_enum = LLMProvider(provider.lower())

        if provider_enum == LLMProvider.CLAUDE:
            return ClaudeLLMProvider(api_key=api_key, model=model or "claude-3-sonnet-20240229")

        elif provider_enum == LLMProvider.OPENAI:
            return OpenAILLMProvider(api_key=api_key, model=model or "gpt-4")

        elif provider_enum == LLMProvider.OLLAMA:
            # Local models via Ollama's OpenAI-compatible endpoint — no API cost.
            return OpenAILLMProvider(
                api_key=api_key or "ollama",
                model=model or "llama3.1",
                base_url=kwargs.get("base_url") or "http://localhost:11434/v1",
                provider=LLMProvider.OLLAMA,
                free=True,
            )

        elif provider_enum == LLMProvider.BEDROCK:
            return BedrockLLMProvider(
                region=kwargs.get("region", "us-east-1"),
                model=model or "anthropic.claude-3-sonnet-20240229-v1:0",
            )

        else:
            raise ValueError(f"Unknown provider: {provider}")

    @classmethod
    def create_from_config(cls, config) -> BaseLLMProvider:
        """Create provider from settings/config"""
        return cls.create(
            provider=config.LLM_PROVIDER,
            api_key=config.LLM_API_KEY,
            model=config.LLM_MODEL,
            base_url=getattr(config, "LLM_BASE_URL", None),
            region=getattr(config, "BEDROCK_REGION", "us-east-1"),
        )
