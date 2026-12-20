"use strict";

// Frontend vanilla: conversa com a API do próprio FastAPI usando fetch.
// O token JWT fica no localStorage e vai no header Authorization.

const TOKEN_KEY = "controle-financeiro-token";
const moeda = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "BRL",
});

const $ = (id) => document.getElementById(id);
let editandoId = null;

function token() {
  return localStorage.getItem(TOKEN_KEY);
}

async function api(caminho, opcoes = {}) {
  const headers = { "Content-Type": "application/json", ...(opcoes.headers || {}) };
  if (token()) headers.Authorization = `Bearer ${token()}`;
  const resposta = await fetch(caminho, { ...opcoes, headers });
  if (resposta.status === 401) {
    sair();
    throw new Error("Sessão expirada. Entre novamente.");
  }
  if (!resposta.ok) {
    let detalhe = "Algo deu errado. Tente de novo.";
    try {
      const corpo = await resposta.json();
      if (typeof corpo.detail === "string") detalhe = corpo.detail;
      else if (Array.isArray(corpo.detail) && corpo.detail[0]?.msg) {
        detalhe = corpo.detail[0].msg;
      }
    } catch { /* mantém a mensagem padrão */ }
    throw new Error(detalhe);
  }
  return resposta.status === 204 ? null : resposta.json();
}

function mostrarErro(id, mensagem) {
  const elemento = $(id);
  elemento.textContent = mensagem;
  elemento.hidden = !mensagem;
}

function escapar(texto) {
  const div = document.createElement("div");
  div.textContent = texto ?? "";
  return div.innerHTML;
}

function mesAtual() {
  const hoje = new Date();
  return `${hoje.getFullYear()}-${String(hoje.getMonth() + 1).padStart(2, "0")}`;
}

function hojeISO() {
  const hoje = new Date();
  const local = new Date(hoje.getTime() - hoje.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
}

function formatarData(iso) {
  const [ano, mes, dia] = iso.split("-");
  return `${dia}/${mes}/${ano}`;
}

// ---------- Autenticação ----------

function trocarAba(cadastro) {
  $("aba-login").classList.toggle("ativa", !cadastro);
  $("aba-cadastro").classList.toggle("ativa", cadastro);
  $("form-login").hidden = cadastro;
  $("form-cadastro").hidden = !cadastro;
  mostrarErro("erro-auth", "");
}

$("aba-login").addEventListener("click", () => trocarAba(false));
$("aba-cadastro").addEventListener("click", () => trocarAba(true));

$("form-login").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const dados = Object.fromEntries(new FormData(evento.target));
  try {
    const { access_token } = await api("/auth/login", {
      method: "POST",
      body: JSON.stringify(dados),
    });
    localStorage.setItem(TOKEN_KEY, access_token);
    await entrarNoApp();
  } catch (erro) {
    mostrarErro("erro-auth", erro.message);
  }
});

$("form-cadastro").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const dados = Object.fromEntries(new FormData(evento.target));
  try {
    await api("/auth/register", { method: "POST", body: JSON.stringify(dados) });
    const { access_token } = await api("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email: dados.email, password: dados.password }),
    });
    localStorage.setItem(TOKEN_KEY, access_token);
    await entrarNoApp();
  } catch (erro) {
    mostrarErro("erro-auth", erro.message);
  }
});

function sair() {
  localStorage.removeItem(TOKEN_KEY);
  $("tela-app").hidden = true;
  $("area-usuario").hidden = true;
  $("tela-auth").hidden = false;
}

$("botao-sair").addEventListener("click", sair);

async function entrarNoApp() {
  const usuario = await api("/me");
  $("nome-usuario").textContent = `Olá, ${usuario.name.split(" ")[0]}!`;
  $("tela-auth").hidden = true;
  $("tela-app").hidden = false;
  $("area-usuario").hidden = false;
  if (!$("filtro-mes").value) $("filtro-mes").value = mesAtual();
  const campoData = document.querySelector('#form-transacao [name="date"]');
  if (!campoData.value) campoData.value = hojeISO();
  await atualizar();
}

// ---------- Dashboard e lista ----------

async function atualizar() {
  const mes = $("filtro-mes").value || mesAtual();
  try {
    const [resumo, transacoes] = await Promise.all([
      api(`/dashboard/summary?month=${mes}`),
      api(`/transactions?month=${mes}`),
    ]);
    renderizarResumo(resumo);
    renderizarLista(transacoes);
    mostrarErro("erro-app", "");
  } catch (erro) {
    mostrarErro("erro-app", erro.message);
  }
}

function renderizarResumo(resumo) {
  const saldo = Number(resumo.balance);
  const cardSaldo = $("card-saldo");
  cardSaldo.textContent = moeda.format(saldo);
  cardSaldo.className = `valor ${saldo >= 0 ? "positivo" : "negativo"}`;
  $("card-receitas").textContent = moeda.format(Number(resumo.total_income));
  $("card-despesas").textContent = moeda.format(Number(resumo.total_expense));
  $("saldo-geral").textContent =
    `Saldo geral: ${moeda.format(Number(resumo.overall_balance))}`;

  const container = $("categorias");
  const categorias = resumo.expenses_by_category;
  if (!categorias.length) {
    container.innerHTML = '<p class="vazio">Nenhuma despesa neste mês.</p>';
    return;
  }
  const maior = Math.max(...categorias.map((c) => Number(c.total)));
  container.innerHTML = categorias.map((c) => `
    <div class="categoria-linha">
      <div class="categoria-topo">
        <span>${escapar(c.category)}</span>
        <strong>${moeda.format(Number(c.total))}</strong>
      </div>
      <div class="barra-fundo">
        <div class="barra" style="width: ${(Number(c.total) / maior) * 100}%"></div>
      </div>
    </div>`).join("");
}

function renderizarLista(transacoes) {
  const lista = $("lista-transacoes");
  $("lista-vazia").hidden = transacoes.length > 0;
  lista.innerHTML = transacoes.map((t) => {
    const receita = t.type === "income";
    const sinal = receita ? "+" : "−";
    return `
    <li class="item">
      <div class="item-info">
        <div class="item-descricao">${escapar(t.description)}</div>
        <div class="item-meta">
          ${escapar(t.category)} · ${formatarData(t.date)}
          ${t.notes ? `· ${escapar(t.notes)}` : ""}
        </div>
      </div>
      <span class="item-valor ${receita ? "receita" : "despesa"}">
        ${sinal} ${moeda.format(Number(t.amount))}
      </span>
      <button class="botao-icone" type="button" title="Editar"
              data-editar="${t.id}">✏️</button>
      <button class="botao-icone" type="button" title="Excluir"
              data-excluir="${t.id}">🗑️</button>
    </li>`;
  }).join("");

  lista.querySelectorAll("[data-excluir]").forEach((botao) => {
    botao.addEventListener("click", async () => {
      if (!confirm("Excluir esta transação?")) return;
      try {
        await api(`/transactions/${botao.dataset.excluir}`, { method: "DELETE" });
        await atualizar();
      } catch (erro) {
        mostrarErro("erro-app", erro.message);
      }
    });
  });

  lista.querySelectorAll("[data-editar]").forEach((botao) => {
    botao.addEventListener("click", () => {
      const t = transacoes.find((item) => item.id === Number(botao.dataset.editar));
      if (!t) return;
      editandoId = t.id;
      const form = $("form-transacao");
      form.description.value = t.description;
      form.amount.value = t.amount;
      form.type.value = t.type;
      form.category.value = t.category;
      form.date.value = t.date;
      form.notes.value = t.notes || "";
      $("titulo-form").textContent = "Editar transação";
      $("botao-salvar").textContent = "Salvar alterações";
      $("botao-cancelar-edicao").hidden = false;
      form.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  });
}

function limparFormulario() {
  editandoId = null;
  const form = $("form-transacao");
  form.reset();
  form.date.value = hojeISO();
  $("titulo-form").textContent = "Nova transação";
  $("botao-salvar").textContent = "Adicionar";
  $("botao-cancelar-edicao").hidden = true;
}

$("botao-cancelar-edicao").addEventListener("click", limparFormulario);
$("filtro-mes").addEventListener("change", atualizar);

$("form-transacao").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const dados = Object.fromEntries(new FormData(evento.target));
  dados.amount = Number(dados.amount).toFixed(2);
  if (!dados.notes) delete dados.notes;
  try {
    if (editandoId) {
      await api(`/transactions/${editandoId}`, {
        method: "PUT",
        body: JSON.stringify(dados),
      });
    } else {
      await api("/transactions", { method: "POST", body: JSON.stringify(dados) });
      // Se a transação é de outro mês, pula o filtro para ela aparecer.
      $("filtro-mes").value = dados.date.slice(0, 7);
    }
    limparFormulario();
    await atualizar();
  } catch (erro) {
    mostrarErro("erro-app", erro.message);
  }
});

// Se já houver token salvo, tenta entrar direto.
if (token()) {
  entrarNoApp().catch(() => sair());
}
