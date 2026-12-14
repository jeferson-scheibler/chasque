<template>
  <ion-page>
    <faixa :titulo="roteiro ? tituloDoRoteiro(roteiro) : 'Roteiro'" :subtitulo="subtitulo" voltar="/abas/sugestoes" />

    <ion-content class="vale">
      <div v-if="carregando" class="ion-padding ion-text-center"><ion-spinner name="crescent" /></div>

      <vazio
        v-else-if="!roteiro"
        ilustracao="gaucho"
        titulo="Esse roteiro já passou"
        texto="O dia pode ter ficado ocupado na agenda ou o fim de semana já foi. Os próximos aparecem em Sugestões."
      >
        <router-link class="botao botao--noite botao--compacto" to="/abas/sugestoes" replace>Ver sugestões</router-link>
      </vazio>

      <template v-else>
        <nav v-if="roteiro.plano && roteiro.plano.dias.length > 1" class="dias" aria-label="Dias da viagem">
          <router-link
            v-for="(d, i) in roteiro.plano.dias"
            :key="d.id"
            :to="`/abas/sugestoes/roteiro/${d.id}`"
            replace
            class="dias__dia"
            :class="{ ativo: d.id === roteiro.id }"
            :aria-current="d.id === roteiro.id ? 'page' : undefined"
          >
            <span class="dias__n">Dia {{ i + 1 }}</span>
            <span class="dias__quando">{{ diaCurto(d.dia) }}</span>
          </router-link>
        </nav>
        <p class="abertura">
          Juntamos {{ contagem }}, perto um do outro, na ordem de um dia de passeio.
        </p>

        <ol class="trilha" :style="{ '--paradas': roteiro.paradas.length }">
          <li v-for="(p, i) in roteiro.paradas" :key="p.lugar.id" class="parada" :style="{ '--i': i }">
            <p v-if="p.km_da_anterior !== null" class="parada__caminho">{{ distancia(p.km_da_anterior) }}</p>
            <span class="parada__marco" aria-hidden="true">
              <ion-icon :icon="ICONE_DO_MOMENTO[p.momento]" />
            </span>
            <div class="parada__corpo">
              <p class="parada__momento">{{ NOME_DO_MOMENTO[p.momento] }}</p>
              <component
                :is="p.salvo_id ? 'router-link' : 'div'"
                :to="p.salvo_id ? `/abas/lugares/salvo/${p.salvo_id}` : undefined"
                class="parada__cartao cartao-rs"
              >
                <span class="linha__icone"><ion-icon :icon="iconeDaCategoria(p.lugar.categoria)" aria-hidden="true" /></span>
                <span class="linha__texto">
                  <span class="linha__titulo">{{ p.lugar.nome }}</span>
                  <span class="linha__meta">{{ metaDaParada(p) }}</span>
                </span>
                <span v-if="!p.salvo" class="parada__origem">Sugestão</span>
              </component>
              <p v-if="p.intencao" class="parada__intencao">
                Você salvou por <strong>{{ p.intencao }}</strong>
              </p>
              <div v-if="textoDoIngresso(p)" class="ingresso">
                <p class="ingresso__texto">
                  <ion-icon :icon="ticketOutline" aria-hidden="true" />
                  <span>
                    <template v-for="(pedaco, j) in textoDoIngresso(p)!.partes" :key="j">
                      <strong v-if="pedaco.forte">{{ pedaco.texto }}</strong><template v-else>{{ pedaco.texto }}</template>
                    </template>
                    <small v-if="textoDoIngresso(p)!.nota">{{ textoDoIngresso(p)!.nota }}</small>
                  </span>
                </p>
                <a
                  v-if="textoDoIngresso(p)!.link"
                  class="ingresso__link"
                  :href="textoDoIngresso(p)!.link!.href"
                  target="_blank"
                  rel="noopener noreferrer"
                >{{ textoDoIngresso(p)!.link!.rotulo }}<ion-icon :icon="openOutline" aria-hidden="true" /></a>
              </div>
            </div>
          </li>
        </ol>

        <div class="acoes">
          <a class="botao botao--sol" :href="linkDoMapa" target="_blank" rel="noopener noreferrer">
            <ion-icon :icon="navigateOutline" aria-hidden="true" />Abrir o caminho no mapa
          </a>
          <router-link v-if="roteiro.plano" :to="`/abas/sugestoes/viagem/${roteiro.plano.id}`" class="botao botao--texto">
            Trocar lugares no baralho
          </router-link>
          <button v-else type="button" class="botao botao--texto" @click="dispensar">Agora não</button>
        </div>
        <p class="nota">
          Horários do OpenStreetMap e ingressos lidos no site de cada lugar: confira antes de sair. Paradas marcadas como sugestão vêm das Sugestões do Chasque.
        </p>
      </template>
    </ion-content>
  </ion-page>
</template>

<script setup lang="ts">
import { IonContent, IonIcon, IonPage, IonSpinner, toastController } from '@ionic/vue'
import { cafeOutline, moonOutline, navigateOutline, openOutline, restaurantOutline, sunnyOutline, ticketOutline } from 'ionicons/icons'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Faixa from '@/components/Faixa.vue'
import Vazio from '@/components/Vazio.vue'
import { iconeDaCategoria } from '@/categorias'
import { api } from '@/services/api'
import { dataDoDia, nomeDoDia, quandoDoRoteiro, tituloDoRoteiro, useRoteiros } from '@/stores/roteiros'
import { NOME_DO_MOMENTO, resumoDoLugar, type Ingresso, type Momento, type Parada, type Roteiro } from '@/types'

const ICONE_DO_MOMENTO: Record<Momento, string> = {
  manha: cafeOutline,
  almoco: restaurantOutline,
  tarde: sunnyOutline,
  noite: moonOutline,
}

const route = useRoute()
const router = useRouter()
const roteiros = useRoteiros()
const roteiro = ref<Roteiro | null>(null)
const carregando = ref(true)

const subtitulo = computed(() => {
  const r = roteiro.value
  if (!r) return undefined
  if (r.plano) {
    const n = r.plano.dias.findIndex((d) => d.id === r.id) + 1
    const quando = quandoDoRoteiro(r.dia)
    return r.plano.dias.length > 1 ? `Dia ${n} de ${r.plano.dias.length}, ${quando}` : `Viagem, ${quando}`
  }
  return `Agenda livre ${quandoDoRoteiro(r.dia)}`
})
const contagem = computed(() => {
  const n = roteiro.value?.paradas.length ?? 0
  const meus = roteiro.value?.paradas.filter((p) => p.salvo).length ?? 0
  const verbo = roteiro.value?.plano ? 'marcou' : 'salvou'
  const lugares = (q: number) => (q === 1 ? `1 lugar que você ${verbo}` : `${q} lugares que você ${verbo}`)
  if (meus === n) return lugares(n)
  return `${lugares(meus)} e ${n - meus === 1 ? 'uma sugestão' : `${n - meus} sugestões`}`
})

function diaCurto(iso: string) {
  const d = dataDoDia(iso)
  const nome = nomeDoDia(iso)
  return `${nome[0].toUpperCase()}${nome.slice(1, 3)} ${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`
}

// Google Maps monta o caminho com as paradas na ordem do roteiro
const linkDoMapa = computed(() => {
  const paradas = roteiro.value?.paradas ?? []
  if (!paradas.length) return '#'
  const ponto = (p: Parada) => `${p.lugar.lat},${p.lugar.lng}`
  const url = new URL('https://www.google.com/maps/dir/')
  url.searchParams.set('api', '1')
  url.searchParams.set('destination', ponto(paradas[paradas.length - 1]))
  if (paradas.length > 1) url.searchParams.set('waypoints', paradas.slice(0, -1).map(ponto).join('|'))
  return url.toString()
})

function distancia(km: number) {
  if (km < 1) return `${Math.max(100, Math.round((km * 1000) / 100) * 100)} m até a próxima`
  return `${km.toLocaleString('pt-BR', { maximumFractionDigits: 1 })} km até a próxima`
}

function metaDaParada(p: Parada) {
  const resumo = resumoDoLugar(p.lugar)
  const horario = p.horario ? `aberto ${p.horario}` : ''
  return [resumo, horario].filter(Boolean).join(', ') || 'Lugar'
}

interface TextoDoIngresso {
  partes: { texto: string; forte?: boolean }[]
  nota: string
  link: { href: string; rotulo: string } | null
}

function conferido(i: Ingresso) {
  if (!i.conferido_em) return ''
  const d = new Date(i.conferido_em)
  const data = `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`
  return i.fonte === 'site' ? `Conferido no site oficial em ${data}. Pode ter mudado.` : `Segundo o OpenStreetMap, em ${data}.`
}

// o que o Chasque sabe do ingresso, dito com a fonte; sem nada a dizer, a linha nem aparece
function textoDoIngresso(p: Parada): TextoDoIngresso | null {
  const i = p.ingresso
  if (!i || i.estado === 'sem_fila' || i.estado === 'falhou') return null
  if (i.estado === 'pendente') {
    return { partes: [{ texto: 'Procurando o valor do ingresso no site oficial' }], nota: '', link: null }
  }
  const compra = i.link_compra ? { href: i.link_compra, rotulo: 'Comprar' } : null
  const site = i.site ? { href: i.site, rotulo: 'Site' } : null
  if (i.cobra === 'nao') return { partes: [{ texto: 'Entrada gratuita' }], nota: conferido(i), link: null }
  if (i.cobra === 'sim' && i.preco) {
    return { partes: [{ texto: 'Ingresso ' }, { texto: i.preco, forte: true }], nota: conferido(i), link: compra ?? site }
  }
  if (i.cobra === 'sim') {
    return {
      partes: [{ texto: compra ? 'Cobra entrada. O valor aparece na compra' : 'Cobra entrada. O valor está no site' }],
      nota: '',
      link: compra ?? site,
    }
  }
  if (site) return { partes: [{ texto: 'Entrada e valores no site oficial' }], nota: '', link: site }
  return null
}

// o leitor confere alguns lugares por minuto: enquanto algum estiver na fila, a tela pergunta de novo
let espera: ReturnType<typeof setTimeout> | undefined
const VOLTAS = 12
let voltas = 0
function vigiarIngressos() {
  clearTimeout(espera)
  const pendente = roteiro.value?.paradas.some((p) => p.ingresso?.estado === 'pendente')
  if (!pendente || voltas >= VOLTAS) return
  voltas += 1
  espera = setTimeout(async () => {
    try {
      const novo = await api<Roteiro>(`/roteiros/${roteiro.value!.id}/`)
      if (novo.id === roteiro.value?.id) roteiro.value = novo
    } catch {
      /* tenta na próxima volta */
    }
    vigiarIngressos()
  }, 20000)
}
onBeforeUnmount(() => clearTimeout(espera))

async function dispensar() {
  if (!roteiro.value) return
  const id = roteiro.value.id
  try {
    await api(`/roteiros/${id}/`, { method: 'DELETE' })
    roteiros.remover(id)
    await router.replace('/abas/sugestoes')
    const toast = await toastController.create({ message: 'Roteiro guardado na gaveta. Fica para outro fim de semana', duration: 2400, position: 'top' })
    await toast.present()
  } catch {
    const toast = await toastController.create({ message: 'Não foi possível tirar o roteiro.', duration: 2400, color: 'danger', position: 'top' })
    await toast.present()
  }
}

async function carregar() {
  carregando.value = !roteiro.value
  try {
    roteiro.value = await api<Roteiro>(`/roteiros/${route.params.id}/`)
    roteiros.marcarVisto(roteiro.value.id)
    voltas = 0
    vigiarIngressos()
  } catch {
    roteiro.value = null
  } finally {
    carregando.value = false
  }
}

onMounted(carregar)
// troca de dia da viagem: mesma tela, outro id. A rota é global no Ionic, então só vale a deste caminho.
watch(() => route.params.id, (novo) => {
  if (novo && route.path.startsWith('/abas/sugestoes/roteiro/') && Number(novo) !== roteiro.value?.id) void carregar()
})
</script>

<style scoped>
.dias {
  display: flex;
  gap: 8px;
  margin: 6px 16px 0;
}

.dias__dia {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 8px 6px;
  border-radius: 14px;
  color: var(--chasque-tinta-suave);
  background: var(--chasque-papel);
  text-decoration: none;
  transition: background 0.2s ease, color 0.2s ease;
}

.dias__dia.ativo {
  color: var(--chasque-faixa-texto);
  background: var(--chasque-faixa);
}

.dias__n {
  font-family: var(--chasque-fonte-titulo);
  font-size: 1rem;
  font-weight: 700;
}

.dias__quando {
  font-size: 0.78rem;
}

.abertura {
  margin: 10px 20px 8px;
  line-height: 1.5;
  color: var(--chasque-tinta-suave);
}

/* a trilha: uma linha de estrada de chão ligando os marcos do dia */
.trilha {
  position: relative;
  margin: 12px 16px 0;
  padding: 0;
  list-style: none;
}

.trilha::before {
  content: '';
  position: absolute;
  left: 21px;
  top: 30px;
  bottom: 42px;
  width: 3px;
  border-radius: 3px;
  background: repeating-linear-gradient(to bottom, var(--chasque-ocre) 0 9px, transparent 9px 16px);
  transform-origin: top;
  animation: estrada 0.9s 0.15s ease-out both;
}

.parada {
  position: relative;
  display: grid;
  grid-template-columns: 45px 1fr;
  column-gap: 12px;
  padding-bottom: 6px;
  animation: parada 0.45s ease-out both;
  animation-delay: calc(0.25s + var(--i) * 0.18s);
}

.parada__caminho {
  grid-column: 2;
  margin: 4px 0 8px;
  font-size: 0.8rem;
  color: var(--chasque-tinta-suave);
}

.parada__marco {
  grid-column: 1;
  position: relative;
  z-index: 1;
  width: 45px;
  height: 45px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-size: 21px;
  color: var(--chasque-sobre-ocre);
  background: var(--chasque-ocre);
  box-shadow: 0 0 0 5px var(--chasque-fundo);
}

.parada__corpo {
  grid-column: 2;
  min-width: 0;
}

.parada__momento {
  margin: 2px 0 6px;
  font-family: var(--chasque-fonte-titulo);
  font-size: 1.05rem;
  font-weight: 650;
  color: var(--chasque-tinta);
}

.parada__cartao {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 20px 12px 12px 14px;
  color: inherit;
  text-decoration: none;
  transition: transform 0.15s ease;
}

a.parada__cartao:active {
  transform: scale(0.98);
}

/* o motivo de ter salvo, embaixo do cartão: é o que lembra a pessoa por que aquela parada está ali */
.parada__intencao {
  margin: 8px 4px 2px;
  font-size: 0.85rem;
  line-height: 1.4;
  color: var(--chasque-tinta-suave);
  text-wrap: pretty;
}

.parada__intencao strong {
  font-weight: 650;
  color: var(--chasque-tinta);
}

/* o ingresso: uma linha abaixo do cartão, sem caixa própria, com o botão de compra à direita */
.ingresso {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 10px 4px 2px;
}

.ingresso__texto {
  flex: 1;
  display: flex;
  gap: 8px;
  margin: 0;
  font-size: 0.86rem;
  line-height: 1.4;
  color: var(--chasque-tinta-suave);
  text-wrap: pretty;
}

.ingresso__texto ion-icon {
  flex: none;
  margin-top: 2px;
  font-size: 1.05rem;
  color: var(--chasque-ocre);
}

.ingresso__texto strong {
  font-weight: 700;
  color: var(--chasque-tinta);
}

.ingresso__texto small {
  display: block;
  margin-top: 2px;
  font-size: 0.75rem;
  opacity: 0.85;
}

.ingresso__link {
  flex: none;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 8px 14px;
  border-radius: 999px;
  font-size: 0.82rem;
  font-weight: 700;
  color: var(--chasque-tinta);
  background: color-mix(in srgb, var(--chasque-ocre) 18%, transparent);
  text-decoration: none;
  transition: transform 0.15s ease;
}

.ingresso__link:active {
  transform: scale(0.96);
}

.parada__origem {
  flex: none;
  align-self: flex-start;
  padding: 4px 9px;
  border-radius: 999px;
  font-size: 0.72rem;
  font-weight: 700;
  background: var(--chasque-neblina);
  color: var(--chasque-tinta-suave);
}

.acoes {
  margin: 22px 16px 0;
  display: grid;
  gap: 6px;
}

.acoes .botao--texto {
  color: var(--chasque-tinta-suave);
}

.nota {
  margin: 10px 20px 28px;
  font-size: 0.8rem;
  line-height: 1.45;
  color: var(--chasque-tinta-suave);
  text-align: center;
}

@keyframes estrada {
  from {
    transform: scaleY(0);
  }
}

@keyframes parada {
  from {
    opacity: 0;
    transform: translateX(-10px);
  }
}

@media (max-width: 359px) {
  .parada__origem {
    display: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .trilha::before,
  .parada {
    animation: none;
  }
}
</style>
