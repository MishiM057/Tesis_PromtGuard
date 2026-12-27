const COLORES: Record<string, string> = {
  ALTO: 'bg-alto text-alto-texto',
  MEDIO: 'bg-medio text-medio-texto',
  BAJO: 'bg-bajo text-bajo-texto',
  SIN_RIESGO: 'bg-nulo text-nulo-texto',
}

export const colorNivel = (nivel: string) => COLORES[nivel] ?? COLORES.SIN_RIESGO

export default function NivelRiesgo({ nivel, grande = false }: { nivel: string; grande?: boolean }) {
  return (
    <span className={`rounded-md font-semibold ${grande ? 'px-3 py-1 text-base' : 'px-2 py-0.5 text-xs'} ${colorNivel(nivel)}`}>
      {nivel === 'SIN_RIESGO' ? 'SIN RIESGO' : nivel}
    </span>
  )
}
