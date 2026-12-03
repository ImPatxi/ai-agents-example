export type Credenciales = { apiKey: string; staffId: string };

export type DecisionOut = { estado: string; mensaje: string; propuesta: Propuesta };

export type Propuesta = {
  id: string;
  thread_id: string;
  tipo: string;
  citizenid: string;
  importe: number;
  motivo: string;
  solicitado_por: string;
  aprobaciones: { revisor: string; comentario: string; rechazo?: boolean }[];
  estado: string;
};

export type ChatOut = {
  respuesta: string;
  categoria: string;
  herramientas: string[];
  fuentes: string[];
  pendiente: Propuesta | null;
};

export type PasoTraza = { paso: number; nodo: string; resumen: string; fecha: string };

export class ErrorApi extends Error {
  constructor(public status: number, mensaje: string) {
    super(mensaje);
  }
}

/** Cliente HTTP. La clave vive solo en memoria (nunca en localStorage ni en cookies) y es personal:
 * el servidor deduce de ella quién eres, así que no se envía ningún identificador aparte. */
export function crearCliente(apiKey: string) {
  async function pedir<T>(url: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
    const r = await fetch(url, {
      method: init.method ?? "GET",
      headers: { "X-API-Key": apiKey, "Content-Type": "application/json" },
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
    });
    const datos = await r.json().catch(() => ({}));
    if (!r.ok) {
      const detalle = typeof datos.detail === "string" ? datos.detail : `Error ${r.status}`;
      throw new ErrorApi(r.status, detalle);
    }
    return datos as T;
  }

  return {
    yo: () => pedir<{ staff_id: string }>("/yo"),
    chat: (mensaje: string, threadId: string) =>
      pedir<ChatOut>("/chat", { method: "POST", body: { mensaje, thread_id: threadId } }),
    pendientes: () => pedir<Propuesta[]>("/pendientes"),
    decidir: (propuestaId: string, aprobado: boolean, comentario: string) =>
      pedir<DecisionOut>("/aprobaciones", { method: "POST", body: { propuesta_id: propuestaId, aprobado, comentario } }),
    traza: (threadId: string) => pedir<PasoTraza[]>(`/trazas/${encodeURIComponent(threadId)}`),
  };
}

export type Cliente = ReturnType<typeof crearCliente>;
