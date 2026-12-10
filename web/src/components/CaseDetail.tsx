"use client";

import { useCallback, useEffect, useState } from "react";
import type { CaseDetail as Detail, Decision } from "@/lib/types";
import { ACTION, CATEGORY, FLAG, NODE, OUTCOME, STATUS, eur, label, when } from "@/lib/labels";
import { Badge, Field, Section, YesNo } from "./ui";

// Lo añade el backend al enviar (reply.finalize); aquí solo se informa al gestor.
const AI_NOTICE = "Esta respuesta se ha preparado con ayuda de un sistema de IA y ha sido revisada por una persona del equipo de Nórtica Seguros.";

export default function CaseDetail({ id, reviewer, onChanged }: { id: string; reviewer: string; onChanged: () => void }) {
  const [c, setC] = useState<Detail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [comment, setComment] = useState("");
  const [sending, setSending] = useState<Decision | null>(null);

  const load = useCallback(async () => {
    const r = await fetch(`/api/cases/${id}`, { cache: "no-store" });
    if (!r.ok) {
      setError("No se ha podido cargar el caso");
      return null;
    }
    const data: Detail = await r.json();
    setC(data);
    return data;
  }, [id]);

  // Carga inicial: el borrador editable parte del que propone la IA.
  useEffect(() => {
    let active = true;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- carga desde la API al cambiar de caso
    load().then((d) => {
      if (active && d?.draft) {
        setSubject(d.draft.subject);
        setBody(d.draft.body);
      }
    });
    return () => {
      active = false;
    };
  }, [load]);

  // Mientras el worker lo procesa, se refresca solo.
  useEffect(() => {
    if (!c || (c.status !== "en_cola" && c.status !== "procesando")) return;
    const t = setInterval(async () => {
      const d = await load();
      if (d?.draft) {
        setSubject(d.draft.subject);
        setBody(d.draft.body);
      }
    }, 4000);
    return () => clearInterval(t);
  }, [c, load]);

  if (error) return <p className="p-8 text-sm text-red-700">{error}</p>;
  if (!c) return <p className="p-8 text-sm text-slate-500">Cargando…</p>;

  const edited = !!c.draft && (subject !== c.draft.subject || body !== c.draft.body);
  const canDecide = c.status === "pendiente_revision";

  async function decide(decision: Decision) {
    setSending(decision);
    setError(null);
    const r = await fetch(`/api/cases/${id}/decision`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        decision,
        reviewer: reviewer || "gestor",
        comment: comment || null,
        draft: decision === "editar" ? { subject, body } : null,
      }),
    });
    setSending(null);
    if (!r.ok) {
      const detail = await r.json().catch(() => ({}));
      setError(typeof detail.detail === "string" ? detail.detail : "No se ha podido registrar la decisión");
      return;
    }
    setC(await r.json());
    onChanged();
  }

  const d = c.decision;
  return (
    <div className="mx-auto max-w-4xl space-y-4 p-6">
      {/* Cabecera */}
      <header className="space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={c.status === "cerrado" ? "green" : c.status === "pendiente_revision" ? "blue" : "neutral"}>
            {c.status === "cerrado" ? label(OUTCOME, c.outcome) : label(STATUS, c.status)}
          </Badge>
          {c.category && <Badge tone="violet">{label(CATEGORY, c.category)}</Badge>}
          {c.identification?.line && <Badge>{c.identification.line === "hogar" ? "Hogar" : "Auto"}</Badge>}
          <span className="text-xs text-slate-500">Caso {c.id}</span>
        </div>
        <h2 className="text-xl font-semibold text-slate-900">{c.subject || "(sin asunto)"}</h2>
        <p className="text-sm text-slate-500">
          {c.sender} · {when(c.received_at)}
        </p>
      </header>

      {(c.status === "en_cola" || c.status === "procesando") && (
        <div className="rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-600">
          {c.status === "en_cola" ? "En cola: el worker lo procesará en breve." : "Procesando con IA…"}
        </div>
      )}

      {/* Decisión de las reglas de negocio */}
      {d && (
        <div
          className={`rounded-xl border p-4 ${
            d.escalate ? "border-red-200 bg-red-50" : "border-emerald-200 bg-emerald-50"
          }`}
        >
          <div className="flex flex-wrap items-center gap-2">
            <p className={`text-sm font-semibold ${d.escalate ? "text-red-800" : "text-emerald-800"}`}>
              {d.escalate ? "Requiere supervisor" : "Tramitación ordinaria"} · Acción propuesta: {label(ACTION, d.proposed_action)}
            </p>
            {d.flags.map((f) => (
              <Badge key={f} tone="amber">
                {label(FLAG, f)}
              </Badge>
            ))}
          </div>
          {d.reasons.length > 0 && (
            <ul className="mt-2 list-disc space-y-0.5 pl-5 text-sm text-slate-700">
              {d.reasons.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      {c.errors.length > 0 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          Algún paso automático ha fallado y el caso requiere revisión manual: {c.errors.join(" · ")}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        {/* Email original */}
        <Section title="Email del cliente">
          <pre className="max-h-72 overflow-auto whitespace-pre-wrap font-sans text-sm leading-relaxed">{c.email?.body}</pre>
          {!!c.email?.attachments.length && (
            <div className="mt-3 flex flex-wrap gap-1.5 border-t border-slate-100 pt-3">
              {c.email.attachments.map((a) =>
                a.available === false ? (
                  <span
                    key={a.filename}
                    title="Este adjunto no está incluido en los datos de prueba"
                    className="rounded-md bg-slate-50 px-2 py-1 text-xs text-slate-400"
                  >
                    📎 {a.filename} <span>({a.kind}, no incluido en la demo)</span>
                  </span>
                ) : (
                <a
                  key={a.filename}
                  href={`/api/cases/${c.id}/attachments/${encodeURIComponent(a.filename)}`}
                  target="_blank"
                  className="rounded-md bg-slate-100 px-2 py-1 text-xs text-slate-700 hover:bg-slate-200"
                >
                  📎 {a.filename} <span className="text-slate-400">({a.kind})</span>
                </a>
                ),
              )}
            </div>
          )}
          {c.pii_found.length > 0 && (
            <p className="mt-3 text-xs text-slate-500">
              Ocultado a la IA: {c.pii_found.join(", ")}
            </p>
          )}
        </Section>

        {/* Cliente y hechos */}
        <Section
          title="Cliente y hechos"
          aside={
            c.identification && (
              <Badge tone={c.identification.identity_verified ? "green" : "red"}>
                {c.identification.identity_verified ? "Identidad verificada" : "Identidad NO verificada"}
              </Badge>
            )
          }
        >
          <dl className="grid grid-cols-3 gap-3">
            <Field label="Cliente">{c.identification?.customer_id ?? "—"}</Field>
            <Field label="Póliza">{c.identification?.policy_number ?? "—"}</Field>
            <Field label="Siniestro">{c.identification?.claim_number ?? "—"}</Field>
            <Field label="Fecha del suceso">{c.facts?.event_date ?? "—"}</Field>
            <Field label="Importe estimado">{eur(c.facts?.estimated_amount)}</Field>
            <Field label="Heridos">
              <YesNo value={c.facts?.injuries} />
            </Field>
            {c.facts?.other_vehicle_involved != null && (
              <>
                <Field label="Otro vehículo">
                  <YesNo value={c.facts.other_vehicle_involved} />
                </Field>
                <Field label="Culpa del cliente">
                  <YesNo value={c.facts.customer_at_fault} />
                </Field>
              </>
            )}
          </dl>
          {c.facts?.summary && <p className="mt-3 text-slate-600">{c.facts.summary}</p>}
          {c.classification && (
            <p className="mt-2 text-xs text-slate-500">Clasificación: {c.classification.rationale}</p>
          )}
        </Section>
      </div>

      {/* Cobertura */}
      {c.coverage && (
        <Section
          title="Cobertura según las condiciones generales"
          aside={
            <Badge tone={c.coverage.covered ? "green" : c.coverage.covered === false ? "red" : "neutral"}>
              {c.coverage.covered ? "Cubierto" : c.coverage.covered === false ? "No cubierto" : "Sin determinar"}
              {c.coverage.coverage ? ` · ${c.coverage.coverage.replaceAll("_", " ")}` : ""}
            </Badge>
          }
        >
          <p>{c.coverage.explanation}</p>
          {c.coverage.reasons.length > 0 && (
            <ul className="mt-2 list-disc pl-5 text-red-800">
              {c.coverage.reasons.map((r, i) => (
                <li key={i}>{r}</li>
              ))}
            </ul>
          )}
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            {c.coverage.required_documents.length > 0 && (
              <div>
                <p className="text-xs text-slate-500">Documentación a pedir</p>
                <ul className="list-disc pl-5">
                  {c.coverage.required_documents.map((x) => (
                    <li key={x}>{x}</li>
                  ))}
                </ul>
              </div>
            )}
            {c.coverage.citations.length > 0 && (
              <div>
                <p className="text-xs text-slate-500">Artículos citados (verificados)</p>
                <ul className="list-disc pl-5">
                  {c.coverage.citations.map((x) => (
                    <li key={x}>{x}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </Section>
      )}

      {/* Documentos adjuntos leídos */}
      {c.documents.length > 0 && (
        <Section title="Documentos leídos">
          <div className="space-y-3">
            {c.documents.map((doc) => (
              <div key={doc.filename}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">{doc.filename}</span>
                  <Badge>{doc.engine === "azure_document_intelligence" ? "Azure Document Intelligence" : "Gemini"}</Badge>
                  {doc.issues.length === 0 ? (
                    <Badge tone="green">Validado</Badge>
                  ) : (
                    <Badge tone="red">Con incidencias</Badge>
                  )}
                </div>
                <dl className="mt-2 grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <Field label="Emisor">{doc.data.supplier_name ?? "—"}</Field>
                  <Field label="CIF">{doc.data.supplier_tax_id ?? "—"}</Field>
                  <Field label="Fecha">{doc.data.issue_date ?? "—"}</Field>
                  <Field label="Total">{eur(doc.data.total)}</Field>
                </dl>
                {doc.issues.length > 0 && (
                  <ul className="mt-1 list-disc pl-5 text-red-800">
                    {doc.issues.map((x) => (
                      <li key={x}>{x}</li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </div>
        </Section>
      )}

      {/* Respuesta: editable si está pendiente, final si está cerrado */}
      {canDecide ? (
        <Section title="Borrador de respuesta" aside={edited && <Badge tone="amber">Modificado</Badge>}>
          {c.draft ? (
            <div className="space-y-2">
              <input
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-sky-500 focus:outline-none"
                aria-label="Asunto"
              />
              <textarea
                value={body}
                onChange={(e) => setBody(e.target.value)}
                rows={12}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm leading-relaxed focus:border-sky-500 focus:outline-none"
                aria-label="Cuerpo de la respuesta"
              />
              <p className="text-xs text-slate-500">Se añadirá al enviar: «{AI_NOTICE}»</p>
            </div>
          ) : (
            <p className="text-slate-500">No hay borrador: el gestor debe redactar la respuesta fuera del copiloto.</p>
          )}
          <input
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder="Comentario interno (opcional)"
            className="mt-3 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-sky-500 focus:outline-none"
          />
          <div className="mt-3 flex flex-wrap gap-2">
            <button
              disabled={!!sending || !c.draft}
              onClick={() => decide(edited ? "editar" : "aprobar")}
              className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              {sending === "aprobar" || sending === "editar" ? "Enviando…" : edited ? "Enviar con cambios" : "Aprobar y enviar"}
            </button>
            <button
              disabled={!!sending}
              onClick={() => decide("escalar")}
              className="rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50"
            >
              {sending === "escalar" ? "Escalando…" : "Escalar a supervisor"}
            </button>
            <button
              disabled={!!sending}
              onClick={() => decide("rechazar")}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              Rechazar borrador
            </button>
          </div>
          {error && <p className="mt-2 text-sm text-red-700">{error}</p>}
        </Section>
      ) : (
        c.status === "cerrado" && (
          <Section
            title={c.final_reply ? "Respuesta enviada" : "Caso cerrado"}
            aside={c.review?.reviewer && <span className="text-xs text-slate-500">por {c.review.reviewer}</span>}
          >
            {c.final_reply ? (
              <>
                <p className="font-medium">{c.final_reply.subject}</p>
                <pre className="mt-2 whitespace-pre-wrap font-sans leading-relaxed">{c.final_reply.body}</pre>
              </>
            ) : (
              <p className="text-slate-500">Sin respuesta enviada ({label(OUTCOME, c.outcome)}).</p>
            )}
            {c.review?.comment && <p className="mt-2 text-xs text-slate-500">Comentario: {c.review.comment}</p>}
          </Section>
        )
      )}

      {/* Auditoría */}
      {c.audit.length > 0 && (
        <details className="rounded-xl border border-slate-200 bg-white">
          <summary className="cursor-pointer px-4 py-2.5 text-sm font-semibold text-slate-800">
            Registro de auditoría ({c.audit.length} pasos)
          </summary>
          <ol className="space-y-2 border-t border-slate-100 px-4 py-3">
            {c.audit.map((a, i) => (
              <li key={i} className="grid grid-cols-[8rem_1fr] gap-2 text-sm">
                <span className="text-xs text-slate-500">
                  {label(NODE, a.node)}
                  <br />
                  {a.at.slice(11)}
                  {a.ms != null && a.ms >= 50 && <> · {(a.ms / 1000).toFixed(1)} s</>}
                </span>
                <span className="break-words text-slate-700">{a.detail}</span>
              </li>
            ))}
          </ol>
        </details>
      )}
    </div>
  );
}
