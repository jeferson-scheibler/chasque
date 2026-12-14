<template>
  <ion-page>
    <faixa :titulo="titulo" :subtitulo="subtitulo" voltar="/abas/sugestoes/viagem" :arvores="false" />

    <ion-content class="vale">
      <div v-if="carregando" class="ion-padding ion-text-center"><ion-spinner name="crescent" /></div>

      <vazio
        v-else-if="!viagem"
        ilustracao="mapa"
        titulo="Essa viagem não está mais aqui"
        texto="Ela pode ter sido apagada. Monte outra em poucos toques."
      >
        <router-link to="/abas/sugestoes/viagem" class="botao botao--noite botao--compacto" replace>Planejar viagem</router-link>
      </vazio>

      <template v-else>
        <p class="ajuda">Arraste para a direita o que você quer conhecer e para a esquerda o que não quer.</p>

        <div class="mesa" :class="{ 'mesa--vazia': !cartas.length }">
          <template v-if="cartas.length">
            <article
              v-for="(c, i) in visiveis"
              :key="c.lugar.id"
              class="carta"
              :class="[`carta--${c.grupo}`, { 'carta--topo': i === 0, 'carta--solta': i === 0 && !arrastando }]"
              :style="estiloDa(i)"
              :aria-hidden="i > 0"
              @pointerdown="i === 0 && pegar($event)"
              @pointermove="i === 0 && mover($event)"
              @pointerup="i === 0 && soltar()"
              @pointercancel="i === 0 && voltar()"
            >
              <div class="carta__papel">
                <div class="carta__janela" aria-hidden="true">
                  <ion-icon :icon="iconeDaCategoria(c.lugar.categoria)" class="carta__icone" />
                  <span class="carta__onde">{{ c.lugar.cidade }}</span>
                </div>
                <div class="carta__texto">
                  <p class="carta__tipo">{{ c.lugar.categoria_nome || 'Lugar' }}</p>
                  <h2 class="carta__nome">{{ c.lugar.nome }}</h2>
                  <p class="carta__meta">{{ distanciaDa(c) }}</p>
                  <p class="carta__meta">
                    <ion-icon :icon="timeOutline" aria-hidden="true" />{{ c.horario ? `Aberto ${c.horario}` : 'Sem horário no mapa' }}
                  </p>
                  <p v-if="c.salvo || c.visitado" class="carta__selo">
                    {{ c.salvo ? 'Está na sua lista' : 'Você já foi aqui' }}
                  </p>
                  <ul v-if="motivosDa(c).length" class="carta__motivos" aria-label="Motivos">
                    <li v-for="m in motivosDa(c)" :key="m" :class="{ combina: c.combina.includes(m) }">{{ motivos.nome(m) }}</li>
                  </ul>
                </div>
              </div>
              <span v-if="i === 0" class="carimbo carimbo--quero" :style="{ opacity: forca('quero') }" aria-hidden="true">Quero</span>
              <span v-if="i === 0" class="carimbo carimbo--pular" :style="{ opacity: forca('pular') }" aria-hidden="true">Pular</span>
            </article>
          </template>

          <div v-else-if="buscando" class="ion-padding ion-text-center"><ion-spinner name="crescent" /></div>
          <div v-else class="fim">
            <h2>Você viu todos os lugares</h2>
            <p>{{ viagem.quero.length ? 'Agora é só montar o roteiro.' : 'Nenhum marcado. Desfaça uma carta ou volte e escolha outras cidades.' }}</p>
          </div>
        </div>

        <div class="controles" :class="{ 'controles--sem-carta': !cartas.length }">
          <button type="button" class="controle controle--pular" :disabled="!cartas.length || !!saindo" aria-label="Pular" @click="decidir(false)">
            <ion-icon :icon="closeOutline" aria-hidden="true" />
          </button>
          <button type="button" class="controle controle--desfazer" :disabled="!historico.length || !!saindo" aria-label="Desfazer a última" @click="desfazer">
            <ion-icon :icon="arrowUndoOutline" aria-hidden="true" />
          </button>
          <button type="button" class="controle controle--quero" :disabled="!cartas.length || !!saindo" aria-label="Quero conhecer" @click="decidir(true)">
            <ion-icon :icon="heart" aria-hidden="true" />
          </button>
        </div>

        <section class="marcados" aria-live="polite">
          <p class="marcados__conta">
            <strong>{{ viagem.quero.length }}</strong>
            {{ viagem.quero.length === 1 ? 'lugar marcado' : 'lugares marcados' }}<span v-if="restantes">,
            {{ restantes === 1 ? '1 carta' : `${restantes} cartas` }} pela frente</span>
          </p>
          <button type="button" class="botao botao--sol marcados__montar" :disabled="!viagem.quero.length || montando" @click="montar">
            <ion-spinner v-if="montando" name="crescent" />
            {{ montando ? 'Montando...' : viagem.roteiros.length ? 'Montar o roteiro de novo' : 'Montar o roteiro' }}
          </button>
          <router-link
            v-if="viagem.roteiros.length && !montando"
            :to="`/abas/sugestoes/roteiro/${viagem.roteiros[0].id}`"
            class="botao botao--texto marcados__ver"
          >
            Ver o roteiro já montado
          </router-link>
        </section>
      </template>
    </ion-content>
  </ion-page>
</template>

<script setup lang="ts">
import { IonContent, IonIcon, IonPage, IonSpinner, onIonViewWillEnter, onIonViewWillLeave, toastController } from '@ionic/vue'
import { arrowUndoOutline, closeOutline, heart, timeOutline } from 'ionicons/icons'
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Faixa from '@/components/Faixa.vue'
import Vazio from '@/components/Vazio.vue'
import { iconeDaCategoria } from '@/categorias'
import { api } from '@/services/api'
import { useMotivos } from '@/stores/motivos'
import { quandoDoRoteiro, useRoteiros } from '@/stores/roteiros'
import type { CartaViagem, Viagem } from '@/types'

const LIMIAR = 110 // px arrastados para a carta sair
const VELOCIDADE = 0.6 // px/ms: um peteleco rápido também vale
const SAIDA_MS = 260
const POUCAS = 4 // abaixo disso, busca mais cartas
const VISIVEIS = 3

const route = useRoute()
const router = useRouter()
const roteiros = useRoteiros()
const motivos = useMotivos()
const viagem = ref<Viagem | null>(null)
const cartas = ref<CartaViagem[]>([])
const restantes = ref(0)
const historico = ref<{ carta: CartaViagem; quer: boolean }[]>([])
const carregando = ref(true)
const buscando = ref(false)
const montando = ref(false)

// arrasto da carta de cima
const dx = ref(0)
const dy = ref(0)
const arrastando = ref(false)
const saindo = ref<'quero' | 'pular' | null>(null)
let origemX = 0
let origemY = 0
let inicio = 0
const escolhidos = new Set<number>()

const id = computed(() => Number(route.params.id))
const visiveis = computed(() => cartas.value.slice(0, VISIVEIS))

function nomes(lista: string[]) {
  return lista.length <= 1 ? lista.join('') : `${lista.slice(0, -1).join(', ')} e ${lista[lista.length - 1]}`
}

const titulo = computed(() => (viagem.value ? nomes(viagem.value.cidades.map((c) => c.nome)) : 'Viagem'))
const subtitulo = computed(() => {
  const v = viagem.value
  if (!v) return undefined
  const quando = quandoDoRoteiro(v.inicio)
  return `${quando[0].toUpperCase()}${quando.slice(1)}${v.dias > 1 ? `, ${v.dias} dias` : ''}`
})

function distanciaDa(c: CartaViagem) {
  const base = viagem.value?.cidade_base.nome
  if (!base || c.km_da_base < 1) return `Em ${c.lugar.cidade || base}`
  const km = c.km_da_base.toLocaleString('pt-BR', { maximumFractionDigits: c.km_da_base < 10 ? 1 : 0 })
  return `${c.lugar.cidade || 'Região'}, a ${km} km do centro de ${base}`
}

function motivosDa(c: CartaViagem) {
  const resto = c.motivos.filter((m) => !c.combina.includes(m))
  return [...c.combina, ...resto].slice(0, 4)
}

function forca(lado: 'quero' | 'pular') {
  if (saindo.value) return saindo.value === lado ? 1 : 0
  const v = lado === 'quero' ? dx.value : -dx.value
  return Math.max(0, Math.min(1, v / (LIMIAR * 0.8)))
}

function estiloDa(i: number) {
  if (i === 0) {
    return { transform: `translate(${dx.value}px, ${dy.value}px) rotate(${dx.value * 0.05}deg)`, zIndex: VISIVEIS }
  }
  // as de baixo sobem um pouco enquanto a de cima vai embora
  const avanco = Math.min(1, Math.abs(dx.value) / LIMIAR)
  const nivel = Math.max(0, i - avanco)
  return { transform: `translateY(${nivel * 12}px) scale(${1 - nivel * 0.045})`, zIndex: VISIVEIS - i }
}

function pegar(e: PointerEvent) {
  if (saindo.value || e.button > 0) return
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
  arrastando.value = true
  origemX = e.clientX
  origemY = e.clientY
  inicio = performance.now()
}

function mover(e: PointerEvent) {
  if (!arrastando.value) return
  dx.value = e.clientX - origemX
  dy.value = (e.clientY - origemY) * 0.35
}

function voltar() {
  arrastando.value = false
  dx.value = 0
  dy.value = 0
}

function soltar() {
  if (!arrastando.value) return
  arrastando.value = false
  const velocidade = dx.value / Math.max(1, performance.now() - inicio)
  if (Math.abs(dx.value) > LIMIAR || (Math.abs(velocidade) > VELOCIDADE && Math.abs(dx.value) > 30)) {
    void decidir(dx.value > 0)
  } else {
    voltar()
  }
}

async function avisar(mensagem: string, cor?: string) {
  const toast = await toastController.create({ message: mensagem, duration: 3200, position: 'top', color: cor })
  await toast.present()
}

async function decidir(quer: boolean) {
  const carta = cartas.value[0]
  if (!carta || saindo.value || !viagem.value) return
  saindo.value = quer ? 'quero' : 'pular'
  dx.value = (quer ? 1 : -1) * window.innerWidth * 1.1
  dy.value += 30
  navigator.vibrate?.(8)
  await new Promise((r) => setTimeout(r, SAIDA_MS))

  cartas.value.shift()
  escolhidos.add(carta.lugar.id)
  historico.value.push({ carta, quer })
  restantes.value = Math.max(0, restantes.value - 1)
  if (quer) viagem.value.quero.unshift({ id: carta.lugar.id, nome: carta.lugar.nome, categoria: carta.lugar.categoria })
  else viagem.value.pulados += 1
  saindo.value = null
  dx.value = 0
  dy.value = 0

  try {
    viagem.value = await api<Viagem>(`/viagens/${id.value}/escolhas/`, {
      method: 'POST',
      json: { lugar_id: carta.lugar.id, quer },
    })
  } catch {
    // a carta volta para o topo: a escolha não foi guardada
    historico.value.pop()
    escolhidos.delete(carta.lugar.id)
    cartas.value.unshift(carta)
    await recarregarViagem()
    await avisar('Sem conexão: a escolha não foi guardada.', 'danger')
    return
  }
  if (cartas.value.length < POUCAS) void buscarCartas()
}

async function desfazer() {
  const ultima = historico.value.pop()
  if (!ultima) return
  try {
    viagem.value = await api<Viagem>(`/viagens/${id.value}/escolhas/${ultima.carta.lugar.id}/`, { method: 'DELETE' })
    escolhidos.delete(ultima.carta.lugar.id)
    cartas.value.unshift(ultima.carta)
    restantes.value += 1
  } catch {
    historico.value.push(ultima)
    await avisar('Sem conexão: não deu para desfazer.', 'danger')
  }
}

async function buscarCartas() {
  if (buscando.value) return
  buscando.value = true
  try {
    const dados = await api<{ restantes: number; cartas: CartaViagem[] }>(`/viagens/${id.value}/baralho/`)
    const ja = new Set(cartas.value.map((c) => c.lugar.id))
    cartas.value.push(...dados.cartas.filter((c) => !ja.has(c.lugar.id) && !escolhidos.has(c.lugar.id)))
    restantes.value = dados.restantes
  } catch {
    // sem rede: segue com as cartas que tem
  } finally {
    buscando.value = false
  }
}

async function recarregarViagem() {
  try {
    viagem.value = await api<Viagem>(`/viagens/${id.value}/`)
  } catch {
    viagem.value = null
  }
}

async function montar() {
  if (!viagem.value) return
  montando.value = true
  try {
    const feita = await api<Viagem>(`/viagens/${id.value}/roteiro/`, { method: 'POST' })
    viagem.value = feita
    void roteiros.carregar()
    if (feita.sobras?.length) {
      const lista = nomes(feita.sobras.map((s) => s.nome))
      await avisar(`Não couberam nos dias: ${lista}. Tire outros ou aumente a viagem.`)
    }
    if (feita.roteiros.length) await router.push(`/abas/sugestoes/roteiro/${feita.roteiros[0].id}`)
  } catch {
    await avisar('Não deu para montar o roteiro agora.', 'danger')
  } finally {
    montando.value = false
  }
}

function teclas(e: KeyboardEvent) {
  if (e.target instanceof HTMLInputElement) return
  if (e.key === 'ArrowRight') void decidir(true)
  else if (e.key === 'ArrowLeft') void decidir(false)
}

onIonViewWillEnter(async () => {
  window.addEventListener('keydown', teclas)
  void motivos.carregar()
  carregando.value = !viagem.value
  cartas.value = []
  historico.value = []
  escolhidos.clear()
  await recarregarViagem()
  if (viagem.value) await buscarCartas()
  carregando.value = false
})

onIonViewWillLeave(() => window.removeEventListener('keydown', teclas))
</script>

<style scoped>
.ajuda {
  margin: 4px 20px 0;
  font-size: 0.9rem;
  line-height: 1.45;
  color: var(--chasque-tinta-suave);
}

.mesa {
  position: relative;
  height: clamp(340px, 50vh, 460px);
  margin: 16px 20px 0;
}

.carta {
  position: absolute;
  inset: 0;
  touch-action: pan-y;
  user-select: none;
  -webkit-user-select: none;
  filter: drop-shadow(0 10px 22px rgb(20 28 51 / 0.16));
  transition: transform 0.35s cubic-bezier(0.2, 0.9, 0.3, 1.15);
  will-change: transform;
}

.carta--topo {
  cursor: grab;
}

.carta--topo:not(.carta--solta) {
  cursor: grabbing;
  transition: none;
}

/* o papel leva a divisa norte do RS no topo, como os outros cartões do app */
.carta__papel {
  height: 100%;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border-radius: 6px 6px 22px 22px;
  background: var(--chasque-papel);
  -webkit-mask: var(--borda-rs);
  mask: var(--borda-rs);
}

.carta__janela {
  position: relative;
  flex: 0 0 42%;
  display: grid;
  place-items: center;
  color: var(--chasque-faixa-texto);
  background:
    radial-gradient(circle at 70% 20%, rgb(255 255 255 / 0.18), transparent 55%),
    var(--carta-cor, var(--chasque-faixa));
}

.carta--passeio {
  --carta-cor: var(--chasque-campo);
}

.carta--comida {
  --carta-cor: var(--chasque-ocre);
}

.carta--comida .carta__janela {
  color: var(--chasque-sobre-ocre);
}

.carta__icone {
  font-size: clamp(64px, 18vw, 92px);
  opacity: 0.92;
}

.carta__onde {
  position: absolute;
  left: 16px;
  bottom: 12px;
  font-size: 0.8rem;
  font-weight: 700;
  opacity: 0.85;
}

.carta__texto {
  flex: 1;
  min-height: 0;
  padding: 16px 18px 18px;
  overflow: hidden;
}

.carta__tipo {
  margin: 0;
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--chasque-tinta-suave);
}

.carta__nome {
  margin: 2px 0 8px;
  font-family: var(--chasque-fonte-titulo);
  font-size: clamp(1.35rem, 6vw, 1.7rem);
  font-weight: 700;
  line-height: 1.12;
  letter-spacing: -0.015em;
  color: var(--chasque-tinta);
  text-wrap: balance;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.carta__meta {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 2px 0 0;
  font-size: 0.86rem;
  color: var(--chasque-tinta-suave);
}

.carta__selo {
  display: inline-block;
  margin: 10px 0 0;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 700;
  color: var(--chasque-faixa-texto);
  background: var(--chasque-faixa);
}

.carta__motivos {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 12px 0 0;
  padding: 0;
  list-style: none;
}

.carta__motivos li {
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--chasque-tinta);
  background: var(--chasque-neblina);
}

.carta__motivos li.combina {
  background: color-mix(in srgb, var(--chasque-ocre) 30%, transparent);
}

/* carimbo que aparece conforme a carta vai para um lado */
.carimbo {
  position: absolute;
  top: 26px;
  padding: 4px 14px;
  border: 3px solid currentColor;
  border-radius: 10px;
  font-family: var(--chasque-fonte-titulo);
  font-size: 1.7rem;
  font-weight: 800;
  letter-spacing: 0.02em;
  background: var(--chasque-papel);
  box-shadow: 0 4px 14px rgb(20 28 51 / 0.18);
  pointer-events: none;
}

.carimbo--quero {
  left: 18px;
  color: var(--chasque-ocre);
  transform: rotate(-14deg);
}

.carimbo--pular {
  right: 18px;
  color: var(--chasque-tinta);
  transform: rotate(12deg);
}

.fim {
  height: 100%;
  display: grid;
  place-content: center;
  padding: 24px;
  text-align: center;
  border: 2px dashed var(--chasque-neblina);
  border-radius: 22px;
}

.fim h2 {
  margin: 0 0 6px;
  font-family: var(--chasque-fonte-titulo);
  font-size: 1.3rem;
  color: var(--chasque-tinta);
}

.fim p {
  margin: 0;
  color: var(--chasque-tinta-suave);
}

.mesa--vazia {
  height: 220px;
}

.controles {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 22px;
  margin-top: 22px;
}

.controle {
  display: grid;
  place-items: center;
  border: 0;
  border-radius: 50%;
  cursor: pointer;
  transition: transform 0.15s ease, opacity 0.2s ease;
}

.controle:active:not(:disabled) {
  transform: scale(0.9);
}

.controle:disabled {
  opacity: 0.35;
  cursor: default;
}

.controle:focus-visible {
  outline: 3px solid var(--chasque-ocre);
  outline-offset: 3px;
}

.controle--pular,
.controle--quero {
  width: 64px;
  height: 64px;
  font-size: 30px;
}

.controle--pular {
  color: var(--chasque-tinta);
  background: var(--chasque-papel);
  box-shadow: 0 6px 16px rgb(20 28 51 / 0.12);
}

.controle--quero {
  color: var(--chasque-sobre-ocre);
  background: var(--chasque-ocre);
  box-shadow: 0 8px 20px color-mix(in srgb, var(--chasque-ocre) 45%, transparent);
}

.controle--desfazer {
  width: 44px;
  height: 44px;
  font-size: 20px;
  color: var(--chasque-tinta-suave);
  background: var(--chasque-neblina);
}

.controles--sem-carta .controle--pular,
.controles--sem-carta .controle--quero {
  display: none;
}

.marcados {
  margin: 22px 16px 0;
  padding-bottom: 72px; /* a última linha não fica atrás do botão de adicionar */
  text-align: center;
}

.marcados__conta {
  margin: 0 0 12px;
  color: var(--chasque-tinta-suave);
}

.marcados__conta strong {
  font-family: var(--chasque-fonte-titulo);
  font-size: 1.25rem;
  color: var(--chasque-tinta);
}

.marcados__montar {
  width: 100%;
}

.marcados__ver {
  display: inline-block;
  width: auto;
  margin-top: 8px;
  color: var(--chasque-tinta-suave);
  text-decoration: underline;
  text-underline-offset: 4px;
}

@media (prefers-reduced-motion: reduce) {
  .carta {
    transition: none;
  }
}
</style>
