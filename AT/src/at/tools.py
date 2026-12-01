"""Ferramentas do agente, alinhadas à API do backend Nexo (/api/v1)."""
from datetime import date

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


def _erro(resp) -> bool:
    return isinstance(resp, dict) and "erro" in resp


async def _listar(caminho: str, params: dict, limite):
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
    return {
        "quantidade": len(itens),
        "total_valor": round(sum(float(i.get("valor", 0)) for i in itens), 2),
        "itens": itens[:limite],
        "truncado": len(itens) > limite,
    }


# ---------- consultas ----------
async def resumo_financeiro(data_inicio=None, data_fim=None):
    return await nexo.get("/relatorios/financeiro/resumo",
                          {"dataInicio": data_inicio, "dataFim": data_fim})


async def despesas_por_categoria(data_inicio=None, data_fim=None):
    return await nexo.get("/relatorios/financeiro/despesas-por-categoria",
                          {"dataInicio": data_inicio, "dataFim": data_fim})


async def maiores_despesas(data_inicio=None, data_fim=None, limite=5):
    limite = max(1, min(int(limite or 5), LIMITE_PAGINA))
    return await nexo.get("/relatorios/financeiro/maiores-despesas",
                          {"dataInicio": data_inicio, "dataFim": data_fim, "limite": limite})


async def buscar_lancamentos(data_inicio=None, data_fim=None, categoria=None, tipo=None,
                             valor_minimo=None, valor_maximo=None, limite=LIMITE_PAGINA):
    return await _listar("/lancamentos", {
        "dataInicio": data_inicio, "dataFim": data_fim, "categoria": categoria,
        "tipo": tipo, "valorMinimo": valor_minimo, "valorMaximo": valor_maximo,
    }, limite)


async def buscar_contas(tipo=None, status=None, parceiro_id=None,
                        vencimento_inicio=None, vencimento_fim=None, limite=LIMITE_PAGINA):
    return await _listar("/contas", {
        "tipo": tipo, "status": status, "parceiroId": parceiro_id,
        "vencimentoInicio": vencimento_inicio, "vencimentoFim": vencimento_fim,
    }, limite)


# ---------- ações (exigem confirmação do usuário) ----------
async def criar_lancamento(descricao, valor, tipo, categoria, data_lancamento, observacao=None):
    return await nexo.post("/lancamentos", {
        "descricao": descricao, "valor": valor, "tipo": tipo, "categoria": categoria,
        "dataLancamento": data_lancamento, "observacao": observacao,
    })


async def liquidar_conta(conta_id, data_pagamento=None):
    # O backend exige a data e rejeita datas futuras; padrão = hoje
    return await nexo.post(f"/contas/{conta_id}/liquidacao",
                           {"dataPagamento": data_pagamento or date.today().isoformat()})


def _schema(nome, descricao, props, obrigatorios=()):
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
        "schema": _schema(
            "liquidar_conta",
            "Liquida uma conta PENDENTE (gera o lançamento correspondente). "
            "O conta_id deve vir de buscar_contas. Data não pode ser futura; padrão = hoje.",
            {"conta_id": {"type": "integer"}, "data_pagamento": _DATA}, ["conta_id"]),
    },
}


def schemas():
    return [f["schema"] for f in FERRAMENTAS.values()]


async def executar(nome, args):
    ferramenta = FERRAMENTAS.get(nome)
    if not ferramenta:
        return {"erro": "ferramenta_desconhecida", "detalhe": nome}
    try:
        return await ferramenta["funcao"](**args)
    except (TypeError, ValueError) as e:  # argumentos inválidos vindos do modelo
        return {"erro": "argumentos_invalidos", "detalhe": str(e)}
