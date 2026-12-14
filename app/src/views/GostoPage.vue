<template>
  <ion-page>
    <faixa titulo="Seu gosto" subtitulo="O que as suas visitas contam" voltar="/abas/conta" />

    <ion-content class="vale">
      <div v-if="carregando" class="ion-padding ion-text-center"><ion-spinner name="crescent" /></div>

      <template v-else-if="gosto">
        <vazio
          v-if="!gosto.linhas.length"
          pose="duvida"
          titulo="Seu gosto ainda está se formando"
          texto="Registre algumas visitas dizendo por que gostou, e o Chasque escreve aqui o que aprendeu com elas."
        >
          <router-link to="/abas/lugares/visita/nova" class="botao botao--noite gosto__registrar">Registrar visita</router-link>
        </vazio>

        <template v-else>
          <p class="gosto__intro">
            {{ origem }} Se alguma frase não tem a ver com você, esqueça o motivo e ele deixa de pesar nas sugestões.
          </p>

          <section v-for="grupo in grupos" :key="grupo.titulo" class="gosto__grupo">
            <h2 class="secao-titulo">{{ grupo.titulo }}</h2>
            <transition-group tag="ul" name="frase" class="gosto__frases">
              <li v-for="linha in grupo.linhas" :key="linha.tag" class="frase">
                <p class="frase__texto">
                  {{ linha.antes }} <mark class="frase__motivo">{{ linha.nome }}</mark>{{ linha.depois }}
                </p>
                <p v-if="linha.prova" class="frase__prova">{{ linha.prova }}</p>
                <button
                  type="button"
                  class="frase__esquecer"
                  :disabled="mudando === linha.tag"
                  :aria-label="`Esquecer ${linha.nome}`"
                  @click="esquecer(linha)"
                >
                  <ion-icon :icon="closeOutline" aria-hidden="true" />
                </button>
              </li>
            </transition-group>
          </section>
        </template>

        <section v-if="gosto.esquecidos.length" class="gosto__esquecidos">
          <h2 class="secao-titulo">Esquecidos</h2>
          <p class="secao-apoio">Não pesam nas sugestões. Toque em um para trazer de volta.</p>
          <transition-group tag="ul" name="volta" class="gosto__voltar">
            <li v-for="item in gosto.esquecidos" :key="item.tag">
              <button type="button" :disabled="mudando === item.tag" @click="lembrar(item.tag)">
                <ion-icon :icon="arrowUndoOutline" aria-hidden="true" />{{ item.nome }}
              </button>
            </li>
          </transition-group>
        </section>
      </template>

      <div class="gosto__fim" aria-hidden="true" />
      <p v-if="!carregando && !gosto" class="gosto__erro">Não deu para abrir o seu gosto agora. Tente de novo em instantes.</p>
    </ion-content>
  </ion-page>
</template>

<script setup lang="ts">
import { IonContent, IonIcon, IonPage, IonSpinner, onIonViewWillEnter, toastController } from '@ionic/vue'
import { arrowUndoOutline, closeOutline } from 'ionicons/icons'
import { computed, ref } from 'vue'
import Faixa from '@/components/Faixa.vue'
import Vazio from '@/components/Vazio.vue'
import { api } from '@/services/api'
import type { Gosto, LinhaGosto } from '@/types'

const GRUPOS: { titulo: string; tipos: LinhaGosto['tipo'][] }[] = [
  { titulo: 'O que faz a visita valer', tipos: ['gosta', 'ocasiao', 'expectativa'] },
  { titulo: 'O que você procura', tipos: ['pendente', 'contraste', 'declarada'] },
  { titulo: 'O que não combina com você', tipos: ['nao_curte'] },
]

const gosto = ref<Gosto | null>(null)
const carregando = ref(true)
const mudando = ref('')

const grupos = computed(() =>
  GRUPOS.map((g) => ({ titulo: g.titulo, linhas: (gosto.value?.linhas ?? []).filter((l) => g.tipos.includes(l.tipo)) }))
    .filter((g) => g.linhas.length),
)

const origem = computed(() => {
  const g = gosto.value
  if (!g) return ''
  const partes = []
  if (g.visitas) partes.push(g.visitas === 1 ? '1 visita' : `${g.visitas} visitas`)
  if (g.motivos_salvos) partes.push(g.motivos_salvos === 1 ? '1 link salvo com motivo' : `${g.motivos_salvos} links salvos com motivo`)
  return partes.length ? `Escrito a partir de ${partes.join(' e ')}.` : ''
})

async function avisar(mensagem: string, desfazer?: () => void) {
  const toast = await toastController.create({
    message: mensagem,
    duration: desfazer ? 4000 : 2400,
    position: 'top',
    color: desfazer ? undefined : 'danger',
    buttons: desfazer ? [{ text: 'Desfazer', handler: desfazer }] : [],
  })
  await toast.present()
}

async function mudar(tag: string, metodo: 'PUT' | 'DELETE') {
  mudando.value = tag
  try {
    gosto.value = await api<Gosto>(`/me/gosto/esquecidos/${tag}/`, { method: metodo })
    return true
  } catch {
    await avisar('Não deu para salvar. Tente de novo.')
    return false
  } finally {
    mudando.value = ''
  }
}

async function esquecer(linha: LinhaGosto) {
  if (await mudar(linha.tag, 'PUT')) await avisar(`${linha.nome} esquecido`, () => void mudar(linha.tag, 'DELETE'))
}

async function lembrar(tag: string) {
  await mudar(tag, 'DELETE')
}

onIonViewWillEnter(async () => {
  try {
    gosto.value = await api<Gosto>('/me/gosto/')
  } catch {
    gosto.value = null
  } finally {
    carregando.value = false
  }
})
</script>

<style scoped>
.gosto__intro {
  margin: 8px 20px 0;
  max-width: 34rem;
  line-height: 1.5;
  color: var(--chasque-tinta-suave);
}

.gosto__frases {
  position: relative;
  margin: 4px 0 0;
  padding: 0;
  list-style: none;
}

.frase {
  position: relative;
  padding: 10px 64px 12px 20px;
}

.frase__texto {
  margin: 0;
  font-family: var(--chasque-fonte-titulo);
  font-size: 1.14rem;
  font-weight: 450;
  line-height: 1.45;
  letter-spacing: -0.01em;
  color: var(--chasque-tinta);
  text-wrap: pretty;
}

/* o motivo é a palavra que o perfil usa: aparece como um marcador de texto, quebrando junto com a linha */
.frase__motivo {
  padding: 1px 6px;
  font-weight: 650;
  border-radius: 6px;
  color: inherit;
  background: color-mix(in srgb, var(--chasque-ocre) 26%, transparent);
  -webkit-box-decoration-break: clone;
  box-decoration-break: clone;
}

.frase__prova {
  margin: 4px 0 0;
  font-size: 0.82rem;
  color: var(--chasque-tinta-suave);
}

.frase__esquecer {
  position: absolute;
  top: 10px;
  right: 12px;
  width: 44px;
  height: 44px;
  display: grid;
  place-items: center;
  border: 0;
  border-radius: 50%;
  background: transparent;
  font-size: 20px;
  color: var(--chasque-tinta-suave);
  cursor: pointer;
  transition: background 0.15s ease, color 0.15s ease, transform 0.2s ease;
}

.frase__esquecer:hover,
.frase__esquecer:focus-visible {
  color: var(--chasque-tinta);
  background: var(--chasque-neblina);
}

.frase__esquecer:active {
  transform: rotate(90deg) scale(0.92);
}

.frase__esquecer:focus-visible {
  outline: 3px solid var(--chasque-ocre);
  outline-offset: 2px;
}

.gosto__voltar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 4px 20px 0;
  padding: 0;
  list-style: none;
}

.gosto__voltar button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 40px;
  padding: 0 14px;
  border: 1px dashed var(--chasque-tinta-suave);
  border-radius: 999px;
  background: transparent;
  font: inherit;
  font-size: 0.88rem;
  font-weight: 600;
  color: var(--chasque-tinta-suave);
  cursor: pointer;
}

.gosto__voltar button:focus-visible {
  outline: 3px solid var(--chasque-ocre);
  outline-offset: 2px;
}

.gosto__esquecidos {
  margin-top: 12px;
}

.gosto__registrar {
  display: inline-flex;
  width: auto;
  padding: 0 22px;
  text-decoration: none;
}

/* espaço para a última frase não ficar atrás do botão de adicionar */
.gosto__fim {
  height: 72px;
}

.gosto__erro {
  margin: 32px 20px;
  color: var(--chasque-tinta-suave);
}

/* a frase esquecida sai de lado e as de baixo sobem para o lugar dela */
.frase-leave-active {
  position: absolute;
  left: 0;
  right: 0;
  transition: opacity 0.3s ease, transform 0.3s ease;
}

.frase-leave-to {
  opacity: 0;
  transform: translateX(-24px);
}

.frase-enter-active,
.volta-enter-active {
  transition: opacity 0.35s ease, transform 0.35s ease;
}

.frase-enter-from,
.volta-enter-from {
  opacity: 0;
  transform: translateY(6px);
}

.frase-move,
.volta-move {
  transition: transform 0.3s ease;
}

.volta-leave-active {
  transition: opacity 0.2s ease;
}

.volta-leave-to {
  opacity: 0;
}

@media (prefers-reduced-motion: reduce) {
  .frase-leave-active,
  .frase-enter-active,
  .volta-enter-active,
  .volta-leave-active,
  .frase-move,
  .volta-move {
    transition: none;
  }
}
</style>
