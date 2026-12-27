// Comunicación con la API de FastAPI. Los tipos siguen la respuesta del backend.

export interface Hallazgo {
  categoria: string
  certeza: string
  confianza: number
  nivel: string
  enmascarado: boolean
  marcador: string | null
  revisar: boolean
  inicio: number
  fin: number
  inicio_utf16: number
  fin_utf16: number
  vista: string
  ubicacion: { tipo: string; celda?: string; hoja?: string }
}

export interface Advertencia {
  grupo: string
  referencia: string
  advertencia: string
  recomendacion: string
}

export interface ResultadoTexto {
  texto_protegido: string
  nivel_global: string
  hallazgos: Hallazgo[]
  advertencias: Advertencia[]
}

export interface ResultadoArchivo {
  nombre_salida: string
  nivel_global: string
  alerta_volumen: boolean
  resumen: { celdas_analizadas: number; celdas_con_hallazgos: number; filas_afectadas: number }
  hallazgos: Hallazgo[]
  advertencias: Advertencia[]
  limitaciones: string[]
  vista_previa: { hoja: string; filas: string[][]; celdas_afectadas: number[][] }[]
  archivo_base64: string
}

const SIN_CONEXION = 'No se pudo conectar con la API. Revise que esté encendida.'

async function pedir<T>(url: string, opciones?: RequestInit): Promise<T> {
  let respuesta: Response
  try {
    respuesta = await fetch(url, opciones)
  } catch {
    throw new Error(SIN_CONEXION)
  }
  const datos = await respuesta.json().catch(() => null)
  if (!respuesta.ok || datos === null) {
    if (typeof datos?.detail === 'string') throw new Error(datos.detail)
    throw new Error(respuesta.status >= 500 ? SIN_CONEXION : 'Los datos enviados no son válidos.')
  }
  return datos as T
}

export const salud = () => pedir<{ modelo_ner: boolean }>('/api/salud')

export const analizarTexto = (texto: string, modo: string, desmarcados: [number, number][] = []) =>
  pedir<ResultadoTexto>('/api/analizar', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ texto, modo: modo || null, desmarcados }),
  })

export function analizarArchivo(archivo: File, modo: string) {
  const datos = new FormData()
  datos.append('archivo', archivo)
  if (modo) datos.append('modo', modo)
  return pedir<ResultadoArchivo>('/api/analizar-archivo', { method: 'POST', body: datos })
}

// Convierte el base64 de la API en un archivo y lo descarga sin guardarlo en el servidor.
export function descargar(base64: string, nombre: string) {
  const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0))
  const url = URL.createObjectURL(new Blob([bytes]))
  Object.assign(document.createElement('a'), { href: url, download: nombre }).click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
