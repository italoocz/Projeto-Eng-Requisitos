"use strict";

// ==========================================
// LOCAHUB - FRONT-END COM API PYTHON
// ==========================================

let data = {
    properties: [],
    tenants: [],
    contracts: [],
    payments: [],
    tickets: []
};

let activePage = "dashboard";
let filter = "";
let editingId = null;
let editingKind = null;
let carregando = false;
let mesFinanceiro = null;
let ultimaAtualizacaoDia = null;

const $ = seletor => document.querySelector(seletor);

const paginas = {
    dashboard: "Visão geral",
    imoveis: "Imóveis",
    inquilinos: "Inquilinos",
    contratos: "Contratos",
    financeiro: "Financeiro",
    manutencao: "Manutenção",
    relatorios: "Relatórios",
    configuracoes: "Configurações"
};


// ==========================================
// FUNÇÕES AUXILIARES
// ==========================================

function esc(valor) {
    return String(valor ?? "").replace(/[&<>"']/g, c => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    }[c]));
}

function brl(valor) {
    return Number(valor || 0).toLocaleString("pt-BR", {
        style: "currency",
        currency: "BRL"
    });
}

function dataBR(valor) {
    if (!valor) return "—";

    return new Date(
        valor + "T12:00:00"
    ).toLocaleDateString("pt-BR");
}

function hojeISO() {
    const agora = new Date();

    const ano = agora.getFullYear();
    const mes = String(agora.getMonth() + 1).padStart(2, "0");
    const dia = String(agora.getDate()).padStart(2, "0");

    return `${ano}-${mes}-${dia}`;
}

function encontrar(tipo, id) {
    return data[tipo].find(item => item.id === id);
}

function nomeImovel(id) {
    return encontrar("properties", id)?.title ||
        "Imóvel não encontrado";
}

function nomeInquilino(id) {
    return encontrar("tenants", id)?.name ||
        "Inquilino não encontrado";
}

function nomeContrato(id) {
    const contrato = encontrar("contracts", id);

    if (!contrato) return "Contrato não encontrado";

    return (
        nomeImovel(contrato.propertyId) +
        " — " +
        nomeInquilino(contrato.tenantId)
    );
}

function mostrarMensagem(mensagem) {
    const elemento = $("#toast");

    elemento.textContent = mensagem;
    elemento.classList.add("show");

    clearTimeout(mostrarMensagem.timer);

    mostrarMensagem.timer = setTimeout(() => {
        elemento.classList.remove("show");
    }, 3000);
}

function badge(valor) {
    const verdes = [
        "Disponível", "Alugado", "Ativo",
        "Pago", "Concluído", "Baixa"
    ];

    const amarelos = [
        "Pendente", "Manutenção",
        "Em andamento", "Média"
    ];

    const vermelhos = ["Atrasado", "Alta"];

    let classe = "blue";

    if (verdes.includes(valor)) classe = "green";
    if (amarelos.includes(valor)) classe = "yellow";
    if (vermelhos.includes(valor)) classe = "red";

    return `<span class="pill ${classe}">${esc(valor)}</span>`;
}

function principal(titulo, subtitulo = "") {
    return `
        <div class="cell-main">${esc(titulo)}</div>
        ${subtitulo
            ? `<div class="cell-sub">${esc(subtitulo)}</div>`
            : ""}
    `;
}


// ==========================================
// CONFIGURAÇÃO DOS FORMULÁRIOS
// ==========================================

const campo = (
    name,
    label,
    type = "text",
    options = null
) => ({
    name, label, type, options
});

const formularios = {

    properties: {
        titulo: "Imóvel",

        campos: [
            campo("title", "Nome do imóvel"),
            campo("address", "Endereço"),

            campo("type", "Tipo", "select", [
                "Residencial", "Comercial"
            ]),

            campo("owner", "Proprietário"),
            campo("rent", "Aluguel (R$)", "number"),

            campo("status", "Condição (ocupação automática)", "select", [
                "Disponível", "Manutenção"
            ])
        ],

        padrao: {
            type: "Residencial",
            status: "Disponível"
        }
    },

    tenants: {
        titulo: "Inquilino",

        campos: [
            campo("name", "Nome / Razão social"),
            campo("email", "E-mail", "email"),
            campo("phone", "Telefone"),
            campo("doc", "CPF / CNPJ"),
            campo("propertyId", "Imóvel vinculado", "property")
        ]
    },

    contracts: {
        titulo: "Contrato",

        campos: [
            campo("propertyId", "Imóvel", "property"),
            campo("tenantId", "Inquilino", "tenant"),
            campo("start", "Data inicial", "date"),
            campo("end", "Data final", "date"),
            campo("rent", "Aluguel (R$)", "number"),

            campo("status", "Status", "select", [
                "Ativo", "Pendente", "Encerrado"
            ])
        ],

        padrao: {
            status: "Pendente"
        }
    },

    payments: {
        titulo: "Pagamento",

        campos: [
            campo("contractId", "Contrato", "contract"),
            campo("due", "Vencimento", "date"),
            campo("amount", "Valor (R$)", "number"),

            campo("status", "Pagamento (atraso automático)", "select", [
                "Pago", "Pendente"
            ])
        ],

        padrao: {
            status: "Pendente"
        }
    },

    tickets: {
        titulo: "Manutenção",

        campos: [
            campo("propertyId", "Imóvel", "property"),
            campo("title", "Descrição"),

            campo("priority", "Prioridade", "select", [
                "Baixa", "Média", "Alta"
            ]),

            campo("status", "Status", "select", [
                "Aberto", "Em andamento", "Concluído"
            ]),

            campo("date", "Data", "date")
        ],

        padrao: {
            priority: "Média",
            status: "Aberto"
        }
    }
};


// ==========================================
// CABEÇALHO E COMPONENTES
// ==========================================

function cabecalho(titulo, subtitulo, tipo = null) {
    return `
        <div class="page-head">

            <div>
                <h1>${esc(titulo)}</h1>
                <p>${esc(subtitulo)}</p>
            </div>

            ${tipo ? `
                <button class="btn primary"
                        data-add="${tipo}">
                    ＋ Novo cadastro
                </button>
            ` : ""}

        </div>
    `;
}

function painel(titulo, conteudo) {
    return `
        <section class="panel">

            <div class="panel-header">
                <h2>${esc(titulo)}</h2>
            </div>

            ${conteudo}

        </section>
    `;
}

function indicador(titulo, valor, descricao, icone = "▦") {
    return `
        <div class="card">

            <span class="card-icon">${icone}</span>

            <div class="card-label">
                ${esc(titulo)}
            </div>

            <div class="card-number">
                ${esc(valor)}
            </div>

            <div class="card-meta">
                ${esc(descricao)}
            </div>

        </div>
    `;
}

function botoes(tipo, id) {
    return `
        <div class="actions">

            <button class="btn small secondary"
                    data-edit="${tipo}"
                    data-id="${esc(id)}">
                Editar
            </button>

            <button class="btn small danger"
                    data-delete="${tipo}"
                    data-id="${esc(id)}">
                Excluir
            </button>

        </div>
    `;
}


// ==========================================
// TABELAS
// ==========================================

function tabela(tipo, colunas, itens = data[tipo]) {

    const registros = itens.filter(registro => {

        const texto = [
            ...Object.values(registro),
            ...colunas.map(coluna => coluna.render(registro))
        ].join(" ").replace(/<[^>]*>/g, "").toLowerCase();

        return texto.includes(filter.toLowerCase());
    });

    return `
        <section class="panel">

            <div class="panel-header toolbar">

                <input
                    id="searchInput"
                    class="search"
                    placeholder="Pesquisar..."
                    aria-label="Pesquisar registros"
                    value="${esc(filter)}"
                >

                <span class="muted">
                    ${registros.length} registro(s)
                </span>

            </div>

            <div class="table-wrap">

                <table>

                    <thead>

                        <tr>

                            ${colunas.map(c => `
                                <th>${esc(c.name)}</th>
                            `).join("")}

                            <th>Ações</th>

                        </tr>

                    </thead>

                    <tbody>

                        ${registros.length
                            ? registros.map(registro => `

                                <tr>

                                    ${colunas.map(c => `
                                        <td>
                                            ${c.render(registro)}
                                        </td>
                                    `).join("")}

                                    <td>
                                        ${botoes(tipo, registro.id)}
                                    </td>

                                </tr>

                            `).join("")

                            : `

                                <tr>

                                    <td colspan="${colunas.length + 1}"
                                        class="empty">

                                        Nenhum registro encontrado.

                                    </td>

                                </tr>

                            `}

                    </tbody>

                </table>

            </div>

        </section>
    `;
}


// ==========================================
// TELA DE IMÓVEIS
// ==========================================

function paginaImoveis() {

    return cabecalho(
        "Imóveis",
        "Gerencie os imóveis cadastrados no PostgreSQL.",
        "properties"
    ) + tabela("properties", [

        {
            name: "Código",
            render: r => principal(r.codigo || "—")
        },

        {
            name: "Imóvel",
            render: r => principal(r.title, r.address)
        },

        {
            name: "Tipo",
            render: r => badge(r.type)
        },

        {
            name: "Proprietário",
            render: r => esc(r.owner)
        },

        {
            name: "Aluguel",
            render: r => brl(r.rent)
        },

        {
            name: "Status",
            render: r => badge(r.status)
        }

    ]);
}


// ==========================================
// TELA DE INQUILINOS
// ==========================================

function paginaInquilinos() {

    return cabecalho(
        "Inquilinos",
        "Cadastre e gerencie inquilinos.",
        "tenants"
    ) + tabela("tenants", [

        {
            name: "Nome",
            render: r => principal(r.name, r.email)
        },

        {
            name: "Telefone",
            render: r => esc(r.phone)
        },

        {
            name: "CPF / CNPJ",
            render: r => esc(r.doc)
        },

        {
            name: "Imóvel vinculado",
            render: r => esc(r.propertyId ? nomeImovel(r.propertyId) : "Não vinculado")
        }

    ]);
}


// ==========================================
// TELA DE CONTRATOS
// ==========================================

function paginaContratos() {

    return cabecalho(
        "Contratos",
        "Gerencie os contratos de locação.",
        "contracts"
    ) + tabela("contracts", [

        {
            name: "Imóvel",
            render: r => principal(nomeImovel(r.propertyId))
        },

        {
            name: "Inquilino",
            render: r => esc(nomeInquilino(r.tenantId))
        },

        {
            name: "Período",
            render: r => (
                dataBR(r.start) + " a " + dataBR(r.end)
            )
        },

        {
            name: "Aluguel",
            render: r => brl(r.rent)
        },

        {
            name: "Status",
            render: r => badge(r.status)
        }

    ]);
}


// ==========================================
// TELA FINANCEIRA
// ==========================================

function paginaFinanceiro() {

    const mes = mesFinanceiro || hojeISO().slice(0, 7);
    const pagamentosDoMes = data.payments.filter(p => p.due?.slice(0, 7) === mes);

    return cabecalho(
        "Financeiro",
        "Pagamentos com vencimento no mês selecionado.",
        "payments"
    ) + `
        <label class="field">
            <span>Mês de vencimento</span>
            <input type="month" id="mesFinanceiro" value="${esc(mes)}">
        </label>
    ` + tabela("payments", [

        {
            name: "Contrato",
            render: r => principal(nomeContrato(r.contractId))
        },

        {
            name: "Vencimento",
            render: r => dataBR(r.due)
        },

        {
            name: "Valor",
            render: r => brl(r.amount)
        },

        {
            name: "Status",
            render: r => badge(r.status)
        }

    ], pagamentosDoMes);
}


// ==========================================
// TELA DE MANUTENÇÃO
// ==========================================

function paginaManutencao() {

    return cabecalho(
        "Manutenção",
        "Gerencie as solicitações de manutenção.",
        "tickets"
    ) + tabela("tickets", [

        {
            name: "Solicitação",

            render: r => principal(
                r.title,
                nomeImovel(r.propertyId)
            )
        },

        {
            name: "Data",
            render: r => dataBR(r.date)
        },

        {
            name: "Prioridade",
            render: r => badge(r.priority)
        },

        {
            name: "Status",
            render: r => badge(r.status)
        }

    ]);
}


// ==========================================
// DASHBOARD
// ==========================================

function dashboard() {

    const total = data.properties.length;

    const alugados = data.properties.filter(
        p => p.status === "Alugado"
    ).length;

    const ativos = data.contracts.filter(
        c => c.status === "Ativo"
    );

    const receita = ativos.reduce(
        (soma, c) => soma + Number(c.rent), 0
    );

    const atrasados = data.payments.filter(
        p => p.status === "Atrasado"
    );

    const pagos = data.payments.filter(
        p => p.status === "Pago"
    );

    const totalPago = pagos.reduce(
        (soma, p) => soma + Number(p.amount), 0
    );

    const recentes = [...data.contracts]
        .sort((a, b) =>
            (b.start || "").localeCompare(a.start || "")
        )
        .slice(0, 5);

    return cabecalho(
        "Visão geral",
        "Resumo da carteira de aluguéis."
    ) + `

        <div class="cards">

            ${indicador(
                "Total de imóveis",
                total,
                "Imóveis cadastrados",
                "⌂"
            )}

            ${indicador(
                "Imóveis alugados",
                alugados,
                "Imóveis ocupados",
                "▣"
            )}

            ${indicador(
                "Receita mensal contratada",
                brl(receita),
                "Contratos ativos",
                "◉"
            )}

            ${indicador(
                "Pagamentos atrasados",
                atrasados.length,
                "Registros em atraso",
                "!"
            )}

        </div>

        <div class="grid-two">

            ${painel("Resumo financeiro", `

                <div class="panel-content">

                    <div class="kpi-group">
                        <span>Pagamentos recebidos</span>
                        <strong>${brl(totalPago)}</strong>
                    </div>

                    <div class="kpi-group">
                        <span>Contratos ativos</span>
                        <strong>${ativos.length}</strong>
                    </div>

                    <div class="kpi-group">
                        <span>Pagamentos atrasados</span>
                        <strong>${atrasados.length}</strong>
                    </div>

                </div>

            `)}

            ${painel("Ocupação dos imóveis", `

                <div class="panel-content">

                    <div class="bar-head">

                        <span>Imóveis alugados</span>

                        <strong>
                            ${alugados} de ${total}
                        </strong>

                    </div>

                    <div class="track">

                        <div class="fill"
                            style="width:${
                                total ? alugados / total * 100 : 0
                            }%">
                        </div>

                    </div>

                </div>

            `)}

        </div>

        ${painel("Contratos recentes", `

            <div class="panel-content">

                ${recentes.map(c => `

                    <div class="kpi-group">

                        <span>
                            ${esc(nomeImovel(c.propertyId))}
                        </span>

                        <strong>
                            ${brl(c.rent)}
                        </strong>

                    </div>

                `).join("") || `

                    <p class="muted">
                        Nenhum contrato cadastrado.
                    </p>

                `}

            </div>

        `)}
    `;
}


// ==========================================
// RELATÓRIOS
// ==========================================

function relatorios() {

    const total = data.properties.length;

    const totalRecebido = data.payments
        .filter(p => p.status === "Pago")
        .reduce((s, p) => s + Number(p.amount), 0);

    const totalPendente = data.payments
        .filter(p => p.status !== "Pago" && p.due <= hojeISO())
        .reduce((s, p) => s + Number(p.amount), 0);

    return cabecalho(
        "Relatórios",
        "Indicadores calculados com dados do PostgreSQL."
    ) + `

        <div class="cards">

            ${indicador(
                "Imóveis",
                total,
                "Total cadastrado",
                "⌂"
            )}

            ${indicador(
                "Contratos ativos",
                data.contracts.filter(
                    c => c.status === "Ativo"
                ).length,
                "Contratos em andamento",
                "▤"
            )}

            ${indicador(
                "Pagamentos recebidos",
                brl(totalRecebido),
                "Pagamentos marcados como pagos",
                "◉"
            )}

            ${indicador(
                "Valores vencidos ou com vencimento hoje",
                brl(totalPendente),
                "Não pagos até hoje",
                "!"
            )}

        </div>

        ${painel("Situação dos imóveis", `

            <div class="panel-content">

                ${["Alugado", "Disponível", "Manutenção"].map(status => {

                    const quantidade = data.properties.filter(
                        p => p.status === status
                    ).length;

                    return `

                        <div style="margin-bottom:18px">

                            <div class="bar-head">

                                <span>${esc(status)}</span>

                                <strong>${quantidade}</strong>

                            </div>

                            <div class="track">

                                <div class="fill"
                                    style="width:${
                                        total
                                            ? quantidade / total * 100
                                            : 0
                                    }%">
                                </div>

                            </div>

                        </div>

                    `;

                }).join("")}

            </div>

        `)}
    `;
}


// ==========================================
// CONFIGURAÇÕES
// ==========================================

function configuracoes() {

    return cabecalho(
        "Configurações",
        "Informações do sistema LocaHub."
    ) + painel("Banco de dados", `

        <div class="panel-content">

            <p>
                O sistema utiliza Python, FastAPI e PostgreSQL.
            </p>

            <p class="muted">
                Os cadastros são armazenados no banco locahub.
            </p>

            <button class="btn primary" id="refreshBtn">
                Atualizar dados
            </button>

        </div>

    `);
}


// ==========================================
// CARREGAR PÁGINAS
// ==========================================

function render() {

    const conteudo = $("#content");

    $("#breadcrumb").textContent = paginas[activePage];

    document.querySelectorAll(".nav-item").forEach(botao => {

        botao.classList.toggle(
            "active",
            botao.dataset.page === activePage
        );

    });

    if (carregando) {

        conteudo.innerHTML = `
            <div class="panel-content">
                Carregando dados do PostgreSQL...
            </div>
        `;

        return;
    }

    const telas = {
        dashboard,
        imoveis: paginaImoveis,
        inquilinos: paginaInquilinos,
        contratos: paginaContratos,
        financeiro: paginaFinanceiro,
        manutencao: paginaManutencao,
        relatorios,
        configuracoes
    };

    conteudo.innerHTML = telas[activePage]();
}

function navegar(pagina) {

    if (!Object.hasOwn(paginas, pagina)) return;

    activePage = pagina;
    filter = "";

    window.history.pushState(
        {},
        "",
        pagina === "dashboard"
            ? location.pathname
            : "#" + pagina
    );

    render();

    $("#sidebar").classList.remove("open");
    $("#overlay").hidden = true;
}


// ==========================================
// FORMULÁRIOS
// ==========================================

function opcoesRelacionamento(tipo) {

    if (tipo === "property") {

        return data.properties.map(p => ({
            value: p.id,
            label: `${p.codigo || ""} ${p.title}`
        }));

    }

    if (tipo === "tenant") {

        return data.tenants.map(t => ({
            value: t.id,
            label: t.name
        }));

    }

    if (tipo === "contract") {

        return data.contracts.map(c => ({
            value: c.id,
            label: nomeContrato(c.id)
        }));

    }

    return [];
}

function abrirFormulario(tipo, id = null) {

    const config = formularios[tipo];

    if (!config) return;

    editingKind = tipo;
    editingId = id;

    let registro;

    if (id) {

        registro = encontrar(tipo, id);

    } else {

        registro = { ...(config.padrao || {}) };

        if (tipo === "tickets") {

            registro.date = hojeISO();

        }
    }

    if (!registro) {

        mostrarMensagem("Registro não encontrado.");

        return;
    }

    if (tipo === "tenants" && !data.properties.length) {
        mostrarMensagem("Cadastre um imóvel antes de cadastrar um inquilino.");
        return;
    }

    $("#dialogTitle").textContent = id
        ? `Editar ${config.titulo}`
        : `Novo ${config.titulo}`;

    $("#formFields").innerHTML = config.campos.map(c => {

        let valor = registro[c.name] ?? "";
        if (c.name === "status" && tipo === "properties" && valor === "Alugado") {
            valor = "Disponível";
        }
        if (c.name === "status" && tipo === "payments" && valor === "Atrasado") {
            valor = "Pendente";
        }

        let opcoes = null;

        if (c.type === "select") {

            opcoes = c.options.map(x => ({
                value: x,
                label: x
            }));

        } else if (
            ["property", "tenant", "contract"].includes(c.type)
        ) {

            opcoes = opcoesRelacionamento(c.type);

        }

        let controle;

        if (opcoes) {

            controle = `

                <select name="${c.name}" required>

                    <option value="">Selecione...</option>

                    ${opcoes.map(o => `

                        <option value="${esc(o.value)}"
                            ${valor === o.value ? "selected" : ""}>

                            ${esc(o.label)}

                        </option>

                    `).join("")}

                </select>

            `;

        } else {

            controle = `

                <input
                    name="${c.name}"
                    type="${c.type}"
                    value="${esc(valor)}"
                    ${c.type === "number"
                        ? 'min="0" step="0.01"'
                        : ""}
                    required
                >

            `;
        }

        return `

            <label class="field">

                <span>${esc(c.label)}</span>

                ${controle}

            </label>

        `;

    }).join("");

    if (tipo === "contracts") {
        const inquilino = $("#formFields select[name='tenantId']");
        const imovel = $("#formFields select[name='propertyId']");
        const aluguel = $("#formFields input[name='rent']");
        const preencherAluguel = () => {
            const propriedade = encontrar("properties", imovel.value);
            if (propriedade) aluguel.value = propriedade.rent;
        };
        imovel.addEventListener("change", preencherAluguel);
        inquilino.addEventListener("change", () => {
            const vinculo = encontrar("tenants", inquilino.value)?.propertyId;
            if (vinculo) {
                imovel.value = vinculo;
                preencherAluguel();
            }
        });
    }

    if (tipo === "payments") {
        $("#formFields select[name='contractId']").addEventListener("change", evento => {
            const contrato = encontrar("contracts", evento.target.value);
            if (contrato) $("#formFields input[name='amount']").value = contrato.rent;
        });
    }

    $("#formDialog").showModal();
}

function fecharFormulario() {

    $("#formDialog").close();

    editingKind = null;
    editingId = null;
}


// ==========================================
// SALVAR NO POSTGRESQL
// ==========================================

async function salvarFormulario(evento) {

    evento.preventDefault();

    const tipo = editingKind;
    const id = editingId;

    if (!tipo) return;

    const campos = formularios[tipo].campos;

    const formulario = new FormData(
        evento.currentTarget
    );

    const dados = {};

    for (const c of campos) {

        const valor = String(
            formulario.get(c.name) ?? ""
        ).trim();

        if (!valor) {

            mostrarMensagem(
                `Preencha o campo ${c.label}.`
            );

            return;
        }

        dados[c.name] = c.type === "number"
            ? Number(valor)
            : valor;

    }

    if (
        tipo === "contracts" &&
        dados.end < dados.start
    ) {

        mostrarMensagem(
            "A data final é anterior à inicial."
        );

        return;
    }

    const botao = evento.currentTarget.querySelector(
        'button[type="submit"]'
    );

    botao.disabled = true;

    try {

        if (id) {

            await atualizarRegistro(tipo, id, dados);

        } else {

            await cadastrarRegistro(tipo, dados);

        }

        fecharFormulario();

        const atualizado = await atualizarDados();

        mostrarMensagem(
            atualizado
                ? (id
                    ? "Registro atualizado!"
                    : "Registro cadastrado!")
                : "Registro salvo, mas não foi possível atualizar a lista."
        );

    } catch (erro) {

        mostrarMensagem(erro.message);

        console.error(erro);

    } finally {

        botao.disabled = false;

    }
}


// ==========================================
// EXCLUIR DO POSTGRESQL
// ==========================================

async function apagarRegistro(tipo, id) {

    const confirmar = confirm(
        "Tem certeza que deseja excluir este registro?"
    );

    if (!confirmar) return;

    try {

        await excluirRegistro(tipo, id);

        const atualizado = await atualizarDados();

        mostrarMensagem(
            atualizado
                ? "Registro excluído com sucesso!"
                : "Registro excluído, mas não foi possível atualizar a lista."
        );

    } catch (erro) {

        mostrarMensagem(erro.message);

        console.error(erro);

    }
}


// ==========================================
// CONSULTAR DADOS NA API
// ==========================================

async function atualizarDados() {

    carregando = true;

    render();

    try {

        const novosDados = await carregarDadosAPI();

        data = novosDados;
        ultimaAtualizacaoDia = hojeISO();

        console.log("Dados carregados com sucesso!");

        return true;

    } catch (erro) {

        console.error("Erro ao consultar API:", erro);

        mostrarMensagem(erro.message);

        return false;

    } finally {

        carregando = false;

        render();

    }
}


// ==========================================
// EVENTOS DO MENU
// ==========================================

$("#nav").addEventListener("click", evento => {

    const botao = evento.target.closest("[data-page]");

    if (botao) {

        navegar(botao.dataset.page);

    }

});


// ==========================================
// EVENTOS DO CONTEÚDO
// ==========================================

$("#content").addEventListener("click", async evento => {

    const cadastrar = evento.target.closest("[data-add]");
    const editar = evento.target.closest("[data-edit]");
    const excluir = evento.target.closest("[data-delete]");

    if (cadastrar) {

        abrirFormulario(cadastrar.dataset.add);

    }

    if (editar) {

        abrirFormulario(
            editar.dataset.edit,
            editar.dataset.id
        );

    }

    if (excluir) {

        await apagarRegistro(
            excluir.dataset.delete,
            excluir.dataset.id
        );

    }

    if (evento.target.closest("#refreshBtn")) {

        const atualizado = await atualizarDados();

        if (atualizado) {
            mostrarMensagem("Dados atualizados!");
        }

    }

});


// ==========================================
// PESQUISA
// ==========================================

$("#content").addEventListener("input", evento => {

    if (evento.target.id !== "searchInput") return;

    filter = evento.target.value;

    const posicao = evento.target.selectionStart;
    const scroll = window.scrollY;

    render();

    const campoBusca = $("#searchInput");

    if (campoBusca) {

        campoBusca.focus();

        campoBusca.setSelectionRange(
            posicao,
            posicao
        );

    }

    window.scrollTo(0, scroll);

});

$("#content").addEventListener("change", evento => {
    if (evento.target.id === "mesFinanceiro") {
        mesFinanceiro = evento.target.value || null;
        render();
    }
});


// ==========================================
// EVENTOS DOS FORMULÁRIOS
// ==========================================

$("#entityForm").addEventListener(
    "submit",
    salvarFormulario
);

$("#closeDialog").addEventListener(
    "click",
    fecharFormulario
);

$("#cancelDialog").addEventListener(
    "click",
    fecharFormulario
);


// ==========================================
// MENU RESPONSIVO
// ==========================================

$("#menuToggle").addEventListener("click", () => {

    $("#sidebar").classList.toggle("open");

    $("#overlay").hidden =
        !$("#sidebar").classList.contains("open");

});

$("#overlay").addEventListener("click", () => {

    $("#sidebar").classList.remove("open");

    $("#overlay").hidden = true;

});


// ==========================================
// NAVEGAÇÃO DO NAVEGADOR
// ==========================================

window.addEventListener("popstate", () => {

    const pagina = location.hash.slice(1) || "dashboard";

    activePage = Object.hasOwn(paginas, pagina)
        ? pagina
        : "dashboard";

    filter = "";

    render();

});


// ==========================================
// INICIALIZAÇÃO E AUTENTICAÇÃO DO LOCAHUB
// ==========================================

async function iniciarLocaHub() {

    const pagina = location.hash.slice(1);

    activePage = Object.hasOwn(paginas, pagina)
        ? pagina
        : "dashboard";

    // Mantém o sistema oculto até validar a sessão.
    $("#appAutenticado").hidden = true;

    // Verifica se existe um token de acesso.
    if (!obterToken()) {

        sair();

        return;

    }

    try {

        // Consulta o usuário autenticado no FastAPI.
        const usuario = await requisicao("/auth/me");

        // Exibe o nome do usuário conectado.
        $("#usuarioNome").textContent =
            usuario.nome || "Usuário";

        // Exibe o nome da conta.
        $("#usuarioConta").textContent =
            usuario.nome_conta ||
            usuario.conta?.nome ||
            "";

        // Configura o botão de logout.
        $("#sairConta").addEventListener("click", sair);

        // Libera a interface principal.
        $("#appAutenticado").hidden = false;

        // Carrega os dados da conta autenticada.
        await atualizarDados();

        console.log("LocaHub inicializado!");

    } catch (erro) {

        if (obterToken()) {

            $("#erroSessao").textContent = erro.message;

            $("#erroSessao").hidden = false;

        }

    }

}


// Verifica novamente a sessão se a página for restaurada
// pelo botão de voltar do navegador.
window.addEventListener("pageshow", evento => {

    if (evento.persisted) {

        location.reload();

    }

});


// ==========================================
// EXECUTAR SISTEMA
// ==========================================

iniciarLocaHub();

// Atualiza o mês exibido e os status calculados pela API ao mudar o dia.
async function atualizarAoMudarDia() {
    const hoje = hojeISO();
    if (!ultimaAtualizacaoDia || ultimaAtualizacaoDia === hoje || carregando || !obterToken()) return;
    if (mesFinanceiro === ultimaAtualizacaoDia.slice(0, 7)) mesFinanceiro = null;
    await atualizarDados();
}

setInterval(atualizarAoMudarDia, 60000);
document.addEventListener("visibilitychange", () => {
    if (!document.hidden) atualizarAoMudarDia();
});
