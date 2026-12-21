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
  $("aba-login").setAttribute("aria-selected", String(!cadastro));
  $("aba-cadastro").setAttribute("aria-selected", String(cadastro));
  $("auth-titulo").textContent = cadastro ? "Crie sua conta" : "Bem-vindo de volta";
  $("auth-sub").textContent = cadastro
    ? "Leva menos de um minuto. Sem cartão, sem complicação."
    : "Entre para ver teto, DAS e caixa do seu MEI.";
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

function saudacaoDoDia() {
  const hora = new Date().getHours();
  if (hora < 12) return "Bom dia";
  if (hora < 18) return "Boa tarde";
  return "Boa noite";
}

function sair() {
  localStorage.removeItem(TOKEN_KEY);
  $("tela-app").hidden = true;
  $("area-usuario").hidden = true;
  $("tela-auth").hidden = false;
  $("saudacao").textContent = "Painel MEI";
  $("nome-usuario").textContent = "Seu negócio em um olhar";
  $("subtitulo").hidden = false;
}

$("botao-sair").addEventListener("click", sair);

async function entrarNoApp() {
  const usuario = await api("/me");
  $("saudacao").textContent = saudacaoDoDia();
  $("nome-usuario").textContent = usuario.name.split(" ")[0];
  $("subtitulo").hidden = true;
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
    await atualizarPainel();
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
      <span class="item-acoes">
        <button class="botao-icone" type="button" title="Editar"
                data-editar="${t.id}">Editar</button>
        <button class="botao-icone botao-excluir" type="button" title="Excluir"
                data-excluir="${t.id}">Excluir</button>
      </span>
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
      form.scrollIntoView({ behavior: movimentoSuave(), block: "start" });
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


// ---------- Tema escuro / claro ----------

const TEMA_KEY = "painel-mei-tema";

function aplicarTema(tema) {
  document.documentElement.dataset.tema = tema;
  document.querySelectorAll("[data-tema-btn]").forEach((botao) => {
    const ativo = botao.dataset.temaBtn === tema;
    botao.classList.toggle("ativo", ativo);
    botao.setAttribute("aria-pressed", String(ativo));
  });
}

document.querySelectorAll("[data-tema-btn]").forEach((botao) => {
  botao.addEventListener("click", () => {
    localStorage.setItem(TEMA_KEY, botao.dataset.temaBtn);
    aplicarTema(botao.dataset.temaBtn);
  });
});

// O tema inicial já foi definido no <head> (salvo > sistema > escuro);
// aqui só sincronizamos o botão segmentado.
aplicarTema(document.documentElement.dataset.tema || "escuro");

// ---------- Painel MEI ----------

let anoSimulacao = new Date().getFullYear();
let fluxoMeses = [];
let fluxoSelecionado = 5;

async function atualizarPainel() {
  const params = new URLSearchParams({
    year: String(anoSimulacao),
    activity: $("das-atividade").value,
  });
  // O painel segue o filtro de escopo; sem filtro, o padrão é negócio.
  if ($("filtro-escopo").value) params.set("scope", $("filtro-escopo").value);
  const painel = await api(`/dashboard/mei?${params}`);
  renderizarPainel(painel);
}

// Cores por tema (tokens no CSS): as do escuro somem no fundo claro.
const CORES_TETO = {
  ok: "var(--positivo)",
  attention: "var(--atencao)",
  critical: "var(--critico)",
  exceeded: "var(--erro)",
};

function mensagemTeto(teto) {
  const falta = moeda.format(Math.abs(Number(teto.remaining)));
  switch (teto.alert_level) {
    case "exceeded":
      return `Você passou do teto em ${falta}. Vale conversar com um ` +
        "contador sobre migrar para ME — o relatório do mês já sai " +
        "pronto no botão de exportar CSV.";
    case "critical":
      return `Você está a menos de 10% do teto. Faltam ${falta}: ` +
        "segure vendas grandes ou comece a planejar a migração para ME.";
    case "attention":
      return `Você já usou ${Math.round(teto.percent_used)}% do teto ` +
        `do ano. Nesse ritmo, encosta no limite em cerca de ` +
        `${teto.months_to_ceiling} ${teto.months_to_ceiling === 1 ? "mês" : "meses"}.`;
    default:
      return "Tudo sob controle. Você está longe do teto e pode focar em vender.";
  }
}

function renderizarPainel(painel) {
  const mes = painel.current_month;
  $("painel-entrou").textContent = moeda.format(Number(mes.income));
  $("painel-saiu").textContent = moeda.format(Number(mes.expense));
  const proLabore = Number(painel.safe_pro_labore);
  const heroi = $("painel-prolabore");
  heroi.textContent = moeda.format(proLabore);
  // Zero não é erro: é o caixa pedindo uma pausa na retirada.
  heroi.classList.toggle("zerado", proLabore <= 0);
  $("heroi-sub").textContent = proLabore > 0
    ? "Pró-labore seguro, sem apertar o caixa do negócio."
    : "Este mês o caixa pede segurar a retirada. Assim que entrar " +
      "mais do que sai, o valor aparece aqui.";
  $("painel-receber").textContent =
    `a receber ${moeda.format(Number(mes.pending_income))}`;
  $("painel-pagar").textContent =
    `a pagar ${moeda.format(Number(mes.pending_expense))}`;

  // Radar do teto
  const teto = painel.ceiling;
  $("teto-ano").textContent = teto.year;
  $("teto-faturado").textContent = moeda.format(Number(teto.revenue_year));
  $("teto-limite").textContent = moeda.format(Number(teto.limit));
  $("teto-percentual").textContent =
    `${teto.percent_used.toLocaleString("pt-BR", { maximumFractionDigits: 1 })}% do limite`;
  const barra = $("teto-barra");
  barra.style.width = `${Math.min(100, teto.percent_used)}%`;
  barra.style.background = CORES_TETO[teto.alert_level] || CORES_TETO.ok;
  $("teto-falta").textContent = Number(teto.remaining) >= 0
    ? `faltam ${moeda.format(Number(teto.remaining))} para o limite`
    : `passou ${moeda.format(Math.abs(Number(teto.remaining)))} do limite`;
  $("teto-mensagem").textContent = mensagemTeto(teto);

  // DAS
  const das = painel.das;
  $("das-ano").textContent = das.year + (das.estimated ? " (estimativa)" : "");
  $("das-total").textContent = moeda.format(Number(das.total));
  const partes = [
    ["INSS", Number(das.inss), "var(--barra-forte)"],
    ["ICMS", Number(das.icms), "var(--grafico-ambar)"],
    ["ISS", Number(das.iss), "var(--grafico-ambar)"],
    ["CBS", Number(das.cbs), "var(--positivo)"],
    ["IBS", Number(das.ibs), "var(--grafico-violeta)"],
  ].filter(([, valor]) => valor > 0);
  const totalDas = Number(das.total) || 1;
  $("das-composicao").innerHTML = partes.map(([, valor, cor]) =>
    `<div style="background:${cor};width:${(valor / totalDas) * 100}%"></div>`
  ).join("");
  $("das-linhas").innerHTML = partes.map(([nome, valor]) => `
    <div class="das-linha"><span>${nome}</span>
      <b>${moeda.format(valor)}</b></div>`).join("");

  // Fluxo de caixa (6 meses clicáveis)
  fluxoMeses = painel.cash_flow;
  renderizarFluxo();

  // Próximos compromissos: DAS + contas pendentes vencendo
  const diasDas = das.days_until_due;
  const quandoDas = diasDas === 0 ? "vence hoje"
    : diasDas === 1 ? "vence amanhã" : `vence em ${diasDas} dias`;
  const itens = [`
    <li class="item">
      <div class="item-info">
        <div class="item-descricao">DAS do mês</div>
        <div class="item-meta">vencimento ${formatarData(das.next_due_date)} ·
          <strong>${quandoDas}</strong></div>
      </div>
      <span class="item-valor despesa">${moeda.format(Number(das.total))}</span>
    </li>`];
  for (const a of painel.upcoming) {
    itens.push(`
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
    </li>`);
  }
  $("lista-compromissos").innerHTML = itens.join("");
}

const MESES_CURTOS = ["jan", "fev", "mar", "abr", "mai", "jun",
                      "jul", "ago", "set", "out", "nov", "dez"];

function renderizarFluxo() {
  const maior = Math.max(1, ...fluxoMeses.flatMap(
    (m) => [Number(m.income), Number(m.expense)]));
  $("fluxo-grafico").innerHTML = fluxoMeses.map((m, i) => {
    const rotulo = MESES_CURTOS[Number(m.month.slice(5)) - 1];
    return `
    <button type="button" class="fluxo-col ${i === fluxoSelecionado ? "sel" : ""}"
            data-fluxo="${i}" aria-label="Detalhar ${rotulo}">
      <span class="fluxo-barras">
        <span class="fb-entra" style="height:${(Number(m.income) / maior) * 100}px"></span>
        <span class="fb-sai" style="height:${(Number(m.expense) / maior) * 100}px"></span>
      </span>${rotulo}
    </button>`;
  }).join("");
  document.querySelectorAll("[data-fluxo]").forEach((botao) => {
    botao.addEventListener("click", () => {
      fluxoSelecionado = Number(botao.dataset.fluxo);
      renderizarFluxo();
    });
  });
  const m = fluxoMeses[fluxoSelecionado];
  if (m) {
    const [ano, mesNum] = m.month.split("-");
    $("fluxo-detalhe").textContent =
      `${MESES_CURTOS[Number(mesNum) - 1]}/${ano}: entrou ` +
      `${moeda.format(Number(m.income))}, saiu ` +
      `${moeda.format(Number(m.expense))}, saldo ` +
      `${moeda.format(Number(m.balance))}.`;
  }
}

$("das-atividade").addEventListener("change", () => {
  atualizarPainel().catch((erro) => mostrarErro("erro-app", erro.message));
});

let timerSlider = null;
$("das-slider-ano").value = String(Math.min(2033, Math.max(2026, anoSimulacao)));
$("das-slider-ano").addEventListener("input", (evento) => {
  anoSimulacao = Number(evento.target.value);
  clearTimeout(timerSlider);
  timerSlider = setTimeout(() => {
    atualizarPainel().catch((erro) => mostrarErro("erro-app", erro.message));
  }, 180);
});


// ---------- Navegação flutuante ----------

const botoesNav = document.querySelectorAll("[data-nav]");

function marcarNav(id) {
  botoesNav.forEach((botao) => {
    const ativa = botao.dataset.nav === id;
    botao.classList.toggle("ativa", ativa);
    if (ativa) botao.setAttribute("aria-current", "true");
    else botao.removeAttribute("aria-current");
  });
}

const movimentoSuave = () =>
  window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ? "auto" : "smooth";

botoesNav.forEach((botao) => {
  botao.addEventListener("click", () => {
    marcarNav(botao.dataset.nav);
    $(botao.dataset.nav)?.scrollIntoView(
      { behavior: movimentoSuave(), block: "start" });
  });
});

// O item ativo acompanha a rolagem (seção mais perto do topo).
if ("IntersectionObserver" in window) {
  const observador = new IntersectionObserver((entradas) => {
    for (const entrada of entradas) {
      if (entrada.isIntersecting) marcarNav(entrada.target.id);
    }
  }, { rootMargin: "-30% 0px -60% 0px" });
  botoesNav.forEach((botao) => {
    const alvo = $(botao.dataset.nav);
    if (alvo) observador.observe(alvo);
  });
}

// Se já houver token salvo, tenta entrar direto.
if (token()) {
  entrarNoApp().catch(() => sair());
}
