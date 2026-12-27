import { useState } from 'react'
import { analizarArchivo, descargar, type ResultadoArchivo } from '../api'
import NivelRiesgo from './NivelRiesgo'
import Resultados from './Resultados'

const LIMITE_MB = 5

export default function PanelArchivo({ modo }: { modo: string }) {
  const [archivo, setArchivo] = useState<File | null>(null)
  const [arrastrando, setArrastrando] = useState(false)
  const [resultado, setResultado] = useState<ResultadoArchivo | null>(null)
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState('')

  // Revisión rápida en el navegador; la API vuelve a validar todo.
  function elegir(f: File | undefined) {
    setResultado(null)
    setError('')
    if (!f) return
    if (!/\.(csv|xlsx)$/i.test(f.name)) return setError('Formato no permitido. Solo se aceptan archivos .csv y .xlsx.')
    if (f.size > LIMITE_MB * 1024 * 1024) return setError(`El archivo supera el límite de ${LIMITE_MB} MB.`)
    setArchivo(f)
  }

  async function analizar() {
    if (!archivo) return
    setCargando(true)
    setError('')
    try {
      setResultado(await analizarArchivo(archivo, modo))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setCargando(false)
    }
  }

  return (
    <div className="space-y-6">
      <label
        onDragOver={(e) => { e.preventDefault(); setArrastrando(true) }}
        onDragLeave={() => setArrastrando(false)}
        onDrop={(e) => { e.preventDefault(); setArrastrando(false); elegir(e.dataTransfer.files[0]) }}
        className={`block cursor-pointer rounded-lg border-2 border-dashed p-8 text-center text-sm ${arrastrando ? 'border-acento bg-white' : 'border-borde'}`}
      >
        <input type="file" accept=".csv,.xlsx" className="hidden" onChange={(e) => elegir(e.target.files?.[0])} />
        <p className="font-medium">Arrastre un archivo CSV o XLSX, o haga clic para seleccionarlo</p>
        <p className="mt-1 text-suave">Máximo 5 MB, 10 hojas y 50.000 celdas</p>
      </label>

      {archivo && (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span className="font-medium">{archivo.name}</span>
          <span className="text-suave">{(archivo.size / 1024).toFixed(1)} KB</span>
          <button
            onClick={analizar}
            disabled={cargando}
            className="w-full rounded-lg bg-acento px-4 py-2 font-medium text-white disabled:opacity-50 sm:ml-auto sm:w-auto"
          >
            {cargando ? 'Analizando…' : 'Analizar archivo'}
          </button>
        </div>
      )}
      {error && <p className="rounded-lg bg-alto p-3 text-sm text-alto-texto">{error}</p>}

      {resultado && (
        <>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-lg border border-borde bg-white p-4 text-sm">
            <NivelRiesgo nivel={resultado.nivel_global} grande />
            <span>{resultado.resumen.celdas_con_hallazgos} celdas con datos sensibles</span>
            <span>{resultado.resumen.filas_afectadas} filas afectadas</span>
            <button
              onClick={() => descargar(resultado.archivo_base64, resultado.nombre_salida)}
              className="w-full rounded-lg bg-acento px-4 py-2 font-medium text-white sm:ml-auto sm:w-auto"
            >
              Descargar {resultado.nombre_salida}
            </button>
          </div>

          {resultado.alerta_volumen && (
            <p className="rounded-lg bg-alto p-3 text-sm text-alto-texto">
              <strong>Exposición masiva:</strong> el archivo tiene identificadores en 10 filas o más.
            </p>
          )}
          {resultado.limitaciones.map((l) => (
            <p key={l} className="rounded-lg bg-medio p-3 text-sm text-medio-texto">{l}</p>
          ))}

          {resultado.vista_previa.map((hoja) => {
            const marcadas = new Set(hoja.celdas_afectadas.map(([f, c]) => `${f},${c}`))
            return (
              <section key={hoja.hoja}>
                <h3 className="mb-2 font-semibold">Vista previa: {hoja.hoja}</h3>
                <div className="overflow-x-auto rounded-lg border border-borde bg-white">
                  <table className="w-full text-left text-sm">
                    <tbody>
                      {hoja.filas.map((fila, f) => (
                        <tr key={f} className="border-b border-borde last:border-0">
                          {fila.map((valor, c) => (
                            <td key={c} className={`whitespace-nowrap px-3 py-1.5 ${marcadas.has(`${f},${c}`) ? 'bg-marcador font-mono' : ''}`}>
                              {valor}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )
          })}

          <Resultados hallazgos={resultado.hallazgos} advertencias={resultado.advertencias} />
        </>
      )}
    </div>
  )
}
