"use client";

import { useCallback, useEffect, useState } from "react";
import type { CaseRow } from "@/lib/types";
import CaseDetail from "./CaseDetail";
import CaseList from "./CaseList";

const FILTERS = [
  { key: "pendiente_revision", label: "Pendientes" },
  { key: "cola", label: "En cola" },
  { key: "cerrado", label: "Cerrados" },
  { key: "todos", label: "Todos" },
] as const;
type FilterKey = (typeof FILTERS)[number]["key"];

function matches(c: CaseRow, f: FilterKey) {
  if (f === "todos") return true;
  if (f === "cola") return c.status === "en_cola" || c.status === "procesando" || c.status === "error";
  return c.status === f;
}

export default function Panel() {
  const [cases, setCases] = useState<CaseRow[]>([]);
  const [filter, setFilter] = useState<FilterKey>("pendiente_revision");
  const [selected, setSelected] = useState<string | null>(null);
  const [reviewer, setReviewer] = useState("Gestor demo");
  const [offline, setOffline] = useState(false);
  const [demo, setDemo] = useState(false);

  useEffect(() => {
    fetch("/api/meta")
      .then((r) => (r.ok ? r.json() : null))
      .then((m) => setDemo(!!m?.demo_mode))
      .catch(() => {});
  }, []);

  const refresh = useCallback(async () => {
    try {
      const r = await fetch("/api/cases", { cache: "no-store" });
      if (!r.ok) throw new Error(String(r.status));
      setCases(await r.json());
      setOffline(false);
    } catch {
      setOffline(true);
    }
  }, []);

  // Bandeja: se refresca cada 5 s para ver avanzar al worker.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- carga inicial desde la API
    refresh();
    const t = setInterval(refresh, 5000);
    return () => clearInterval(t);
  }, [refresh]);

  // Nombre del gestor: preferencia local de este navegador.
  useEffect(() => {
    try {
      const saved = localStorage.getItem("reviewer");
      // eslint-disable-next-line react-hooks/set-state-in-effect -- lectura única de localStorage
      if (saved) setReviewer(saved);
    } catch {}
  }, []);
  const saveReviewer = (v: string) => {
    setReviewer(v);
    try {
      localStorage.setItem("reviewer", v);
    } catch {}
  };

  const count = (f: FilterKey) => cases.filter((c) => matches(c, f)).length;
  const visible = cases.filter((c) => matches(c, filter));

  return (
    <div className="flex h-full flex-col">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-5 py-3">
        <div>
          <h1 className="text-base font-semibold text-slate-900">Copiloto de siniestros</h1>
          <p className="text-xs text-slate-500">Nórtica Seguros · datos ficticios · la IA propone, el gestor decide</p>
        </div>
        <label className="flex items-center gap-2 text-xs text-slate-500">
          Gestor
          <input
            value={reviewer}
            onChange={(e) => saveReviewer(e.target.value)}
            className="w-36 rounded-md border border-slate-300 px-2 py-1 text-sm text-slate-800 focus:border-sky-500 focus:outline-none"
          />
        </label>
      </header>

      {demo && (
        <div className="bg-sky-50 px-5 py-1.5 text-xs text-sky-900">
          Demo con datos ficticios: los casos ya están procesados por la IA. Puedes revisarlos, editar y aprobar
          respuestas; no se envía nada y la demo se reinicia sola.
        </div>
      )}
      {offline && (
        <div className="bg-red-600 px-5 py-1.5 text-xs text-white">
          No hay conexión con la API. Arráncala con: uvicorn claims_copilot.api:app
        </div>
      )}

      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        <aside className="flex max-h-[45vh] min-h-0 flex-col border-b border-slate-200 bg-white md:max-h-none md:w-96 md:border-r md:border-b-0">
          <nav className="flex gap-1 overflow-x-auto border-b border-slate-100 p-2">
            {FILTERS.map((f) => (
              <button
                key={f.key}
                onClick={() => setFilter(f.key)}
                className={`shrink-0 rounded-md px-2.5 py-1 text-xs font-medium ${
                  filter === f.key ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                {f.label} <span className="opacity-60">{count(f.key)}</span>
              </button>
            ))}
          </nav>
          <div className="min-h-0 flex-1 overflow-y-auto">
            <CaseList cases={visible} selected={selected} onSelect={setSelected} />
          </div>
        </aside>

        <main className="min-h-0 flex-1 overflow-y-auto">
          {selected ? (
            <CaseDetail key={selected} id={selected} reviewer={reviewer} onChanged={refresh} />
          ) : (
            <div className="flex h-full items-center justify-center p-8 text-center text-sm text-slate-500">
              Selecciona un caso de la bandeja.
              <br />
              Los marcados con «Supervisor» aparecen primero.
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
