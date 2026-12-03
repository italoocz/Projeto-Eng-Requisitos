"use strict";

const formulario = document.querySelector("#formAuth");
const mensagem = document.querySelector("#mensagemAuth");

formulario.addEventListener("submit", async evento => {

    evento.preventDefault();

    const botao = formulario.querySelector(
        "button[type=submit]"
    );

    const dados = Object.fromEntries(
        new FormData(formulario)
    );

    mensagem.hidden = true;
    botao.disabled = true;

    try {

        // Cadastro de uma nova conta
        if (formulario.dataset.tipo === "cadastro") {

            if (dados.senha !== dados.confirmar) {
                throw new Error("As senhas não coincidem.");
            }

            delete dados.confirmar;

            await requisicao(
                "/auth/cadastro",
                "POST",
                dados
            );
        }

        // Realizar o login
        const resposta = await requisicao(
            "/auth/login",
            "POST",
            {
                email: dados.email,
                senha: dados.senha
            }
        );

        if (!resposta?.access_token) {
            throw new Error("A API não retornou um token.");
        }

        // Armazenar o token da sessão
        sessionStorage.setItem(
            TOKEN_KEY,
            resposta.access_token
        );

        // Redirecionar para o sistema
        location.replace("index.html");

    } catch (erro) {

        mensagem.textContent = erro.message;
        mensagem.hidden = false;

    } finally {

        botao.disabled = false;

    }

});

// Só permite o envio depois que o tratamento seguro foi instalado.
formulario.querySelector('button[type="submit"]').disabled = false;
