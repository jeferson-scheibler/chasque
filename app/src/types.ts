export interface Lugar {
  id: number
  nome: string
  endereco: string
  cidade: string
  categoria: string
  categoria_nome: string
  lat: number
  lng: number
  aproximado: boolean
  fonte: 'osm' | 'overture' | 'usuario' | 'negocio'
  tags: string[]
  /** Motivos marcados por pelo menos 3 pessoas em visitas boas. Só a contagem, nunca quem. */
  motivos_comunidade: { slug: string; pessoas: number }[]
  distancia_m: number | null
  telefone: string
}

/** Por que a pessoa salvou o link: lido pela IA (pendente, pronta) ou confirmado por ela. */
export interface Intencao {
  id: number
  estado: 'pendente' | 'pronta' | 'confirmada'
  frase: string
  tags: string[]
  /** Lugar da base que o texto indica, quando não há dúvida. Some quando o salvo já tem lugar. */
  lugar_sugerido: Lugar | null
}

export interface Salvo {
  id: number
  origem: 'instagram'
  url: string
  tipo: 'post' | 'reel' | 'perfil'
  perfil: string
  texto: string
  lugar: Lugar | null
  visitado: boolean
  intencao: Intencao | null
  criado_em: string
  /** Só na resposta do POST: o link já estava na lista. */
  ja_salvo?: boolean
}

/** Lugar que a pessoa já tem: ligado a um link salvo ou com visita registrada. */
export interface MeuLugar extends Lugar {
  links: number
  visitado: boolean
}

export type Ocasiao = 'sozinho' | 'casal' | 'familia' | 'amigos' | 'trabalho' | 'grupo'

export interface Registro {
  id: number
  lugar: Lugar
  visitado_em: string
  ocasiao: Ocasiao
  nota: number
  tags: string[]
  motivo: string
  /** true: só a pessoa vê; false: pessoas de confiança também */
  privado: boolean
  /** O motivo de ter salvo o link de onde a visita veio, e se ele valeu. */
  intencao_id: number | null
  intencao: { frase: string; tags: string[] } | null
  expectativa: '' | 'sim' | 'meio' | 'nao'
  criado_em: string
}

/** O que uma pessoa vê da outra: nome e iniciais, nunca e-mail. */
export interface Pessoa {
  id: number
  nome: string
  iniciais: string
}

export interface Motivo {
  slug: string
  nome: string
  grupo: string
  grupo_nome: string
}

/** Rótulo de cada nota, de 1 a 5 sóis. */
export const NOTAS = ['', 'Não gostei', 'Podia ser melhor', 'Foi ok', 'Gostei', 'Amei, voltaria sempre']

export interface Cidade {
  id: number
  nome: string
  lat: number
  lng: number
}

export interface Pagina<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export const NOME_DO_TIPO: Record<Salvo['tipo'], string> = {
  post: 'Post do Instagram',
  reel: 'Reel do Instagram',
  perfil: 'Perfil do Instagram',
}

/** "Café em Lajeado", "Café" ou "Lajeado", conforme o que o lugar tiver. */
export function resumoDoLugar(lugar: Lugar): string {
  if (lugar.categoria_nome && lugar.cidade) return `${lugar.categoria_nome} em ${lugar.cidade}`
  return lugar.categoria_nome || lugar.cidade
}

export type Momento = 'manha' | 'almoco' | 'tarde' | 'noite'

export const NOME_DO_MOMENTO: Record<Momento, string> = {
  manha: 'Manhã',
  almoco: 'Almoço',
  tarde: 'Tarde',
  noite: 'Noite',
}

export interface Parada {
  lugar: Lugar
  momento: Momento
  /** Veio da lista da pessoa; senão é uma sugestão do Chasque. */
  salvo: boolean
  salvo_id: number | null
  /** Por que a pessoa quis ir, do link salvo (lido pela IA ou confirmado). Vazio quando não há. */
  intencao: string
  horario: string
  km_da_anterior: number | null
  /** Só nos dias de viagem e só para passeio: cobra entrada? quanto? onde comprar? Null para restaurante. */
  ingresso?: Ingresso | null
}

export interface Ingresso {
  /** sem_fila: roteiro antigo, nunca pedido. pendente: o Chasque ainda vai ler. falhou: não deu. */
  estado: 'sem_fila' | 'pendente' | 'pronto' | 'falhou'
  cobra?: '' | 'sim' | 'nao'
  /** Como o site escreve, ex.: "Adulto: R$ 95,00". */
  preco?: string
  link_compra?: string
  site?: string
  /** osm: veio do mapa. site: lido no site oficial. */
  fonte?: '' | 'osm' | 'site'
  conferido_em?: string | null
}

export interface Roteiro {
  id: number
  dia: string
  cidade: string
  viagem: boolean
  visto: boolean
  paradas: Parada[]
  /** Dia de uma viagem montada pela pessoa (Planejar viagem), com os outros dias dela. */
  plano: { id: number; dias: { id: number; dia: string }[] } | null
}

export type EstadoAgenda =
  | { conectada: false }
  | { conectada: true; servico: string; lida_em: string | null; erro: string; dias_livres: string[] }

/** Uma frase do perfil de gosto (tela Seu gosto). O motivo vai entre `antes` e `depois`. */
export interface LinhaGosto {
  tag: string
  nome: string
  tipo: 'gosta' | 'expectativa' | 'pendente' | 'contraste' | 'ocasiao' | 'nao_curte' | 'declarada'
  antes: string
  depois: string
  prova: string
}

export interface Gosto {
  linhas: LinhaGosto[]
  esquecidos: { tag: string; nome: string }[]
  visitas: number
  motivos_salvos: number
}

export interface CidadeProxima {
  id: number
  nome: string
  lugares: number
  km: number
}

export interface Viagem {
  id: number
  cidade_base: { id: number; nome: string }
  cidades: { id: number; nome: string }[]
  inicio: string
  dias: number
  quero: { id: number; nome: string; categoria: string }[]
  pulados: number
  roteiros: { id: number; dia: string }[]
  sobras?: { id: number; nome: string }[]
}

/** Uma carta do baralho da viagem. */
export interface CartaViagem {
  lugar: Lugar
  grupo: 'passeio' | 'comida' | 'outro'
  motivos: string[]
  combina: string[]
  salvo: boolean
  visitado: boolean
  km_da_base: number
  horario: string
}
