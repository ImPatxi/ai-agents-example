import { useCallback, useEffect, useState } from "react";
import { ErrorApi, type Cliente, type Propuesta } from "../api";

export function Pendientes({ cliente, staffId }: { cliente: Cliente; staffId: string }) {
  const [lista, setLista] = useState<Propuesta[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const cargar = useCallback(async () => {
    try {
      setLista(await cliente.pendientes());
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : "No se pudieron cargar las propuestas.");
    }
  }, [cliente]);

  useEffect(() => { void cargar(); }, [cargar]);

  async function decidir(p: Propuesta, aprobado: boolean, comentario: string) {
    setError(null);
    setAviso(null);
    try {
      const salida = await cliente.decidir(p.id, aprobado, comentario);
      setAviso(salida.mensaje);
      await cargar();
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : "No se pudo registrar la decisión.");
    }
  }

  return (
    <section className="space-y-3 p-4">
      {error && <p role="alert" className="rounded-md border border-red-900 bg-red-950/50 px-3 py-2 text-sm text-red-300">{error}</p>}
      {aviso && <p role="status" className="rounded-md border border-emerald-900 bg-emerald-950/40 px-3 py-2 text-sm text-emerald-300">{aviso}</p>}
      {lista === null && !error && <p className="text-sm text-zinc-500">Cargando…</p>}
      {lista?.length === 0 && <p className="text-sm text-zinc-500">No hay propuestas pendientes.</p>}
      <ul className="space-y-3">
        {lista?.map((p) => <Tarjeta key={p.id} p={p} staffId={staffId} onDecidir={decidir} />)}
      </ul>
    </section>
  );
}

function Tarjeta({ p, staffId, onDecidir }: {
  p: Propuesta;
  staffId: string;
  onDecidir: (p: Propuesta, aprobado: boolean, c: string) => void;
}) {
  const [comentario, setComentario] = useState("");
  const propia = p.solicitado_por === staffId;
  const yaAprobada = p.aprobaciones.some((a) => a.revisor === staffId);
  return (
    <li className="space-y-2 rounded-lg border border-zinc-800 bg-zinc-900 p-3 text-sm">
      <p className="font-medium">
        Reembolso de {p.importe.toLocaleString("es-ES")} $ a {p.citizenid}
      </p>
      <p className="text-zinc-400">{p.motivo}</p>
      <p className="text-xs text-zinc-500">
        Solicitado por {p.solicitado_por} · aprobaciones: {p.aprobaciones.map((a) => a.revisor).join(", ") || "ninguna"} (faltan {2 - p.aprobaciones.length})
      </p>
      <input
        aria-label="Comentario" value={comentario} onChange={(e) => setComentario(e.target.value)} maxLength={500}
        placeholder="Comentario (opcional)"
        className="w-full rounded-md border border-zinc-700 bg-zinc-950 px-2 py-1 text-xs outline-none focus:border-amber-500"
      />
      <div className="flex items-center gap-2">
        {propia && <span className="text-xs text-zinc-500">La solicitaste tú: no puedes aprobarla.</span>}
        {yaAprobada && <span className="text-xs text-zinc-500">Ya la aprobaste.</span>}
        {!propia && !yaAprobada && <button onClick={() => onDecidir(p, true, comentario)} className="rounded-md bg-emerald-600 px-3 py-1 text-xs font-medium hover:bg-emerald-500">
          Aprobar
        </button>}
        <button onClick={() => onDecidir(p, false, comentario)} className="rounded-md bg-zinc-700 px-3 py-1 text-xs font-medium hover:bg-zinc-600">
          Rechazar
        </button>
      </div>
    </li>
  );
}
