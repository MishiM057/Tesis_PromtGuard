import { useState } from 'react'
import { analizarTexto, type Hallazgo, type ResultadoTexto } from '../api'
import NivelRiesgo, { colorNivel } from './NivelRiesgo'
import Resultados from './Resultados'

const LIMITE = 20000

// Las posiciones UTF-16 de la API coinciden con los índices de las cadenas de JavaScript,
// por eso el resaltado sale exacto aunque el texto tenga tildes o emojis.
function TextoResaltado({ texto, hallazgos }: { texto: string; hallazgos: Hallazgo[] }) {
  const partes: React.ReactNode[] = []
  let pos = 0
  for (const h of hallazgos) {
    if (h.inicio_utf16 < pos) continue
    partes.push(texto.slice(pos, h.inicio_utf16))
    partes.push(
      <mark key={h.inicio_utf16} className={`rounded px-0.5 ${h.enmascarado ? colorNivel(h.nivel) : 'bg-transparent underline decoration-dotted'}`}>
        {texto.slice(h.inicio_utf16, h.fin_utf16)}
      </mark>,
    )
    pos = h.fin_utf16
  }
  partes.push(texto.slice(pos))
  return <p className="whitespace-pre-wrap break-words rounded-lg border border-borde bg-white p-3 text-sm">{partes}</p>
}

export default function PanelTexto({ modo }: { modo: string }) {
  const [texto, setTexto] = useState('')
  const [analizado, setAnalizado] = useState('')
  const [desmarcados, setDesmarcados] = useState<[number, number][]>([])
  const [resultado, setResultado] = useState<ResultadoTexto | null>(null)
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState('')
  const [copiado, setCopiado] = useState(false)

  async function analizar(contenido: string, quitar: [number, number][] = []) {
    setCargando(true)
    setError('')
    try {
      setResultado(await analizarTexto(contenido, modo, quitar))
      setAnalizado(contenido)
      setDesmarcados(quitar)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setCargando(false)
    }
  }

  function alternar(h: Hallazgo) {
    const ya = desmarcados.some(([i, f]) => i === h.inicio && f === h.fin)
    const nuevos = ya ? desmarcados.filter(([i, f]) => i !== h.inicio || f !== h.fin) : [...desmarcados, [h.inicio, h.fin] as [number, number]]
    analizar(analizado, nuevos)
  }

  async function copiar() {
    if (!resultado) return
    await navigator.clipboard.writeText(resultado.texto_protegido)
    setCopiado(true)
    setTimeout(() => setCopiado(false), 2000)
  }

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <section className="space-y-3">
        <textarea
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          maxLength={LIMITE}
          rows={12}
          placeholder="Pegue aquí el prompt que desea revisar…"
          className="w-full rounded-lg border border-borde bg-white p-3 text-sm focus:outline-2 focus:outline-acento"
        />
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-sm text-suave">{texto.length.toLocaleString('es-EC')} / 20.000</span>
          <button
            onClick={() => { setTexto(''); setResultado(null); setError('') }}
            className="ml-auto rounded-lg border border-borde px-4 py-2 text-sm hover:bg-white"
          >
            Limpiar
          </button>
          <button
            onClick={() => analizar(texto)}
            disabled={!texto.trim() || cargando}
            className="rounded-lg bg-acento px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {cargando ? 'Analizando…' : 'Analizar'}
          </button>
        </div>
        {error && <p className="rounded-lg bg-alto p-3 text-sm text-alto-texto">{error}</p>}
      </section>

      <section className="space-y-5">
        {!resultado ? (
          <p className="rounded-lg border border-dashed border-borde p-6 text-sm text-suave">
            El resultado aparecerá aquí. Se detectan nombres, cédulas, RUC, teléfonos, correos, datos financieros,
            credenciales e información sensible, y se reemplazan por marcadores como [NOMBRE] o [CEDULA].
          </p>
        ) : (
          <>
            <div className="flex items-center gap-3">
              <span className="text-sm text-suave">Nivel de riesgo</span>
              <NivelRiesgo nivel={resultado.nivel_global} grande />
            </div>
            <div>
              <h3 className="mb-2 font-semibold">Texto original</h3>
              <TextoResaltado texto={analizado} hallazgos={resultado.hallazgos} />
            </div>
            <div>
              <h3 className="mb-2 font-semibold">Versión protegida</h3>
              <p className="whitespace-pre-wrap break-words rounded-lg border border-borde bg-white p-3 text-sm">
                {resultado.texto_protegido}
              </p>
              {resultado.hallazgos.length === 0 && <p className="mt-1 text-sm text-bajo-texto">El texto no tiene cambios.</p>}
              <button onClick={copiar} className="mt-2 w-full rounded-lg bg-acento px-4 py-2 text-sm font-medium text-white sm:w-auto">
                {copiado ? 'Copiado ✓' : 'Copiar versión protegida'}
              </button>
            </div>
            <Resultados hallazgos={resultado.hallazgos} advertencias={resultado.advertencias} alternar={alternar} />
          </>
        )}
      </section>
    </div>
  )
}
