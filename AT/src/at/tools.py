"""Ferramentas do agente, alinhadas à API do backend Nexo (/api/v1)."""
from collections.abc import Callable
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from . import nexo

LIMITE_PAGINA = 50     # máximo de itens que o modelo recebe por consulta
_TAM_PAGINA_HTTP = 100  # tamanho das páginas pedidas ao backend
_MAX_PAGINAS = 20       # trava de segurança ao somar todas as páginas

# Categorias existentes na base de exemplo do Nexo (o backend aceita texto livre)
CATEGORIAS = [
    "Consultoria", "Projetos", "Treinamentos", "Suporte",  # receitas
    "Infraestrutura", "Utilidades", "Comunicação", "Material de escritório",
    "Software", "Transporte", "Viagens", "Alimentação",
    "Serviços profissionais", "Marketing", "Manutenção",  # despesas
]

_DATA = {"type": "string", "description": "Formato AAAA-MM-DD"}


def _erro(resp: Any) -> bool:
    return isinstance(resp, dict) and "erro" in resp


def _decimal(valor: Any) -> Decimal:
    """Converte via str() para não herdar a imprecisão binária do float."""
    return Decimal(str(valor))


async def _listar(caminho: str, params: dict, limite: int | None) -> dict:
    """Percorre as páginas do backend; soma tudo em Python e devolve só `limite` itens."""
    limite = max(1, min(int(limite or LIMITE_PAGINA), LIMITE_PAGINA))
    itens, pagina = [], 0
    while pagina < _MAX_PAGINAS:
        resp = await nexo.get(caminho, {**params, "page": pagina, "size": _TAM_PAGINA_HTTP})
        if _erro(resp):
            return resp
        itens += resp.get("content", [])
        if resp.get("last", True):
            break
        pagina += 1
    total = sum((_decimal(i.get("valor", 0)) for i in itens), Decimal("0"))
    return {
        "quantidade": len(itens),
        "total_valor": float(total.quantize(Decimal("0.01"))),
        "itens": itens[:limite],
        "truncado": len(itens) > limite,
    }


# ---------- consultas ----------
async def resumo_financeiro(data_inicio: str | None = None,
                            data_fim: str | None = None) -> Any:
    return await nexo.get("/relatorios/financeiro/resumo",
                          {"dataInicio": data_inicio, "dataFim": data_fim})


async def despesas_por_categoria(data_inicio: str | None = None,
                                 data_fim: str | None = None) -> Any:
    return await nexo.get("/relatorios/financeiro/despesas-por-categoria",
                          {"dataInicio": data_inicio, "dataFim": data_fim})


async def maiores_despesas(data_inicio: str | None = None, data_fim: str | None = None,
                           limite: int = 5) -> Any:
    limite = max(1, min(int(limite or 5), LIMITE_PAGINA))
    return await nexo.get("/relatorios/financeiro/maiores-despesas",
                          {"dataInicio": data_inicio, "dataFim": data_fim, "limite": limite})


async def buscar_lancamentos(data_inicio: str | None = None, data_fim: str | None = None,
                             categoria: str | None = None, tipo: str | None = None,
                             valor_minimo: float | None = None,
                             valor_maximo: float | None = None,
                             limite: int = LIMITE_PAGINA) -> dict:
    return await _listar("/lancamentos", {
        "dataInicio": data_inicio, "dataFim": data_fim, "categoria": categoria,
        "tipo": tipo, "valorMinimo": valor_minimo, "valorMaximo": valor_maximo,
    }, limite)


async def buscar_contas(tipo: str | None = None, status: str | None = None,
                        parceiro_id: int | None = None,
                        vencimento_inicio: str | None = None,
                        vencimento_fim: str | None = None,
                        limite: int = LIMITE_PAGINA) -> dict:
    return await _listar("/contas", {
        "tipo": tipo, "status": status, "parceiroId": parceiro_id,
        "vencimentoInicio": vencimento_inicio, "vencimentoFim": vencimento_fim,
    }, limite)


# ---------- validação local (a API continua sendo a validação autoritativa) ----------
TIPOS_LANCAMENTO = ("RECEITA", "DESPESA")


def _texto_obrigatorio(valor: Any, campo: str) -> str:
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"{campo}: texto obrigatório")
    return valor.strip()


def _valor_positivo(valor: Any) -> Decimal:
    if isinstance(valor, bool):
        raise ValueError("valor: número obrigatório")
    try:
        d = _decimal(valor)
    except InvalidOperation:
        raise ValueError("valor: número obrigatório") from None
    if not d.is_finite() or d <= 0:
        raise ValueError("valor: deve ser maior que zero")
    if d.as_tuple().exponent < -2:
        raise ValueError("valor: no máximo 2 casas decimais")
    return d


def _data_valida(valor: Any, campo: str, permitir_futura: bool = True) -> date:
    try:
        if not isinstance(valor, str) or len(valor) != 10:
            raise ValueError
        d = date.fromisoformat(valor)
    except ValueError:
        raise ValueError(f"{campo}: use uma data real no formato AAAA-MM-DD") from None
    if not permitir_futura and d > date.today():
        raise ValueError(f"{campo}: não pode ser futura")
    return d


def _validar_criar_lancamento(descricao: str, valor: float, tipo: str, categoria: str,
                              data_lancamento: str, observacao: str | None = None) -> None:
    _texto_obrigatorio(descricao, "descricao")
    _texto_obrigatorio(categoria, "categoria")  # texto livre: o backend aceita outras
    _valor_positivo(valor)
    if tipo not in TIPOS_LANCAMENTO:
        raise ValueError(f"tipo: use um de {', '.join(TIPOS_LANCAMENTO)}")
    _data_valida(data_lancamento, "data_lancamento")
    if observacao is not None and not isinstance(observacao, str):
        raise ValueError("observacao: deve ser texto")


def _validar_liquidar_conta(conta_id: int, data_pagamento: str | None = None) -> None:
    if isinstance(conta_id, bool) or not isinstance(conta_id, int) or conta_id <= 0:
        raise ValueError("conta_id: inteiro positivo obrigatório")
    if data_pagamento is not None:
        _data_valida(data_pagamento, "data_pagamento", permitir_futura=False)


# ---------- ações (exigem confirmação do usuário) ----------
async def criar_lancamento(descricao: str, valor: float, tipo: str, categoria: str,
                           data_lancamento: str, observacao: str | None = None) -> Any:
    _validar_criar_lancamento(descricao, valor, tipo, categoria, data_lancamento, observacao)
    return await nexo.post("/lancamentos", {
        "descricao": descricao.strip(), "valor": valor, "tipo": tipo,
        "categoria": categoria.strip(), "dataLancamento": data_lancamento,
        "observacao": observacao,
    })


async def liquidar_conta(conta_id: int, data_pagamento: str | None = None) -> Any:
    _validar_liquidar_conta(conta_id, data_pagamento)
    # O backend exige a data e rejeita datas futuras; padrão = hoje
    return await nexo.post(f"/contas/{conta_id}/liquidacao",
                           {"dataPagamento": data_pagamento or date.today().isoformat()})


def _schema(nome: str, descricao: str, props: dict, obrigatorios: tuple | list = ()) -> dict:
    return {"type": "function", "function": {
        "name": nome, "description": descricao,
        "parameters": {"type": "object", "properties": props,
                       "required": list(obrigatorios)},
    }}


_PERIODO = {"data_inicio": _DATA, "data_fim": _DATA}
_LIMITE = {"limite": {"type": "integer", "description": f"Itens a devolver (máx. {LIMITE_PAGINA})"}}
_TIPO_LANC = {"type": "string", "enum": ["RECEITA", "DESPESA"]}

FERRAMENTAS = {
    "resumo_financeiro": {
        "funcao": resumo_financeiro, "requer_confirmacao": False,
        "schema": _schema("resumo_financeiro",
                          "Receitas, despesas, saldo e variação de despesas de um período.",
                          _PERIODO),
    },
    "despesas_por_categoria": {
        "funcao": despesas_por_categoria, "requer_confirmacao": False,
        "schema": _schema("despesas_por_categoria",
                          "Total de despesas agrupado por categoria.", _PERIODO),
    },
    "maiores_despesas": {
        "funcao": maiores_despesas, "requer_confirmacao": False,
        "schema": _schema("maiores_despesas", "Maiores despesas do período.",
                          {**_PERIODO, "limite": {"type": "integer"}}),
    },
    "buscar_lancamentos": {
        "funcao": buscar_lancamentos, "requer_confirmacao": False,
        "schema": _schema(
            "buscar_lancamentos",
            "Lista lançamentos com filtros. Devolve quantidade e total_valor de TODOS os "
            "resultados, mais uma amostra (itens).",
            {**_PERIODO, "categoria": {"type": "string"}, "tipo": _TIPO_LANC,
             "valor_minimo": {"type": "number"}, "valor_maximo": {"type": "number"}, **_LIMITE}),
    },
    "buscar_contas": {
        "funcao": buscar_contas, "requer_confirmacao": False,
        "schema": _schema(
            "buscar_contas",
            "Lista contas a pagar/receber. Devolve quantidade e total_valor de TODOS os "
            "resultados, mais uma amostra (itens). Use para obter o id de uma conta.",
            {"tipo": {"type": "string", "enum": ["PAGAR", "RECEBER"]},
             "status": {"type": "string", "enum": ["PENDENTE", "PAGA", "VENCIDA", "CANCELADA"]},
             "parceiro_id": {"type": "integer"},
             "vencimento_inicio": _DATA, "vencimento_fim": _DATA, **_LIMITE}),
    },
    "criar_lancamento": {
        "funcao": criar_lancamento, "requer_confirmacao": True,
        "validador": _validar_criar_lancamento,
        "schema": _schema(
            "criar_lancamento", "Cria um novo lançamento.",
            {"descricao": {"type": "string"}, "valor": {"type": "number", "description": "> 0"},
             "tipo": _TIPO_LANC,
             "categoria": {"type": "string",
                           "description": "Preferir uma de: " + ", ".join(CATEGORIAS)},
             "data_lancamento": _DATA, "observacao": {"type": "string"}},
            ["descricao", "valor", "tipo", "categoria", "data_lancamento"]),
    },
    "liquidar_conta": {
        "funcao": liquidar_conta, "requer_confirmacao": True,
        "validador": _validar_liquidar_conta,
        "schema": _schema(
            "liquidar_conta",
            "Liquida uma conta PENDENTE (gera o lançamento correspondente). "
            "O conta_id deve vir de buscar_contas. Data não pode ser futura; padrão = hoje.",
            {"conta_id": {"type": "integer"}, "data_pagamento": _DATA}, ["conta_id"]),
    },
}


def schemas() -> list[dict]:
    return [f["schema"] for f in FERRAMENTAS.values()]


def validar(nome: str, args: dict) -> dict | None:
    """Valida os argumentos de ações que gravam, ANTES de pedir confirmação ao usuário.

    Devolve um dict de erro, ou None se estiver tudo certo (ou se não houver validador).
    """
    ferramenta = FERRAMENTAS.get(nome)
    validador: Callable[..., None] | None = ferramenta.get("validador") if ferramenta else None
    if validador is None:
        return None
    try:
        validador(**args)
    except (TypeError, ValueError) as e:
        return {"erro": "argumentos_invalidos", "detalhe": str(e)}
    return None


async def executar(nome: str, args: dict) -> Any:
    ferramenta = FERRAMENTAS.get(nome)
    if not ferramenta:
        return {"erro": "ferramenta_desconhecida", "detalhe": nome}
    try:
        return await ferramenta["funcao"](**args)
    except (TypeError, ValueError) as e:  # argumentos inválidos vindos do modelo
        return {"erro": "argumentos_invalidos", "detalhe": str(e)}
