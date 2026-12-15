"use client";

import { useState, type FormEvent } from "react";
import { Button, Input, Textarea } from "../../components";
import type { ActivityRubric } from "../shared/activityTypes";

type Row = { id: string; nombre: string; nivel: string; puntos: number; maximo: number; feedback: string };
type Proposal = { criterios: Row[]; puntos: number; resultado: number; feedback: string };
type Props = { activityId: string; title: string; rubric: ActivityRubric; hasKey: boolean };

export function GradingPanel({ activityId, title, rubric, hasKey }: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState<Proposal | null>(null);
  const [reviewed, setReviewed] = useState(false);
  const bonus = rubric.escala === "decimas";
  const unit = bonus ? "Décimas" : "Nota";

  async function grade(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    setReviewed(false);
    setDraft(null);
    try {
      const response = await fetch(`/api/activities/${activityId}/grade`, { method: "POST", body });
      const result = await response.json();
      if (!response.ok) setError(result.error || "No se pudo corregir la entrega.");
      else setDraft(result);
    } catch {
      setError("No se pudo conectar con el corrector. Inténtalo de nuevo.");
    } finally {
      setBusy(false);
    }
  }

  function download(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft) return;
    const edits = new FormData(event.currentTarget);
    const lines = [title, "Corrección asistida por IA y revisada por el docente", "",
      ...draft.criterios.map(row => `${row.nombre} · ${row.nivel} (${row.puntos}/${row.maximo})\n${edits.get(row.id)}\n`),
      `Puntaje: ${draft.puntos}/${rubric.puntajeTotal}`, `${unit}: ${edits.get("grade")}`, "", String(edits.get("feedback"))];
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/plain;charset=utf-8" }));
    link.download = `correccion-${activityId.slice(0, 8)}.txt`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    setReviewed(true);
  }

  return <details className="activity-card">
    <summary className="cursor-pointer font-semibold">Corregir entrega con IA</summary>
    <form className="mt-4 grid gap-4" onSubmit={grade} onChange={() => { setDraft(null); setError(""); }}>
      <p className="section-note">Usa archivos sin nombres ni datos personales. Solo se lee texto, sin imágenes.
        Máximo 20 páginas por PDF y 4 MB en total. La entrega y la corrección no se guardan.</p>
      <div className="grid grid-cols-2 gap-4">
        <label>Entrega del estudiante
          <Input type="file" name="submission" accept="application/pdf" required disabled={busy} />
        </label>
        <label>{hasKey ? "Reemplazar pauta guardada (opcional)" : "Pauta con respuestas correctas"}
          <Input type="file" name="keyPdf" accept="application/pdf" required={!hasKey} disabled={busy} />
        </label>
      </div>
      <div><Button disabled={busy}>{busy ? "Revisando criterios…" : "Generar propuesta"}</Button></div>
      {error && <p role="alert" className="notice error">{error}</p>}
    </form>
    {draft && <form className="mt-6 grid gap-4" onSubmit={download} onChange={() => setReviewed(false)}>
      <h2 aria-live="polite">Propuesta de IA · {draft.puntos} / {rubric.puntajeTotal} puntos</h2>
      {draft.criterios.map(row => <label key={row.id}>
        <strong>{row.nombre}</strong> · {row.nivel} · {row.puntos} / {row.maximo}
        <Textarea name={row.id} defaultValue={row.feedback} rows={2} required />
      </label>)}
      <label>Comentario general
        <Textarea name="feedback" defaultValue={draft.feedback} rows={3} required />
      </label>
      <p className="section-note">Revisa la propuesta y ajusta el resultado antes de descargar.
        Los descuentos y condiciones se aplican manualmente. No se publica ninguna calificación.</p>
      <label className="max-w-xs">{unit} final · sugerencia de IA {draft.resultado}
        <Input type="number" name="grade" min={bonus ? 0 : 1} max={bonus ? rubric.puntajeTotal : 7}
          step={bonus ? "any" : 0.1} defaultValue={draft.resultado} required />
      </label>
      <div><Button>Aprobar y descargar informe</Button></div>
      {reviewed && <p role="status">Informe revisado. La descarga se inició en este dispositivo.</p>}
    </form>}
  </details>;
}
