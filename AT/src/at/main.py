import os, asyncio
from dotenv import load_dotenv
from openai import AsyncOpenAI
from agents import (
    Agent,
    Runner,
    OpenAIChatCompletionsModel,
    set_tracing_disabled,
)

from .agent import conversar

load_dotenv()
set_tracing_disabled(True)  # sem tracing para a OpenAI


async def _executar() -> None:
    client = AsyncOpenAI(
        api_key=os.environ["OPENROUTER_API_KEY"],
        base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
    )
    await conversar(client, os.environ["OPENROUTER_DEFAULT_MODEL"])


def main() -> None:
    asyncio.run(_executar())


if __name__ == "__main__":
    main()
