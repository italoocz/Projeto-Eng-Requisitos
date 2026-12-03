const API_URL = "http://127.0.0.1:8000";

const TOKEN_KEY = "locahub_token";


// ==========================================
// 1. CONTROLE DA SESSÃO
// ==========================================

function obterToken() {
    return sessionStorage.getItem(TOKEN_KEY);
}

function encerrarSessaoLocal() {

    sessionStorage.removeItem(TOKEN_KEY);

    location.replace("login.html");
}

async function sair() {
    const token = obterToken();
    if (!token) {
        encerrarSessaoLocal();
        return;
    }

    const botao = document.querySelector("#sairConta");
    if (botao) botao.disabled = true;
    try {
        const resposta = await fetch(`${API_URL}/auth/logout`, {
            method: "POST",
            headers: { Authorization: `Bearer ${token}` }
        });
        if (!resposta.ok && resposta.status !== 401) {
            throw new Error("Não foi possível encerrar a sessão no servidor.");
        }
        encerrarSessaoLocal();
    } catch (erro) {
        if (botao) botao.disabled = false;
        if (typeof mostrarMensagem === "function") {
            mostrarMensagem("Não foi possível encerrar a sessão. Verifique a conexão e tente novamente.");
        }
    }
}


// ==========================================
// 2. ROTAS DA API
// ==========================================

const ROTAS = {
    properties: "imoveis",
    tenants: "inquilinos",
    contracts: "contratos",
    payments: "pagamentos",
    tickets: "manutencoes"
};


// ==========================================
// 3. COMUNICAÇÃO COM O BACK-END
// ==========================================

async function requisicao(
    caminho,
    metodo = "GET",
    dados = null
) {

    const opcoes = {
        method: metodo,

        headers: {
            "Content-Type": "application/json"
        }
    };

    const publica = [
        "/auth/login",
        "/auth/cadastro"
    ].includes(caminho);

    if (!publica) {

        const token = obterToken();

        if (!token) {

            encerrarSessaoLocal();

            throw new Error("Faça login.");
        }

        opcoes.headers.Authorization = `Bearer ${token}`;
    }

    if (dados !== null) {

        opcoes.body = JSON.stringify(dados);

    }

    let resposta;

    try {

        resposta = await fetch(
            `${API_URL}${caminho}`,
            opcoes
        );

    } catch (erro) {

        throw new Error(
            "Não foi possível conectar ao Python. " +
            "Verifique se o FastAPI está funcionando."
        );

    }

    let resultado = null;

    try {

        resultado = await resposta.json();

    } catch (erro) {

        resultado = null;

    }

    // Sessão expirada ou inválida
    if (resposta.status === 401 && !publica) {

        encerrarSessaoLocal();

        throw new Error(
            "Sessão encerrada ou expirada. Faça login novamente."
        );
    }

    // Tratamento de erros
    if (!resposta.ok) {

        const detalhe = resultado ? resultado.detail : null;

        let mensagem = "Erro na API.";

        if (typeof detalhe === "string") {

            mensagem = detalhe;

        } else if (Array.isArray(detalhe)) {

            mensagem = detalhe
                .map(item => {

                    const campo = (item.loc || [])
                        .slice(1)
                        .join(".");

                    return campo + ": " + item.msg;

                })
                .join(" | ");
        }

        throw new Error(mensagem);
    }

    return resultado;
}


// ==========================================
// 4. LISTAR REGISTROS
// ==========================================

async function listarRegistros(tipo) {

    return requisicao(`/${ROTAS[tipo]}`);

}


// ==========================================
// 5. CADASTRAR REGISTROS
// ==========================================

async function cadastrarRegistro(tipo, dados) {

    return requisicao(
        `/${ROTAS[tipo]}`,
        "POST",
        dados
    );

}


// ==========================================
// 6. ATUALIZAR REGISTROS
// ==========================================

async function atualizarRegistro(tipo, id, dados) {

    return requisicao(
        `/${ROTAS[tipo]}/${encodeURIComponent(id)}`,
        "PUT",
        dados
    );

}


// ==========================================
// 7. EXCLUIR REGISTROS
// ==========================================

async function excluirRegistro(tipo, id) {

    return requisicao(
        `/${ROTAS[tipo]}/${encodeURIComponent(id)}`,
        "DELETE"
    );

}


// ==========================================
// 8. CARREGAR DADOS DO SISTEMA
// ==========================================

async function carregarDadosAPI() {

    const tipos = Object.keys(ROTAS);

    const resultados = await Promise.all(
        tipos.map(tipo => listarRegistros(tipo))
    );

    const dados = {};

    tipos.forEach((tipo, indice) => {

        dados[tipo] = resultados[indice];

    });

    return dados;
}


// ==========================================
// 9. DASHBOARD
// ==========================================

async function buscarDashboard() {

    return requisicao("/dashboard");

}


// ==========================================
// 10. BUSCAR IMÓVEL PELO CÓDIGO
// ==========================================

async function buscarImovelPorCodigo(codigo) {

    return requisicao(
        `/buscar-imovel/${encodeURIComponent(codigo)}`
    );

}
