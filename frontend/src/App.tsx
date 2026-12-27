import { useEffect, useState } from 'react'
import { salud } from './api'
import PanelArchivo from './componentes/PanelArchivo'
import PanelTexto from './componentes/PanelTexto'

const PESTANAS = [
  { id: 'texto', nombre: 'Analizar texto' },
  { id: 'archivo', nombre: 'Analizar archivo' },
]

export default function App() {
  const [pestana, setPestana] = useState('texto')
  const [modo, setModo] = useState('')
  const [hayModelo, setHayModelo] = useState(false)

  useEffect(() => {
    salud().then((s) => setHayModelo(s.modelo_ner)).catch(() => setHayModelo(false))
  }, [])

  return (
    <div className="mx-auto flex min-h-screen max-w-6xl flex-col px-4 py-6 sm:px-6">
      <header className="mb-6">
        <h1 className="text-2xl font-semibold">PromptGuard Ecuador</h1>
        <p className="text-sm text-suave">Proteja sus datos antes de usar herramientas de IA</p>
      </header>

      <div className="sticky top-0 z-10 -mx-4 mb-6 flex flex-wrap items-center gap-3 border-b border-borde bg-fondo px-4 py-2 sm:mx-0 sm:px-0">
        <nav className="flex gap-1">
          {PESTANAS.map((p) => (
            <button
              key={p.id}
              onClick={() => setPestana(p.id)}
              className={`rounded-lg px-4 py-2 text-sm font-medium ${pestana === p.id ? 'bg-acento text-white' : 'hover:bg-white'}`}
            >
              {p.nombre}
            </button>
          ))}
        </nav>
        <label className="ml-auto flex items-center gap-2 text-sm">
          <span className="text-suave">Detección</span>
          <select value={modo} onChange={(e) => setModo(e.target.value)} className="rounded-lg border border-borde bg-white px-2 py-1.5">
            <option value="">Automática</option>
            <option value="hibrido" disabled={!hayModelo}>Híbrida (reglas + NER)</option>
            <option value="reglas">Solo reglas</option>
            <option value="ner" disabled={!hayModelo}>Solo NER</option>
          </select>
        </label>
      </div>

      {/* Los dos paneles quedan montados para no perder lo escrito al cambiar de pestaña. */}
      <main className="flex-1">
        <div hidden={pestana !== 'texto'}><PanelTexto modo={modo} /></div>
        <div hidden={pestana !== 'archivo'}><PanelArchivo modo={modo} /></div>
      </main>

      <footer className="mt-10 border-t border-borde pt-4 text-xs text-suave">
        Las advertencias son informativas y no constituyen asesoría legal. Ningún dato se guarda.
      </footer>
    </div>
  )
}
