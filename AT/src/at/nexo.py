"""Cliente HTTP do backend Nexo. Erros voltam como {"erro": ..., "detalhe": ...}."""
import os
from typing import Any

import httpx

TIMEOUT = 10.0


def _base_url() -> str:
    # Lido a cada chamada, depois do load_dotenv() do main.py
    return os.getenv("NEXO_URL", "http://localhost:8080/api/v1").rstrip("/")


async def _requisicao(metodo: str, caminho: str, params: dict | None = None,
                      corpo: dict | None = None) -> Any:
    try:
        async with httpx.AsyncClient(base_url=_base_url(), timeout=TIMEOUT) as c:
            r = await c.request(metodo, caminho, params=params, json=corpo)
    except httpx.TimeoutException:
        return {"erro": "timeout", "detalhe": f"Backend não respondeu em {TIMEOUT}s"}
    except httpx.HTTPError as e:
        return {"erro": "conexao", "detalhe": str(e)}

    if r.status_code >= 400:
        try:
            detalhe = r.json()
        except ValueError:
            detalhe = r.text
        return {"erro": f"http_{r.status_code}", "detalhe": detalhe}

    if not r.content:
        return {"ok": True}
    try:
        return r.json()
    except ValueError:
        return {"erro": "resposta_invalida", "detalhe": r.text[:200]}


async def get(caminho: str, params: dict | None = None) -> Any:
    # Remove parâmetros vazios para não enviar "?categoria=None"
    params = {k: v for k, v in (params or {}).items() if v not in (None, "")}
    return await _requisicao("GET", caminho, params=params)


async def post(caminho: str, corpo: dict | None = None) -> Any:
    return await _requisicao("POST", caminho, corpo=corpo or {})


async def patch(caminho: str, corpo: dict | None = None) -> Any:
    return await _requisicao("PATCH", caminho, corpo=corpo or {})
