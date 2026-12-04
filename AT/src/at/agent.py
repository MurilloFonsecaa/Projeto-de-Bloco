"""Laço de conversa: modelo -> ferramentas -> modelo, com confirmação de ações."""
import json
from datetime import date

from openai import AsyncOpenAI

from . import tools

MAX_ITERACOES = 8


def prompt_sistema() -> str:
    return (
        "Você é um assistente financeiro do sistema Nexo. Responda em português.\n"
        f"Data de hoje: {date.today().isoformat()}. Use datas no formato AAAA-MM-DD.\n"
        "Regras:\n"
        "- Se a pergunta for ambígua (período, categoria, qual conta), pergunte antes de agir.\n"
        "- Nunca invente IDs: obtenha-os com as ferramentas de busca.\n"
        "- Use os valores total_valor e quantidade das ferramentas; não some de cabeça.\n"
        f"- Categorias válidas: {', '.join(tools.CATEGORIAS)}.\n"
    )


def _confirmar(nome: str, args: dict) -> bool:
    print(f"\n⚠ Ação solicitada: {nome}")
    for k, v in args.items():
        print(f"   {k}: {v}")
    return input("Confirmar? (s/n) ").strip().lower() == "s"


async def responder(client: AsyncOpenAI, modelo: str, historico: list[dict]) -> str:
    """Processa uma pergunta (já adicionada ao histórico) e devolve a resposta final."""
    for _ in range(MAX_ITERACOES):
        resp = await client.chat.completions.create(
            model=modelo, messages=historico, tools=tools.schemas()
        )
        msg = resp.choices[0].message
        historico.append(msg.model_dump(exclude_none=True))

        if not msg.tool_calls:
            return msg.content or ""

        for chamada in msg.tool_calls:
            nome = chamada.function.name
            try:
                args = json.loads(chamada.function.arguments or "{}")
            except json.JSONDecodeError:
                resultado = {"erro": "argumentos_invalidos",
                             "detalhe": chamada.function.arguments}
            else:
                ferramenta = tools.FERRAMENTAS.get(nome)
                erro_validacao = tools.validar(nome, args)
                if erro_validacao:  # não pede confirmação de algo que seria rejeitado
                    resultado = erro_validacao
                elif ferramenta and ferramenta["requer_confirmacao"] and not _confirmar(nome, args):
                    resultado = "usuário recusou"
                else:
                    resultado = await tools.executar(nome, args)
            historico.append({
                "role": "tool", "tool_call_id": chamada.id,
                "content": json.dumps(resultado, ensure_ascii=False),
            })

    return "Não consegui concluir dentro do limite de iterações. Tente reformular a pergunta."


async def conversar(client: AsyncOpenAI, modelo: str) -> None:
    historico = [{"role": "system", "content": prompt_sistema()}]
    print("Agente Nexo — digite 'sair' para encerrar.")
    while True:
        pergunta = input("\nVocê: ").strip()
        if pergunta.lower() in ("sair", "exit", "quit"):
            break
        if not pergunta:
            continue
        historico.append({"role": "user", "content": pergunta})
        print("\nAgente:", await responder(client, modelo, historico))
