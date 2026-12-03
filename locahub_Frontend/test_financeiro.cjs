// Testes de apresentação sem dependências externas: node test_financeiro.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const elemento = { addEventListener() {}, classList: { toggle() {} } };
const contexto = vm.createContext({
    document: { querySelector: () => elemento, addEventListener() {} },
    window: { addEventListener() {} },
    location: {}, console, setInterval() {},
});
const codigo = fs.readFileSync(__dirname + '/script.js', 'utf8')
    .replace(/\niniciarLocaHub\(\);/, '\n// Inicialização omitida no teste.');
vm.runInContext(codigo, contexto);
vm.runInContext(`
    data.properties = [{id: 'i', title: 'Casa'}];
    data.tenants = [{id: 't', name: 'Pessoa'}];
    data.contracts = [{id: 'c', propertyId: 'i', tenantId: 't'}];
    data.payments = [
        {id:'atual', contractId:'c', due:'2026-11-10', amount:100, status:'Atrasado'},
        {id:'futuro', contractId:'c', due:'2026-12-10', amount:200, status:'Pendente'}
    ];
    mesFinanceiro = '2026-11';
`, contexto);
let html = vm.runInContext('paginaFinanceiro()', contexto);
assert.match(html, /2026-11/);
assert.match(html, /Atrasado/);
assert.match(html, /data-id="atual"/);
assert.doesNotMatch(html, /data-id="futuro"/);
vm.runInContext("mesFinanceiro = '2026-12'", contexto);
html = vm.runInContext('paginaFinanceiro()', contexto);
assert.match(html, /data-id="futuro"/);
assert.doesNotMatch(html, /data-id="atual"/);
console.log('Filtro mensal do financeiro: OK');
