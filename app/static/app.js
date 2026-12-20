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
  const escopo = $("filtro-escopo").value;
  const status = $("filtro-status").value;
  const paramsResumo = new URLSearchParams({ month: mes });
  if (escopo) paramsResumo.set("scope", escopo);
  const paramsLista = new URLSearchParams({ month: mes });
  if (escopo) paramsLista.set("scope", escopo);
  if (status) paramsLista.set("status", status);
  try {
    const [resumo, transacoes] = await Promise.all([
      api(`/dashboard/summary?${paramsResumo}`),
      api(`/transactions?${paramsLista}`),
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
  $("card-receber").textContent =
    moeda.format(Number(resumo.pending_income || 0));
  $("card-pagar").textContent =
    moeda.format(Number(resumo.pending_expense || 0));
  renderizarAlertas(resumo.alerts || []);
  $("saldo-geral").textContent =
    `Saldo geral: ${moeda.format(Number(resumo.overall_balance))}`;

  const container = $("categorias");
  const categorias = resumo.expenses_by_category;
  if (!categorias.length) {
    container.innerHTML = '<p class="vazio">Nenhuma despesa paga neste mês.</p>';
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

function textoVencimento(alerta) {
  const dias = alerta.days_until_due;
  if (dias < 0) return `venceu há ${-dias} dia${dias === -1 ? "" : "s"}`;
  if (dias === 0) return "vence hoje";
  if (dias === 1) return "vence amanhã";
  return `vence em ${dias} dias`;
}

function renderizarAlertas(alertas) {
  const secao = $("secao-alertas");
  secao.hidden = !alertas.length;
  $("lista-alertas").innerHTML = alertas.map((a) => `
    <li class="item alerta ${a.alert_type === "overdue" ? "vencida" : ""}">
      <div class="item-info">
        <div class="item-descricao">${escapar(a.description)}</div>
        <div class="item-meta">
          ${a.type === "income" ? "a receber" : "a pagar"} ·
          ${escapar(a.category)} · vencimento ${formatarData(a.due_date)} ·
          <strong>${textoVencimento(a)}</strong>
        </div>
      </div>
      <span class="item-valor ${a.type === "income" ? "receita" : "despesa"}">
        ${moeda.format(Number(a.amount))}
      </span>
    </li>`).join("");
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
        <div class="badges">
          <span class="badge ${t.scope}">${t.scope === "personal" ? "pessoal" : "negócio"}</span>
          <span class="badge ${t.status}">${t.status === "pending" ? "pendente" : "pago"}</span>
          ${t.status === "pending" && t.due_date
            ? `<span class="badge vencimento">vence ${formatarData(t.due_date)}</span>`
            : ""}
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
      if (![...form.category.options].some((o) => o.value === t.category)) {
        form.category.add(new Option(t.category, t.category));
      }
      form.category.value = t.category;
      form.scope.value = t.scope || "business";
      form.status.value = t.status || "paid";
      form.date.value = t.date;
      form.due_date.value = t.due_date || "";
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
  form.due_date.value = "";
  $("titulo-form").textContent = "Nova transação";
  $("botao-salvar").textContent = "Adicionar";
  $("botao-cancelar-edicao").hidden = true;
}

$("botao-cancelar-edicao").addEventListener("click", limparFormulario);
$("filtro-mes").addEventListener("change", atualizar);
$("filtro-escopo").addEventListener("change", atualizar);
$("filtro-status").addEventListener("change", atualizar);

$("botao-exportar").addEventListener("click", async () => {
  const mes = $("filtro-mes").value || mesAtual();
  const params = new URLSearchParams({ month: mes });
  if ($("filtro-escopo").value) params.set("scope", $("filtro-escopo").value);
  if ($("filtro-status").value) params.set("status", $("filtro-status").value);
  try {
    // Download com token: fetch + blob, pois link comum não manda o header.
    const resposta = await fetch(`/transactions/export?${params}`, {
      headers: { Authorization: `Bearer ${token()}` },
    });
    if (resposta.status === 401) {
      sair();
      throw new Error("Sessão expirada. Entre novamente.");
    }
    if (!resposta.ok) throw new Error("Não foi possível exportar o CSV.");
    const blob = await resposta.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `transacoes-${mes}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  } catch (erro) {
    mostrarErro("erro-app", erro.message);
  }
});

$("form-transacao").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const dados = Object.fromEntries(new FormData(evento.target));
  dados.amount = Number(dados.amount).toFixed(2);
  if (!dados.notes) delete dados.notes;
  if (!dados.due_date) delete dados.due_date;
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
