<template>
  <ion-page>
    <faixa titulo="Viagem" subtitulo="Cidades e dias, depois os lugares" voltar="/abas/sugestoes" />

    <ion-content class="vale">
      <router-link v-if="atual" :to="`/abas/sugestoes/viagem/${atual.id}`" class="continuar cartao-rs">
        <span class="linha__icone"><ion-icon :icon="mapOutline" aria-hidden="true" /></span>
        <span class="linha__texto">
          <span class="linha__titulo">Continuar a viagem para {{ atual.cidade_base.nome }}</span>
          <span class="linha__meta">{{ resumoAtual }}</span>
        </span>
        <ion-icon :icon="chevronForward" class="linha__seta" aria-hidden="true" />
      </router-link>

      <form class="plano" novalidate @submit.prevent="comecar">
        <h2 class="secao-titulo">Onde você vai ficar?</h2>
        <div class="plano__campo">
          <escolher-cidade v-model="baseId" :cidades="todas" />
        </div>

        <template v-if="baseId">
          <h2 class="secao-titulo">Cidades que você quer conhecer</h2>
          <p class="secao-apoio">As mais perto primeiro. O baralho junta os lugares de todas as marcadas.</p>
          <div v-if="buscandoPerto" class="ion-padding ion-text-center"><ion-spinner name="crescent" /></div>
          <div v-else class="plano__cidades">
            <escolhas v-model="cidadesMarcadas" :opcoes="opcoesDeCidade" multipla rotulo="Cidades" />
          </div>

          <h2 class="secao-titulo">Quando</h2>
          <div class="plano__dias" role="radiogroup" aria-label="Primeiro dia">
            <button
              v-for="d in diasRapidos"
              :key="d.valor"
              type="button"
              role="radio"
              :aria-checked="inicio === d.valor"
              :class="{ ativa: inicio === d.valor }"
              @click="inicio = d.valor"
            >
              {{ d.rotulo }}
            </button>
            <label class="plano__outro" :class="{ ativa: inicio && !diasRapidos.some((d) => d.valor === inicio) }">
              <span>Outro dia</span>
              <input v-model="inicio" type="date" :min="isoDe(new Date())" aria-label="Primeiro dia da viagem" />
            </label>
          </div>
          <div class="plano__dias" role="radiogroup" aria-label="Quantos dias">
            <button
              v-for="n in [1, 2, 3]"
              :key="n"
              type="button"
              role="radio"
              :aria-checked="dias === n"
              :class="{ ativa: dias === n }"
              @click="dias = n"
            >
              {{ n === 1 ? '1 dia' : `${n} dias` }}
            </button>
          </div>

          <p v-if="erro" class="mensagem-erro" role="alert">{{ erro }}</p>
          <button type="submit" class="botao botao--sol plano__ir" :disabled="!pronto || enviando">
            <ion-spinner v-if="enviando" name="crescent" />
            {{ enviando ? 'Embaralhando...' : 'Montar o baralho' }}
          </button>
        </template>
      </form>
    </ion-content>
  </ion-page>
</template>

<script setup lang="ts">
import { IonContent, IonIcon, IonPage, IonSpinner, onIonViewWillEnter } from '@ionic/vue'
import { chevronForward, mapOutline } from 'ionicons/icons'
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import EscolherCidade from '@/components/EscolherCidade.vue'
import Escolhas from '@/components/Escolhas.vue'
import Faixa from '@/components/Faixa.vue'
import { api, ErroApi } from '@/services/api'
import type { Cidade, CidadeProxima, Viagem } from '@/types'

const DIAS = ['Domingo', 'Segunda', 'Terça', 'Quarta', 'Quinta', 'Sexta', 'Sábado']

const router = useRouter()
const todas = ref<Cidade[]>([])
const perto = ref<CidadeProxima[]>([])
const atual = ref<Viagem | null>(null)
const baseId = ref<number | null>(null)
const cidadesMarcadas = ref<string[]>([])
const buscandoPerto = ref(false)
const inicio = ref('')
const dias = ref(1)
const enviando = ref(false)
const erro = ref('')

function isoDe(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

function rotuloDe(d: Date) {
  return `${DIAS[d.getDay()]} ${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`
}

/** O próximo sábado e o domingo dele, e amanhã quando não for um dos dois. */
const diasRapidos = computed(() => {
  const hoje = new Date()
  const sabado = new Date(hoje)
  sabado.setDate(hoje.getDate() + (((6 - hoje.getDay()) + 7) % 7 || 7))
  const domingo = new Date(sabado)
  domingo.setDate(sabado.getDate() + 1)
  const amanha = new Date(hoje)
  amanha.setDate(hoje.getDate() + 1)
  const lista = [sabado, domingo]
  if (![sabado, domingo].some((d) => d.toDateString() === amanha.toDateString())) lista.unshift(amanha)
  return lista.map((d) => ({ valor: isoDe(d), rotulo: d.toDateString() === amanha.toDateString() ? `Amanhã, ${rotuloDe(d).toLowerCase()}` : rotuloDe(d) }))
})

const opcoesDeCidade = computed(() =>
  perto.value.map((c) => ({
    valor: String(c.id),
    rotulo: c.id === baseId.value ? `${c.nome}, onde você fica` : `${c.nome}, ${c.km} km`,
  })),
)

const pronto = computed(() => !!baseId.value && cidadesMarcadas.value.length > 0 && !!inicio.value)

const resumoAtual = computed(() => {
  const v = atual.value
  if (!v) return ''
  const n = v.quero.length
  const marcados = n === 0 ? 'nenhum lugar marcado ainda' : n === 1 ? '1 lugar marcado' : `${n} lugares marcados`
  return `${v.cidades.map((c) => c.nome).join(', ')}, ${marcados}`
})

watch(baseId, async (id) => {
  perto.value = []
  cidadesMarcadas.value = []
  if (!id) return
  buscandoPerto.value = true
  try {
    perto.value = await api<CidadeProxima[]>(`/viagens/cidades/?base=${id}`)
    // a cidade onde a pessoa fica e a mais perto dela já vêm marcadas
    cidadesMarcadas.value = perto.value.slice(0, 2).map((c) => String(c.id))
  } finally {
    buscandoPerto.value = false
  }
})

async function comecar() {
  if (!pronto.value) return
  enviando.value = true
  erro.value = ''
  try {
    const viagem = await api<Viagem>('/viagens/', {
      method: 'POST',
      json: { cidade_base: baseId.value, cidades: cidadesMarcadas.value.map(Number), inicio: inicio.value, dias: dias.value },
    })
    await router.replace(`/abas/sugestoes/viagem/${viagem.id}`)
  } catch (e) {
    erro.value = e instanceof ErroApi ? e.message : 'Não deu para montar a viagem agora.'
  } finally {
    enviando.value = false
  }
}

onIonViewWillEnter(async () => {
  if (!inicio.value) inicio.value = diasRapidos.value.find((d) => !d.rotulo.startsWith('Amanhã'))?.valor ?? ''
  const [cidades, viagem] = await Promise.all([
    todas.value.length ? Promise.resolve(todas.value) : api<Cidade[]>('/cidades/').catch(() => [] as Cidade[]),
    api<Viagem | null>('/viagens/').catch(() => null),
  ])
  todas.value = cidades
  atual.value = viagem
})
</script>

<style scoped>
.continuar {
  display: flex;
  align-items: center;
  gap: 14px;
  margin: 8px 16px 4px;
  padding: 22px 14px 14px 16px;
  color: inherit;
  text-decoration: none;
}

.plano__campo,
.plano__cidades {
  margin: 4px 16px 0;
}

.plano__dias {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 8px 16px 0;
}

.plano__dias button,
.plano__outro {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 42px;
  padding: 0 16px;
  border: 1px solid var(--chasque-neblina);
  border-radius: 999px;
  background: var(--chasque-papel);
  font: inherit;
  font-size: 0.9rem;
  font-weight: 600;
  color: var(--chasque-tinta);
  cursor: pointer;
}

.plano__dias .ativa {
  border-color: var(--chasque-faixa);
  color: var(--chasque-faixa-texto);
  background: var(--chasque-faixa);
}

.plano__outro input {
  border: 0;
  background: transparent;
  font: inherit;
  color: inherit;
  max-width: 9.5rem;
}

.plano__ir {
  width: calc(100% - 32px);
  margin: 28px 16px 0;
}

.mensagem-erro {
  margin: 16px 20px 0;
}
</style>
