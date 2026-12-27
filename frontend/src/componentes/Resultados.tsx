import type { Advertencia, Hallazgo } from '../api'
import NivelRiesgo from './NivelRiesgo'

interface Props {
  hallazgos: Hallazgo[]
  advertencias: Advertencia[]
  alternar?: (h: Hallazgo) => void // solo en texto: el usuario puede dejar de ocultar un dato (regla I7)
}

export default function Resultados({ hallazgos, advertencias, alternar }: Props) {
  return (
    <>
      <section>
        <h3 className="mb-2 font-semibold">Hallazgos ({hallazgos.length})</h3>
        {hallazgos.length === 0 ? (
          <p className="text-sm text-suave">No se encontraron datos sensibles.</p>
        ) : (
          <ul className="divide-y divide-borde rounded-lg border border-borde bg-white">
            {hallazgos.map((h, i) => (
              <li key={i} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 text-sm">
                <code className="rounded bg-marcador px-1.5 py-0.5">
                  {h.marcador ?? (h.categoria === 'ENTIDAD' ? 'Informativo' : 'Sin ocultar')}
                </code>
                <span>{h.categoria}</span>
                {h.ubicacion.celda && <span className="text-suave">Celda {h.ubicacion.celda}</span>}
                <span className="font-mono text-suave">{h.vista}</span>
                <NivelRiesgo nivel={h.nivel} />
                <span className="text-suave">Certeza {h.certeza.toLowerCase()}</span>
                {h.revisar && <span className="text-medio-texto">⚠ Para revisar</span>}
                {alternar && h.categoria !== 'ENTIDAD' && (
                  <label className="ml-auto flex cursor-pointer items-center gap-1">
                    <input type="checkbox" checked={h.enmascarado} onChange={() => alternar(h)} />
                    Ocultar
                  </label>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      {advertencias.length > 0 && (
        <section>
          <h3 className="mb-2 font-semibold">Advertencias</h3>
          <div className="space-y-2">
            {advertencias.map((a) => (
              <details key={a.grupo} className="rounded-lg border border-borde bg-white px-3 py-2 text-sm">
                <summary className="cursor-pointer font-medium">{a.grupo}: {a.advertencia}</summary>
                <p className="mt-2">{a.recomendacion}</p>
                <p className="mt-1 text-xs text-suave">LOPDP, {a.referencia}</p>
              </details>
            ))}
          </div>
        </section>
      )}
    </>
  )
}
